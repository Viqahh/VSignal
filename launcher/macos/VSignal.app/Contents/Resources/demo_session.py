"""Owner-operated, time-bounded MT5 Demo execution sessions (Phase 4B-2).

Run by the VSignal.app launcher, never by the website:

    demo_session.py summary | start [--minutes N] | pause | resume | end [--reason R]
                    | watch | status

Authorization model (one owner policy, one narrower session):
- `demo-execution-policy.json` (owner-provisioned, 0600) is the approved envelope.
  VSignal never writes it; without it nothing starts.
- `start` checks the policy, the enrolled host and a fresh flat Demo book, registers
  an independent launchd cutoff and confirms it reports OK, and only then writes
  the session grant (engine copy, host copy) and the two existing approvals it
  derives (`demo-execution-approval.json`, `broker-first-execution-approval.json`),
  each narrowed to the session. A cutoff that cannot be confirmed grants nothing.
- Sending still needs the static capabilities (engine `DEMO_SEND_AUTHORIZED`,
  host `HOST_DEMO_COMMAND_AUTHORIZED`, a send-enabled EA build). They stay off in
  the default build; a session never turns them on.
- `pause` stops new entries (protective closes still pass); `end` and the cutoff
  remove every grant and the EA's session file, re-engage the kill switch and
  disarm automatic entries. Positions, claims and uncertain intents are never
  touched or forgotten: they stay in the ledger for reconciliation.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import secrets
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readonly_session as rs  # noqa: E402  (shared identity, ledger and launchd helpers)
from readonly_session import Refused  # noqa: E402

LABEL = "com.vsignal.demo-session"
SESSION_MAX_MINUTES = 90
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
    return rs.state_dir() / "demo-execution-session.json"


def terminal_session_path() -> Path | None:
    files = os.environ.get("VSIGNAL_MT5_FILES", "")
    return Path(files) / "VSignalDemoSession.txt" if files else None


def workspace_of(user: str):
    from app.platform.identity import Principal
    from app.platform.workspace import Workspace

    return Workspace.of(Principal(user_id=user, kind="SESSION", email=""))


def grant_files(ws) -> tuple[Path, ...]:
    """Every file a session writes: execution grants and its M15/H1 monitoring approvals."""
    mirror = rs.state_dir() / "approvals"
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
        raise Refused("no owner-approved Demo execution policy is provisioned")
    if not policy.current(now):
        raise Refused("the Demo execution policy is not current")
    if policy.device_id != device:
        raise Refused("the Demo execution policy is bound to another host")
    if policy.account_binding != os.environ.get("VSIGNAL_MT5_DEMO_BINDING"):
        raise Refused("the Demo execution policy is bound to another account")
    return ws, policy


def summary() -> dict:
    """What the owner confirms before Start. Reads only."""
    user, device = rs.bound_user()
    now = rs.now_utc()
    _, policy = policy_for(user, device, now)
    minutes = min(policy.max_session_minutes, SESSION_MAX_MINUTES)
    capability = ("Demo orders only if the reviewed Demo-capable build is installed; "
                  "the default build sends nothing.")
    confirmation = (
        f"Start a Demo execution session on {policy.account_masked} ({policy.server}, "
        f"{policy.symbol})? Timeframes {', '.join(policy.timeframes)}, max lot "
        f"{policy.max_lot}, max {policy.max_concurrent} positions, max spread "
        f"{policy.max_spread}, ends after {minutes} minutes. {capability} Entries still need "
        "a fresh canonical BUY/SELL and every risk limit; results are not guaranteed.")
    return {"confirmation": confirmation, "account": policy.account_masked,
            "server": policy.server, "symbol": policy.symbol,
            "timeframes": list(policy.timeframes), "max_lot": str(policy.max_lot),
            "max_concurrent": policy.max_concurrent, "max_spread": str(policy.max_spread),
            "minutes": minutes, "policy_review_id": policy.review_id,
            "order_capability": capability}


def start(minutes: int | None = None) -> dict:
    """Preflight and STARTING record under the lock; the cutoff is confirmed with the
    lock released (its own first pass takes it); grants are written under the lock
    again, only if this session is still the STARTING one."""
    with session_lock():
        plan = _prepare(minutes)
    record = plan["record"]
    try:
        rs.register_job(LABEL, plist_path(), log_path(),
                        (Path(__file__).resolve(), Path(rs.__file__).resolve()))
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
    for path in grant_files(ws):
        if path.exists():
            raise Refused(f"{path.name} already present; end the old session first")
    for name in ("demo-one-order-approval.json", "demo-transport-smoke-approval.json"):
        if (ws.root / name).exists():
            raise Refused(f"{name} present; a native session never runs beside it")
    book = rs.fresh_book(now)
    if book["login_masked"] != policy.account_masked:
        raise Refused("the terminal account differs from the policy")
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
        valid_from_utc=now, valid_until_utc=end, timeframes=policy.timeframes,
        max_lot=policy.max_lot, max_concurrent=policy.max_concurrent,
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
        server=policy.server, symbol=policy.symbol, timeframes=policy.timeframes,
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


def set_paused(paused: bool) -> dict:
    with session_lock():
        return _set_paused(paused)


def _set_paused(paused: bool) -> dict:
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
        rs.write_private(path, updated.model_dump_json())
    terminal = terminal_session_path()
    if paused and terminal is not None and terminal.exists():
        # The EA stops new entries at once (atomic replace, so it never reads a
        # half-written file); the host rewrites this on its next pass.
        part = terminal.with_suffix(".part")
        part.write_text(terminal.read_text().replace("entries=1", "entries=0"))
        os.replace(part, terminal)
    append_ledger({"event": "PAUSED" if paused else "RESUMED", "session_id": record["session_id"],
                   "at_utc": rs.now_utc().isoformat()})
    return {"session_id": record["session_id"], "entries_paused": paused}


def end(reason: str) -> dict:
    with session_lock():
        return _end(reason)


def _end(reason: str) -> dict:
    """Revoke everything this session granted. Positions and claims are left as they are."""
    record = json.loads(record_path().read_text()) if record_path().exists() else {}
    user = record.get("user_id") or rs.bound_user()[0]
    ws = workspace_of(user)
    removed = []
    for path in grant_files(ws) + ((terminal_session_path(),) if terminal_session_path() else ()):
        if path is not None and path.exists():
            path.unlink()
            removed.append(path.name)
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
            rs.log(event="OK", phase=record.get("phase", "ACTIVE"),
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
    return {"active": True, "session_id": record["session_id"],
            "deadline_utc": record["deadline_utc"],
            "minutes_left": left, "entries_paused": paused,
            "line": f"{record['session_id']} until {deadline.astimezone():%H:%M} "
                    f"({left} min left){', entries paused' if paused else ''}"}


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
    stop = sub.add_parser("end")
    stop.add_argument("--reason", default="OWNER_ENDED")
    for name in ("summary", "pause", "resume", "watch", "status", "unresolved"):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    try:
        if args.command == "summary":
            print(json.dumps(summary()))
        elif args.command == "start":
            print(json.dumps(start(args.minutes)))
        elif args.command in ("pause", "resume"):
            print(json.dumps(set_paused(args.command == "pause")))
        elif args.command == "end":
            print(json.dumps(end(args.reason) if record_path().exists() else {"active": False}))
        elif args.command == "unresolved":
            return 0 if unresolved() else 1
        elif args.command == "watch":
            watch()
        else:
            print(json.dumps(status()))
    except Refused as refusal:
        print(json.dumps({"refused": str(refusal)}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
