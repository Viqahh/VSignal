"""Phase 4B-2: native Demo execution session, offline end to end.

Owner policy -> native Start (launchd stubbed; cutoff confirmed before any grant)
-> scoped grants -> website arms inside the session -> canonical BUY -> risk engine
-> Demo adapter -> engine publication with session id -> host delivery -> mock
reconciliation -> Pause -> End. The static send capabilities are patched on only
inside these tests, standing in for a reviewed Demo-capable build; nothing here
reaches MetaTrader, a broker or the network.
"""

from __future__ import annotations

import importlib.util
import json
import os
import plistlib
import subprocess
import sys
import threading
import time
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from app.local_gold import completed_bar
from app.local_gold_exec import ExecSignal, reconcile, submit
from app.local_gold_mt5_exec import VSIGNAL_MAGIC, intent_comment
from app.platform import demo_bridge
from app.platform.demo_bridge import DemoCommands, Mt5DemoBroker
from app.platform.identity import Store
from app.platform.workspace import Workspace
from tests.local_gold.test_auto_exec import approval
from tests.platform.test_demo_bridge import BINDING, NOW, receipt
from tests.platform.test_demo_bridge import state as plain_state

from mt5 import demo_terminal

RESOURCES = (Path(__file__).resolve().parents[4]
             / "launcher/macos/VSignal.app/Contents/Resources")
REPO = str(Path(__file__).resolve().parents[4])
ENGINE = str(Path(__file__).resolve().parents[2])
LOGIN = "1004819123"  # masked ****123, as the fixture book reports


def state(now, **changes):
    """The fixture book as the one EA writes it, with a complete report."""
    book = plain_state(now, **changes)
    # The hub writes the book, so it can never say order_code; the trader worker reports apart.
    book["ea"] = {"order_code": False, "notify_code": False, "notify_enabled": False,
                  "terminal_push": False, "read_only": True, "algo_allowed": True}
    book["symbol_spec"] = {**book["symbol_spec"], "margin_per_lot": "2000",
                           "sessions": "MON:0-86400;"}
    book.setdefault("margin_mode", 2)
    return book


def one_ea(files, **changes):
    """What the one attached EA and, inside a session, its trader worker report."""
    facts = {"order_code": False, "notify_code": False, "notify_enabled": False,
             "terminal_push": True, "algo_allowed": True, "read_only": True}
    at = NOW().isoformat()
    (files / "VSignalHub.json").write_text(json.dumps({
        "ea": facts, "hub": 1, "account_binding": BINDING, "identity": True, "bound": True,
        "demo": True, "connected": True, "measured_offset": 7200, "workers": "m15,h1,",
        "read_at_utc": at, **changes}))
    (files / "VSignalTraderState.json").write_text(json.dumps({
        "ea": {**facts, "order_code": True, "read_only": False}, "account_binding": BINDING,
        "read_at_utc": at}))


def load(name: str):
    if str(RESOURCES) not in sys.path:
        sys.path.insert(0, str(RESOURCES))
    spec = importlib.util.spec_from_file_location(name, RESOURCES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def policy(user: str, device: str, **changes) -> demo_bridge.DemoExecutionPolicy:
    fields = dict(
        scope="DEMO_EXECUTION_POLICY", user_id=user, device_id=device, account_binding=BINDING,
        account_masked="****123", server="Monex-Demo", symbol="XAUUSD.m",
        broker_utc_offset_seconds=7200, review_id="owner-policy-review",
        valid_from_utc=NOW() - timedelta(days=1), valid_until_utc=NOW() + timedelta(days=7),
        timeframes=("M15", "H1"), max_lot=Decimal("0.10"), max_concurrent=2,
        max_deviation_points=20, max_spread=Decimal("0.30"), max_session_minutes=90,
        max_cash_loss_per_order=Decimal("100"), max_daily_loss=Decimal("200"),
        max_trades_per_day=10, max_exposure_lots=Decimal("0.20"),
    )
    return demo_bridge.DemoExecutionPolicy(**{**fields, **changes})


@pytest.fixture
def native(account, client, deployment, monkeypatch, tmp_path):
    """An enrolled host, a fresh flat Demo book, the owner's policy, and the launcher module."""
    from app.platform import config

    account.enroll_agent()
    account.heartbeat()
    monkeypatch.delenv(config.SYNTHETIC_ENV)
    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", True)  # reviewed build, test only
    store = Store(config.database())
    principal = store.session_principal(account.session, NOW())
    workspace = Workspace.of(principal)
    assert account.post("/exec/connect", {"kind": "MT5_LOCAL"}).status_code == 200
    files = tmp_path / "MQL5Files"
    files.mkdir()
    (files / "VSignalDemoState.json").write_text(json.dumps(state(NOW())))
    support = tmp_path / "support"
    support.mkdir()
    for key, value in {"VSIGNAL_SUPPORT": support, "VSIGNAL_STATE_DIR": tmp_path,
                       "VSIGNAL_LAUNCH_AGENTS": tmp_path / "LaunchAgents",
                       "VSIGNAL_MT5_FILES": files, "VSIGNAL_MT5_DEMO_BINDING": BINDING,
                       "VSIGNAL_MT5_DEMO_LOGIN": LOGIN}.items():
        monkeypatch.setenv(key, str(value))
    (tmp_path / "agent-auth.json").write_text(json.dumps({"token": "t" * 40,
                                                         "device": account.device}))
    owner = policy(principal.user_id, account.device)
    path = workspace.demo_execution_policy_path()
    path.write_text(owner.model_dump_json())
    path.chmod(0o600)

    ledger = workspace.store()
    ledger.save_settings(ledger.settings().model_copy(update={"auto_timeframes": ("M15", "H1")}))
    rs = load("readonly_session")
    cap = load("capability")
    workers = load("workers")
    ea = tmp_path / "shipped.ex5"
    ea.write_text("ea")
    monkeypatch.setattr(cap, "expert", lambda _name: ea)
    (files.parent / "Experts").mkdir(exist_ok=True)
    workers.configure(binding=BINDING, login=LOGIN, server="Monex-Demo", symbol="XAUUSD.m",
                      offset=7200, commission="0")
    one_ea(files)
    ds = load("demo_session")
    calls: list[list[str]] = []
    cutoff = {"ok": True}

    def run(argv, **_kwargs):
        calls.append(list(argv))
        if argv[:2] == ["launchctl", "bootstrap"]:
            assert not workspace.demo_session_grant_path().exists()  # cutoff before grants
            assert not workspace.demo_approval_path().exists()
            if cutoff["ok"]:
                # What launchd's RunAtLoad does: the copied watcher, in its own
                # process, with the plist's environment, appending to its log.
                with open(argv[3], "rb") as fh:
                    job = plistlib.load(fh)
                env = {**os.environ, **job["EnvironmentVariables"],
                       "PYTHONPATH": os.pathsep.join([ENGINE, REPO])}
                with open(job["StandardOutPath"], "a") as out:
                    subprocess.run(job["ProgramArguments"], env=env, stdout=out,
                                   stderr=subprocess.STDOUT, check=True, timeout=60)
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(rs, "run", run)
    monkeypatch.setattr(rs.time, "sleep", lambda _s: None)
    monkeypatch.setattr(rs, "ntp_offset", lambda: 0.02)
    # The owner's monitoring template (synthetic test values: bounds and proofs, no window).
    template = {k: v for k, v in json.loads(approval("M15").model_dump_json()).items()
                if k not in ("approval_id", "timeframe", "valid_from_utc", "valid_until_utc",
                             "host_clock_proof_id")}
    rs.template_path().write_text(json.dumps({**template, "max_host_clock_drift_seconds": "2",
                                              "max_host_observation_seconds": 120}))
    rs.template_path().chmod(0o600)
    return {"ds": ds, "rs": rs, "ws": workspace, "store": store, "user": principal.user_id,
            "files": files, "calls": calls, "cutoff": cutoff, "client": client,
            "account": account, "policy": owner}


def started(native, minutes: int = 30) -> dict:
    """Native Start, then the agent's next pass publishes the book under the new grant."""
    record = native["ds"].start(minutes)
    answer = native["client"].post("/api/platform/agent/demo/state", json=state(NOW()),
                                   headers=native["account"].agent_headers())
    assert answer.status_code == 200, answer.text
    return record


def commands_published(native) -> dict:
    account = native["account"]
    return native["client"].get("/api/platform/agent/demo/commands",
                                headers=account.agent_headers()).json()


def arm(native, **overrides):
    account = native["account"]
    assert account.post("/exec/kill", {"engaged": False}).status_code == 200
    settings = {**account.dashboard()["execution"]["settings"], "mode": "MT5_DEMO",
                "auto_execute": True, "auto_timeframes": ["M15"], "lot_mode": "MANUAL",
                "manual_lot": "0.02", "max_spread": "0.30", "max_exposure_lots": "0.20",
                **overrides}
    return account.post("/exec/settings", settings)


def signal(direction: str = "BUY", nonce: str = "canonical-nonce-1") -> ExecSignal:
    return ExecSignal(direction=direction, bar_open_utc=completed_bar(NOW(), "M15"),
                      entry=None, verification="VERIFIED", nonce=nonce)


def adapter(native) -> Mt5DemoBroker:
    ws = native["ws"]
    grant = ws.demo_session_grant()  # what pipeline.broker_for stamps at creation
    return Mt5DemoBroker(ws.demo_state_path(), DemoCommands(native["store"].open, native["user"]),
                         ws.demo_approval(), native["account"].device, NOW(),
                         session_id=grant.session_id if grant else None,
                         owner_daily_loss=ws.owner_daily_loss)


# --------------------------------------------------------------------------- #
# The journey
# --------------------------------------------------------------------------- #


def test_native_session_journey_arms_publishes_reconciles_pauses_and_ends(native, monkeypatch):
    ds, ws, account = native["ds"], native["ws"], native["account"]
    # Before Start: the website cannot arm Demo execution at all.
    assert arm(native).status_code == 403
    assert account.dashboard()["execution"]["session"]["state"] == "OFF"

    record = started(native)

    grant = ws.demo_session_grant()
    assert grant.session_id == record["session_id"] and grant.within(native["policy"])
    assert grant.valid_until_utc - grant.valid_from_utc == timedelta(minutes=30)
    for path in ds.grant_files(ws)[:6]:  # the approvals/ mirror is the agent's, not Start's
        assert path.exists() and oct(path.stat().st_mode & 0o777) == "0o600"
    # Start provided the separately authorized M15/H1 monitoring approvals for the window.
    assert {tf: p.approval_id for tf, p in ws.policies().items()} == {
        "M15": f"owner-session-{record['session_id']}-M15",
        "H1": f"owner-session-{record['session_id']}-H1"}
    assert all(p.valid_until_utc == grant.valid_until_utc for p in ws.policies().values())
    session = account.dashboard()["execution"]["session"]
    assert session["state"] == "READY" and session["session_id"] == grant.session_id
    assert session["readiness"] == {"engine": "READY", "host": "UNKNOWN", "ea": "UNKNOWN"}

    # The website arms only inside the session, and only within its bounds.
    wider = arm(native, manual_lot="0.50")
    assert wider.status_code == 403 and "manual_lot" in wider.text  # wider than the grant
    assert arm(native).status_code == 200
    assert account.dashboard()["execution"]["session"]["state"] == "ARMED"

    # Canonical BUY -> risk engine -> Demo adapter -> one durable command.
    settings = ws.store().settings()
    first = submit(store=ws.store(), broker=adapter(native), settings=settings, signal=signal(),
                   now=NOW(), origin="AUTO")
    assert first["status"] == "UNCERTAIN", first
    published = commands_published(native)
    assert published["state"] == "READY" and len(published["commands"]) == 1
    command = published["commands"][0]
    assert command["session_id"] == grant.session_id
    assert command["request"]["volume"] == "0.02"  # the persisted manual lot reached the adapter

    # Host: the static capability alone refuses; with the host's own grant it delivers.
    host_grant = demo_terminal.read_session_grant(ds.host_grant_path())
    with pytest.raises(PermissionError):
        demo_terminal.write_command(native["files"], command, binding=BINDING, login=LOGIN,
                                    grant=host_grant)
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)  # test only
    written = demo_terminal.write_command(native["files"], command, binding=BINDING,
                                          login=LOGIN, grant=host_grant)
    assert f"session_id={grant.session_id}" in written.read_text()
    bridge = demo_terminal.TerminalBridge(object(), native["files"], BINDING, LOGIN,
                                          session_path=ds.host_grant_path())
    bridge.sync_session()
    assert "entries=1" in (native["files"] / demo_terminal.SESSION_FILE).read_text()

    # Mock broker evidence reconciles the intent to OPEN; nothing else is resent.
    intent = first["intent_id"]
    position = {"ticket": "98765", "intent_comment": intent_comment(intent),
                "magic": VSIGNAL_MAGIC, "direction": "BUY", "lot": "0.02", "entry": "2700.20",
                "sl": "2696.20", "tp": "2706.20", "opened_utc": NOW().isoformat()}
    ws.demo_state_path().write_text(json.dumps(state(NOW(), positions_total=1,
                                                     positions=[position])))
    reconcile(store=ws.store(), broker=adapter(native), now=NOW())
    assert ws.store().orders(1)[0]["status"] == "OPEN"

    # Pause: no new entry is published; the EA's copy says so at once.
    ds.set_paused(True)
    assert account.dashboard()["execution"]["session"]["state"] == "PAUSED"
    assert ws.demo_session_grant().entries_paused is True
    assert commands_published(native)["commands"] == []
    bridge.sync_session()
    assert "entries=0" in (native["files"] / demo_terminal.SESSION_FILE).read_text()

    # End: every grant and the EA's session file go; the open position is kept.
    ended = ds.end("OWNER_ENDED")
    for path in ds.grant_files(ws):
        assert not path.exists()
    assert not (native["files"] / demo_terminal.SESSION_FILE).exists()
    assert ended["kill"] is True and ended["mode"] == "DISABLED"
    assert {"intent_id": intent, "status": "OPEN"} in ended["in_flight_or_open"]
    assert ws.store().orders(1)[0]["status"] == "OPEN"  # never closed or cleared
    refused = native["client"].get("/api/platform/agent/demo/commands",
                                   headers=account.agent_headers())
    assert refused.status_code == 403 or refused.json().get("commands") == []
    assert account.dashboard()["execution"]["session"]["state"] == "OFF"
    events = [json.loads(line)["event"] for line in ds.ledger_path().read_text().splitlines()]
    assert events == ["STARTED", "PAUSED", "ENDED"]


# --------------------------------------------------------------------------- #
# Refusals
# --------------------------------------------------------------------------- #


def test_start_refuses_missing_expired_and_wrong_account_or_host_policies(native, monkeypatch):
    ds, ws = native["ds"], native["ws"]
    path = ws.demo_execution_policy_path()

    def install(model):
        path.unlink(missing_ok=True)
        path.write_text(model.model_dump_json())
        path.chmod(0o600)

    path.unlink()
    with pytest.raises(ds.Refused, match="no owner Demo authorization exists"):
        ds.start(30)
    install(policy(native["user"], native["account"].device,
                   valid_from_utc=NOW() - timedelta(days=9),
                   valid_until_utc=NOW() - timedelta(days=2)))
    with pytest.raises(ds.Refused, match="expired"):
        ds.start(30)
    install(policy(native["user"], "device-someone-else-0123"))
    with pytest.raises(ds.Refused, match="another host"):
        ds.start(30)
    install(native["policy"])
    monkeypatch.setenv("VSIGNAL_MT5_DEMO_BINDING", "b" * 32)
    with pytest.raises(ds.Refused, match="another account"):
        ds.start(30)
    assert not ws.demo_session_grant_path().exists()


def test_unverified_cutoff_double_start_and_readonly_overlap_grant_nothing_extra(native):
    ds, rs, ws = native["ds"], native["rs"], native["ws"]
    native["cutoff"]["ok"] = False
    with pytest.raises(ds.Refused, match="nothing was granted"):
        ds.start(30)
    assert not any(path.exists() for path in ds.grant_files(ws))
    assert not ds.record_path().exists()

    native["cutoff"]["ok"] = True
    started(native)
    with pytest.raises(ds.Refused, match="already exists"):
        ds.start(30)
    # A read-only session cannot start beside execution grants either.
    template = rs.template_path()
    template.write_text("{}")
    template.chmod(0o600)
    with pytest.raises(rs.Refused):
        rs.start(30)
    with pytest.raises(ds.Refused, match="longer|1-90"):
        ds.start(91)


def test_a_tampered_or_foreign_grant_never_sends_and_the_cutoff_ends_it(native):
    ds, ws, account = native["ds"], native["ws"], native["account"]
    started(native)
    assert arm(native).status_code == 200
    submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
           signal=signal(), now=NOW(), origin="AUTO")
    grant = ws.demo_session_grant()
    wider = demo_bridge.DemoSessionGrant.model_validate(
        {**grant.model_dump(), "max_lot": Decimal("5")})
    path = ws.demo_session_grant_path()
    path.write_text(wider.model_dump_json())
    path.chmod(0o600)

    assert commands_published(native)["commands"] == []
    assert account.dashboard()["execution"]["session"]["state"] == "BLOCKED"
    ds.watch()  # the independent cutoff, no browser or website involved
    ended = json.loads(ds.ledger_path().read_text().splitlines()[-1])
    assert ended["event"] == "ENDED" and ended["reason"] == "SESSION_OUTSIDE_POLICY"
    assert not path.exists()


def test_the_cutoff_ends_at_its_deadline_without_engine_or_browser(native, monkeypatch):
    ds, ws, files = native["ds"], native["ws"], native["files"]
    started(native)
    ds.watch()
    assert ws.demo_session_grant_path().exists()
    hub = (files / "VSignalHub.json").read_bytes()
    book = (files / "VSignalDemoState.json").read_bytes()
    later = NOW() + timedelta(minutes=31)
    monkeypatch.setattr(native["rs"], "now_utc", lambda: later)
    ds.watch()
    ended = json.loads(ds.ledger_path().read_text().splitlines()[-1])
    assert ended["reason"] == "DEADLINE"
    assert not any(path.exists() for path in ds.grant_files(ws))
    assert (files / "VSignalHub.json").read_bytes() == hub
    assert (files / "VSignalDemoState.json").read_bytes() == book
    assert sys.modules["workers"].current() == {"m15", "h1"}
    assert sys.modules["workers"].report("hub", NOW())["connected"] is True


def test_a_grant_never_crosses_users_and_the_website_cannot_mint_one(native, client):
    from conftest import Account

    started(native)
    other = Account(client, "other-native@example.test")
    other.enroll_agent()
    assert other.dashboard()["execution"]["session"]["state"] == "OFF"
    other_settings = {**other.dashboard()["execution"]["settings"], "mode": "MT5_DEMO",
                      "auto_execute": True}
    assert other.post("/exec/settings", other_settings).status_code == 403
    # No route writes a grant: every platform route is a read, a setting or an agent report.
    from app.api.platform import router

    paths = {route.path for route in router.routes}
    assert not any("session" in p and "grant" in p for p in paths)
    assert not any(p.startswith("/demo-session") for p in paths)


def test_default_build_capabilities_stay_off():
    source = (Path(demo_bridge.__file__).read_text(), Path(demo_terminal.__file__).read_text())
    assert "\nDEMO_SEND_AUTHORIZED = False\n" in source[0]
    assert "\nHOST_DEMO_COMMAND_AUTHORIZED = False\n" in source[1]
    assert "\nHOST_MOBILE_SEND_AUTHORIZED = False\n" in source[1]


# --------------------------------------------------------------------------- #
# Gold Monitor settings: HTTP -> persisted -> risk engine -> Demo adapter
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(("overrides", "direction", "expected"), [
    ({"lot_mode": "MANUAL", "manual_lot": "0.03"}, "BUY", {"volume": "0.03"}),
    ({"lot_mode": "AUTO_COMPOUND"}, "BUY", {"volume": "0.10"}),  # 10000 / 100000
    ({"sl_distance": "3", "tp_distance": "6"}, "BUY", {"sl": "2697.20", "tp": "2706.20"}),
    ({"sl_distance": "3", "tp_distance": "6"}, "SELL", {"sl": "2703.00", "tp": "2694.00"}),
    ({"sl_distance": "3", "rr_ratio": "1"}, "BUY", {"sl": "2697.20", "tp": "2703.20"}),
    # The saved spread limit is the entry gate: the fixture quote spread is 0.20.
    ({"max_spread": "0.15"}, "BUY", None),
    ({"direction": "BUY_ONLY"}, "SELL", None),
    ({"direction": "SELL_ONLY"}, "BUY", None),
    # Adaptive MVP: presets, per-timeframe values and risk sizing reach the same command.
    ({"strategy_profile": "CONSERVATIVE"}, "BUY",
     {"sl": "2692.20", "tp": "2712.20", "volume": "0.03"}),
    ({"lot_mode": "RISK_PCT", "risk_per_trade_pct": "0.3"}, "BUY", {"volume": "0.07"}),
    ({"lot_mode": "RISK_PCT", "risk_per_trade_pct": "2"}, "BUY", {"volume": "0.10"}),
    ({"daily_limit_unit": "USD", "daily_loss_limit_usd": "3"}, "BUY", None),
])
def test_saved_settings_reach_the_demo_command(native, overrides, direction, expected):
    ws, account = native["ws"], native["account"]
    started(native)
    answer = arm(native, **overrides)
    assert answer.status_code == 200, answer.text
    saved = account.dashboard()["execution"]["settings"]
    assert all(str(saved[key]) == str(value) for key, value in overrides.items())

    result = submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
                    signal=signal(direction), now=NOW(), origin="AUTO")
    commands = commands_published(native)["commands"]
    if expected is None:
        assert result["status"] == "BLOCKED" and commands == []
        return
    assert result["status"] == "UNCERTAIN", result
    request = commands[0]["request"]
    for key, value in expected.items():
        assert Decimal(request[key]) == Decimal(value), (key, request[key])


def test_per_timeframe_values_reach_the_demo_command_and_stay_inside_the_envelope(native):
    ws = native["ws"]
    started(native)
    assert arm(native, lot_mode="MANUAL", m15={"manual_lot": "0.50"}).status_code == 403
    assert arm(native, lot_mode="MANUAL", m15={"manual_lot": "0.02", "sl_distance": "3"}
               ).status_code == 200
    submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
           signal=signal(), now=NOW(), origin="AUTO")
    request = commands_published(native)["commands"][0]["request"]
    assert Decimal(request["volume"]) == Decimal("0.02")
    assert Decimal(request["sl"]) == Decimal("2697.20")


def limits(native, frame="M15"):
    return native["account"].dashboard()["execution"]["limits"]["timeframes"][frame]


def test_shown_limits_are_the_strictest_of_the_form_and_the_owner_policy(native):
    ws = native["ws"]
    started(native)
    assert arm(native, lot_mode="MANUAL", manual_lot="0.02", max_trades_per_day=5,
               max_spread="0.50", max_exposure_lots="0.20",
               daily_loss_limit_pct="50").status_code == 200
    frame = limits(native)
    # Form: 50% of 10000. Owner policy: 200 a day, spread 0.30.
    assert Decimal(frame["daily_loss_limit"]) == 200
    assert Decimal(frame["daily_risk_remaining"]) == 200
    assert frame["max_spread"] == "0.30"
    assert {"daily_risk_remaining", "max_spread"} <= set(frame["owner_policy_binds"])
    assert frame["trades_remaining"] == 5 and "trades_remaining" not in frame["owner_policy_binds"]
    assert not any("policy" in block["gate"] for block in frame["blocks"])

    submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
           signal=signal(), now=NOW(), origin="AUTO")
    after = limits(native)
    assert Decimal(after["daily_risk_remaining"]) < 200
    assert after["trades_remaining"] == 4
    assert Decimal(after["exposure_lots_remaining"]) == Decimal("0.18")


def test_a_lot_beyond_the_owner_cash_limit_is_shown_before_it_is_refused(native):
    started(native)
    # 0.10 lot at a 12 stop plans more than the owner's 100 USD an order.
    assert arm(native, lot_mode="MANUAL", manual_lot="0.10", sl_distance="12",
               tp_distance="24").status_code == 200
    frame = limits(native)
    assert "Owner policy MAX_CASH_LOSS_PER_ORDER" in {b["gate"] for b in frame["blocks"]}
    assert frame["sides"]["BUY"]["blocked"]
    submit(store=native["ws"].store(), broker=adapter(native),
           settings=native["ws"].store().settings(), signal=signal(), now=NOW(), origin="AUTO")
    assert commands_published(native)["commands"] == []


def stopped(ws, net, lot="0.02"):
    from app.local_gold_exec import trading_day
    with ws.store()._connect() as db:
        db.execute("INSERT INTO exec_orders (intent_id,created,trade_day,account_mode,direction,"
                   "lot,entry,sl,tp,status,signal_bar,signal_nonce,closed,exit_reason,net)"
                   " VALUES ('stopped',?,?,'MT5_DEMO','BUY',?,'2700','2696','2706','CLOSED',"
                   "'2020-01-01T00:00:00+00:00','old',?,'SL',?)",
                   (NOW().isoformat(), trading_day(NOW()).isoformat(), lot, NOW().isoformat(),
                    net))


def reentry(native, **overrides):
    started(native)
    assert arm(native, reentry_mode="RISK_LIMITED", lot_mode="MANUAL", manual_lot="0.02",
               max_trades_per_day=5, **overrides).status_code == 200
    return native["ws"], native["ws"].store().settings()


@pytest.mark.parametrize(("form", "net", "allowed"), [
    # Owner limit 200 -> ceiling 100; the 4-dollar stop at 0.02 lot plans under 10.
    ("1000", "-85", True), ("1000", "-95", False),   # the owner is stricter
    ("100", "-35", True), ("100", "-45", False),     # the form is stricter
])
def test_the_reentry_ceiling_is_half_the_strictest_daily_limit(native, form, net, allowed):
    ws, saved = reentry(native, daily_limit_unit="USD", daily_loss_limit_usd=form)
    from app.local_gold_exec import plan_entry
    broker = adapter(native)
    plan = plan_entry(store=ws.store(), broker=broker, settings=saved, signal=signal(), now=NOW(),
                      positions=())  # planned before the stop is settled
    assert plan.allowed, plan.refusals
    stopped(ws, net)
    intent, reason = ws.store().reserve_intent(
        signal=signal(), plan=plan, now=NOW(), account_mode="MT5_DEMO", spec=broker.spec(),
        risk_budget=plan.risk_budget, settings=saved, owner_daily_loss=broker.owner_daily_loss)
    assert (intent is not None) is allowed, reason
    if not allowed:
        assert "strictest applicable" in reason
        preview = plan_entry(store=ws.store(), broker=broker, settings=saved, signal=signal(),
                             now=NOW(), positions=())
        assert any("strictest applicable" in item for item in preview.refusals)


@pytest.mark.parametrize("change", ["tightened", "removed", "expired"])
def test_the_owner_limit_is_read_again_inside_the_lock(native, change):
    ws, saved = reentry(native, daily_limit_unit="USD", daily_loss_limit_usd="1000")
    stopped(ws, "-20")
    broker = adapter(native)
    from app.local_gold_exec import plan_entry
    plan = plan_entry(store=ws.store(), broker=broker, settings=saved, signal=signal(), now=NOW(),
                      positions=())
    assert plan.allowed, plan.refusals
    path, policy_now = ws.demo_execution_policy_path(), ws.demo_execution_policy()
    if change == "removed":
        path.unlink()
    else:
        update = ({"max_daily_loss": Decimal("30")} if change == "tightened" else
                  {"valid_until_utc": NOW() - timedelta(seconds=1)})
        path.write_text(policy_now.model_copy(update=update).model_dump_json())
        path.chmod(0o600)
    intent, reason = ws.store().reserve_intent(
        signal=signal(), plan=plan, now=NOW(), account_mode="MT5_DEMO", spec=broker.spec(),
        risk_budget=plan.risk_budget, settings=saved, owner_daily_loss=broker.owner_daily_loss)
    assert intent is None and "Risk-limited re-entry" in reason


def test_the_real_adapter_carries_the_owner_limit(native):
    from app.platform import pipeline
    ws, _ = reentry(native)
    broker = pipeline.broker_for(ws, ws.store(), ws.ledger_journal(), native["store"])
    assert broker.owner_daily_loss() == Decimal("200")


def test_a_paused_session_is_an_actionable_block_reason(native):
    started(native)
    assert arm(native).status_code == 200
    native["ds"].set_paused(True)
    block = next(b for b in limits(native)["blocks"] if b["gate"] == "Demo session")
    assert "PAUSED" in block["detail"] and "VSignal.app" in block["detail"]


def test_the_owner_daily_entry_limit_counts_the_claimed_entry_itself(native):
    """A policy of one entry publishes one command, not two."""
    ws = native["ws"]
    started(native)
    assert arm(native, max_trades_per_day=5).status_code == 200
    path = ws.demo_execution_policy_path()
    wide = ws.demo_execution_policy()
    path.write_text(wide.model_copy(update={"max_trades_per_day": 1}).model_dump_json())
    path.chmod(0o600)
    submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
           signal=signal(), now=NOW(), origin="AUTO")
    assert len(commands_published(native)["commands"]) == 1
    with ws.store()._connect() as db:  # an earlier entry of the day, already closed
        db.execute("INSERT INTO exec_orders (intent_id,created,trade_day,account_mode,direction,"
                   "lot,status,net) SELECT 'earlier',created,trade_day,account_mode,'BUY','0.01',"
                   "'CLOSED','1' FROM exec_orders LIMIT 1")
    assert commands_published(native)["commands"] == []


def test_concurrency_and_timeframe_limits_hold_inside_the_session(native):
    ws = native["ws"]
    started(native)
    assert arm(native, max_concurrent=3).status_code == 422  # model ceiling is 2
    assert arm(native, auto_timeframes=["M15", "H1"], max_concurrent=1).status_code == 200
    first = submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
                   signal=signal(), now=NOW(), origin="AUTO")
    assert first["status"] == "UNCERTAIN"
    second = submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
                    signal=signal(nonce="canonical-nonce-2"), now=NOW(), origin="AUTO")
    assert second["status"] in ("BLOCKED", "DUPLICATE")  # one open intent occupies the slot
    assert len(commands_published(native)["commands"]) == 1


# --------------------------------------------------------------------------- #
# PR #92 review: startup, real pipeline, revocation, envelope
# --------------------------------------------------------------------------- #


def test_a_start_that_never_completes_is_ended_by_the_real_watcher(native):
    ds, rs, ws = native["ds"], native["rs"], native["ws"]
    record = {"scope": "DEMO_EXECUTION", "phase": "STARTING", "session_id": "x",
              "user_id": native["user"], "device_id": native["account"].device,
              "started_utc": (NOW() - timedelta(minutes=3)).isoformat(),
              "valid_from_utc": NOW().isoformat(),
              "deadline_utc": (NOW() + timedelta(minutes=30)).isoformat()}
    rs.write_private(ds.record_path(), json.dumps(record))
    ds.watch()
    ended = json.loads(ds.ledger_path().read_text().splitlines()[-1])
    assert ended["reason"] == "STARTUP_TIMEOUT"
    assert not ds.record_path().exists() and not any(p.exists() for p in ds.grant_files(ws))


def test_a_partial_grant_failure_rolls_everything_back(native, monkeypatch):
    ds, rs, ws = native["ds"], native["rs"], native["ws"]
    real = rs.write_private

    def failing(path, text, **kwargs):
        if Path(path).name == "demo-execution-session.json" and "workspaces" in str(path):
            raise OSError("disk full")
        return real(path, text, **kwargs)

    monkeypatch.setattr(rs, "write_private", failing)
    with pytest.raises(ds.Refused, match="rolled back"):
        ds.start(30)
    assert not any(p.exists() for p in ds.grant_files(ws))
    assert not ds.record_path().exists() and not ds.plist_path().exists()
    ended = json.loads(ds.ledger_path().read_text().splitlines()[-1])
    assert ended["reason"] == "STARTUP_FAILED"


def test_a_cutoff_that_ends_the_session_before_grants_wins(native, monkeypatch):
    ds, rs, ws = native["ds"], native["rs"], native["ws"]
    real_run = rs.run

    def run(argv, **kwargs):
        answer = real_run(argv, **kwargs)
        if argv[:2] == ["launchctl", "bootstrap"]:
            ds.end("CONCURRENT_CUTOFF")  # e.g. the owner's End racing the start
        return answer

    monkeypatch.setattr(rs, "run", run)
    with pytest.raises(ds.Refused, match="ended before its grants"):
        ds.start(30)
    assert not any(p.exists() for p in ds.grant_files(ws))


def test_scheduler_cycle_to_risk_engine_to_demo_adapter(native, monkeypatch):
    """A decided completed candle, as a scheduler cycle leaves it, through the
    platform's real post-cycle execution pass, using the monitoring approvals
    the native Start installed."""
    from app.local_gold import completed_bar as bar_of
    from app.platform import alerts as alerting
    from app.platform import pipeline
    from tests.local_gold import test_auto_exec

    ws = native["ws"]
    monkeypatch.setenv(pipeline.MARKET_DATA_ENV, pipeline.BROKER)
    started(native)
    assert arm(native).status_code == 200
    now = NOW()
    monkeypatch.setattr(test_auto_exec, "NOW", now)
    policies = ws.policies()
    assert policies["M15"] is not None  # without Start's approvals nothing could execute
    journals = ws.journals()
    # Captured at the test clock, so the quote is current at any point in the bar.
    assert journals["M15"].ingest(test_auto_exec.evidence("M15", bar_of(now, "M15"), at=now))
    test_auto_exec.record(journals["M15"], bar=bar_of(now, "M15"), direction="BUY",
                          verification="BROKER_VERIFIED", policy=policies["M15"])
    view = journals["M15"].last_view()  # what a broker-first cycle stores with its verdict
    journals["M15"].save_view({**view, "market_data_provenance": "MT5_BROKER"})

    def execute():
        return pipeline._execute(
            platform=native["store"], workspace=ws, journal=journals["M15"],
            policy=policies["M15"], outbox=alerting.Outbox(native["store"].open), settings={},
            user_id=native["user"], now=now, recorded=[],
        )

    # The hub's book alone never executes, and the candle is not spent on it.
    assert execute()["state"] == "TRADER_NOT_READY"
    assert ws.store().orders(10) == []
    posted = []
    backend = type("B", (), {"demo_state": lambda _s, raw: posted.append(json.loads(raw))})()
    bridge = demo_terminal.TerminalBridge(backend, native["files"], BINDING, LOGIN,
                                          session_path=native["ds"].host_grant_path())
    one_ea(native["files"])
    (native["files"] / "VSignalDemoState.json").write_text(json.dumps(state(now)))
    begun = time.monotonic()
    bridge.refresh_state()
    assert time.monotonic() - begun < 1  # nothing is waited for
    assert posted[0]["ea"]["order_code"] is False and posted[0]["trader"]["order_code"] is True
    ws.write_demo_state(demo_bridge.DemoState.model_validate(posted[0]).model_dump(mode="json"))
    outcome = execute()

    frame = outcome["timeframes"]["M15"]
    assert frame["state"] == "ATTEMPTED", outcome
    published = commands_published(native)["commands"]
    assert len(published) == 1 and published[0]["session_id"] == ws.demo_session_grant().session_id
    assert published[0]["request"]["type"] == "ORDER_TYPE_BUY"

    # NO_TRADE never produces an order: a decided NO_TRADE on H1 adds nothing.
    test_auto_exec.record(journals["H1"], bar=bar_of(now, "H1"), direction="NO_TRADE",
                          verification="BROKER_VERIFIED", policy=policies["H1"])
    assert len(commands_published(native)["commands"]) == 1


def test_a_stale_host_read_never_leaves_ea_authority_after_end_or_pause(native, monkeypatch):
    ds, files = native["ds"], native["files"]
    started(native)
    bridge = demo_terminal.TerminalBridge(object(), files, BINDING, LOGIN,
                                          session_path=ds.host_grant_path())
    stale = demo_terminal.read_session_grant(ds.host_grant_path())
    reads = iter([stale])
    real_read = demo_terminal.read_session_grant

    def first_stale_then_real(path):
        return next(reads, None) or real_read(path)

    # End lands between the host's read and its write.
    monkeypatch.setattr(demo_terminal, "read_session_grant", first_stale_then_real)
    ds.end("OWNER_ENDED")
    assert bridge.sync_session() is None
    assert not (files / demo_terminal.SESSION_FILE).exists()

    # Pause lands between the read and the write: the stale entries=1 is withdrawn.
    monkeypatch.setattr(demo_terminal, "read_session_grant", real_read)
    started(native)
    stale = real_read(ds.host_grant_path())
    reads = iter([stale])
    monkeypatch.setattr(demo_terminal, "read_session_grant", first_stale_then_real)
    ds.set_paused(True)
    assert bridge.sync_session() is None
    assert not (files / demo_terminal.SESSION_FILE).exists()
    monkeypatch.setattr(demo_terminal, "read_session_grant", real_read)
    bridge.sync_session()
    assert "entries=0" in (files / demo_terminal.SESSION_FILE).read_text()


def test_end_keeps_uncertain_intents_and_claimed_commands(native):
    ds, ws, files = native["ds"], native["ws"], native["files"]
    started(native)
    assert arm(native).status_code == 200
    queued = submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
                    signal=signal(), now=NOW(), origin="AUTO")
    assert queued["status"] == "UNCERTAIN"
    claimed_id, unclaimed_id = "c" * 64, "d" * 64
    (files / f"VSignalDemoClaim_{claimed_id}.txt").write_text("claimed")
    command = files / demo_terminal.COMMAND_FILE
    command.write_text(f"command_id={claimed_id}\r\n")

    ended = ds.end("OWNER_ENDED")

    assert {"intent_id": queued["intent_id"], "status": "UNCERTAIN"} in ended["in_flight_or_open"]
    assert ws.store().orders(1)[0]["status"] == "UNCERTAIN"  # never cleared to free risk
    bridge = demo_terminal.TerminalBridge(object(), files, BINDING, LOGIN,
                                          session_path=ds.host_grant_path())
    bridge._drop_unclaimed(command)
    assert command.exists()  # a claimed command stays for reconciliation
    command.write_text(f"command_id={unclaimed_id}\r\n")
    bridge._drop_unclaimed(command)
    assert not command.exists()  # an unclaimed one is withdrawn


@pytest.mark.parametrize("limits", [
    {"max_cash_loss_per_order": Decimal("1")},
    {"max_daily_loss": Decimal("1")},
])
def test_the_owner_cash_envelope_holds_whatever_the_settings_say(native, limits):
    ws = native["ws"]
    path = ws.demo_execution_policy_path()
    path.unlink()
    path.write_text(policy(native["user"], native["account"].device, **limits).model_dump_json())
    path.chmod(0o600)
    started(native)
    assert arm(native).status_code == 200  # cash limits are not website settings
    queued = submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
                    signal=signal(), now=NOW(), origin="AUTO")
    assert queued["status"] == "UNCERTAIN"
    assert commands_published(native)["commands"] == []  # withheld at publication


def test_settings_beyond_the_envelope_cannot_be_armed(native):
    started(native)
    refused = arm(native, max_exposure_lots="0.50")
    assert refused.status_code == 403 and "max_exposure_lots" in refused.text
    refused = arm(native, max_trades_per_day=20)
    assert refused.status_code == 403 and "max_trades_per_day" in refused.text


# --------------------------------------------------------------------------- #
# PR #92 final lifecycle corrections
# --------------------------------------------------------------------------- #


def queue_entry(native, nonce: str = "canonical-nonce-1") -> dict:
    ws = native["ws"]
    queued = submit(store=ws.store(), broker=adapter(native), settings=ws.store().settings(),
                    signal=signal(nonce=nonce), now=NOW(), origin="AUTO")
    assert queued["status"] == "UNCERTAIN", queued
    return queued


def test_a_command_stays_bound_to_the_session_that_created_it(native):
    ds, ws = native["ds"], native["ws"]
    first = started(native)
    assert arm(native).status_code == 200
    queued = queue_entry(native)
    commands = DemoCommands(native["store"].open, native["user"])
    row = commands.for_intent(queued["intent_id"])
    assert row["session_id"] == first["session_id"]  # stamped at creation
    assert commands_published(native)["commands"][0]["session_id"] == first["session_id"]

    ds.end("OWNER_ENDED")
    with pytest.raises(ds.Refused, match="UNRESOLVED_ORDER"):
        ds.start(30)  # an unknown outcome is settled before anything else may be sent
    ws.store().mark(queued["intent_id"], status="NOT_PLACED")
    second = started(native)
    assert arm(native).status_code == 200
    assert second["session_id"] != first["session_id"]
    # The old command is never relabelled or delivered under the new session.
    assert commands_published(native)["commands"] == []
    assert commands.for_intent(queued["intent_id"])["session_id"] == first["session_id"]
    # A command created without a session is never published as an ordinary one.
    unbound = Mt5DemoBroker(ws.demo_state_path(), commands, ws.demo_approval(),
                            native["account"].device, NOW())
    submit(store=ws.store(), broker=unbound, settings=ws.store().settings(),
           signal=signal("SELL", nonce="canonical-nonce-2"), now=NOW(), origin="AUTO")
    assert commands_published(native)["commands"] == []
    # The host refuses a row from another session even if one were offered to it.
    host = demo_terminal.read_session_grant(ds.host_grant_path())
    stale = {**row, "session_id": first["session_id"]}
    assert not demo_terminal.session_permits(host, stale, BINDING, NOW())


def test_after_end_the_host_reconciles_read_only_and_never_regains_send(native):
    ds, ws, client = native["ds"], native["ws"], native["client"]
    headers = native["account"].agent_headers()
    # A session that created no command leaves nothing to reconcile: refused.
    started(native)
    ds.end("OWNER_ENDED")
    nothing = client.post("/api/platform/agent/demo/state", headers=headers, json=state(NOW()))
    assert nothing.status_code == 403

    started(native)
    assert arm(native).status_code == 200
    queued = queue_entry(native)
    command_id = commands_published(native)["commands"][0]["command_id"]

    ds.end("OWNER_ENDED")  # the EA had already claimed it: its broker call is in flight
    assert not ws.demo_approval_path().exists()

    # The receipt for that earlier session command is still accepted ...
    answer = client.post("/api/platform/agent/demo/receipt", headers=headers,
                         json=receipt(command_id, 10009, NOW(), order_ticket="555",
                                      deal_ticket="556", position_id="98765"))
    assert answer.status_code == 200 and answer.json()["state"] == "RECORDED_UNRECONCILED"
    # ... a receipt for a command no session created is not.
    stranger = client.post("/api/platform/agent/demo/receipt", headers=headers,
                           json=receipt("e" * 64, 10009, NOW()))
    assert stranger.status_code in (403, 422)
    assert ws.store().orders(1)[0]["status"] == "UNCERTAIN"  # not discarded

    # The book is reconciled read-only: the uncertain intent becomes OPEN.
    position = {"ticket": "98765", "intent_comment": intent_comment(queued["intent_id"]),
                "magic": VSIGNAL_MAGIC, "direction": "BUY", "lot": "0.02", "entry": "2700.20",
                "sl": "2696.20", "tp": "2706.20", "opened_utc": NOW().isoformat()}
    book = client.post("/api/platform/agent/demo/state", headers=headers,
                       json=state(NOW(), positions_total=1, positions=[position]))
    assert book.status_code == 200 and book.json()["state"] == "RECONCILED_AFTER_REVOCATION"
    assert ws.store().orders(1)[0]["status"] == "OPEN"

    # Send authority is not restored by any of it.
    assert not ws.demo_approval_path().exists() and ws.demo_session_grant() is None
    assert ws.store().killed() and ws.store().settings().mode == "DISABLED"
    refused = client.get("/api/platform/agent/demo/commands", headers=headers)
    assert refused.status_code == 403
    assert arm(native).status_code == 403
    # While the position is open, the book keeps being reconciled read-only.
    again = client.post("/api/platform/agent/demo/state", headers=headers,
                        json=state(NOW(), positions_total=1, positions=[position]))
    assert again.status_code == 200, again.text
    assert again.json()["state"] == "RECONCILED_AFTER_REVOCATION"
    assert ws.store().settings().mode == "DISABLED" and not ws.demo_approval_path().exists()


def test_revocation_and_the_host_never_interleave(native, monkeypatch):
    """Real threads: a Pause or End that starts while the host is between reading
    its grant and writing the EA's file waits for the host, then wins; while a
    revocation holds the lock the host writes nothing."""
    ds, files = native["ds"], native["files"]
    started(native)
    bridge = demo_terminal.TerminalBridge(object(), files, BINDING, LOGIN,
                                          session_path=ds.host_grant_path())
    session_file = files / demo_terminal.SESSION_FILE
    real_read = demo_terminal.read_session_grant
    events: list[str] = []

    def race(action):
        worker: dict = {}

        def read_then_race(path):
            grant = real_read(path)
            if "thread" not in worker:  # the revocation starts mid-pass
                worker["thread"] = threading.Thread(target=lambda: (action(),
                                                                    events.append("revoked")))
                worker["thread"].start()
                time.sleep(0.3)
                worker["blocked"] = worker["thread"].is_alive()
            events.append("host-read")
            return grant

        monkeypatch.setattr(demo_terminal, "read_session_grant", read_then_race)
        bridge.sync_session()
        events.append("host-done")
        worker["thread"].join(10)
        monkeypatch.setattr(demo_terminal, "read_session_grant", real_read)
        return worker["blocked"]

    # Pause mid-pass: it waits for the host's write, then sets entries=0.
    assert race(lambda: ds.set_paused(True)) is True
    assert events.index("revoked") > events.index("host-done")
    assert "entries=0" in session_file.read_text()
    events.clear()

    # End mid-pass: it waits, then removes the file the host just wrote.
    assert race(lambda: ds.end("OWNER_ENDED")) is True
    assert events.index("revoked") > events.index("host-done")
    assert not session_file.exists()

    # A revocation holding the lock: the host's pass writes nothing at all.
    started(native)
    session_file.unlink(missing_ok=True)
    with ds.session_lock():
        assert bridge.sync_session() is None
        assert not session_file.exists()
    assert bridge.sync_session() is not None and "entries=1" in session_file.read_text()


def test_end_does_not_recall_a_claimed_broker_call(native, monkeypatch):
    """An in-flight call (claimed before End) is reconciled; an unclaimed command is withdrawn."""
    ds, files = native["ds"], native["files"]
    started(native)
    assert arm(native).status_code == 200
    queue_entry(native)
    command = commands_published(native)["commands"][0]
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)  # test only
    written = demo_terminal.write_command(
        files, command, binding=BINDING, login=LOGIN,
        grant=demo_terminal.read_session_grant(ds.host_grant_path()))
    claim = files / f"VSignalDemoClaim_{command['command_id']}.txt"
    claim.write_text("claimed")  # the EA passed SessionAllows and claimed: OrderSend runs
    ds.end("OWNER_ENDED")
    bridge = demo_terminal.TerminalBridge(object(), files, BINDING, LOGIN,
                                          session_path=ds.host_grant_path())
    assert bridge.sync_session() is None
    bridge._drop_unclaimed(written)
    assert written.exists() and claim.exists()  # kept: its receipt will be reconciled
    claim.unlink()
    bridge._drop_unclaimed(written)
    assert not written.exists()  # not yet claimed: withdrawn, never sent


def test_envelope_counts_fees_slippage_and_the_actual_broker_book():
    from app.local_gold_broker import BrokerPosition, SymbolSpec

    user, device = "a" * 32, "device-000000"
    owner = policy(user, device, max_cash_loss_per_order=Decimal("5.10"),
                   max_daily_loss=Decimal("8.50"), max_exposure_lots=Decimal("0.10"))
    grant = demo_bridge.DemoSessionGrant(
        scope="DEMO_EXECUTION_SESSION", session_id="20261124T000000Z-0a1b2c3d",
        policy_review_id=owner.review_id, user_id=user, device_id=device,
        account_binding=BINDING, server="Monex-Demo", symbol="XAUUSD.m",
        valid_from_utc=NOW(), valid_until_utc=NOW() + timedelta(minutes=30),
        timeframes=("M15",), max_lot=Decimal("0.10"), max_concurrent=1)
    spec = SymbolSpec(symbol="XAUUSD.m", volume_min=Decimal("0.01"), volume_step=Decimal("0.01"),
                      volume_max=Decimal("10"), contract_size=Decimal("100"), digits=2,
                      commission_per_lot=Decimal("7"), trade_allowed=True)
    point = Decimal("0.01")
    order = {"intent_id": "i", "status": "RESERVED", "lot": "0.02",
             "planned_entry": "2700", "sl": "2696"}
    request = {"max_cash_loss": "5", "volume": "0.02"}

    def refusal(request=request, orders=(order,), positions=(), realized=Decimal(0), **kw):
        return demo_bridge.envelope_refusal(kw.get("policy", owner), grant, request,
                                            list(orders), 1, realized, spec, point,
                                            tuple(positions))

    # Per order: 5.00 planned + 0.14 commission > 5.10 (5.00 alone would fit).
    assert refusal() == "MAX_CASH_LOSS_PER_ORDER"
    request = {"max_cash_loss": "4", "volume": "0.02"}
    # Daily: stop 4.00 + slippage 2x20 points (0.40) on 0.02 lot x 100 = 8.80, plus
    # commission 0.14 = 8.94 > 8.50, although the bare stop risk (8.00) would fit.
    assert refusal(request) == "MAX_DAILY_LOSS"
    roomy = policy(user, device, max_daily_loss=Decimal("9"), max_exposure_lots=Decimal("0.10"))
    assert refusal(request, policy=roomy) == ""
    # The actual broker book counts, VSignal's or not: a manual 0.10 lot position.
    manual = BrokerPosition(ticket="1", intent_id="", direction="SELL", lot=Decimal("0.10"),
                            entry=Decimal("2701"), sl=Decimal("2705"), tp=Decimal("2690"),
                            opened_utc=NOW())
    wide = owner.model_copy(update={"max_daily_loss": Decimal("1000")})
    assert refusal(request, positions=(manual,), policy=wide) == "MAX_CONCURRENT"
    roomy_grant = grant.model_copy(update={"max_concurrent": 2})
    assert demo_bridge.envelope_refusal(wide, roomy_grant, request, [order], 1, Decimal(0),
                                        spec, point, (manual,)) == "MAX_EXPOSURE_LOTS"
    # A broker position with no stop has no bound: fails closed.
    naked = BrokerPosition(ticket="2", intent_id="", direction="BUY", lot=Decimal("0.01"),
                           entry=Decimal("2700"), sl=Decimal("0"), tp=Decimal("0"),
                           opened_utc=NOW())
    wider = wide.model_copy(update={"max_exposure_lots": Decimal("1")})
    assert demo_bridge.envelope_refusal(wider, roomy_grant, request, [order], 1, Decimal(0),
                                        spec, point, (naked,)) == "UNPRICED_OPEN_RISK"
    # An OPEN ledger intent the book already shows is counted once, from the book.
    shown = BrokerPosition(ticket="3", intent_id="i", direction="BUY", lot=Decimal("0.02"),
                           entry=Decimal("2700"), sl=Decimal("2696"), tp=Decimal("2710"),
                           opened_utc=NOW())
    opened = {**order, "status": "OPEN"}
    assert demo_bridge.envelope_refusal(roomy, grant, request, [opened], 1, Decimal(0),
                                        spec, point, (shown,)) == ""


def test_cold_start_verifier_accepts_only_a_current_owner_only_policy(native, tmp_path):
    """The Demo-capable launcher start checks the owner's policy with the runtime's model."""
    root = native["ws"].root.parent
    script = [sys.executable, str(RESOURCES / "verify_demo_authorization.py"), "--policy",
              str(root), BINDING]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([ENGINE, REPO])}

    def verdict():
        return subprocess.run(script, env=env, capture_output=True, text=True, timeout=60)

    assert verdict().returncode == 0
    assert subprocess.run(script[:-1] + ["b" * 32], env=env, capture_output=True,
                          timeout=60).returncode == 1  # another account
    path = native["ws"].demo_execution_policy_path()
    path.chmod(0o644)
    assert verdict().returncode == 1  # not owner-only
    path.unlink()
    path.write_text(policy(native["user"], native["account"].device,
                           valid_until_utc=NOW() - timedelta(minutes=1)).model_dump_json())
    path.chmod(0o600)
    assert verdict().returncode == 1  # expired
    path.unlink()
    assert verdict().returncode == 1  # absent
    assert not native["ws"].demo_approval_path().exists()  # it never grants anything


@pytest.mark.parametrize("legacy", [False, True])
def test_reconciliation_check_survives_a_database_without_session_commands(native, legacy):
    """A platform database with no (or a pre-session) command table refuses, never errors."""
    with native["store"].open() as db:
        db.execute("DROP TABLE IF EXISTS demo_commands")
        if legacy:
            db.execute("CREATE TABLE demo_commands (user_id TEXT NOT NULL, command_id TEXT NOT "
                       "NULL, intent_id TEXT NOT NULL, created_utc TEXT NOT NULL, expires_utc "
                       "TEXT NOT NULL, request_json TEXT NOT NULL, receipt_json TEXT, "
                       "PRIMARY KEY(user_id, command_id), UNIQUE(user_id, intent_id))")
    answer = native["client"].post("/api/platform/agent/demo/state", json=state(NOW()),
                                   headers=native["account"].agent_headers())
    assert answer.status_code == 403


def test_a_legacy_uat_row_is_never_published_by_the_ordinary_capability(native, monkeypatch):
    """Mid-session, a UAT row and a matching UAT approval still publish nothing."""
    started(native)
    assert arm(native).status_code == 200
    queue_entry(native)
    commands = DemoCommands(native["store"].open, native["user"])
    ordinary = commands_published(native)["commands"]
    assert len(ordinary) == 1
    request = {**ordinary[0]["request"], "uat_only": "1", "uat_review_id": "legacy-review-1"}
    with native["store"].open() as db:
        db.execute("UPDATE demo_commands SET request_json=?, session_id=NULL WHERE user_id=?",
                   (json.dumps(request), native["user"]))
    assert len(commands.pending(NOW())) == 1
    assert commands_published(native)["commands"] == []
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    with pytest.raises(PermissionError):
        demo_terminal.write_command(
            native["files"], {**ordinary[0], "request": request}, binding=BINDING, login=LOGIN,
            grant=demo_terminal.read_session_grant(native["ds"].host_grant_path()))
    assert not (native["files"] / demo_terminal.COMMAND_FILE).exists()


def test_stop_and_restart_keep_the_outcome_and_recover_it_read_only(native, monkeypatch):
    """Stop VSignal mid-order; a fresh host process after restart settles it, sending nothing."""
    ds, ws, files, client = native["ds"], native["ws"], native["files"], native["client"]
    headers = native["account"].agent_headers()
    assert ds.main(["unresolved"]) == 1  # nothing to recover: the agent stays off
    started(native)
    assert arm(native).status_code == 200
    queued = queue_entry(native)
    command = commands_published(native)["commands"][0]
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    demo_terminal.write_command(files, command, binding=BINDING, login=LOGIN,
                                grant=demo_terminal.read_session_grant(ds.host_grant_path()))
    (files / f"VSignalDemoClaim_{command['command_id']}.txt").write_text("claimed")
    ds.end("STOP_VSIGNAL")
    # While everything is stopped, the in-flight broker call completes in the terminal.
    (files / f"VSignalDemoReceipt_{command['command_id']}.txt").write_text(
        f"command_id={command['command_id']}\r\nretcode=10009\r\norder_ticket=555\r\n"
        "deal_ticket=556\r\nposition_id=98765\r\n")
    position = {"ticket": "98765", "intent_comment": intent_comment(queued["intent_id"]),
                "magic": VSIGNAL_MAGIC, "direction": "BUY", "lot": "0.02", "entry": "2700.20",
                "sl": "2696.20", "tp": "2706.20", "opened_utc": NOW().isoformat()}
    (files / "VSignalDemoState.json").write_text(
        json.dumps(state(NOW(), positions_total=1, positions=[position])))
    assert ws.store().orders(1)[0]["status"] == "UNCERTAIN"
    assert ds.main(["unresolved"]) == 0  # the launcher brings the reporting agent back

    class Backend:
        def demo_receipt(self, document):
            answer = client.post("/api/platform/agent/demo/receipt", json=document, headers=headers)
            assert answer.status_code == 200, answer.text

        def demo_state(self, raw):
            answer = client.post("/api/platform/agent/demo/state", content=raw, headers=headers)
            assert answer.json()["state"] == "RECONCILED_AFTER_REVOCATION", answer.text

        def demo_commands(self):
            answer = client.get("/api/platform/agent/demo/commands", headers=headers)
            assert answer.status_code == 403  # no send authority came back
            return {"state": "NOT_AUTHORIZED", "commands": []}

    demo_terminal.TerminalBridge(Backend(), files, BINDING, LOGIN,
                                 session_path=ds.host_grant_path()).tick()
    assert ws.store().orders(1)[0]["status"] == "OPEN"
    assert not (files / demo_terminal.COMMAND_FILE).exists()
    assert not (files / demo_terminal.SESSION_FILE).exists()
    assert ws.store().killed() and ws.store().settings().mode == "DISABLED"
    assert ds.main(["unresolved"]) == 0  # still open: keep reporting until it settles
    ws.store().mark(queued["intent_id"], status="CLOSED")
    assert ds.main(["unresolved"]) == 1  # settled: the agent is not wanted any more
