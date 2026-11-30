"""Host side of the VSignal-owned MQL5 Demo file bridge; no broker API here."""

from __future__ import annotations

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
from app.platform.cutoff_lease import expires_at as cutoff_expires_at
from app.platform.host_fs import lock, open_private, owned, private_mode
from app.platform.mobile_grant import NAME as MOBILE_GRANT
from app.platform.mobile_grant import load as load_mobile_grant

COMMAND_FILE = "VSignalDemoCommand.txt"
STATE_FILE = "VSignalDemoState.json"
RECEIPT_PREFIX = "VSignalDemoReceipt_"
MOBILE_FILE = "VSignalDemoMobileAlert.txt"
MOBILE_RECEIPT_PREFIX = "VSignalDemoMobileReceipt_"
TRADER_FILE = "VSignalTraderState.json"  # the trader worker's own report; it writes no book
SIGNAL_FILE = "VSignalSignals.txt"  # what the hub draws; never read by anything that decides
NOTIFIER_FILE = "VSignalNotifierState.json"  # the notification-only EA's own report
WITHDRAWN_PREFIX = "VSignalDemoWithdrawn_"
REFUSAL_PREFIX = "VSignalDemoRefusal_"
NOT_SENT = 90010  # reported when the EA can no longer have sent the command
NOT_SENT_AFTER = 15  # seconds past a command's own expiry
SESSION_FILE = "VSignalDemoSession.txt"  # the EA's copy of the native session grant
MOBILE_WITHDRAWN = 90002  # reported when the terminal never saw the message
HEX32 = re.compile(r"[0-9a-f]{32}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
HOST_DEMO_COMMAND_AUTHORIZED = False
HOST_DEMO_SMOKE_REVIEW_ID = ""
HOST_DEMO_UAT_REVIEW_ID = ""  # legacy one-order UAT; separate from the capability
HOST_MOBILE_SEND_AUTHORIZED = False


def _read(path: Path, limit: int) -> bytes:
    fd = open_private(path, os.O_RDONLY)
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
        fd = open_private(path, os.O_RDONLY)
        try:
            info = os.fstat(fd)
            if not owned(fd, info) or not private_mode(info) or info.st_size > 4096:
                return None
            return DemoSessionGrant.model_validate_json(os.read(fd, 4097))
        finally:
            os.close(fd)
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
    if os.environ.get("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT") and cutoff_expires_at(now) is None:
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
    unprotected = request.get("unprotected") == "1"
    if unprotected:
        if close_only or smoke or grant is None or not grant.allow_unprotected:
            raise PermissionError("entries without SL/TP are not allowed in this session")
        expected |= {"unprotected"}
    uat = request.get("uat_only") == "1"
    if (set(request) != expected | ({"uat_only", "uat_review_id"} if uat else set())
        | ({"smoke_only"} if smoke else set())
        or (smoke and not uat) or (close_only and uat)
        or request["action"] != "TRADE_ACTION_DEAL"
        or not re.fullmatch(r"[A-Za-z0-9._#-]{1,32}", str(request["symbol"]))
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
        if not re.fullmatch(r"[A-Za-z0-9:._+#-]{1,96}", str(value)):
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
                 *, mobile_state: Path | None = None, session_path: Path | None = None) -> None:
        if (directory.is_symlink() or not directory.is_dir()
            or not re.fullmatch(r"[0-9a-f]{32}", binding)
            or not re.fullmatch(r"[0-9]{4,16}", login)):
            raise ValueError("invalid terminal Files directory")
        self.backend, self.directory = backend, directory
        self.binding, self.login = binding, login
        # The MetaQuotes ID lives here only, for one authorized window.
        self.mobile_state, self.mobile_id = mobile_state, ""
        # The pairing this host has matched the ID against; reported so that a test is not
        # requested before the ID is here.
        self.mobile_pairing: str | None = None
        self.fault: str | None = None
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
        self._settle_unsent()
        try:
            self.refresh_state()
        except RuntimeError as refused:
            # The terminal is fresh and this account's; only the engine takes no book (403: no
            # monitoring or Demo session). An owner's delivery grant outlives both, so the ID is
            # still taken and its messages still served. The refusal stays the pass's outcome.
            if getattr(refused, "detail", "") == "status.403":
                self._mobile_pass()
            raise
        self._mobile_pass()
        grant = self.sync_session()
        if not (HOST_DEMO_COMMAND_AUTHORIZED or HOST_DEMO_SMOKE_REVIEW_ID):
            return
        answer = self.backend.demo_commands()
        command_path = self.directory / COMMAND_FILE
        if answer.get("state") != "READY":
            if command_path.exists():
                self._drop_unclaimed(command_path)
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
            if ordinary and self.trader() is None:
                return  # no worker that could execute it: it expires here, provably not sent
            write_command(self.directory, command, binding=self.binding, login=self.login,
                          grant=grant)

    def hurry(self) -> None:
        self._last = float("-inf")

    def _drop_unclaimed(self, command_path: Path) -> None:
        """Withdraw a command the EA has not claimed. A claimed one stays tracked."""
        match = re.search(rb"(?:^|\n)command_id=([0-9a-f]{64})\r?\n", _read(command_path, 2048))
        if match and not (self.directory /
                          f"VSignalDemoClaim_{match.group(1).decode()}.txt").exists():
            # Kept under a name the EA never opens until its outcome is certain: the EA may
            # have read it a moment ago, and its claim would then still appear.
            os.replace(command_path, self.directory /
                       f"{WITHDRAWN_PREFIX}{match.group(1).decode()}.txt")

    def _settle_unsent(self) -> None:
        """A command past its expiry that no EA claimed was never sent, and never will be.

        The EA claims a command before it calls the broker and refuses an expired one, so an
        absent claim after the expiry is proof. The statement is written as an ordinary
        receipt first, so a restart repeats it, and a real receipt or claim always wins.
        """
        for path in (self.directory / COMMAND_FILE,
                     *self.directory.glob(f"{WITHDRAWN_PREFIX}*.txt")):
            try:
                text = _read(path, 2048).decode("ascii")
            except FileNotFoundError:
                continue
            found = re.search(r"(?:^|\n)command_id=([0-9a-f]{64})\r?\n", text)
            expiry = re.search(r"(?:^|\n)expires_epoch=([0-9]{9,11})\r?\n", text)
            if not found or not expiry or time.time() < int(expiry.group(1)) + NOT_SENT_AFTER:
                continue
            key = found.group(1)
            if (self.directory / f"VSignalDemoClaim_{key}.txt").exists():
                if path.name != COMMAND_FILE:
                    path.unlink()  # claimed after all: the EA's own receipt settles it
                continue
            receipt = self.directory / f"{RECEIPT_PREFIX}{key}.txt"
            if not receipt.exists():
                fd, name = tempfile.mkstemp(prefix="VSignalDemoUnsent_", suffix=".part",
                                            dir=self.directory)
                try:
                    os.write(fd, (f"command_id={key}\r\nretcode={NOT_SENT}\r\norder_ticket=\r\n"
                                  "deal_ticket=\r\nposition_id=\r\n").encode())
                    os.fsync(fd)
                finally:
                    os.close(fd)
                try:
                    os.link(name, receipt, follow_symlinks=False)
                except FileExistsError:
                    pass
                finally:
                    os.unlink(name)
            path.unlink(missing_ok=True)

    def sync_session(self):
        """Keep the EA's session file equal to a current grant, and gone otherwise.

        Runs under the launcher's session lock (non-blocking): while Start, Pause,
        End or the cutoff holds it, this pass writes nothing and delivers nothing,
        so a grant read here can never be republished after a revocation finished.
        """
        if self.session_path is None:
            (self.directory / SESSION_FILE).unlink(missing_ok=True)
            return None
        fd = open_private(self.session_path.with_suffix(".lock"), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            try:
                lock(fd, nonblocking=True)
            except BlockingIOError:
                return None  # a revocation is in progress; it owns the EA's file
            return self._sync_session_locked()
        finally:
            os.close(fd)  # releases the lock

    def _sync_session_locked(self):
        grant = read_session_grant(self.session_path)
        now = datetime.now(UTC)
        path = self.directory / SESSION_FILE
        lease = cutoff_expires_at(now) if os.environ.get("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT") else None
        if (grant is None or grant.account_binding != self.binding
                or not grant.valid_from_utc <= now <= grant.valid_until_utc
                or (os.environ.get("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT") and lease is None)):
            path.unlink(missing_ok=True)
            return None
        body = (f"session_id={grant.session_id}\r\naccount_binding={grant.account_binding}\r\n"
                f"expires_epoch={min(int(grant.valid_until_utc.timestamp()), lease) if lease else int(grant.valid_until_utc.timestamp())}\r\n"
                f"entries={'0' if grant.entries_paused else '1'}\r\n"
                f"unprotected={'1' if grant.allow_unprotected else '0'}\r\n").encode()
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

    def observed(self) -> dict:
        """When this account's terminal last wrote its book and last had a price. Reads only."""
        try:
            book = json.loads(_read(self.directory / STATE_FILE, 65536))
            if book.get("account_binding") != self.binding:
                return {}
            return {name: datetime.fromisoformat(book[name]).astimezone(UTC).isoformat()
                    for name in ("read_at_utc", "tick_at_utc")}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def trader(self) -> dict | None:
        """The trader worker's own report: fresh, this account's, in this terminal's folder."""
        found = self._worker(TRADER_FILE, 15)
        return found if found and found.get("order_code") is True and (
            found.get("notify_code") is False and found.get("algo_allowed") is True) else None

    def notifier(self) -> dict | None:
        """The notification-only EA's own fresh report for this account, or nothing."""
        return self._worker(NOTIFIER_FILE, 30)

    def _worker(self, name: str, seconds: int) -> dict | None:
        try:
            document = json.loads(_read(self.directory / name, 2048))
            age = datetime.now(UTC) - datetime.fromisoformat(document["read_at_utc"])
            if document["account_binding"] != self.binding or not (
                    timedelta(seconds=-5) <= age <= timedelta(seconds=seconds)):
                return None
            return document["ea"] if isinstance(document["ea"], dict) else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def draw(self, timeframe: str, observed: dict) -> None:
        """Note a verified signal for the chart, after the decision is done. Decides nothing."""
        try:
            cycle, entry = observed["cycle"], Decimal(str(observed["decision"]["entry"]))
            if (cycle["cycle"] != "RECORDED" or cycle["verification"] != "BROKER_VERIFIED"
                    or cycle["direction"] not in ("BUY", "SELL") or not entry > 0):
                return
            opened = int(datetime.fromisoformat(cycle["bar_open_utc"]).timestamp())
            row = f"{opened}|{timeframe}|{cycle['direction']}|{entry}"
            path = self.directory / SIGNAL_FILE
            head = f"account_binding={self.binding}"
            try:
                old = _read(path, 4096).decode("ascii").split("\n")
            except (OSError, ValueError):
                old = []
            rows = [item for item in old[1:] if item and item != row] if old[:1] == [head] else []
            part = path.with_name(path.name + ".part")
            part.write_text("\n".join([head, *rows[-39:], row]) + "\n")
            os.replace(part, path)
        except (OSError, ValueError, KeyError, TypeError, InvalidOperation):
            return

    def refusals(self) -> dict[str, str]:
        """The EA's own recent refusals by command, so a NOT_SENT can say why. Reads only."""
        found: dict[str, str] = {}
        for path in sorted(self.directory.glob(f"{REFUSAL_PREFIX}*.txt"),
                           key=lambda item: item.stat().st_mtime)[-20:]:
            try:
                if time.time() - path.stat().st_mtime > 86400:
                    continue
                fields = dict(line.split("=", 1)
                              for line in _read(path, 512).decode("ascii").splitlines())
                if HEX64.fullmatch(fields["command_id"]) and re.fullmatch(r"[A-Z_]{1,40}",
                                                                          fields["reason"]):
                    found[fields["command_id"]] = fields["reason"]
            except (OSError, ValueError, KeyError):
                continue
        return found

    def refusal(self) -> str | None:
        """Why the EA last refused a command, in its own closed vocabulary."""
        try:
            newest = max(self.directory.glob(f"{REFUSAL_PREFIX}*.txt"),
                         key=lambda path: path.stat().st_mtime)
            if time.time() - newest.stat().st_mtime > 86400:
                return None
            fields = dict(line.split("=", 1)
                          for line in _read(newest, 512).decode("ascii").splitlines())
            found = f"{fields['command_id']} {fields['reason']}"
            return found if re.fullmatch(r"[0-9a-f]{64} [A-Z_]{1,40}", found) else None
        except (OSError, ValueError, KeyError):
            return None

    def refresh_state(self) -> None:
        """Publish the latest broker book before a decision can reach execution.

        The hub writes the book; the trader worker only says what it is. Inside a Demo session
        its report travels with the book. Nothing is waited for: the hub writes every two
        seconds, and a book or report that is too old is refused where it is used.
        """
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
            grant = read_session_grant(self.session_path)
            if grant is not None and grant.account_binding == self.binding:
                raw = json.dumps({**document, "trader": self.trader(),
                                  "ea_refusals": self.refusals()}).encode()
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
            try:
                fields = dict(line.split("=", 1)
                              for line in _read(path, 256).decode("ascii").strip().splitlines())
                if set(fields) != {"alert_id", "attempt", "pairing_id", "accepted", "code"}:
                    raise ValueError("invalid mobile receipt")
                document = {name: int(fields[name]) for name in ("alert_id", "attempt", "code")}
                document |= {"pairing_id": fields["pairing_id"],
                             "accepted": fields["accepted"] == "1"}
                if fields["accepted"] not in ("0", "1") or not HEX32.fullmatch(
                    fields["pairing_id"]
                ) or path.name != f"{MOBILE_RECEIPT_PREFIX}{_mobile_key(document)}.txt":
                    raise ValueError("invalid mobile receipt")
            except (ValueError, KeyError):
                state = "REFUSED"
            else:
                state = self.backend.mobile_receipt(document).get("state")
            if state == "REFUSED":
                # Kept as evidence under a name nothing reads, so it cannot
                # block or pass for a later answer.
                path.replace(path.with_suffix(".refused"))
                continue
            path.unlink()
            alert_path = self.directory / MOBILE_FILE
            if alert_path.exists() and _mobile_command(alert_path) == {
                name: document[name] for name in ("alert_id", "attempt", "pairing_id")
            }:
                alert_path.unlink()

    def _mobile_grant(self):
        """The host's own copy of the owner's mobile grant, judged here independently."""
        grant = None
        if self.mobile_state is not None and HOST_MOBILE_SEND_AUTHORIZED and not (
            HOST_DEMO_SMOKE_REVIEW_ID or HOST_DEMO_UAT_REVIEW_ID
        ) and not (
            os.environ.get("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT") and
            cutoff_expires_at(datetime.now(UTC)) is None
        ):
            grant = load_mobile_grant(self.mobile_state / MOBILE_GRANT)
            if grant is not None and not (
                grant.current(datetime.now(UTC)) and grant.account_binding == self.binding
                and grant.device_id == self.backend.device
                # Beside order capability only where this very grant says so.
                and (getattr(grant, "beside_demo", False) or not (
                    HOST_DEMO_COMMAND_AUTHORIZED
                    or (self.session_path is not None and self.session_path.exists())))
            ):
                grant = None
        if self.mobile_state is not None:
            handed = self.mobile_state / "mobile-id"
            if grant is None:
                self.mobile_id, self.mobile_pairing = "", None
                handed.unlink(missing_ok=True)
            elif handed.exists():
                try:
                    self.mobile_id = _read(handed, 80).decode("ascii").strip()
                finally:
                    handed.unlink(missing_ok=True)
        return grant

    def _mobile_claimed(self, grant, alert_id: int) -> bool:
        """The grant's own message count, on this host too, across restarts."""
        marker = self.mobile_state / f"mobile-used-{grant.grant_id}"
        if grant.scope != "MOBILE_TEST_ONLY":
            fd = open_private(marker, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                used = os.read(fd, 4096).decode("ascii").split()
                if len(used) >= grant.max_messages:
                    return False
                os.write(fd, f"{alert_id}\n".encode())
                os.fsync(fd)
            finally:
                os.close(fd)
            return True
        try:
            fd = open_private(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            return _read(marker, 32) == str(alert_id).encode()
        try:
            os.write(fd, str(alert_id).encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        return True

    def _mobile(self) -> None:
        pending = self.directory / MOBILE_FILE
        grant = self._mobile_grant()
        if pending.exists():
            # Only this exact message is checked; nothing new is leased while
            # one is here. Removal cannot recall a message the EA already read:
            # without a receipt the engine records its outcome as unknown.
            command = _mobile_command(pending, self.binding)
            if (grant is None or command is None
                or not self.backend.mobile_validate(command).get("valid")):
                pending.unlink(missing_ok=True)
            return
        if grant is None or not self.mobile_id:
            return
        status = self.backend.mobile_status()
        if status.get("state") != "READY":
            return
        pairing = str(status.get("pairing_id") or "")
        if not mobile_id_matches(str(status.get("id_hash") or ""), self.mobile_id):
            self.mobile_pairing = None
            raise ValueError("MetaQuotes ID differs from this user's opt-in")
        self.mobile_pairing = pairing
        for row in self.backend.mobile_lease(pairing).get("alerts", [])[:1]:
            numbers = [row.get(name) for name in ("alert_id", "attempt", "expires_epoch")]
            message = row.get("message")
            if any(type(value) is not int or value <= 0 for value in numbers) or (
                not HEX32.fullmatch(pairing) or row.get("pairing_id") != pairing
                or not isinstance(message, str) or len(message) > 160
                or any(ord(char) < 32 for char in message)
            ):
                raise ValueError("invalid mobile alert")
            alert_id, attempt, expires = numbers
            if os.environ.get("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT"):
                lease = cutoff_expires_at(datetime.now(UTC))
                if lease is None:
                    raise ValueError("independent notification cutoff is unavailable")
                expires = min(expires, lease)
            command = {"alert_id": alert_id, "attempt": attempt, "pairing_id": pairing}
            fd, name = tempfile.mkstemp(prefix="VSignalDemoMobile_", suffix=".part",
                                        dir=self.directory)
            temporary = Path(name)
            try:
                os.write(fd, (f"alert_id={alert_id}\r\nattempt={attempt}\r\n"
                              f"pairing_id={pairing}\r\nexpires_epoch={expires}\r\n"
                              f"account_binding={self.binding}\r\n"
                              f"message={message}\r\n").encode())
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                # Last check before the terminal can see it. A message refused
                # here certainly never left, and is reported as such.
                if (not self._mobile_claimed(grant, alert_id)
                    or self._mobile_grant() is None
                    or not self.backend.mobile_validate(command).get("valid")):
                    self.backend.mobile_receipt(
                        {**command, "accepted": False, "code": MOBILE_WITHDRAWN})
                    return
                os.link(temporary, pending, follow_symlinks=False)
            finally:
                temporary.unlink(missing_ok=True)


def _mobile_key(command: dict) -> str:
    return f"{command['alert_id']}_{command['attempt']}_{command['pairing_id']}"


def _mobile_command(path: Path, binding: str | None = None) -> dict | None:
    """The identity of a local message, or None when it may not be offered at all."""
    try:
        fields = dict(line.split("=", 1) for line in _read(path, 1024).decode().splitlines())
        command = {"alert_id": int(fields["alert_id"]), "attempt": int(fields["attempt"]),
                   "pairing_id": fields["pairing_id"]}
        if not HEX32.fullmatch(command["pairing_id"]) or binding is not None and (
            fields["account_binding"] != binding or time.time() >= int(fields["expires_epoch"])
        ):
            return None
    except (KeyError, ValueError, OSError):
        return None
    return command
