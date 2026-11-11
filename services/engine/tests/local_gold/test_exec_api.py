"""The loopback-only HTTP boundary for Gold execution.

These exercise authorization, the disabled default, settings validation and
the simulated lifecycle. No transport, provider, terminal or order leaves the
process.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

OWNER = {"Authorization": f"Bearer {'o' * 32}"}


@pytest.fixture
def client(monkeypatch, tmp_path: Path) -> TestClient:
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_MT5_ACCOUNT_FILE", raising=False)
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))


def test_routes_are_absent_unless_the_owner_enables_them(monkeypatch, tmp_path):
    monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_ENABLED", raising=False)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    assert client.get("/api/local/gold/exec", headers=OWNER).status_code == 404


def test_a_wrong_owner_token_is_rejected(client: TestClient):
    assert client.get("/api/local/gold/exec", headers={"Authorization": "Bearer wrong"}
                      ).status_code == 401


def test_a_non_loopback_client_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    remote = TestClient(app, base_url="http://127.0.0.1", client=("10.0.0.9", 1234))
    assert remote.get("/api/local/gold/exec", headers=OWNER).status_code == 403


def test_default_state_is_disconnected_and_execution_is_disabled(client: TestClient):
    state = client.get("/api/local/gold/exec", headers=OWNER).json()
    assert state["connection"]["state"] == "DISCONNECTED"
    assert state["account"] is None
    assert state["settings"]["mode"] == "DISABLED"
    assert state["execution_authorization"] == {
        "simulated": "AVAILABLE", "mt5_demo": "NOT_AUTHORIZED", "live": "LOCKED",
    }


def test_connecting_the_simulated_account_reports_a_demo_account(client: TestClient):
    state = client.post("/api/local/gold/exec/connect", headers=OWNER,
                        json={"kind": "SIMULATED"}).json()
    assert state["connection"]["state"] == "CONNECTED"
    assert state["account"]["is_demo"] is True
    assert state["account"]["provenance"] == "SIMULATED"
    assert state["simulated"] is True
    assert len(state["candles"]) == 60
    assert state["symbol_spec"]["volume_min"] == "0.01"


def test_disconnect_clears_the_account(client: TestClient):
    client.post("/api/local/gold/exec/connect", headers=OWNER, json={"kind": "SIMULATED"})
    state = client.post("/api/local/gold/exec/disconnect", headers=OWNER).json()
    assert state["connection"]["state"] == "DISCONNECTED"
    assert state["account"] is None


def test_mt5_connection_reports_honestly_when_no_export_exists(client: TestClient):
    response = client.post("/api/local/gold/exec/connect", headers=OWNER,
                           json={"kind": "MT5_LOCAL"})
    assert response.status_code == 503
    assert "MT5 account export" in response.json()["detail"]


def test_mt5_connection_reads_a_local_export_without_credentials(
    client: TestClient, monkeypatch, tmp_path: Path
):
    path = tmp_path / "mt5.json"
    path.write_text(json.dumps({
        "login_masked": "MT5-****1234", "server": "Monex-Demo", "currency": "USD",
        "is_demo": True, "balance": "1000", "equity": "1000", "free_margin": "950",
        "leverage": 100, "read_at_utc": datetime.now(UTC).isoformat(),
        "bid": "2700", "ask": "2700.30", "positions": [],
        "symbol_spec": {"symbol": "XAUUSD.m", "volume_min": "0.01", "volume_step": "0.01",
                        "volume_max": "20", "contract_size": "100", "digits": 2,
                        "trade_allowed": True},
    }))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_MT5_ACCOUNT_FILE", str(path))
    state = client.post("/api/local/gold/exec/connect", headers=OWNER,
                        json={"kind": "MT5_LOCAL"}).json()
    assert state["account"]["provenance"] == "MT5_LOCAL_READ_ONLY"
    assert state["simulated"] is False
    assert state["candles"] == []
    assert "password" not in json.dumps(state)


def test_invalid_settings_are_refused(client: TestClient):
    bad = client.post("/api/local/gold/exec/settings", headers=OWNER,
                      json={"mode": "LIVE"})
    assert bad.status_code == 422
    unknown = client.post("/api/local/gold/exec/settings", headers=OWNER,
                          json={"mode": "SIMULATED", "secret_mode": True})
    assert unknown.status_code == 422


def test_valid_settings_persist(client: TestClient):
    state = client.post("/api/local/gold/exec/settings", headers=OWNER, json={
        "mode": "SIMULATED", "direction": "BUY_ONLY", "max_trades_per_day": 3,
        "cooldown_minutes_after_tp": 60,
    }).json()
    assert state["settings"]["direction"] == "BUY_ONLY"
    assert state["settings"]["max_trades_per_day"] == 3
    again = client.get("/api/local/gold/exec", headers=OWNER).json()
    assert again["settings"]["direction"] == "BUY_ONLY"


def test_submit_without_a_connected_account_is_refused(client: TestClient):
    assert client.post("/api/local/gold/exec/submit", headers=OWNER).status_code == 409


def test_submit_without_a_canonical_decision_is_blocked_and_audited(client: TestClient):
    client.post("/api/local/gold/exec/connect", headers=OWNER, json={"kind": "SIMULATED"})
    client.post("/api/local/gold/exec/settings", headers=OWNER, json={"mode": "SIMULATED"})
    body = client.post("/api/local/gold/exec/submit", headers=OWNER).json()
    assert body["outcome"]["status"] == "BLOCKED"
    assert body["orders"][0]["status"] == "BLOCKED"
    assert body["orders"][0]["refusals"]


def test_the_kill_switch_disables_execution_without_closing_positions(client: TestClient):
    client.post("/api/local/gold/exec/connect", headers=OWNER, json={"kind": "SIMULATED"})
    client.post("/api/local/gold/exec/settings", headers=OWNER, json={"mode": "SIMULATED"})
    state = client.post("/api/local/gold/exec/kill", headers=OWNER,
                        json={"engaged": True}).json()
    assert state["kill_switch"] is True
    assert state["settings"]["mode"] == "DISABLED"
    blocked = [gate for gate in state["plan"]["gates"] if gate["state"] == "BLOCK"]
    assert any(gate["name"] == "Kill switch" for gate in blocked)


def test_only_the_simulated_clock_can_be_stepped(client: TestClient):
    assert client.post("/api/local/gold/exec/step", headers=OWNER,
                       json={"bars": 1}).status_code == 409
    client.post("/api/local/gold/exec/connect", headers=OWNER, json={"kind": "SIMULATED"})
    state = client.post("/api/local/gold/exec/step", headers=OWNER, json={"bars": 4}).json()
    assert state["clock"]["replay_bars"] == 4


def test_reset_clears_the_simulated_ledger(client: TestClient):
    client.post("/api/local/gold/exec/connect", headers=OWNER, json={"kind": "SIMULATED"})
    client.post("/api/local/gold/exec/settings", headers=OWNER, json={"mode": "SIMULATED"})
    client.post("/api/local/gold/exec/submit", headers=OWNER)
    assert client.get("/api/local/gold/exec", headers=OWNER).json()["orders"]
    state = client.post("/api/local/gold/exec/reset", headers=OWNER).json()
    assert state["orders"] == []
    assert state["clock"]["replay_bars"] == 0
