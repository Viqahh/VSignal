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
    for name in ("readonly_session", "capability", "workers", "mobile_uat"):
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
    experts = tmp_path / "Experts"
    experts.mkdir()
    cap = sys.modules["capability"]
    release = support / "runtime-releases/default-release"
    for capability in cap.FLIPS.values():
        for name, constant in capability.items():
            (release / name).parent.mkdir(parents=True, exist_ok=True)
            with open(release / name, "a") as fh:
                fh.write(f"# source\n{constant} = False\nOTHER = 1\n")
    shipped = (mod.EA_NAME, "VSignal.ex5", "VSignalCandles.ex5", "VSignalTrader.ex5")
    for name in shipped:
        (release / "mt5" / name).write_text("notify only")
    (release / "mt5/ea-manifest.sha256").write_text("".join(
        f"{cap.digest(release / 'mt5' / name)}  {name}\n" for name in shipped))
    (files / "VSignalDemoState.json").write_text(json.dumps({"broker_utc_offset_seconds": 7200}))
    (release / "APPROVED_COMMIT").write_text("a" * 40 + "\n")
    (support / "runtime").symlink_to(release, target_is_directory=True)
    sys.modules["workers"].configure(binding=BINDING, login="1004819258", server="Monex-Demo",
                                     symbol="XAUUSD.m", offset=7200)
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
    chain: dict[str, str] = {}  # never the Mac's own Keychain
    monkeypatch.setattr(mod, "keep", lambda value: bool(chain.update(id=value)) or True)
    monkeypatch.setattr(mod, "kept", lambda: chain.get("id", ""))
    monkeypatch.setattr(mod, "forget", chain.clear)
    mod.chain = chain
    mod.rs, mod.t = rs, dict(user=user, ws=ws, store=store, state=state, tmp=tmp_path,
                             files=files, support=support)
    return mod


def authorize(uat, review="review-0001", minutes=30, **start):
    begin = datetime.now(UTC) + timedelta(**start)
    return uat.authorize(review, begin, begin + timedelta(minutes=minutes))


def refused(call, *args, **kwargs) -> str:
    sys_refused = sys.modules["readonly_session"].Refused
    with pytest.raises(sys_refused) as caught:
        call(*args, **kwargs)
    return str(caught.value)


def test_a_grant_exists_only_after_a_confirmed_cutoff_and_is_bounded(uat):
    ws = uat.t["ws"]
    assert uat.status()["line"] == "none"
    for minutes in (-1, 0, 31):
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
    installed = uat.t["tmp"] / "Experts" / uat.EA_NAME
    workers = sys.modules["workers"]
    assert installed.read_text() == "notify only" and "notifier" in workers.current()
    for path in (*uat.grant_paths(ws), uat.record_path(), uat.ledger_path()):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert "already exists" in refused(authorize, uat, review="review-0002")
    uat.revoke("TEST")
    assert workers.current() == {"m15", "h1"}  # closed by the hub; the file alone does nothing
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
    uat.build()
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
    uat.build()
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
    assert uat.chain == {}  # a wrong one is not kept
    assert "did not take" in refused(uat.enter_id, METAQUOTES, 2)
    assert not uat.id_path().exists()
    assert uat.chain == {"id": METAQUOTES}  # the right one is, whatever the host did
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
    assert settings["mobile:opted_in"] == "ON" and settings["mobile:id_hash"]  # configuration
    assert uat.chain == {"id": METAQUOTES}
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
    assert result["last_test"]["state"] == "HELD" and result["pairing_ended"] is False
    assert queue.last_test(user)["state"] == "REVOKED"
    uat.revoke("TEST")
    uat.watch()
    assert uat.status()["line"] == "none"


def test_bad_input_is_never_echoed(uat, capsys):
    assert uat.main(["authorize", "--review", "review-0001", "--start", "now",
                     "--until", "25:99"]) == 2
    assert json.loads(capsys.readouterr().out) == {"refused": "masukan tidak valid"}


def test_the_end_is_the_owners_own_clock_and_a_late_start_never_extends_it(uat, monkeypatch):
    now = datetime.now(UTC).replace(microsecond=0)
    # Asked for 20 minutes ago until 10 minutes from now: what is left is 10 minutes, not 30.
    uat.authorize("review-0001", now - timedelta(minutes=20), now + timedelta(minutes=10))
    grant = load(uat.grant_paths(uat.t["ws"])[0])
    assert grant.valid_until_utc == now + timedelta(minutes=10)
    assert grant.valid_from_utc >= now
    assert uat.clock("12:05").astimezone().strftime("%H:%M") == "12:05"


def test_the_temporary_build_is_two_lines_bound_to_the_grant_and_put_back(uat):
    support = uat.t["support"]
    default = (support / "runtime").resolve()
    assert refused(uat.build)  # no authorization, no build
    assert uat.step() == {"step": "AUTHORIZE"}
    authorize(uat)
    assert uat.step() == {"step": "BUILD"}
    cap = sys.modules["capability"]
    armed = ["MOBILE_SEND_AUTHORIZED", "HOST_MOBILE_SEND_AUTHORIZED"]
    assert "not the one" in refused(cap.verify, armed)
    assert cap.needed()
    uat.build()
    build = (support / "runtime").resolve()
    assert build == cap.derived().resolve() and build != default
    for name, constant in cap.FLIPS["mobile"].items():
        off, on = f"{constant} = False", f"{constant} = True"
        assert (build / name).read_text() == (default / name).read_text().replace(
            f"\n{off}\n", f"\n{on}\n")
        assert off in (default / name).read_text()
    assert cap.verify(armed) == {"capabilities": ["mobile"]}
    assert "not the ones" in refused(cap.verify, [*armed, "DEMO_SEND_AUTHORIZED"])
    uat.verify_start()
    assert uat.step() == {"step": "SESSION"}
    # A build changed after it was authorized does not start.
    changed = build / "mt5/demo_terminal.py"
    original = changed.read_text()
    changed.write_text(original + "# altered\n")
    assert "not the one" in refused(cap.verify, armed)
    changed.write_text(original)
    cap.verify(armed)
    uat.revoke("TEST")
    assert refused(uat.verify_start) and refused(cap.verify, armed)
    assert uat.restore()["changed"] is True and (support / "runtime").resolve() == default
    assert uat.restore()["changed"] is False


def test_an_ambiguous_flag_is_never_flipped_and_the_default_stays(uat):
    support = uat.t["support"]
    default = (support / "runtime").resolve()
    path = default / "mt5/demo_terminal.py"
    path.write_text(path.read_text() + "HOST_MOBILE_SEND_AUTHORIZED = False\n")
    authorize(uat)
    assert "exactly once" in refused(uat.build)
    assert (support / "runtime").resolve() == default


def test_the_guide_walks_to_ready_and_back(uat, monkeypatch):
    user, store = uat.t["user"], uat.t["store"]
    authorize(uat)
    uat.build()
    uat.rs.session_path().write_text("{}")
    state = uat.t["files"] / "VSignalNotifierState.json"
    hub = uat.t["files"] / "VSignalHub.json"

    def book(**ea):
        facts = dict(order_code=False, notify_code=True, notify_enabled=True, read_only=True,
                     terminal_push=True)
        facts.update(ea)
        state.write_text(json.dumps({"read_at_utc": datetime.now(UTC).isoformat(), "ea": facts,
                                     "account_binding": BINDING}))

    assert uat.step()["step"] == "TERMINAL"
    hub.write_text(json.dumps({"read_at_utc": datetime.now(UTC).isoformat(), "bound": True,
                               "connected": True, "identity": True, "account_binding": BINDING}))
    assert uat.step()["step"] == "EA"
    for fact, wanted in (({"notify_code": False}, "EA"), ({"order_code": True}, "EA"),
                         ({"terminal_push": False}, "TERMINAL_PUSH")):
        book(**fact)
        assert uat.step()["step"] == wanted
    book()
    assert uat.step()["step"] == "PAIR"
    agent = store.agents(user, datetime.now(UTC))[0]["agent_id"]
    MobileOutbox(store.open).pair(user, {"id_hash": "x", "agent_id": agent}, datetime.now(UTC))
    assert uat.step()["step"] == "HOST"
    pairing = store.setting(user, "mobile:pairing_id")

    def report(held):
        store.set_setting(user, "host:report", json.dumps(
            {"agent_id": agent, "at": datetime.now(UTC).isoformat(), "mobile_pairing": held}))

    report(None)
    assert uat.step()["step"] == "ENTER_ID"
    report(pairing)
    assert uat.step()["step"] == "READY"
    later = datetime.now(UTC) + timedelta(minutes=31)
    monkeypatch.setattr(uat.rs, "now_utc", lambda: later)
    assert uat.step()["step"] == "EXPIRED"


def test_preflight_names_what_is_missing_before_asking_for_anything(uat):
    assert uat.preflight() == []
    (uat.t["support"] / "runtime-releases/default-release/mt5" / uat.EA_NAME).unlink()
    uat.t["ws"].store().set_killed(False)
    assert {"EA_NOT_PREPARED", "KILL_OR_MODE_CHANGED"} <= set(uat.preflight())
    assert not uat.record()


def test_the_guide_refuses_while_the_page_shows_another_account(uat):
    store, user = uat.t["store"], uat.t["user"]
    other = store.add_broker_account(user, "Other", datetime.now(UTC))
    store.set_setting(user, "broker:active", other)
    assert uat.preflight() == ["PAGE_SHOWS_ANOTHER_ACCOUNT"]
    store.set_setting(user, "broker:active", user)
    assert uat.preflight() == []


def test_a_kept_id_is_handed_over_again_only_while_it_is_still_this_accounts(uat, monkeypatch):
    user, store = uat.t["user"], uat.t["store"]
    fingerprint, suffix = mobile_id_record(METAQUOTES)
    MobileOutbox(store.open).pair(user, {"id_hash": fingerprint, "id_suffix": suffix},
                                  datetime.now(UTC))
    assert "Keychain" in refused(uat.feed)
    uat.chain["id"] = METAQUOTES
    assert "mobile test" in refused(uat.feed) or "authorization" in refused(uat.feed)  # no grant
    authorize(uat)
    monkeypatch.setattr(uat.time, "sleep", lambda _s: uat.id_path().unlink(missing_ok=True))
    assert uat.feed() == {"accepted": True}
    MobileOutbox(store.open).pair(user, None, datetime.now(UTC))  # deleted on the page
    refused(uat.feed)
    assert uat.chain == {}


def test_a_confirmed_handset_is_taken_from_its_own_terminal_and_never_asked_again(uat, monkeypatch):
    user, store = uat.t["user"], uat.t["store"]
    mine, other = "0A1B2C3D", "FFFF0000"
    fingerprint, suffix = mobile_id_record(mine)
    MobileOutbox(store.open).pair(user, {"id_hash": fingerprint, "id_suffix": suffix},
                                  datetime.now(UTC))
    authorize(uat)
    monkeypatch.setattr(uat.time, "sleep", lambda _s: uat.id_path().unlink(missing_ok=True))
    files = uat.t["tmp"] / "terminal/MQL5/Files"
    logs = uat.t["tmp"] / "terminal/logs"
    logs.mkdir(parents=True)
    monkeypatch.setenv("VSIGNAL_MT5_FILES", str(files))

    def log(*lines):
        (logs / "20261125.log").write_bytes("\r\n".join(lines).encode("utf-16"))

    row = "MR\t0\t19:32:06.494\tNotifications\tnotification 'x' sent to '{}'"
    log(row.format(mine))
    assert "Keychain" in refused(uat.feed)  # not a confirmed handset yet
    pairing = store.settings(user)["mobile:pairing_id"]
    with store.open() as db:
        for key, value in (("verified_at", "2026-11-25T12:31:47+00:00"),
                           ("verified_pairing", pairing)):
            db.execute("INSERT OR REPLACE INTO user_settings (user_id, key, value) VALUES (?,?,?)",
                       (user, f"mobile:{key}", value))
    log(row.format(other))
    assert "Keychain" in refused(uat.feed)  # another handset is never believed
    log("MR\t0\tExperts\tprinted " + mine)
    assert "Keychain" in refused(uat.feed)  # nor text that is not MetaTrader's own line
    log(row.format(other), row.format(mine))
    with monkeypatch.context() as patch:
        patch.setenv("VSIGNAL_MT5_DEMO_BINDING", "f" * 32)
        assert "Keychain" in refused(uat.feed)  # another account's terminal
    assert uat.feed() == {"accepted": True}
    assert uat.chain == {"id": mine}


def test_spaces_and_case_do_not_make_the_same_id_another(uat):
    from app.platform.alerts import mobile_id_matches
    fingerprint, _ = mobile_id_record(" 0a1b 2c3d\n")
    for same in ("0A1B2C3D", "0a1b2c3d", " 0A1B2C3D "):
        assert mobile_id_matches(fingerprint, same)
    assert not mobile_id_matches(fingerprint, "0A1B2C3E")
    mixed, _ = mobile_id_record("AbCdEf12345")  # another shape is compared exactly
    assert mobile_id_matches(mixed, "AbCdEf12345") and not mobile_id_matches(mixed, "ABCDEF12345")
