"""Owner-authorized continuous read-only monitoring (P4).

Run by VSignal.app and by its own launchd job, never by the website:

    continuous.py start --hours N [--max-hours M] [--timeframe M15|H1 ...] [--soak]
                | renew --hours N | monitor on|off [M15 H1] | watch | status | report

- The owner authorizes a window (at most 24 h) and a maximum (at most 7 days) in the native
  app. Only `renew`, pressed by the owner, moves the deadline, and never past the maximum.
- The eight-hour observation approval is re-issued by the launchd job inside that deadline
  only, after the owner's policy, the host clock and the session's identity are checked again.
- The job restarts this session's own engine, website and host when they are gone, with a
  bounded budget and a growing delay. It never starts anything for an ended, expired or
  revoked session, and it holds no order or notification authority to restore.
- A bound the scheduler reached (candles missed or unverified in a row) is renewed only from a
  fresh, flat, identically bound book. Missed candles stay missed.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readonly_session as rs  # noqa: E402
from readonly_session import Refused  # noqa: E402

KIND = "CONTINUOUS"
WINDOW_MAX_HOURS = 24
TOTAL_MAX_HOURS = 168
ROLL_BEFORE = timedelta(hours=1)
STARTUP_SECONDS = 120
HUNG_AFTER = timedelta(seconds=180)
RECOVERY_LIMIT = 12             # restarts or renewed bounds in any 24 hours
BACKOFF = (60, 120, 300, 600, 900)
SAMPLE_EVERY = timedelta(minutes=5)
ENV = ("VSIGNAL_LAUNCHER", "VSIGNAL_ENGINE_URL", "VSIGNAL_WEB_URL", "HOME",
       "VSIGNAL_BROKER_PROFILE")

run = subprocess.run  # replaced in tests


def evidence_path(session_id: str) -> Path:
    return rs.support() / "readonly-evidence" / f"{session_id}.jsonl"


def note(record: dict, event: str, **fields) -> None:
    path = evidence_path(record["session_id"])
    path.parent.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, (json.dumps({"at_utc": rs.now_utc().isoformat(), "event": event, **fields})
                      + "\n").encode())
    finally:
        os.close(fd)


def current() -> dict:
    try:
        record = json.loads(rs.session_path().read_text())
    except (OSError, ValueError):
        return {}
    return record if record.get("kind") == KIND else {}


def install() -> None:
    rs.register_job(rs.LABEL, rs.plist_path(), rs.log_path(),
                    (Path(__file__).resolve(), Path(rs.__file__).resolve()))


# --- the owner's actions -----------------------------------------------------

def start(hours: int, max_hours: int, timeframes: tuple[str, ...], soak: bool = False) -> dict:
    if not 1 <= hours <= WINDOW_MAX_HOURS:
        raise Refused(f"a continuous window is 1-{WINDOW_MAX_HOURS} hours")
    if not hours <= max_hours <= TOTAL_MAX_HOURS:
        raise Refused(f"the owner's maximum is {hours}-{TOTAL_MAX_HOURS} hours")
    if not timeframes or any(frame not in rs.TIMEFRAMES for frame in timeframes):
        raise Refused("choose M15, H1 or both")
    expires = policy_expiry()
    wanted = rs.now_utc() + timedelta(hours=hours)
    if expires is not None and wanted > expires:
        raise Refused(f"the owner's policy ends {expires.isoformat()}; choose a shorter window")

    def extra(now: datetime, end: datetime) -> dict:
        return {"kind": KIND, "soak": soak, "timeframes": list(timeframes),
                "max_until_utc": (now + timedelta(hours=max_hours)).isoformat(),
                "recoveries": [], "clock_checked_utc": now.isoformat(),
                "profile": os.environ.get("VSIGNAL_BROKER_PROFILE") or "default"}

    rs.WATCHER_ENV = (*dict.fromkeys((*rs.WATCHER_ENV, *ENV)),)
    record = rs.start(hours * 60, extra=extra, install=install)
    note(record, "STARTED", deadline_utc=record["deadline_utc"],
         max_until_utc=record["max_until_utc"], timeframes=record["timeframes"], soak=soak)
    publish(record)
    return record


def policy_expiry() -> datetime | None:
    rs.owner_template()  # refuses an expired or foreign one
    until = json.loads(rs.template_path().read_text()).get("template_valid_until_utc")
    return datetime.fromisoformat(until) if until else None


def renew(hours: int) -> dict:
    """The owner's explicit extension, inside the maximum fixed at the start."""
    if not 1 <= hours <= WINDOW_MAX_HOURS:
        raise Refused(f"a renewal is 1-{WINDOW_MAX_HOURS} hours")
    with rs.session_lock():
        record = current()
        if not record or record["phase"] != "ACTIVE":
            raise Refused("no continuous session is active")
        now = rs.now_utc().replace(microsecond=0)
        if now >= datetime.fromisoformat(record["deadline_utc"]):
            raise Refused("the session has expired; start a new one")
        reason = rs.unsafe(record["user_id"])
        if reason:
            raise Refused(reason)
        end = min(now + timedelta(hours=hours), datetime.fromisoformat(record["max_until_utc"]))
        expires = policy_expiry()
        if expires is not None:
            end = min(end, expires)
        if end <= datetime.fromisoformat(record["deadline_utc"]):
            raise Refused("the owner's maximum is already reached")
        # Written before the approvals: a crash in between leaves the shorter authority.
        record["deadline_utc"] = end.isoformat()
        record["renewed"] = record.get("renewed", 0) + 1
        mint(record, now, end)
        rs.replace_private(rs.session_path(), json.dumps(record))
        note(record, "RENEWED_BY_OWNER", deadline_utc=record["deadline_utc"])
        rs.ledger({"event": "RENEWED", "session_id": record["session_id"],
                   "deadline_utc": record["deadline_utc"], "at_utc": now.isoformat()})
        publish(record)
    return {"deadline_utc": record["deadline_utc"], "max_until_utc": record["max_until_utc"]}


def mint(record: dict, now: datetime, end: datetime) -> None:
    """New M15/H1 approvals inside the owner's window; each starts its own bounds and
    names a host-clock check made now."""
    template = rs.owner_template()
    rs.checked_drift(template)
    record["issue"] = record.get("issue", 0) + 1
    for tf, policy in rs.monitoring_policies(
            template, f"{record['session_id']}-i{record['issue']}", now, end,
            rs.TIMEFRAMES).items():
        rs.replace_private(rs.workspace(record["user_id"]) / f"approval-{tf}.json",
                           policy.model_dump_json())


def monitor(enabled: bool, timeframes: tuple[str, ...]) -> dict:
    """The page's own switch, for the account this session observes."""
    from app.platform.alert_events import sweep
    from app.platform.identity import Principal, Store
    from app.platform.workspace import MONITORING_KEY, Workspace, WorkspaceError

    user = (json.loads(rs.session_path().read_text())["user_id"]
            if rs.session_path().exists() else rs.bound_user()[0])
    if enabled and not rs.session_path().exists():
        raise Refused("no monitoring session is authorized")
    store = Store(rs.state_dir() / "platform.db")
    ws = Workspace.of(Principal(user_id=user, kind="SESSION", email=""))
    if enabled and ws.store().connection().get("kind") != "MT5_LOCAL":
        raise Refused("connect this account to its terminal on the Gold page first")
    sweep(store, ws, rs.now_utc())
    for frame in timeframes:
        store.set_setting(user, f"{MONITORING_KEY}:{frame}", "ON" if enabled else "OFF")
        if not enabled:
            try:
                ws.journal(frame).set_running(False)
            except WorkspaceError:
                pass
    sweep(store, ws, rs.now_utc())
    with rs.session_lock():
        record = current()
        if record and enabled and not record.get("observing_since_utc"):
            record["observing_since_utc"] = rs.now_utc().isoformat()
            rs.replace_private(rs.session_path(), json.dumps(record))
        if record:
            publish(record)
            note(record, "MONITORING", enabled=enabled, timeframes=list(timeframes))
    return {"enabled": enabled, "timeframes": list(timeframes)}


# --- supervision -------------------------------------------------------------

def publish(record: dict, recovery: dict | None = None) -> None:
    if recovery is not None:
        record["recovery"] = recovery
    rs.publish(record["user_id"], {
        **{name: record.get(name) for name in (
            "session_id", "kind", "deadline_utc", "max_until_utc", "observing_since_utc",
            "recovery", "soak")},
        "started_utc": record["valid_from_utc"], "at_utc": rs.now_utc().isoformat()})


def alive(url: str, want: bytes = b"") -> bool:
    try:
        with urllib.request.urlopen(url, timeout=8) as answer:  # noqa: S310 - loopback
            return answer.status < 500 and want in answer.read(4096)
    except (OSError, ValueError):
        return False


def agent_pid() -> int | None:
    try:
        pid = int((rs.state_dir() / "run/agent.pid").read_text().strip())
    except (OSError, ValueError):
        return None
    command = run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    return pid if "mt5.vsignal_agent" in command else None


def service_running(name: str) -> bool:
    try:
        os.kill(int((rs.state_dir() / f"run/{name}.pid").read_text().strip()), 0)
    except (OSError, ValueError):
        return False
    return True


def scheduler() -> dict:
    try:
        return json.loads((rs.agent_dir() / "agent-state.json").read_text())
    except (OSError, ValueError):
        return {}


def launcher_busy() -> bool:
    """The owner is starting, stopping or switching something: never act beside that."""
    try:
        os.kill(int((rs.state_dir() / "run/launcher.lock/pid").read_text().strip()), 0)
    except (OSError, ValueError):
        return False
    return True


def diagnose(record: dict, now: datetime) -> tuple[str, str]:
    """(action, reason). Reads only. Actions: NONE, RESTART, REISSUE, WAIT, END."""
    document = scheduler()
    halted = (document.get("supervision") or {}).get("halted")
    if halted:
        return "END", "SCHEDULER_HALTED"
    down = [name for name, ok in (
        ("ENGINE", alive(os.environ.get("VSIGNAL_ENGINE_URL", "") + "/health", b'"ok"')),
        ("WEB", alive(os.environ.get("VSIGNAL_WEB_URL", ""))),
        ("HOST", agent_pid() is not None)) if not ok]
    # One slow answer from a live service is not a failure; two passes in a row are.
    slow, record["slow"] = record.get("slow", []), [name for name in down if name != "HOST"]
    if down and all(name in record["slow"] and name not in slow for name in down) and all(
            service_running(name.lower()) for name in down):
        return "WAIT", "+".join(down) + "_SLOW"
    if down:
        return "RESTART", "+".join(down) + "_DOWN"
    try:
        beat = datetime.fromisoformat(document["heartbeat_expires_utc"])
    except (KeyError, ValueError, TypeError):
        beat = None
    if beat is not None and now - beat > HUNG_AFTER:
        return "RESTART", "HOST_NOT_TICKING"
    import workers
    if not workers.report("hub", now):
        return "WAIT", "HUB_REPORT_STALE"
    frames = document.get("timeframes") or {}
    spent = [frame for frame in record["timeframes"]
             if str((frames.get(frame) or {}).get("reason", "")).startswith("BOUNDS_EXHAUSTED")]
    if spent:
        try:
            rs.fresh_book(now, record["identity"])
        except (Refused, OSError, ValueError, KeyError) as failure:
            return "WAIT", f"TERMINAL_NOT_READY:{type(failure).__name__}"
        return "REISSUE", "+".join(spent) + "_BOUNDS"
    return "NONE", ""


def roll(record: dict, now: datetime) -> str:
    """Keep the eight-hour observation approval current inside the owner's deadline.
    Returns a reason to end, or nothing. A check that cannot be made is not a pass: the
    approval then simply runs out."""
    end = datetime.fromisoformat(record["deadline_utc"])
    path = rs.workspace(record["user_id"]) / "read-only-full-book-approval.json"
    try:
        until = datetime.fromisoformat(json.loads(path.read_text())["valid_until_utc"])
    except (OSError, ValueError, KeyError):
        return "GRANT_MISSING"
    if until >= end or until - now > ROLL_BEFORE:
        return ""
    try:
        template = rs.owner_template()
    except Refused:
        return "OWNER_POLICY_ENDED"
    try:
        drift = rs.ntp_offset()
    except Exception as failure:  # noqa: BLE001 - offline: asked again next pass
        note(record, "ROLL_DEFERRED", reason=type(failure).__name__)
        return ""
    if drift > float(template.get("max_host_clock_drift_seconds", 0)):
        return "CLOCK_DRIFT"
    rs.replace_private(path, rs.full_book_approval(record, now, end).model_dump_json())
    record["clock_checked_utc"] = now.isoformat()
    note(record, "OBSERVATION_APPROVAL_ROLLED", clock_drift_s=round(drift, 3))
    return ""


def budget(record: dict, now: datetime) -> tuple[bool, str]:
    """Whether one more recovery may be tried now."""
    recent = [at for at in map(datetime.fromisoformat, record.get("recoveries", []))
              if now - at < timedelta(hours=24)]
    if len(recent) >= RECOVERY_LIMIT:
        return False, "RECOVERY_LIMIT"
    row = [at for at in recent if now - at < timedelta(hours=1)]
    if row and (now - row[-1]).total_seconds() < BACKOFF[min(len(row) - 1, len(BACKOFF) - 1)]:
        return False, "BACKOFF"
    return True, ""


def usage(pid: int | None) -> dict | None:
    if pid is None:
        return None
    out = run(["ps", "-p", str(pid), "-o", "rss=,pcpu=,time="], capture_output=True,
              text=True).stdout.split()
    return {"rss_mb": round(int(out[0]) / 1024, 1), "cpu_pct": out[1], "cpu_time": out[2]
            } if len(out) == 3 else None


def sample(record: dict, now: datetime, action: str, reason: str) -> None:
    last = record.get("sampled_utc")
    if last and now - datetime.fromisoformat(last) < SAMPLE_EVERY:
        return
    record["sampled_utc"] = now.isoformat()
    pids = {}
    for name in ("engine", "web"):
        try:
            pids[name] = int((rs.state_dir() / f"run/{name}.pid").read_text().strip())
        except (OSError, ValueError):
            pids[name] = None
    note(record, "SAMPLE", action=action, reason=reason,
         agent=usage(agent_pid()), engine=usage(pids["engine"]), web=usage(pids["web"]))


def background_alerts(record: dict) -> None:
    """Record what happened even when no browser asks and no host reports. Sends nothing."""
    from app.platform.alert_events import sweep
    from app.platform.identity import Principal, Store
    from app.platform.workspace import Workspace

    sweep(Store(rs.state_dir() / "platform.db"),
          Workspace.of(Principal(user_id=record["user_id"], kind="SESSION", email="")),
          rs.now_utc())


def watch() -> None:
    act = ""
    with rs.session_lock():
        record = current()
        if not record:
            if not rs.session_path().exists():
                rs.log(event="NO_SESSION")
                rs.remove_watcher()
            return
        now = rs.now_utc()
        try:
            if now >= datetime.fromisoformat(record["deadline_utc"]):
                reason = "DEADLINE"
            elif record["phase"] != "ACTIVE":
                began = datetime.fromisoformat(record["valid_from_utc"])
                reason = ("STARTUP_TIMEOUT" if (now - began).total_seconds() > STARTUP_SECONDS
                          else "")
                if not reason:
                    rs.log(event="OK", phase=record["phase"])
                    return
            else:
                reason = rs.unsafe(record["user_id"]) or roll(record, now)
        except Exception as failure:  # noqa: BLE001 - an unverifiable state is a failure
            reason = f"CHECK_FAILED:{type(failure).__name__}"
        if reason:
            finish(record, reason)
            return
        if launcher_busy():
            rs.log(event="OK", note="LAUNCHER_BUSY")
            return
        action, why = diagnose(record, now)
        if action == "END":
            finish(record, why)
            return
        before = record.get("recovery") or {}
        recovery = {**before, "state": "RECOVERED"} if before.get("state", "NONE") != "NONE" else {
            "state": "NONE"}
        if action == "WAIT":
            recovery = {"state": "WAITING", "reason": why, "at_utc": now.isoformat()}
        elif action in ("RESTART", "REISSUE"):
            allowed, refusal = budget(record, now)
            if refusal == "RECOVERY_LIMIT":
                finish(record, "RECOVERY_LIMIT")
                return
            recovery = {"state": "RECOVERING" if allowed else "BACKOFF", "reason": why,
                        "at_utc": now.isoformat(), "limit": RECOVERY_LIMIT}
            if allowed and action == "REISSUE":
                try:
                    mint(record, now.replace(microsecond=0),
                         datetime.fromisoformat(record["deadline_utc"]))
                except Exception as failure:  # noqa: BLE001 - not verified now: asked again later
                    allowed = False
                    recovery |= {"state": "WAITING", "reason": f"{why}:{type(failure).__name__}"}
            if allowed:
                record["recoveries"] = [*record.get("recoveries", []), now.isoformat()][-50:]
                note(record, "RECOVERY", action=action, reason=why)
                act = action
            recovery["used"] = len(record.get("recoveries", []))
        if before.get("state") != recovery["state"]:
            note(record, "RECOVERY_STATE", state=recovery["state"], reason=recovery.get("reason"))
        sample(record, now, action, why)
        publish(record, recovery)
        rs.replace_private(rs.session_path(), json.dumps(record))
        rs.log(event="OK", deadline_utc=record["deadline_utc"], action=action, reason=why)
    if act == "RESTART":
        # Outside the lock: the owner's stop must never wait for a restart.
        outcome = run([os.environ["VSIGNAL_LAUNCHER"], "recover"], capture_output=True, text=True,
                      stdin=subprocess.DEVNULL, timeout=420)
        with rs.session_lock():
            still = current().get("session_id") == record["session_id"]
            if still:
                note(record, "RESTART_RESULT", returncode=outcome.returncode)
            elif not rs.session_path().exists():
                rs.stop_agent()  # ended meanwhile: nothing may keep observing
    if not act:
        try:
            background_alerts(record)
        except Exception as failure:  # noqa: BLE001 - recording never stops supervision
            rs.log(event="ALERTS_UNAVAILABLE", reason=type(failure).__name__)


def finish(record: dict, reason: str) -> None:
    note(record, "ENDING", reason=reason)
    rs._end(reason)


# --- reading -----------------------------------------------------------------

def status() -> dict:
    record = current()
    if not record:
        return {"active": rs.session_path().exists(), "continuous": False}
    return {"active": True, "continuous": True, **{name: record.get(name) for name in (
        "session_id", "valid_from_utc", "deadline_utc", "max_until_utc", "timeframes", "soak",
        "recovery", "profile", "observing_since_utc")}}


def sessions() -> list[dict]:
    folder = rs.support() / "readonly-evidence"
    return sorted(folder.glob("*.jsonl")) if folder.is_dir() else []


def report(session_id: str | None = None) -> dict:
    """Durable evidence for one session, computed from what was recorded. Reads only."""
    from app.platform import market_hours

    paths = sessions()
    if session_id:
        paths = [path for path in paths if path.stem == session_id]
    if not paths:
        return {"state": "NO_SESSION"}
    rows = [json.loads(line) for line in paths[-1].read_text().splitlines() if line.strip()]
    sid = paths[-1].stem
    ledger = [json.loads(line) for line in rs.ledger_path().read_text().splitlines()
              if line.strip()]
    ledger = [row for row in ledger if row.get("session_id") == sid]
    begun = next(row for row in ledger if row["event"] == "STARTED")
    ended = next((row for row in ledger if row["event"] == "ENDED"), None)
    renewed = [row for row in ledger if row["event"] == "RENEWED"]
    deadline = datetime.fromisoformat((renewed or [begun])[-1]["deadline_utc"])
    now = rs.now_utc()
    stop = min(now, deadline, datetime.fromisoformat(ended["ended_utc"]) if ended else now)
    ws = rs.workspace(begun["user_id"])
    sessions_text, offset = market_hours.calendar(ws / "mt5-demo-state.json")
    switched = [row for row in rows if row["event"] == "MONITORING"]
    frames = {}
    for tf, seconds in (("M15", 900), ("H1", 3600)):
        spans, since = [], None
        for row in switched:  # only while the owner's switch was on is a candle due
            if tf not in row["timeframes"]:
                continue
            at = datetime.fromisoformat(row["at_utc"])
            if row["enabled"] and since is None:
                since = at
            elif not row["enabled"] and since is not None:
                spans.append((since, at))
                since = None
        if since is not None:
            spans.append((since, stop))
        expected, unknown = [], 0
        for first, last in spans:
            close = (int(first.timestamp()) // seconds + 1) * seconds
            while close + 120 <= last.timestamp():
                moment = datetime.fromtimestamp(close, UTC)
                is_open = market_hours.open_at(sessions_text, offset, moment + timedelta(seconds=3))
                if is_open is None:
                    unknown += 1
                elif is_open:
                    expected.append((moment - timedelta(seconds=seconds)).isoformat())
                close += seconds
        with sqlite3.connect(f"file:{ws / f'journal-{tf}.db'}?mode=ro", uri=True) as db:
            cycles = db.execute(
                "SELECT bar_open, verification, reason FROM cycles WHERE bar_open>=? "
                "ORDER BY id", ((min((s for s, _ in spans), default=now)
                                 - timedelta(seconds=seconds)).isoformat(),)).fetchall()
        by_bar: dict[str, list] = {}
        for bar, verification, why in cycles:
            by_bar.setdefault(bar, []).append((verification, why))
        missed = [{"candle": bar, "outcome": (by_bar.get(bar) or [("NOT_RECORDED", "")])[-1][0],
                   "reason": (by_bar.get(bar) or [("", "no record")])[-1][1][:120]}
                  for bar in expected
                  if not any(v == "BROKER_VERIFIED" for v, _ in by_bar.get(bar, []))]
        frames[tf] = {
            "expected": len(expected), "completed": len(expected) - len(missed),
            "missed": missed, "calendar_unknown": unknown,
            "duplicate_decisions": sum(
                sum(v not in ("MISSED", "CLAIMED") for v, _ in items) > 1
                for items in by_bar.values())}
    samples = [row for row in rows if row["event"] == "SAMPLE"]
    healthy = [row for row in samples if row["action"] == "NONE"]

    def peak(name: str) -> float | None:
        return max((row[name]["rss_mb"] for row in samples if row.get(name)), default=None)

    begin = datetime.fromisoformat(begun["valid_from_utc"])
    hours = (stop - begin).total_seconds() / 3600
    if not ended:
        state = "SOAK_RUNNING" if begun.get("soak") else "RUNNING"
    elif ended["reason"] == "DEADLINE":
        state = "SOAK_COMPLETED" if begun.get("soak") else "COMPLETED"
    else:
        state = "ENDED_EARLY"
    return {
        "state": state, "session_id": sid, "from_utc": begun["valid_from_utc"],
        "deadline_utc": deadline.isoformat(), "hours_elapsed": round(hours, 2),
        "timeframes": frames,
        "uptime_samples": {"healthy": len(healthy), "total": len(samples)},
        "recoveries": [{key: row.get(key) for key in ("at_utc", "action", "reason")}
                       for row in rows if row["event"] == "RECOVERY"],
        "approval_rolls": sum(row["event"] == "OBSERVATION_APPROVAL_ROLLED" for row in rows),
        "peak_memory_mb": {name: peak(name) for name in ("agent", "engine", "web")},
        "last_sample": samples[-1] if samples else None,
        "ended": {key: ended.get(key) for key in (
            "reason", "ended_utc", "grants_removed", "kill", "mode")} if ended else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="continuous")
    sub = parser.add_subparsers(dest="command", required=True)
    begin = sub.add_parser("start")
    begin.add_argument("--hours", type=int, required=True)
    begin.add_argument("--max-hours", type=int)
    begin.add_argument("--timeframe", action="append", choices=rs.TIMEFRAMES)
    begin.add_argument("--soak", action="store_true")
    more = sub.add_parser("renew")
    more.add_argument("--hours", type=int, required=True)
    switch = sub.add_parser("monitor")
    switch.add_argument("state", choices=("on", "off"))
    switch.add_argument("timeframes", nargs="*", choices=rs.TIMEFRAMES)
    read = sub.add_parser("report")
    read.add_argument("session", nargs="?")
    for name in ("watch", "status"):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            answer = start(args.hours, args.max_hours or args.hours,
                           tuple(args.timeframe or rs.TIMEFRAMES), args.soak)
            answer = {key: answer[key] for key in ("session_id", "deadline_utc", "max_until_utc")}
        elif args.command == "renew":
            answer = renew(args.hours)
        elif args.command == "monitor":
            answer = monitor(args.state == "on", tuple(args.timeframes or rs.TIMEFRAMES))
        elif args.command == "report":
            answer = report(args.session)
        elif args.command == "watch":
            watch()
            return 0
        else:
            answer = status()
        print(json.dumps(answer))
    except Refused as failure:
        print(rs.refusal(failure))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
