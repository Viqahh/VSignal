"""P4 extension: self-service Demo trading on any capable broker, offline end to end.

Nothing here reaches MetaTrader, a broker, launchd or the network. The static send constants
are patched on only inside these tests, standing in for the derived build.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from mt5 import demo_terminal

from app.local_gold_exec import ExecSettings, ExecStore, close_expired_positions, reconcile, submit
from app.local_gold_mt5_exec import VSIGNAL_MAGIC, build_order_request, intent_comment
from app.platform import alerts, demo_bridge, mobile_grant
from app.platform.demo_bridge import DemoCommands, Mt5DemoBroker
from app.platform.workspace import Workspace
from tests.platform.test_demo_bridge import BINDING, NOW
from tests.platform.test_demo_session_integration import (
    LOGIN,
    adapter,
    arm,
    commands_published,
    load,
    native,
    one_ea,
    signal,
    started,
)
from tests.platform.test_demo_session_integration import state as monex

__all__ = ["native"]
OTHER = {"server": "EGlobalTrade-Demo", "symbol": "XAUUSD"}
ASK = {"max_lot": "0.02", "max_concurrent": 2, "max_exposure_lots": "0.04", "max_spread": "0.30",
       "deviation": "0.20", "max_cash_loss_per_order": "50", "max_daily_loss": "100",
       "max_trades_per_day": 4, "commission_per_lot": "0", "max_session_minutes": 240,
       "valid_days": 7, "timeframes": ["M15", "H1"], "allow_unprotected": False}


def book(now=None, **changes):
    """The other broker's own terminal: three digits, another server and symbol."""
    result = monex(now or NOW())
    result["server"] = OTHER["server"]
    result["symbol_spec"] = {**result["symbol_spec"], "symbol": OTHER["symbol"], "digits": 3,
                             "point": "0.001", "tick_size": "0.001"}
    return {**result, **changes}


@pytest.fixture
def other(native, monkeypatch, tmp_path):
    """The same journey on a non-default broker profile with its own host directory."""
    agent = tmp_path / "profiles/second"
    agent.mkdir(parents=True)
    (tmp_path / "agent-auth.json").rename(agent / "agent-auth.json")
    template = json.loads(native["rs"].template_path().read_text())
    target = tmp_path / "second.policy-template.json"
    target.write_text(json.dumps({**template, **OTHER}))
    target.chmod(0o600)
    for key, value in {"VSIGNAL_AGENT_DIR": agent, "VSIGNAL_POLICY_TEMPLATE": target,
                       "VSIGNAL_MT5_DEMO_SERVER": OTHER["server"],
                       "VSIGNAL_MT5_DEMO_SYMBOL": OTHER["symbol"]}.items():
        monkeypatch.setenv(key, str(value))
    with native["store"].open() as db:  # this fixture's host token is the profile's own
        db.execute("UPDATE agents SET token_hash=?", (__import__("hashlib").sha256(
            b"t" * 40).hexdigest(),))
    native["ws"].demo_execution_policy_path().unlink()
    write(native, book())
    return native


def write(env, document):
    (env["files"] / "VSignalDemoState.json").write_text(json.dumps(document))


def feed(env, document):
    """The agent's next pass: the terminal's file and the engine's copy."""
    write(env, document)
    ws = env["ws"]
    one_ea(env["files"])
    ws.write_demo_state(demo_bridge.DemoState.model_validate(document).model_dump(mode="json"))


def begin(env, **ask):
    env["ds"].authorize({**ASK, **ask})
    record = env["ds"].start(30)
    feed(env, book())
    return record


def armed(env, **settings):
    ledger = env["ws"].store()
    ledger.save_settings(ledger.settings().model_copy(update={
        "lot_mode": "MANUAL", "manual_lot": Decimal("0.02"), "max_spread": Decimal("0.30"),
        "max_exposure_lots": Decimal("0.04"), "auto_timeframes": ("M15",), **settings}))
    begin(env, allow_unprotected=settings.get("exit_mode") == "NONE")
    env["ds"].arm(wait=1)


def entry(env, **kwargs):
    broker = adapter(env)
    broker.allow_unprotected = env["ws"].demo_unprotected()
    return submit(store=env["ws"].store(), broker=broker, settings=env["ws"].store().settings(),
                  signal=signal(**kwargs), now=NOW(), origin="AUTO")


# --- authorization follows the account's own terminal ------------------------------


def test_another_broker_is_authorized_armed_and_published_under_its_own_identity(
        other, monkeypatch):
    armed(other)
    policy, grant = other["ws"].demo_execution_policy(), other["ws"].demo_session_grant()
    assert (policy.server, policy.symbol) == tuple(OTHER.values()) == (grant.server, grant.symbol)
    assert policy.max_deviation_points == 200  # 0.20 USD on a three-digit symbol
    assert other["ds"].host_grant_path().parent.name == "second"
    settings = other["ws"].store().settings()
    assert settings.mode == "MT5_DEMO" and settings.auto_execute
    assert not other["ws"].store().killed()
    first = entry(other)
    assert first["status"] == "UNCERTAIN", first
    # The published request names this broker's symbol and passes the host's own rule.
    row = DemoCommands(other["store"].open, other["user"]).pending(NOW())[0]
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    host = demo_terminal.read_session_grant(other["ds"].host_grant_path())
    text = demo_terminal.write_command(other["files"], row, binding=BINDING, login=LOGIN,
                                       grant=host).read_text()
    assert "symbol=XAUUSD\r\n" in text or "symbol=XAUUSD\n" in text
    # The order-capable worker exists in the terminal only while the session stands.
    from_hub = sys.modules["workers"]
    assert from_hub.current() == {"m15", "h1", "trader"}
    assert from_hub.configured()["server"] == "EGlobalTrade-Demo"
    other["ds"].end("OWNER_ENDED")
    assert from_hub.current() == {"m15", "h1"}
    (other["files"].parent / "Experts/VSignalTrader.ex5").write_text("not ours")
    with pytest.raises(other["rs"].Refused, match="HUB_OUTDATED"):
        from_hub.enable("trader")
    assert from_hub.current() == {"m15", "h1"}


@pytest.mark.parametrize(("state", "why"), [
    ({"bound": False}, "HUB_NOT_READY"), ({"identity": False}, "HUB_WRONG_ACCOUNT"),
    ({"connected": False}, "TERMINAL_OFFLINE"), ({"account_binding": "e" * 32}, "HUB_WRONG_ACCOUNT"),
    ({"read_at_utc": "2026-01-01T00:00:00+00:00"}, "HUB_MISSING"),
    ({"ea": {"algo_allowed": False}}, "ALGO_TRADING_OFF"),
])
def test_the_one_ea_is_the_only_terminal_condition_and_each_fault_is_said_in_words(
        other, state, why):
    other["ds"].authorize(dict(ASK))
    one_ea(other["files"], **state)
    with pytest.raises(other["rs"].Refused, match=why):
        other["ds"].start(30)
    assert not other["ds"].record_path().exists()
    assert why not in other["rs"].explain(why)


def test_a_trader_that_never_comes_up_is_never_armed(other):
    other["ds"].authorize(dict(ASK))
    settings = other["ws"].store().settings()
    other["ws"].store().save_settings(settings.model_copy(
        update={"max_exposure_lots": Decimal("0.04")}))
    other["ds"].start(30)
    feed(other, book())
    (other["files"] / "VSignalTraderState.json").unlink()
    with pytest.raises(other["rs"].Refused, match="TRADER_NOT_UP"):
        other["ds"].arm(wait=1)
    assert other["ws"].store().killed()


def test_the_start_names_what_it_ends_and_safe_is_only_the_safe_direction(other):
    ds, rs, ledger = other["ds"], other["rs"], other["ws"].store()
    ds.authorize(dict(ASK))
    ledger.save_settings(ledger.settings().model_copy(update={"max_exposure_lots": Decimal("0.04")}))
    rs.session_path().write_text("{}")
    assert ds.transition() == ["MONITORING"]
    assert "Read-only monitoring session ended" in ds.summary(30)["confirmation"]
    (rs.support() / "mobile-test.json").write_text('{"beside_demo": true}')
    assert ds.transition() == ["MONITORING"]  # a grant that covers trading goes on
    (rs.support() / "mobile-test.json").write_text('{"beside_demo": false}')
    assert "NOTIFICATIONS" in ds.transition()
    ledger.set_killed(False)
    ledger.save_settings(ledger.settings().model_copy(update={"mode": "SIMULATED"}))
    assert rs.make_safe(other["user"])["changed"]
    assert ledger.killed() and ledger.settings().mode == "DISABLED"
    ds.record_path().write_text("{}")
    with pytest.raises(rs.Refused):
        rs.make_safe(other["user"])  # never under a Demo session


def test_settings_save_with_the_stop_on_and_the_page_cannot_break_an_observation(other):
    account = other["account"]
    body = {**account.dashboard()["execution"]["settings"], "manual_lot": "0.02"}
    assert other["ws"].store().killed()
    assert account.post("/exec/settings", body).status_code == 200
    other["ws"].read_only_full_book_path().write_text("{}")
    assert account.post("/exec/kill", {"engaged": False}).status_code == 409
    assert other["ws"].store().killed()


def test_settings_wider_than_the_policy_are_named_before_anything_starts(other):
    ledger = other["ws"].store()
    ledger.save_settings(ledger.settings().model_copy(update={"max_trades_per_day": 9}))
    other["ds"].authorize(dict(ASK))
    with pytest.raises(other["rs"].Refused, match="entries per day limit, exposure limit"):
        other["ds"].summary(30)
    steps = {step["code"]: step["ok"] for step in other["ds"].readiness()}
    assert steps["SETTINGS"] is False and steps["POLICY"] is True


def test_a_timeframe_every_entry_of_which_the_cash_limit_refuses_is_named_with_its_sum(other):
    ledger = other["ws"].store()
    other["ds"].authorize(dict(ASK))
    policy = other["ws"].demo_execution_policy()
    limit = policy.max_cash_loss_per_order
    settings = ledger.settings()
    # an H1 stop whose planned loss, with the approved slippage, lands just past the limit
    stop = (limit / (settings.manual_lot * 100)).quantize(Decimal("0.01"))
    ledger.save_settings(type(settings).model_validate({
        **settings.model_dump(), "auto_timeframes": ["M15", "H1"],
        "h1": {"sl_distance": str(stop), "tp_distance": str(stop * 2)}, "max_exposure_lots": "0.04",
        "max_trades_per_day": 4, "lot_mode": "MANUAL", "manual_lot": "0.01"}))
    problem = other["ds"].settings_problem(other["ws"], policy)
    assert problem.startswith("H1 blocked: planned loss (SL ") and "M15" not in problem
    assert "slippage" in problem and f"> per-order limit {limit}" in problem
    steps = {step["code"]: (step["ok"], step["reason"]) for step in other["ds"].readiness()}
    assert steps["SETTINGS"] == (False, problem)  # never "OK" with a blocked timeframe
    assert ledger.settings().h1.sl_distance == stop  # nothing was changed for the owner
    assert other["ws"].demo_execution_policy() == policy


def test_a_grant_never_covers_another_server_symbol_or_the_missing_permission():
    from tests.platform.test_demo_session_integration import policy

    owner = policy("a" * 32, "device-000000000001")
    fields = dict(scope="DEMO_EXECUTION_SESSION", session_id="20261124T000000Z-0a1b2c3d",
                  policy_review_id=owner.review_id, user_id=owner.user_id,
                  device_id=owner.device_id, account_binding=owner.account_binding,
                  server=owner.server, symbol=owner.symbol, valid_from_utc=NOW(),
                  valid_until_utc=NOW() + timedelta(minutes=30), timeframes=("M15",),
                  max_lot=Decimal("0.01"), max_concurrent=1)
    assert demo_bridge.DemoSessionGrant(**fields).within(owner)
    for change in ({"server": "Other-Demo"}, {"symbol": "GOLD"}, {"allow_unprotected": True}):
        assert not demo_bridge.DemoSessionGrant(**{**fields, **change}).within(owner)


@pytest.mark.parametrize(("change", "said"), [
    ({"is_demo": False}, "fresh"), ({"currency": "EUR"}, "CURRENCY_NOT_USD"),
    ({"spec": {"tick_value": "0.5", "profit_currency": "USD"}}, "TICK_VALUE_MISMATCH"),
    ({"spec": {"filling_flags": 0}}, "FILLING_OR_EXECUTION_MODE"),
    ({"spec": {"execution_mode": 3}}, "FILLING_OR_EXECUTION_MODE"),
    ({"spec": {"margin_per_lot": None}}, "MARGIN_UNKNOWN"),
    ({"account_binding": "f" * 32}, "fresh"), ({"server": "Real-Server"}, "fresh"),
    ({"margin_mode": 0}, "netting"),
])
def test_an_account_that_cannot_be_supported_is_refused_by_name(other, change, said):
    document = book()
    document["symbol_spec"] |= change.pop("spec", {})
    write(other, {**document, **change})
    with pytest.raises(other["rs"].Refused, match=said):
        other["ds"].authorize(dict(ASK))
    assert not other["ws"].demo_execution_policy_path().exists()


@pytest.mark.parametrize("change", [
    {"max_lot": "0.015"}, {"deviation": "2"}, {"deviation": "0.0005"}, {"valid_days": 32},
    {"max_session_minutes": 1441}, {"max_concurrent": 3}, {"timeframes": ["M5"]},
    {"max_daily_loss": "NaN"}, {"commission_per_lot": "-1"}, {"extra": 1}, {"max_lot": ""},
])
def test_bounds_outside_the_contract_or_the_broker_are_refused(other, change):
    with pytest.raises(other["rs"].Refused):
        other["ds"].authorize({**ASK, **change})
    assert not other["ws"].demo_execution_policy_path().exists()


def test_a_replaced_or_revoked_policy_stays_in_the_ledger_and_leaves_nothing_armed(other):
    ds = other["ds"]
    first = ds.authorize(dict(ASK))["review_id"]
    time.sleep(1.1)
    ds.authorize({**ASK, "max_lot": "0.01"})
    assert first in (other["rs"].support() / "demo-policies.jsonl").read_text()
    ds.start(30)
    with pytest.raises(other["rs"].Refused):
        ds.revoke_policy()  # never under a running session
    ds.end("OWNER_ENDED")
    ds.revoke_policy()
    assert not other["ws"].demo_execution_policy_path().exists()
    with pytest.raises(other["rs"].Refused):
        ds.start(30)


# --- reconciliation before anything resumes -----------------------------------------


def position(intent, **changes):
    return {"ticket": "98765", "intent_comment": intent_comment(intent), "magic": VSIGNAL_MAGIC,
            "direction": "BUY", "lot": "0.02", "entry": "2700.20", "sl": "2696", "tp": "2706",
            "opened_utc": NOW().isoformat(), **changes}


def test_a_session_begins_beside_its_own_reconciled_position_only(other):
    armed(other)
    intent = entry(other)["intent_id"]
    held = [position(intent)]
    feed(other, book(positions=held, positions_total=1))
    broker = adapter(other)
    reconcile(store=other["ws"].store(), broker=broker)
    assert other["ws"].store().orders(1)[0]["status"] == "OPEN"
    ds, ws = other["ds"], other["ws"]
    ds.end("OWNER_ENDED")
    with pytest.raises(other["rs"].Refused, match="reconciled"):
        ds.revoke_policy()
    assert ws.store().killed() and ws.store().settings().mode == "DISABLED"
    assert ds.book_problem(ws, book(positions=held, positions_total=1)) == ""
    for rows, why in (([position(intent), {**position(intent), "ticket": "1", "magic": 0,
                                           "intent_comment": ""}], "FOREIGN_POSITION"),
                      ([{**position(intent), "ticket": "5"}], "FOREIGN_POSITION"),
                      ([], "LEDGER_POSITION_MISSING")):
        write(other, book(positions=rows, positions_total=len(rows)))
        with pytest.raises(other["rs"].Refused, match=why):
            ds.start(30)
        assert not ds.record_path().exists()
    write(other, book(positions=held, positions_total=1))
    assert ds.start(30)["phase"] == "ACTIVE"


def test_a_restart_disarms_and_only_the_owners_reconciled_resume_arms_again(other):
    armed(other)
    ds, ws = other["ds"], other["ws"]
    ws.store().set_killed(True)  # what every launcher start does
    assert ds.status()["armed"] is False
    feed(other, book(positions=[position("x", magic=1, intent_comment="")], positions_total=1))
    with pytest.raises(other["rs"].Refused, match="reconciled"):
        real = ds.arm
        ds.arm = lambda: real(wait=1)
        ds.resume()
    assert ws.store().killed() and ws.demo_session_grant().entries_paused
    feed(other, book())
    ds.resume()
    assert ds.status()["armed"] is True and not ws.store().killed()


@pytest.mark.parametrize("gone", ["TERMINAL_LOST", "HOST_LOST"])
def test_a_lost_part_pauses_and_the_watch_never_resumes(other, monkeypatch, gone):
    armed(other)
    ds, rs = other["ds"], other["rs"]
    (rs.state_dir() / "run").mkdir(exist_ok=True)
    pid = 1 << 22 if gone == "HOST_LOST" else os.getpid()
    (rs.state_dir() / "run/agent.pid").write_text(str(pid))
    record = json.loads(ds.record_path().read_text())
    record["armed_utc"] = (NOW() - timedelta(minutes=10)).isoformat()
    ds.record_path().write_text(json.dumps(record))
    if gone == "TERMINAL_LOST":
        write(other, book(NOW() - timedelta(minutes=5)))
    ds.watch()
    assert other["ws"].demo_session_grant().entries_paused
    assert ds.status()["paused_reason"] == gone
    write(other, book())
    (rs.state_dir() / "run/agent.pid").write_text(str(os.getpid()))
    ds.watch()
    assert other["ws"].demo_session_grant().entries_paused and not ds.status()["armed"]


# --- an outcome that can be proven is settled, one that cannot is kept ----------------


def test_a_command_never_handed_over_is_absent_and_a_delivered_one_stays_unknown(other):
    armed(other)
    intent = entry(other)["intent_id"]
    commands = DemoCommands(other["store"].open, other["user"])
    row = commands.for_intent(intent)
    later = datetime.fromisoformat(row["expires_utc"]) + timedelta(seconds=31)
    assert not demo_bridge.never_sent(row, NOW())
    assert demo_bridge.never_sent(row, later)
    commands.delivered([row and __import__("hashlib").sha256(
        f"{other['user']}:{intent}".encode()).hexdigest()], NOW())
    assert not demo_bridge.never_sent(commands.for_intent(intent), later)


def command_file(files: Path, key: str, expired: bool) -> Path:
    path = files / demo_terminal.COMMAND_FILE
    expiry = int(time.time()) + (-60 if expired else 40)
    path.write_text(f"command_id={key}\r\nexpires_epoch={expiry}\r\n")
    return path


def bridge(files):
    return demo_terminal.TerminalBridge(object(), files, BINDING, LOGIN)


def test_the_host_reports_not_sent_only_for_an_expired_unclaimed_command(tmp_path):
    key = "a" * 64
    receipt = tmp_path / f"{demo_terminal.RECEIPT_PREFIX}{key}.txt"
    path = command_file(tmp_path, key, expired=False)
    bridge(tmp_path)._settle_unsent()
    assert path.exists() and not receipt.exists()  # the EA may still claim it
    path = command_file(tmp_path, key, expired=True)
    claim = tmp_path / f"VSignalDemoClaim_{key}.txt"
    claim.write_text(key)
    bridge(tmp_path)._settle_unsent()
    assert path.exists() and not receipt.exists()  # claimed: only the EA or the broker knows
    claim.unlink()
    bridge(tmp_path)._settle_unsent()
    assert not path.exists()
    document = demo_terminal.receipt_from_file(receipt, datetime.now(UTC))
    assert (document["state"], document["retcode_name"]) == ("REJECTED", "NOT_SENT")


def test_a_withdrawn_command_is_settled_late_and_a_claim_wins(tmp_path):
    key = "b" * 64
    path = command_file(tmp_path, key, expired=True)
    host = bridge(tmp_path)
    host._drop_unclaimed(path)
    withdrawn = tmp_path / f"{demo_terminal.WITHDRAWN_PREFIX}{key}.txt"
    assert withdrawn.exists() and not path.exists()
    (tmp_path / f"VSignalDemoClaim_{key}.txt").write_text(key)  # the EA had already read it
    host._settle_unsent()
    assert not (tmp_path / f"{demo_terminal.RECEIPT_PREFIX}{key}.txt").exists()
    assert not withdrawn.exists()


def test_an_unsent_entry_frees_its_slot_and_is_never_sent_again(other):
    armed(other)
    first = entry(other)
    commands = DemoCommands(other["store"].open, other["user"])
    key = commands.pending(NOW())[0]["command_id"]
    document = {"command_id": key, "state": "REJECTED", "retcode": 90010,
                "retcode_name": "NOT_SENT", "order_ticket": None, "deal_ticket": None,
                "position_id": None, "observed_utc": datetime.now(UTC).isoformat()}
    commands.receipt(key, document)
    feed(other, book(history_through_utc=(NOW() + timedelta(seconds=30)).isoformat()))
    reconcile(store=other["ws"].store(), broker=adapter(other))
    row = next(r for r in other["ws"].store().orders(5) if r["intent_id"] == first["intent_id"])
    assert row["status"] == "NOT_PLACED"
    again = entry(other, nonce="another")
    assert again["status"] == "DUPLICATE"  # the same bar is never attempted twice


def test_the_owner_settles_an_unknown_outcome_only_with_broker_evidence(other, monkeypatch):
    armed(other)
    intent = entry(other)["intent_id"]
    ds, ws = other["ds"], other["ws"]
    with pytest.raises(other["rs"].Refused, match="15 minutes"):
        ds.resolve(intent)
    with other["store"].open() as db:
        db.execute("UPDATE demo_commands SET created_utc=?",
                   ((NOW() - timedelta(minutes=20)).isoformat(),))
    write(other, book(positions=[position(intent)], positions_total=1))
    with pytest.raises(other["rs"].Refused, match="automatic reconciliation"):
        ds.resolve(intent)
    write(other, book(history_from_utc=NOW().isoformat()))
    with pytest.raises(other["rs"].Refused, match="broker history"):
        ds.resolve(intent)
    write(other, book())
    ds.resolve(intent)
    assert ws.store().orders(1)[0]["status"] == "NOT_PLACED"
    with pytest.raises(other["rs"].Refused):
        ds.resolve(intent)


# --- entries without SL and TP ---------------------------------------------------------


def test_no_stop_needs_the_policy_the_session_and_the_owners_setting(other):
    ledger = other["ws"].store()
    ledger.save_settings(ledger.settings().model_copy(update={"exit_mode": "NONE"}))
    other["ds"].authorize(dict(ASK))
    with pytest.raises(other["rs"].Refused, match="without SL/TP"):
        other["ds"].start(30)
    assert not other["ws"].demo_unprotected()


def test_an_unprotected_entry_is_charged_published_and_closed_at_its_loss(other, monkeypatch):
    armed(other, exit_mode="NONE", daily_limit_unit="USD", daily_loss_limit_usd=Decimal("80"))
    first = entry(other)
    assert first["status"] == "UNCERTAIN", first
    row = other["ws"].store().orders(1)[0]
    assert (row["sl"], row["risk"]) == ("0", "40.00")  # its share of the daily limit, two slots
    commands = DemoCommands(other["store"].open, other["user"])
    queued = commands.pending(NOW())[0]
    assert queued["request"]["unprotected"] == "1" and Decimal(queued["request"]["sl"]) == 0
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    host = demo_terminal.read_session_grant(other["ds"].host_grant_path())
    blocked = host.model_copy(update={"allow_unprotected": False})
    with pytest.raises(PermissionError):
        demo_terminal.write_command(other["files"], queued, binding=BINDING, login=LOGIN,
                                    grant=blocked)
    demo_terminal.write_command(other["files"], queued, binding=BINDING, login=LOGIN, grant=host)
    bare = position(first["intent_id"], sl="0", tp="0")
    feed(other, book(positions=[bare], positions_total=1))
    reconcile(store=other["ws"].store(), broker=adapter(other))
    manage = dict(store=other["ws"].store(), settings=other["ws"].store().settings())
    close_expired_positions(broker=adapter(other), now=NOW(), **manage)
    assert commands.closes(first["intent_id"]) == []  # 0.02 lot is at -0.40
    feed(other, book(positions=[bare], positions_total=1, bid="2680.000", ask="2680.200"))
    close_expired_positions(broker=adapter(other), now=NOW(), **manage)
    closing = commands.closes(first["intent_id"])
    assert len(closing) == 1 and closing[0]["intent_id"].startswith("guard:")
    close_expired_positions(broker=adapter(other), now=NOW(), **manage)
    assert len(commands.closes(first["intent_id"])) == 1  # never blindly repeated


def test_a_close_is_tried_again_only_after_the_earlier_one_certainly_failed(other):
    armed(other, close_after_24h=True)
    intent = entry(other)["intent_id"]
    old = position(intent, opened_utc=(NOW() - timedelta(hours=25)).isoformat())
    feed(other, book(positions=[old], positions_total=1))
    reconcile(store=other["ws"].store(), broker=adapter(other))
    manage = dict(store=other["ws"].store(), settings=other["ws"].store().settings(), now=NOW())
    commands = DemoCommands(other["store"].open, other["user"])
    for _ in range(2):
        close_expired_positions(broker=adapter(other), **manage)
    assert len(commands.closes(intent)) == 1
    key = next(r["command_id"] for r in commands.pending(NOW())
               if r["intent_id"].startswith("close:"))
    commands.receipt(key, {"command_id": key, "state": "REJECTED", "retcode": 10018,
                           "retcode_name": "MARKET_CLOSED", "order_ticket": None,
                           "deal_ticket": None, "position_id": None,
                           "observed_utc": datetime.now(UTC).isoformat()})
    manage["now"] = NOW() + timedelta(minutes=2)
    broker = adapter(other)
    object.__setattr__(broker, "now", manage["now"])
    broker._data["tick_at_utc"] = manage["now"].isoformat()
    close_expired_positions(broker=broker, **manage)
    assert [r["intent_id"] for r in commands.closes(intent)] == [f"close:{intent}",
                                                                 f"close:{intent}#1"]


def test_an_unprotected_request_carries_neither_level():
    from app.local_gold_broker import Quote, SymbolSpec

    spec = SymbolSpec("XAUUSD", *(Decimal(x) for x in ("0.01", "0.01", "10", "100")), 2,
                      Decimal(0), True)
    quote = Quote(Decimal("2700.00"), Decimal("2700.20"), NOW())
    common = dict(intent_id="x", direction="BUY", lot=Decimal("0.01"), quote=quote, spec=spec)
    built = build_order_request(sl=Decimal(0), tp=Decimal(0), unprotected=True, **common)
    assert Decimal(built.sl) == 0
    for sl, tp, bare in ((0, 0, False), (2690, 0, True), (2690, 2710, True)):
        with pytest.raises(ValueError):
            build_order_request(sl=Decimal(sl), tp=Decimal(tp), unprotected=bare, **common)


def test_starting_capital_compounds_and_never_exceeds_the_balance(other):
    from app.local_gold_exec import sizing_capital

    store: ExecStore = other["ws"].store()
    settings = ExecSettings(starting_capital=Decimal("2000"))
    store.save_settings(settings)
    size = lambda balance: sizing_capital(store, settings, Decimal(balance), "MT5_DEMO")[0]  # noqa: E731
    assert size("10000") == 2000 and size("1500") == 1500
    with store._connect() as db:
        for key, net, closed in (("a", "500", NOW() + timedelta(seconds=5)),
                                 ("old", "900", NOW() - timedelta(days=1))):
            db.execute("INSERT INTO exec_orders (intent_id,created,trade_day,account_mode,"
                       "direction,lot,status,net,closed) VALUES (?,?,?,'MT5_DEMO','BUY','0.01',"
                       "'CLOSED',?,?)", (key, NOW().isoformat(), "2026-01-01", net,
                                         closed.isoformat()))
    assert size("10000") == 2500  # what it earned before the capital was set does not count
    assert sizing_capital(store, ExecSettings(), Decimal("777"), "MT5_DEMO")[0] == 777


# --- notifications beside a Demo session ------------------------------------------------


def alerts_grant(env, **changes):
    fields = dict(scope="MOBILE_ALERTS_BOUNDED", grant_id="c" * 32, review_id="ALERTS-1234",
                  user_id=env["user"], device_id=env["account"].device, account_binding=BINDING,
                  account_masked="****123", valid_from_utc=NOW() - timedelta(minutes=1),
                  valid_until_utc=NOW() + timedelta(hours=1), max_messages=5,
                  kinds=("EXECUTION_FILLED",), beside_demo=True)
    path = env["ws"].root / mobile_grant.NAME
    path.write_text(mobile_grant.MobileAlertsGrant(**{**fields, **changes}).model_dump_json())
    path.chmod(0o600)


def test_alerts_run_beside_a_demo_session_only_by_their_own_choice_and_account(other):
    armed(other)
    ws = other["ws"]
    alerts_grant(other)
    assert mobile_grant.permitted(ws, NOW())[1] == ""
    alerts_grant(other, beside_demo=False)
    assert mobile_grant.permitted(ws, NOW())[1] == "ORDER_CAPABILITY_PRESENT"
    alerts_grant(other, account_binding="d" * 32)
    assert mobile_grant.permitted(ws, NOW())[1] == "BINDING_MISMATCH"
    alerts_grant(other)
    ws.demo_smoke_approval_path().write_text("{}")  # any other order path still excludes it
    assert mobile_grant.permitted(ws, NOW())[1] == "ORDER_CAPABILITY_PRESENT"
    ws.demo_smoke_approval_path().unlink()
    # Ending the session revokes order authority; the notification grant stays its own.
    other["ds"].end("OWNER_ENDED")
    assert mobile_grant.permitted(ws, NOW())[1] == ""
    (ws.root / mobile_grant.NAME).unlink()
    assert mobile_grant.permitted(ws, NOW()) == (None, "NO_GRANT")


def test_the_host_hands_over_beside_orders_only_with_that_grant(other, monkeypatch, tmp_path):
    monkeypatch.setattr(demo_terminal, "HOST_MOBILE_SEND_AUTHORIZED", True)
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    backend = type("B", (), {"device": other["account"].device})()
    host = demo_terminal.TerminalBridge(backend, other["files"], BINDING, LOGIN,
                                        mobile_state=tmp_path)
    for beside, held in ((True, True), (False, False)):
        alerts_grant(other, beside_demo=beside)
        target = tmp_path / mobile_grant.NAME
        target.write_text((other["ws"].root / mobile_grant.NAME).read_text())
        target.chmod(0o600)
        assert (host._mobile_grant() is not None) is held


def test_readiness_uses_the_separate_notifier_and_never_an_order_build():
    settings = {"mobile:opted_in": "ON", "mobile:id_hash": "x", "mobile:pairing_id": "p",
                "mobile:agent_id": "a", "host:report": json.dumps({
                    "agent_id": "a", "at": NOW().isoformat(), "mobile_gate": True,
                    "mobile_pairing": "p", "notifier": {
                        "order_code": False, "notify_code": True, "notify_enabled": True,
                        "terminal_push": True, "read_only": True}})}
    agents = [{"agent_id": "a", "state": "LIVE", "label": "mac"}]
    trader = {"order_code": True, "notify_code": False, "notify_enabled": False,
              "terminal_push": True, "read_only": False}

    def gate(report=None):
        found = {**settings, **({"host:report": json.dumps(report)} if report else {})}
        return next(g["state"] for g in alerts.mobile_readiness(
            found, agents, "", trader, NOW())["gates"] if g["code"] == "EA_READY")

    assert gate() == "PASS"
    report = json.loads(settings["host:report"])
    assert gate({**report, "notifier": None}) == "BLOCK"
    assert gate({**report, "notifier": {**report["notifier"], "order_code": True}}) == "BLOCK"


def test_a_message_names_the_account_and_never_the_full_login(other):
    from app.platform.alert_events import account_tag

    feed(other, book())
    tag = account_tag(other["user"])
    text = alerts.mobile_message("EXECUTION_FILLED", "M15 BUY position opened", account=tag,
                                 occurred=NOW())
    assert tag == "EGlobalTrade-Demo ****123 XAUUSD" and tag in text and text.startswith("Victory AI")
    assert LOGIN not in text and len(text) <= 160


# --- the derived build -------------------------------------------------------------------


@pytest.fixture
def release(tmp_path, monkeypatch):
    monkeypatch.setenv("VSIGNAL_SUPPORT", str(tmp_path / "support"))
    load("readonly_session")
    cap = load("capability")
    support = tmp_path / "support"
    root = support / "runtime-releases/release"
    for flips in cap.FLIPS.values():
        for name, constant in flips.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            with open(root / name, "a") as fh:
                fh.write(f"{constant} = False\n")
    (root / "APPROVED_COMMIT").write_text("a" * 40)
    (support / "runtime").symlink_to(root)
    cap.t = (support, root)
    return cap


def stand(cap, name, phase, minutes=10):
    (cap.t[0] / name).write_text(json.dumps({"phase": phase, "deadline_utc": (
        datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()}))


def test_the_build_holds_exactly_what_stands_and_nothing_when_nothing_does(release):
    cap = release
    demo = sorted(cap.FLIPS["demo"].values())
    both = sorted([*demo, *cap.FLIPS["mobile"].values()])
    assert cap.apply()["capabilities"] == [] and not cap.needed()
    stand(cap, "demo-session.json", "STARTING")
    assert cap.standing() == []  # a start without its grants adds no capability
    stand(cap, "demo-session.json", "ACTIVE")
    assert cap.needed()
    cap.apply()
    assert cap.verify(demo) == {"capabilities": ["demo"]}
    with pytest.raises(cap.Refused):
        cap.verify(both)
    stand(cap, "mobile-test.json", "GRANTED")
    cap.apply()
    assert cap.verify(both)["capabilities"] == ["demo", "mobile"]
    assert "True" not in (cap.t[1] / "mt5/demo_terminal.py").read_text()  # the release itself
    (cap.t[0] / "demo-session.json").unlink()
    with pytest.raises(cap.Refused):
        cap.verify(both)
    cap.apply()
    cap.verify(sorted(cap.FLIPS["mobile"].values()))
    stand(cap, "mobile-test.json", "GRANTED", minutes=-1)
    assert cap.needed() and cap.apply()["capabilities"] == []
    assert cap.link().resolve() == cap.t[1].resolve()


def test_an_ea_is_used_only_if_it_is_the_releases_own(release):
    cap = release
    ea = cap.t[1] / "mt5/VSigNotifier.ex5"
    ea.write_text("notifier")
    (cap.t[1] / "mt5/ea-manifest.sha256").write_text(f"{cap.digest(ea)}  VSigNotifier.ex5\n")
    assert cap.expert("VSigNotifier.ex5") == ea.resolve()
    ea.write_text("changed")
    with pytest.raises(cap.Refused):
        cap.expert("VSigNotifier.ex5")


# --- onboarding ----------------------------------------------------------------------------


def found(**changes):
    now = int(time.time())
    document = {"schema": 1, "read_epoch": now, "server_epoch": now + 10800, "connected": True,
                "login": "87654777", "server": "New-Demo", "company": "New", "trade_mode": "DEMO",
                "currency": "USD", "leverage": 500, "margin_mode": 2, "expert_allowed": True,
                "symbols": [{"symbol": "GOLDx", "description": "", "profit_currency": "USD",
                             "digits": 2, "contract_size": "100", "tick_size": "0.01",
                             "tick_value": "1", "volume_min": "0.01", "volume_step": "0.01",
                             "volume_max": "10", "trade_mode": 4, "execution_mode": 2,
                             "filling_flags": 2, "quoted": True, "spread": "0.2",
                             "tick_server_epoch": now + 10799}]}
    return {**document, **changes}


@pytest.fixture
def guided(native, monkeypatch, tmp_path):
    for name in ("guide", "broker_profile", "workers", "onboarding"):
        load(name)
    ob = sys.modules["onboarding"]
    support = native["rs"].support()
    source = tmp_path / "VSignal-MT5-source/terminal"
    source.mkdir(parents=True)
    runtime = tmp_path / "runtime/mt5"
    runtime.mkdir(parents=True)
    for name in ob.bp.PROGRAMS:
        (source / name).write_text("program")
    for name in ob.bp.EXPERTS:
        (runtime / name).write_text(name)
    monkeypatch.setenv("VSIGNAL_RUNTIME", str(runtime.parent))
    monkeypatch.setattr(ob, "default_terminal", lambda: source)
    monkeypatch.setattr(ob, "terminal_open", lambda _n: True)
    with native["store"].open() as db:
        db.execute("UPDATE agents SET token_hash=?", (__import__("hashlib").sha256(
            b"t" * 40).hexdigest(),))
    ob.t = {**native, "support": support, "tmp": tmp_path}
    return ob


def test_a_new_broker_is_added_empty_bound_from_its_own_report_and_isolated(guided):
    ob, store = guided, guided.t["store"]
    account = ob.add("new-broker", "New Broker")["account_id"]
    ws = Workspace(account, guided.t["ws"].root.parent / account)
    assert ws.store().killed() and ws.store().settings().mode == "DISABLED"
    assert not ws.demo_execution_policy_path().exists() and not store.agents(account, NOW())
    with pytest.raises(ob.Refused):
        ob.add("new-broker", "Again")
    terminal = next(t for t in ob.status()["terminals"] if t["name"] == "new-broker")
    assert terminal["step"] == "LOGIN_AND_DISCOVER"
    files = ob.files("new-broker")
    for change, why in (({"trade_mode": "REAL"}, "REAL_ACCOUNT"), ({"currency": "USC"}, "CURRENCY"),
                        ({"symbols": []}, "symbol"), ({"connected": False}, "NOT_LOGGED_IN"),
                        ({"server_epoch": int(time.time()) + 1234}, "CLOCK_UNKNOWN")):
        (files / "VSignalDiscovery.json").write_text(json.dumps(found(**change)))
        with pytest.raises(ob.Refused, match=why):
            ob.bind("new-broker", "GOLDx")
    document = found()
    document["symbols"][0]["filling_flags"] = 0
    (files / "VSignalDiscovery.json").write_text(json.dumps(document))
    with pytest.raises(ob.Refused, match="FILLING"):
        ob.bind("new-broker", "GOLDx")
    (files / "VSignalDiscovery.json").write_text(json.dumps(found()))
    terminal = next(t for t in ob.status()["terminals"] if t["name"] == "new-broker")
    assert terminal["step"] == "CHOOSE_SYMBOL" and "87654777" not in json.dumps(ob.status())
    ob.bind("new-broker", "GOLDx")
    env = ob.env_of("new-broker")
    assert (env["VSIGNAL_MT5_DEMO_SERVER"], env["VSIGNAL_MT5_DEMO_SYMBOL"]) == ("New-Demo", "GOLDx")
    found_config = ob.workers.read(files / "VSignalConfig.txt")
    assert found_config["utc_offset_seconds"] == "10800" and found_config["symbol"] == "GOLDx"
    assert found_config["commission_per_lot"] == ""  # unreviewed: nothing may trade
    assert ob.workers.read(files / "VSignalWorkers.txt")["trader"] == "0"
    startup = ob.root("new-broker") / "wine-prefix/drive_c/vsignal-start.ini"
    assert "Expert=VSignal\r\nSymbol=GOLDx" in startup.read_bytes().decode()
    terminal = next(t for t in ob.status()["terminals"] if t["name"] == "new-broker")
    assert terminal["step"] == "ATTACH_EA"
    # The same broker login is never registered twice.
    ob.add("copy", "Copy Broker")
    (ob.files("copy") / "VSignalDiscovery.json").write_text(json.dumps(found()))
    with pytest.raises(ob.Refused, match="already registered"):
        ob.bind("copy", "GOLDx")
    # A terminal prepared for one account is never offered to another.
    store.set_setting(guided.t["user"], "broker:active", account)
    assert ob.guide.profile()["profile"] == "new-broker"


def test_an_account_is_renamed_and_removed_only_when_nothing_is_open(guided):
    ob, store, user = guided, guided.t["store"], guided.t["user"]
    account = ob.add("spare", "Spare")["account_id"]
    ob.rename(account, "Spare Renamed")
    assert "Spare Renamed" in {a["label"] for a in store.broker_accounts(user)}
    ob.rename(user, "First")
    assert next(a for a in store.broker_accounts(user) if a["id"] == user)["label"] == "First"
    with pytest.raises(ob.Refused, match="FIRST_ACCOUNT"):
        ob.remove(user)
    (guided.t["ws"].root.parent / account / "demo-execution-policy.json").write_text("{}")
    with pytest.raises(ob.Refused, match="DEMO_POLICY_PRESENT"):
        ob.remove(account)
    (guided.t["ws"].root.parent / account / "demo-execution-policy.json").unlink()
    ob.remove(account)
    assert account not in {a["id"] for a in store.broker_accounts(user)}
    assert (guided.t["ws"].root.parent / account / "journal-M15.db").exists()  # history stays
    assert not ob.note_path("spare").exists()


def test_the_monitoring_approval_is_the_owners_bounded_and_for_this_terminal(guided):
    ob, rs = guided, guided.t["rs"]
    with pytest.raises(ob.Refused):
        ob.approve("0.50", 8)
    with pytest.raises(ob.Refused):
        ob.approve("9", 7)
    answer = ob.approve("0.40", 7)
    assert answer["server"] == "Monex-Demo"
    template = json.loads(rs.template_path().read_text())
    assert template["max_spread"] == "0.40" and template["broker_utc_offset_seconds"] == 7200
    assert oct(rs.template_path().stat().st_mode & 0o777) == "0o600"
    rs.owner_template()
    # The broker's clock moved: the EA measured it, and the terminal's own facts follow.
    one_ea(guided.t["files"], measured_offset=10800)
    ob.approve("0.40", 7)
    assert ob.workers.configured()["utc_offset_seconds"] == "10800"
    write(guided.t, monex(NOW() - timedelta(minutes=5)))
    with pytest.raises(ob.Refused):
        ob.approve("0.40", 7)


def test_the_published_journey_still_works_on_the_default_broker(native):
    started(native)
    assert arm(native).status_code == 200
    assert commands_published(native)["state"] == "READY"
    assert isinstance(adapter(native), Mt5DemoBroker)


def test_moving_a_terminal_to_one_ea_keeps_everything_it_replaces(guided):
    ob, files = guided, guided.t["files"]
    home = ob.workers.files().parents[2]
    mql = files.parent
    (mql / "Experts").mkdir(exist_ok=True)
    (mql / "Experts/VSigDemoTrader.ex5").write_text("old")
    script = home / "launch-readonly.command"
    script.write_text('exec wine "$root/terminal/terminal64.exe" /portable\n')
    (files / "VSignalConfig.txt").unlink()
    ob.upgrade()
    kept = next((guided.t["support"] / "terminal-backup").iterdir())
    assert (kept / "VSigDemoTrader.ex5").read_text() == "old"
    assert (kept / "launch-readonly.command").read_text().endswith("/portable\n")
    assert "vsignal-start.ini" in script.read_text()
    assert ob.workers.configured()["account_binding"] == BINDING
    ob.upgrade()  # safe to repeat
    assert script.read_text().count("vsignal-start.ini") == 1
    write(guided.t, monex(NOW(), positions_total=1, positions=[position("x")]))
    with pytest.raises(ob.Refused):
        ob.upgrade()  # never beside a position


def test_the_same_handset_is_never_paired_twice_and_its_proof_outlives_a_grant(native):
    account, store, user = native["account"], native["store"], native["user"]
    first = account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"})
    assert first.json()["state"] == "PREPARED_DISABLED"
    pairing = store.setting(user, "mobile:pairing_id")
    for key, value in (("verified_pairing", pairing), ("verified_at", NOW().isoformat())):
        store.set_setting(user, f"mobile:{key}", value)
    queue = alerts.MobileOutbox(store.open)
    queue.prepare(user, 1, "EXECUTION_FILLED", "x", NOW(), pairing_id=pairing)
    queue.release(user)  # what the end of any grant does
    assert alerts.handset_verified(store.settings(user))
    again = account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"}).json()
    assert again["state"] == "UNCHANGED" and again["handset_verified"]
    assert store.setting(user, "mobile:pairing_id") == pairing
    account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "OTHER999"})
    assert not alerts.handset_verified(store.settings(user))  # another handset proves nothing
    account.post("/alerts/mobile", {"enabled": False})
    assert store.setting(user, "mobile:id_hash") == ""
