"""Owner-local, bounded, read-only M15/H1 monitoring sessions (Phase 4B-1C).

Run by the VSignal.app launcher, never by the website, with the runtime's
python and the platform environment:

    readonly_session.py start [--minutes N] | end [--reason R] | watch | status

Trust boundary (unchanged): a real approval is placed by the operator, here the
owner at this Mac through the native app. The proofs come from an owner-placed
policy template; this module only opens a time window over them. It writes no
execution approval, touches no order path and never releases the kill switch.

Order on start: preflight -> session record -> launchd cutoff verified -> grants.
A cutoff that cannot be verified means nothing is granted (fail closed). The
cutoff job (`watch`, every 60 s) ends the session at its deadline or on any
safety failure, without the app, Claude or Codex running.

Session length: 90 min (`DEFAULT_MAX_MINUTES`) here. A longer session is a separate, explicit
owner authorization in `continuous.py` (P4), which reuses this module's order, grants and end
and renews the 8 h READ_ONLY_FULL_BOOK approval only inside the owner's own deadline.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import plistlib
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

DEFAULT_MAX_MINUTES = 90           # enforced for initial UAT
FULL_BOOK_MAX = timedelta(hours=8)  # accepted ReadOnlyFullBookApproval contract
TIMEFRAMES = ("M15", "H1")
LABEL = "com.vsignal.readonly-session"
GRANTS = ("approval-M15.json", "approval-H1.json", "read-only-full-book-approval.json")
EXECUTION_APPROVALS = (
    "demo-execution-approval.json", "broker-first-execution-approval.json",
    "demo-one-order-approval.json", "demo-transport-smoke-approval.json",
)
# Owner-placed proofs and bounds; the window and identifiers are minted per session.
WINDOW_FIELDS = ("approval_id", "timeframe", "valid_from_utc", "valid_until_utc",
                 "host_clock_proof_id")

run = subprocess.run  # replaced in tests


class Refused(RuntimeError):
    pass


# --- paths -------------------------------------------------------------------

def support() -> Path:
    return Path(os.environ.get("VSIGNAL_SUPPORT")
                or Path.home() / "Library/Application Support/VSignal")


def state_dir() -> Path:
    return Path(os.environ.get("VSIGNAL_STATE_DIR") or support() / "state")


def agent_dir() -> Path:
    """This broker profile's own host state: enrolment, scheduler, approval mirror."""
    return Path(os.environ.get("VSIGNAL_AGENT_DIR") or state_dir())


def identity() -> tuple[str, str]:
    """The terminal this profile is bound to."""
    return (os.environ.get("VSIGNAL_MT5_DEMO_SERVER") or "Monex-Demo",
            os.environ.get("VSIGNAL_MT5_DEMO_SYMBOL") or "XAUUSD.m")


def session_path() -> Path:
    return support() / "readonly-session.json"


def ledger_path() -> Path:
    return support() / "readonly-sessions.jsonl"


def template_path() -> Path:
    return Path(os.environ.get("VSIGNAL_POLICY_TEMPLATE")
                or support() / "readonly-policy-template.json")


def plist_path() -> Path:
    return Path(os.environ.get("VSIGNAL_LAUNCH_AGENTS")
                or Path.home() / "Library/LaunchAgents") / f"{LABEL}.plist"


def log_path() -> Path:
    return state_dir() / "logs/readonly-session.log"


def workspace(user: str) -> Path:
    return state_dir() / "workspaces" / user


def now_utc() -> datetime:
    return datetime.now(UTC)


def log(**record) -> None:
    line = json.dumps({"at_utc": now_utc().isoformat(), **record})
    print(line, flush=True)


def write_private(path: Path, text: str, *, exclusive: bool = False) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | (os.O_EXCL if exclusive else os.O_TRUNC)
    fd = os.open(path, flags, 0o600)
    try:
        os.write(fd, text.encode())
    finally:
        os.close(fd)


def replace_private(path: Path, text: str) -> None:
    """Whole or not at all: a reader never meets half a grant."""
    part = path.with_name(path.name + ".part")
    part.unlink(missing_ok=True)
    write_private(part, text, exclusive=True)
    os.replace(part, path)


@contextlib.contextmanager
def session_lock():
    """One native change to the session at a time; the supervisor never outlives an end."""
    fd = os.open(state_dir() / "readonly-session.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def publish(user: str, document: dict) -> None:
    """What the page and the panel show about this session. A report, never a permission."""
    with sqlite3.connect(state_dir() / "platform.db") as db:
        db.execute("INSERT OR REPLACE INTO user_settings (user_id, key, value) "
                   "VALUES (?, 'operation:session', ?)", (user, json.dumps(document)))


def ledger(record: dict) -> None:
    with open(ledger_path(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    os.chmod(ledger_path(), 0o600)


def used_session_ids() -> set[str]:
    if not ledger_path().exists():
        return set()
    return {json.loads(line).get("session_id") for line in ledger_path().read_text().splitlines()
            if line.strip()}


# --- identity and safety -----------------------------------------------------

def bound_user() -> tuple[str, str]:
    """The one account this enrolled device is bound to."""
    auth = agent_dir() / "agent-auth.json"
    if not auth.is_file():
        raise Refused("this Mac is not enrolled for this broker account")
    stored = json.loads(auth.read_text())
    device = stored.get("device", "")
    token = hashlib.sha256(str(stored.get("token", "")).encode()).hexdigest()
    with sqlite3.connect(state_dir() / "platform.db") as db:
        rows = db.execute("SELECT user_id, token_hash FROM agents WHERE device_id=? "
                          "AND revoked=0", (device,)).fetchall()
    # One Mac may serve several accounts; this profile's own token names its one.
    if len(rows) > 1 or "VSIGNAL_AGENT_DIR" in os.environ:
        rows = [row for row in rows if row[1] == token]
    if len(rows) != 1:
        raise Refused("this device is not bound to exactly one account")
    return rows[0][0], device


def ledger_store(user: str):
    from app.platform.identity import Principal
    from app.platform.workspace import Workspace

    return Workspace.of(Principal(user_id=user, kind="SESSION", email="")).store()


def unsafe(user: str) -> str:
    store = ledger_store(user)
    settings = store.settings()
    if not store.killed() or settings.mode != "DISABLED" or settings.auto_execute:
        return "KILL_OR_MODE_CHANGED"
    for name in EXECUTION_APPROVALS:
        if (workspace(user) / name).exists():
            return f"EXECUTION_GRANT_PRESENT:{name}"
    if os.environ.get("VSIGNAL_EXECUTION_AUTHORIZATION", "").strip():
        return "EXECUTION_AUTHORIZATION_CONFIGURED"
    config = support() / "config.env"
    if config.exists() and re.search(
        r'^VSIGNAL_EXECUTION_AUTHORIZATION="?[^"\s]', config.read_text(), re.M
    ):
        return "EXECUTION_AUTHORIZATION_CONFIGURED"
    return ""


def make_safe(user: str) -> dict:
    """The safe direction only: kill switch on, execution off. Part of the owner's own start of
    anything that requires it, so no control elsewhere has to be found first. Never under a
    Demo session, and never the other way."""
    if (support() / "demo-session.json").exists():
        raise Refused("DEMO_SESSION_PRESENT")
    store = ledger_store(user)
    settings = store.settings()
    changed = not store.killed() or settings.mode != "DISABLED" or settings.auto_execute
    if changed:
        store.set_killed(True)
        store.save_settings(settings.model_copy(
            update={"mode": "DISABLED", "auto_execute": False}))
    return {"safe": True, "changed": changed}


# The owner reads these. A code or sentence with no entry is shown as it is.
WORDS = (
    ("KILL_OR_MODE_CHANGED", "emergency stop is off or execution mode is not disabled"),
    ("DEMO_SESSION_PRESENT", "Demo session is active; end it in Demo Auto Trading first"),
    ("ORDER_CAPABILITY_PRESENT", "order permission exists; select 'also during Demo Auto Trading'"),
    ("EXECUTION_GRANT_PRESENT", "execution permission exists; end the Demo session first"),
    ("EXECUTION_AUTHORIZATION_CONFIGURED", "legacy execution configuration is still active"),
    ("UNRESOLVED_ORDER", "an order outcome is uncertain; resolve it in Demo Auto Trading"),
    ("FOREIGN_POSITION", "a position not owned by Victory AI exists; close it yourself in MetaTrader"),
    ("LEDGER_POSITION_MISSING", "waiting for broker history for a closed position; "
                                "try again in one minute"),
    ("TRADER_NOT_UP", "the trading component is not running in the terminal; ensure the terminal is open "
                      "and the Victory AI EA is attached"),
    ("HUB_MISSING", "Victory AI EA is not reporting; check its attachment in MetaTrader"),
    ("HUB_OUTDATED", "Terminal EA is outdated; select Upgrade to one EA in Broker & Accounts"),
    ("HUB_NOT_READY", "Victory AI EA is not registered for this account; open Broker & Accounts"),
    ("HUB_WRONG_ACCOUNT", "terminal is signed in to another account or is not Demo"),
    ("TERMINAL_OFFLINE", "terminal is not connected to broker"),
    ("ALGO_TRADING_OFF", "enable Algo Trading in MetaTrader"),
    ("SYMBOL_NOT_TRADABLE", "symbol cannot be traded or commission is missing"),
    ("PAGE_SHOWS_ANOTHER_ACCOUNT", "active terminal does not belong to the selected account"),
    ("EA_NOT_PREPARED", "notification EA for this version was not found; update Victory AI"),
    ("TERMINAL_FOLDER_MISSING", "broker terminal folder was not found"),
    ("ALREADY_AUTHORIZED", "previous notification permission remains active; revoke it first"),
    ("a session or cutoff job already exists; end it first",
     "monitoring is already active; end it first"),
    ("a Demo execution session or its cutoff already exists; end it first",
     "Demo session is already active"),
    ("a read-only monitoring session is active; end it first",
     "read-only monitoring is active; end it first"),
    ("a mobile test authorization already exists; revoke it first",
     "previous notification permission remains active; revoke it first"),
    ("a pending command or stale challenge exists in the terminal folder",
     "an old command remains in the terminal folder; wait one minute and try again"),
    ("is not a fresh, flat, bound", "stale, not flat, or not the registered account:"),
    ("is not a fresh, bound", "stale or not the registered account:"),
    ("the isolated terminal book", "terminal data"),
    ("this Mac is not enrolled for this broker account", "this Mac is not connected to this account"),
    ("this device is not bound to exactly one account", "this Mac is not bound to one account"),
    ("no owner-placed policy template", "monitoring for this account is not approved; select Renew "
                                        "approval in Broker & Accounts"),
    ("the owner's policy template has expired", "monitoring approval expired; select Renew "
                                                "approval in Broker & Accounts"),
    ("monitoring must be OFF before a new session", "prior monitoring remains active; stop it "
                                                    "on the website first"),
    ("the Demo execution policy is bound to another host", "Demo authorization belongs to another Mac"),
    ("the Demo execution policy is bound to another account", "Demo authorization belongs to another account"),
    ("no Demo execution session is active", "no Demo session"),
    ("the host did not take the ID", "host has not taken the ID; your ID is correct and saved, so do not enter it again"),
    ("this ID differs from the one prepared on the page", "ID differs from the one prepared on "
                                                          "Smart Alerts"),
    ("prepare the ID on the Smart Alerts page first", "prepare MetaQuotes ID in Smart "
                                                           "Alerts first"),
    ("the mobile test window is not open", "notification permission is not yet active or has expired"),
    ("invalid input", "invalid input"),
)


def explain(text: str) -> str:
    """The owner's words for a refusal."""
    for code, words in WORDS:
        text = text.replace(code, words)
    return text


def refusal(failure) -> str:
    return json.dumps({"refused": explain(str(failure))}, ensure_ascii=False)


def ntp_offset() -> float:
    out = run(["sntp", "time.apple.com"], capture_output=True, text=True, timeout=20).stdout
    return abs(float(out.strip().splitlines()[-1].split()[0]))


def fresh_book(now: datetime, expected: dict | None = None, *, flat: bool = True) -> dict:
    """The bound terminal's own current book. `expected` is a running session's identity.
    Only a Demo session may begin beside positions, and only its own (`demo_session.py`)."""
    files = Path(os.environ.get("VSIGNAL_MT5_FILES", ""))
    if not files.is_dir():
        raise Refused("VSIGNAL_MT5_FILES is not a directory")
    if any(files.glob("VSignalDemoCommand*")) or any(files.glob("VSignal_MT5_2A*challenge.txt")):
        raise Refused("a pending command or stale challenge exists in the terminal folder")
    book = json.loads((files / "VSignalDemoState.json").read_text())
    login = os.environ.get("VSIGNAL_MT5_DEMO_LOGIN", "")
    server, symbol = identity()
    age = (now - datetime.fromisoformat(book["tick_at_utc"])).total_seconds()
    if expected is not None:
        bound = (book.get("account_binding") == expected["account_binding"]
                 and book.get("login_masked") == expected["account_masked"]
                 and book.get("broker_utc_offset_seconds")
                 == expected["broker_utc_offset_seconds"]
                 and (server, symbol) == (expected["server"], expected["symbol"]))
    else:
        bound = (book.get("account_binding") == os.environ.get("VSIGNAL_MT5_DEMO_BINDING")
                 and len(login) >= 3 and book.get("login_masked", "").endswith(login[-3:]))
    if not (book.get("is_demo") is True and book.get("server") == server and bound
            and book.get("symbol_spec", {}).get("symbol") == symbol
            and (not flat or book.get("positions_total") == 0)
            and book.get("pending_orders_total") == 0
            and -5 <= age <= 30):  # the tick may lead a whole-second clock
        raise Refused(f"the isolated terminal book is not a fresh, {'flat, ' if flat else ''}bound {server} {symbol}")
    return book


def max_minutes() -> int:
    configured = int(os.environ.get("VSIGNAL_SESSION_MAX_MINUTES") or DEFAULT_MAX_MINUTES)
    return min(configured, DEFAULT_MAX_MINUTES)  # 4B-1C: 90 min until 24 h is approved


# --- cutoff job --------------------------------------------------------------

WATCHER_ENV = ("PYTHONPATH", "VSIGNAL_PLATFORM_ENABLED", "VSIGNAL_PLATFORM_DB",
               "VSIGNAL_PLATFORM_WORKSPACES", "VSIGNAL_STATE_DIR", "VSIGNAL_SUPPORT",
               "VSIGNAL_MT5_FILES", "VSIGNAL_AGENT_DIR", "VSIGNAL_POLICY_TEMPLATE",
               "VSIGNAL_MT5_DEMO_SERVER", "VSIGNAL_MT5_DEMO_SYMBOL", "VSIGNAL_ENGINE_URL")


def register_job(label: str, plist: Path, log_file: Path, modules: tuple[Path, ...]) -> None:
    """Copy the job's modules beside the state, register them with launchd and wait
    for the first `OK`. The first module is the program; the rest are its imports.
    Raises Refused when the job cannot be confirmed (callers then grant nothing)."""
    copies = []
    for module in modules:
        copy = support() / module.name
        shutil.copyfile(module, copy)
        os.chmod(copy, 0o600)
        copies.append(copy)
    env = {k: os.environ[k] for k in WATCHER_ENV if k in os.environ}
    log_file.parent.mkdir(parents=True, exist_ok=True)
    plist.parent.mkdir(parents=True, exist_ok=True)
    with open(plist, "wb") as fh:
        plistlib.dump({
            "Label": label, "ProgramArguments": [sys.executable, str(copies[0]), "watch"],
            "WorkingDirectory": os.getcwd(), "EnvironmentVariables": env,
            "StartInterval": 60, "RunAtLoad": True,
            # What the job starts for an authorized session outlives one 60 s pass.
            "AbandonProcessGroup": True,
            "StandardOutPath": str(log_file), "StandardErrorPath": str(log_file),
        }, fh)
    mark = log_file.stat().st_size if log_file.exists() else 0
    run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist)],
        capture_output=True, check=True)
    for _ in range(20):
        if log_file.exists() and '"event": "OK"' in log_file.read_text()[mark:]:
            return
        time.sleep(1)
    raise Refused("the cutoff job did not report OK")


def unregister_job(label: str, plist: Path) -> None:
    plist.unlink(missing_ok=True)
    run(["launchctl", "bootout", f"gui/{os.getuid()}/{label}"], capture_output=True)


def install_watcher() -> None:
    """Copy this module beside the state and register it with launchd."""
    register_job(LABEL, plist_path(), log_path(), (Path(__file__),))


def remove_watcher() -> None:
    unregister_job(LABEL, plist_path())


# --- commands ----------------------------------------------------------------

def owner_template() -> dict:
    """The owner-placed monitoring policy template: proofs and bounds, no window."""
    try:
        info = os.lstat(template_path())
    except OSError:
        raise Refused("no owner-placed policy template") from None
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise Refused("the policy template must be an owner-only regular file (0600)")
    template = json.loads(template_path().read_text())
    if any(field in template for field in WINDOW_FIELDS):
        raise Refused("the policy template must not carry a window or identifiers")
    until = template.pop("template_valid_until_utc", None)  # the owner's own expiry, if given
    if until is not None and now_utc() >= datetime.fromisoformat(until):
        raise Refused("the owner's policy template has expired")
    if (template.get("server"), template.get("symbol")) != identity():
        raise Refused("the policy template is for another server or symbol")
    return template


def checked_drift(template: dict) -> float:
    drift = ntp_offset()
    if drift >= float(template.get("max_host_clock_drift_seconds", 0)):
        raise Refused(f"host clock drift {drift:.3f}s exceeds the approved bound")
    return drift


def monitoring_policies(template: dict, session_id: str, start, end, timeframes) -> dict:
    """Separately authorized M15/H1 monitoring approvals for one session window."""
    from app.local_gold import ApprovedPolicy

    return {tf: ApprovedPolicy.model_validate({
        **template, "approval_id": f"owner-session-{session_id}-{tf}", "timeframe": tf,
        "valid_from_utc": start, "valid_until_utc": end,
        "host_clock_proof_id": f"ntp-time.apple.com-{session_id}",
    }) for tf in timeframes}


def full_book_approval(record: dict, now: datetime, end: datetime):
    """The account-bound observation approval for this session: never beyond its deadline,
    and never longer than the accepted eight-hour contract."""
    from app.platform.demo_bridge import ReadOnlyFullBookApproval

    return ReadOnlyFullBookApproval(
        scope="READ_ONLY_FULL_BOOK", user_id=record["user_id"], device_id=record["device_id"],
        **record["identity"], review_id=f"P4B1C_{record['session_id']}",
        valid_from_utc=now, valid_until_utc=min(end, now + FULL_BOOK_MAX),
    )


def start(minutes: int, *, extra=None, install=None) -> dict:
    """`extra` and `install` come only from `continuous.py`, which checks its own bound."""
    if extra is None and not 1 <= minutes <= max_minutes():
        raise Refused(f"session length must be 1-{max_minutes()} minutes")
    user, device = bound_user()
    ws = workspace(user)
    if session_path().exists() or plist_path().exists():
        raise Refused("a session or cutoff job already exists; end it first")
    for name in GRANTS:
        if (ws / name).exists():
            raise Refused(f"{name} already present")
    reason = unsafe(user)
    if reason:
        raise Refused(reason)
    with sqlite3.connect(state_dir() / "platform.db") as db:
        if db.execute("SELECT 1 FROM user_settings WHERE user_id=? AND key LIKE 'monitoring:%' "
                      "AND value!='OFF'", (user,)).fetchone():
            raise Refused("monitoring must be OFF before a new session")
    template = owner_template()
    now = now_utc().replace(microsecond=0)
    book = fresh_book(now)
    drift = checked_drift(template)
    end = now + timedelta(minutes=minutes)
    session_id = now.strftime("%Y%m%dT%H%M%SZ")
    if session_id in used_session_ids():
        raise Refused("session identifier already used")
    policies = monitoring_policies(template, session_id, now, end, TIMEFRAMES)
    record = {"scope": "READ_ONLY_MONITORING", "session_id": session_id, "user_id": user,
              "device_id": device, "valid_from_utc": now.isoformat(),
              "deadline_utc": end.isoformat(), "clock_drift_s": round(drift, 3),
              "phase": "STARTING", "identity": {
                  "account_binding": book["account_binding"],
                  "account_masked": book["login_masked"], "server": book["server"],
                  "symbol": book["symbol_spec"]["symbol"],
                  "broker_utc_offset_seconds": book["broker_utc_offset_seconds"]},
              **(extra(now, end) if extra else {})}
    full_book = full_book_approval(record, now, end)
    write_private(session_path(), json.dumps(record), exclusive=True)
    try:
        (install or install_watcher)()
    except Exception as failure:
        remove_watcher()
        session_path().unlink(missing_ok=True)
        raise Refused(f"cutoff not verified ({failure}); nothing was granted") from failure
    for tf, policy in policies.items():
        write_private(ws / f"approval-{tf}.json", policy.model_dump_json(), exclusive=True)
    write_private(ws / "read-only-full-book-approval.json", full_book.model_dump_json(),
                  exclusive=True)
    record["phase"] = "ACTIVE"
    replace_private(session_path(), json.dumps(record))
    ledger({"event": "STARTED", **record})
    return record


def stop_agent() -> int | None:
    pidfile = state_dir() / "run/agent.pid"
    try:
        pid = int(pidfile.read_text().strip())
    except (OSError, ValueError):
        return None
    command = run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    if "mt5.vsignal_agent" not in command:
        return None
    os.kill(pid, signal.SIGTERM)
    for _ in range(15):
        time.sleep(1)
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return pid
    os.kill(pid, signal.SIGKILL)
    return pid


def end(reason: str) -> dict:
    with session_lock():
        return _end(reason)


def _end(reason: str) -> dict:
    """Revoke: grants removed, monitoring OFF, kill ON, agent stopped, job removed."""
    record = json.loads(session_path().read_text()) if session_path().exists() else {}
    user = record.get("user_id") or bound_user()[0]
    removed = []
    for path in [workspace(user) / name for name in GRANTS] + [
        agent_dir() / "approvals" / f"approval-{tf}.json" for tf in TIMEFRAMES
    ]:
        if path.exists():
            path.unlink()
            removed.append(path.name)
    with sqlite3.connect(state_dir() / "platform.db") as db:
        db.execute("UPDATE user_settings SET value='OFF' WHERE user_id=? AND key LIKE "
                   "'monitoring:%'", (user,))
    store = ledger_store(user)
    if not store.killed():
        store.set_killed(True)
    stopped = stop_agent()
    result = {"event": "ENDED", **record, "reason": reason, "ended_utc": now_utc().isoformat(),
              "grants_removed": removed, "agent_pid_stopped": stopped,
              "kill": store.killed(), "mode": store.settings().mode}
    ledger(result)
    if record:
        publish(user, {**{name: record.get(name) for name in (
            "session_id", "kind", "max_until_utc")}, "started_utc": record.get("valid_from_utc"),
            "deadline_utc": record.get("deadline_utc"), "ended_reason": reason,
            "ended_utc": result["ended_utc"], "at_utc": result["ended_utc"]})
    session_path().unlink(missing_ok=True)
    log(**{name: value for name, value in result.items() if name != "identity"})
    remove_watcher()  # last: from inside the launchd job this ends the job itself
    return result


def watch() -> None:
    with session_lock():
        _watch()


def _watch() -> None:
    if not session_path().exists():
        log(event="NO_SESSION")
        remove_watcher()
        return
    record = json.loads(session_path().read_text())
    try:
        if now_utc() >= datetime.fromisoformat(record["deadline_utc"]):
            reason = "DEADLINE"
        else:
            reason = unsafe(record["user_id"])
    except Exception as failure:  # an unverifiable state is a failure
        reason = f"CHECK_FAILED:{type(failure).__name__}"
    if reason:
        _end(reason)
    else:
        log(event="OK", deadline_utc=record["deadline_utc"])


def status() -> dict:
    if not session_path().exists():
        return {"active": False, "line": "none"}
    record = json.loads(session_path().read_text())
    deadline = datetime.fromisoformat(record["deadline_utc"])
    left = max(0, int((deadline - now_utc()).total_seconds() // 60))
    local = deadline.astimezone().strftime("%H:%M")
    return {"active": True, "deadline_utc": record["deadline_utc"], "minutes_left": left,
            "line": f"active until {deadline.astimezone():%d/%m} {local}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="readonly_session")
    sub = parser.add_subparsers(dest="command", required=True)
    begin = sub.add_parser("start")
    begin.add_argument("--minutes", type=int, default=DEFAULT_MAX_MINUTES)
    stop = sub.add_parser("end")
    stop.add_argument("--reason", default="OWNER_ENDED")
    for name in ("watch", "status", "make-safe", "flat"):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            print(json.dumps(start(args.minutes)))
        elif args.command == "end":
            if not session_path().exists():
                print(json.dumps({"active": False}))
            else:
                end(args.reason)
        elif args.command == "watch":
            watch()
        elif args.command == "make-safe":
            print(json.dumps(make_safe(bound_user()[0])))
        elif args.command == "flat":
            fresh_book(now_utc())
            print(json.dumps({"flat": True}))
        else:
            print(json.dumps(status()))
    except Refused as failure:
        print(refusal(failure))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
