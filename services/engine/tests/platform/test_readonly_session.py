"""4B-1C launcher-native read-only sessions: cutoff before grants, fail closed.

Loads the tracked launcher module and drives it against a temporary platform
database and workspace. launchctl and sntp are stubbed; nothing leaves tmp.
"""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.platform.identity import Principal, Store
from app.platform.workspace import Workspace

MODULE = (Path(__file__).resolve().parents[4]
          / "launcher/macos/VSignal.app/Contents/Resources/readonly_session.py")
BINDING = "0123456789abcdef0123456789abcdef"
DEVICE = "vsignal-test-device-0123456789"
TEMPLATE = {
    "source_rights_id": "SYNTHETIC-ONLY", "server": "Monex-Demo", "symbol": "XAUUSD.m",
    "instrument": "XAUUSD", "chart_price_basis": "BID", "broker_utc_offset_seconds": 7200,
    "utc_dst_proof_id": "SYNTHETIC-ONLY", "max_host_observation_seconds": 120,
    "max_host_clock_drift_seconds": "2", "max_bridge_lag_seconds": 1,
    "max_quote_age_seconds": 5, "max_bar_age_seconds": 120, "max_reference_age_seconds": 120,
    "max_price_delta": "0.50", "quote_policy_id": "SYNTHETIC-ONLY",
    "max_quote_entry_delta": "0.50", "max_spread": "0.30", "alert_expiry_seconds": 60,
    "cooldown_seconds": 3600, "max_monitor_gap_seconds": 1200,
}


@pytest.fixture
def session(deployment, monkeypatch, tmp_path: Path):
    spec = importlib.util.spec_from_file_location("readonly_session", MODULE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    support = tmp_path / "support"
    support.mkdir()
    files = tmp_path / "files"
    files.mkdir()
    for key, value in {
        "VSIGNAL_SUPPORT": support, "VSIGNAL_STATE_DIR": tmp_path,
        "VSIGNAL_LAUNCH_AGENTS": tmp_path / "LaunchAgents", "VSIGNAL_MT5_FILES": files,
        "VSIGNAL_MT5_DEMO_BINDING": BINDING, "VSIGNAL_MT5_DEMO_LOGIN": "1004819258",
    }.items():
        monkeypatch.setenv(key, str(value))
    monkeypatch.delenv("VSIGNAL_EXECUTION_AUTHORIZATION", raising=False)
    now = datetime.now(UTC)
    store = Store(tmp_path / "platform.db")
    user = store.create_user("owner@example.test", "correct-horse-battery", now)
    store.redeem_enrollment(store.create_enrollment(user, "mac", now), DEVICE, now)
    (tmp_path / "agent-auth.json").write_text(json.dumps({"token": "t" * 40, "device": DEVICE}))
    ledger = Workspace.of(Principal(user_id=user, kind="SESSION", email="")).store()
    ledger.set_killed(True)
    (support / "readonly-policy-template.json").write_text(json.dumps(TEMPLATE))
    (support / "readonly-policy-template.json").chmod(0o600)
    (files / "VSignalDemoState.json").write_text(json.dumps({
        "is_demo": True, "server": "Monex-Demo", "account_binding": BINDING,
        "login_masked": "****258", "symbol_spec": {"symbol": "XAUUSD.m"},
        "positions_total": 0, "pending_orders_total": 0, "broker_utc_offset_seconds": 7200,
        "tick_at_utc": now.isoformat(),
    }))
    calls: list[list[str]] = []
    state = {"watcher_ok": True}

    def run(argv, **_kwargs):
        calls.append(list(argv))
        if argv[:2] == ["launchctl", "bootstrap"]:
            # The grants must not exist yet when the cutoff is registered.
            assert not list(Workspace.of(Principal(user_id=user, kind="SESSION", email=""))
                            .root.glob("approval-*.json"))
            if state["watcher_ok"]:
                mod.log_path().parent.mkdir(parents=True, exist_ok=True)
                with open(mod.log_path(), "a") as fh:
                    fh.write('{"event": "OK"}\n')
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(mod, "run", run)
    monkeypatch.setattr(mod, "ntp_offset", lambda: 0.02)
    monkeypatch.setattr(mod.time, "sleep", lambda _s: None)
    mod.test_user, mod.test_calls, mod.test_state, mod.test_ledger = user, calls, state, ledger
    return mod


def grants(mod) -> list[Path]:
    return sorted(mod.workspace(mod.test_user).glob("*approval*.json"))


def test_start_registers_the_cutoff_before_granting_and_end_revokes(session):
    record = session.start(30)

    assert [c[1] for c in session.test_calls if c[0] == "launchctl"] == ["bootstrap"]
    assert [p.name for p in grants(session)] == [
        "approval-H1.json", "approval-M15.json", "read-only-full-book-approval.json"]
    assert all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in grants(session))
    m15 = json.loads((session.workspace(session.test_user) / "approval-M15.json").read_text())
    assert m15["approval_id"] == f"owner-session-{record['session_id']}-M15"
    assert m15["valid_until_utc"].startswith(record["deadline_utc"][:16])
    assert session.plist_path().exists()

    result = session.end("OWNER_ENDED")

    assert grants(session) == []
    assert not session.session_path().exists() and not session.plist_path().exists()
    assert result["kill"] is True and result["mode"] == "DISABLED"
    events = [json.loads(line)["event"] for line in session.ledger_path().read_text().splitlines()]
    assert events == ["STARTED", "ENDED"]


def test_an_unverified_cutoff_grants_nothing(session):
    session.test_state["watcher_ok"] = False
    with pytest.raises(session.Refused, match="nothing was granted"):
        session.start(30)
    assert grants(session) == []
    assert not session.session_path().exists() and not session.plist_path().exists()


@pytest.mark.parametrize("minutes", [0, 91, 1440])
def test_session_length_is_capped_at_ninety_minutes_for_now(session, monkeypatch, minutes):
    monkeypatch.setenv("VSIGNAL_SESSION_MAX_MINUTES", "1440")
    with pytest.raises(session.Refused, match="1-90"):
        session.start(minutes)
    assert grants(session) == []


def test_preflight_refuses_kill_off_execution_grants_and_stale_books(session):
    session.test_ledger.set_killed(False)
    with pytest.raises(session.Refused, match="KILL"):
        session.start(30)
    session.test_ledger.set_killed(True)

    exec_grant = session.workspace(session.test_user) / "demo-execution-approval.json"
    exec_grant.write_text("{}")
    with pytest.raises(session.Refused, match="EXECUTION_GRANT"):
        session.start(30)
    exec_grant.unlink()

    book = Path(os.environ["VSIGNAL_MT5_FILES"]) / "VSignalDemoState.json"
    data = json.loads(book.read_text())
    data["tick_at_utc"] = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    book.write_text(json.dumps(data))
    with pytest.raises(session.Refused, match="fresh"):
        session.start(30)
    assert grants(session) == [] and not session.session_path().exists()


def test_a_template_cannot_smuggle_a_window_or_identifier(session):
    session.template_path().write_text(json.dumps({**TEMPLATE, "valid_until_utc": "2099-01-01"}))
    with pytest.raises(session.Refused, match="template"):
        session.start(30)


def test_an_unenrolled_mac_is_refused(session):
    (Path(os.environ["VSIGNAL_STATE_DIR"]) / "agent-auth.json").unlink()
    with pytest.raises(session.Refused, match="enrolled"):
        session.start(30)


def test_watch_ends_the_session_at_its_deadline(session, monkeypatch):
    session.start(30)
    session.watch()
    assert grants(session)  # inside the window: still granted
    later = datetime.now(UTC) + timedelta(minutes=31)
    monkeypatch.setattr(session, "now_utc", lambda: later)

    session.watch()

    assert grants(session) == []
    ended = json.loads(session.ledger_path().read_text().splitlines()[-1])
    assert ended["reason"] == "DEADLINE"


def test_watch_ends_the_session_on_a_safety_failure(session):
    session.start(30)
    session.test_ledger.set_killed(False)

    session.watch()

    assert grants(session) == []
    assert session.test_ledger.killed() is True  # re-asserted on the way out
    ended = json.loads(session.ledger_path().read_text().splitlines()[-1])
    assert ended["reason"] == "KILL_OR_MODE_CHANGED"


def test_a_second_session_cannot_start_while_one_is_active(session):
    session.start(30)
    with pytest.raises(session.Refused, match="already exists"):
        session.start(30)


def test_a_group_readable_or_linked_template_is_refused(session):
    session.template_path().chmod(0o644)
    with pytest.raises(session.Refused, match="owner-only"):
        session.start(30)
    real = session.template_path().with_name("elsewhere.json")
    session.template_path().rename(real)
    real.chmod(0o600)
    session.template_path().symlink_to(real)
    with pytest.raises(session.Refused, match="owner-only"):
        session.start(30)
    assert grants(session) == []


def test_an_expired_or_foreign_template_opens_nothing(session, monkeypatch):
    path = session.template_path()
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    path.write_text(json.dumps({**TEMPLATE, "template_valid_until_utc": past}))
    with pytest.raises(session.Refused, match="expired"):
        session.start(30)
    path.write_text(json.dumps({**TEMPLATE, "server": "Other-Demo"}))
    with pytest.raises(session.Refused, match="another server"):
        session.start(30)
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    path.write_text(json.dumps({**TEMPLATE, "template_valid_until_utc": future}))
    assert session.owner_template() == TEMPLATE
