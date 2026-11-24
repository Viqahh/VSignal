"""The automatic pipeline: one capture becomes a decision, a cycle and an entry.

This is what replaces the owner sitting at a browser pressing Check Now. One
call, server-side, in this order:

1. **Authorized?** Automatic monitoring must be switched on by the user, for
   that timeframe, and a current approval must exist. Neither is inferred.
2. **Accept the capture** through the accepted evidence contract — the
   backend's own single-use challenge, the witnessing order, the duplicate and
   replay refusals — and nothing else.
3. **Decide**, by running the canonical comparison. `CrossAssetAnalysisService`
   remains the sole direction authority; the capture can only corroborate or
   block what it produced.
4. **Cycle**, so the verdict is recorded durably against that one completed
   candle, once, under the deduplication watermark.
5. **Execute**, through the accepted automatic pass, which re-decides every
   risk gate under its own reservation lock.
6. **Record alerts** for what this pass actually observed.

Every step can refuse, and a refusal is a recorded state with its reason — not
a retry and never a fabricated verdict. Nothing here produces, flips or
re-derives a direction, and nothing here sends a real broker order.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.api.local_gold import check
from app.local_gold import ApprovedPolicy, Journal, broker_freshness, completed_bar
from app.local_gold_auto import auto_tick
from app.local_gold_broker import (
    BrokerAdapter,
    BrokerUnavailable,
    ExecutionNotAuthorized,
    Mt5LocalReadOnlyBroker,
    SimulatedBook,
    SimulatedBroker,
)
from app.local_gold_cycle import CandleMismatch, run_cycle
from app.local_gold_evidence import EvidenceRefused, capture_lower_bound
from app.local_gold_evidence import accept as accept_evidence
from app.local_gold_history import HistoryRefused, bootstrap, parse as parse_history
from app.local_gold_exec import ExecStore, day_summary, trading_day
from app.platform import alerts as alerting
from app.platform import config
from app.platform.identity import Store
from app.platform.synthetic import PROVENANCE as SYNTHETIC_PROVENANCE
from app.platform.synthetic import SyntheticMarketData
from app.platform.workspace import Workspace, monitoring_enabled

# What the deployment is allowed to use as a market-data source. Unset means
# no analysis runs at all: a paid provider request is never made because a
# request happened to arrive.
MARKET_DATA_ENV = "VSIGNAL_PLATFORM_MARKET_DATA"
SYNTHETIC = "SYNTHETIC"
LIVE = "LIVE"
BROKER = "BROKER"
# Per user, per hour. An analysis is the only step that can reach a provider,
# so the budget is charged there, before the request.
ANALYSIS_BUDGET = 120
ANALYSIS_BUCKET = "analysis"
ANALYSIS_WINDOW = timedelta(hours=1)
READ_ONLY_CANDLE_UAT = "VSIGNAL_PLATFORM_CANDLE_UAT"


class MarketDataUnavailable(RuntimeError):
    """No authorized market-data source, so no decision may be produced."""


def capture_only(*, workspace: Workspace, timeframe: str, raw_evidence: bytes) -> dict:
    """Accept a challenged broker candle locally without comparison or execution."""
    journal = workspace.journal(timeframe)
    try:
        evidence, _ = accept_evidence(journal, raw_evidence, timeframe)
    except EvidenceRefused as refusal:
        return {"state": "EVIDENCE_REFUSED", "status": refusal.status,
                "detail": refusal.reason, "verification": "UNVERIFIED"}
    return {
        "state": "CAPTURED_UNVERIFIED", "verification": "UNVERIFIED",
        "timeframe": timeframe, "closed_open_server": evidence.closed_open_server.isoformat(),
        "running_open_server": evidence.running_open_server.isoformat(),
        "tick_time_server": evidence.tick_time_server.isoformat(),
        "chart_price_basis": evidence.chart_price_basis,
        "bid": str(evidence.bid), "ask": str(evidence.ask),
        "spread": str(evidence.ask - evidence.bid),
        "host_observed_after_utc": evidence.host_observed_after_utc.isoformat()
        if evidence.host_observed_after_utc else None,
        "detail": "Broker candle observed; UTC/DST and reference comparison remain unverified.",
    }


@dataclass(frozen=True)
class Source:
    """The market-data gateway this deployment is authorized to use."""

    gateway: object
    provenance: str


def market_data(clock=None) -> Source:
    """Resolve the gateway, or refuse.

    `LIVE` constructs the accepted live cross-asset gateway, which costs a
    provider request; it is used only because the deployment's own environment
    names it. `SYNTHETIC` serves the labelled deterministic path. Anything else
    — including unset — is a refusal, so the platform cannot quietly start
    spending or quietly start guessing.
    """
    choice = os.environ.get(MARKET_DATA_ENV, "")
    if choice == SYNTHETIC:
        if not config.synthetic():
            raise MarketDataUnavailable(
                "synthetic market data requires VSIGNAL_PLATFORM_SYNTHETIC=true"
            )
        return Source(gateway=SyntheticMarketData(clock=clock), provenance=SYNTHETIC_PROVENANCE)
    if choice == LIVE:
        # Imported here so a synthetic deployment never even constructs the
        # live provider stack.
        from app.api.cross_asset_analysis_service import LiveCrossAssetMarketDataGateway

        return Source(gateway=LiveCrossAssetMarketDataGateway(), provenance=LIVE)
    if choice == BROKER:
        if config.synthetic():
            raise MarketDataUnavailable("broker candles require a real deployment")
        return Source(gateway=None, provenance="MT5_BROKER")
    raise MarketDataUnavailable(
        f"no authorized market-data source: set {MARKET_DATA_ENV} to {SYNTHETIC}, {BROKER} or {LIVE}"
    )


def broker_for(
    workspace: Workspace, store: ExecStore, journal: Journal, platform: Store | None = None,
) -> BrokerAdapter | None:
    """The adapter this user connected, or nothing.

    `MT5_LOCAL` reads only this user's agent-bound account export or Demo book.
    The saved execution mode and send gates still decide whether trading exists.
    """
    kind = store.connection().get("kind")
    if kind == "SIMULATED":
        return SimulatedBroker(SimulatedBook(journal.open))
    if kind == "MT5_LOCAL":
        if store.settings().mode == "SIMULATED":
            # Paper fills use the existing simulator and account-wide ledger;
            # the MT5 connection remains read-only and supplies identity only.
            return SimulatedBroker(SimulatedBook(journal.open))
        if store.settings().mode == "DISABLED" and workspace.read_only_full_book_path().exists():
            from app.platform.demo_bridge import ReadOnlyFullBookBroker

            approval = workspace.read_only_full_book_approval()
            now = datetime.now(UTC)
            if (platform is None or approval is None or not store.killed()
                or not platform.agent_bound(workspace.user_id, approval.device_id, now)):
                raise BrokerUnavailable("read-only full-book authorization unavailable")
            return ReadOnlyFullBookBroker(
                workspace.demo_state_path(), approval, approval.device_id, now,
            )
        approval = workspace.demo_approval()
        if store.settings().mode == "MT5_DEMO" or (
            approval is not None and workspace.demo_state_path().exists()
        ):
            from app.platform.demo_bridge import DemoCommands, Mt5DemoBroker

            if platform is None or approval is None:
                raise BrokerUnavailable("No current Demo execution authorization")
            if not platform.agent_bound(workspace.user_id, approval.device_id, datetime.now(UTC)):
                raise BrokerUnavailable("Approved Demo host is not reporting")
            grant = workspace.demo_session_grant()
            return Mt5DemoBroker(
                workspace.demo_state_path(), DemoCommands(platform.open, workspace.user_id),
                approval, approval.device_id, datetime.now(UTC),
                session_id=grant.session_id if grant else None,
                owner_daily_loss=workspace.owner_daily_loss,
            )
        path = workspace.mt5_account_path()
        if not path.exists():
            raise BrokerUnavailable(
                "No MT5 account export has been written into this account's workspace by its "
                "own agent."
            )
        return Mt5LocalReadOnlyBroker(path)
    return None


def broker_first_execution_approval(
    workspace: Workspace, platform: Store, now: datetime,
):
    """A fresh, device-bound operator approval separate from monitoring."""
    approval = workspace.broker_first_execution_approval()
    if approval is None or not platform.agent_bound(workspace.user_id, approval.device_id, now):
        return None
    store = workspace.store()
    if store.connection().get("kind") != "MT5_LOCAL":
        return None
    try:
        demo = workspace.demo_approval()
        if demo is not None and workspace.demo_state_path().exists():
            from app.platform.demo_bridge import DemoCommands, Mt5DemoBroker

            if (not demo.current(now) or demo.device_id != approval.device_id
                or demo.user_id != workspace.user_id):
                return None
            observed = Mt5DemoBroker(
                workspace.demo_state_path(), DemoCommands(platform.open, workspace.user_id),
                demo, approval.device_id, now,
            )
        else:
            observed = Mt5LocalReadOnlyBroker(workspace.mt5_account_path())
        account, spec = observed.account(), observed.spec()
    except (BrokerUnavailable, ExecutionNotAuthorized, OSError, ValueError):
        return None
    if (account.login_masked != approval.account_masked
        or account.server != approval.server or spec.symbol != approval.symbol
        or not timedelta(0) <= now - account.read_at_utc <= timedelta(seconds=60)):
        return None
    return approval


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
) -> None:
    """Record one alert if the user opted this kind in, and deliver it.

    Delivery goes to the record-only channel, which is the whole point: the
    alert is durable and nothing is sent anywhere. Enabling a sending channel
    is a separate decision, not a side effect of opting in.
    """
    if not alerting.opted_in(settings, kind):
        return
    alert_id = outbox.record(
        user_id=user_id, kind=kind, dedupe_key=dedupe_key, subject=subject,
        detail=detail, now=now, context=context,
    )
    if alert_id is None:
        return
    delivery = outbox.deliver(alert_id, alerting.RecordOnlyChannel())
    if settings.get("mobile:opted_in") == "ON" and settings.get("mobile:id_hash"):
        try:
            alerting.MobileOutbox(outbox._connect).prepare(
                user_id, alert_id, kind, subject, now,
            )
        except Exception:  # noqa: BLE001 - push preparation never changes a trading outcome
            pass
    if recorded is not None:
        recorded.append({"id": alert_id, "kind": kind, "delivery": delivery})


def _closure_alerts(
    outbox: alerting.Outbox,
    store: ExecStore,
    *,
    user_id: str,
    settings: dict[str, str],
    now: datetime,
    recorded: list[dict],
) -> None:
    """Alerts for positions the broker closed, read from the ledger itself.

    Derived from stored rows rather than from a message, so an alert exists
    only where a closed order exists. The outbox's own uniqueness is what keeps
    one closure to one alert across restarts and repeated passes.
    """
    for row in store.orders(50):
        if row["status"] != "CLOSED" or not row["exit_reason"]:
            continue
        target = row["exit_reason"] == "TP"
        kind = "POSITION_CLOSED_TARGET" if target else "POSITION_CLOSED_STOP"
        record(
            outbox,
            user_id=user_id,
            settings=settings,
            kind=kind,
            dedupe_key=f"close:{row['intent_id']}",
            subject=f"{row['timeframe']} {row['direction']} closed {row['exit_reason']}",
            detail=(
                f"{row['direction']} {row['lot']} lot closed at {row['exit_price']} "
                f"({row['exit_reason']}), net {row['net']}."
            ),
            now=now,
            context={
                "intent_id": row["intent_id"],
                "timeframe": row["timeframe"],
                "net": row["net"],
                "account_mode": row["account_mode"],
            },
            recorded=recorded,
        )


def observe(
    *,
    platform: Store,
    workspace: Workspace,
    timeframe: str,
    raw_evidence: bytes,
    source: Source,
    now: datetime | None = None,
    history: str | None = None,
    attestation_id: str | None = None,
) -> dict:
    """One automatic observation of one completed candle. Safe to repeat.

    Repeating it is safe because every durable step is claimed: the capture
    challenge is single use, the evidence digest and nonce are unique, the
    cycle is claimed under the deduplication watermark, and the automatic
    execution attempt is claimed per `(timeframe, completed bar)`.
    """
    moment = now or datetime.now(UTC)
    user_id = workspace.user_id
    settings = platform.settings(user_id)
    outbox = alerting.Outbox(platform.open)
    recorded: list[dict] = []
    result: dict = {
        "timeframe": timeframe,
        "provenance": source.provenance,
        "observed_at_utc": moment.isoformat(),
        "alerts": recorded,
    }

    if not monitoring_enabled(settings, timeframe):
        result["state"] = "MONITORING_OFF"
        result["detail"] = (
            f"Automatic {timeframe} monitoring is switched off for this account. "
            "Nothing was read, written or decided."
        )
        return result

    policy = workspace.policy(timeframe)
    if policy is None or not policy.valid_from_utc <= moment <= policy.valid_until_utc:
        result["state"] = "NOT_APPROVED"
        result["detail"] = (
            f"No current {timeframe} approval for this account. UTC/DST, source rights, "
            "freshness and price policy are unapproved, so no candle may be verified."
        )
        record(
            outbox, user_id=user_id, settings=settings, kind="MONITORING_DEGRADED",
            dedupe_key=f"unapproved:{timeframe}:{completed_bar(moment, timeframe).isoformat()}",
            subject=f"{timeframe} monitoring is blocked",
            detail=result["detail"], now=moment, recorded=recorded,
        )
        return result

    journal = workspace.journal(timeframe)
    try:
        evidence, previous = accept_evidence(
            journal, raw_evidence, timeframe, scope=(policy.server, policy.symbol)
        )
    except EvidenceRefused as refusal:
        result["state"] = "EVIDENCE_REFUSED"
        result["status"] = refusal.status
        result["detail"] = refusal.reason
        record(
            outbox, user_id=user_id, settings=settings, kind="MONITORING_DEGRADED",
            dedupe_key=f"refused:{timeframe}:{moment.isoformat()}",
            subject=f"{timeframe} capture refused",
            detail=refusal.reason, now=moment, recorded=recorded,
        )
        return result

    if history is not None:
        try:
            if not attestation_id:
                raise HistoryRefused("device-bound history attestation required")
            bars = parse_history(history, policy=policy)
            last = bars[-1]
            if (last.bar_open_server != evidence.closed_open_server
                or any(getattr(last, name) != getattr(evidence, name)
                       for name in ("open", "high", "low", "close"))):
                raise HistoryRefused("history disagrees with the challenged capture")
            imported = bootstrap(
                journal, history, policy=policy,
                attestation_id=f"agent:{attestation_id}", now=moment,
            )
            result["history"] = {
                "bars_read": imported.bars_read, "bars_written": imported.bars_written,
            }
        except HistoryRefused as refusal:
            journal.invalidate_source()
            result["state"] = "HISTORY_REFUSED"
            result["detail"] = str(refusal)[:200]
            return result

    stale = broker_freshness(evidence, policy, moment)
    if capture_lower_bound(evidence) is None or stale:
        # Observable, and not a decision. A capture that cannot be shown fresh
        # never reaches the comparison, the cycle or the executor.
        journal.set_running(False)
        result["state"] = "EVIDENCE_NOT_FRESH"
        result["detail"] = stale or "Capture observation unbound"
        record(
            outbox, user_id=user_id, settings=settings, kind="MONITORING_DEGRADED",
            dedupe_key=f"stale:{timeframe}:{evidence.closed_open_server.isoformat()}",
            subject=f"{timeframe} capture is not fresh",
            detail=result["detail"], now=moment, recorded=recorded,
        )
        return result

    # The user's switch is the authorization to observe, and the approval bounds
    # how long one observation stays current. Refreshing the session here is
    # what lets the comparison reserve an alert for a new candle.
    journal.set_running(True, moment, policy.max_monitor_gap_seconds)
    new_candle = previous is None or evidence.closed_open_server > previous.closed_open_server

    if source.provenance == LIVE:
        other = workspace.policy("H1" if timeframe == "M15" else "M15")
        if (not policy.monitoring_session_id
            or policy.max_session_provider_requests is None
            or (other is not None and other.valid_from_utc <= moment <= other.valid_until_utc
                and monitoring_enabled(settings, other.timeframe)
                and (other.monitoring_session_id != policy.monitoring_session_id
                     or other.max_session_provider_requests != policy.max_session_provider_requests))):
            journal.set_running(False)
            result["state"] = "SESSION_NOT_APPROVED"
            result["detail"] = "No shared, bounded owner-approved M15/H1 provider session."
            return result
        if not platform.spend(user_id, f"monitor-session:{policy.monitoring_session_id}",
                              policy.max_session_provider_requests, timedelta(hours=8), moment):
            journal.set_running(False)
            result["state"] = "SESSION_BUDGET_EXHAUSTED"
            result["detail"] = "The total approved provider budget is spent; no request was made."
            return result

    if source.provenance != "MT5_BROKER" and not platform.spend(
        user_id, ANALYSIS_BUCKET, ANALYSIS_BUDGET, ANALYSIS_WINDOW, moment
    ):
        journal.set_running(False)
        result["state"] = "BUDGET_EXHAUSTED"
        result["detail"] = (
            "This account has reached its hourly analysis budget. No market-data request "
            "was made and no decision was produced."
        )
        return result

    view = check(
        journal,
        new_candle_event=new_candle,
        policy_source=lambda: policy,
        gateway=source.gateway,
        market_data_provenance=source.provenance,
        broker_first=source.provenance == "MT5_BROKER",
    )
    result["decision"] = _decision(view, source.provenance)

    bar = completed_bar(moment, timeframe)
    try:
        cycle = run_cycle(journal, lambda: policy, bar_open_utc=bar)
    except CandleMismatch as refusal:
        # The boundary moved between the capture and the cycle. Nothing was
        # claimed or recorded for either candle; the next pass takes the new one.
        result["state"] = "BOUNDARY_MOVED"
        result["detail"] = refusal.reason
        return result
    result["cycle"] = cycle

    if cycle["verification"] not in ("VERIFIED", "BROKER_VERIFIED"):
        record(
            outbox, user_id=user_id, settings=settings, kind="MONITORING_DEGRADED",
            dedupe_key=f"cycle:{timeframe}:{bar.isoformat()}:{cycle['verification']}",
            subject=f"{timeframe} cycle is {cycle['verification']}",
            detail=f"{cycle['verification']}: {cycle['reason']}", now=moment,
            context={"bar_open_utc": bar.isoformat()}, recorded=recorded,
        )
    elif cycle["verification"] == "VERIFIED" and cycle["direction"] in ("BUY", "SELL"):
        record(
            outbox, user_id=user_id, settings=settings, kind="SIGNAL_ELIGIBLE",
            dedupe_key=f"signal:{timeframe}:{bar.isoformat()}",
            subject=f"{timeframe} {cycle['direction']} verified",
            detail=(
                f"A verified {cycle['direction']} decision was recorded for the completed "
                f"{timeframe} candle {bar.isoformat()}."
            ),
            now=moment,
            context={
                "bar_open_utc": bar.isoformat(),
                "direction": cycle["direction"],
                "provenance": source.provenance,
            },
            recorded=recorded,
        )

    # The execution pass judges freshness, the session and every risk gate
    # against the clock as it is *now*, not as it was when the request arrived:
    # the comparison above took real time, and a decision generated during it
    # would otherwise look future dated to the revalidation.
    execution_now = max(moment, datetime.now(UTC))
    result["execution"] = (
        {"state": "MONITORING_ONLY", "detail": "Separate Demo execution approval absent or expired."}
        if source.provenance == "MT5_BROKER" and broker_first_execution_approval(
            workspace, platform, execution_now
        ) is None else _execute(
            platform=platform, workspace=workspace, journal=journal, policy=policy,
            outbox=outbox, settings=settings, user_id=user_id,
            now=execution_now, recorded=recorded,
        )
    )
    result["state"] = "OBSERVED"
    return result


def _decision(view: dict, provenance: str) -> dict:
    """What the comparison concluded, with its data provenance beside it.

    The provenance travels with the decision everywhere it is reported, so a
    synthetic observation can never be read as a real one.
    """
    decision = view.get("decision") or {}
    return {
        "verification": view.get("verification"),
        "reason": view.get("reason"),
        "direction": decision.get("direction"),
        "entry": decision.get("entry"),
        "bar_open_utc": decision.get("latest_observation"),
        "generated_at_utc": decision.get("generated_at"),
        "quote_eligibility": view.get("quote_eligibility"),
        "alert": view.get("alert"),
        "market_data_provenance": provenance,
    }


def _execute(
    *,
    platform: Store,
    workspace: Workspace,
    journal: Journal,
    policy: ApprovedPolicy,
    outbox: alerting.Outbox,
    settings: dict[str, str],
    user_id: str,
    now: datetime,
    recorded: list[dict],
) -> dict:
    """One automatic execution pass for this account, and the alerts it earns."""
    store = workspace.store()
    try:
        # The account's own book, not the observed timeframe's: exposure,
        # concurrency and settlement are account-wide.
        broker = broker_for(workspace, store, workspace.ledger_journal(), platform)
    except BrokerUnavailable as exc:
        return {"state": "BROKER_UNAVAILABLE", "detail": str(exc)[:300], "timeframes": {}}
    outcome = auto_tick(
        store=store,
        broker=broker,
        journals=workspace.journals(),
        policies=workspace.policies(),
        now=now,
        broker_first_approval=(broker_first_execution_approval(workspace, platform, now)
                               if os.environ.get(MARKET_DATA_ENV) == BROKER else None),
    )
    _ = policy
    if store.killed():
        record(
            outbox, user_id=user_id, settings=settings, kind="KILL_SWITCH_ENGAGED",
            dedupe_key=f"kill:{now.date().isoformat()}",
            subject="The kill switch is engaged",
            detail="No new automatic entry will be sent while the kill switch is engaged.",
            now=now, recorded=recorded,
        )
    for timeframe, frame in (outcome.get("timeframes") or {}).items():
        if frame.get("state") != "ATTEMPTED":
            continue
        # `OPEN` is the ledger's own word for an entry the broker's book
        # confirmed. Anything else -- blocked by a gate, rejected, refused by
        # the adapter, or an outcome that is not yet known -- is a rejection
        # as far as the account holder is concerned, and is reported as one.
        opened = frame.get("outcome") == "OPEN"
        record(
            outbox, user_id=user_id, settings=settings,
            kind="EXECUTION_FILLED" if opened else "EXECUTION_REJECTED",
            dedupe_key=f"exec:{frame.get('intent_id') or timeframe}:{frame.get('outcome')}",
            subject=f"{timeframe} automatic entry {frame.get('outcome')}",
            detail=str(frame.get("detail") or frame.get("outcome"))[:500],
            now=now,
            context={"timeframe": timeframe, "intent_id": frame.get("intent_id")},
            recorded=recorded,
        )
    _closure_alerts(
        outbox, store, user_id=user_id, settings=settings, now=now, recorded=recorded
    )
    _risk_alerts(
        outbox, store, user_id=user_id, settings=settings, now=now, recorded=recorded
    )
    _ = platform
    return outcome


def _risk_alerts(
    outbox: alerting.Outbox,
    store: ExecStore,
    *,
    user_id: str,
    settings: dict[str, str],
    now: datetime,
    recorded: list[dict],
) -> None:
    """One alert per trading day on which a daily risk limit actually bound."""
    summary = day_summary(store, now)
    exec_settings = store.settings().effective("M15")
    realized = Decimal(summary["realized"])
    day = trading_day(now).isoformat()
    if summary["entries"] >= exec_settings.max_trades_per_day:
        record(
            outbox, user_id=user_id, settings=settings, kind="RISK_LIMIT_REACHED",
            dedupe_key=f"risk:trades:{day}",
            subject="The daily entry limit is reached",
            detail=(
                f"{summary['entries']} of {exec_settings.max_trades_per_day} entries have been "
                f"made on {day}. No further automatic entry will be planned today."
            ),
            now=now, context={"trade_day": day}, recorded=recorded,
        )
    if realized < 0:
        record(
            outbox, user_id=user_id, settings=settings, kind="RISK_LIMIT_REACHED",
            dedupe_key=f"risk:loss:{day}",
            subject="The account is down on the day",
            detail=(
                f"Realized {realized} on {day}. The daily loss limit of "
                + (f"{exec_settings.daily_loss_limit_usd} USD"
                   if exec_settings.daily_limit_unit == "USD"
                   else f"{exec_settings.daily_loss_limit_pct}%")
                + " is enforced by the entry gates."
            ),
            now=now, context={"trade_day": day, "realized": str(realized)}, recorded=recorded,
        )
