"""The MT5 key=value account export reaching the existing Gold Monitor API.

End to end and entirely offline: a synthetic export file, the owner-local
exporter's own parser and guards, the JSON bridge, the existing
`Mt5LocalReadOnlyBroker`, and the loopback `/api/local/gold/exec` routes. No
terminal, no broker, no socket, no order.

Nothing here authorizes an MT5 send: the bridge reports `trade_allowed: false`,
so the engine's "Symbol tradable" gate blocks, and `order_send` still raises.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mt5.account_export import broker_snapshot, observe
from mt5.offline_compare import InvalidInput

from app.local_gold_broker import (
    BrokerUnavailable,
    ExecutionNotAuthorized,
    Mt5LocalReadOnlyBroker,
)
from app.main import app

OWNER = {"Authorization": f"Bearer {'o' * 32}"}

BASE = {
    "account_mode": "DEMO", "server": "Monex-Demo", "symbol": "XAUUSD.m",
    "credentials": "NONE", "trading_capability": "NONE; read-only observation",
    "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
    "quote_freshness": "UNVERIFIED", "masked_login": "*****123",
    "account_currency": "USD", "leverage": "100",
    "balance": "10000.00", "equity": "9987.60", "free_margin": "9775.26",
    "used_margin": "212.34", "margin_level_percent": "4703.59",
    "floating_profit": "-12.40", "positions_total": "1",
    "positions_symbol_count": "1", "positions_symbol_long_volume": "0.01",
    "positions_symbol_short_volume": "0.00",
    "tick_time_server": "2026.11.10 10:50:29", "tick_time_msc_raw": "1794826229990",
    "bid": "4027.91", "ask": "4028.11", "digits": "2", "point": "0.01",
    "tick_size": "0.01", "tick_value": "1", "contract_size": "100",
    "volume_min": "0.01", "volume_step": "0.01", "volume_max": "50.00",
    "spread_mode": "FLOATING", "spread_points": "20", "stops_level_points": "0",
    "freeze_level_points": "0", "chart_price_basis": "BID", "profit_currency": "USD",
}
# A terminal that positively reports an empty book, with the margin and
# floating profit that must accompany one.
FLAT = {"positions_total": "0", "positions_symbol_count": "0",
        "positions_symbol_long_volume": "0.00", "positions_symbol_short_volume": "0.00",
        "used_margin": "0.00", "margin_level_percent": "0.00", "floating_profit": "0.00",
        "equity": "10000.00", "free_margin": "10000.00"}


def write_export(directory: Path, **changes) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    fields = {**BASE, **changes}
    path = directory / "VSignal_MT5_ACCT_1794826229990.txt"
    path.write_bytes(("VSignal MT5 account read-only snapshot\r\n" + "".join(
        f"{k}={v}\r\n" for k, v in fields.items())).encode())
    return path


def bridge(directory: Path, **changes) -> Path:
    """Export file -> validated observation -> adapter JSON on disk."""
    source = write_export(directory, **changes)
    snapshot = broker_snapshot(observe(source, now=datetime.now(UTC)))
    target = directory / "mt5_account.json"
    target.write_text(json.dumps(snapshot))
    return target


@pytest.fixture
def client(monkeypatch, tmp_path: Path) -> TestClient:
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_MT5_ACCOUNT_FILE", raising=False)
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))


class TestBridgeContract:
    def test_a_flat_account_converts_to_the_adapter_contract(self, tmp_path: Path):
        broker = Mt5LocalReadOnlyBroker(bridge(tmp_path, **FLAT))
        account = broker.account()
        assert account.provenance == "MT5_LOCAL_READ_ONLY"
        assert account.is_demo is True
        assert account.login_masked == "*****123"
        assert account.server == "Monex-Demo"
        assert (str(account.balance), str(account.equity), str(account.free_margin)) == (
            "10000.00", "10000.00", "10000.00")
        assert account.leverage == 100
        spec = broker.spec()
        assert (spec.symbol, str(spec.volume_min), str(spec.volume_max)) == (
            "XAUUSD.m", "0.01", "50.00")
        assert spec.trade_allowed is False
        quote = broker.quote()
        assert (str(quote.bid), str(quote.ask)) == ("4027.91", "4028.11")
        assert broker.positions() == ()

    def test_unsupported_fields_are_unavailable_rather_than_invented(self, tmp_path: Path):
        broker = Mt5LocalReadOnlyBroker(bridge(tmp_path, **FLAT))
        # No candle series, and no commission or order history claimed.
        assert broker.candles(60) == ()
        assert str(broker.spec().commission_per_lot) == "0"
        evidence = broker.order_evidence("intent-never-sent")
        assert evidence.state == "UNKNOWN"

    def test_open_positions_are_unavailable_not_assumed_flat(self, tmp_path: Path):
        # BASE reports one open position and the export carries aggregates only.
        snapshot = json.loads(bridge(tmp_path).read_text())
        assert "positions" not in snapshot
        assert "aggregates only" in snapshot["positions_unavailable"]
        assert "not zero" in snapshot["positions_unavailable"]
        broker = Mt5LocalReadOnlyBroker(bridge(tmp_path / "other"))
        # Account state still reads; only the position book refuses.
        assert str(broker.account().equity) == "9987.60"
        with pytest.raises(BrokerUnavailable, match="aggregates only"):
            broker.positions()

    def test_the_bridge_marks_everything_it_cannot_establish(self, tmp_path: Path):
        snapshot = json.loads(bridge(tmp_path, **FLAT).read_text())
        unverified = snapshot["mt5_export_unverified"]
        assert unverified["broker_time_utc_rule"] == "UNVERIFIED"
        assert unverified["quote_freshness"] == "UNVERIFIED"
        assert unverified["trade_readiness"] == "NOT_ASSESSED"
        assert unverified["execution_authorization"] == "NONE"
        assert unverified["commission_per_lot"] == "NOT_EXPORTED"
        assert unverified["candles"] == "NOT_EXPORTED"
        assert unverified["order_history"] == "NOT_EXPORTED"
        # The raw broker time is carried through, never converted to UTC.
        assert unverified["tick_time_server"] == "2026.11.10 10:50:29"
        assert "read_at_utc" in snapshot
        assert snapshot["read_at_utc"].endswith("Z")

    def test_no_credential_or_login_digit_survives_the_bridge(self, tmp_path: Path):
        text = bridge(tmp_path, **FLAT).read_text()
        snapshot = json.loads(text)
        # The adapter refuses these keys outright; the bridge never emits them.
        for secret in ("password", "investor_password", "login", "token"):
            assert secret not in snapshot
        assert "123456789" not in text
        assert snapshot["login_masked"] == "*****123"

    def test_an_unvalidated_or_refused_export_never_converts(self, tmp_path: Path):
        with pytest.raises(InvalidInput):
            broker_snapshot({"status": "INVALID_EXPORT"})
        # A real account, a stale export and tampered arithmetic are all refused
        # before any JSON exists.
        for changes in ({"account_mode": "REAL"},
                        {"masked_login": "123456789"}, {"equity": "9999.00"}):
            with pytest.raises(InvalidInput):
                observe(write_export(tmp_path, **changes), now=datetime.now(UTC))
        # Broker names are data; the later account-bound approval checks the server.
        assert observe(write_export(tmp_path, server="Other-Demo"), now=datetime.now(UTC))
        stale = write_export(tmp_path, **FLAT)
        with pytest.raises(InvalidInput):
            observe(stale, now=datetime.now(UTC) + timedelta(hours=1))

    def test_the_adapter_still_refuses_to_send_an_order(self, tmp_path: Path):
        broker = Mt5LocalReadOnlyBroker(bridge(tmp_path, **FLAT))
        with pytest.raises(ExecutionNotAuthorized):
            broker.order_send(intent_id="i", direction="BUY", lot=1, sl=1, tp=2)


class TestApiContract:
    def _connect(self, client, monkeypatch, path: Path):
        monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_MT5_ACCOUNT_FILE", str(path))
        return client.post("/api/local/gold/exec/connect", headers=OWNER,
                           json={"kind": "MT5_LOCAL"})

    def test_exported_account_data_reaches_the_monitor_api(
        self, client: TestClient, monkeypatch, tmp_path: Path
    ):
        state = self._connect(client, monkeypatch, bridge(tmp_path, **FLAT)).json()
        assert state["connection"]["state"] == "CONNECTED"
        assert state["account"]["provenance"] == "MT5_LOCAL_READ_ONLY"
        assert state["account"]["is_demo"] is True
        assert state["account"]["login_masked"] == "*****123"
        assert state["account"]["server"] == "Monex-Demo"
        assert state["account"]["balance"] == "10000.00"
        assert state["symbol_spec"]["symbol"] == "XAUUSD.m"
        assert state["symbol_spec"]["volume_max"] == "50.00"
        assert state["quote"]["bid"] == "4027.91"
        assert state["simulated"] is False

    def test_the_api_marks_unsupported_fields_unavailable_and_never_trade_ready(
        self, client: TestClient, monkeypatch, tmp_path: Path
    ):
        state = self._connect(client, monkeypatch, bridge(tmp_path, **FLAT)).json()
        assert state["candles"] == []
        assert state["positions"] == []
        assert state["symbol_spec"]["trade_allowed"] is False
        assert state["execution_authorization"]["mt5_demo"] == "NOT_AUTHORIZED"
        assert state["execution_authorization"]["live"] == "LOCKED"
        gates = {gate["name"]: gate["state"] for gate in state["plan"]["gates"]}
        assert gates["Symbol tradable"] == "BLOCK"
        assert state["plan"]["allowed"] is False
        body = json.dumps(state)
        for secret in ("password", "investor_password", "123456789"):
            assert secret not in body

    def test_an_export_with_unenumerable_positions_fails_closed_at_the_api(
        self, client: TestClient, monkeypatch, tmp_path: Path
    ):
        # `/connect` reads the account, which succeeds; the position book is
        # read while building the state, and its refusal drops the whole broker
        # rather than reporting an account beside an unknown book. Nothing is
        # planned and no exposure is implied.
        state = self._connect(client, monkeypatch, bridge(tmp_path)).json()
        assert state["connection"]["state"] == "DISCONNECTED"
        assert "aggregates only" in state["connection"]["error"]
        assert "not zero" in state["connection"]["error"]
        assert state["account"] is None
        assert state["positions"] == []
        assert state["plan"] is None

    def test_submitting_against_the_mt5_export_is_refused(
        self, client: TestClient, monkeypatch, tmp_path: Path
    ):
        self._connect(client, monkeypatch, bridge(tmp_path, **FLAT))
        response = client.post("/api/local/gold/exec/submit", headers=OWNER)
        assert response.status_code == 200
        outcome = response.json()["outcome"]
        assert outcome["status"] == "BLOCKED"
        refusals = {gate["name"]: gate["detail"] for gate in outcome["plan"]["gates"]
                    if gate["state"] == "BLOCK"}
        assert "Symbol tradable" in refusals
        # No order ever reached the adapter, so nothing was sent.
        assert "ticket" not in json.dumps(outcome)

    def test_submitting_with_unknown_position_details_refuses_without_a_500(
        self, client: TestClient, monkeypatch, tmp_path: Path
    ):
        # BASE reports one open position the export cannot enumerate. `submit`
        # reads the position book first, so this used to escape as an HTTP 500.
        self._connect(client, monkeypatch, bridge(tmp_path))
        response = client.post("/api/local/gold/exec/submit", headers=OWNER)
        assert response.status_code == 503
        detail = response.json()["detail"]
        assert "aggregates only" in detail
        assert "not zero" in detail
        # Nothing was planned, claimed or sent: no order row exists at all, so
        # no intent reached the adapter whose `order_send` would have raised.
        state = client.get("/api/local/gold/exec", headers=OWNER).json()
        assert state["orders"] == []
        assert state["plan"] is None
        assert state["account"] is None

    def test_a_non_demo_export_is_refused_at_the_api(
        self, client: TestClient, monkeypatch, tmp_path: Path
    ):
        # The bridge cannot produce one, so this is the hand-built case the
        # adapter's own demo guard has to catch.
        path = tmp_path / "real.json"
        snapshot = json.loads(bridge(tmp_path, **FLAT).read_text())
        snapshot["is_demo"] = False
        path.write_text(json.dumps(snapshot))
        response = self._connect(client, monkeypatch, path)
        assert response.status_code == 503
        assert "demo" in response.json()["detail"]
