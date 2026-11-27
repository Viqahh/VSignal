"""One person, several broker accounts: nothing of one reaches another."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.local_gold_broker import BrokerUnavailable, Mt5LocalReadOnlyBroker
from app.platform.demo_bridge import DemoState, ReadOnlyFullBookApproval
from app.platform.identity import Principal, Store
from app.platform.workspace import Workspace


def book(now: datetime, **over) -> dict:
    spec = dict(symbol="GOLDx", volume_min="0.01", volume_step="0.01", volume_max="50",
                contract_size="100", point="0.01", tick_size="0.01", execution_mode=2, digits=2,
                commission_per_lot="0", trade_allowed=False, filling_flags=1,
                stop_level_points=5, commission_reviewed=False)
    spec.update(over.pop("spec", {}))
    body = dict(account_binding="ab" * 16, broker_utc_offset_seconds=10800, is_demo=True,
                server="Other-Demo", login_masked="****777", currency="USD", balance="1000.00",
                equity="1000.00", free_margin="1000.00", leverage=500, read_at_utc=now.isoformat(),
                tick_at_utc=now.isoformat(), bid="2700.00", ask="2700.20", symbol_spec=spec,
                positions_total=0, pending_orders_total=0, positions=[], history_complete=True,
                history_from_utc=(now - timedelta(days=7)).isoformat(),
                history_through_utc=now.isoformat(), closed_deals=[])
    body.update(over)
    return body


def add(account, label="Second broker") -> str:
    answer = account.post("/accounts", {"label": label})
    assert answer.status_code == 200, answer.text
    return answer.json()["broker_accounts"][-1]["id"]


def activate(account, account_id, **kwargs):
    return account.post("/accounts/activate", {"account_id": account_id}, **kwargs)


def workspace(account_id) -> Workspace:
    return Workspace.of(Principal(user_id=account_id, kind="SESSION", email=""))


def test_an_existing_user_keeps_their_account_and_an_old_database_migrates(account, deployment):
    before = account.dashboard()
    first = before["account_id"]
    store = Store(Path(os.environ["VSIGNAL_PLATFORM_DB"]))
    with store.open() as db:
        db.execute("DROP TABLE broker_accounts")  # as it was before this change
        rows = db.execute("SELECT * FROM users").fetchall()
    assert account.dashboard()["account_id"] == first
    assert [item["id"] for item in account.dashboard()["broker_accounts"]] == [first]
    with store.open() as db:
        assert db.execute("SELECT * FROM users").fetchall() == rows
    assert before["broker_accounts"][0]["connection"] == "NEVER"


def test_a_second_account_starts_empty_off_and_shares_nothing(account):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("SIGNAL_ELIGIBLE", "EXECUTION_FILLED")
    account.arm_execution(manual_lot="0.07")
    account.observe()
    first = account.dashboard()
    assert first["execution"]["orders"] and first["alerts"]["summary"]["total"]
    second = add(account)
    # With an order, monitoring or execution in play the account cannot be left.
    refused = activate(account, second)
    assert refused.status_code == 409
    for code in ("EXECUTION_NOT_OFF", "UNRESOLVED_ORDER", "MONITORING_ON"):
        assert code in refused.text
    account.monitor("M15", enabled=False)
    account.post("/exec/kill", {"engaged": True})
    ledger = workspace(first["account_id"]).store()
    for row in ledger.orders(10):
        ledger.mark(row["intent_id"], status="NOT_PLACED")
    shown = activate(account, second).json()
    assert shown["account_id"] == second and shown["execution"]["kill_switch"] is True
    assert shown["execution"]["orders"] == [] and shown["alerts"]["summary"]["total"] == 0
    assert shown["alerts"]["opted_in"] == [] and shown["agents"] == []
    assert shown["execution"]["settings"]["mode"] == "DISABLED"
    assert shown["execution"]["settings"]["manual_lot"] != "0.07"
    assert not any(item["approval"]["active"] for item in shown["monitoring"].values())
    # The first account's host still belongs only to the first account.
    assert account.heartbeat().status_code == 200
    assert account.dashboard()["agents"] == []
    back = activate(account, first["account_id"]).json()
    assert back["execution"]["settings"]["manual_lot"] == "0.07"
    assert back["alerts"]["opted_in"] == ["EXECUTION_FILLED", "SIGNAL_ELIGIBLE"]
    assert len(back["agents"]) == 1 and back["execution"]["orders"]
    # Selecting survives a new session, as a restart would.
    activate(account, second)
    signed = account.client.post("/api/platform/auth/login", json={
        "email": account.email, "password": "correct-horse-battery"}).json()
    account.session = signed["session_token"]
    assert account.dashboard()["account_id"] == second


def test_the_same_mac_enrolls_separately_and_each_host_reaches_only_its_account(account):
    first_token = account.enroll_agent()
    second = add(account)
    activate(account, second)
    second_token = account.enroll_agent()  # the same device
    assert second_token != first_token
    account.monitor("M15")
    assert account.challenge("M15").status_code == 200
    account.agent_token = first_token
    assert account.challenge("M15").status_code == 409  # monitoring is the second account's
    agent = account.dashboard()["agents"][0]["agent_id"]
    account.post("/agents/revoke", {"agent_id": agent})
    assert account.heartbeat().status_code == 200  # the first account's host is untouched


def test_a_page_open_on_another_account_cannot_write_to_this_one(account):
    first = account.dashboard()["account_id"]
    second = add(account)
    activate(account, second)

    def post(path, body, shown):
        return account.client.post(f"/api/platform{path}", json=body, headers={
            "Authorization": f"Bearer {account.session}", "X-VSignal-Account": shown})

    body = {"kind": "SIGNAL_ELIGIBLE", "enabled": True}
    assert post("/alerts/opt", body, first).status_code == 409
    assert post("/exec/kill", {"engaged": False}, first).status_code == 409
    assert account.dashboard()["alerts"]["opted_in"] == []
    assert post("/alerts/opt", body, second).status_code == 200


def test_accounts_belong_to_their_owner_and_are_bounded(account, second_account):
    mine = add(account)
    assert activate(second_account, mine).status_code == 404
    assert account.post("/accounts", {"label": "Second broker"}).status_code == 409
    assert account.post("/accounts", {"label": "../x"}).status_code == 422
    for index in range(7):
        add(account, f"Broker {index}")
    assert account.post("/accounts", {"label": "One more"}).status_code == 409
    # Signing out everywhere ends the person's sessions whichever account is selected.
    activate(account, mine)
    assert account.post("/auth/revoke-all").json()["revoked"] == 1
    assert account.get("").status_code == 401


def test_the_terminal_is_shown_as_reported_and_stale_or_missing_is_said(account):
    account_id = account.dashboard()["account_id"]
    path = workspace(account_id).demo_state_path()

    def view(**over):
        path.write_text(json.dumps(book(datetime.now(UTC), **over)))
        return account.dashboard()["broker_accounts"][0]

    live = view(spec={"tick_value": "1.00", "profit_currency": "USD", "margin_per_lot": "540"})
    assert live["connection"] == "LIVE" and live["cash_note"] is None
    assert (live["terminal"]["server"], live["terminal"]["balance"], live["terminal"]["currency"],
            live["terminal"]["symbol"]) == ("Other-Demo", "1000.00", "USD", "GOLDx")
    assert "swap_long" in live["unavailable"]
    assert "commission_per_lot" in live["unavailable"]  # unreviewed is not zero
    old = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    assert view(read_at_utc=old)["connection"] == "STALE"
    assert view(tick_at_utc=old)["connection"] == "STALE"
    cent = view(currency="USC", spec={"tick_value": "100", "profit_currency": "USD"})
    assert cent["terminal"]["cent"] and "differs" in cent["cash_note"]
    # A position keeps the account selected.
    assert view(positions_total=1) and "OPEN_POSITION" in account.dashboard()["switch_blockers"]
    path.write_text("{")
    assert account.dashboard()["broker_accounts"][0]["connection"] == "NEVER"


@pytest.mark.parametrize("currency,spec,ok", [
    ("USD", {}, True),                                                  # older export
    ("USD", {"tick_value": "1", "profit_currency": "USD"}, True),
    ("USC", {}, False), ("EUR", {}, False),
    ("USC", {"tick_value": "100", "profit_currency": "USD"}, False),
    ("USD", {"tick_value": "0.01", "profit_currency": "USD"}, False),   # a cent contract
    ("USD", {"tick_value": "1"}, False), ("USD", {"profit_currency": "USD"}, False),
])
def test_lot_arithmetic_is_refused_unless_the_broker_confirms_its_cash(
    tmp_path, currency, spec, ok,
):
    path = tmp_path / "state.json"
    raw = book(datetime.now(UTC), currency=currency, spec={"trade_allowed": True, **spec})
    path.write_text(json.dumps(raw))
    broker = Mt5LocalReadOnlyBroker(path)
    assert (broker.cash_unverified() == "") is ok
    assert broker.spec().trade_allowed is ok
    DemoState.model_validate(raw)


def test_observation_approval_is_broker_neutral_and_exactly_bound():
    now = datetime.now(UTC)
    state = DemoState.model_validate(book(now))
    body = dict(scope="READ_ONLY_FULL_BOOK", user_id="a" * 32, device_id="device-0123456789",
                account_binding="ab" * 16, account_masked="****777", server="Other-Demo",
                symbol="GOLDx", broker_utc_offset_seconds=10800, review_id="review-0001",
                valid_from_utc=now, valid_until_utc=now + timedelta(hours=1))
    assert ReadOnlyFullBookApproval(**body).permits(state, "device-0123456789", now)
    for wrong in ({"server": "Monex-Demo"}, {"symbol": "XAUUSD.m"}, {"account_masked": "****258"},
                  {"account_binding": "cd" * 16}, {"broker_utc_offset_seconds": 7200}):
        assert not ReadOnlyFullBookApproval(**{**body, **wrong}).permits(
            state, "device-0123456789", now)


def test_an_execution_policy_names_its_broker_exactly_and_the_one_order_approvals_stay_monex():
    """P4 extension (owner prompt): the ordinary policy and grant follow the account; the legacy
    one-order approvals do not. A grant never leaves the policy's own server or symbol."""
    from app.platform import demo_bridge

    for model in (demo_bridge.DemoUatApproval, demo_bridge.DemoSmokeApproval):
        assert model.model_fields["server"].annotation.__args__ == ("Monex-Demo",)
    for model in (demo_bridge.DemoExecutionPolicy, demo_bridge.DemoSessionGrant):
        assert model.model_fields["server"].is_required()
        assert model.model_fields["symbol"].is_required()


def test_a_host_capture_of_another_broker_is_refused(tmp_path):
    from mt5.offline_compare import InvalidInput, parse_snapshot

    fixture = next((Path(__file__).resolve().parents[4] / "tests/mt5/fixtures").glob("*napshot*"),
                   None)
    text = (fixture or next(
        path for path in (Path(__file__).resolve().parents[4] / "tests/mt5/fixtures").iterdir()
        if path.suffix == ".txt" and "MT5-2A" in path.read_text())).read_text()
    parse_snapshot(text, require_adjacent=False)
    other = text.replace("server=Monex-Demo", "server=Other-Demo").replace(
        "symbol=XAUUSD.m", "symbol=GOLDx")
    with pytest.raises(InvalidInput):
        parse_snapshot(other, require_adjacent=False)
    parsed = parse_snapshot(other, require_adjacent=False, identity=("Other-Demo", "GOLDx"))
    assert parsed
    with pytest.raises(InvalidInput):
        parse_snapshot(text, require_adjacent=False, identity=("Other-Demo", "GOLDx"))


def test_the_launcher_safety_scan_covers_a_new_account(account, deployment):
    second = add(account)
    root = Path(os.environ["VSIGNAL_PLATFORM_WORKSPACES"]) / second
    state = dict(sqlite3.connect(root / "journal-M15.db").execute(
        "SELECT key, value FROM exec_state"))
    assert state["kill_switch"] == "1" and (root / "journal-H1.db").exists()


def test_a_stale_or_wrong_book_never_becomes_a_broker(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({**book(datetime.now(UTC)), "password": "x"}))
    with pytest.raises(BrokerUnavailable):
        Mt5LocalReadOnlyBroker(path)
