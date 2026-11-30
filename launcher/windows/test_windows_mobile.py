"""Focused Windows notification authorization and revocation boundaries."""

from __future__ import annotations

import contextlib
import inspect
import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.platform import alerts, mobile_grant, windows_mobile, windows_session


class Store:
    def __init__(self, fingerprint: str):
        self.fingerprint = fingerprint

    def settings(self, _user):
        return {"mobile:opted_in": "ON", "mobile:id_hash": self.fingerprint,
                "mobile:pairing_id": "b" * 32, "mobile:agent_id": "agent-1"}

    def open(self):
        raise AssertionError("outbox was replaced for this lifecycle test")


def test_account_bound_test_grant_id_handoff_and_expiry(tmp_path, monkeypatch):
    user = "a" * 32
    binding = "c" * 32
    workspace = SimpleNamespace(root=tmp_path / "workspace", user_id=user)
    workspace.root.mkdir()
    agent = tmp_path / "agent"
    agent.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    now = datetime.now(UTC).replace(microsecond=0)
    policy = {"review_id": "mobile-review-001", "user_id": user,
              "device_id": "device-abcdef", "account_binding": binding,
              "account_masked": "****123", "valid_until_utc": (now + timedelta(hours=2)).isoformat()}
    session = {"user_id": user, "scope": "MONITORING", "phase": "ACTIVE",
               "deadline_utc": (now + timedelta(hours=1)).isoformat()}
    fingerprint, _ = alerts.mobile_id_record("A1B2C3D4")
    store = Store(fingerprint)
    workers = []
    released = []
    monkeypatch.setattr(windows_mobile, "cutoff_current", lambda moment: True)
    monkeypatch.setattr(alerts, "MOBILE_SEND_AUTHORIZED", True)
    monkeypatch.setattr("mt5.demo_terminal.HOST_MOBILE_SEND_AUTHORIZED", True)
    monkeypatch.setattr(windows_mobile, "_policy", lambda account: policy)
    monkeypatch.setattr(windows_mobile, "Store", lambda database: store)
    monkeypatch.setattr(windows_mobile.config, "database", lambda: state / "platform.db")
    monkeypatch.setattr(windows_mobile, "_workers", lambda enabled: workers.append(enabled))
    monkeypatch.setattr(windows_session, "state_dir", lambda: state)
    monkeypatch.setattr(windows_session, "agent_dir", lambda: agent)
    monkeypatch.setattr(windows_session, "_workspace", lambda account: workspace)
    monkeypatch.setattr(windows_session, "_record", lambda: session)
    monkeypatch.setattr(windows_session, "session_lock", contextlib.nullcontext)
    monkeypatch.setattr(mobile_grant, "permitted", lambda ws, at: (
        mobile_grant.load(ws.root / mobile_grant.NAME), ""))
    monkeypatch.setattr(alerts, "MobileOutbox", lambda connect: SimpleNamespace(
        release=lambda account: released.append(account) or 0))

    with pytest.raises(windows_session.Refused, match="current account"):
        session["user_id"] = "d" * 32
        windows_mobile.start(store, user, policy["review_id"], minutes=15)
    session["user_id"] = user
    with pytest.raises(windows_session.Refused, match="30 minutes"):
        windows_mobile.start(store, user, policy["review_id"], minutes=31)
    grant = windows_mobile.start(store, user, policy["review_id"], minutes=15)
    assert grant["scope"] == "MOBILE_TEST_ONLY" and workers[-1] is True
    assert mobile_grant.load(workspace.root / mobile_grant.NAME) == mobile_grant.load(agent / mobile_grant.NAME)
    with pytest.raises(windows_session.Refused, match="differs"):
        windows_mobile.enter_id(store, user, "00000000")
    windows_mobile.enter_id(store, user, "A1B2C3D4")
    assert (agent / "mobile-id").read_text() == "A1B2C3D4"
    record = state / windows_mobile.RECORD
    value = json.loads(record.read_text())
    value["deadline_utc"] = (now - timedelta(seconds=1)).isoformat()
    record.write_text(json.dumps(value))
    assert windows_mobile.tick()["active"] is False
    assert not (workspace.root / mobile_grant.NAME).exists()
    assert not (agent / mobile_grant.NAME).exists()
    assert not (agent / "mobile-id").exists()
    assert workers[-1] is False and released == [user]
    with pytest.raises(windows_session.Refused, match="used"):
        windows_mobile.start(store, user, policy["review_id"], minutes=15)


def test_default_notification_gates_remain_off():
    from mt5 import demo_terminal
    from launcher.windows import cutoff_worker

    assert alerts.MOBILE_SEND_AUTHORIZED is False
    assert demo_terminal.HOST_MOBILE_SEND_AUTHORIZED is False
    script = Path(__file__).with_name("vsignal.ps1").read_text()
    assert 'stop_mobile("CUTOFF_RESTART")' in inspect.getsource(cutoff_worker.run)
    assert "Revoke-WindowsSessions $release" in script


def test_notification_cleanup_failure_still_revokes_trading_session(tmp_path, monkeypatch):
    from app.platform import windows_mobile

    record = tmp_path / "windows-session.json"
    record.write_text("active")
    revoked = []
    monkeypatch.setattr(windows_session, "_record", lambda: {"user_id": "a" * 32,
                                                            "session_id": "one"})
    monkeypatch.setattr(windows_session, "record_path", lambda: record)
    monkeypatch.setattr(windows_session, "_revoke_user", lambda store, user: revoked.append(user))
    monkeypatch.setattr(windows_mobile, "_record", lambda: {"user_id": "a" * 32})
    def fail(store, reason):
        raise OSError("outbox unavailable")
    monkeypatch.setattr(windows_mobile, "_end_locked", fail)
    with pytest.raises(OSError, match="outbox unavailable"):
        windows_session._end_locked(object(), "EMERGENCY_STOP")
    assert revoked == ["a" * 32]
    assert not record.exists()


def test_lost_cutoff_blocks_engine_and_host_and_caps_ea_message(tmp_path, monkeypatch):
    from mt5 import demo_terminal

    heartbeat = tmp_path / "cutoff.heartbeat"
    heartbeat.write_text(str(int(time.time()) - 10))
    monkeypatch.setenv("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT", str(heartbeat))
    assert mobile_grant.permitted(SimpleNamespace(root=tmp_path), datetime.now(UTC)) == (
        None, "CUTOFF_UNAVAILABLE")
    monkeypatch.setattr(demo_terminal, "HOST_MOBILE_SEND_AUTHORIZED", True)
    bridge = demo_terminal.TerminalBridge.__new__(demo_terminal.TerminalBridge)
    bridge.mobile_state = tmp_path
    bridge.binding = "c" * 32
    bridge.mobile_id = "A1B2C3D4"
    bridge.mobile_pairing = "b" * 32
    assert bridge._mobile_grant() is None
    assert bridge.mobile_id == ""

    heartbeat.write_text(str(int(time.time())))
    fingerprint, _ = alerts.mobile_id_record("A1B2C3D4")
    bridge.directory = tmp_path
    bridge.mobile_id = "A1B2C3D4"
    bridge._mobile_grant = lambda: object()
    bridge._mobile_claimed = lambda grant, alert_id: True
    bridge.backend = SimpleNamespace(
        mobile_status=lambda: {"state": "READY", "pairing_id": "b" * 32,
                               "id_hash": fingerprint},
        mobile_lease=lambda pairing: {"alerts": [{"alert_id": 1, "attempt": 1,
            "expires_epoch": int(time.time()) + 300, "message": "Test",
            "pairing_id": pairing}]},
        mobile_validate=lambda command: {"valid": True},
    )
    bridge._mobile()
    body = (tmp_path / demo_terminal.MOBILE_FILE).read_text()
    expiry = int(next(line.split("=", 1)[1] for line in body.splitlines()
                      if line.startswith("expires_epoch=")))
    assert int(time.time()) < expiry <= int(time.time()) + 5


def test_capability_policy_requires_exact_bound_account_and_current_window(tmp_path, monkeypatch):
    user = "a" * 32
    workspace = SimpleNamespace(root=tmp_path)
    book = SimpleNamespace(account_binding="b" * 32, login_masked="****123",
                           server="Broker-Demo")
    policy = {"scope": "WINDOWS_MOBILE_CAPABILITY", "review_id": "mobile-review-001",
              "user_id": user, "device_id": "device-abcdef", "account_binding": "b" * 32,
              "account_masked": "****123", "server": "Broker-Demo",
              "valid_until_utc": (datetime.now(UTC) + timedelta(hours=1)).isoformat()}
    path = tmp_path / windows_mobile.POLICY
    path.write_text(json.dumps(policy))
    monkeypatch.setattr(windows_session, "_workspace", lambda account: workspace)
    monkeypatch.setattr(windows_session, "_book", lambda now: book)
    monkeypatch.setattr(windows_mobile, "_enrolled_device", lambda account: "device-abcdef")
    assert windows_mobile._policy(user)["review_id"] == "mobile-review-001"
    book.server = "Different-Demo"
    with pytest.raises(windows_session.Refused, match="bound account"):
        windows_mobile._policy(user)
    book.server = "Broker-Demo"
    policy["valid_until_utc"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    path.write_text(json.dumps(policy))
    with pytest.raises(windows_session.Refused, match="expired"):
        windows_mobile._policy(user)


def test_corrupt_record_recovery_removes_orphan_grants(tmp_path, monkeypatch):
    user = "a" * 32
    state, agent, root, files = (tmp_path / name for name in ("state", "agent", "users", "files"))
    for path in (state, agent, root / user, files):
        path.mkdir(parents=True)
    (state / windows_mobile.RECORD).write_text("broken")
    (root / user / mobile_grant.NAME).write_text("grant")
    (agent / mobile_grant.NAME).write_text("grant")
    (agent / "mobile-id").write_text("A1B2C3D4")
    (files / "VSignalHostOnly.marker").touch()
    (files / "VSignalDemoMobileAlert.txt").write_text("pending")
    monkeypatch.setenv("VSIGNAL_WINDOWS_HOST_FILES", str(files))
    monkeypatch.setattr(windows_session, "session_lock", contextlib.nullcontext)
    monkeypatch.setattr(windows_session, "state_dir", lambda: state)
    monkeypatch.setattr(windows_session, "agent_dir", lambda: agent)
    monkeypatch.setattr(windows_mobile.config, "database", lambda: state / "platform.db")
    monkeypatch.setattr(windows_mobile.config, "workspaces", lambda: root)
    monkeypatch.setattr(windows_mobile, "Store", lambda database: SimpleNamespace(open=None))
    monkeypatch.setattr(windows_mobile, "_workers", lambda notifier: None)
    released = []
    monkeypatch.setattr(alerts, "MobileOutbox", lambda connect: SimpleNamespace(
        release=lambda account: released.append(account)))
    windows_mobile.stop_all("RECOVERY")
    assert released == [user]
    assert not any(path.exists() for path in (
        state / windows_mobile.RECORD, root / user / mobile_grant.NAME,
        agent / mobile_grant.NAME, agent / "mobile-id",
        files / "VSignalDemoMobileAlert.txt"))


def test_build_verifies_enrollment_without_requiring_stopped_agent_heartbeat(tmp_path, monkeypatch):
    from mt5 import vsignal_agent

    user = "a" * 32
    device = "device-abcdef"
    monkeypatch.setattr(vsignal_agent, "device_fingerprint", lambda: device)
    monkeypatch.setattr(windows_mobile.config, "database", lambda: tmp_path / "platform.db")
    class Database:
        def execute(self, query, values):
            assert "revoked=0" in query and "last_seen" not in query
            assert values == (user, device)
            return SimpleNamespace(fetchone=lambda: (1,))
    monkeypatch.setattr(windows_mobile, "Store", lambda path: SimpleNamespace(
        open=lambda: contextlib.nullcontext(Database())))
    assert windows_mobile._enrolled_device(user) == device
