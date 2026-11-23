"""Read-only Demo book grants never become Demo execution authority."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from app.local_gold_broker import ExecutionNotAuthorized
from app.platform import config, demo_bridge, pipeline
from app.platform.demo_bridge import ReadOnlyFullBookApproval, ReadOnlyFullBookBroker
from app.platform.identity import Store
from app.platform.workspace import Workspace
from tests.platform.test_demo_bridge import BINDING, state


def prepared(account, monkeypatch):
    account.enroll_agent()
    monkeypatch.delenv(config.SYNTHETIC_ENV)
    store = Store(config.database())
    principal = store.session_principal(account.session, datetime.now(UTC))
    workspace = Workspace.of(principal)
    now = datetime.now(UTC)
    grant = ReadOnlyFullBookApproval(
        scope="READ_ONLY_FULL_BOOK", user_id=principal.user_id, device_id=account.device,
        account_binding=BINDING, account_masked="****123", server="Monex-Demo",
        symbol="XAUUSD.m", broker_utc_offset_seconds=7200,
        review_id="readonly-test-1", valid_from_utc=now-timedelta(minutes=1),
        valid_until_utc=now+timedelta(minutes=10),
    )
    path = workspace.read_only_full_book_path()
    path.write_text(grant.model_dump_json())
    path.chmod(0o600)
    return store, workspace, grant


def relay(account, document):
    return account.client.post(
        "/api/platform/agent/demo/state", content=json.dumps(document),
        headers={**account.agent_headers(), "Content-Type": "application/json"},
    )


def test_full_book_is_visible_to_owner_but_cannot_authorize_orders(
    account, second_account, deployment, monkeypatch,
):
    store, workspace, _ = prepared(account, monkeypatch)
    now = datetime.now(UTC)
    book = state(now, history_through_utc=(now+timedelta(seconds=60)).isoformat(),
                 positions_total=1, positions=[{
        "ticket": "123456", "intent_id": "", "intent_comment": "", "magic": 0,
        "direction": "BUY", "lot": "0.01", "entry": "2700", "sl": "0", "tp": "0",
        "opened_utc": now.isoformat(),
    }], closed_deals=[{
        "position_id": "234567", "intent_comment": "VSG:" + "a" * 16,
        "magic": 0, "exit_price": "2701", "volume": "0.01",
        "exit_reason": "TP", "closed_utc": now.isoformat(),
        "gross": "1.00", "fees": "0.00",
    }])
    assert relay(account, book).json()["state"] == "READ_ONLY_OBSERVED"
    assert len(json.loads(workspace.demo_state_path().read_text())["closed_deals"]) == 1
    assert not workspace.demo_approval_path().exists()
    workspace.store().set_connection({"kind": "MT5_LOCAL"})
    broker = pipeline.broker_for(workspace, workspace.store(), workspace.ledger_journal(), store)
    assert isinstance(broker, ReadOnlyFullBookBroker)
    assert broker.account().login_masked == "****123"
    assert broker.positions()[0].ticket == "123456"
    assert broker.spec().trade_allowed is False
    with pytest.raises(ExecutionNotAuthorized):
        broker.order_send(intent_id="x", direction="BUY", lot="0.01", sl="1", tp="2")
    assert account.dashboard()["execution"]["connected_positions"][0]["ticket"] == "123456"
    assert second_account.dashboard()["execution"]["connected_account"] is None
    assert account.client.get("/api/platform/agent/demo/commands",
                              headers=account.agent_headers()).status_code == 403
    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", True)
    assert account.client.get("/api/platform/agent/demo/commands",
                              headers=account.agent_headers()).status_code == 403
    assert account.post("/exec/settings", {**account.dashboard()["execution"]["settings"],
                                           "mode": "MT5_DEMO"}).status_code == 403


@pytest.mark.parametrize("invalid", ["expired", "wrong_user", "wrong_device", "wrong_binding",
                                     "wrong_account", "wrong_server", "wrong_symbol",
                                     "stale_history", "future_history", "stale_read", "stale_tick"])
def test_full_book_grant_fails_closed(account, deployment, monkeypatch, invalid):
    _, workspace, grant = prepared(account, monkeypatch)
    book = state(datetime.now(UTC))
    if invalid == "expired":
        grant = grant.model_copy(update={"valid_from_utc": datetime.now(UTC)-timedelta(minutes=3),
                                         "valid_until_utc": datetime.now(UTC)-timedelta(minutes=1)})
    elif invalid == "wrong_user":
        grant = grant.model_copy(update={"user_id": "f" * 32})
    elif invalid == "wrong_device":
        grant = grant.model_copy(update={"device_id": "another-device-12345"})
    elif invalid == "wrong_binding":
        book["account_binding"] = "b" * 32
    elif invalid == "wrong_account":
        book["login_masked"] = "****999"
    elif invalid == "wrong_server":
        book["server"] = "Another-Demo"
    elif invalid == "wrong_symbol":
        book["symbol_spec"]["symbol"] = "EURUSD"
    elif invalid == "stale_history":
        book["history_through_utc"] = (datetime.now(UTC)-timedelta(minutes=1)).isoformat()
    elif invalid == "future_history":
        book["history_through_utc"] = (datetime.now(UTC)+timedelta(seconds=120)).isoformat()
    elif invalid == "stale_read":
        book["read_at_utc"] = (datetime.now(UTC)-timedelta(seconds=31)).isoformat()
    elif invalid == "stale_tick":
        book["tick_at_utc"] = (datetime.now(UTC)-timedelta(seconds=31)).isoformat()
    workspace.read_only_full_book_path().write_text(grant.model_dump_json())
    assert relay(account, book).status_code in (403, 422)
    assert not workspace.demo_state_path().exists()
    assert account.client.get("/api/platform/agent/demo/commands",
                              headers=account.agent_headers()).status_code == 403


def test_read_only_grant_requires_owner_only_regular_file(account, deployment, monkeypatch):
    _, workspace, _ = prepared(account, monkeypatch)
    workspace.read_only_full_book_path().chmod(0o644)
    assert relay(account, state(datetime.now(UTC))).status_code == 403
    assert not workspace.demo_state_path().exists()


@pytest.mark.parametrize("timeframe", ["M15", "H1"])
def test_missing_or_expired_monitoring_approval_is_blocked(account, timeframe):
    account.monitor(timeframe)
    view = account.dashboard()["monitoring"][timeframe]
    assert view["state"] == "BLOCKED"
    assert "Authorization required" in view["detail"]
    account.approve(timeframe)
    store = Store(config.database())
    principal = store.session_principal(account.session, datetime.now(UTC))
    policy = Workspace.of(principal).policy_path(timeframe)
    raw = json.loads(policy.read_text())
    raw["valid_until_utc"] = (datetime.now(UTC)-timedelta(seconds=1)).isoformat()
    policy.write_text(json.dumps(raw))
    view = account.dashboard()["monitoring"][timeframe]
    assert view["state"] == "BLOCKED"
    assert "Authorization required" in view["detail"]
