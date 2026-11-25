"""The launcher's one-message mobile authorization: cutoff first, bounded, private, revocable.

launchctl is stubbed and nothing leaves tmp. No message can be sent: the static gates stay
False and no terminal exists.
"""

from __future__ import annotations

import importlib.util
import json
import stat
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.platform.alerts import MobileOutbox, mobile_id_record
from app.platform.identity import Principal, Store
from app.platform.mobile_grant import load
from app.platform.workspace import Workspace

RES = Path(__file__).resolve().parents[4] / "launcher/macos/VSignal.app/Contents/Resources"
BINDING = "0123456789abcdef0123456789abcdef"
DEVICE = "vsignal-test-device-0123456789"
METAQUOTES = "ZZ99TEST"


@pytest.fixture
def uat(deployment, monkeypatch, tmp_path: Path):
    for name in ("readonly_session", "mobile_uat"):
        spec = importlib.util.spec_from_file_location(name, RES / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
    mod, rs = sys.modules["mobile_uat"], sys.modules["readonly_session"]
    support, files = tmp_path / "support", tmp_path / "files"
    support.mkdir()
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
    ws = Workspace.of(Principal(user_id=user, kind="SESSION", email=""))
    ws.store().set_killed(True)
    state = {"ok": True}

    def run(argv, **_kwargs):
        if argv[:2] == ["launchctl", "bootstrap"]:
            assert not any(path.exists() for path in mod.grant_paths(ws))  # cutoff first
            if state["ok"]:
                with open(mod.log_path(), "a") as fh:
                    fh.write('{"event": "OK"}\n')
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(rs, "run", run)
    monkeypatch.setattr(rs.time, "sleep", lambda _s: None)
    mod.rs, mod.t = rs, dict(user=user, ws=ws, store=store, state=state, tmp=tmp_path,
                             files=files, support=support)
    return mod


def authorize(uat, review="review-0001", minutes=30, **start):
    return uat.authorize(review, datetime.now(UTC) + timedelta(**start), minutes)


def refused(call, *args, **kwargs) -> str:
    sys_refused = sys.modules["readonly_session"].Refused
    with pytest.raises(sys_refused) as caught:
        call(*args, **kwargs)
    return str(caught.value)


def test_a_grant_exists_only_after_a_confirmed_cutoff_and_is_bounded(uat):
    ws = uat.t["ws"]
    assert uat.status()["line"] == "none"
    for minutes in (0, 31):
        assert "1-30" in refused(authorize, uat, minutes=minutes)
    assert "two hours" in refused(authorize, uat, hours=3)
    assert "review id" in refused(authorize, uat, review="x")
    uat.t["state"]["ok"] = False
    assert "nothing was granted" in refused(authorize, uat)
    assert not any(path.exists() for path in uat.grant_paths(ws)) and not uat.record()
    uat.t["state"]["ok"] = True
    authorize(uat)
    engine, host = (load(path) for path in uat.grant_paths(ws))
    assert engine == host and engine.max_messages == 1 and engine.account_masked == "****258"
    assert engine.valid_until_utc - engine.valid_from_utc == timedelta(minutes=30)
    for path in (*uat.grant_paths(ws), uat.record_path(), uat.ledger_path()):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert "already exists" in refused(authorize, uat, review="review-0002")
    uat.revoke("TEST")
    assert "already used" in refused(authorize, uat)  # a review id is spent for good


@pytest.mark.parametrize("danger", ["kill", "mode", "approval", "constant", "host", "session"])
def test_it_is_refused_beside_any_order_capability_and_ended_by_one(uat, monkeypatch, danger):
    import mt5.demo_terminal as host
    from app.platform import demo_bridge

    ws = uat.t["ws"]

    def arm():
        ledger = ws.store()
        if danger == "kill":
            ledger.set_killed(False)
        elif danger == "mode":
            ledger.save_settings(ledger.settings().model_copy(update={"mode": "SIMULATED"}))
        elif danger == "approval":
            ws.demo_approval_path().write_text("{}")
        elif danger == "constant":
            monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", True)
        elif danger == "host":
            monkeypatch.setattr(host, "HOST_DEMO_COMMAND_AUTHORIZED", True)
        else:
            (uat.t["support"] / "demo-session.json").write_text("{}")

    authorize(uat)
    uat.watch()
    assert uat.record()["phase"] == "GRANTED"
    uat.verify_start()
    arm()
    refused(uat.verify_start)
    uat.watch()
    assert not uat.record() and not any(path.exists() for path in uat.grant_paths(ws))
    assert refused(authorize, uat, review="review-0002")


def test_the_cutoff_ends_it_at_the_deadline_without_the_app(uat, monkeypatch):
    authorize(uat)
    later = datetime.now(UTC) + timedelta(minutes=31)
    monkeypatch.setattr(uat.rs, "now_utc", lambda: later)
    assert "expired" in refused(uat.verify_start)
    uat.watch()
    assert not uat.record() and not any(p.exists() for p in uat.grant_paths(uat.t["ws"]))
    last = json.loads(uat.ledger_path().read_text().splitlines()[-1])
    assert last["reason"] == "DEADLINE" and last["last_test"] is None


def test_a_scheduled_grant_lets_a_build_start_but_not_send_and_copies_must_agree(uat):
    from app.platform import mobile_grant

    ws = uat.t["ws"]
    authorize(uat, minutes=10, hours=1)
    assert uat.verify_start()["account"] == "****258"
    assert mobile_grant.permitted(ws, datetime.now(UTC)) == (None, "NOT_CURRENT")
    assert uat.status()["open"] is False
    assert "not open" in refused(uat.enter_id, METAQUOTES)
    uat.grant_paths(ws)[1].unlink()
    assert "differ" in refused(uat.verify_start)
    uat.watch()
    assert not uat.record()


def test_the_id_is_checked_handed_over_once_and_kept_nowhere(uat, monkeypatch, capsys):
    tmp, user = uat.t["tmp"], uat.t["user"]
    authorize(uat)
    assert "Peringatan Pintar" in refused(uat.enter_id, METAQUOTES)
    digest, suffix = mobile_id_record(METAQUOTES)
    queue = MobileOutbox(uat.t["store"].open)
    queue.pair(user, {"id_hash": digest, "id_suffix": suffix}, datetime.now(UTC))
    assert "differs" in refused(uat.enter_id, "WRONG123")
    assert "did not take" in refused(uat.enter_id, METAQUOTES, 2)
    assert not uat.id_path().exists()
    seen = {}

    def host(_seconds):  # stands in for the running agent
        seen["mode"] = stat.S_IMODE(uat.id_path().stat().st_mode)
        seen["value"] = uat.id_path().read_text()
        uat.id_path().unlink()

    monkeypatch.setattr(uat.time, "sleep", host)
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO(METAQUOTES + "\n"))
    assert uat.main(["enter-id"]) == 0
    assert seen == {"mode": 0o600, "value": METAQUOTES}
    local = uat.t["files"] / "VSignalDemoMobileAlert.txt"
    local.write_text("x")
    uat.revoke("TEST")
    assert not local.exists()
    settings = uat.t["store"].settings(user)
    assert settings["mobile:opted_in"] == "OFF" and not settings["mobile:id_hash"]
    out = capsys.readouterr()
    assert METAQUOTES not in out.out + out.err
    for path in tmp.rglob("*"):
        if path.is_file():
            assert METAQUOTES.encode() not in path.read_bytes(), path


def test_revocation_is_idempotent_and_keeps_the_outcome(uat):
    user, queue = uat.t["user"], MobileOutbox(uat.t["store"].open)
    authorize(uat)
    queue.pair(user, {"id_hash": "x"}, datetime.now(UTC))
    pairing = uat.t["store"].settings(user)["mobile:pairing_id"]
    queue.prepare(user, 5, "MOBILE_TEST", "Notification test", datetime.now(UTC),
                  pairing_id=pairing)
    result = uat.revoke("TEST")
    assert result["last_test"]["state"] == "HELD" and result["pairing_ended"]
    assert queue.last_test(user)["state"] == "REVOKED"
    uat.revoke("TEST")
    uat.watch()
    assert uat.status()["line"] == "none"


def test_bad_input_is_never_echoed(uat, capsys):
    assert uat.main(["authorize", "--review", "review-0001", "--start", "25:99"]) == 2
    assert json.loads(capsys.readouterr().out) == {"refused": "invalid input"}
