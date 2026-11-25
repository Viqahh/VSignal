"""Owner-operated authorization for exactly one MT5 Mobile test message.

Run by the VSignal.app launcher, never by the website:

    mobile_uat.py preflight | authorize --review ID --start HH:MM|now --until HH:MM
                  | build | restore | step | enter-id | verify-start
                  | revoke [--reason R] | watch | status

- Default OFF. A window is at most 30 minutes, may start at most two hours ahead, and
  allows one message. A used review id is never accepted again.
- It is independent of order authorization and refused beside any order constant, approval,
  session or released kill switch. It never changes one.
- The independent launchd cutoff is confirmed before either grant copy (engine, host) is
  written, and removes them at the deadline or on any safety failure.
- Ongoing alert delivery (`--hours --messages --kind`) is a separate, explicitly bounded scope
  (at most 24 h and 50 messages, named kinds). It shares this path and its exclusions, never the
  test's authorization, and begins with its own confirmed test.
- The end is the owner's own clock time, never later than 30 minutes after the start.
- `build` derives the temporary build from the installed default release: a copy with exactly the
  two mobile lines changed, its digest written into the authorization. Only that build may start,
  only while the authorization stands, and `revoke` (or the next launch) puts the default back.
- It sends nothing: the static mobile constants and the EA's compile gate stay off in the
  default build, and a mobile-capable build starts only under such a grant.
- The MetaQuotes ID is read from standard input (a hidden native dialog), checked against the
  account's own pairing, handed to the running host in a 0600 file it deletes on read, and
  never printed, logged or kept. Revoking ends the pairing too.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readonly_session as rs  # noqa: E402  (shared identity, ledger and launchd helpers)
from readonly_session import Refused  # noqa: E402

LABEL = "com.vsignal.mobile-test"
MAX_MINUTES = 30
EA_NAME = "VSigDemoBridgeMobile.ex5"
MAX_AHEAD = timedelta(hours=2)
REVIEW = re.compile(r"[A-Za-z0-9._-]{8,64}\Z")


def record_path() -> Path:
    return rs.support() / "mobile-test.json"


def ledger_path() -> Path:
    return rs.support() / "mobile-tests.jsonl"


def plist_path() -> Path:
    return rs.plist_path().with_name(f"{LABEL}.plist")


def log_path() -> Path:
    return rs.state_dir() / "logs/mobile-test.log"


def id_path() -> Path:
    return rs.state_dir() / "mobile-id"


def grant_paths(ws) -> tuple[Path, Path]:
    from app.platform.mobile_grant import NAME

    return ws.root / NAME, rs.state_dir() / NAME


def workspace_of(user: str):
    from app.platform.identity import Principal
    from app.platform.workspace import Workspace

    return Workspace.of(Principal(user_id=user, kind="SESSION", email=""))


@contextlib.contextmanager
def locked():
    path = rs.state_dir() / "mobile-test.lock"
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def append(record: dict) -> None:
    with open(ledger_path(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    os.chmod(ledger_path(), 0o600)


def record() -> dict:
    return json.loads(record_path().read_text()) if record_path().exists() else {}


def unsafe(user: str) -> str:
    """Anything that could place an order, or that this module must not run beside."""
    import mt5.demo_terminal as host
    from app.platform.mobile_grant import orders_possible

    if (rs.support() / "demo-session.json").exists():
        return "DEMO_SESSION_PRESENT"
    if (rs.state_dir() / "demo-execution-session.json").exists() or orders_possible(
            workspace_of(user)):
        return "ORDER_CAPABILITY_PRESENT"
    if (host.HOST_DEMO_COMMAND_AUTHORIZED or host.HOST_DEMO_SMOKE_REVIEW_ID
            or host.HOST_DEMO_UAT_REVIEW_ID):
        return "ORDER_CAPABILITY_PRESENT"
    return rs.unsafe(user)


def preflight() -> list[str]:
    """What must be true before an authorization is worth asking for. Reads only."""
    problems = []
    try:
        user, _ = rs.bound_user()
        reason = unsafe(user)
        if reason:
            problems.append(reason)
        # The session this flow opens follows the page: it must show the account tested here.
        with sqlite3.connect(rs.state_dir() / "platform.db") as db:
            row = db.execute("SELECT value FROM user_settings WHERE user_id=? AND "
                             "key='broker:active'", (owner_of(db, user),)).fetchone()
            if (row[0] if row and row[0] else owner_of(db, user)) != user:
                problems.append("PAGE_SHOWS_ANOTHER_ACCOUNT")
    except Refused as refusal:
        problems.append(str(refusal))
    except sqlite3.Error:
        problems.append("ACCOUNT_UNREADABLE")
    if os.environ.get("VSIGNAL_AGENT_DIR"):
        problems.append("NOT_DEFAULT_PROFILE")
    if record():
        problems.append("ALREADY_AUTHORIZED")
    if not ea_source().is_file():
        problems.append("EA_NOT_PREPARED")
    if not experts() or not experts().is_dir():
        problems.append("TERMINAL_FOLDER_MISSING")
    return problems


def owner_of(db, account: str) -> str:
    try:
        row = db.execute("SELECT owner_id FROM broker_accounts WHERE id=?", (account,)).fetchone()
    except sqlite3.OperationalError:  # no second account was ever added
        row = None
    return row[0] if row else account


def ea_source() -> Path:
    return rs.support() / "ea" / EA_NAME


def experts() -> Path | None:
    files = os.environ.get("VSIGNAL_MT5_FILES", "")
    return Path(files).parent / "Experts" if files else None


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def authorize(review: str, start: datetime, until: datetime, *, messages: int | None = None,
              kinds: tuple[str, ...] = ()) -> dict:
    """One test message, or, with `messages`, bounded ongoing alert delivery (its own scope)."""
    from app.platform.mobile_grant import (
        MAX_ALERT_MESSAGES,
        MAX_ALERT_WINDOW,
        MobileAlertsGrant,
        MobileTestGrant,
    )

    longest = int(MAX_ALERT_WINDOW.total_seconds() // 60) if messages else MAX_MINUTES
    if messages is not None and (not 1 <= messages <= MAX_ALERT_MESSAGES or not kinds):
        raise Refused(f"choose 1-{MAX_ALERT_MESSAGES} messages and at least one alert kind")

    if not REVIEW.fullmatch(review):
        raise Refused("the review id needs 8-64 letters, digits, dots, dashes or underscores")
    if not ea_source().is_file():
        raise Refused("the notification-only EA is not prepared")
    with locked():
        now = rs.now_utc().replace(microsecond=0)
        start = max(start.astimezone(UTC).replace(microsecond=0), now)
        until = until.astimezone(UTC).replace(microsecond=0)
        if not timedelta(minutes=1) <= until - start <= timedelta(minutes=longest):
            raise Refused(f"the window must be 1-{longest} minutes and end after it starts")
        if start - now > MAX_AHEAD:
            raise Refused("the window may start at most two hours ahead")
        user, device = rs.bound_user()
        if record_path().exists() or plist_path().exists():
            raise Refused("a mobile test authorization already exists; revoke it first")
        used = ledger_path().read_text().splitlines() if ledger_path().exists() else []
        if review in {json.loads(line).get("review_id") for line in used if line.strip()}:
            raise Refused("this review id was already used")
        ws = workspace_of(user)
        if id_path().exists() or any(path.exists() for path in grant_paths(ws)):
            raise Refused("leftover mobile test state exists; revoke it first")
        reason = unsafe(user)
        if reason:
            raise Refused(reason)
        binding = os.environ.get("VSIGNAL_MT5_DEMO_BINDING", "")
        login = os.environ.get("VSIGNAL_MT5_DEMO_LOGIN", "")
        fields = dict(
            grant_id=secrets.token_hex(16), review_id=review,
            user_id=user, device_id=device, account_binding=binding,
            account_masked=f"****{login[-3:]}", valid_from_utc=start, valid_until_utc=until)
        grant = (MobileAlertsGrant(scope="MOBILE_ALERTS_BOUNDED", max_messages=messages,
                                   kinds=kinds, **fields) if messages else
                 MobileTestGrant(scope="MOBILE_TEST_ONLY", max_messages=1, **fields))
        entry = {"scope": grant.scope, "grant_id": grant.grant_id, "review_id": review,
                 "user_id": user, "account_masked": grant.account_masked, "phase": "STARTING",
                 "requested_utc": now.isoformat(), "valid_from_utc": start.isoformat(),
                 "deadline_utc": grant.valid_until_utc.isoformat(),
                 "max_messages": grant.max_messages, "kinds": list(kinds)}
        rs.write_private(record_path(), json.dumps(entry), exclusive=True)
    try:  # lock released: the cutoff's own first pass takes it
        rs.register_job(LABEL, plist_path(), log_path(),
                        (Path(__file__).resolve(), Path(rs.__file__).resolve()))
    except Exception as failure:
        with locked():
            rs.unregister_job(LABEL, plist_path())
            record_path().unlink(missing_ok=True)
        raise Refused(f"cutoff not verified ({failure}); nothing was granted") from failure
    with locked():
        if record().get("grant_id") != grant.grant_id:
            raise Refused("the authorization was ended before its grant was written")
        try:
            for path in grant_paths(ws):
                rs.write_private(path, grant.model_dump_json(), exclusive=True)
            target = experts() / EA_NAME
            if target.exists():
                raise Refused(f"{EA_NAME} already exists in the terminal")
            shutil.copyfile(ea_source(), target)
            os.chmod(target, 0o600)
            entry["ea_sha256"] = digest(target)
            entry["phase"] = "GRANTED"
            rs.write_private(record_path(), json.dumps(entry))
        except Exception as failure:
            _end("GRANT_FAILED")
            raise Refused(f"the grant could not be written ({failure}); rolled back") from failure
        append({"event": "GRANTED", **entry})
    return entry


def current_grant():
    from app.platform.mobile_grant import load

    user = record().get("user_id") or rs.bound_user()[0]
    grants = [load(path) for path in grant_paths(workspace_of(user))]
    if grants[0] is None or grants[0] != grants[1]:
        raise Refused("no mobile test authorization, or its two copies differ")
    return grants[0]


# --- the temporary build -----------------------------------------------------

FLIPS = {"services/engine/app/platform/alerts.py": ("MOBILE_SEND_AUTHORIZED = False",
                                                    "MOBILE_SEND_AUTHORIZED = True"),
         "mt5/demo_terminal.py": ("HOST_MOBILE_SEND_AUTHORIZED = False",
                                  "HOST_MOBILE_SEND_AUTHORIZED = True")}


def runtime_link() -> Path:
    return rs.support() / "runtime"


def mobile_build() -> Path:
    return rs.support() / "runtime-releases" / "mobile-test-build"


def build_digest(root: Path) -> str:
    """Every source file the engine and host run, by path and content."""
    h = hashlib.sha256()
    for base in ("services/engine/app", "mt5"):
        for path in sorted((root / base).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                h.update(f"{path.relative_to(root)}\0{digest(path)}\n".encode())
    return h.hexdigest()


def relink(target: Path) -> None:
    temporary = runtime_link().with_name("runtime.next")
    temporary.unlink(missing_ok=True)
    temporary.symlink_to(target, target_is_directory=True)
    os.replace(temporary, runtime_link())


def build() -> dict:
    """Derive the temporary build and point the runtime at it. Services are stopped by the caller."""
    grant = current_grant()
    default = runtime_link().resolve()
    target = mobile_build()
    with locked():
        entry = record()
        if entry.get("grant_id") != grant.grant_id:
            raise Refused("the authorization changed")
        if default == target:
            return {"build": str(target)}
        if target.exists():
            shutil.rmtree(target)  # this module's own derived copy, never a release
        # A copy-on-write clone where the volume supports it, an ordinary copy otherwise.
        if subprocess.run(["cp", "-cR", f"{default}", f"{target}"],
                          capture_output=True).returncode != 0:
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(default, target, symlinks=True)
        for name, (off, on) in FLIPS.items():
            path = target / name
            text = path.read_text()
            if len(re.findall(rf"^{re.escape(off)}$", text, re.M)) != 1:
                raise Refused(f"{name} does not hold its flag exactly once")
            path.write_text(re.sub(rf"^{re.escape(off)}$", on, text, flags=re.M))
        entry |= {"default_runtime": str(default), "build_digest": build_digest(target)}
        rs.write_private(record_path(), json.dumps(entry))
        relink(target)
    return {"build": str(target)}


def restore() -> dict:
    """Put the default release back. Safe to repeat; needs no authorization."""
    target = mobile_build()
    if runtime_link().resolve() != target.resolve():
        return {"restored": False}
    default = record().get("default_runtime")
    if not default or not Path(default).is_dir():
        releases = [path for path in target.parent.iterdir() if path != target and (
            path / "APPROVED_COMMIT").is_file()]
        wanted = (target / "APPROVED_COMMIT").read_text()
        default = next((str(path) for path in sorted(releases, reverse=True)
                        if (path / "APPROVED_COMMIT").read_text() == wanted), None)
    if not default:
        raise Refused("the default release was not found")
    relink(Path(default))
    return {"restored": True, "runtime": default}


def step() -> dict:
    """The first thing still missing before a test may be requested. Reads only."""
    from app.platform import alerts

    entry = record()
    if not entry:
        return {"step": "AUTHORIZE"}
    grant = current_grant()
    now = rs.now_utc()
    if now < grant.valid_from_utc:
        return {"step": "WAIT_WINDOW", "at": grant.valid_from_utc.astimezone().strftime("%H:%M")}
    if now >= grant.valid_until_utc:
        return {"step": "EXPIRED"}
    if runtime_link().resolve() != mobile_build().resolve():
        return {"step": "BUILD"}
    if not rs.session_path().exists():
        return {"step": "SESSION"}
    try:
        book = json.loads((Path(os.environ["VSIGNAL_MT5_FILES"]) / "VSignalDemoState.json")
                          .read_text())
        age = abs(now - datetime.fromisoformat(book["read_at_utc"]))
        ea = book.get("ea") or {}
    except (OSError, ValueError, KeyError):
        return {"step": "TERMINAL"}
    if age > timedelta(seconds=30):
        return {"step": "TERMINAL"}
    if ea.get("order_code") is not False or not ea.get("notify_code"):
        return {"step": "EA"}
    if not ea.get("notify_enabled") or not ea.get("read_only"):
        return {"step": "EA_INPUTS"}
    if not ea.get("terminal_push"):
        return {"step": "TERMINAL_PUSH"}
    with sqlite3.connect(rs.state_dir() / "platform.db") as db:
        settings = dict(db.execute("SELECT key, value FROM user_settings WHERE user_id=?",
                                   (grant.user_id,)))
    if settings.get("mobile:opted_in") != "ON":
        return {"step": "PAIR"}
    report = alerts.host_report(settings, settings.get("mobile:agent_id"), now)
    if not report:
        return {"step": "HOST"}
    if report.get("mobile_pairing") != settings.get("mobile:pairing_id"):
        return {"step": "ENTER_ID"}
    return {"step": "READY", "until": grant.valid_until_utc.astimezone().strftime("%H:%M")}


def verify_start() -> dict:
    """May a mobile-capable build start? Only under a scheduled or current grant."""
    grant = current_grant()
    if rs.now_utc() >= grant.valid_until_utc:
        raise Refused("the mobile test authorization has expired")
    if not plist_path().exists():
        raise Refused("the independent cutoff is not registered")
    if grant.account_binding != os.environ.get("VSIGNAL_MT5_DEMO_BINDING"):
        raise Refused("the mobile test authorization is bound to another account")
    if runtime_link().resolve() != mobile_build().resolve() or (
            build_digest(mobile_build()) != record().get("build_digest")):
        raise Refused("this build is not the one the authorization names")
    reason = unsafe(grant.user_id)
    if reason:
        raise Refused(reason)
    return {"review_id": grant.review_id, "account": grant.account_masked,
            "until_utc": grant.valid_until_utc.isoformat()}


def enter_id(presented: str, wait: int = 45) -> dict:
    from app.platform.alerts import mobile_id_matches

    grant = current_grant()
    if not grant.current(rs.now_utc()):
        raise Refused("the mobile test window is not open")
    with sqlite3.connect(rs.state_dir() / "platform.db") as db:
        settings = dict(db.execute("SELECT key, value FROM user_settings WHERE user_id=? AND "
                                   "key LIKE 'mobile:%'", (grant.user_id,)))
    if settings.get("mobile:opted_in") != "ON":
        raise Refused("prepare the ID on the Peringatan Pintar page first")
    if not mobile_id_matches(settings.get("mobile:id_hash", ""), presented):
        raise Refused("this ID differs from the one prepared on the page")
    rs.write_private(id_path(), presented, exclusive=True)
    try:
        for _ in range(wait):
            if not id_path().exists():
                return {"accepted": True}
            time.sleep(1)
        raise Refused("the host did not take the ID; nothing was kept")
    finally:
        id_path().unlink(missing_ok=True)


def revoke(reason: str) -> dict:
    with locked():
        return _end(reason)


def _end(reason: str) -> dict:
    """Remove grant, ID, unclaimed local message and pairing. Idempotent; sends nothing."""
    entry = record()
    user = entry.get("user_id") or rs.bound_user()[0]
    ws = workspace_of(user)
    removed = []
    files = os.environ.get("VSIGNAL_MT5_FILES", "")
    local = Path(files) / "VSignalDemoMobileAlert.txt" if files else None
    installed = experts() / EA_NAME if experts() else None
    ours = installed if (installed and installed.is_file()
                         and digest(installed) == entry.get("ea_sha256")) else None
    for path in (*grant_paths(ws), id_path(), *([local] if local else []),
                 *([ours] if ours else [])):
        if path.exists():
            path.unlink()
            removed.append(path.name)
    from app.platform.alerts import MobileOutbox
    from app.platform.identity import Store

    store = Store(rs.state_dir() / "platform.db")
    queue = MobileOutbox(store.open)
    test = queue.last_test(user)
    in_flight = queue.pair(user, None, rs.now_utc())
    result = {"event": "ENDED", **entry, "reason": reason, "ended_utc": rs.now_utc().isoformat(),
              "removed": removed, "pairing_ended": True,
              "in_flight_not_recallable": in_flight,
              "last_test": {name: test[name] for name in ("alert_id", "state", "created_utc")}
              if test else None}
    for marker in rs.state_dir().glob("mobile-used-*"):
        marker.unlink()
    append(result)
    record_path().unlink(missing_ok=True)
    rs.log(**result)
    rs.unregister_job(LABEL, plist_path())  # last: inside the job this ends the job
    return result


def watch() -> None:
    with locked():
        entry = record()
        if not entry:
            rs.log(event="NO_AUTHORIZATION")
            rs.unregister_job(LABEL, plist_path())
            return
        try:
            now = rs.now_utc()
            if now >= datetime.fromisoformat(entry["deadline_utc"]):
                reason = "DEADLINE"
            elif entry["phase"] == "STARTING":
                began = datetime.fromisoformat(entry["requested_utc"])
                reason = "STARTUP_TIMEOUT" if now - began > timedelta(seconds=120) else ""
            else:
                current_grant()
                reason = unsafe(entry["user_id"])
        except Exception as failure:  # noqa: BLE001 - an unverifiable state is a failure
            reason = f"CHECK_FAILED:{type(failure).__name__}"
        if reason:
            _end(reason)
        else:
            rs.log(event="OK", deadline_utc=entry["deadline_utc"])


def status() -> dict:
    entry = record()
    if not entry:
        return {"active": False, "open": False, "line": "none"}
    start, end = (datetime.fromisoformat(entry[key]) for key in ("valid_from_utc", "deadline_utc"))
    now = rs.now_utc()
    opened = start <= now < end
    what = ("one test" if entry.get("max_messages", 1) == 1 and not entry.get("kinds")
            else f"up to {entry['max_messages']} alerts")
    return {"active": True, "open": opened, "scope": entry.get("scope"),
            "account_masked": entry.get("account_masked"), "deadline_utc": entry["deadline_utc"],
            "max_messages": entry.get("max_messages", 1), "kinds": entry.get("kinds", []), "line": (
        f"{what}, {'open until' if opened else 'opens ' + start.astimezone().strftime('%H:%M') + ', until'}"
        f" {end.astimezone().strftime('%H:%M')}")}


def clock(text: str) -> datetime:
    """A local wall-clock time today, or tomorrow just after midnight."""
    parsed = datetime.strptime(text, "%H:%M")
    local = datetime.now().astimezone()
    moment = local.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)
    return moment + timedelta(days=1) if local - moment > timedelta(hours=12) else moment


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mobile_uat")
    sub = parser.add_subparsers(dest="command", required=True)
    grant = sub.add_parser("authorize")
    grant.add_argument("--review", required=True)
    grant.add_argument("--start", required=True, help="local HH:MM today, or 'now'")
    grant.add_argument("--until", help="local HH:MM, at most 30 minutes later")
    grant.add_argument("--hours", type=int, help="ongoing alert delivery: 1-24 hours")
    grant.add_argument("--messages", type=int, help="ongoing alert delivery: message cap")
    grant.add_argument("--kind", action="append", default=[], help="ongoing: an alert kind")
    end = sub.add_parser("revoke")
    end.add_argument("--reason", default="OWNER_REVOKED")
    for name in ("preflight", "build", "restore", "step", "enter-id", "verify-start", "watch",
                 "status"):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    try:
        if args.command == "authorize":
            start = rs.now_utc() if args.start == "now" else clock(args.start)
            if args.messages is not None:
                if not args.hours or not 1 <= args.hours <= 24:
                    raise Refused("ongoing delivery needs 1-24 hours")
                until = start + timedelta(hours=args.hours)
            elif not args.until:
                raise Refused("a test needs its end time")
            else:
                until = clock(args.until)
            print(json.dumps(authorize(args.review, start, until, messages=args.messages,
                                       kinds=tuple(args.kind))))
        elif args.command in ("preflight", "build", "restore", "step"):
            print(json.dumps(globals()[args.command]()))
        elif args.command == "enter-id":
            print(json.dumps(enter_id(sys.stdin.readline(80).strip())))
        elif args.command == "verify-start":
            print(json.dumps(verify_start()))
        elif args.command == "revoke":
            revoke(args.reason)
        elif args.command == "watch":
            watch()
        else:
            print(json.dumps(status()))
    except (Refused, ValueError) as refusal:
        # Validation text can repeat its input; only this module's own words are shown.
        print(json.dumps({"refused": str(refusal) if isinstance(refusal, Refused)
                          else "invalid input"}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
