"""Offline terminal protocol and platform lifecycle; never connects to MT5."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from mt5 import demo_terminal

from app.local_gold import completed_bar
from app.local_gold_broker import BrokerUnavailable, ExecutionNotAuthorized
from app.local_gold_exec import ExecSettings, ExecSignal, ExecStore, performance, reconcile, submit
from app.local_gold_mt5_exec import VSIGNAL_MAGIC, intent_comment
from app.platform import config, demo_bridge
from app.platform.alerts import mobile_id_record
from app.platform.demo_bridge import DemoCommands, Mt5DemoBroker
from app.platform.identity import Store
from app.platform.workspace import Workspace

BINDING = "a" * 32
def NOW() -> datetime:
    return datetime.now(UTC)


def state(now: datetime, **changes) -> dict:
    result = {
        "account_binding": BINDING, "broker_utc_offset_seconds": 7200,
        "is_demo": True, "server": "Monex-Demo", "login_masked": "****123",
        "currency": "USD", "balance": "10000", "equity": "10000", "free_margin": "10000",
        "leverage": 100, "read_at_utc": now.isoformat(), "tick_at_utc": now.isoformat(),
        "bid": "2700.00", "ask": "2700.20",
        "symbol_spec": {"symbol": "XAUUSD.m", "volume_min": "0.01",
                        "volume_step": "0.01", "volume_max": "20", "contract_size": "100",
                        "digits": 2, "commission_per_lot": "0", "trade_allowed": True},
        "positions_total": 0, "positions": [], "history_complete": True,
        "history_from_utc": (now-timedelta(days=1)).isoformat(),
        "history_through_utc": now.isoformat(), "closed_deals": [],
    }
    return {**result, **changes}


def setup(account, deployment, monkeypatch):
    account.enroll_agent()
    account.heartbeat()
    monkeypatch.delenv(config.SYNTHETIC_ENV)
    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", True)
    store = Store(config.database())
    principal = store.session_principal(account.session, NOW())
    workspace = Workspace.of(principal)
    approval = demo_bridge.DemoApproval(
        user_id=principal.user_id, device_id=account.device, account_binding=BINDING,
        broker_utc_offset_seconds=7200, review_id="offline-test-review",
        valid_until_utc=NOW()+timedelta(hours=1), max_lot=Decimal("0.10"),
    )
    workspace.demo_approval_path().write_text(approval.model_dump_json())
    return store, workspace, approval


def receipt(command_id: str, code: int, now: datetime, **ids):
    name, outcome = demo_bridge.classify_retcode(code)
    return {"command_id": command_id, "state": outcome, "retcode": code,
            "retcode_name": name, "order_ticket": ids.get("order_ticket"),
            "deal_ticket": ids.get("deal_ticket"), "position_id": ids.get("position_id"),
            "observed_utc": now.isoformat()}


def test_demo_routes_are_closed_by_default(account):
    account.enroll_agent()
    assert account.post("/exec/settings", {**account.dashboard()["execution"]["settings"],
                                           "mode": "MT5_DEMO"}).status_code == 403
    assert account.client.get("/api/platform/agent/demo/commands",
                              headers=account.agent_headers()).status_code == 403


def test_stale_demo_quote_cannot_queue_order(account, deployment, monkeypatch):
    store, workspace, approval = setup(account, deployment, monkeypatch)
    now = NOW()
    workspace.demo_state_path().write_text(json.dumps(state(
        now, tick_at_utc=(now - timedelta(seconds=6)).isoformat()
    )))
    commands = DemoCommands(store.open, workspace.user_id)
    broker = Mt5DemoBroker(workspace.demo_state_path(), commands, approval,
                           account.device, now)
    intent = "MT5_DEMO:M15:BUY:stale-quote"
    with pytest.raises(ExecutionNotAuthorized, match="older than five seconds"):
        broker.order_send(intent_id=intent, direction="BUY", lot=Decimal("0.01"),
                          sl=Decimal("2696"), tp=Decimal("2706"))
    assert commands.for_intent(intent) is None


def test_command_receipt_book_and_two_user_isolation(client, account, deployment, monkeypatch):
    from conftest import Account

    other = Account(client, "other-demo@example.test")
    other.enroll_agent()
    store, workspace, approval = setup(account, deployment, monkeypatch)
    assert account.post("/exec/connect", {"kind": "MT5_LOCAL"}).status_code == 200
    current = NOW()
    agent = "/api/platform/agent/demo"
    uploaded = client.post(f"{agent}/state", json=state(current),
                           headers=account.agent_headers())
    assert uploaded.status_code == 200, uploaded.text
    stale = client.post(f"{agent}/state",
                        json=state(NOW(), tick_at_utc=(NOW()-timedelta(minutes=2)).isoformat()),
                        headers=account.agent_headers())
    assert stale.status_code == 422
    read_only = state(NOW())
    read_only["symbol_spec"]["trade_allowed"] = False
    assert client.post(f"{agent}/state", json=read_only,
                       headers=account.agent_headers()).json()["state"] == "READ_ONLY_OBSERVED"
    assert account.post("/exec/settings", {**account.dashboard()["execution"]["settings"],
                                           "mode": "MT5_DEMO"}).status_code == 409
    assert client.post(f"{agent}/state", json=state(NOW()),
                       headers=account.agent_headers()).status_code == 200
    assert other.dashboard()["execution"]["account"] is None
    commands = DemoCommands(store.open, workspace.user_id)
    broker = Mt5DemoBroker(workspace.demo_state_path(), commands, approval,
                           account.device, NOW())
    intent = "MT5_DEMO:M15:BUY:2026-11-12T03:15:00+00:00"
    ack = broker.order_send(intent_id=intent, direction="BUY", lot=Decimal("0.02"),
                            sl=Decimal("2696.00"), tp=Decimal("2706.00"))
    assert ack.retcode == "QUEUED_UNCONFIRMED"
    assert broker.order_evidence(intent).state == "UNKNOWN"
    with pytest.raises(BrokerUnavailable, match="already exists"):
        broker.order_send(intent_id=intent, direction="BUY", lot=Decimal("0.02"),
                          sl=Decimal("2696.00"), tp=Decimal("2706.00"))
    pending = client.get(f"{agent}/commands", headers=account.agent_headers())
    assert pending.status_code == 200
    # Mode is still off, so no command reaches even the approved device.
    assert pending.json()["commands"] == []
    settings = account.dashboard()["execution"]["settings"]
    assert account.post("/exec/settings", {**settings, "mode": "MT5_DEMO",
                                           "auto_execute": True}).status_code == 200
    pending = client.get(f"{agent}/commands", headers=account.agent_headers()).json()
    assert [row["command_id"] for row in pending["commands"]] == [ack.ticket]
    assert client.get(f"{agent}/commands", headers=other.agent_headers()).status_code == 403
    unknown = receipt(ack.ticket, 10012, NOW())
    assert client.post(f"{agent}/receipt", json=unknown,
                       headers=other.agent_headers()).status_code == 403
    assert client.post(f"{agent}/receipt", json=unknown,
                       headers=account.agent_headers()).status_code == 200
    assert broker.order_evidence(intent).state == "UNKNOWN"
    position = {"ticket": "9001", "intent_comment": intent_comment(intent),
                "magic": VSIGNAL_MAGIC, "direction": "BUY", "lot": "0.01",
                "entry": "2700.20", "sl": "2696.00", "tp": "2706.00",
                "opened_utc": NOW().isoformat()}
    confirmed = client.post(f"{agent}/state",
                            json=state(NOW(), positions_total=1, positions=[position]),
                            headers=account.agent_headers())
    assert confirmed.status_code == 200, confirmed.text
    fresh = Mt5DemoBroker(workspace.demo_state_path(), commands, approval,
                          account.device, NOW())
    evidence = fresh.order_evidence(intent)
    assert evidence.state == "OPEN" and evidence.position.lot == Decimal("0.01")
    assert account.dashboard()["execution"]["positions"][0]["ticket"] == "9001"
    assert other.dashboard()["execution"]["positions"] == []
    assert account.post("/exec/kill", {"engaged": True}).status_code == 200
    assert client.get(f"{agent}/commands", headers=account.agent_headers()).json()["commands"] == []


def test_rejected_and_unknown_outcomes_never_become_a_phantom_fill(tmp_path):
    from app.platform.identity import Store

    now = NOW()
    commands = DemoCommands(Store(tmp_path / "db.sqlite").open, "b" * 32)
    approval = demo_bridge.DemoApproval(
        user_id="b" * 32, device_id="device-0123456789", account_binding=BINDING,
        broker_utc_offset_seconds=7200, review_id="offline-test-review",
        valid_until_utc=now+timedelta(hours=1), max_lot=Decimal("0.10"),
    )
    path = tmp_path / "state.json"
    path.write_text(json.dumps(state(now)))
    broker = Mt5DemoBroker(path, commands, approval, approval.device_id, NOW())
    intent = "MT5_DEMO:H1:SELL:2026-11-12T03:00:00+00:00"
    key = commands.queue(intent, {"comment": intent_comment(intent)}, now)
    assert broker.order_evidence(intent).state == "UNKNOWN"
    commands.receipt(key, receipt(key, 10006, NOW()))
    assert broker.order_evidence(intent).state == "ABSENT"
    with pytest.raises(ValueError, match="conflicting"):
        commands.receipt(key, receipt(key, 10009, NOW()))
    restarted_intent = "MT5_DEMO:M15:BUY:2026-11-12T03:15:00+00:00"
    commands.queue(restarted_intent, {"comment": intent_comment(restarted_intent)}, NOW())
    recovered = {"ticket": "9012", "intent_comment": intent_comment(restarted_intent),
                 "magic": VSIGNAL_MAGIC, "direction": "BUY", "lot": "0.02",
                 "entry": "2700.20", "sl": "2696.00", "tp": "2706.00",
                 "opened_utc": NOW().isoformat()}
    path.write_text(json.dumps(state(NOW(), positions_total=1, positions=[recovered])))
    after_restart = Mt5DemoBroker(path, commands, approval, approval.device_id, NOW())
    assert after_restart.order_evidence(restarted_intent).state == "OPEN"


def test_terminal_files_are_one_use_and_never_sent_by_default(tmp_path, monkeypatch):
    key = "c" * 64
    command = {"command_id": key, "expires_utc": (NOW()+timedelta(seconds=30)).isoformat(),
               "request": {"action": "TRADE_ACTION_DEAL", "symbol": "XAUUSD.m",
                           "volume": "0.02", "type": "ORDER_TYPE_BUY", "price": "2700.20",
                           "sl": "2696.00", "tp": "2706.00", "deviation": 20,
                           "magic": VSIGNAL_MAGIC, "comment": intent_comment("test"),
                           "type_filling": "ORDER_FILLING_IOC", "type_time": "ORDER_TIME_GTC"}}
    with pytest.raises(PermissionError):
        demo_terminal.write_command(tmp_path, command, binding=BINDING, login="123456")
    (tmp_path / f"VSignalDemoCommand_{key}.part").write_text("abandoned partial")
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    path = demo_terminal.write_command(tmp_path, command, binding=BINDING, login="123456")
    assert path.read_text().count("command_id=") == 1
    with pytest.raises(FileExistsError):
        demo_terminal.write_command(tmp_path, command, binding=BINDING, login="123456")
    receipt_file = tmp_path / f"{demo_terminal.RECEIPT_PREFIX}{key}.txt"
    receipt_file.write_text(f"command_id={key}\nretcode=10010\norder_ticket=123\n"
                            "deal_ticket=456\nposition_id=789\n")
    parsed = demo_terminal.receipt_from_file(receipt_file, NOW())
    assert parsed["state"] == "PARTIAL" and parsed["deal_ticket"] == "456"


def test_existing_risk_ledger_queues_once_and_recovers_after_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", True)
    now = NOW()
    platform = Store(tmp_path / "platform.sqlite")
    user_id = "d" * 32
    commands = DemoCommands(platform.open, user_id)
    approval = demo_bridge.DemoApproval(
        user_id=user_id, device_id="device-0123456789", account_binding=BINDING,
        broker_utc_offset_seconds=7200, review_id="offline-test-review",
        valid_until_utc=now+timedelta(hours=1), max_lot=Decimal("0.10"),
    )
    book = tmp_path / "book.json"
    book.write_text(json.dumps(state(now)))
    broker = Mt5DemoBroker(book, commands, approval, approval.device_id, NOW())
    from app.local_gold import Journal

    ledger = ExecStore(Journal(tmp_path / "journal.db", "M15").open)
    settings = ExecSettings(mode="MT5_DEMO", manual_lot=Decimal("0.02"),
                            lot_mode="MANUAL", max_spread=Decimal("0.50"))
    ledger.save_settings(settings)
    signal = ExecSignal(direction="BUY", bar_open_utc=completed_bar(now, "M15"),
                        entry=None, verification="VERIFIED", nonce="unique-demo-nonce")
    first = submit(store=ledger, broker=broker, settings=settings, signal=signal,
                   now=now, origin="AUTO")
    assert first["status"] == "UNCERTAIN", first
    assert len(commands.pending(NOW())) == 1
    repeated = submit(store=ledger, broker=broker, settings=settings, signal=signal,
                      now=now, origin="AUTO")
    assert repeated["status"] in ("BLOCKED", "DUPLICATE")
    assert len(commands.pending(NOW())) == 1
    intent = first["intent_id"]
    position = {"ticket": "98765", "intent_comment": intent_comment(intent),
                "magic": VSIGNAL_MAGIC, "direction": "BUY", "lot": "0.02",
                "entry": "2700.20", "sl": "2696.20", "tp": "2706.20",
                "opened_utc": NOW().isoformat()}
    book.write_text(json.dumps(state(NOW(), positions_total=1, positions=[position])))
    restarted = Mt5DemoBroker(book, commands, approval, approval.device_id, NOW())
    notes = reconcile(store=ledger, broker=restarted, now=NOW())
    assert any("confirmed open" in note for note in notes)
    assert ledger.orders(1)[0]["ticket"] == "98765"

    closed = {"position_id": "98765", "intent_comment": intent_comment(intent),
              "magic": VSIGNAL_MAGIC, "exit_price": "2706.20", "volume": "0.02",
              "exit_reason": "TP", "closed_utc": NOW().isoformat(),
              "gross": "12.00", "fees": "0.10"}
    book.write_text(json.dumps(state(NOW(), closed_deals=[closed])))
    settled = Mt5DemoBroker(book, commands, approval, approval.device_id, NOW())
    reconcile(store=ledger, broker=settled, now=NOW())
    assert ledger.orders(1)[0]["status"] == "CLOSED"
    assert performance(ledger)["MT5_DEMO"]["net"] == "11.90"


def test_mobile_file_requires_pairing_and_is_disabled_by_default(tmp_path, monkeypatch):
    digest, _ = mobile_id_record("ABCD1234")

    class Backend:
        def mobile_pending(self):
            return {"state": "READY", "id_hash": digest,
                    "alerts": [{"alert_id": 7, "message": "VSignal · M15 BUY verified"}]}

    bridge = demo_terminal.TerminalBridge(Backend(), tmp_path, BINDING, "123456",
                                          mobile_id="ABCD1234")
    bridge.tick()
    assert not (tmp_path / demo_terminal.MOBILE_FILE).exists()
    monkeypatch.setattr(demo_terminal, "HOST_MOBILE_SEND_AUTHORIZED", True)
    bridge._mobile()
    assert "alert_id=7" in (tmp_path / demo_terminal.MOBILE_FILE).read_text()
    other = demo_terminal.TerminalBridge(Backend(), tmp_path, BINDING, "123456",
                                         mobile_id="WRONG123")
    with pytest.raises(ValueError, match="differs"):
        other._mobile()
