"""P4 continuous read-only sessions: the owner's window, recovery inside it, and evidence.

Drives the tracked launcher modules against a temporary database and workspace. launchctl,
sntp, the launcher and every network check are stubbed; nothing leaves tmp.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.platform import market_hours, operation
from app.platform.identity import Principal, Store
from app.platform.workspace import Workspace

RES = Path(__file__).resolve().parents[4] / "launcher/macos/VSignal.app/Contents/Resources"
BINDING, DEVICE = "0123456789abcdef0123456789abcdef", "vsignal-test-device-0123456789"
WEEK = "MON:3660-86340;TUE:3660-86340;WED:3660-86340;THU:3660-86340;FRI:3660-86340;"


def load(name):
    spec = importlib.util.spec_from_file_location(name, RES / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def c(deployment, monkeypatch, tmp_path):
    rs = load("readonly_session")
    mod = load("continuous")
    support, files = tmp_path / "support", tmp_path / "files"
    support.mkdir(), files.mkdir()
    for key, value in {
        "VSIGNAL_SUPPORT": support, "VSIGNAL_STATE_DIR": tmp_path, "VSIGNAL_MT5_FILES": files,
        "VSIGNAL_LAUNCH_AGENTS": tmp_path / "LaunchAgents", "VSIGNAL_MT5_DEMO_BINDING": BINDING,
        "VSIGNAL_MT5_DEMO_LOGIN": "1004819258", "VSIGNAL_LAUNCHER": "/launcher",
        "VSIGNAL_ENGINE_URL": "http://engine", "VSIGNAL_WEB_URL": "http://web",
    }.items():
        monkeypatch.setenv(key, str(value))
    for name in ("VSIGNAL_EXECUTION_AUTHORIZATION", "VSIGNAL_AGENT_DIR"):
        monkeypatch.delenv(name, raising=False)
    clock = {"now": datetime.now(UTC).replace(microsecond=0)}
    monkeypatch.setattr(rs, "now_utc", lambda: clock["now"])
    store = Store(tmp_path / "platform.db")
    user = store.create_user("owner@example.test", "correct-horse-battery", clock["now"])
    store.redeem_enrollment(store.create_enrollment(user, "mac", clock["now"]), DEVICE, clock["now"])
    (tmp_path / "agent-auth.json").write_text(json.dumps({"token": "t" * 40, "device": DEVICE}))
    ws = Workspace.of(Principal(user_id=user, kind="SESSION", email=""))
    ws.store().set_killed(True)
    ws.journal("M15"), ws.journal("H1")
    from test_readonly_session import TEMPLATE

    (support / "readonly-policy-template.json").write_text(json.dumps(TEMPLATE))
    (support / "readonly-policy-template.json").chmod(0o600)

    def book(**change):
        (files / "VSignalDemoState.json").write_text(json.dumps({
            "is_demo": True, "server": "Monex-Demo", "account_binding": BINDING,
            "login_masked": "****258", "positions_total": 0, "pending_orders_total": 0,
            "symbol_spec": {"symbol": "XAUUSD.m", "sessions": WEEK},
            "broker_utc_offset_seconds": 7200, "tick_at_utc": clock["now"].isoformat(), **change}))
        (files / "VSignalHub.json").write_text(json.dumps({
            "read_at_utc": clock["now"].isoformat(), "bound": True, "connected": True}))

    book()
    up = {"http://engine/health": True, "http://web": True}
    calls, agent = [], {"pid": 4242}

    def run(argv, **_kwargs):
        calls.append([str(a) for a in argv])
        if argv[:2] == ["launchctl", "bootstrap"]:
            rs.log_path().parent.mkdir(parents=True, exist_ok=True)
            with open(rs.log_path(), "a") as fh:
                fh.write('{"event": "OK"}\n')
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(rs, "run", run)
    monkeypatch.setattr(mod, "run", run)
    monkeypatch.setattr(rs, "ntp_offset", lambda: 0.02)
    monkeypatch.setattr(rs.time, "sleep", lambda _s: None)
    monkeypatch.setattr(mod, "alive", lambda url, want=b"": up.get(url, False))
    monkeypatch.setattr(mod, "agent_pid", lambda: agent["pid"])
    mod.t = dict(rs=rs, clock=clock, book=book, up=up, calls=calls, agent=agent, user=user,
                 ws=ws, store=store, root=tmp_path, support=support)
    yield mod
    for name in ("readonly_session", "continuous"):
        sys.modules.pop(name, None)


def grants(c):
    return sorted(p.name for p in c.t["ws"].root.glob("*approval*.json"))


def full_book(c):
    return c.t["ws"].read_only_full_book_approval()


def tick(c, minutes=1):
    c.t["clock"]["now"] += timedelta(minutes=minutes)
    c.t["book"]()
    c.watch()


def events(c):
    path = next((c.t["support"] / "readonly-evidence").iterdir())
    return [json.loads(line) for line in path.read_text().splitlines()]


@pytest.mark.parametrize("hours,most", [(0, 24), (25, 48), (24, 23), (24, 169)])
def test_the_owner_window_and_maximum_are_bounded(c, hours, most):
    with pytest.raises(c.Refused):
        c.start(hours, most, ("M15", "H1"))
    assert grants(c) == []


def test_a_window_beyond_the_owners_policy_is_refused(c):
    path = c.t["support"] / "readonly-policy-template.json"
    until = c.t["clock"]["now"] + timedelta(hours=3)
    path.write_text(json.dumps({**json.loads(path.read_text()),
                                "template_valid_until_utc": until.isoformat()}))
    with pytest.raises(c.Refused, match="shorter window"):
        c.start(4, 24, ("M15",))
    assert grants(c) == []


def test_twenty_four_hours_roll_the_eight_hour_approval_and_end_by_themselves(c):
    record = c.start(24, 24, ("M15", "H1"), soak=True)
    deadline = datetime.fromisoformat(record["deadline_utc"])
    assert full_book(c).valid_until_utc - full_book(c).valid_from_utc == timedelta(hours=8)
    for _ in range(int(23.9 * 4)):
        tick(c, 15)
        assert full_book(c).current(c.t["clock"]["now"])  # never a gap
        assert full_book(c).valid_until_utc <= deadline   # and never past the owner's end
    assert c.report()["state"] == "SOAK_RUNNING"
    tick(c, 15)
    assert grants(c) == [] and not c.t["rs"].session_path().exists()
    shown = operation.session(c.t["store"].settings(c.t["user"]))
    assert shown["ended_reason"] == "DEADLINE"
    assert c.report()["state"] == "SOAK_COMPLETED"
    assert [e["event"] for e in events(c)].count("OBSERVATION_APPROVAL_ROLLED") == 3
    tick(c)  # nothing reopens it
    assert grants(c) == []


def test_only_the_owner_extends_and_never_past_the_maximum(c):
    c.start(1, 3, ("M15",))
    first = c.current()["deadline_utc"]
    tick(c, 30)
    assert c.current()["deadline_utc"] == first  # supervision never extends
    c.renew(24)
    record = c.current()
    assert record["deadline_utc"] == record["max_until_utc"]
    assert json.loads((c.t["ws"].root / "approval-M15.json").read_text())[
        "valid_until_utc"].startswith(record["deadline_utc"][:16])
    with pytest.raises(c.Refused, match="maximum"):
        c.renew(24)
    c.t["clock"]["now"] += timedelta(hours=3)
    with pytest.raises(c.Refused, match="expired"):
        c.renew(1)


def test_a_dead_service_is_restarted_with_a_bounded_budget_and_backoff(c):
    c.start(24, 24, ("M15", "H1"))
    c.t["up"]["http://engine/health"] = False
    restarts = lambda: c.t["calls"].count(["/launcher", "recover"])  # noqa: E731
    tick(c)
    assert restarts() == 1
    c.watch()
    assert restarts() == 1  # the delay has not passed
    assert c.current()["recovery"]["state"] == "BACKOFF"
    for _ in range(600):
        if not c.current():
            break
        tick(c, 5)
    assert restarts() == c.RECOVERY_LIMIT  # then it fails closed
    assert grants(c) == []
    assert operation.session(c.t["store"].settings(c.t["user"]))["ended_reason"] == "RECOVERY_LIMIT"


def test_one_slow_answer_is_not_a_failure_but_two_are(c, monkeypatch):
    c.start(24, 24, ("M15",))
    monkeypatch.setattr(c, "service_running", lambda _name: True)
    c.t["up"]["http://web"] = False
    tick(c)
    assert c.current()["recovery"]["reason"] == "WEB_SLOW"
    tick(c)
    assert ["/launcher", "recover"] in c.t["calls"]


def test_recovery_is_shown_while_it_runs_and_after(c):
    c.start(24, 24, ("M15",))
    c.t["agent"]["pid"] = None
    tick(c)
    assert c.current()["recovery"]["reason"] == "HOST_DOWN"
    c.t["agent"]["pid"] = 7
    tick(c)
    assert c.current()["recovery"]["state"] == "RECOVERED"


def test_live_host_with_stale_hub_report_waits_for_safe_terminal_recovery(c):
    c.start(1, 1, ("M15", "H1"))
    c.t["clock"]["now"] += timedelta(minutes=1)
    c.t["book"]()  # a fresh book does not prove the EA hub is still publishing
    hub = c.t["root"] / "files/VSignalHub.json"
    hub.write_text(json.dumps({"read_at_utc": (c.t["clock"]["now"] - timedelta(minutes=1)).isoformat()}))
    c.watch()
    assert c.current()["recovery"] == {
        "state": "WAITING", "reason": "HUB_REPORT_STALE",
        "at_utc": c.t["clock"]["now"].isoformat()}
    assert not any(call[:2] == ["/launcher", "recover"] for call in c.t["calls"])


def test_a_stop_during_a_restart_leaves_nothing_observing(c, monkeypatch):
    c.start(24, 24, ("M15",))
    c.t["agent"]["pid"] = None
    stopped = []
    monkeypatch.setattr(c.t["rs"], "stop_agent", lambda: stopped.append(1))
    inner = c.run

    def run(argv, **kwargs):
        if argv[-1] == "recover":
            c.t["rs"].end("OWNER_ENDED")  # never blocked by the restart
        return inner(argv, **kwargs)

    monkeypatch.setattr(c, "run", run)
    tick(c)
    assert len(stopped) == 2 and grants(c) == []


def exhausted(c):
    (c.t["root"] / "agent-state.json").write_text(json.dumps({
        "heartbeat_expires_utc": (c.t["clock"]["now"] + timedelta(hours=9)).isoformat(),
        "timeframes": {"M15": {"reason": "BOUNDS_EXHAUSTED:MAX_MISSED_BARS"}}}))


def test_a_spent_bound_is_renewed_only_from_a_fresh_identical_flat_book(c):
    c.start(24, 24, ("M15", "H1"))
    path = c.t["ws"].root / "approval-M15.json"
    before = json.loads(path.read_text())["approval_id"]
    exhausted(c)
    for change in ({"tick_at_utc": (c.t["clock"]["now"] - timedelta(hours=1)).isoformat()},
                   {"account_binding": "f" * 32}, {"positions_total": 1},
                   {"broker_utc_offset_seconds": 10800}):
        c.t["book"](**change)
        c.watch()
        assert json.loads(path.read_text())["approval_id"] == before
        assert c.current()["recovery"]["state"] == "WAITING"
    c.t["book"]()
    c.watch()
    after = json.loads(path.read_text())
    assert after["approval_id"] != before
    assert after["valid_until_utc"].startswith(c.current()["deadline_utc"][:16])


@pytest.mark.parametrize("spoil,reason", [
    (lambda c: c.t["ws"].store().set_killed(False), "KILL_OR_MODE_CHANGED"),
    (lambda c: (c.t["ws"].root / "demo-execution-approval.json").write_text("{}"),
     "EXECUTION_GRANT_PRESENT:demo-execution-approval.json"),
    (lambda c: (c.t["ws"].root / "read-only-full-book-approval.json").unlink(), "GRANT_MISSING"),
    (lambda c: (c.t["root"] / "agent-state.json").write_text(json.dumps(
        {"supervision": {"halted": "CRASH_LOOP_HALTED:3"}})), "SCHEDULER_HALTED"),
])
def test_anything_unsafe_ends_the_session_and_starts_nothing(c, spoil, reason):
    c.start(24, 24, ("M15",))
    c.t["agent"]["pid"] = None
    spoil(c)
    tick(c)
    assert not c.t["rs"].session_path().exists() and c.t["ws"].store().killed()
    assert operation.session(c.t["store"].settings(c.t["user"]))["ended_reason"] == reason
    assert ["/launcher", "recover"] not in c.t["calls"]


def test_the_clock_and_policy_are_checked_again_before_each_roll(c, monkeypatch):
    c.start(24, 24, ("M15",))
    monkeypatch.setattr(c.t["rs"], "ntp_offset", lambda: (_ for _ in ()).throw(OSError()))
    for _ in range(31):
        tick(c, 15)
    until = full_book(c).valid_until_utc
    assert c.current() and until - c.t["clock"]["now"] < timedelta(hours=1)  # not rolled offline
    monkeypatch.setattr(c.t["rs"], "ntp_offset", lambda: 9.0)
    tick(c)
    assert operation.session(c.t["store"].settings(c.t["user"]))["ended_reason"] == "CLOCK_DRIFT"


def test_monitoring_needs_a_session_and_the_evidence_counts_open_candles_only(c):
    c.t["clock"]["now"] = datetime(2026, 11, 23, 10, 0, 30, tzinfo=UTC)  # a Monday
    c.t["book"]()
    with pytest.raises(c.Refused, match="no monitoring session"):
        c.monitor(True, ("M15",))
    c.start(24, 24, ("M15",))
    with pytest.raises(c.Refused, match="connect"):
        c.monitor(True, ("M15",))
    with sqlite3.connect(c.t["ws"].journal_path("M15")) as db:
        db.execute("INSERT OR REPLACE INTO exec_state VALUES ('connection', ?)",
                   (json.dumps({"kind": "MT5_LOCAL"}),))
    c.monitor(True, ("M15",))
    assert c.t["store"].settings(c.t["user"])["monitoring:M15"] == "ON"
    (c.t["ws"].root / "mt5-demo-state.json").write_text(json.dumps({
        "broker_utc_offset_seconds": 7200, "symbol_spec": {"sessions": WEEK}}))
    with sqlite3.connect(c.t["ws"].journal_path("M15")) as db:
        for bar, verdict in (("10:00", "BROKER_VERIFIED"), ("10:15", "BROKER_VERIFIED")):
            db.execute("INSERT INTO cycles (bar_open,recorded,verification,reason,direction,alert,"
                       "session) VALUES (?,?,?,'','NO_TRADE','NONE','LIVE')",
                       (f"2026-11-23T{bar}:00+00:00", f"2026-11-23T{bar}:00+00:00", verdict))
    c.t["clock"]["now"] = datetime(2026, 11, 23, 10, 50, tzinfo=UTC)
    frames = c.report()["timeframes"]
    assert frames["M15"]["expected"] == 3 and frames["M15"]["completed"] == 2
    assert frames["M15"]["missed"][0]["candle"].startswith("2026-11-23T10:30")
    assert frames["M15"]["duplicate_decisions"] == 0 and frames["H1"]["expected"] == 0
    c.t["clock"]["now"] = datetime(2026, 11, 24, 0, 0, tzinfo=UTC)
    # 22:00-23:00 UTC is the broker's published break: closes there are not expected.
    assert c.report()["timeframes"]["M15"]["expected"] == 55 - 5


def test_alerts_are_recorded_with_no_browser_and_no_host(c):
    c.start(24, 24, ("M15",))
    store, user = c.t["store"], c.t["user"]
    store.set_setting(user, "alert:MONITORING_STARTED", "ON")
    c.watch()
    store.set_setting(user, "monitoring:M15", "ON")
    c.watch()
    from app.platform.alerts import Outbox

    assert [row["kind"] for row in Outbox(store.open).list(user)] == ["MONITORING_STARTED"]


def test_the_supervisor_never_acts_beside_the_owner(c):
    c.start(24, 24, ("M15",))
    lock = c.t["root"] / "run/launcher.lock"
    lock.mkdir(parents=True)
    (lock / "pid").write_text(str(os.getpid()))
    c.t["agent"]["pid"] = None
    tick(c)
    assert ["/launcher", "recover"] not in c.t["calls"]


@pytest.mark.parametrize("moment,expected", [
    ("2026-11-23T12:00:00", True), ("2026-11-23T22:30:00", False), ("2026-11-23T23:02:00", True),
    ("2026-11-28T12:00:00", False), ("2026-11-22T23:05:00", True)])
def test_market_hours_are_the_brokers_own(moment, expected):
    at = datetime.fromisoformat(moment + "+00:00")
    assert market_hours.open_at(WEEK, 7200, at) is expected


@pytest.mark.parametrize("sessions,offset", [(None, 7200), ("", 7200), ("MON:9-3;", 7200),
                                             ("XXX:1-2;", 7200), (WEEK, None)])
def test_an_unknown_calendar_stays_unknown(sessions, offset):
    assert market_hours.open_at(sessions, offset, datetime.now(UTC)) is None


def test_every_operation_state_is_told_apart(c, monkeypatch):
    ws, user, store = c.t["ws"], c.t["user"], c.t["store"]
    now = datetime(2026, 11, 23, 12, 5, tzinfo=UTC)
    (ws.root / "mt5-demo-state.json").write_text(json.dumps({
        "broker_utc_offset_seconds": 7200, "symbol_spec": {"sessions": WEEK}}))
    agents = [{"agent_id": "a1", "state": "LIVE"}]

    def state(at=now, agents=agents, read=0, tick=0, approved=True, on=True, **extra):
        approval = type("A", (), {"current": lambda _s, _n: approved,
                                   "valid_from_utc": now - timedelta(hours=1),
                                   "valid_until_utc": now})()
        monkeypatch.setattr(Workspace, "read_only_full_book_approval", lambda _s: approval)
        settings = {"monitoring:M15": "ON" if on else "OFF", "host:report": json.dumps({
            "agent_id": "a1", "at": at.isoformat(),
            "read_at_utc": (at - timedelta(seconds=read)).isoformat(),
            "tick_at_utc": (at - timedelta(seconds=tick)).isoformat()}),
            "operation:session": json.dumps(extra)}
        return operation.view(ws, settings, agents, at)["state"]

    assert state() == "OBSERVING"
    assert state(approved=False, ended_reason="DEADLINE") == "AUTHORIZATION_EXPIRED"
    assert state(approved=False, ended_reason="OWNER_ENDED") == "NOT_AUTHORIZED"
    assert state(on=False) == "PAUSED"
    assert state(agents=[]) == "HOST_UNAVAILABLE"
    assert state(at=datetime(2026, 11, 28, 12, 5, tzinfo=UTC)) == "MARKET_CLOSED"
    assert state(read=90, tick=90) == "TERMINAL_DISCONNECTED"
    assert state(tick=90) == "DATA_STALE"
    assert state(observing_since_utc=(now - timedelta(hours=1)).isoformat()) == "CANDLE_MISSED"
    assert store and user


def test_active_demo_grant_replaces_ended_monitoring_summary(c, monkeypatch):
    from types import SimpleNamespace

    ws = c.t["ws"]
    now = datetime.now(UTC).replace(microsecond=0)
    stale = {"session_id": "old", "deadline_utc": (now - timedelta(days=1)).isoformat(),
             "ended_reason": "DEADLINE"}
    grant = SimpleNamespace(session_id="demo-current", valid_from_utc=now - timedelta(minutes=5),
                            valid_until_utc=now + timedelta(minutes=30))
    expired = SimpleNamespace(current=lambda at: False, valid_from_utc=now - timedelta(days=2),
                              valid_until_utc=now - timedelta(days=1))
    monkeypatch.setattr(Workspace, "read_only_full_book_approval", lambda _s: expired)
    monkeypatch.setattr(Workspace, "demo_session_grant", lambda _s: grant)
    result = operation.view(ws, {"operation:session": json.dumps(stale)}, [], now)["session"]
    assert result["session_id"] == "demo-current"
    assert result["kind"] == "DEMO_EXECUTION"
    assert result["deadline_utc"] == grant.valid_until_utc.isoformat()
    assert result["ended_reason"] is None


def test_active_read_only_grant_replaces_ended_summary(c, monkeypatch):
    from types import SimpleNamespace

    ws = c.t["ws"]
    now = datetime.now(UTC).replace(microsecond=0)
    grant = SimpleNamespace(current=lambda at: True, valid_from_utc=now - timedelta(minutes=5),
                            valid_until_utc=now + timedelta(minutes=30))
    monkeypatch.setattr(Workspace, "read_only_full_book_approval", lambda _s: grant)
    monkeypatch.setattr(Workspace, "demo_session_grant", lambda _s: None)
    result = operation.view(ws, {"operation:session": json.dumps({"ended_reason": "DEADLINE"})},
                            [], now)["session"]
    assert result["kind"] == "READ_ONLY_MONITORING"
    assert result["deadline_utc"] == grant.valid_until_utc.isoformat()
    assert result["ended_reason"] is None
