"""Offline terminal protocol and platform lifecycle; never connects to MT5."""

from __future__ import annotations

import json
import re
import time
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from mt5 import demo_terminal

from app.api import platform as platform_api
from app.local_gold import ApprovedPolicy, completed_bar, policy_fingerprint
from app.local_gold_broker import BrokerUnavailable, ExecutionNotAuthorized
from app.local_gold_exec import ExecSettings, ExecSignal, ExecStore, performance, plan_entry, reconcile, submit
from app import local_gold_exec
from app.local_gold_mt5_exec import VSIGNAL_MAGIC, intent_comment
from app.platform import config, demo_bridge, pipeline
from app.platform.alerts import mobile_id_record
from app.platform.demo_bridge import (
    BrokerFirstExecutionApproval, DemoCommands, DemoSpec, DemoUatApproval,
    Mt5DemoBroker, uat_planned_max_loss,
)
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
                        "digits": 2, "point": "0.01", "commission_per_lot": "0",
                        "tick_size": "0.01", "execution_mode": 2,
                        "trade_allowed": True, "filling_flags": 3,
                        "stop_level_points": 1},
        "positions_total": 0, "positions": [], "pending_orders_total": 0,
        "history_complete": True,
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
        max_deviation_points=20, max_spread=Decimal("0.30"),
    )
    workspace.demo_approval_path().write_text(approval.model_dump_json())
    provision_session(workspace, principal.user_id, account.device)
    workspace.store().set_killed(False)
    return store, workspace, approval


def session_grant(*, paused: bool = False, minutes: int = 60):
    start = NOW() - timedelta(minutes=1)
    return demo_bridge.DemoSessionGrant(
        scope="DEMO_EXECUTION_SESSION", session_id="20261124T000000Z-0a1b2c3d",
        policy_review_id="owner-policy-review", user_id="a" * 32,
        device_id="device-host-0123456789",
        account_binding=BINDING, server="Monex-Demo", symbol="XAUUSD.m",
        valid_from_utc=start, valid_until_utc=start + timedelta(minutes=minutes),
        timeframes=("M15", "H1"), max_lot=Decimal("0.10"), max_concurrent=2,
        entries_paused=paused,
    )


def provision_session(workspace, user_id: str, device: str, *, paused: bool = False,
                      minutes: int = 60, start: datetime | None = None):
    """4B-2: the owner's policy and one native session grant, as the launcher writes them."""
    start = start or NOW() - timedelta(minutes=1)
    policy = demo_bridge.DemoExecutionPolicy(
        scope="DEMO_EXECUTION_POLICY", user_id=user_id, device_id=device,
        account_binding=BINDING, account_masked="****258", server="Monex-Demo",
        symbol="XAUUSD.m", broker_utc_offset_seconds=7200, review_id="owner-policy-review",
        valid_from_utc=NOW() - timedelta(days=1), valid_until_utc=NOW() + timedelta(days=7),
        timeframes=("M15", "H1"), max_lot=Decimal("0.10"), max_concurrent=2,
        max_deviation_points=20, max_spread=Decimal("0.30"), max_session_minutes=90,
        max_cash_loss_per_order=Decimal("100"), max_daily_loss=Decimal("200"),
        max_trades_per_day=10, max_exposure_lots=Decimal("0.20"),
    )
    grant = demo_bridge.DemoSessionGrant(
        scope="DEMO_EXECUTION_SESSION", session_id="20261124T000000Z-0a1b2c3d",
        policy_review_id=policy.review_id, user_id=user_id, device_id=device,
        account_binding=BINDING, server="Monex-Demo", symbol="XAUUSD.m",
        valid_from_utc=start, valid_until_utc=start + timedelta(minutes=minutes),
        timeframes=("M15", "H1"), max_lot=Decimal("0.10"), max_concurrent=2,
        entries_paused=paused,
    )
    for path, model in ((workspace.demo_execution_policy_path(), policy),
                        (workspace.demo_session_grant_path(), grant)):
        path.unlink(missing_ok=True)
        path.write_text(model.model_dump_json())
        path.chmod(0o600)
    return policy, grant


def receipt(command_id: str, code: int, now: datetime, **ids):
    name, outcome = demo_bridge.classify_retcode(code)
    return {"command_id": command_id, "state": outcome, "retcode": code,
            "retcode_name": name, "order_ticket": ids.get("order_ticket"),
            "deal_ticket": ids.get("deal_ticket"), "position_id": ids.get("position_id"),
            "observed_utc": now.isoformat()}


def test_demo_order_rules_fail_closed_without_broker_capabilities():
    spec = state(NOW())["symbol_spec"]
    assert demo_bridge.demo_order_rules(spec | {"filling_flags": 1})[0] == "ORDER_FILLING_FOK"
    assert demo_bridge.demo_order_rules(spec | {"filling_flags": 2})[0] == "ORDER_FILLING_IOC"
    with pytest.raises(BrokerUnavailable):
        demo_bridge.demo_order_rules(spec | {"filling_flags": 0})
    with pytest.raises(BrokerUnavailable):
        demo_bridge.demo_order_rules({key: value for key, value in spec.items()
                                      if key != "filling_flags"})
    for wrong in ({"execution_mode": 3}, {"tick_size": "0.015"},
                  {"tick_size": "0.001"}):
        with pytest.raises(BrokerUnavailable):
            demo_bridge.demo_order_rules(spec | wrong)


def test_new_owner_review_can_follow_expired_resolved_claim_but_never_replay(tmp_path):
    platform = Store(tmp_path / "platform.sqlite")
    commands = DemoCommands(platform.open, "a" * 32)
    now = NOW()
    request = {"uat_only": "1"}
    commands.queue("old-intent", request, now - timedelta(minutes=2),
                   review_id="old-review")
    with pytest.raises(BrokerUnavailable):
        commands.queue("replay", request, now, review_id="old-review")
    commands.queue("new-intent", request, now, review_id="fresh-review")
    with pytest.raises(BrokerUnavailable, match="in flight"):
        commands.queue("another-intent", request, now, review_id="another-review")


def test_legacy_owner_claim_is_preserved_when_new_review_is_allowed(tmp_path):
    platform = Store(tmp_path / "platform.sqlite")
    DemoCommands(platform.open, "a" * 32)
    with platform.open() as db:
        db.execute("INSERT INTO demo_uat_claims VALUES (?, ?, ?)",
                   ("a" * 32, "legacy-review", "resolved-intent"))
    commands = DemoCommands(platform.open, "a" * 32)
    with pytest.raises(BrokerUnavailable):
        commands.queue("replay", {"uat_only": "1"}, NOW(), review_id="legacy-review")
    commands.queue("fresh-intent", {"uat_only": "1"}, NOW(), review_id="fresh-review")


def test_standard_demo_commission_is_rounded_per_settled_side():
    spec = DemoSpec.model_validate(state(NOW())["symbol_spec"] | {
        "commission_per_lot": "1.00",
    })
    assert uat_planned_max_loss("BUY", Decimal("0.01"), Decimal("2700.20"),
                                Decimal("2696.20"), spec) == Decimal("4.22")
    assert uat_planned_max_loss("BUY", Decimal("0.05"), Decimal("2700.20"),
                                Decimal("2696.20"), spec) == Decimal("21.06")


def test_demo_routes_are_closed_by_default(account):
    account.enroll_agent()
    assert account.post("/exec/settings", {**account.dashboard()["execution"]["settings"],
                                           "mode": "MT5_DEMO"}).status_code == 403
    assert account.client.get("/api/platform/agent/demo/commands",
                              headers=account.agent_headers()).status_code == 403
    assert account.post("/exec/demo-uat/submit", {}).status_code == 403
    assert account.post("/exec/demo-smoke/submit", {}).status_code == 403


def test_disabled_execution_still_reads_bound_demo_account(account, deployment, monkeypatch):
    store, workspace, _ = setup(account, deployment, monkeypatch)
    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", False)
    ledger = workspace.store()
    ledger.set_connection({"kind": "MT5_LOCAL"})
    workspace.demo_state_path().write_text(json.dumps(state(NOW())))
    broker = pipeline.broker_for(workspace, ledger, workspace.ledger_journal(), store)
    assert broker.account().login_masked == "****123"
    assert ledger.settings().mode == "DISABLED"
    assert account.dashboard()["execution"]["account"]["login_masked"] == "****123"
    assert account.dashboard()["execution"]["connected_account"]["login_masked"] == "****123"
    with store.open() as db:
        db.execute("UPDATE agents SET last_seen=NULL WHERE user_id=?", (workspace.user_id,))
    with pytest.raises(BrokerUnavailable, match="not reporting"):
        pipeline.broker_for(workspace, ledger, workspace.ledger_journal(), store)


def test_broker_first_paper_controls_bind_account_and_revoke(account, second_account, deployment,
                                                             monkeypatch):
    store, workspace, _ = setup(account, deployment, monkeypatch)
    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", False)
    monkeypatch.setenv(pipeline.MARKET_DATA_ENV, pipeline.BROKER)
    assert account.post("/exec/connect", {"kind": "MT5_LOCAL"}).status_code == 200
    workspace.demo_state_path().write_text(json.dumps(state(NOW())))
    body = {**account.dashboard()["execution"]["settings"], "mode": "SIMULATED",
            "auto_timeframes": ["M15", "H1"]}
    assert account.post("/exec/settings", body).status_code == 200
    assert account.post("/exec/control", {"action": "START"}).status_code == 403
    approved = BrokerFirstExecutionApproval(
        user_id=workspace.user_id, device_id=account.device, account_masked="****123",
        server="Monex-Demo", symbol="XAUUSD.m", timeframes=("M15", "H1"),
        target="SIMULATED", review_id="phase3-offline-review",
        valid_from_utc=NOW()-timedelta(minutes=1),
        valid_until_utc=NOW()+timedelta(hours=1),
        max_lot=Decimal("0.10"), max_concurrent=2,
    )
    workspace.broker_first_execution_path().write_text(approved.model_dump_json())
    assert account.post("/exec/control", {"action": "START"}).json()["execution"]["settings"]["auto_execute"]
    own = account.dashboard()["execution"]
    assert own["account"]["provenance"] == "SIMULATED"
    assert own["connected_account"]["login_masked"] == "****123"
    assert second_account.dashboard()["execution"]["connected_account"] is None
    assert account.post("/exec/control", {"action": "PAUSE"}).json()["execution"]["settings"]["auto_execute"] is False
    assert account.post("/exec/control", {"action": "STOP"}).json()["execution"]["settings"]["mode"] == "DISABLED"
    workspace.broker_first_execution_path().write_text(approved.model_copy(update={
        "valid_from_utc": NOW()-timedelta(hours=2),
        "valid_until_utc": NOW()-timedelta(hours=1),
    }).model_dump_json())
    assert account.post("/exec/settings", body).status_code == 200
    assert account.post("/exec/control", {"action": "START"}).status_code == 403
    assert account.post("/exec/kill", {"engaged": True}).status_code == 200
    assert account.post("/exec/control", {"action": "START"}).status_code == 403


def test_smoke_preview_and_one_use_transport_stay_separate_from_ai(
    account, second_account, deployment, monkeypatch, tmp_path,
):
    store, workspace, base = setup(account, deployment, monkeypatch)
    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", False)
    monkeypatch.setattr(local_gold_exec, "in_session", lambda *_: True)
    now = NOW()
    book = state(now)
    book["symbol_spec"]["commission_per_lot"] = "1.00"
    book["symbol_spec"]["filling_flags"] = 1
    workspace.demo_state_path().write_text(json.dumps(book))
    ledger = workspace.store()
    ledger.set_connection({"kind": "MT5_LOCAL"})
    ledger.save_settings(ExecSettings(mode="DISABLED", auto_execute=False,
                                      lot_mode="MANUAL", manual_lot=Decimal("0.01"),
                                      max_exposure_lots=Decimal("0.01"),
                                      max_spread=Decimal("0.30"), max_trades_per_day=1))
    preview = account.post("/exec/demo-smoke/preview", {"side": "BUY"})
    assert preview.status_code == 200, preview.text
    payload = preview.json()
    assert payload["origin"] == "DEMO_TRANSPORT_SMOKE" and payload["ai_generated"] is False
    assert payload["ready"] is True and payload["lot"] == "0.01"
    assert payload["commission"] == "0.02" and payload["max_cash_loss"] == "4.42"
    assert payload["reference_status"] == "NOT_APPLICABLE_TRANSPORT_SMOKE"
    assert second_account.post("/exec/demo-smoke/preview", {"side": "BUY"}).status_code == 409
    assert account.post("/exec/demo-smoke/submit").status_code == 403
    approval = demo_bridge.DemoSmokeApproval(
        user_id=workspace.user_id, device_id=account.device, account_binding=BINDING,
        account_masked=payload["account_masked"], server="Monex-Demo", symbol="XAUUSD.m",
        review_id="owner-smoke-offline-001", preview_nonce=payload["preview_nonce"],
        side="BUY", entry_quote=Decimal(payload["entry_quote"]),
        lot=Decimal(payload["lot"]), sl=Decimal(payload["sl"]), tp=Decimal(payload["tp"]),
        commission=Decimal(payload["commission"]),
        max_cash_loss=Decimal(payload["max_cash_loss"]), max_spread=Decimal("0.30"),
        max_deviation_points=payload["max_deviation_points"],
        preview_issued_at_utc=datetime.fromisoformat(payload["preview_issued_at_utc"]),
        issued_at_utc=NOW(), valid_until_utc=NOW()+timedelta(seconds=45),
    )
    workspace.demo_smoke_approval_path().write_text(approval.model_dump_json())
    workspace.demo_smoke_approval_path().chmod(0o600)
    monkeypatch.setattr(demo_bridge, "DEMO_SMOKE_SEND_REVIEW_ID", approval.review_id)
    ledger.set_killed(True)
    assert account.post("/exec/demo-smoke/submit").status_code == 409
    assert ledger.orders() == []
    ledger.set_killed(False)
    workspace.demo_state_path().write_text(json.dumps(state(
        NOW(), bid="2700.21", ask="2700.41", symbol_spec=book["symbol_spec"])))
    assert account.post("/exec/demo-smoke/submit").status_code == 409
    assert ledger.orders() == []
    workspace.demo_state_path().write_text(json.dumps(state(
        NOW(), bid="2700.15", ask="2700.35", symbol_spec=book["symbol_spec"])))
    sent = account.post("/exec/demo-smoke/submit")
    assert sent.status_code == 200, sent.text
    assert sent.json()["outcome"]["status"] == "UNCERTAIN"
    assert ledger.orders()[0]["origin"] == "DEMO_TRANSPORT_SMOKE"
    assert performance(ledger) == {}
    commands = DemoCommands(store.open, workspace.user_id)
    pending = commands.pending(NOW())
    assert len(pending) == 1 and pending[0]["request"]["smoke_only"] == "1"
    assert pending[0]["request"]["type_filling"] == "ORDER_FILLING_FOK"
    assert pending[0]["request"]["price"] == "2700.35"
    assert pending[0]["request"]["deviation"] == 20
    assert pending[0]["request"]["max_cash_loss"] == "4.42"
    assert datetime.fromisoformat(pending[0]["expires_utc"]) <= approval.valid_until_utc
    ledger.set_killed(True)
    assert not account.client.get("/api/platform/agent/demo/commands",
                                  headers=account.agent_headers()).json()["commands"]
    ledger.set_killed(False)
    assert account.client.get("/api/platform/agent/demo/commands",
                              headers=account.agent_headers()).json()["commands"]
    workspace.demo_state_path().write_text(json.dumps(state(
        NOW(), tick_at_utc=(NOW()-timedelta(seconds=2)).isoformat(),
        symbol_spec=book["symbol_spec"])))
    assert account.client.get("/api/platform/agent/demo/commands",
                              headers=account.agent_headers()).json()["commands"]
    workspace.demo_state_path().write_text(json.dumps(state(
        NOW(), tick_at_utc=(NOW()-timedelta(seconds=7)).isoformat(),
        symbol_spec=book["symbol_spec"])))
    assert not account.client.get("/api/platform/agent/demo/commands",
                                  headers=account.agent_headers()).json()["commands"]
    workspace.demo_state_path().write_text(json.dumps(state(
        NOW(), bid="2700.01", ask="2700.21", symbol_spec=book["symbol_spec"])))
    assert account.client.get("/api/platform/agent/demo/commands",
                              headers=account.agent_headers()).json()["commands"]
    workspace.demo_state_path().write_text(json.dumps(state(
        NOW(), bid="2700.34", ask="2700.54", symbol_spec=book["symbol_spec"])))
    assert account.client.get("/api/platform/agent/demo/commands",
                              headers=account.agent_headers()).json()["commands"]
    workspace.demo_state_path().write_text(json.dumps(state(
        NOW(), bid="2700.36", ask="2700.56", symbol_spec=book["symbol_spec"])))
    assert not account.client.get("/api/platform/agent/demo/commands",
                                  headers=account.agent_headers()).json()["commands"]
    workspace.demo_state_path().write_text(json.dumps(book))
    with pytest.raises(PermissionError):
        demo_terminal.write_command(tmp_path, pending[0], binding=BINDING, login="1234")
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_SMOKE_REVIEW_ID", approval.review_id)
    command_file = demo_terminal.write_command(tmp_path, pending[0], binding=BINDING,
                                               login="1234")
    assert b"smoke_only=1" in command_file.read_bytes()
    assert b"type_filling=ORDER_FILLING_FOK" in command_file.read_bytes()
    again = account.post("/exec/demo-smoke/submit")
    assert again.status_code == 409
    assert len(commands.pending(NOW())) == 1
    commands.receipt(pending[0]["command_id"], receipt(pending[0]["command_id"], 10012, NOW()))
    workspace.demo_state_path().write_text(json.dumps(state(NOW(), symbol_spec=book["symbol_spec"])))
    broker = Mt5DemoBroker(workspace.demo_state_path(), commands, base, account.device, NOW(),
                           smoke_approval=approval)
    assert broker.order_evidence(ledger.orders()[0]["intent_id"]).state == "UNKNOWN"
    assert len(commands.pending(NOW())) == 0
    ledger.mark(ledger.orders()[0]["intent_id"], status="CLOSED", net="2.00")
    assert performance(ledger) == {}
    assert platform_api._performance(workspace)["by_timeframe"]["M15"]["closed_trades"] == 0


def test_smoke_refuses_stale_book_unreviewed_fee_or_pending_order(
    account, deployment, monkeypatch,
):
    _, workspace, _ = setup(account, deployment, monkeypatch)
    workspace.store().set_connection({"kind": "MT5_LOCAL"})
    for document in (
        state(NOW()-timedelta(minutes=1)),
        state(NOW()),
        state(NOW(), pending_orders_total=1),
    ):
        if document["pending_orders_total"]:
            document["symbol_spec"]["commission_per_lot"] = "1.00"
        workspace.demo_state_path().write_text(json.dumps(document))
        assert account.post("/exec/demo-smoke/preview", {"side": "SELL"}).status_code == 409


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


def test_relayed_moving_quote_passes_only_within_approved_bound(
    account, deployment, monkeypatch, tmp_path,
):
    store, workspace, approval = setup(account, deployment, monkeypatch)

    class Backend:
        def demo_state(self, raw):
            workspace.demo_state_path().write_bytes(raw)

    bridge = demo_terminal.TerminalBridge(Backend(), tmp_path, BINDING, "123456")
    state_file = tmp_path / demo_terminal.STATE_FILE
    state_file.write_text(json.dumps(state(NOW(), bid="2700.00", ask="2700.20")))
    bridge.refresh_state()
    # The next EA publication moves the bid, while the plan reference stays fixed.
    state_file.write_text(json.dumps(state(NOW(), bid="2700.80", ask="2701.00")))
    bridge.refresh_state()
    commands = DemoCommands(store.open, workspace.user_id)
    broker = Mt5DemoBroker(workspace.demo_state_path(), commands, approval,
                           account.device, NOW())
    with pytest.raises(ExecutionNotAuthorized, match="price movement"):
        broker.order_send(intent_id="too-far", direction="SELL", lot=Decimal("0.01"),
                          sl=Decimal("2704.80"), tp=Decimal("2694.80"),
                          reference_price=Decimal("2700.00"))
    assert commands.for_intent("too-far") is None
    # A plan whose reference remains within its own broker-point allowance queues once.
    ack = broker.order_send(intent_id="within-bound", direction="SELL",
                            lot=Decimal("0.01"), sl=Decimal("2704.80"),
                            tp=Decimal("2694.80"), reference_price=Decimal("2700.70"))
    assert ack.retcode == "QUEUED_UNCONFIRMED"
    assert commands.for_intent("within-bound") is not None


def test_one_order_uat_is_bound_flat_and_not_replayable(account, deployment, monkeypatch, tmp_path):
    store, workspace, base = setup(account, deployment, monkeypatch)
    now = NOW()
    workspace.demo_state_path().write_text(json.dumps(state(now)))
    commands = DemoCommands(store.open, workspace.user_id)
    bar = completed_bar(now, "M15")
    approved = DemoUatApproval(
        user_id=workspace.user_id, device_id=account.device, account_binding=BINDING,
        account_masked="****123", server="Monex-Demo", symbol="XAUUSD.m",
        review_id="one-order-offline-test", timeframe="M15", bar_open_utc=bar,
        evidence_nonce="a" * 32, policy_fingerprint="b" * 64,
        side="BUY", canonical_entry=Decimal("2700.10"),
        entry_quote=Decimal("2700.20"), lot=Decimal("0.01"),
        sl=Decimal("2696"), tp=Decimal("2706"), max_cash_loss=Decimal("5"),
        max_exposure_lots=Decimal("0.01"), max_spread=Decimal("0.30"),
        issued_at_utc=now-timedelta(seconds=1),
        valid_until_utc=now+timedelta(minutes=1),
    )
    broker = Mt5DemoBroker(workspace.demo_state_path(), commands, base, account.device,
                           now, approved)
    intent = f"MT5_DEMO:M15:BUY:{bar.isoformat()}"
    signal = ExecSignal("BUY", bar, Decimal("2700.10"), "MISMATCH", "a" * 32)
    settings = ExecSettings(mode="MT5_DEMO", lot_mode="MANUAL", manual_lot=Decimal("0.01"))
    ordinary = plan_entry(store=workspace.store(), broker=broker, settings=settings,
                          signal=signal, now=now, positions=())
    uat_plan = plan_entry(store=workspace.store(), broker=broker, settings=settings,
                          signal=signal, now=now, positions=(), demo_uat=True)
    assert next(g.state for g in ordinary.gates if g.name == "Execution eligibility") == "BLOCK"
    assert next(g.state for g in uat_plan.gates if g.name == "Demo-only UAT evidence") == "PASS"
    # The ordinary Demo capability alone never sends a legacy UAT order.
    with pytest.raises(ExecutionNotAuthorized, match="not authorized"):
        broker.order_send(intent_id=intent, direction="BUY", lot=Decimal("0.01"),
                          sl=Decimal("2696"), tp=Decimal("2706"))
    assert commands.for_intent(intent) is None
    monkeypatch.setattr(demo_bridge, "DEMO_UAT_SEND_REVIEW_ID", approved.review_id)
    ack = broker.order_send(intent_id=intent, direction="BUY", lot=Decimal("0.01"),
                            sl=Decimal("2696"), tp=Decimal("2706"))
    assert ack.retcode == "QUEUED_UNCONFIRMED"
    assert commands.for_intent(intent)["request"]["uat_only"] == "1"
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    for named in ("", "another-review-id"):
        monkeypatch.setattr(demo_terminal, "HOST_DEMO_UAT_REVIEW_ID", named)
        with pytest.raises(PermissionError):
            demo_terminal.write_command(tmp_path, commands.pending(NOW())[0],
                                        binding=BINDING, login="123456")
    assert not (tmp_path / demo_terminal.COMMAND_FILE).exists()
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_UAT_REVIEW_ID", approved.review_id)
    path = demo_terminal.write_command(tmp_path, commands.pending(NOW())[0],
                                       binding=BINDING, login="1234")
    assert b"uat_only=1" in path.read_bytes()
    policy = ApprovedPolicy(
        approval_id="offline-uat-policy", source_rights_id="offline-only",
        utc_dst_proof_id="offline-only", chart_price_basis="BID",
        reference_price_basis="BID", reference_basis_proof_id="offline-only",
        broker_utc_offset_seconds=7200,
        valid_from_utc=now-timedelta(hours=1), valid_until_utc=now+timedelta(hours=1),
        max_bridge_lag_seconds=1, max_quote_age_seconds=5,
        max_bar_age_seconds=120, max_reference_age_seconds=120,
        max_price_delta=Decimal("0.50"), alert_expiry_seconds=60,
        cooldown_seconds=0, max_monitor_gap_seconds=1200,
    )
    workspace.policy_path("M15").write_text(policy.model_dump_json())
    approved = approved.model_copy(update={"policy_fingerprint": policy_fingerprint(policy)})
    workspace.demo_uat_approval_path().write_text(approved.model_dump_json())
    workspace.demo_uat_approval_path().chmod(0o600)
    ledger = workspace.store()
    ledger.set_connection({"kind": "MT5_LOCAL"})
    ledger.save_settings(settings)
    delivered = account.client.get("/api/platform/agent/demo/commands",
                                   headers=account.agent_headers()).json()
    assert delivered["state"] == "READY" and len(delivered["commands"]) == 1
    workspace.demo_state_path().write_text(json.dumps(state(NOW(), pending_orders_total=1)))
    occupied = account.client.get("/api/platform/agent/demo/commands",
                                  headers=account.agent_headers()).json()
    assert occupied["commands"] == []
    workspace.demo_state_path().write_text(json.dumps(state(NOW())))
    workspace.demo_uat_approval_path().unlink()
    revoked = account.client.get("/api/platform/agent/demo/commands",
                                 headers=account.agent_headers()).json()
    assert revoked["commands"] == []
    with pytest.raises(BrokerUnavailable, match="already exists"):
        Mt5DemoBroker(workspace.demo_state_path(), DemoCommands(store.open, workspace.user_id),
                      base, account.device, NOW(), approved).order_send(
            intent_id=intent, direction="BUY", lot=Decimal("0.01"),
            sl=Decimal("2696"), tp=Decimal("2706"))
    with pytest.raises(BrokerUnavailable, match="in flight"):
        DemoCommands(store.open, workspace.user_id).queue(
            "MT5_DEMO:H1:BUY:another-bar", {"uat_only": "1"}, NOW(),
            review_id="different-offline-review",
        )
    with pytest.raises(ExecutionNotAuthorized):
        broker.order_send(intent_id=intent, direction="SELL", lot=Decimal("0.01"),
                          sl=Decimal("2704"), tp=Decimal("2694"))
    with pytest.raises(ExecutionNotAuthorized, match="not bound and flat"):
        Mt5DemoBroker(workspace.demo_state_path(), commands, base, account.device,
                      NOW(), approved.model_copy(update={"user_id": "f" * 32}))
    workspace.demo_state_path().write_text(json.dumps(state(NOW(), pending_orders_total=1)))
    with pytest.raises(ExecutionNotAuthorized, match="not bound and flat"):
        Mt5DemoBroker(workspace.demo_state_path(), commands, base, account.device,
                      NOW(), approved)


def test_owner_uat_submit_queues_once_without_broker_fill(account, deployment, monkeypatch):
    store, workspace, base = setup(account, deployment, monkeypatch)
    monkeypatch.setattr(demo_bridge, "DEMO_UAT_SEND_REVIEW_ID", "one-order-route-test")
    now = NOW()
    workspace.demo_state_path().write_text(json.dumps(state(now)))
    ledger = workspace.store()
    ledger.set_connection({"kind": "MT5_LOCAL"})
    settings = ExecSettings(mode="MT5_DEMO", lot_mode="MANUAL", manual_lot=Decimal("0.01"),
                            sl_distance=Decimal("4.20"), tp_distance=Decimal("5.80"),
                            max_spread=Decimal("0.30"), max_trades_per_day=1)
    ledger.save_settings(settings)
    broker = Mt5DemoBroker(workspace.demo_state_path(), DemoCommands(store.open, workspace.user_id),
                           base, account.device, now)
    bar = completed_bar(now, "M15")
    signal = ExecSignal("BUY", bar, Decimal("2700.10"), "MISMATCH", "c" * 32)
    plan = plan_entry(store=ledger, broker=broker, settings=settings, signal=signal,
                      now=now, positions=(), demo_uat=True)
    assert plan.allowed and plan.lot == Decimal("0.01")
    with pytest.raises(ExecutionNotAuthorized, match="one-order Demo UAT approval"):
        submit(store=ledger, broker=broker, settings=settings, signal=signal,
               now=now, demo_uat=True)
    assert ledger.orders() == []
    approved = DemoUatApproval(
        user_id=workspace.user_id, device_id=account.device, account_binding=BINDING,
        account_masked="****123", server="Monex-Demo", symbol="XAUUSD.m",
        review_id="one-order-route-test", timeframe="M15", bar_open_utc=bar,
        evidence_nonce="c" * 32, policy_fingerprint="d" * 64,
        side="BUY", canonical_entry=Decimal("2700.10"),
        entry_quote=Decimal("2700.20"), lot=plan.lot, sl=plan.sl, tp=plan.tp,
        max_cash_loss=uat_planned_max_loss(
            "BUY", plan.lot, Decimal("2700.20"), plan.sl,
            DemoSpec.model_validate(state(now)["symbol_spec"]),
        ),
        max_exposure_lots=plan.lot, max_spread=Decimal("0.30"),
        issued_at_utc=now-timedelta(seconds=1), valid_until_utc=now+timedelta(minutes=1),
    )
    workspace.demo_uat_approval_path().write_text(approved.model_dump_json())
    workspace.demo_uat_approval_path().chmod(0o600)
    payload = {key: value.isoformat() if isinstance(value, datetime) else str(value)
               for key, value in approved.model_dump(mode="python").items()
               if key not in ("review_id", "issued_at_utc", "valid_until_utc")}
    monkeypatch.setattr(platform_api, "_demo_uat_preview",
                        lambda *_args: (ledger, broker, signal, plan, payload))
    ledger.set_killed(True)
    blocked = account.post("/exec/demo-uat/submit", {})
    assert blocked.status_code == 200 and blocked.json()["outcome"]["status"] == "BLOCKED"
    assert DemoCommands(store.open, workspace.user_id).pending(NOW()) == []
    ledger.set_killed(False)
    first = account.post("/exec/demo-uat/submit", {})
    assert first.status_code == 200, first.text
    assert first.json()["outcome"]["status"] == "UNCERTAIN"
    assert len(DemoCommands(store.open, workspace.user_id).pending(NOW())) == 1
    second = account.post("/exec/demo-uat/submit", {})
    assert second.status_code == 200
    assert len(DemoCommands(store.open, workspace.user_id).pending(NOW())) == 1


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
                                           "auto_execute": True,
                                           "max_exposure_lots": "0.20"}).status_code == 200
    pending = client.get(f"{agent}/commands", headers=account.agent_headers()).json()
    # A command queued outside the execution ledger never reaches the host.
    assert pending["commands"] == []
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
        max_deviation_points=20, max_spread=Decimal("0.30"),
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


def test_owned_position_manual_close_reconciles_without_false_sl_reentry(tmp_path):
    now = NOW()
    commands = DemoCommands(Store(tmp_path / "platform.sqlite").open, "b" * 32)
    approval = demo_bridge.DemoApproval(
        user_id="b" * 32, device_id="device-0123456789", account_binding=BINDING,
        broker_utc_offset_seconds=7200, review_id="manual-close-review",
        valid_until_utc=now + timedelta(hours=1), max_lot=Decimal("0.10"),
        max_deviation_points=20, max_spread=Decimal("0.30"),
    )
    intent = "MT5_DEMO:SMOKE:SELL:2026-11-19T05:13:00+00:00"
    commands.queue(intent, {"comment": intent_comment(intent)}, now)
    path = tmp_path / "book.json"
    path.write_text(json.dumps(state(now, closed_deals=[{
        "position_id": "110963412", "intent_comment": intent_comment(intent),
        "magic": VSIGNAL_MAGIC, "exit_price": "3729.05", "volume": "0.01",
        "exit_reason": "OTHER", "closed_utc": now.isoformat(),
        "gross": "-0.25", "fees": "0.01",
    }])))
    evidence = Mt5DemoBroker(path, commands, approval, approval.device_id, NOW()).order_evidence(intent)
    assert evidence.state == "CLOSED" and evidence.deal is not None
    assert evidence.deal.exit_reason == "OTHER" and evidence.deal.ticket == "110963412"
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
                           "max_spread": "0.30", "max_cash_loss": "4.42",
                           "execution_mode": "2", "tick_size": "0.01",
                           "magic": VSIGNAL_MAGIC, "comment": intent_comment("test"),
                           "type_filling": "ORDER_FILLING_IOC", "type_time": "ORDER_TIME_GTC"}}
    with pytest.raises(PermissionError):
        demo_terminal.write_command(tmp_path, command, binding=BINDING, login="123456")
    (tmp_path / f"VSignalDemoCommand_{key}.part").write_text("abandoned partial")
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    # 4B-2: the static capability alone is not enough without a native session.
    with pytest.raises(PermissionError):
        demo_terminal.write_command(tmp_path, command, binding=BINDING, login="123456")
    grant = session_grant()
    command["session_id"] = grant.session_id
    path = demo_terminal.write_command(tmp_path, command, binding=BINDING, login="123456",
                                       grant=grant)
    assert path.read_text().count("command_id=") == 1
    assert f"session_id={grant.session_id}" in path.read_text()
    with pytest.raises(FileExistsError):
        demo_terminal.write_command(tmp_path, command, binding=BINDING, login="123456",
                                    grant=grant)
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
        max_deviation_points=20, max_spread=Decimal("0.30"),
    )
    book = tmp_path / "book.json"
    book.write_text(json.dumps(state(now)))
    broker = Mt5DemoBroker(book, commands, approval, approval.device_id, NOW())
    from app.local_gold import Journal

    ledger = ExecStore(Journal(tmp_path / "journal.db", "M15").open)
    ledger.set_killed(False)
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
              "exit_reason": "TIME_LIMIT", "closed_utc": NOW().isoformat(),
              "gross": "12.00", "fees": "0.10"}
    book.write_text(json.dumps(state(NOW(), closed_deals=[closed])))
    settled = Mt5DemoBroker(book, commands, approval, approval.device_id, NOW())
    reconcile(store=ledger, broker=settled, now=NOW())
    assert ledger.orders(1)[0]["status"] == "CLOSED"
    assert ledger.orders(1)[0]["exit_reason"] == "TIME_LIMIT"
    assert performance(ledger)["MT5_DEMO"]["net"] == "11.90"


def test_timed_close_command_targets_only_its_owned_demo_ticket(tmp_path, monkeypatch):
    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", True)
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    now = NOW()
    commands = DemoCommands(Store(tmp_path / "platform.sqlite").open, "d" * 32)
    approval = demo_bridge.DemoApproval(
        user_id="d" * 32, device_id="device-0123456789", account_binding=BINDING,
        broker_utc_offset_seconds=7200, review_id="offline-timed-close",
        valid_until_utc=now+timedelta(hours=1), max_lot=Decimal("0.10"),
        max_deviation_points=20, max_spread=Decimal("0.30"),
    )
    intent = "MT5_DEMO:M15:BUY:2026-11-17T01:00:00+00:00"
    commands.queue(intent, {"comment": intent_comment(intent)}, now)
    own = {"ticket": "98765", "intent_comment": intent_comment(intent),
           "magic": VSIGNAL_MAGIC, "direction": "BUY", "lot": "0.02",
           "entry": "2700.20", "sl": "2696.20", "tp": "2706.20",
           "opened_utc": (now-timedelta(hours=25)).isoformat()}
    foreign = {**own, "ticket": "12345", "magic": 12345,
               "intent_comment": "VSG:0000000000000000"}
    book = tmp_path / "book.json"
    book.write_text(json.dumps(state(now, positions_total=2, positions=[own, foreign])))
    broker = Mt5DemoBroker(book, commands, approval, approval.device_id, now)
    with pytest.raises(BrokerUnavailable, match="no eligible"):
        broker.close_owned("foreign-intent", now)
    broker.close_owned(intent, now)
    broker.close_owned(intent, now)
    pending = commands.pending(now)
    assert len(pending) == 2  # entry identity plus exactly one timed close
    close = next(row for row in pending if row["request"].get("close_only") == "1")
    assert close["request"]["position"] == "98765"
    assert close["request"]["comment"] == intent_comment(intent)
    grant = session_grant(paused=True)  # a paused session still delivers protective closes
    close["session_id"] = grant.session_id
    path = demo_terminal.write_command(tmp_path, close, binding=BINDING, login="1234",
                                       grant=grant)
    assert b"close_only=1" in path.read_bytes()
    assert b"position=98765" in path.read_bytes()


def test_mobile_file_requires_pairing_and_is_disabled_by_default(tmp_path, monkeypatch):
    digest, _ = mobile_id_record("ABCD1234")
    pairing = "ab" * 16

    class Backend:
        device = "device-0123456789"
        valid, expires, leases, receipts, answer = True, 300, 0, [], "FAILED_NO_RETRY"

        def demo_state(self, _raw):
            pass

        def mobile_status(self):
            return {"state": "READY", "id_hash": digest, "pairing_id": pairing}

        def mobile_lease(self, presented):
            assert presented == pairing
            self.leases += 1
            return {"alerts": [{"alert_id": 7, "attempt": 1, "pairing_id": pairing,
                                "expires_epoch": int(time.time()) + self.expires,
                                "message": "VSignal · M15 BUY verified"}]}

        def mobile_validate(self, document):
            assert document == {"alert_id": 7, "attempt": 1, "pairing_id": pairing}
            return {"valid": self.valid}

        def mobile_receipt(self, document):
            self.receipts.append(document)
            return {"state": self.answer}

    backend = Backend()
    alert = tmp_path / demo_terminal.MOBILE_FILE
    local = tmp_path / "state"
    local.mkdir()
    session = local / "demo-execution-session.json"

    def make():
        return demo_terminal.TerminalBridge(backend, tmp_path, BINDING, "123456",
                                            mobile_state=local, session_path=session)

    def hand(identifier):
        (local / "mobile-id").write_text(identifier)
        (local / "mobile-id").chmod(0o600)

    def grant(**values):
        body = dict(scope="MOBILE_TEST_ONLY", grant_id="ef" * 16, review_id="review-0001",
                    user_id="a" * 32, device_id=backend.device, account_binding=BINDING,
                    account_masked="****123", max_messages=1,
                    valid_from_utc=(NOW() - timedelta(minutes=1)).isoformat(),
                    valid_until_utc=(NOW() + timedelta(minutes=20)).isoformat())
        body.update(values)
        path = local / "mobile-test-grant.json"
        path.write_text(json.dumps(body))
        path.chmod(0o600)

    bridge = make()
    grant()
    (tmp_path / demo_terminal.STATE_FILE).write_text(json.dumps(state(NOW())))
    bridge.tick()
    assert not alert.exists() and backend.leases == 0
    monkeypatch.setattr(demo_terminal, "HOST_MOBILE_SEND_AUTHORIZED", True)
    # No ID, no lease. A handed ID is taken once, deleted, and forgotten with the grant.
    bridge._mobile()
    assert backend.leases == 0
    hand("ABCD1234")
    for refuse in ({"valid_until_utc": (NOW() - timedelta(seconds=1)).isoformat()},
                   {"account_binding": "0" * 32}, {"device_id": "another-device-0000"},
                   {"user_id": "x"}):
        grant(**refuse)
        hand("ABCD1234")
        bridge._mobile()
        assert bridge.mobile_id == "" and not (local / "mobile-id").exists()
    grant()
    for order in ("HOST_DEMO_COMMAND_AUTHORIZED", "HOST_DEMO_SMOKE_REVIEW_ID",
                  "HOST_DEMO_UAT_REVIEW_ID"):
        with monkeypatch.context() as patch:
            patch.setattr(demo_terminal, order, "x")
            hand("ABCD1234")
            bridge._mobile()
        assert bridge.mobile_id == ""
    session.write_text("{}")
    hand("ABCD1234")
    bridge._mobile()
    assert bridge.mobile_id == "" and backend.leases == 0
    session.unlink()
    # A wrong handset ID costs no lease, and its fault never reaches the order path.
    other = make()
    hand("WRONG123")
    with pytest.raises(ValueError, match="differs"):
        other._mobile()
    other._mobile_pass()
    assert backend.leases == 0
    hand("ABCD1234")
    bridge._mobile()
    assert not (local / "mobile-id").exists()
    body = alert.read_text()
    assert all(part in body for part in (
        "alert_id=7", f"pairing_id={pairing}", f"account_binding={BINDING}", "expires_epoch="))
    # Holding a message only checks it; a restarted host does the same.
    for holder in (bridge, make()):
        holder._mobile()
    assert alert.exists() and backend.leases == 1
    # The terminal's answer is relayed once and the message is withdrawn.
    key = f"7_1_{pairing}"
    receipt = tmp_path / f"{demo_terminal.MOBILE_RECEIPT_PREFIX}{key}.txt"
    content = (f"alert_id=7\r\nattempt=1\r\npairing_id={pairing}\r\n"
               "accepted=0\r\ncode=4518\r\n").encode()
    receipt.write_bytes(content)
    bridge._mobile_receipts()
    assert backend.receipts == [{"alert_id": 7, "attempt": 1, "pairing_id": pairing,
                                 "accepted": False, "code": 4518}]
    assert not receipt.exists() and not alert.exists()
    # A refused or unreadable answer is set aside and cannot block or be reused.
    backend.answer = "REFUSED"
    receipt.write_bytes(content)
    (tmp_path / f"{demo_terminal.MOBILE_RECEIPT_PREFIX}8_1.txt").write_bytes(b"old format")
    bridge._mobile_receipts()
    bridge._mobile_receipts()
    assert len(backend.receipts) == 2 and len(list(tmp_path.glob("*.refused"))) == 2
    # Refused before the terminal could see it: reported as certainly not sent.
    backend.valid = False
    bridge._mobile()
    assert not alert.exists() and backend.receipts[-1]["code"] == 90002
    assert list(tmp_path.glob("*.part")) == []
    # Revoked, expired, foreign, earlier-format or unauthorized files do not survive.
    backend.valid = True
    for spoil in (lambda: setattr(backend, "valid", False),
                  lambda: alert.write_text(body.replace(BINDING, "0" * 32)),
                  lambda: alert.write_text("alert_id=7\r\nmessage=VSignal old\r\n"),
                  lambda: alert.write_text(re.sub(r"expires_epoch=\d+", "expires_epoch=1", body)),
                  lambda: monkeypatch.setattr(
                      demo_terminal, "HOST_MOBILE_SEND_AUTHORIZED", False)):
        backend.valid = True
        bridge._mobile()
        assert alert.exists()
        leases = backend.leases
        spoil()
        bridge._mobile()
        assert not alert.exists() and backend.leases == leases


def test_the_host_offers_one_message_per_grant_across_restarts(tmp_path, monkeypatch):
    monkeypatch.setattr(demo_terminal, "HOST_MOBILE_SEND_AUTHORIZED", True)
    bridge = demo_terminal.TerminalBridge(None, tmp_path, BINDING, "123456",
                                          mobile_state=tmp_path)
    from types import SimpleNamespace

    one = SimpleNamespace(scope="MOBILE_TEST_ONLY", grant_id="ef" * 16, max_messages=1)
    many = SimpleNamespace(scope="MOBILE_ALERTS_BOUNDED", grant_id="ab" * 16, max_messages=2)
    assert bridge._mobile_claimed(one, 7) and bridge._mobile_claimed(one, 7)
    again = demo_terminal.TerminalBridge(None, tmp_path, BINDING, "123456",
                                         mobile_state=tmp_path)
    assert not again._mobile_claimed(one, 8)
    assert bridge._mobile_claimed(many, 1) and again._mobile_claimed(many, 2)
    assert not again._mobile_claimed(many, 3)


def test_broker_state_refresh_uses_new_ea_book_without_command_poll(tmp_path):
    seen = []

    class Backend:
        def demo_state(self, raw):
            seen.append(json.loads(raw)["bid"])

    bridge = demo_terminal.TerminalBridge(Backend(), tmp_path, BINDING, "123456")
    path = tmp_path / demo_terminal.STATE_FILE
    first = state(NOW(), bid="2700.00")
    path.write_text(json.dumps(first))
    bridge.refresh_state()
    bridge.refresh_state()
    second = state(NOW(), bid="2701.00")
    path.write_text(json.dumps(second))
    bridge.refresh_state()
    assert seen == ["2700.00", "2701.00"]
    assert not (tmp_path / demo_terminal.COMMAND_FILE).exists()
    path.write_text(json.dumps(state(NOW(), account_binding="wrong")))
    with pytest.raises(ValueError, match="binding mismatch"):
        bridge.refresh_state()


def test_disconnected_book_is_not_relayed_and_fresh_reconnect_is(tmp_path):
    seen = []

    class Backend:
        def demo_state(self, raw):
            seen.append(json.loads(raw)["tick_at_utc"])

    bridge = demo_terminal.TerminalBridge(Backend(), tmp_path, BINDING, "123456")
    path = tmp_path / demo_terminal.STATE_FILE
    path.write_text(json.dumps(state(NOW(), tick_at_utc=(NOW()-timedelta(seconds=31)).isoformat())))
    with pytest.raises(ValueError, match="tick_at_utc stale"):
        bridge.refresh_state()
    assert seen == [] and bridge._state_mtime == 0
    path.write_text(json.dumps(state(NOW())))
    bridge.refresh_state()
    bridge.refresh_state()
    assert len(seen) == 1
    assert not (tmp_path / demo_terminal.COMMAND_FILE).exists()


def test_confirmed_receipt_replaces_queued_retcode_after_tp_and_restart(tmp_path):
    user = "b" * 32
    db = tmp_path / "platform.sqlite"
    commands = DemoCommands(Store(db).open, user)
    ledger_db = tmp_path / "ledger.sqlite"
    ledger = ExecStore(lambda: sqlite3.connect(ledger_db))
    now = NOW()
    approval = demo_bridge.DemoApproval(
        user_id=user, device_id="device-0123456789", account_binding=BINDING,
        broker_utc_offset_seconds=7200, review_id="receipt-recovery",
        valid_until_utc=now + timedelta(hours=1), max_lot=Decimal("0.10"),
        max_deviation_points=20, max_spread=Decimal("0.30"),
    )
    intent = "MT5_DEMO:M15:SELL:2026-11-19T14:00:00+00:00"
    key = commands.queue(intent, {"comment": intent_comment(intent)}, now)
    with sqlite3.connect(ledger_db) as db_conn:
        db_conn.execute(
            "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction, "
            "lot, status, retcode, gross, fees, net) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (intent, now.isoformat(), "2026-11-19", "MT5_DEMO", "SELL", "0.01",
             "CLOSED", "QUEUED_UNCONFIRMED", "6.26", "0.10", "6.16"),
        )
    path = tmp_path / "book.json"
    deal = {"position_id": "111092384", "intent_comment": intent_comment(intent),
            "magic": VSIGNAL_MAGIC, "exit_price": "3707.37", "volume": "0.01",
            "exit_reason": "TP", "closed_utc": now.isoformat(),
            "gross": "6.26", "fees": "0.10"}
    path.write_text(json.dumps(state(now, closed_deals=[deal])))
    broker = Mt5DemoBroker(path, commands, approval, approval.device_id, NOW())
    reconcile(store=ledger, broker=broker)
    assert ledger.orders()[0]["retcode"] == "QUEUED_UNCONFIRMED"
    commands.receipt(key, receipt(key, 10009, NOW(), position_id="111092384"))
    restarted = Mt5DemoBroker(path, commands, approval, approval.device_id, NOW())
    reconcile(store=ledger, broker=restarted)
    row = ledger.orders()[0]
    assert (row["status"], row["retcode"], row["gross"], row["fees"], row["net"]) == (
        "CLOSED", "DONE 10009", "6.26", "0.10", "6.16")
    assert commands.for_intent(intent)["receipt"]["retcode"] == 10009
    reconcile(store=ledger, broker=restarted)
    assert ledger.orders()[0] == row


def test_startup_wait_requires_fresh_quote_and_times_out_closed(tmp_path):
    relayed = []

    class Backend:
        def demo_state(self, raw):
            relayed.append(json.loads(raw)["tick_at_utc"])

    bridge = demo_terminal.TerminalBridge(Backend(), tmp_path, BINDING, "123456")
    path = tmp_path / demo_terminal.STATE_FILE
    path.write_text(json.dumps(state(NOW(), tick_at_utc=(NOW()-timedelta(seconds=8)).isoformat())))
    with pytest.raises(TimeoutError, match="120-second startup bound"):
        bridge.wait_for_fresh_quote(0.02)
    assert relayed == []
    with pytest.raises(ValueError, match="120 seconds"):
        bridge.wait_for_fresh_quote(121)
    timer = threading.Timer(0.05, lambda: path.write_text(json.dumps(state(NOW()))))
    timer.start()
    try:
        assert bridge.wait_for_fresh_quote(0.5)["account_binding"] == BINDING
    finally:
        timer.join()
    assert len(relayed) == 1
    assert not (tmp_path / demo_terminal.COMMAND_FILE).exists()


def test_one_order_smoke_checks_command_before_quote_goes_stale(tmp_path, monkeypatch):
    calls = []

    class Backend:
        def demo_state(self, _raw):
            pass

        def demo_commands(self):
            calls.append(1)
            return {"state": "NOT_AUTHORIZED"}

    clock = [100.0]
    monkeypatch.setattr(demo_terminal.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    bridge = demo_terminal.TerminalBridge(Backend(), tmp_path, BINDING, "123456")
    (tmp_path / demo_terminal.STATE_FILE).write_text(json.dumps(state(NOW())))
    bridge.tick()
    clock[0] += 1
    bridge.tick()
    assert len(calls) == 1
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_SMOKE_REVIEW_ID", "review")
    bridge.tick()
    assert len(calls) == 2


def test_expired_commands_never_use_up_the_pending_bound(client, deployment):
    """Twelve expired unreceipted commands must not hide one newer eligible command."""
    from app.platform import config

    commands = DemoCommands(Store(config.database()).open, "u" * 32)
    now = NOW()
    for index in range(12):
        commands.queue(f"old-{index}", {}, now - timedelta(hours=2, seconds=index))
    commands.queue("eligible", {}, now)
    assert [row["intent_id"] for row in commands.pending(now)] == ["eligible"]
    for index in range(12):
        commands.queue(f"new-{index}", {}, now + timedelta(seconds=index))
    assert len(commands.pending(now)) == 10  # still bounded, oldest eligible first
    assert commands.pending(now)[0]["intent_id"] == "eligible"


def test_a_refused_book_still_lets_the_owners_delivery_grant_be_served(tmp_path):
    from mt5 import demo_terminal
    from mt5.local_gold_scheduler import CycleUnavailable

    bridge = demo_terminal.TerminalBridge(None, tmp_path, BINDING, "1004819258")
    for failure, served in ((CycleUnavailable("NOT_AUTHORIZED", "status.403"), 1),
                            (CycleUnavailable("BACKEND_UNAVAILABLE", "x"), 0),
                            (ValueError("terminal read_at_utc stale or future dated"), 0)):
        passes = []
        bridge._last, bridge._settle_unsent = float("-inf"), lambda: None
        bridge._mobile_pass = lambda: passes.append(1)  # noqa: B023
        bridge.sync_session = lambda: pytest.fail("orders never follow a refused book")

        def refresh(failure=failure):
            raise failure

        bridge.refresh_state = refresh
        with pytest.raises(type(failure)):
            bridge.tick()
        assert len(passes) == served


def test_the_trader_worker_speaks_for_itself_and_only_for_this_account(tmp_path):
    bridge = demo_terminal.TerminalBridge(None, tmp_path, BINDING, "123456")
    good = {"order_code": True, "notify_code": False, "notify_enabled": False,
            "terminal_push": True, "algo_allowed": True, "read_only": False}

    def report(age=0, binding=BINDING, **changes):
        (tmp_path / demo_terminal.TRADER_FILE).write_text(json.dumps({
            "ea": {**good, **changes}, "account_binding": binding,
            "read_at_utc": (NOW() - timedelta(seconds=age)).isoformat()}))
        return bridge.trader()

    assert bridge.trader() is None
    assert report() == good
    assert report(age=20) is None and report(binding="0" * 32) is None
    assert report(order_code=False) is None and report(algo_allowed=False) is None
    assert report(notify_code=True) is None


def test_no_command_is_handed_over_without_a_trader_worker(tmp_path, monkeypatch):
    written = []
    monkeypatch.setattr(demo_terminal, "HOST_DEMO_COMMAND_AUTHORIZED", True)
    monkeypatch.setattr(demo_terminal, "session_permits", lambda *_a: True)
    monkeypatch.setattr(demo_terminal, "write_command", lambda *_a, **_k: written.append(1))
    backend = type("B", (), {"demo_commands": lambda _s: {
        "state": "READY", "commands": [{"request": {}}]}})()
    bridge = demo_terminal.TerminalBridge(backend, tmp_path, BINDING, "123456")
    bridge.refresh_state = bridge._mobile_pass = lambda: None
    bridge.sync_session = lambda: object()
    for trader, count in ((None, 0), ({"order_code": True}, 1)):
        bridge.hurry()
        bridge.trader = lambda trader=trader: trader
        bridge.tick()
        assert len(written) == count


def test_only_a_recorded_broker_verified_signal_is_drawn(tmp_path):
    bridge = demo_terminal.TerminalBridge(None, tmp_path, BINDING, "123456")
    path = tmp_path / demo_terminal.SIGNAL_FILE

    def drawn(**changes):
        bridge.draw("M15", {"cycle": {"cycle": "RECORDED", "verification": "BROKER_VERIFIED",
                                      "direction": "SELL", "bar_open_utc": NOW().isoformat(),
                                      **changes}, "decision": {"entry": "3472.01"}})
        return path.read_text().split("\n")[1:-1] if path.exists() else []

    for refused in ({"verification": "UNAVAILABLE"}, {"cycle": "DUPLICATE"}, {"direction": "NO_TRADE"}):
        assert drawn(**refused) == []
    bridge.draw("M15", {"state": "EVIDENCE_NOT_FRESH"})  # a stale capture never became a decision
    assert not path.exists()
    assert drawn()[0].endswith("|M15|SELL|3472.01")
    for n in range(60):
        drawn(bar_open_utc=(NOW() + timedelta(minutes=15 * n)).isoformat())
    assert len(drawn()) == 40 and path.stat().st_size < 4096
    path.write_text("account_binding=" + "0" * 32 + "\n1|M15|BUY|1\n")
    assert len(drawn()) == 1  # another account's marks are never kept


def _ledger_and_book(tmp_path):
    from app.local_gold import Journal

    commands = DemoCommands(Store(tmp_path / "platform.sqlite").open, "d" * 32)
    approval = demo_bridge.DemoApproval(
        user_id="d" * 32, device_id="device-0123456789", account_binding=BINDING,
        broker_utc_offset_seconds=7200, review_id="offline-test-review",
        valid_until_utc=NOW() + timedelta(hours=1), max_lot=Decimal("0.10"),
        max_deviation_points=20, max_spread=Decimal("0.30"))
    return ExecStore(Journal(tmp_path / "journal.db", "M15").open), commands, approval, \
        tmp_path / "book.json"


@pytest.mark.parametrize("raw,kind", [
    ({"deal_reason": 4, "order_reason": 4}, "SL"),
    ({"deal_reason": 0, "order_reason": 4}, "SL"),            # the closing order names it
    ({"deal_reason": 0, "order_reason": -1, "close_comment": "[sl 3597.040]"}, "SL"),
    ({"deal_reason": 0, "order_reason": 0,
      "close_comment": "VSG:43943b1376fa90f5[sl]"}, "SL"),
    ({"deal_reason": 5, "order_reason": -1}, "TP"),
    ({"deal_reason": 0, "order_reason": 0, "close_comment": "[tp 3451.320]"}, "TP"),
    ({"deal_reason": 0, "order_reason": 0,
      "close_comment": "VSG:23a90eb60c42c710[tp]"}, "TP"),
    ({"deal_reason": 6, "order_reason": 6}, "STOP_OUT"),
    ({"deal_reason": 3, "order_reason": 3}, "TIME_LIMIT"),
    ({"deal_reason": 1, "order_reason": 1, "close_comment": ""}, "MANUAL"),
    ({"deal_reason": 9, "order_reason": -1}, "UNKNOWN"),
    ({"exit_reason": "OTHER"}, "OTHER"),                       # an older EA's word stays
])
def test_an_exit_is_named_only_by_the_brokers_own_words(raw, kind):
    assert demo_bridge.exit_kind({"exit_reason": "OTHER", **raw}) == kind


def test_a_partial_close_takes_the_most_cautious_name():
    close = demo_bridge.closing_kind
    assert close(["TP", "SL"], False) == "SL"
    assert close(["TP", "MANUAL"], False) == "TP"
    assert close(["TP", "UNKNOWN"], False) == "UNKNOWN"
    assert close(["MANUAL", "MANUAL"], False) == "MANUAL"
    assert close(["TIME_LIMIT"], True) == "LOSS_GUARD"
    assert close(["TIME_LIMIT", "MANUAL"], False) == "AMBIGUOUS_SL_ASSUMED"


def test_a_recorded_other_is_corrected_only_from_the_brokers_deal_and_keeps_its_audit(
        tmp_path, monkeypatch):
    from app.local_gold_exec import correct_exits, settle_closures

    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", True)
    ledger, commands, approval, book = _ledger_and_book(tmp_path)
    intent = "MT5_DEMO:M15:BUY:2026-11-26T02:30:00+00:00"
    commands.queue(intent, {"comment": intent_comment(intent)}, NOW())
    with ledger._connect() as db:
        db.execute("INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, "
                   "direction, lot, entry, sl, tp, status, closed, exit_reason, net, timeframe, "
                   "origin, ticket) VALUES (?, ?, '2026-11-26', 'MT5_DEMO', 'BUY', '0.01', "
                   "'3604.34', '3597.04', '3617.04', 'CLOSED', ?, 'OTHER', '-7.62', 'M15', "
                   "'AUTO', '312797745')", (intent, NOW().isoformat(), NOW().isoformat()))
    deal = {"position_id": "312797745", "intent_comment": intent_comment(intent),
            "magic": VSIGNAL_MAGIC, "exit_price": "3596.79", "volume": "0.01",
            "exit_reason": "OTHER", "closed_utc": NOW().isoformat(), "gross": "-7.55",
            "fees": "0.07"}
    for raw, expected in (({}, "OTHER"), ({"deal_reason": 9, "order_reason": -1,
                                           "close_comment": ""}, "OTHER"),
                          ({"deal_reason": 4, "order_reason": 4,
                            "close_comment": "[sl 3597.040]"}, "SL")):
        book.write_text(json.dumps(state(NOW(), closed_deals=[{**deal, **raw}])))
        broker = Mt5DemoBroker(book, commands, approval, approval.device_id, NOW())
        settle_closures(store=ledger, broker=broker)
        row = ledger.orders(1)[0]
        assert row["exit_reason"] == expected and row["net"] == "-7.62"
    assert "OTHER dikoreksi menjadi SL" in str(row["refusals"])
    assert correct_exits(store=ledger, broker=broker) == []  # a named exit is never rewritten


def test_not_sent_says_the_ea_refused_and_the_broker_saw_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(demo_bridge, "DEMO_SEND_AUTHORIZED", True)
    _, commands, approval, book = _ledger_and_book(tmp_path)
    intent = "MT5_DEMO:M15:BUY:2026-11-26T03:00:00+00:00"
    key = commands.queue(intent, {"comment": intent_comment(intent)}, NOW() - timedelta(minutes=2))
    commands.delivered([key], NOW() - timedelta(minutes=2))
    commands.receipt(key, receipt(key, 90010, NOW()))
    for refusals, said in (({key: "QUOTE_MOVED"}, "QUOTE_MOVED: harga bergerak"), (None, "")):
        book.write_text(json.dumps(state(NOW(), ea_refusals=refusals)))
        detail = Mt5DemoBroker(book, commands, approval, approval.device_id,
                               NOW()).order_evidence(intent).detail
        assert "Tidak terkirim ke broker" in detail and "Broker tidak menerima" in detail
        assert said in detail and "Ditolak broker" not in detail
