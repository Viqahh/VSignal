"""Host side of the VSignal-owned MQL5 Demo file bridge; no broker API here."""

from __future__ import annotations

import fcntl
import json
import os
import re
import stat
import tempfile
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.local_gold_mt5_exec import classify_retcode
from app.platform.alerts import mobile_id_matches

COMMAND_FILE = "VSignalDemoCommand.txt"
STATE_FILE = "VSignalDemoState.json"
RECEIPT_PREFIX = "VSignalDemoReceipt_"
MOBILE_FILE = "VSignalDemoMobileAlert.txt"
MOBILE_RECEIPT_PREFIX = "VSignalDemoMobileReceipt_"
SESSION_FILE = "VSignalDemoSession.txt"  # the EA's copy of the native session grant
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
HOST_DEMO_COMMAND_AUTHORIZED = False
HOST_DEMO_SMOKE_REVIEW_ID = ""
HOST_DEMO_UAT_REVIEW_ID = ""  # legacy one-order UAT; separate from the capability
HOST_MOBILE_SEND_AUTHORIZED = False


def _read(path: Path, limit: int) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("unsafe terminal bridge file")
        raw = os.read(fd, limit + 1)
        if len(raw) > limit:
            raise ValueError("oversized terminal bridge file")
        return raw
    finally:
        os.close(fd)


def read_session_grant(path: Path | None):
    """The host's own copy of the native session grant, or None. Never trusted blindly."""
    from app.platform.demo_bridge import DemoSessionGrant

    if path is None:
        return None
    try:
        info = os.lstat(path)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600):
            return None
        return DemoSessionGrant.model_validate_json(_read(path, 4096))
    except (OSError, ValueError):
        return None


def session_permits(grant, command: dict, binding: str, now: datetime) -> bool:
    """Host-side rule: same session, account, window, pause state and lot cap."""
    request = command.get("request") if isinstance(command, dict) else None
    if grant is None or not isinstance(request, dict):
        return False
    closing = request.get("close_only") == "1"
    try:
        within_lot = closing or Decimal(str(request.get("volume"))) <= grant.max_lot
    except InvalidOperation:
        return False
    return bool(
        command.get("session_id") == grant.session_id
        and grant.account_binding == binding
        and grant.valid_from_utc <= now <= grant.valid_until_utc
        and (closing or not grant.entries_paused)
        and request.get("symbol") == grant.symbol and within_lot
    )


def write_command(directory: Path, command: dict, *, binding: str, login: str,
                  grant=None) -> Path:
    """Publish one immutable command. A restart never overwrites its terminal claim."""
    key = command.get("command_id")
    request = command.get("request")
    smoke = isinstance(request, dict) and request.get("smoke_only") == "1"
    if smoke:
        authorized = bool(HOST_DEMO_SMOKE_REVIEW_ID) and (
            HOST_DEMO_SMOKE_REVIEW_ID == request.get("uat_review_id")
        )
    elif request.get("uat_only") == "1" if isinstance(request, dict) else False:
        authorized = (HOST_DEMO_COMMAND_AUTHORIZED and bool(HOST_DEMO_UAT_REVIEW_ID)
                      and HOST_DEMO_UAT_REVIEW_ID == request.get("uat_review_id"))
    else:
        # 4B-2: the static capability and a current native session, both.
        authorized = HOST_DEMO_COMMAND_AUTHORIZED and session_permits(
            grant, command, binding, datetime.now(UTC))
    if not authorized:
        raise PermissionError("Demo terminal commands disabled in host code")
    if (not isinstance(key, str) or not HEX64.fullmatch(key)
        or not isinstance(request, dict) or not re.fullmatch(r"[0-9a-f]{32}", binding)
        or not re.fullmatch(r"[0-9]{4,16}", login)):
        raise ValueError("invalid Demo command identity")
    expected = {"action", "symbol", "volume", "type", "price", "sl", "tp",
                "deviation", "magic", "comment", "type_filling", "type_time",
                "max_spread", "max_cash_loss", "execution_mode", "tick_size"}
    close_only = request.get("close_only") == "1"
    if close_only:
        expected = (expected - {"sl", "tp", "max_cash_loss"}) | {"close_only", "position"}
    uat = request.get("uat_only") == "1"
    if (set(request) != expected | ({"uat_only", "uat_review_id"} if uat else set())
        | ({"smoke_only"} if smoke else set())
        or (smoke and not uat) or (close_only and uat)
        or request["action"] != "TRADE_ACTION_DEAL"
        or not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", str(request["symbol"]))
        or (close_only and not re.fullmatch(r"[0-9]{1,20}", str(request["position"])))
        or request["type"] not in ("ORDER_TYPE_BUY", "ORDER_TYPE_SELL")
        or request["type_time"] != "ORDER_TIME_GTC"):
        raise ValueError("invalid Demo order request")
    expiry = datetime.fromisoformat(command["expires_utc"])
    if expiry.tzinfo is None or expiry <= datetime.now(UTC):
        raise ValueError("expired Demo command")
    # No arbitrary strings reach the MQL parser: each value has an explicit alphabet.
    values = dict(command_id=key, account_binding=binding, account_login=login,
                  expires_epoch=str(int(expiry.timestamp())), **request)
    if request.get("uat_only") != "1":
        values["session_id"] = grant.session_id
    for value in values.values():
        if not re.fullmatch(r"[A-Za-z0-9:._+-]{1,96}", str(value)):
            raise ValueError("unsafe Demo command value")
    path = directory / COMMAND_FILE
    fd, name = tempfile.mkstemp(prefix="VSignalDemoCommand_", suffix=".part", dir=directory)
    temporary = Path(name)
    payload = "".join(f"{field}={value}\r\n" for field, value in values.items()).encode()
    try:
        os.write(fd, payload)
        os.fsync(fd)
    finally:
        os.close(fd)
    try:
        os.link(temporary, path, follow_symlinks=False)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def receipt_from_file(path: Path, now: datetime) -> dict:
    lines = _read(path, 1024).decode("ascii").splitlines()
    fields: dict[str, str] = {}
    for line in lines:
        key, sep, value = line.partition("=")
        if not sep or key in fields:
            raise ValueError("invalid or repeated receipt field")
        fields[key] = value
    if set(fields) != {"command_id", "retcode", "order_ticket", "deal_ticket", "position_id"}:
        raise ValueError("invalid receipt fields")
    if not HEX64.fullmatch(fields["command_id"]):
        raise ValueError("invalid receipt identity")
    for key in ("retcode", "order_ticket", "deal_ticket", "position_id"):
        if fields[key] and not fields[key].isdigit():
            raise ValueError("invalid broker identifier")
    code = int(fields["retcode"])
    name, state = classify_retcode(code)
    # The file timestamp is stable across a host restart, so a lost HTTP answer
    # replays the same receipt byte-for-byte and the backend can accept it once.
    observed = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    if observed > now + timedelta(seconds=1):
        raise ValueError("receipt is dated after the host clock")
    return {"command_id": fields["command_id"], "state": state, "retcode": code,
            "retcode_name": name, "order_ticket": fields["order_ticket"] or None,
            "deal_ticket": fields["deal_ticket"] or None,
            "position_id": fields["position_id"] or None,
            "observed_utc": observed.isoformat()}


class TerminalBridge:
    """A bounded polling pass from the existing host loop; terminal I/O is local only."""

    def __init__(self, backend, directory: Path, binding: str, login: str,
                 *, mobile_id: str = "", session_path: Path | None = None) -> None:
        if (directory.is_symlink() or not directory.is_dir()
            or not re.fullmatch(r"[0-9a-f]{32}", binding)
            or not re.fullmatch(r"[0-9]{4,16}", login)):
            raise ValueError("invalid terminal Files directory")
        self.backend, self.directory = backend, directory
        self.binding, self.login = binding, login
        self.mobile_id = mobile_id
        self.session_path = session_path
        self._last = 0.0
        self._state_mtime = 0

    def tick(self) -> None:
        if time.monotonic() - self._last < (1 if HOST_DEMO_SMOKE_REVIEW_ID else 15):
            return
        self._last = time.monotonic()
        for path in self.directory.glob(f"{RECEIPT_PREFIX}*.txt"):
            receipt = receipt_from_file(path, datetime.now(UTC))
            if path.name != f"{RECEIPT_PREFIX}{receipt['command_id']}.txt":
                raise ValueError("receipt filename identity mismatch")
            command_path = self.directory / COMMAND_FILE
            if command_path.exists() and (
                f"command_id={receipt['command_id']}" in _read(command_path, 2048).decode("ascii")
            ):
                command_path.unlink()
            self.backend.demo_receipt(receipt)
            path.unlink()
        self.refresh_state()
        self._mobile_pass()
        grant = self.sync_session()
        if not (HOST_DEMO_COMMAND_AUTHORIZED or HOST_DEMO_SMOKE_REVIEW_ID):
            return
        answer = self.backend.demo_commands()
        command_path = self.directory / COMMAND_FILE
        if answer.get("state") != "READY":
            if command_path.exists():
                match = re.search(rb"(?:^|\n)command_id=([0-9a-f]{64})\r?\n",
                                  _read(command_path, 2048))
                if match and not (self.directory /
                                  f"VSignalDemoClaim_{match.group(1).decode()}.txt").exists():
                    command_path.unlink()
            return
        if command_path.exists():
            if grant is None:
                self._drop_unclaimed(command_path)
            return
        for command in answer.get("commands", [])[:1]:
            request = command.get("request") if isinstance(command, dict) else None
            ordinary = isinstance(request, dict) and request.get("uat_only") != "1"
            if ordinary and not session_permits(grant, command, self.binding, datetime.now(UTC)):
                return  # no current native session here: nothing is delivered
            write_command(self.directory, command, binding=self.binding, login=self.login,
                          grant=grant)

    def _drop_unclaimed(self, command_path: Path) -> None:
        """Withdraw a command the EA has not claimed. A claimed one stays tracked."""
        match = re.search(rb"(?:^|\n)command_id=([0-9a-f]{64})\r?\n", _read(command_path, 2048))
        if match and not (self.directory /
                          f"VSignalDemoClaim_{match.group(1).decode()}.txt").exists():
            command_path.unlink()

    def sync_session(self):
        """Keep the EA's session file equal to a current grant, and gone otherwise.

        Runs under the launcher's session lock (non-blocking): while Start, Pause,
        End or the cutoff holds it, this pass writes nothing and delivers nothing,
        so a grant read here can never be republished after a revocation finished.
        """
        if self.session_path is None:
            (self.directory / SESSION_FILE).unlink(missing_ok=True)
            return None
        fd = os.open(self.session_path.with_suffix(".lock"), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return None  # a revocation is in progress; it owns the EA's file
            return self._sync_session_locked()
        finally:
            os.close(fd)  # releases the lock

    def _sync_session_locked(self):
        grant = read_session_grant(self.session_path)
        now = datetime.now(UTC)
        path = self.directory / SESSION_FILE
        if (grant is None or grant.account_binding != self.binding
                or not grant.valid_from_utc <= now <= grant.valid_until_utc):
            path.unlink(missing_ok=True)
            return None
        body = (f"session_id={grant.session_id}\r\naccount_binding={grant.account_binding}\r\n"
                f"expires_epoch={int(grant.valid_until_utc.timestamp())}\r\n"
                f"entries={'0' if grant.entries_paused else '1'}\r\n").encode()
        fd, name = tempfile.mkstemp(prefix="VSignalDemoSession_", suffix=".part",
                                    dir=self.directory)
        try:
            os.write(fd, body)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(name, path)
        # A Pause, End or cutoff may have changed the grant while this pass held
        # the old copy. Re-read it: if it differs, the file just written is stale
        # authority and is withdrawn; the next pass writes the current state.
        if read_session_grant(self.session_path) != grant:
            path.unlink(missing_ok=True)
            return None
        return grant

    def refresh_state(self) -> None:
        """Publish the latest broker book before a decision can reach execution."""
        state = self.directory / STATE_FILE
        mtime = state.stat().st_mtime_ns if state.is_file() else 0
        if not mtime:
            raise ValueError("terminal book missing")
        raw = _read(state, 65536)
        document = json.loads(raw)
        if document.get("account_binding") != self.binding:
            raise ValueError("terminal account binding mismatch")
        now = datetime.now(UTC)
        for field in ("read_at_utc", "tick_at_utc"):
            observed = datetime.fromisoformat(document[field])
            if observed.tzinfo is None or not timedelta(0) <= now - observed <= timedelta(seconds=30):
                raise ValueError(f"terminal {field} stale or future dated")
        if mtime > self._state_mtime:
            self.backend.demo_state(raw)
            self._state_mtime = mtime

    def wait_for_fresh_quote(self, timeout_seconds: float = 120) -> dict:
        """Relay a fresh EA book before a session can release its kill switch."""
        if not 0 < timeout_seconds <= 120:
            raise ValueError("startup quote wait exceeds the approved 120 seconds")
        deadline = time.monotonic() + timeout_seconds
        state = self.directory / STATE_FILE
        while True:
            if state.is_file():
                raw = _read(state, 65536)
                document = json.loads(raw)
                if document.get("account_binding") != self.binding:
                    raise ValueError("terminal account binding mismatch")
                now = datetime.now(UTC)
                tick = datetime.fromisoformat(document["tick_at_utc"])
                exported = datetime.fromisoformat(document["read_at_utc"])
                if (tick.tzinfo is not None and exported.tzinfo is not None
                    and timedelta(0) <= now - tick <= timedelta(seconds=5)
                    and timedelta(0) <= now - exported <= timedelta(seconds=5)):
                    self.backend.demo_state(raw)
                    return document
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("no fresh Demo quote within 120-second startup bound")
            time.sleep(min(0.25, remaining))

    def _mobile_pass(self) -> None:
        """Notifications are isolated: no failure here may delay order safety."""
        try:
            self._mobile_receipts()
            self._mobile()
        except Exception as exc:  # noqa: BLE001 - named, never the message
            print(json.dumps({"mobile": "UNAVAILABLE", "reason": type(exc).__name__}), flush=True)

    def _mobile_receipts(self) -> None:
        for path in self.directory.glob(f"{MOBILE_RECEIPT_PREFIX}*.txt"):
            raw = _read(path, 128).decode("ascii").strip().splitlines()
            fields = dict(line.split("=", 1) for line in raw)
            if set(fields) != {"alert_id", "attempt", "accepted", "code"} or not all(
                value.isdigit() for value in fields.values()
            ) or fields["accepted"] not in ("0", "1") or path.name != (
                f"{MOBILE_RECEIPT_PREFIX}{fields['alert_id']}_{fields['attempt']}.txt"
            ):
                raise ValueError("invalid mobile receipt")
            self.backend.mobile_receipt(int(fields["alert_id"]), fields["accepted"] == "1",
                                        int(fields["attempt"]), int(fields["code"]))
            path.unlink()
            alert_path = self.directory / MOBILE_FILE
            if alert_path.exists() and _read(alert_path, 1024).startswith(
                f"alert_id={fields['alert_id']}\r\nattempt={fields['attempt']}\r\n".encode()
            ):
                alert_path.unlink()

    def _mobile(self) -> None:
        pending = self.directory / MOBILE_FILE
        if pending.exists():
            # One message at a time. An old one is withdrawn, never left for a
            # terminal that reconnects later; the engine decides its outcome.
            try:
                expiry = int(_read(pending, 1024).split(b"expires_epoch=", 1)[1].split(b"\r", 1)[0])
            except (IndexError, ValueError):
                expiry = 0
            if not HOST_MOBILE_SEND_AUTHORIZED or time.time() >= expiry:
                pending.unlink(missing_ok=True)
            elif self.backend.mobile_pending().get("state") != "READY":
                pending.unlink(missing_ok=True)  # revoked since it was written
            return
        if not HOST_MOBILE_SEND_AUTHORIZED or not self.mobile_id:
            return
        answer = self.backend.mobile_pending()
        if answer.get("state") != "READY":
            return
        if not mobile_id_matches(str(answer.get("id_hash") or ""), self.mobile_id):
            raise ValueError("MetaQuotes ID differs from this user's opt-in")
        for row in answer.get("alerts", [])[:1]:
            numbers = [row.get(name) for name in ("alert_id", "attempt", "expires_epoch")]
            message = row.get("message")
            if any(type(value) is not int or value <= 0 for value in numbers) or (
                not isinstance(message, str) or len(message) > 160
                or any(ord(char) < 32 for char in message)
            ):
                raise ValueError("invalid mobile alert")
            alert_id, attempt, expires = numbers
            fd, name = tempfile.mkstemp(prefix="VSignalDemoMobile_", suffix=".part",
                                        dir=self.directory)
            temporary = Path(name)
            try:
                os.write(fd, (f"alert_id={alert_id}\r\nattempt={attempt}\r\n"
                              f"expires_epoch={expires}\r\naccount_binding={self.binding}\r\n"
                              f"message={message}\r\n").encode())
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                os.link(temporary, pending, follow_symlinks=False)
            finally:
                temporary.unlink(missing_ok=True)
