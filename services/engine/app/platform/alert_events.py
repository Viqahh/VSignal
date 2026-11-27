"""What an alert may be recorded from: stored rows and observed transitions.

`sweep` derives alerts from the order ledger, the cycle journal and the
account's own switches. It decides nothing, sends nothing and changes no
trading state, and it is safe to repeat: the outbox key makes one event one
alert. It runs only when something asks (the host's requests, the owner's page),
so a condition is reported at the first request after it happened.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation

from app.local_gold import period
from app.local_gold_exec import DAY_ENTRIES, STOPS, UNRESOLVED, ExecStore, day_summary, trading_day
from app.platform import alerts as alerting
from app.platform import config, market_hours
from app.platform.identity import Store
from app.platform.workspace import TIMEFRAMES, Workspace, monitoring_enabled

log = logging.getLogger(__name__)
# An event older than this is history, not an alert.
LOOKBACK = timedelta(hours=24)
# A broker may take a moment to confirm; only a lasting unknown is an alert.
UNCERTAIN_GRACE = timedelta(minutes=2)
DEGRADED_KINDS = ("MONITORING_DEGRADED", "BROKER_DATA_STALE")
REFUSED = ("REJECTED", "NOT_PLACED", "REFUSED_BY_ADAPTER", "BLOCKED")


def record(
    outbox: alerting.Outbox,
    *,
    user_id: str,
    settings: dict[str, str],
    kind: str,
    dedupe_key: str,
    subject: str,
    detail: str,
    now: datetime,
    context: dict | None = None,
    recorded: list[dict] | None = None,
    timeframe: str | None = None,
    evidence: str | None = None,
    occurred: datetime | None = None,
    expires: datetime | None = None,
) -> None:
    """Record one alert if the user opted this kind in, and deliver it.

    Delivery goes to the record-only channel, which is the whole point: the
    alert is durable and nothing is sent anywhere. Enabling a sending channel
    is a separate decision, not a side effect of opting in.
    """
    if kind in DEGRADED_KINDS:
        outbox.set_state(user_id, f"degraded:{timeframe}", now.isoformat())
    if (kind in alerting.OPTABLE and not alerting.opted_in(settings, kind)
        or not alerting.timeframe_on(settings, timeframe)):
        return
    # Opting in is not a request for what happened before it.
    since = settings.get(f"alert_since:{kind}")
    if occurred is not None and since and occurred.isoformat() < since:
        return
    context = {**(context or {}), "occurred_utc": (occurred or now).isoformat()}
    for name, value in (("timeframe", timeframe), ("evidence", evidence),
                        ("expires_utc", expires.isoformat() if expires else None)):
        if value:
            context[name] = value
    alert_id = outbox.record(
        user_id=user_id, kind=kind, dedupe_key=dedupe_key, subject=subject,
        detail=detail, now=now, context=context,
    )
    if alert_id is None:
        return
    delivery = _finish(outbox, user_id, settings, alert_id, kind, subject, context, now)
    if recorded is not None:
        recorded.append({"id": alert_id, "kind": kind, "delivery": delivery})


def account_tag(user_id: str) -> str:
    """Broker, masked login and symbol, as that account's own terminal reported them."""
    try:
        book = json.loads((config.workspaces() / user_id / "mt5-demo-state.json").read_text())
        tag = f"{book['server']} {book['login_masked']} {book['symbol_spec']['symbol']}"
    except (OSError, ValueError, KeyError, TypeError, config.Unavailable):
        return ""
    return tag if tag.isascii() and tag.isprintable() else ""


def _finish(outbox, user_id, settings, alert_id, kind, subject, context, now,
            created: str | None = None) -> str:
    """Prepare for the handset, then mark recorded: a crash between repeats safely."""
    if (kind not in alerting.IN_APP_ONLY and settings.get("mobile:opted_in") == "ON"
        and settings.get("mobile:pairing_id")
        # Recorded before this pairing existed: not meant for this handset.
        and (created or now.isoformat()) >= settings.get("mobile:paired_at", "")):
        try:
            times = {name: datetime.fromisoformat(context[f"{name}_utc"])
                     for name in ("occurred", "expires") if context.get(f"{name}_utc")}
            alerting.MobileOutbox(outbox._connect).prepare(
                user_id, alert_id, kind, subject, now, evidence=context.get("evidence"),
                timeframe=context.get("timeframe"),
                pairing_id=settings["mobile:pairing_id"], account=account_tag(user_id), **times,
            )
        except Exception as exc:  # noqa: BLE001 - push preparation never changes a trading outcome
            log.warning("mobile preparation failed: %s", type(exc).__name__)
    return outbox.deliver(alert_id, alerting.RecordOnlyChannel())


def evidence_class(row: dict) -> str:
    """What stands behind a ledger row, never more than the row itself proves."""
    if row["account_mode"] == "SIMULATED":
        return "SIMULATED"
    if row["status"] in ("OPEN", "CLOSED"):
        return "BROKER_CONFIRMED"
    if row["status"] in ("BLOCKED", "REFUSED_BY_ADAPTER"):
        return "PLANNED_NOT_SENT"
    return "ATTEMPTED"


def sweep(platform: Store, workspace: Workspace, now: datetime | None = None,
          recorded: list[dict] | None = None) -> None:
    """Record whatever is new. A failure is logged and never reaches the caller."""
    now = now or datetime.now(UTC)
    try:
        user_id = workspace.user_id
        outbox = alerting.Outbox(platform.open)
        settings = platform.settings(user_id)

        def emit(**event) -> None:
            record(outbox, user_id=user_id, settings=settings, now=now, recorded=recorded, **event)

        for alert_id, kind, subject, context, created in outbox.interrupted(user_id, now):
            _finish(outbox, user_id, settings, alert_id, kind, subject, context, now, created)
        ledger = workspace.store()
        _orders(ledger, now, emit)
        _limits(ledger, workspace, now, emit)
        _switches(platform, workspace, ledger, outbox, settings, now, emit)
        alerting.MobileOutbox(platform.open).expire(user_id, now)
        outbox.prune(now)
    except Exception as exc:  # noqa: BLE001 - an alert never breaks what it observes
        log.warning("alert sweep failed: %s", type(exc).__name__)


def _time(value: str | None) -> datetime | None:
    try:
        moment = datetime.fromisoformat(value or "")
    except ValueError:
        return None
    return moment if moment.tzinfo else None


def _orders(ledger: ExecStore, now: datetime, emit) -> None:
    """Entries and closures, from the rows the broker's evidence settled."""
    for row in ledger.orders(100):
        created, status = _time(row["created"]), row["status"]
        occurred = _time(row["closed"]) if status == "CLOSED" else created
        if created is None or occurred is None or now - occurred > LOOKBACK:
            continue
        name = f"{row['timeframe']} {row['direction']}"
        context = {"intent_id": row["intent_id"], "account_mode": row["account_mode"]}
        common = dict(timeframe=row["timeframe"], evidence=evidence_class(row))
        if status in ("OPEN", "CLOSED") and now - created <= LOOKBACK:
            emit(kind="EXECUTION_FILLED", dedupe_key=f"exec:{row['intent_id']}:OPEN",
                 subject=f"{name} position opened", occurred=created, context=context,
                 detail=f"{row['direction']} {row['lot']} lot opened at {row['entry']}.", **common)
        elif status in REFUSED:
            reasons = "; ".join(str(item) for item in row["refusals"]) or row["retcode"] or status
            emit(kind="EXECUTION_REJECTED", dedupe_key=f"exec:{row['intent_id']}:{status}",
                 subject=f"{name} entry {status}", occurred=created, context=context,
                 detail=reasons, **common)
        elif status == "UNCERTAIN" and now - created > UNCERTAIN_GRACE:
            emit(kind="EXECUTION_UNCERTAIN", dedupe_key=f"exec:{row['intent_id']}:UNCERTAIN",
                 subject=f"{name} outcome unknown", occurred=created, context=context,
                 detail="The order outcome is not known. It stays unresolved and is never sent "
                        "again until the broker's own record settles it.", **common)
        if status == "CLOSED" and row["exit_reason"]:
            reason = row["exit_reason"]
            kind = ("POSITION_CLOSED_TARGET" if reason == "TP" else "POSITION_CLOSED_STOP"
                    if reason in STOPS else "POSITION_CLOSED_OTHER")
            emit(kind=kind, dedupe_key=f"close:{row['intent_id']}",
                 subject=f"{name} closed {reason}", occurred=occurred,
                 detail=f"{row['direction']} {row['lot']} lot closed at {row['exit_price']} "
                        f"({reason}), net {row['net']}.",
                 context={**context, "net": row["net"]}, **common)


def _limits(ledger: ExecStore, workspace: Workspace, now: datetime, emit) -> None:
    """Limits the ledger shows as reached. The entry gates stay the authority."""
    settings = ledger.settings()
    summary = day_summary(ledger, now)
    day = trading_day(now).isoformat()
    rows = ledger.day_rows(trading_day(now))
    policy = workspace.demo_execution_policy() if settings.mode == "MT5_DEMO" else None
    if policy is not None and not policy.current(now):
        policy = None
    realized = Decimal(summary["realized"])
    effective = settings.effective("M15")
    try:
        anchor = Decimal(ledger.state(f"day_anchor:{day}") or "nan")
    except InvalidOperation:
        anchor = Decimal("nan")
    if effective.daily_limit_unit == "USD" or anchor.is_finite():
        budget, target = effective.daily_limits(anchor)
        if policy is not None:
            budget = min(budget, policy.max_daily_loss)
        if realized <= -budget:
            emit(kind="RISK_LIMIT_REACHED", dedupe_key=f"risk:loss:{day}:{budget}",
                 subject="The daily loss limit is reached",
                 detail=f"Realized {realized} on {day}; the limit is {budget}.",
                 context={"trade_day": day, "realized": str(realized)})
        elif realized >= target > 0:
            emit(kind="RISK_LIMIT_REACHED", dedupe_key=f"risk:target:{day}:{target}",
                 subject="The daily profit target is reached",
                 detail=f"Realized {realized} on {day}; the target is {target}.",
                 context={"trade_day": day, "realized": str(realized)})
    if settings.mode == "DISABLED":
        return
    taken = [row for row in rows if row["status"] in DAY_ENTRIES]
    cap = effective.max_trades_per_day
    if policy is not None:
        cap = min(cap, policy.max_trades_per_day)
    if len(taken) >= cap:
        emit(kind="DAILY_TRADES_REACHED", dedupe_key=f"risk:trades:{day}:{cap}",
             subject="The daily entry limit is reached",
             detail=f"{len(taken)} of {cap} entries have been made on {day}. "
                    "No further automatic entry will be planned today.",
             context={"trade_day": day})
    live = [row for row in ledger.orders(500) if row["status"] in UNRESOLVED]
    for timeframe in TIMEFRAMES:
        own = settings.timeframe_trades(timeframe)
        count = sum(row["timeframe"] == timeframe for row in taken)
        if own is not None and count >= own:
            emit(kind="DAILY_TRADES_REACHED", dedupe_key=f"risk:trades:{timeframe}:{day}:{own}",
                 subject=f"The {timeframe} daily entry limit is reached", timeframe=timeframe,
                 detail=f"{count} of {own} {timeframe} entries have been made on {day}.",
                 context={"trade_day": day})
        most = settings.effective(timeframe).max_concurrent
        if policy is not None:
            most = min(most, policy.max_concurrent)
        if timeframe in settings.auto_timeframes and len(live) >= most:
            emit(kind="MAX_POSITIONS_REACHED", timeframe=timeframe,
                 dedupe_key=f"risk:positions:{timeframe}:{most}:{live[0]['intent_id']}",
                 subject=f"The {timeframe} position limit is reached",
                 detail=f"{len(live)} of {most} positions are open or unresolved. No new "
                        f"{timeframe} entry is planned until one closes.")
    target_close = _time(summary["last_target_close"])
    if target_close is not None and settings.cooldown_minutes_after_tp:
        until = target_close + timedelta(minutes=settings.cooldown_minutes_after_tp)
        if now < until:
            emit(kind="TP_COOLDOWN", dedupe_key=f"risk:cooldown:{target_close.isoformat()}",
                 subject="Cooldown after a target started", occurred=target_close, expires=until,
                 detail=f"No new entry until {until.isoformat()}.")


def _switches(platform, workspace, ledger, outbox, settings, now, emit) -> None:
    """Transitions since the last pass, whoever made them (page, launcher or cutoff)."""
    user_id = workspace.user_id

    def moved(key: str, value: str) -> tuple[str | None, bool]:
        before = outbox.state(user_id, key)
        if before != value:
            outbox.set_state(user_id, key, value)
        return before, before is not None and before != value

    killed = ledger.killed()
    _, changed = moved("kill", "ON" if killed else "OFF")
    if changed and killed:
        emit(kind="KILL_SWITCH_ENGAGED", dedupe_key=f"kill:{now.isoformat()}",
             subject="The kill switch is engaged",
             detail="No new automatic entry will be sent while the kill switch is engaged.")
    live = ledger.settings()
    armed = live.mode == "MT5_DEMO" and live.auto_execute and not killed
    _, changed = moved("demo:armed", "ON" if armed else "OFF")
    if changed:
        kind, word = (("AUTO_TRADING_STARTED", "active") if armed
                      else ("AUTO_TRADING_STOPPED", "stopped"))
        emit(kind=kind, dedupe_key=f"armed:{now.isoformat()}", evidence="BROKER_DEMO",
             subject=f"Auto Trading Demo {word}",
             detail="Demo automatic entries are active within the owner session." if armed else
             "No new automatic entries. This change does not close open positions.")
    host = next((agent for agent in platform.agents(user_id, now) if agent["state"] == "LIVE"),
                None)
    report = alerting.host_report(settings, host["agent_id"], now) if host else {}
    if report:
        read, at = _time(report.get("read_at_utc")), _time(report.get("at"))
        lost = read is None or (at is not None and at - read > timedelta(seconds=60))
        _, changed = moved("terminal", "LOST" if lost else "OK")
        if changed:
            emit(kind="TERMINAL_DISCONNECTED" if lost else "TERMINAL_RECOVERED",
                 dedupe_key=f"terminal:{now.isoformat()}",
                 subject="MT5 terminal disconnected" if lost else "MT5 terminal reconnected",
                 detail="The host is no longer reading the terminal book." if lost else
                 "The host is reading the terminal book again.")
    for timeframe in TIMEFRAMES:
        enabled = monitoring_enabled(settings, timeframe)
        _, changed = moved(f"monitor:{timeframe}", "ON" if enabled else "OFF")
        if changed and enabled:
            emit(kind="MONITORING_STARTED", dedupe_key=f"started:{timeframe}:{now.isoformat()}",
                 subject=f"{timeframe} monitoring started", timeframe=timeframe,
                 detail=f"Automatic {timeframe} monitoring was switched on. Only the account's "
                        "own host observes, and only under a current approval.")
        elif changed:
            emit(kind="MONITORING_STOPPED", dedupe_key=f"stopped:{timeframe}:{now.isoformat()}",
                 subject=f"{timeframe} monitoring stopped", timeframe=timeframe,
                 detail=f"Automatic {timeframe} monitoring was switched off for this account. "
                        "No candle will be observed and no entry will be considered until it "
                        "is switched on again.")
            for kind in alerting.SIGNAL_KINDS:
                alerting.MobileOutbox(platform.open).withdraw(user_id, kind, timeframe, now)
    for name, grant in (("monitoring", workspace.read_only_full_book_approval()),
                        ("Demo execution", workspace.demo_session_grant())):
        current = (grant is not None and grant.valid_from_utc <= now < grant.valid_until_utc)
        key = f"session:{name}"
        value = f"{grant.valid_until_utc.isoformat()}" if current else ""
        before, changed = moved(key, value)
        if changed and before and not value:
            emit(kind="SESSION_EXPIRED", dedupe_key=f"session:{name}:{before}",
                 subject=f"The native {name} session is over",
                 detail=f"Its authorization is no longer in force (deadline {before}). "
                        "It was ended or it expired; a new one is started from Victory AI app.")
    if any(monitoring_enabled(settings, frame) for frame in TIMEFRAMES):
        for agent in platform.agents(user_id, now):
            if agent["state"] == "NOT_REPORTING" and agent["last_seen_utc"]:
                emit(kind="AGENT_NOT_REPORTING", occurred=_time(agent["last_seen_utc"]),
                     dedupe_key=f"silent:{agent['agent_id']}:{agent['last_seen_utc']}",
                     subject="A host stopped reporting",
                     detail=f"Nothing received since {agent['last_seen_utc']}. No candle is being "
                            "observed, so nothing is verified and nothing is entered.")


def observed_cycle(journal, timeframe: str, bar: datetime, cycle: dict, now: datetime, *,
                   outbox, user_id, emit) -> None:
    """Gaps, an ended signal and recovery, read from the cycle journal's own rows."""
    if cycle["cycle"] != "RECORDED":
        return
    try:
        _observed_cycle(journal, timeframe, bar, cycle, now, outbox, user_id, emit)
    except Exception as exc:  # noqa: BLE001 - an alert never breaks what it observes
        log.warning("cycle alerts failed: %s", type(exc).__name__)


def _observed_cycle(journal, timeframe, bar, cycle, now, outbox, user_id, emit) -> None:
    # A newer candle completed: no earlier observation is current any more.
    for kind in alerting.SIGNAL_KINDS:
        alerting.MobileOutbox(outbox._connect).withdraw(user_id, kind, timeframe, now)
    history = [row for row in journal.cycle_history(120)
               if row["bar_open_utc"] != bar.isoformat()]
    missed = []
    book = journal.path.parent / "mt5-demo-state.json"
    for row in history:
        if row["verification"] != "MISSED":
            break
        # A candle that closed while the broker's published sessions were shut was never due.
        closes = datetime.fromisoformat(row["bar_open_utc"]) + period(timeframe)
        if not market_hours.closed(book, closes + timedelta(seconds=3)):
            missed.append(row["bar_open_utc"])
    if missed:
        emit(kind="CANDLE_MISSED", timeframe=timeframe,
             dedupe_key=f"missed:{timeframe}:{missed[-1]}",
             subject=f"{timeframe}: {len(missed)} candle(s) not evaluated",
             detail=f"No evaluation is recorded from {missed[-1]} to {missed[0]}. The span may "
                    "include market closure or time with monitoring off. Missed candles are "
                    "never evaluated later.")
    previous = next((row for row in history if row["verification"] != "MISSED"), None)
    if (previous and previous["verification"] == "VERIFIED"
        and previous["direction"] in ("BUY", "SELL")):
        ended = datetime.fromisoformat(previous["bar_open_utc"]) + 2 * period(timeframe)
        if now - ended <= LOOKBACK:
            emit(kind="SIGNAL_EXPIRED", timeframe=timeframe,
                 dedupe_key=f"signal-end:{timeframe}:{previous['bar_open_utc']}",
                 subject=f"{timeframe} {previous['direction']} signal is over",
                 detail=f"The decision for candle {previous['bar_open_utc']} is no longer current: "
                        f"a newer candle completed and reads {cycle['verification']} "
                        f"{cycle['direction']}.")
    if cycle["verification"] in ("VERIFIED", "BROKER_VERIFIED"):
        since = outbox.state(user_id, f"degraded:{timeframe}")
        if since:
            outbox.set_state(user_id, f"degraded:{timeframe}", "")
            emit(kind="MONITORING_RECOVERED", timeframe=timeframe,
                 dedupe_key=f"recovered:{timeframe}:{since}",
                 subject=f"{timeframe} monitoring recovered",
                 detail=f"A candle verified again after the problem reported at {since}.")
    day = trading_day(now)
    yesterday = day - timedelta(days=1)
    quiet = [row for row in journal.cycle_history(1000)
             if row["direction"] == "NO_TRADE"
             and row["verification"] in ("VERIFIED", "BROKER_VERIFIED")
             and trading_day(datetime.fromisoformat(row["recorded_utc"])) == yesterday]
    if quiet:
        emit(kind="NO_TRADE_SUMMARY", timeframe=timeframe,
             dedupe_key=f"no-trade:{timeframe}:{yesterday}",
             subject=f"{timeframe}: {len(quiet)} NO_TRADE candle(s) on {yesterday}",
             detail="A summary of recorded monitoring decisions. No action is implied.")


def broker_signal(signal, policy, timeframe: str, now: datetime, emit) -> None:
    """A broker-verified BUY/SELL observation. Monitoring only, opt-in, off by default.

    `signal` is what the canonical decision path already offered for this
    candle; nothing here decides a direction. It is not `SIGNAL_ELIGIBLE`, and
    no execution gate reads alerts.
    """
    bar = signal.bar_open_utc
    if (signal.verification != "BROKER_VERIFIED" or signal.direction not in ("BUY", "SELL")
        or signal.timeframe != timeframe or now >= bar + 2 * period(timeframe)):
        return
    emit(kind="BROKER_SIGNAL_OBSERVED", timeframe=timeframe, evidence="MONITORING_ONLY",
         dedupe_key=f"broker-signal:{policy.server}:{policy.symbol}:{timeframe}:{bar.isoformat()}",
         subject=f"{policy.symbol} {timeframe} {signal.direction} observed; execution not authorized",
         detail=f"The {signal.direction} decision for completed {timeframe} candle "
                f"({bar.isoformat()}) was verified from broker data. Monitoring only: "
                "it does not authorize execution or change order eligibility.",
         context={"bar_open_utc": bar.isoformat(), "direction": signal.direction,
                  "server": policy.server, "symbol": policy.symbol,
                  "execution_authorized": False},
         expires=bar + 2 * period(timeframe))
