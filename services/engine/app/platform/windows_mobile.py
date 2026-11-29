"""Windows owner grants for the existing MT5 Mobile outbox and notifier EA."""

from __future__ import annotations

import json
import os
import re
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.platform import alerts, config, mobile_grant, windows_session
from app.platform.cutoff_lease import current as cutoff_current
from app.platform.host_fs import open_private
from app.platform.identity import USER_ID, Store

POLICY = "windows-mobile-policy.json"
RECORD = "windows-mobile.json"
LEDGER = "windows-mobile-reviews.jsonl"
REVIEW = re.compile(r"[A-Za-z0-9._-]{8,64}\Z")


def _read(path: Path, limit: int = 4096) -> bytes:
    fd = open_private(path, os.O_RDONLY)
    try:
        if os.fstat(fd).st_size > limit:
            raise windows_session.Refused("oversized protected mobile record")
        return os.read(fd, limit + 1)
    finally:
        os.close(fd)


def _record() -> dict | None:
    try:
        value = json.loads(_read(windows_session.state_dir() / RECORD))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def _policy(user_id: str) -> dict:
    value = json.loads(_read(windows_session._workspace(user_id).root / POLICY))
    if not isinstance(value, dict) or set(value) != {
        "scope", "review_id", "user_id", "device_id", "account_binding",
        "account_masked", "server", "valid_until_utc",
    } or value["scope"] != "WINDOWS_MOBILE_CAPABILITY" or not REVIEW.fullmatch(
        str(value["review_id"])
    ) or value["user_id"] != user_id:
        raise windows_session.Refused("owner notification policy is invalid")
    now = datetime.now(UTC)
    book = windows_session._book(now)
    device = _enrolled_device(user_id)
    if (value["device_id"], value["account_binding"], value["account_masked"],
        value["server"]) != (device, book.account_binding, book.login_masked, book.server):
        raise windows_session.Refused("notification policy differs from the bound account")
    try:
        until = datetime.fromisoformat(value["valid_until_utc"])
        if until.utcoffset() != timedelta(0) or now >= until:
            raise ValueError("expired")
    except (TypeError, ValueError) as exc:
        raise windows_session.Refused("notification policy is expired") from exc
    return value


def _enrolled_device(user_id: str) -> str:
    """Build verification runs with the agent stopped; enrollment must still be exact."""
    from mt5.vsignal_agent import device_fingerprint

    device = device_fingerprint()
    with Store(config.database()).open() as db:
        count = db.execute(
            "SELECT COUNT(*) FROM agents WHERE user_id=? AND device_id=? AND revoked=0",
            (user_id, device),
        ).fetchone()[0]
    if count != 1:
        raise windows_session.Refused("notification host enrollment changed")
    return device


def policy_for_review(review: str) -> str:
    if not REVIEW.fullmatch(review):
        raise windows_session.Refused("invalid notification review ID")
    found = []
    for child in config.workspaces().iterdir():
        if USER_ID.fullmatch(child.name) and (child / POLICY).is_file():
            try:
                if _policy(child.name)["review_id"] == review:
                    found.append(child.name)
            except (OSError, ValueError, windows_session.Refused):
                continue
    if len(found) != 1:
        raise windows_session.Refused("exactly one current owner notification policy must match")
    return found[0]


def authorize(store: Store, user_id: str) -> dict:
    """Owner password is checked by the authenticated API before this policy is saved."""
    now = datetime.now(UTC).replace(microsecond=0)
    with windows_session.session_lock():
        if (windows_session.state_dir() / RECORD).exists():
            raise windows_session.Refused("end the notification grant first")
        book = windows_session._book(now)
        device = windows_session._device(store, user_id, now)
        value = {
            "scope": "WINDOWS_MOBILE_CAPABILITY", "user_id": user_id,
            "review_id": f"MOBILE-{now:%Y%m%dT%H%M%SZ}-{secrets.token_hex(4)}",
            "device_id": device, "account_binding": book.account_binding,
            "account_masked": book.login_masked, "server": book.server,
            "valid_until_utc": (now + timedelta(days=1)).isoformat(),
        }
        windows_session._write(windows_session._workspace(user_id).root / POLICY,
                               json.dumps(value))
        return {"review_id": value["review_id"],
                "valid_until_utc": value["valid_until_utc"]}


def status(user_id: str) -> dict:
    try:
        policy = json.loads(_read(windows_session._workspace(user_id).root / POLICY))
        visible = {"review_id": policy["review_id"],
                   "valid_until_utc": policy["valid_until_utc"],
                   "used": _review_used(policy["review_id"])}
    except (OSError, ValueError, KeyError, windows_session.Refused):
        visible = None
    record = _record()
    return {"policy": visible,
            "session": record if record and record.get("user_id") == user_id else None}


def _review_used(review: str) -> bool:
    path = windows_session.state_dir() / LEDGER
    try:
        return any(json.loads(line).get("review_id") == review
                   for line in _read(path, 65536).decode().splitlines() if line)
    except FileNotFoundError:
        return False


def _append(review: str, event: str, reason: str = "") -> None:
    path = windows_session.state_dir() / LEDGER
    fd = open_private(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    try:
        os.write(fd, (json.dumps({"review_id": review, "event": event,
                                  "reason": reason, "utc": datetime.now(UTC).isoformat()})
                      + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)


def _workers(notifier: bool) -> None:
    session = windows_session._record()
    trader = bool(session and session.get("scope") == "DEMO")
    windows_session._workers(trader, notifier=notifier)


def start(store: Store, user_id: str, review: str, *, minutes: int,
          messages: int | None = None, kinds: tuple[str, ...] = (),
          beside_demo: bool = False) -> dict:
    """A separate, bounded owner grant; no notification is queued here."""
    now = datetime.now(UTC).replace(microsecond=0)
    if not cutoff_current(now) or not alerts.MOBILE_SEND_AUTHORIZED:
        raise windows_session.Refused("reviewed notification build and cutoff are required")
    from mt5.demo_terminal import HOST_MOBILE_SEND_AUTHORIZED

    if not HOST_MOBILE_SEND_AUTHORIZED:
        raise windows_session.Refused("host notification capability is disabled")
    with windows_session.session_lock():
        policy = _policy(user_id)
        if (policy["review_id"] != review or _review_used(review) or
            (windows_session.state_dir() / RECORD).exists()):
            raise windows_session.Refused("notification review was used or does not match")
        session = windows_session._record()
        if (session is None or session.get("user_id") != user_id or
            session.get("phase") not in ("ACTIVE", "PAUSED") or
            datetime.fromisoformat(session["deadline_utc"]) <= now):
            raise windows_session.Refused("current account monitoring session is required")
        if session["scope"] == "DEMO" and (messages is None or not beside_demo):
            raise windows_session.Refused("Demo coexistence needs explicit bounded-alert approval")
        if session["scope"] != "DEMO" and beside_demo:
            raise windows_session.Refused("Demo coexistence applies only to a Demo session")
        if messages is None:
            if not 1 <= minutes <= 30 or kinds or beside_demo:
                raise windows_session.Refused("test grant must be one message within 30 minutes")
        elif (not 1 <= minutes <= 1440 or not 1 <= messages <= 50 or not kinds or
              any(kind not in alerts.OPTABLE or kind in alerts.IN_APP_ONLY for kind in kinds)):
            raise windows_session.Refused("bounded alerts need 1–24 hours, 1–50 messages and eligible kinds")
        end = now + timedelta(minutes=minutes)
        if end > datetime.fromisoformat(policy["valid_until_utc"]) or (
            session["scope"] != "DEMO" and end > datetime.fromisoformat(session["deadline_utc"])
        ):
            raise windows_session.Refused("notification window exceeds owner or monitoring approval")
        settings = store.settings(user_id)
        if (settings.get("mobile:opted_in") != "ON" or not settings.get("mobile:id_hash")
            or not settings.get("mobile:pairing_id") or not settings.get("mobile:agent_id")):
            raise windows_session.Refused("pair the account's MetaQuotes ID and host first")
        ws = windows_session._workspace(user_id)
        if (mobile_grant.load(ws.root / mobile_grant.NAME) or
            (windows_session.agent_dir() / mobile_grant.NAME).exists()):
            raise windows_session.Refused("leftover notification grant must be revoked")
        fields = dict(grant_id=secrets.token_hex(16), review_id=review,
                      user_id=user_id, device_id=policy["device_id"],
                      account_binding=policy["account_binding"],
                      account_masked=policy["account_masked"],
                      valid_from_utc=now, valid_until_utc=end)
        grant = (mobile_grant.MobileTestGrant(scope="MOBILE_TEST_ONLY", max_messages=1,
                                             **fields) if messages is None else
                 mobile_grant.MobileAlertsGrant(scope="MOBILE_ALERTS_BOUNDED",
                                                max_messages=messages, kinds=kinds,
                                                beside_demo=beside_demo, **fields))
        record = {"user_id": user_id, "review_id": review, "grant_id": grant.grant_id,
                  "scope": grant.scope, "account_masked": grant.account_masked,
                  "deadline_utc": end.isoformat(), "max_messages": grant.max_messages,
                  "kinds": list(kinds), "beside_demo": beside_demo}
        try:
            windows_session._write(windows_session.state_dir() / RECORD, json.dumps(record))
            windows_session._write(ws.root / mobile_grant.NAME, grant.model_dump_json())
            windows_session._write(windows_session.agent_dir() / mobile_grant.NAME,
                                   grant.model_dump_json())
            _workers(True)
            if mobile_grant.permitted(ws, now)[0] != grant:
                raise windows_session.Refused("notification grant is not permitted by this session")
            _append(review, "GRANTED")
        except BaseException:
            _end_locked(store, "GRANT_FAILED")
            raise
        return record


def enter_id(store: Store, user_id: str, presented: str) -> None:
    """The owner supplies the ID on private stdin; the host consumes a one-use file."""
    with windows_session.session_lock():
        record = _record()
        if not record or record.get("user_id") != user_id:
            raise windows_session.Refused("this account has no notification grant")
        grant = mobile_grant.load(windows_session._workspace(user_id).root / mobile_grant.NAME)
        if (grant is None or not grant.current(datetime.now(UTC)) or
            grant.grant_id != record.get("grant_id")):
            raise windows_session.Refused("notification grant is expired or changed")
        settings = store.settings(user_id)
        if not alerts.mobile_id_matches(settings.get("mobile:id_hash", ""), presented):
            raise windows_session.Refused("ID differs from the account's website pairing")
        path = windows_session.agent_dir() / "mobile-id"
        if path.exists():
            raise windows_session.Refused("previous ID handoff has not been consumed")
        fd = open_private(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        try:
            os.write(fd, presented.encode("ascii"))
            os.fsync(fd)
        finally:
            os.close(fd)


def _end_locked(store: Store, reason: str) -> dict:
    record = _record()
    if record is None:
        return {"active": False, "reason": reason}
    user_id = record["user_id"]
    ws = windows_session._workspace(user_id)
    raw_files = os.environ.get("VSIGNAL_WINDOWS_HOST_FILES", "")
    paths = [ws.root / mobile_grant.NAME,
             windows_session.agent_dir() / mobile_grant.NAME,
             windows_session.agent_dir() / "mobile-id"]
    if (raw_files and Path(raw_files).is_absolute() and
        (Path(raw_files) / "VSignalHostOnly.marker").is_file()):
        paths.append(Path(raw_files) / "VSignalDemoMobileAlert.txt")
    for path in paths:
        path.unlink(missing_ok=True)
    try:
        _workers(False)
    except (OSError, windows_session.Refused):
        pass  # Both grant copies are gone; no new message can be leased.
    in_flight = alerts.MobileOutbox(store.open).release(user_id)
    (windows_session.agent_dir() / f"mobile-used-{record['grant_id']}").unlink(missing_ok=True)
    _append(record["review_id"], "ENDED", reason)
    (windows_session.state_dir() / RECORD).unlink(missing_ok=True)
    return {"active": False, "reason": reason,
            "in_flight_not_recallable": in_flight}


def revoke(store: Store, user_id: str, reason: str = "OWNER_REVOKED") -> dict:
    if (windows_session.state_dir() / RECORD).exists() and _record() is None:
        stop_all("CORRUPT_OWNER_REVOKED")
    with windows_session.session_lock():
        record = _record()
        if record and record.get("user_id") != user_id:
            raise windows_session.Refused("another account owns the notification grant")
        result = _end_locked(store, reason)
        (windows_session._workspace(user_id).root / POLICY).unlink(missing_ok=True)
        return result


def stop_all(reason: str = "RUNTIME_STOPPED") -> dict:
    with windows_session.session_lock():
        store = Store(config.database())
        result = _end_locked(store, reason)
        try:
            _workers(False)
        except (OSError, windows_session.Refused):
            pass
        # A damaged record cannot leave an orphaned account or host grant.
        for child in config.workspaces().iterdir():
            if USER_ID.fullmatch(child.name):
                if (child / mobile_grant.NAME).exists():
                    (child / mobile_grant.NAME).unlink()
                    alerts.MobileOutbox(store.open).release(child.name)
        for path in (windows_session.agent_dir() / mobile_grant.NAME,
                     windows_session.agent_dir() / "mobile-id"):
            path.unlink(missing_ok=True)
        raw_files = os.environ.get("VSIGNAL_WINDOWS_HOST_FILES", "")
        if (raw_files and Path(raw_files).is_absolute() and
            (Path(raw_files) / "VSignalHostOnly.marker").is_file()):
            (Path(raw_files) / "VSignalDemoMobileAlert.txt").unlink(missing_ok=True)
        (windows_session.state_dir() / RECORD).unlink(missing_ok=True)
        return result


def tick() -> dict:
    with windows_session.session_lock():
        record = _record()
        if not record:
            if (windows_session.state_dir() / RECORD).exists():
                raise windows_session.Refused("notification record is corrupt")
            return {"active": False}
        now = datetime.now(UTC)
        try:
            ws = windows_session._workspace(record["user_id"])
            policy = _policy(record["user_id"])
            host = mobile_grant.load(windows_session.agent_dir() / mobile_grant.NAME)
            owner, refusal = mobile_grant.permitted(ws, now)
            session = windows_session._record()
            valid = (now < datetime.fromisoformat(record["deadline_utc"])
                     and session is not None and session.get("user_id") == record["user_id"]
                     and session.get("phase") in ("ACTIVE", "PAUSED")
                     and owner is not None and owner == host
                     and policy["review_id"] == record["review_id"]
                     and owner.grant_id == record["grant_id"] and not refusal)
        except (OSError, ValueError, KeyError, TypeError, windows_session.Refused):
            valid = False
        return {"active": True} if valid else _end_locked(Store(config.database()), "CUTOFF")


if __name__ == "__main__":
    import sys

    if sys.argv[1:] != ["enter-id"]:
        raise SystemExit("usage: python -m app.platform.windows_mobile enter-id")
    entry = _record()
    if entry is None:
        raise SystemExit("no account-bound notification grant")
    try:
        enter_id(Store(config.database()), entry["user_id"],
                 alerts.clean_mobile_id(sys.stdin.readline(80)))
    except (windows_session.Refused, ValueError, OSError):
        raise SystemExit("notification ID handoff refused") from None
