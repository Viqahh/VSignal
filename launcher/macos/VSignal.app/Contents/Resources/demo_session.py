"""Owner-operated, time-bounded MT5 Demo execution sessions (Phase 4B-2, P4 extension).

Run by the VSignal.app launcher, never by the website:

    demo_session.py authorize JSON | revoke-policy | eligibility
                    | summary | start [--minutes N] | arm | pause | resume | resolve INTENT
                    | end [--reason R] | watch | status

Authorization model (one owner policy per account, one narrower session):
- `authorize` writes `demo-execution-policy.json` (0600) for the selected account, from the
  owner's own native confirmation, and only from that account's own fresh terminal book: a
  Demo account, the enrolled host, the bound login, server and symbol, and the capabilities
  execution needs. At most 31 days. Nothing renews it and no route writes it. The terminal's
  one EA stays a reader; its trader worker exists only between `start` and `end`.
- `start` checks the policy, the enrolled host and the Demo book (flat, or holding only
  positions the ledger already reconciled), registers an independent launchd cutoff and
  confirms it reports OK, and only then writes the session grant (engine copy, host copy)
  and the two existing approvals it derives, each narrowed to the session.
- `arm` is the last step of the same confirmation: it reconciles against the broker's book,
  releases this account's kill switch and arms entries through the page's own rule. A
  restart engages the kill switch again and nothing but the owner's `resume` re-arms.
- Sending still needs the derived build (`capability.py`) and a send-enabled EA.
- `watch` pauses entries when the engine, host or terminal is lost; `end` and the cutoff
  remove every grant and the EA's session file, re-engage the kill switch and disarm.
  Positions, claims and uncertain intents are never touched or forgotten.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import secrets
import sqlite3
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readonly_session as rs  # noqa: E402  (shared identity, ledger and launchd helpers)
from readonly_session import Refused  # noqa: E402

LABEL = "com.vsignal.demo-session"
SESSION_MAX_MINUTES = 1440  # the owner chooses, at most 24 h; nothing renews a session
POLICY_MAX_DAYS = 31
LOST_AFTER_SECONDS = 180
UNKNOWN_FOR = timedelta(minutes=15)  # before the owner may settle an outcome by hand
# STARTING: cutoff registered, no grant yet, zero send authority. A start that
# has not finished within this bound is ended by the cutoff itself.
STARTUP_SECONDS = 120


def record_path() -> Path:
    return rs.support() / "demo-session.json"


def ledger_path() -> Path:
    return rs.support() / "demo-sessions.jsonl"


def plist_path() -> Path:
    return Path(os.environ.get("VSIGNAL_LAUNCH_AGENTS")
                or Path.home() / "Library/LaunchAgents") / f"{LABEL}.plist"


def log_path() -> Path:
    return rs.state_dir() / "logs/demo-session.log"


def host_grant_path() -> Path:
    return rs.agent_dir() / "demo-execution-session.json"


def terminal_session_path() -> Path | None:
    files = os.environ.get("VSIGNAL_MT5_FILES", "")
    return Path(files) / "VSignalDemoSession.txt" if files else None


def workspace_of(user: str):
    from app.platform.identity import Principal
    from app.platform.workspace import Workspace

    return Workspace.of(Principal(user_id=user, kind="SESSION", email=""))


def grant_files(ws) -> tuple[Path, ...]:
    """Every file a session writes: execution grants and its M15/H1 monitoring approvals."""
    mirror = rs.agent_dir() / "approvals"
    return (ws.demo_session_grant_path(), host_grant_path(), ws.demo_approval_path(),
            ws.broker_first_execution_path(), ws.policy_path("M15"), ws.policy_path("H1"),
            mirror / "approval-M15.json", mirror / "approval-H1.json")


def lock_path() -> Path:
    """Beside the host's grant copy: the host takes the same lock before it writes the
    EA's session file (mt5/demo_terminal.py), so no stale copy can land after a
    Pause, End or cutoff has finished."""
    return host_grant_path().with_suffix(".lock")


@contextlib.contextmanager
def session_lock():
    """Start, pause, end, the cutoff and the host's EA-file writes never interleave."""
    lock_path().parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path(), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def append_ledger(record: dict) -> None:
    with open(ledger_path(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, default=str) + "\n")
    os.chmod(ledger_path(), 0o600)


def policy_for(user: str, device: str, now):
    ws = workspace_of(user)
    policy = ws.demo_execution_policy()
    if policy is None:
        raise Refused("no owner Demo authorization exists for this account")
    if not policy.current(now):
        raise Refused("owner Demo authorization has expired")
    if policy.device_id != device:
        raise Refused("the Demo execution policy is bound to another host")
    if policy.account_binding != os.environ.get("VSIGNAL_MT5_DEMO_BINDING"):
        raise Refused("the Demo execution policy is bound to another account")
    return ws, policy


# --- the owner's policy, one per account ----------------------------------------

def book_of(now) -> dict:
    """The selected account's own fresh terminal book, whatever it holds."""
    return rs.fresh_book(now, flat=False)


def eligibility(book: dict | None) -> list[str]:
    """What this account's terminal lacks for Demo execution, in the order to fix it.
    Capabilities the terminal reported, never a list of brokers."""
    from app.local_gold_broker import BrokerUnavailable
    from app.platform.demo_bridge import DemoState, demo_order_rules

    if book is None:
        return ["TERMINAL_NOT_FRESH"]
    try:
        state = DemoState.model_validate(book)
    except ValueError:
        return ["NOT_DEMO" if book.get("is_demo") is not True else "BOOK_INVALID"]
    spec, found = state.symbol_spec, []
    if state.currency != "USD" or (spec.profit_currency or "USD") != "USD":
        found.append("CURRENCY_NOT_USD")
    elif spec.tick_value is not None and spec.tick_size is not None and abs(
            spec.tick_value - spec.contract_size * spec.tick_size) > (
            spec.contract_size * spec.tick_size / 100):
        found.append("TICK_VALUE_MISMATCH")
    if spec.margin_per_lot is None:
        found.append("MARGIN_UNKNOWN")
    if not spec.sessions:
        found.append("SESSIONS_UNKNOWN")
    try:
        demo_order_rules(book["symbol_spec"])
    except (BrokerUnavailable, ValueError):
        found.append("FILLING_OR_EXECUTION_MODE")
    return found


FIELD = {"max_lot": "maximum lot (greater than 0, up to 10)",
         "max_spread": "maximum spread (greater than 0)", "max_concurrent": "concurrent positions (1–2)",
         "max_session_minutes": "session duration (1–1440 minutes)",
         "max_trades_per_day": "entries per day (1–50)",
         "max_exposure_lots": "total lots (greater than 0, up to 100)",
         "max_cash_loss_per_order": "loss per order (greater than 0)",
         "max_daily_loss": "daily loss (greater than 0)", "timeframes": "timeframe"}


def authorize(request: dict) -> dict:
    """The owner's native confirmation becomes this account's policy. Places no order."""
    import workers
    from app.platform.demo_bridge import DemoExecutionPolicy

    numbers = ("max_lot", "max_spread", "deviation", "max_cash_loss_per_order", "max_daily_loss",
               "max_exposure_lots", "commission_per_lot")
    integers = ("max_concurrent", "max_session_minutes", "max_trades_per_day", "valid_days")
    if set(request) != {*numbers, *integers, "timeframes", "allow_unprotected"}:
        raise Refused("authorization settings are incomplete")
    try:
        value = {name: Decimal(str(request[name])) for name in numbers}
        whole = {name: int(request[name]) for name in integers}
    except (InvalidOperation, ValueError, TypeError):
        raise Refused("one or more numbers are invalid") from None
    if not all(item.is_finite() for item in value.values()) or not (
            0 <= value["commission_per_lot"] <= 1000) or value["deviation"] < 0:
        raise Refused("one or more numbers are invalid")
    if not 1 <= whole["valid_days"] <= POLICY_MAX_DAYS:
        raise Refused(f"authorization term 1–{POLICY_MAX_DAYS} days")
    if not 1 <= whole["max_session_minutes"] <= SESSION_MAX_MINUTES:
        raise Refused("session duration must be 1 minute to 24 hours")
    with session_lock():
        if record_path().exists() or plist_path().exists():
            raise Refused("end the active Demo session first")
        user, device = rs.bound_user()
        now = rs.now_utc().replace(microsecond=0)
        book = book_of(now)
        lacking = eligibility(book)
        if lacking:
            raise Refused("account requirements not met: " + ", ".join(lacking))
        if book["margin_mode"] != 2 and whole["max_concurrent"] > 1:
            raise Refused("netting account: at most one position")
        spec = book["symbol_spec"]
        step, least = Decimal(spec["volume_step"]), Decimal(spec["volume_min"])
        if value["max_lot"] < least or value["max_lot"] % step != 0:
            raise Refused(f"maximum lot must be a multiple of {step} and at least {least}")
        points = value["deviation"] / Decimal(spec["point"])
        if points != points.to_integral_value() or points > 1000:
            raise Refused(f"price tolerance must be a multiple of {spec['point']}, at most "
                          f"{1000 * Decimal(spec['point'])}")
        server, symbol = rs.identity()
        try:
            policy = DemoExecutionPolicy(
                scope="DEMO_EXECUTION_POLICY", user_id=user, device_id=device,
                account_binding=book["account_binding"], account_masked=book["login_masked"],
                server=server, symbol=symbol,
                broker_utc_offset_seconds=book["broker_utc_offset_seconds"],
                review_id=f"OWNER-{now:%Y%m%dT%H%M%SZ}", valid_from_utc=now,
                valid_until_utc=now + timedelta(days=whole.pop("valid_days")),
                timeframes=tuple(request["timeframes"]), max_lot=value["max_lot"],
                max_spread=value["max_spread"], max_deviation_points=int(points),
                max_cash_loss_per_order=value["max_cash_loss_per_order"],
                max_daily_loss=value["max_daily_loss"],
                max_exposure_lots=value["max_exposure_lots"],
                allow_unprotected=request["allow_unprotected"] is True, **whole)
        except ValueError as failure:
            raise Refused("invalid limits: " + ", ".join(sorted(
                {FIELD.get(str(item["loc"][0]) if item["loc"] else "", "term or timeframe")
                 for item in failure.errors()}))) from None
        ws = workspace_of(user)
        remember(ws, "REPLACED")
        # Only facts for the reader: no order-capable EA is in the terminal outside a session.
        workers.configure(
            binding=policy.account_binding, login=os.environ["VSIGNAL_MT5_DEMO_LOGIN"],
            server=server, symbol=symbol, offset=policy.broker_utc_offset_seconds,
            commission=str(value["commission_per_lot"]))
        rs.replace_private(ws.demo_execution_policy_path(), policy.model_dump_json())
        append_policy({"event": "AUTHORIZED", "commission_per_lot": str(value["commission_per_lot"]),
                       **json.loads(policy.model_dump_json())})
    return {"review_id": policy.review_id, "valid_until_utc": policy.valid_until_utc.isoformat()}


def append_policy(entry: dict) -> None:
    path = rs.support() / "demo-policies.jsonl"
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, default=str) + "\n")
    os.chmod(path, 0o600)


def remember(ws, event: str) -> None:
    """The policy about to be replaced or ended stays in the ledger, whole."""
    path = ws.demo_execution_policy_path()
    if path.exists():
        append_policy({"event": event, "at_utc": rs.now_utc().isoformat(),
                       "policy": path.read_text()})


def revoke_policy() -> dict:
    with session_lock():
        if record_path().exists():
            raise Refused("end the active Demo session first")
        ws = workspace_of(rs.bound_user()[0])
        # The policy is what lets the host report what happened to these after a session.
        if any(row["status"] in ("RESERVED", "UNCERTAIN", "OPEN")
               and row["account_mode"] == "MT5_DEMO" for row in ws.store().orders(500)):
            raise Refused("positions or Demo outcomes remain unreconciled")
        remember(ws, "REVOKED")
        ws.demo_execution_policy_path().unlink(missing_ok=True)
    return {"revoked": True}


def wanted_frames(ws, policy) -> tuple[str, ...]:
    frames = tuple(tf for tf in ws.store().settings().auto_timeframes if tf in policy.timeframes)
    if not frames:
        raise Refused("selected timeframe is not included in owner authorization")
    return frames


def ea_problem(book: dict, trading: bool = False) -> str:
    """Why the one EA, or with `trading` its trader worker, cannot serve this account now."""
    import workers

    problem = workers.hub_problem()
    if problem:
        return problem
    seen = workers.report("trader") if trading else workers.report("hub")
    if not trading and workers.outdated():
        return "HUB_OUTDATED"
    if trading and not (seen.get("ea") or {}).get("order_code"):
        return "TRADER_NOT_UP"
    if (seen.get("ea") or {}).get("algo_allowed") is not True:
        return "ALGO_TRADING_OFF"
    if book["symbol_spec"].get("trade_allowed") is not True:
        return "SYMBOL_NOT_TRADABLE"
    return ""


def book_problem(ws, book: dict) -> str:
    """Whether what the broker holds is exactly what the ledger knows. Reads only."""
    from app.local_gold_mt5_exec import VSIGNAL_MAGIC, intent_comment

    orders = ws.store().orders(500)
    if any(row["status"] in ("RESERVED", "UNCERTAIN") for row in orders):
        return "UNRESOLVED_ORDER"
    known = {intent_comment(row["intent_id"]): row for row in orders if row["status"] == "OPEN"
             and row["account_mode"] == "MT5_DEMO"}
    seen = set()
    for position in book["positions"]:
        row = known.get(position["intent_comment"])
        if position["magic"] != VSIGNAL_MAGIC or row is None or row["ticket"] != position["ticket"]:
            return "FOREIGN_POSITION"
        seen.add(position["intent_comment"])
    return "" if seen == set(known) else "LEDGER_POSITION_MISSING"


SETTING = {"timeframes": "timeframe", "max_concurrent": "concurrent position limit",
           "max_trades_per_day": "entries per day limit", "max_exposure_lots": "exposure limit",
           "manual_lot": "manual lot", "exit_mode": "entries without SL/TP"}


def settings_problem(ws, policy) -> str:
    """Saved settings wider than the owner's policy, named before anything starts."""
    from app.api.platform import settings_beyond

    frames = wanted_frames(ws, policy)
    body = ws.store().settings().model_copy(update={"auto_timeframes": frames})
    beyond = settings_beyond(body, policy, policy)
    if beyond:
        return ("website settings exceed Demo authorization: " + ", ".join(SETTING[n] for n in beyond)
                + ". Reduce them in Auto Trading, then save")
    return loss_problem(ws, policy, frames)


def loss_problem(ws, policy, frames) -> str:
    """A timeframe whose every entry the owner's cash limit per order would refuse.

    The same sum the entry is judged on, with the terminal's own contract, point and
    commission. A lot that depends on the account at entry time cannot be checked here.
    """
    from decimal import Decimal

    from app.platform.demo_bridge import order_loss

    import workers

    try:  # the terminal's own book, as readiness reads it
        spec = json.loads((workers.files() / "VSignalDemoState.json").read_text())["symbol_spec"]
        contract, point = Decimal(spec["contract_size"]), Decimal(spec["point"])
        commission = Decimal(spec["commission_per_lot"])
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
        return ""
    settings = ws.store().settings()
    found = []
    for frame in frames:
        plan = settings.effective(frame)
        if plan.lot_mode != "MANUAL" or plan.exit_mode == "NONE":
            continue
        total, how = order_loss(Decimal(str(plan.sl_distance)), plan.manual_lot, policy,
                                contract, point, commission)
        if total > policy.max_cash_loss_per_order:
            found.append(f"{frame} blocked: planned loss {how} > per-order limit "
                         f"{policy.max_cash_loss_per_order}")
    return "" if not found else ("; ".join(found) + ". Reduce the SL or lot for that timeframe on the "
                                 "website, or change Demo authorization")


def summary(minutes: int | None = None) -> dict:
    """What the owner confirms before Start. Reads only."""
    user, device = rs.bound_user()
    now = rs.now_utc()
    ws, policy = policy_for(user, device, now)
    minutes = min(minutes or policy.max_session_minutes, policy.max_session_minutes,
                  SESSION_MAX_MINUTES)
    settings = ws.store().settings()
    frames = wanted_frames(ws, policy)
    problem = settings_problem(ws, policy)
    if problem:
        raise Refused(problem)
    plans = [settings.effective(frame) for frame in frames]
    bare = any(plan.exit_mode == "NONE" for plan in plans)
    lot = {"MANUAL": f"manual {settings.manual_lot}", "RISK_PCT": "risk percentage"}.get(
        settings.lot_mode, f"automatic capital/{settings.equity_divisor}")
    text = (
        f"Account {policy.account_masked} · {policy.server} · {policy.symbol} (DEMO).\n"
        f"Victory AI may send Demo orders for eligible {', '.join(frames)} signals.\n"
        f"Lot {lot}, at most {policy.max_lot}. At most "
        f"{min(policy.max_concurrent, settings.max_concurrent)} concurrent positions. "
        f"Per-order loss at most {policy.max_cash_loss_per_order}, per day "
        f"{policy.max_daily_loss}. Spread at most {policy.max_spread}.\n"
        f"Re-entry after SL: {settings.reentry_mode}. 60-minute cooldown after TP. "
        f"Close after 24 hours: {'yes' if settings.close_after_24h else 'no'}.\n"
        + ("WARNING: NO SL/TP. The broker does not limit losses. Victory AI closes positions at the "
           "loss limit only while the Mac, host, and terminal are running.\n" if bare else "")
        + f"Ends automatically after {minutes} minutes; no automatic extension. On expiry, "
        "open positions are NOT closed. Results are not guaranteed. No real-money orders are sent.")
    ending = {"MONITORING": "Read-only monitoring session ended (M15/H1 remain observed by the Demo session).",
              "NOTIFICATIONS": "Notification permission that excludes Auto Trading ended; the ID and "
                               "phone receipt evidence remain saved."}
    first = [ending[item] for item in transition()]
    if first:
        text = "Before starting: " + " ".join(first) + "\n" + text
    return {"confirmation": text, "account": policy.account_masked, "server": policy.server,
            "symbol": policy.symbol, "timeframes": list(frames), "max_lot": str(policy.max_lot),
            "max_concurrent": policy.max_concurrent, "max_spread": str(policy.max_spread),
            "minutes": minutes, "policy_review_id": policy.review_id, "unprotected": bare}


def readiness() -> list[dict]:
    """Every condition between this account and a Demo session, with its state. Reads only."""
    steps, book = [], None

    def add(code: str, ok: bool, reason: str = "") -> bool:
        steps.append({"code": code, "ok": ok, "reason": reason})
        return ok

    now = rs.now_utc()
    try:
        user, device = rs.bound_user()
        add("HOST_ENROLLED", True)
    except Refused as refusal:
        add("HOST_ENROLLED", False, str(refusal))
        return steps
    try:
        book = book_of(now)
        add("TERMINAL_FRESH", True)
    except (Refused, OSError, ValueError, KeyError) as failure:
        add("TERMINAL_FRESH", False, str(failure) if isinstance(failure, Refused) else "")
    lacking = eligibility(book)
    add("CAPABLE", not lacking, ", ".join(lacking))
    ws = workspace_of(user)
    try:
        _, policy = policy_for(user, device, now)
        add("POLICY", True)
        problem = settings_problem(ws, policy)
        add("SETTINGS", not problem, problem)
    except Refused as refusal:
        add("POLICY", False, str(refusal))
    try:
        rs.owner_template()
        add("MONITORING_APPROVAL", True)
    except Refused as refusal:
        add("MONITORING_APPROVAL", False, str(refusal))
    if book is not None:
        problem = ea_problem(book)
        add("EA", not problem, problem)
        problem = book_problem(ws, book)
        add("RECONCILED", not problem, problem)
    return steps


def transition() -> list[str]:
    """What the owner's start will end first, in the order it happens. Reads only."""
    found = []
    if rs.session_path().exists():
        found.append("MONITORING")
    try:
        mobile = json.loads((rs.support() / "mobile-test.json").read_text())
    except (OSError, ValueError):
        mobile = {}
    if mobile and not mobile.get("beside_demo"):
        found.append("NOTIFICATIONS")
    return found


def start(minutes: int | None = None) -> dict:
    """Preflight and STARTING record under the lock; the cutoff is confirmed with the
    lock released (its own first pass takes it); grants are written under the lock
    again, only if this session is still the STARTING one."""
    import workers

    with session_lock():
        plan = _prepare(minutes)
    record = plan["record"]
    try:
        rs.register_job(LABEL, plist_path(), log_path(),
                        (Path(__file__).resolve(), Path(rs.__file__).resolve(),
                         Path(workers.__file__).resolve()))
    except Exception as failure:
        with session_lock():
            rs.unregister_job(LABEL, plist_path())
            record_path().unlink(missing_ok=True)
        raise Refused(f"cutoff not verified ({failure}); nothing was granted") from failure
    with session_lock():
        current = json.loads(record_path().read_text()) if record_path().exists() else {}
        if current.get("session_id") != record["session_id"] or current.get("phase") != "STARTING":
            raise Refused("the session was ended before its grants were written")
        # The cutoff is live: only now does any grant exist. All or nothing.
        try:
            for path, text in plan["files"]:
                rs.write_private(path, text, exclusive=True)
            record["phase"] = "ACTIVE"
            rs.write_private(record_path(), json.dumps(record))
            workers.enable("trader")
        except Exception as failure:
            _end("STARTUP_FAILED")
            raise Refused(f"grants could not be completed ({failure}); rolled back") from failure
        append_ledger({"event": "STARTED", **record})
        return record


def _prepare(minutes: int | None) -> dict:
    from app.platform.demo_bridge import (
        BrokerFirstExecutionApproval,
        DemoApproval,
        DemoSessionGrant,
    )

    user, device = rs.bound_user()
    now = rs.now_utc().replace(microsecond=0)
    ws, policy = policy_for(user, device, now)
    ceiling = min(policy.max_session_minutes, SESSION_MAX_MINUTES)
    minutes = ceiling if minutes is None else minutes
    if not 1 <= minutes <= ceiling:
        raise Refused(f"session length must be 1-{ceiling} minutes")
    if record_path().exists() or plist_path().exists():
        raise Refused("a Demo execution session or its cutoff already exists; end it first")
    if rs.session_path().exists():
        raise Refused("a read-only monitoring session is active; end it first")
    frames = wanted_frames(ws, policy)
    settings = ws.store().settings()
    bare = any(settings.effective(frame).exit_mode == "NONE" for frame in frames)
    if bare and not policy.allow_unprotected:
        raise Refused("settings without SL/TP are not included in owner authorization")
    for path in grant_files(ws):
        if path.exists():
            raise Refused(f"{path.name} already present; end the old session first")
    for name in ("demo-one-order-approval.json", "demo-transport-smoke-approval.json"):
        if (ws.root / name).exists():
            raise Refused(f"{name} present; a native session never runs beside it")
    book = book_of(now)
    if book["login_masked"] != policy.account_masked:
        raise Refused("the terminal account differs from the policy")
    if (book["server"], book["symbol_spec"]["symbol"], book["broker_utc_offset_seconds"]) != (
            policy.server, policy.symbol, policy.broker_utc_offset_seconds):
        raise Refused("the terminal server, symbol or clock differs from the policy")
    problem = (", ".join(eligibility(book)) or ea_problem(book) or book_problem(ws, book))
    if problem:
        raise Refused(problem)
    # The same separately authorized M15/H1 monitoring approvals a read-only
    # session uses, from the owner's template, for this session's window only.
    template = rs.owner_template()
    rs.checked_drift(template)
    end = now + timedelta(minutes=minutes)
    session_id = f"{now:%Y%m%dT%H%M%SZ}-{secrets.token_hex(4)}"
    grant = DemoSessionGrant(
        scope="DEMO_EXECUTION_SESSION", session_id=session_id,
        policy_review_id=policy.review_id, user_id=user, device_id=device,
        account_binding=policy.account_binding, server=policy.server, symbol=policy.symbol,
        valid_from_utc=now, valid_until_utc=end, timeframes=frames,
        max_lot=policy.max_lot, max_concurrent=policy.max_concurrent, allow_unprotected=bare,
    )
    if not grant.within(policy):
        raise Refused("the session would be wider than the policy")
    review = f"session-{session_id}"
    approval = DemoApproval(
        user_id=user, device_id=device, account_binding=policy.account_binding,
        server=policy.server, symbol=policy.symbol,
        broker_utc_offset_seconds=policy.broker_utc_offset_seconds, review_id=review,
        valid_until_utc=end, max_lot=policy.max_lot,
        max_deviation_points=policy.max_deviation_points, max_spread=policy.max_spread,
    )
    broker_first = BrokerFirstExecutionApproval(
        user_id=user, device_id=device, account_masked=policy.account_masked,
        server=policy.server, symbol=policy.symbol, timeframes=frames,
        target="MT5_DEMO", review_id=review, valid_from_utc=now, valid_until_utc=end,
        max_lot=policy.max_lot, max_concurrent=policy.max_concurrent,
    )
    monitoring = rs.monitoring_policies(template, session_id, now, end, grant.timeframes)
    record = {"scope": "DEMO_EXECUTION", "phase": "STARTING", "session_id": session_id,
              "user_id": user, "device_id": device, "policy_review_id": policy.review_id,
              "started_utc": now.isoformat(), "valid_from_utc": now.isoformat(),
              "deadline_utc": end.isoformat()}
    rs.write_private(record_path(), json.dumps(record), exclusive=True)
    # Written in this order; the session grant last, so a partial set never sends.
    files = [(ws.policy_path(tf), model.model_dump_json()) for tf, model in monitoring.items()]
    files += [(ws.demo_approval_path(), approval.model_dump_json()),
              (ws.broker_first_execution_path(), broker_first.model_dump_json()),
              (host_grant_path(), grant.model_dump_json()),
              (ws.demo_session_grant_path(), grant.model_dump_json())]
    return {"record": record, "files": files}


# --- arming: the last step of the owner's own start or resume ---------------------

def principal_of(user: str):
    from app.platform.identity import Principal, Store

    store = Store(rs.state_dir() / "platform.db")
    with store.open() as db:
        row = db.execute("SELECT owner_id FROM broker_accounts WHERE id=?", (user,)).fetchone()
    return store, Principal(user_id=user, kind="SESSION", email="",
                            owner_id=row[0] if row else user)


def arm(wait: int = 90) -> dict:
    """Reconcile against the broker's own book, then release this account's kill switch and
    arm entries through the page's own rule. Anything unclear disarms and refuses."""
    from fastapi import HTTPException

    from app.api import platform as api
    from app.platform.demo_bridge import DemoCommands, Mt5DemoBroker
    from app.platform.workspace import MONITORING_KEY

    with session_lock():
        if not record_path().exists():
            raise Refused("no Demo execution session is active")
        entry = json.loads(record_path().read_text())
    ws = workspace_of(entry["user_id"])
    grant = ws.demo_session_grant()
    reason = unsafe(entry)
    if reason or grant is None or grant.entries_paused:
        raise Refused(reason or "entries are paused")
    store, who = principal_of(entry["user_id"])
    ledger = ws.store()
    if ledger.connection().get("kind") != "MT5_LOCAL":
        ledger.set_connection({"kind": "MT5_LOCAL", "connected_utc": rs.now_utc().isoformat()})
    problem = "host has not sent an account book"
    for _ in range(wait):
        try:
            now = rs.now_utc()
            approval = ws.demo_approval()
            if approval is None or not record_path().exists():
                problem = "session ended during startup"
                break
            if not store.agent_bound(who.user_id, approval.device_id, now):
                raise Refused("host has not reported")
            observed = Mt5DemoBroker(ws.demo_state_path(),
                                     DemoCommands(store.open, who.user_id), approval,
                                     approval.device_id, now)
            problem = book_problem(ws, observed._data) or ea_problem(book_of(now), True)
        except Exception as failure:  # noqa: BLE001 - not established yet
            problem = str(failure)[:200]
        if not problem:
            break
        time.sleep(1)
    if problem:
        raise Refused(f"account cannot yet be reconciled: {problem}")
    with session_lock():
        current = json.loads(record_path().read_text()) if record_path().exists() else {}
        if current.get("session_id") != entry["session_id"]:
            raise Refused("the session was ended before it was armed")
        ledger.set_killed(False)
        try:
            api.apply_exec_settings(store, who, ws, ledger.settings().model_copy(update={
                "mode": "MT5_DEMO", "auto_execute": True,
                "auto_timeframes": tuple(grant.timeframes)}))
        except HTTPException as refusal:
            _disarm(ledger)
            raise Refused(f"settings refused: {refusal.detail}") from None
        except BaseException:
            _disarm(ledger)
            raise
        store.set_setting(who.user_id, "exec:paused", "OFF")
        for frame in grant.timeframes:
            store.set_setting(who.user_id, f"{MONITORING_KEY}:{frame}", "ON")
        current["armed_utc"] = rs.now_utc().isoformat()
        current.pop("paused_reason", None)
        rs.replace_private(record_path(), json.dumps(current))
        append_ledger({"event": "ARMED", "session_id": entry["session_id"],
                       "at_utc": current["armed_utc"]})
    return {"session_id": entry["session_id"], "armed": True}


def _disarm(ledger) -> None:
    ledger.set_killed(True)
    ledger.save_settings(ledger.settings().model_copy(
        update={"mode": "DISABLED", "auto_execute": False}))


def resume() -> dict:
    set_paused(False)
    try:
        return arm()
    except BaseException:
        set_paused(True, "RESUME_REFUSED")
        raise


def resolve(intent: str) -> dict:
    """The owner checked MetaTrader: an outcome still unknown becomes "not placed".

    Only when the broker's own complete history since the command shows no position and no
    deal for it, it is old enough that none can still arrive, and nothing is in flight.
    """
    from app.local_gold_mt5_exec import intent_comment
    from app.platform.demo_bridge import DemoCommands
    from app.platform.identity import Store

    user, _ = rs.bound_user()
    ws, now = workspace_of(user), rs.now_utc()
    row = next((r for r in ws.store().orders(500) if r["intent_id"] == intent), None)
    if row is None or row["status"] != "UNCERTAIN" or row["account_mode"] != "MT5_DEMO":
        raise Refused("no uncertain outcome exists with that identifier")
    command = DemoCommands(Store(rs.state_dir() / "platform.db").open, user).for_intent(intent)
    made = datetime.fromisoformat((command or {}).get("created_utc") or row["created"])
    if now - made < UNKNOWN_FOR:
        raise Refused("wait 15 minutes after the command was created; broker history may be delayed")
    # A command the EA claimed and never answered stays in the folder. It is expired and
    # claimed, so it can never be sent again; it is set aside under a name the EA never opens.
    pending = Path(os.environ["VSIGNAL_MT5_FILES"]) / "VSignalDemoCommand.txt"
    key = hashlib.sha256(f"{user}:{intent}".encode()).hexdigest()
    if pending.exists() and f"command_id={key}" in pending.read_text() and (
            pending.with_name(f"VSignalDemoClaim_{key}.txt")).exists():
        os.replace(pending, pending.with_name(f"VSignalDemoWithdrawn_{key}.txt"))
    book = book_of(now)
    comment = intent_comment(intent)
    if not book["history_complete"] or datetime.fromisoformat(book["history_from_utc"]) > made:
        raise Refused("broker history does not cover the order time")
    if any(item["intent_comment"] == comment for item in book["positions"] + book["closed_deals"]):
        raise Refused("broker recorded this order; wait for automatic reconciliation")
    if any(item["magic"] == 26092023 and not item["intent_comment"] for item in book["positions"]):
        raise Refused("a Victory AI position has no identity; check MetaTrader")
    ws.store().mark(intent, status="NOT_PLACED", retcode="OWNER_RESOLVED", refusals=json.dumps(
        ["The owner checked MetaTrader; the broker's complete history holds no such order."]))
    append_ledger({"event": "OWNER_RESOLVED", "intent_id": intent, "at_utc": now.isoformat()})
    return {"resolved": intent}


def set_paused(paused: bool, reason: str | None = None) -> dict:
    with session_lock():
        return _set_paused(paused, reason)


def _set_paused(paused: bool, reason: str | None = None) -> dict:
    from app.platform.demo_bridge import DemoSessionGrant

    if not record_path().exists():
        raise Refused("no Demo execution session is active")
    record = json.loads(record_path().read_text())
    ws = workspace_of(record["user_id"])
    current = ws.demo_session_grant()
    if current is None or current.session_id != record["session_id"]:
        _end("GRANT_INVALID")
        raise Refused("the session grant was missing or altered; the session was ended")
    updated = DemoSessionGrant.model_validate({**current.model_dump(), "entries_paused": paused})
    for path in (ws.demo_session_grant_path(), host_grant_path()):
        rs.replace_private(path, updated.model_dump_json())
    terminal = terminal_session_path()
    if paused and terminal is not None and terminal.exists():
        # The EA stops new entries at once (atomic replace, so it never reads a
        # half-written file); the host rewrites this on its next pass.
        part = terminal.with_suffix(".part")
        part.write_text(terminal.read_text().replace("entries=1", "entries=0"))
        os.replace(part, terminal)
    if paused and reason:
        record["paused_reason"] = reason
    else:
        record.pop("paused_reason", None)
    rs.replace_private(record_path(), json.dumps(record))
    append_ledger({"event": "PAUSED" if paused else "RESUMED", "reason": reason, "session_id": record["session_id"],
                   "at_utc": rs.now_utc().isoformat()})
    return {"session_id": record["session_id"], "entries_paused": paused}


def end(reason: str) -> dict:
    with session_lock():
        return _end(reason)


def _end(reason: str) -> dict:
    """Revoke everything this session granted. Positions and claims are left as they are."""
    import workers

    record = json.loads(record_path().read_text()) if record_path().exists() else {}
    user = record.get("user_id") or rs.bound_user()[0]
    ws = workspace_of(user)
    removed = []
    for path in grant_files(ws) + ((terminal_session_path(),) if terminal_session_path() else ()):
        if path is not None and path.exists():
            path.unlink()
            removed.append(path.name)
    workers.disable("trader")  # the hub closes its chart; the session file is already gone
    store = ws.store()
    if not store.killed():
        store.set_killed(True)
    settings = store.settings()
    store.save_settings(settings.model_copy(update={"mode": "DISABLED", "auto_execute": False}))
    in_flight = [{"intent_id": o["intent_id"], "status": o["status"]}
                 for o in store.orders(500) if o["status"] in ("RESERVED", "UNCERTAIN", "OPEN")]
    with sqlite3.connect(rs.state_dir() / "platform.db") as db:
        db.execute("INSERT OR REPLACE INTO user_settings (user_id, key, value) "
                   "VALUES (?, 'exec:paused', 'OFF')", (user,))
        db.execute("UPDATE user_settings SET value='OFF' WHERE user_id=? AND key LIKE "
                   "'monitoring:%'", (user,))
    result = {"event": "ENDED", **record, "reason": reason, "ended_utc": rs.now_utc().isoformat(),
              "grants_removed": removed, "kill": store.killed(),
              "mode": store.settings().mode, "in_flight_or_open": in_flight,
              "note": "Open positions and uncertain intents are not closed or cleared; "
                      "broker SL/TP stays in place and reconciliation continues."}
    append_ledger(result)
    record_path().unlink(missing_ok=True)
    rs.log(**{k: v for k, v in result.items() if k != "in_flight_or_open"})
    rs.unregister_job(LABEL, plist_path())  # last: inside the job this ends the job
    return result


def unsafe(record: dict) -> str:
    from app.platform.demo_bridge import session_grant_state

    now = rs.now_utc()
    if now >= datetime.fromisoformat(record["deadline_utc"]):
        return "DEADLINE"
    ws = workspace_of(record["user_id"])
    grant = ws.demo_session_grant()
    if grant is None or grant.session_id != record["session_id"]:
        return "GRANT_INVALID"
    state = session_grant_state(grant, ws.demo_execution_policy(), now,
                                user_id=record["user_id"], device_id=record["device_id"],
                                account_binding=grant.account_binding)
    if state not in ("ACTIVE", "PAUSED"):
        return f"SESSION_{state}"
    for name in ("demo-one-order-approval.json", "demo-transport-smoke-approval.json"):
        if (ws.root / name).exists():
            return f"FOREIGN_APPROVAL:{name}"
    return ""


def lost(record: dict) -> str:
    """What this session has lost that an entry needs, or nothing. Reads only."""
    armed = record.get("armed_utc")
    if not armed or (rs.now_utc() - datetime.fromisoformat(armed)).total_seconds() < (
            LOST_AFTER_SECONDS):
        return ""
    url = os.environ.get("VSIGNAL_ENGINE_URL", "")
    try:
        with urllib.request.urlopen(url + "/health", timeout=8) as answer:  # noqa: S310 - loopback
            alive = b'"ok"' in answer.read(4096)
    except (OSError, ValueError):
        alive = False
    if url and not alive:
        return "ENGINE_LOST"
    try:
        pid = int((rs.state_dir() / "run/agent.pid").read_text().strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return "HOST_LOST"
    try:
        book = json.loads((Path(os.environ["VSIGNAL_MT5_FILES"]) / "VSignalDemoState.json")
                          .read_text())
        age = (rs.now_utc() - datetime.fromisoformat(book["read_at_utc"])).total_seconds()
    except (OSError, ValueError, KeyError):
        return "TERMINAL_LOST"
    return "TERMINAL_LOST" if age > LOST_AFTER_SECONDS else ""


def watch() -> None:
    with session_lock():
        if not record_path().exists():
            rs.log(event="NO_SESSION")
            rs.unregister_job(LABEL, plist_path())
            return
        record = json.loads(record_path().read_text())
        try:
            if record.get("phase") == "STARTING":
                # No grant exists yet; only a start that never finishes is a failure.
                started = datetime.fromisoformat(record["started_utc"])
                reason = ("STARTUP_TIMEOUT"
                          if (rs.now_utc() - started).total_seconds() > STARTUP_SECONDS else "")
            else:
                reason = unsafe(record)
        except Exception as failure:  # an unverifiable state is a failure
            reason = f"CHECK_FAILED:{type(failure).__name__}"
        if reason:
            _end(reason)
        else:
            # A lost part stops new entries at once and stays stopped: only the owner resumes,
            # after the book is reconciled again.
            gone = lost(record) if record.get("phase") == "ACTIVE" else ""
            if gone and not workspace_of(record["user_id"]).demo_session_grant().entries_paused:
                _set_paused(True, gone)
            rs.log(event="OK", phase=record.get("phase", "ACTIVE"), lost=gone,
                   deadline_utc=record["deadline_utc"])


def status() -> dict:
    if not record_path().exists():
        return {"active": False, "line": "none"}
    record = json.loads(record_path().read_text())
    ws = workspace_of(record["user_id"])
    grant = ws.demo_session_grant()
    deadline = datetime.fromisoformat(record["deadline_utc"])
    left = max(0, int((deadline - rs.now_utc()).total_seconds() // 60))
    paused = bool(grant and grant.entries_paused)
    store = ws.store()
    settings = store.settings()
    return {"active": True, "phase": record.get("phase"),
            "paused_reason": record.get("paused_reason"),
            "timeframes": list(grant.timeframes) if grant else [],
            # What is stored now, not what was asked: a kill switch or a restart disarms.
            "armed": bool(grant and not paused and not store.killed()
                          and settings.mode == "MT5_DEMO" and settings.auto_execute), "session_id": record["session_id"],
            "deadline_utc": record["deadline_utc"],
            "minutes_left": left, "entries_paused": paused,
            "line": f"until {deadline.astimezone():%d/%m %H:%M} ({left} minutes left)"
                    f"{', entries paused' if paused else ''}"}


def unresolved() -> bool:
    """Whether a session order still needs broker evidence, so that the launcher brings
    the reporting agent back after a restart. Grants nothing and changes no outcome."""
    from app.platform.demo_bridge import session_commands_unresolved
    from app.platform.identity import Store

    user, _ = rs.bound_user()
    ws = workspace_of(user)
    return (ws.demo_session_grant() is None
            and session_commands_unresolved(Store(rs.state_dir() / "platform.db").open, ws))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="demo_session")
    sub = parser.add_subparsers(dest="command", required=True)
    begin = sub.add_parser("start")
    begin.add_argument("--minutes", type=int)
    sub.add_parser("authorize").add_argument("document")
    sub.add_parser("resolve").add_argument("intent")
    sub.add_parser("summary").add_argument("--minutes", type=int)
    stop = sub.add_parser("end")
    stop.add_argument("--reason", default="OWNER_ENDED")
    for name in ("pause", "resume", "watch", "status", "unresolved", "arm", "readiness",
                 "revoke-policy"):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    try:
        if args.command == "summary":
            print(json.dumps(summary(args.minutes)))
        elif args.command == "authorize":
            print(json.dumps(authorize(json.loads(args.document))))
        elif args.command in ("arm", "resume", "readiness", "revoke-policy"):
            print(json.dumps(globals()[args.command.replace("-", "_")]()))
        elif args.command == "resolve":
            print(json.dumps(resolve(args.intent)))
        elif args.command == "start":
            print(json.dumps(start(args.minutes)))
        elif args.command == "pause":
            print(json.dumps(set_paused(True)))
        elif args.command == "end":
            print(json.dumps(end(args.reason) if record_path().exists() else {"active": False}))
        elif args.command == "unresolved":
            return 0 if unresolved() else 1
        elif args.command == "watch":
            watch()
        else:
            print(json.dumps(status()))
    except Refused as failure:
        print(rs.refusal(failure))
        return 2
    except json.JSONDecodeError:
        print(json.dumps({"refused": "session data cannot be read"}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
