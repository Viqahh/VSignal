"""Windows owner sessions using the existing account, policy and grant contracts."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import secrets
import subprocess
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app.local_gold import ApprovedPolicy
from app.platform import config
from app.platform.cutoff_lease import current as cutoff_current
from app.platform.demo_bridge import (
    BrokerFirstExecutionApproval,
    DemoApproval,
    DemoEa,
    DemoExecutionPolicy,
    DemoSessionGrant,
    DemoState,
    ReadOnlyFullBookApproval,
    demo_order_rules,
    session_grant_state,
)
from app.platform.host_fs import lock, open_private, unlock
from app.platform.identity import USER_ID, Principal, Store
from app.platform.workspace import Workspace


class Refused(RuntimeError):
    pass


def state_dir() -> Path:
    return config.database().parent


def record_path() -> Path:
    return state_dir() / "windows-session.json"


def agent_dir() -> Path:
    path = os.environ.get("VSIGNAL_WINDOWS_AGENT_STATE", "")
    if not path or not Path(path).is_absolute():
        raise Refused("Windows agent state is not configured")
    return Path(path).parent


def terminal_files() -> Path:
    path = os.environ.get("VSIGNAL_WINDOWS_HOST_FILES", "")
    if not path or not Path(path).is_absolute() or not Path(path).is_dir():
        raise Refused("isolated host terminal is not configured")
    if not (Path(path) / "VSignalHostOnly.marker").is_file():
        raise Refused("isolated host terminal marker is absent")
    return Path(path)


def _workers(trader: bool, notifier: bool | None = None) -> None:
    files = terminal_files()
    try:
        fields = dict(line.split("=", 1) for line in
                      _read(files / "VSignalConfig.txt", 1024).decode().splitlines())
    except (OSError, UnicodeError, ValueError) as exc:
        raise Refused("host terminal configuration is unavailable") from exc
    expected = {"schema": "1", "account_binding": os.environ.get("VSIGNAL_MT5_DEMO_BINDING"),
                "account_login": os.environ.get("VSIGNAL_MT5_DEMO_LOGIN"),
                "server": os.environ.get("VSIGNAL_MT5_DEMO_SERVER"),
                "symbol": os.environ.get("VSIGNAL_MT5_DEMO_SYMBOL")}
    if any(fields.get(key) != value for key, value in expected.items()):
        raise Refused("host terminal configuration differs from the bound account")
    try:
        existing = dict(line.split("=", 1) for line in
                        _read(files / "VSignalWorkers.txt", 1024).decode().splitlines())
    except (OSError, UnicodeError, ValueError):
        existing = {}
    notifier = (existing.get("notifier") == "1" and
                existing.get("account_binding") == expected["account_binding"]
                if notifier is None else notifier)
    for enabled, name in ((trader, "VSignalTrader.ex5"),
                          (notifier, "VSignalNotifier.ex5")):
        if enabled:
            source = Path(__file__).resolve().parents[4] / "mt5" / name
            installed = files.parent / "Experts" / source.name
            if (not installed.is_file() or
                hashlib.sha256(_read(installed, 2_000_000)).digest() !=
                hashlib.sha256(source.read_bytes()).digest()):
                raise Refused(f"installed {name} differs from the verified release")
    body = f"account_binding={expected['account_binding']}\r\n" + "".join(
        f"{name}={int(name in ('m15', 'h1') or (name == 'trader' and trader) or
                      (name == 'notifier' and notifier))}\r\n"
        for name in ("m15", "h1", "trader", "notifier")
    )
    _write(files / "VSignalWorkers.txt", body)


def _read(path: Path, limit: int = 65536) -> bytes:
    fd = open_private(path, os.O_RDONLY)
    try:
        if os.fstat(fd).st_size > limit:
            raise Refused("oversized protected session input")
        return os.read(fd, limit + 1)
    finally:
        os.close(fd)


def _write(path: Path, payload: str) -> None:
    temporary = path.with_name(path.name + f".{os.getpid()}.{secrets.token_hex(4)}.part")
    fd = open_private(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    try:
        os.write(fd, payload.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(temporary, path)


@contextlib.contextmanager
def session_lock():
    # The host takes this same lock before mirroring a grant into the EA folder.
    fd = open_private(agent_dir() / "demo-execution-session.lock", os.O_RDWR | os.O_CREAT)
    try:
        lock(fd)
        yield
    finally:
        unlock(fd)
        os.close(fd)


def _record() -> dict | None:
    try:
        value = json.loads(_read(record_path(), 4096))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def _workspace(user_id: str) -> Workspace:
    if not USER_ID.fullmatch(user_id):
        raise Refused("invalid account identity")
    return Workspace.of(Principal(user_id=user_id, kind="SESSION", email=""))


def _device(store: Store, user_id: str, now: datetime) -> str:
    from mt5.vsignal_agent import device_fingerprint

    with store.open() as db:
        rows = db.execute(
            "SELECT device_id FROM agents WHERE user_id=? AND revoked=0", (user_id,)
        ).fetchall()
    live = [row[0] for row in rows if (row[0] == device_fingerprint()
                                       and store.agent_bound(user_id, row[0], now))]
    if len(live) != 1:
        raise Refused("exactly one live host agent must be bound to this account")
    return live[0]


def _book(now: datetime) -> DemoState:
    files = terminal_files()
    try:
        state = DemoState.model_validate_json(_read(files / "VSignalDemoState.json"))
    except (OSError, ValueError) as exc:
        raise Refused("fresh Demo terminal book is unavailable") from exc
    expected = (
        os.environ.get("VSIGNAL_MT5_DEMO_BINDING"),
        os.environ.get("VSIGNAL_MT5_DEMO_SERVER"),
        os.environ.get("VSIGNAL_MT5_DEMO_SYMBOL"),
    )
    if (not state.is_demo or
        (state.account_binding, state.server, state.symbol_spec.symbol) != expected or
        not 0 <= (now - state.read_at_utc).total_seconds() <= 30 or
        not -5 <= (now - state.tick_at_utc).total_seconds() <= 30 or
        state.pending_orders_total != 0):
        raise Refused("Demo terminal identity, clock or book is unavailable")
    login = os.environ.get("VSIGNAL_MT5_DEMO_LOGIN", "")
    if len(login) < 4 or not state.login_masked.endswith(login[-3:]):
        raise Refused("Demo terminal login differs from the bound account")
    return state


def _trader_ready(now: datetime, binding: str) -> bool:
    try:
        report = json.loads(_read(terminal_files() / "VSignalTraderState.json", 2048))
        ea = DemoEa.model_validate(report["ea"])
        seen = datetime.fromisoformat(report["read_at_utc"])
        return (report["account_binding"] == binding and
                -5 <= (now - seen).total_seconds() <= 15 and
                ea.order_code and not ea.notify_code and ea.algo_allowed is True)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _clock_drift(maximum: Decimal) -> None:
    server = os.environ.get("VSIGNAL_WINDOWS_NTP_SERVER", "time.windows.com")
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,100}", server):
        raise Refused("invalid Windows time source")
    try:
        result = subprocess.run(
            ["w32tm", "/stripchart", f"/computer:{server}", "/samples:1", "/dataonly"],
            capture_output=True, text=True, timeout=20, check=True,
        )
        offsets = re.findall(r"(?<!\w)([+-]\d+(?:\.\d+)?)s\b", result.stdout)
        if len(offsets) != 1 or abs(Decimal(offsets[0])) >= maximum:
            raise ValueError("clock drift exceeds owner-approved bound")
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise Refused("Windows clock drift could not be verified") from exc


def _template(book: DemoState) -> dict:
    path = os.environ.get("VSIGNAL_WINDOWS_POLICY_TEMPLATE", "")
    if not path or not Path(path).is_absolute():
        raise Refused("broker monitoring policy template is not configured")
    try:
        template = json.loads(_read(Path(path), 8192))
    except (OSError, ValueError) as exc:
        raise Refused("broker monitoring policy template is unavailable") from exc
    if (not isinstance(template, dict) or
        any(key in template for key in (
            "approval_id", "valid_from_utc", "valid_until_utc"
        )) or template.get("monitoring_session_id") is not None or
        template.get("max_session_provider_requests") is not None or
        (template.get("server"), template.get("symbol"),
         template.get("broker_utc_offset_seconds")) != (
             book.server, book.symbol_spec.symbol, book.broker_utc_offset_seconds
         ) or not template.get("source_rights_id") or not template.get("utc_dst_proof_id") or
        not template.get("quote_policy_id") or template.get("max_spread") is None or
        template.get("max_host_clock_drift_seconds") is None):
        raise Refused("broker monitoring policy template is incomplete or mismatched")
    try:
        until = datetime.fromisoformat(template.pop("template_valid_until_utc"))
        if until.utcoffset() != timedelta(0) or until <= datetime.now(UTC):
            raise ValueError("expired broker template")
    except (KeyError, TypeError, ValueError) as exc:
        raise Refused("broker monitoring policy template is expired or undated") from exc
    _clock_drift(Decimal(str(template["max_host_clock_drift_seconds"])))
    return template


def _monitoring_policies(template: dict, session_id: str, now: datetime,
                         end: datetime, frames: tuple[str, ...]) -> dict[str, ApprovedPolicy]:
    return {frame: ApprovedPolicy.model_validate({
        **template, "approval_id": f"windows-{session_id}-{frame}",
        "timeframe": frame, "valid_from_utc": now,
        "valid_until_utc": end,
        "host_clock_proof_id": f"w32tm-{session_id}",
    }) for frame in frames}


def authorize(store: Store, user_id: str, limits: dict) -> dict:
    wanted = {"valid_days", "timeframes", "max_lot", "max_spread",
              "max_deviation_points", "max_cash_loss_per_order", "max_daily_loss",
              "max_exposure_lots", "max_concurrent", "max_session_minutes",
              "max_trades_per_day", "allow_unprotected"}
    if (set(limits) != wanted or type(limits.get("valid_days")) is not int
        or not 1 <= limits["valid_days"] <= 31):
        raise Refused("owner authorization bounds are incomplete")
    now = datetime.now(UTC).replace(microsecond=0)
    with session_lock():
        if record_path().exists():
            raise Refused("end the active Windows session first")
        device = _device(store, user_id, now)
        book = _book(now)
        if book.positions_total or book.pending_orders_total:
            raise Refused("authorize only from a flat Demo terminal")
        demo_order_rules(book.symbol_spec.model_dump(mode="json"))
        _template(book)
        value = DemoExecutionPolicy(
            scope="DEMO_EXECUTION_POLICY", user_id=user_id, device_id=device,
            account_binding=book.account_binding, account_masked=book.login_masked,
            server=book.server, symbol=book.symbol_spec.symbol,
            broker_utc_offset_seconds=book.broker_utc_offset_seconds,
            review_id=f"OWNER-{now:%Y%m%dT%H%M%SZ}-{secrets.token_hex(4)}",
            valid_from_utc=now,
            valid_until_utc=now + timedelta(days=limits["valid_days"]),
            **{key: value for key, value in limits.items() if key != "valid_days"},
        )
        if book.margin_mode != 2 and value.max_concurrent > 1:
            raise Refused("netting account permits at most one position")
        if (value.max_lot < book.symbol_spec.volume_min or
            value.max_lot % book.symbol_spec.volume_step):
            raise Refused("maximum lot does not match the broker volume grid")
        _write(_workspace(user_id).demo_execution_policy_path(), value.model_dump_json())
        return {"review_id": value.review_id,
                "valid_until_utc": value.valid_until_utc.isoformat()}


def start(store: Store, user_id: str, kind: str, minutes: int) -> dict:
    now = datetime.now(UTC).replace(microsecond=0)
    if not cutoff_current(now):
        raise Refused("independent Windows cutoff is not healthy")
    with session_lock():
        if record_path().exists():
            raise Refused("end the active Windows session first")
        device = _device(store, user_id, now)
        book = _book(now)
        _workers(False)
        template = _template(book)
        ws = _workspace(user_id)
        policy = ws.demo_execution_policy() if kind == "DEMO" else None
        if kind == "DEMO":
            if (policy is None or not policy.current(now) or policy.device_id != device or
                policy.account_binding != book.account_binding or
                policy.account_masked != book.login_masked or
                policy.server != book.server or policy.symbol != book.symbol_spec.symbol or
                policy.broker_utc_offset_seconds != book.broker_utc_offset_seconds):
                raise Refused("owner Demo policy or broker identity is unavailable")
            if not 1 <= minutes <= policy.max_session_minutes:
                raise Refused("session length exceeds owner policy")
            frames = tuple(policy.timeframes)
        else:
            if kind != "MONITORING" or not 1 <= minutes <= 480:
                raise Refused("read-only session must be 1–480 minutes")
            frames = ("M15", "H1")
        if any(path.exists() for path in (
            ws.demo_session_grant_path(), ws.read_only_full_book_path(),
            ws.demo_approval_path(), ws.broker_first_execution_path(),
            *(ws.policy_path(frame) for frame in frames),
        )):
            raise Refused("an existing grant or approval must be ended first")
        end = now + timedelta(minutes=minutes)
        session_id = f"{now:%Y%m%dT%H%M%SZ}-{secrets.token_hex(4)}"
        policies = _monitoring_policies(template, session_id, now, end, frames)
        record = {"scope": kind, "user_id": user_id, "device_id": device,
                  "session_id": session_id, "started_utc": now.isoformat(),
                  "deadline_utc": end.isoformat(), "phase": "STARTING"}
        _write(record_path(), json.dumps(record))
        try:
            for frame, approval in policies.items():
                _write(ws.policy_path(frame), approval.model_dump_json())
            if kind == "MONITORING":
                approval = ReadOnlyFullBookApproval(
                    scope="READ_ONLY_FULL_BOOK", user_id=user_id, device_id=device,
                    account_binding=book.account_binding, account_masked=book.login_masked,
                    server=book.server, symbol=book.symbol_spec.symbol,
                    broker_utc_offset_seconds=book.broker_utc_offset_seconds,
                    review_id=f"WINDOWS-{session_id}", valid_from_utc=now,
                    valid_until_utc=end,
                )
                _write(ws.read_only_full_book_path(), approval.model_dump_json())
            else:
                grant = DemoSessionGrant(
                    scope="DEMO_EXECUTION_SESSION", session_id=session_id,
                    policy_review_id=policy.review_id, user_id=user_id,
                    device_id=device, account_binding=book.account_binding,
                    server=book.server, symbol=book.symbol_spec.symbol,
                    valid_from_utc=now, valid_until_utc=end, timeframes=frames,
                    max_lot=policy.max_lot, max_concurrent=policy.max_concurrent,
                    entries_paused=True, allow_unprotected=policy.allow_unprotected,
                )
                if not grant.within(policy):
                    raise Refused("session exceeds owner policy")
                _write(ws.demo_approval_path(), DemoApproval(
                    user_id=user_id, device_id=device,
                    account_binding=book.account_binding, server=book.server,
                    symbol=book.symbol_spec.symbol,
                    broker_utc_offset_seconds=book.broker_utc_offset_seconds,
                    review_id=f"WINDOWS-{session_id}", valid_until_utc=end,
                    max_lot=policy.max_lot,
                    max_deviation_points=policy.max_deviation_points,
                    max_spread=policy.max_spread,
                ).model_dump_json())
                _write(ws.broker_first_execution_path(), BrokerFirstExecutionApproval(
                    user_id=user_id, device_id=device,
                    account_masked=book.login_masked, server=book.server,
                    symbol=book.symbol_spec.symbol, timeframes=frames,
                    target="MT5_DEMO", review_id=f"WINDOWS-{session_id}",
                    valid_from_utc=now, valid_until_utc=end,
                    max_lot=policy.max_lot, max_concurrent=policy.max_concurrent,
                ).model_dump_json())
                _write(agent_dir() / "demo-execution-session.json", grant.model_dump_json())
                _write(ws.demo_session_grant_path(), grant.model_dump_json())
                _workers(True)
            record["phase"] = "PAUSED" if kind == "DEMO" else "ACTIVE"
            _write(record_path(), json.dumps(record))
            for frame in frames:
                store.set_setting(user_id, f"monitoring:{frame}",
                                  "OFF" if kind == "DEMO" else "ON")
            ws.store().set_killed(True)
            return record
        except BaseException:
            _end_locked(store, "START_FAILED")
            raise


def _end_locked(store: Store, reason: str) -> dict:
    record = _record()
    if record is None:
        return {"active": False}
    user_id = record.get("user_id", "")
    from app.platform import windows_mobile

    try:
        if windows_mobile._record() is not None:
            windows_mobile._end_locked(store, reason)
    finally:
        _revoke_user(store, user_id)
        record_path().unlink(missing_ok=True)
    return {"active": False, "reason": reason, "session_id": record.get("session_id")}


def _revoke_user(store: Store, user_id: str) -> None:
    ws = _workspace(user_id)
    raw_files = os.environ.get("VSIGNAL_WINDOWS_HOST_FILES", "")
    if (raw_files and Path(raw_files).is_absolute() and
        (Path(raw_files) / "VSignalHostOnly.marker").is_file()):
        (Path(raw_files) / "VSignalDemoSession.txt").unlink(missing_ok=True)
        try:
            _workers(False)
        except (OSError, Refused):
            pass  # The session file is gone; the independent lease still expires.
    for path in (
        ws.demo_session_grant_path(), ws.read_only_full_book_path(),
        ws.demo_approval_path(), ws.broker_first_execution_path(),
        ws.policy_path("M15"), ws.policy_path("H1"),
        agent_dir() / "demo-execution-session.json",
    ):
        path.unlink(missing_ok=True)
    ledger = ws.store()
    ledger.set_killed(True)
    ledger.save_settings(ledger.settings().model_copy(update={
        "mode": "DISABLED", "auto_execute": False,
    }))
    for frame in ("M15", "H1"):
        store.set_setting(user_id, f"monitoring:{frame}", "OFF")
    store.set_setting(user_id, "exec:paused", "OFF")


def end(store: Store, user_id: str, reason: str = "OWNER_ENDED") -> dict:
    with session_lock():
        record = _record()
        if record and record.get("user_id") != user_id:
            raise Refused("another account owns the active Windows session")
        if record is None:
            ws = _workspace(user_id)
            if ws.demo_session_grant_path().exists() or ws.read_only_full_book_path().exists():
                _revoke_user(store, user_id)
            return {"active": False, "reason": reason}
        return _end_locked(store, reason)


def revoke_authorization(store: Store, user_id: str) -> dict:
    with session_lock():
        if record_path().exists():
            raise Refused("end the active session before revoking Demo authorization")
        _revoke_user(store, user_id)
        _workspace(user_id).demo_execution_policy_path().unlink(missing_ok=True)
        return {"authorized": False}


def stop_all(reason: str = "RUNTIME_STOPPED") -> dict:
    with session_lock():
        raw_files = os.environ.get("VSIGNAL_WINDOWS_HOST_FILES", "")
        if (raw_files and Path(raw_files).is_absolute() and
            (Path(raw_files) / "VSignalHostOnly.marker").is_file()):
            (Path(raw_files) / "VSignalDemoSession.txt").unlink(missing_ok=True)
            try:
                _workers(False)
            except (OSError, Refused):
                pass
        (agent_dir() / "demo-execution-session.json").unlink(missing_ok=True)
        store = Store(config.database())
        record = _record()
        result = _end_locked(store, reason) if record else {"active": False, "reason": reason}
        root = config.workspaces()
        if root.is_dir():
            for child in root.iterdir():
                if USER_ID.fullmatch(child.name) and any((child / name).exists() for name in (
                    "demo-execution-session.json", "read-only-full-book-approval.json",
                )):
                    _revoke_user(store, child.name)
        record_path().unlink(missing_ok=True)
        return result


def pause(store: Store, user_id: str) -> dict:
    with session_lock():
        record = _record()
        if record is None or record.get("user_id") != user_id:
            raise Refused("no session belongs to this account")
        if record["scope"] == "DEMO":
            ws = _workspace(user_id)
            grant = ws.demo_session_grant()
            if grant is None:
                return _end_locked(store, "GRANT_MISSING")
            revised = grant.model_copy(update={"entries_paused": True})
            _write(ws.demo_session_grant_path(), revised.model_dump_json())
            _write(agent_dir() / "demo-execution-session.json", revised.model_dump_json())
            raw_files = os.environ.get("VSIGNAL_WINDOWS_HOST_FILES", "")
            if raw_files and Path(raw_files).is_absolute():
                (Path(raw_files) / "VSignalDemoSession.txt").unlink(missing_ok=True)
            ws.store().set_killed(True)
            ws.store().save_settings(ws.store().settings().model_copy(update={
                "mode": "DISABLED", "auto_execute": False,
            }))
            store.set_setting(user_id, "exec:paused", "ON")
        else:
            for frame in ("M15", "H1"):
                store.set_setting(user_id, f"monitoring:{frame}", "OFF")
        record["phase"] = "PAUSED"
        _write(record_path(), json.dumps(record))
        return record


def resume(store: Store, user_id: str) -> dict:
    now = datetime.now(UTC).replace(microsecond=0)
    with session_lock():
        record = _record()
        if record is None or record.get("user_id") != user_id:
            raise Refused("no session belongs to this account")
        if record["phase"] != "PAUSED" or now >= datetime.fromisoformat(record["deadline_utc"]):
            raise Refused("session is not paused or has expired")
        if not cutoff_current(now):
            raise Refused("independent cutoff is unavailable")
        device = _device(store, user_id, now)
        book = _book(now)
        _template(book)
        if device != record["device_id"]:
            raise Refused("bound host changed")
        ws = _workspace(user_id)
        if record["scope"] == "DEMO":
            from app.api.platform import apply_exec_settings
            from app.platform.demo_bridge import DEMO_SEND_AUTHORIZED

            if not DEMO_SEND_AUTHORIZED:
                raise Refused("Demo execution capability remains off in this build")
            grant, policy = ws.demo_session_grant(), ws.demo_execution_policy()
            if session_grant_state(
                grant, policy, now, user_id=user_id, device_id=device,
                account_binding=book.account_binding,
            ) != "PAUSED":
                raise Refused("Demo grant or owner policy is unavailable")
            if (policy.account_masked != book.login_masked or
                (policy.server, policy.symbol, policy.broker_utc_offset_seconds) !=
                (book.server, book.symbol_spec.symbol, book.broker_utc_offset_seconds) or
                not ws.demo_approval() or not ws.broker_first_execution_approval()):
                raise Refused("broker identity or execution approvals changed")
            from app.local_gold_mt5_exec import VSIGNAL_MAGIC, intent_comment

            orders = ws.store().orders(500)
            if any(row["status"] in ("RESERVED", "UNCERTAIN") for row in orders):
                raise Refused("an unresolved order must be reconciled first")
            known = {intent_comment(row["intent_id"]): row for row in orders
                     if row["status"] == "OPEN" and row["account_mode"] == "MT5_DEMO"}
            seen = set()
            for position in book.positions:
                row = known.get(position.intent_comment)
                if (position.magic != VSIGNAL_MAGIC or row is None or
                    row["ticket"] != position.ticket):
                    raise Refused("broker position differs from the account ledger")
                seen.add(position.intent_comment)
            if seen != set(known):
                raise Refused("account ledger position is absent from the broker")
            if not _trader_ready(now, book.account_binding):
                raise Refused("account-bound Demo trader is not ready")
            settings = ws.store().settings().model_copy(update={
                "mode": "MT5_DEMO", "auto_execute": True,
                "auto_timeframes": tuple(grant.timeframes),
            })
            from app.api.platform import settings_beyond

            if settings_beyond(settings, grant, policy):
                raise Refused("risk settings exceed owner policy")
            revised = grant.model_copy(update={"entries_paused": False})
            _write(ws.demo_session_grant_path(), revised.model_dump_json())
            _write(agent_dir() / "demo-execution-session.json", revised.model_dump_json())
            try:
                ledger = ws.store()
                if ledger.connection().get("kind") != "MT5_LOCAL":
                    ledger.set_connection({"kind": "MT5_LOCAL", "connected_utc": now.isoformat()})
                ws.store().set_killed(False)
                apply_exec_settings(store, Principal(user_id=user_id, kind="SESSION", email=""),
                                    ws, settings)
            except BaseException:
                _write(ws.demo_session_grant_path(), grant.model_dump_json())
                _write(agent_dir() / "demo-execution-session.json", grant.model_dump_json())
                ws.store().set_killed(True)
                raise
            store.set_setting(user_id, "exec:paused", "OFF")
            for frame in grant.timeframes:
                store.set_setting(user_id, f"monitoring:{frame}", "ON")
        else:
            approval = ws.read_only_full_book_approval()
            if approval is None or not approval.current(now):
                raise Refused("read-only authorization is unavailable")
            for frame in ("M15", "H1"):
                store.set_setting(user_id, f"monitoring:{frame}", "ON")
        record["phase"] = "ACTIVE"
        _write(record_path(), json.dumps(record))
        return record


def status(user_id: str) -> dict:
    from app.platform.demo_bridge import DEMO_SEND_AUTHORIZED

    record = _record()
    if record is None or record.get("user_id") != user_id:
        return {"active": False, "cutoff": cutoff_current(),
                "demo_capability": DEMO_SEND_AUTHORIZED}
    return {**record, "active": True, "cutoff": cutoff_current(),
            "demo_capability": DEMO_SEND_AUTHORIZED}


def cutoff_tick() -> dict:
    with session_lock():
        record = _record()
        if record is None:
            return {"active": False}
        now = datetime.now(UTC)
        reason = ""
        try:
            if now >= datetime.fromisoformat(record["deadline_utc"]):
                reason = "DEADLINE"
            elif record.get("phase") == "STARTING":
                if now - datetime.fromisoformat(record["started_utc"]) > timedelta(seconds=120):
                    reason = "STARTUP_TIMEOUT"
            else:
                ws = _workspace(record["user_id"])
                if record["scope"] == "DEMO":
                    grant = ws.demo_session_grant()
                    if session_grant_state(
                        grant, ws.demo_execution_policy(), now,
                        user_id=record["user_id"], device_id=record["device_id"],
                        account_binding=grant.account_binding if grant else None,
                    ) not in ("ACTIVE", "PAUSED"):
                        reason = "GRANT_INVALID"
                elif ws.read_only_full_book_approval() is None:
                    reason = "GRANT_INVALID"
                if not reason:
                    with urllib.request.urlopen(
                        "http://127.0.0.1:8018/health", timeout=2
                    ) as response:
                        if response.status != 200:
                            reason = "ENGINE_LOST"
        except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError):
            reason = "CHECK_FAILED"
        if reason:
            return _end_locked(Store(config.database()), reason)
        return {"active": True}
