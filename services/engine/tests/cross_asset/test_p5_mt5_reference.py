from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.api.cross_asset_analysis_service import (
    CrossAssetAnalysisService,
    LiveCrossAssetMarketDataGateway,
)
from app.cross_asset.catalog import catalog_entry
from app.cross_asset.errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetProviderNotConfigured,
)
from app.cross_asset.mt5_reference import Mt5ReferenceProvider
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.scanner.models import eligible_scanner_universe


class FakeMt5:
    TIMEFRAME_M15 = 15
    SYMBOL_CHART_MODE_BID = 0
    SYMBOL_CHART_MODE_LAST = 1

    def __init__(self, *, login=12345, rows=None):
        self.login = login
        self.rows = rows or [
            {"time": 1800000000, "open": 10.0, "high": 11.0, "low": 9.0, "close": 10.5},
            {"time": 1800000900, "open": 10.5, "high": 11.5, "low": 10.0, "close": 11.0},
        ]
        self.calls = []

    def initialize(self, *args, **kwargs):
        self.calls.append(("initialize", args, kwargs))
        return True

    def account_info(self):
        return SimpleNamespace(login=self.login, server="Reference-Demo")

    def terminal_info(self):
        return SimpleNamespace(connected=True, path=self.path)

    def symbols_get(self):
        return (SimpleNamespace(name="XAUUSD.m"),)

    def symbol_info(self, symbol):
        return SimpleNamespace(
            visible=True, chart_mode=0, custom=False,
            currency_base="XAU", currency_profit="USD",
        )

    def copy_rates_from_pos(self, symbol, period, start, count):
        self.calls.append(("copy_rates_from_pos", symbol, period, start, count))
        return self.rows

    def shutdown(self):
        self.calls.append(("shutdown",))


@pytest.fixture
def configured(monkeypatch, tmp_path):
    terminal = tmp_path / "terminal64.exe"
    terminal.touch()
    (tmp_path / "vsignal-reference-only.marker").touch()
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_TERMINAL", str(terminal))
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_SERVER", "Reference-Demo")
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_LOGIN", "12345")
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_SYMBOLS", '{"XAUUSD":"XAUUSD.m"}')
    FakeMt5.path = str(tmp_path)


def test_fetch_uses_closed_bars_and_preserves_source_identity(configured):
    api = FakeMt5()
    candles = Mt5ReferenceProvider(api).fetch_candles(
        instrument="XAUUSD", timeframe="M15", limit=120
    )
    assert [bar.open_time for bar in candles] == [
        datetime.fromtimestamp(1800000000, UTC), datetime.fromtimestamp(1800000900, UTC)
    ]
    assert all(bar.source_symbol == "XAUUSD.m" and bar.quote_basis == "BID" for bar in candles)
    assert ("copy_rates_from_pos", "XAUUSD.m", 15, 1, 120) in api.calls
    assert api.calls[-1] == ("shutdown",)


def test_wrong_account_fails_before_history_request(configured):
    api = FakeMt5(login=99999)
    with pytest.raises(CrossAssetDataUnavailable):
        Mt5ReferenceProvider(api).fetch_candles(instrument="XAUUSD", timeframe="M15", limit=120)
    assert not any(call[0] == "copy_rates_from_pos" for call in api.calls)
    assert api.calls[-1] == ("shutdown",)


def test_wrong_terminal_fails_before_history_request(configured):
    api = FakeMt5()
    api.path = "/another-terminal"
    with pytest.raises(CrossAssetDataUnavailable):
        Mt5ReferenceProvider(api).fetch_candles(instrument="XAUUSD", timeframe="M15", limit=120)
    assert not any(call[0] == "copy_rates_from_pos" for call in api.calls)


def test_wrong_broker_product_fails_before_history_request(configured):
    api = FakeMt5()
    api.symbol_info = lambda symbol: SimpleNamespace(
        visible=True, chart_mode=0, custom=False,
        currency_base="XAG", currency_profit="USD",
    )
    with pytest.raises(CrossAssetDataInvalid, match="currency identity mismatch"):
        Mt5ReferenceProvider(api).fetch_candles(
            instrument="XAUUSD", timeframe="M15", limit=120
        )
    assert not any(call[0] == "copy_rates_from_pos" for call in api.calls)


def test_unapproved_or_unmapped_product_fails_closed(configured):
    api = FakeMt5()
    with pytest.raises(CrossAssetProviderNotConfigured):
        Mt5ReferenceProvider(api).fetch_candles(instrument="SPX", timeframe="M15", limit=120)
    with pytest.raises(CrossAssetProviderNotConfigured):
        Mt5ReferenceProvider(api).fetch_candles(instrument="XAUUSD", timeframe="D1", limit=120)
    assert api.calls == []


def test_duplicate_history_is_rejected(configured):
    row = {"time": 1800000000, "open": 10.0, "high": 11.0, "low": 9.0, "close": 10.5}
    with pytest.raises(CrossAssetDataInvalid):
        Mt5ReferenceProvider(FakeMt5(rows=[row, row])).fetch_candles(
            instrument="XAUUSD", timeframe="M15", limit=120
        )


def test_unverified_session_gap_is_rejected(configured):
    rows = [
        {"time": time, "open": 10.0, "high": 11.0, "low": 9.0, "close": 10.5}
        for time in (1800000000, 1800003600)
    ]
    with pytest.raises(CrossAssetDataInvalid, match="unverified session gap"):
        Mt5ReferenceProvider(FakeMt5(rows=rows)).fetch_candles(
            instrument="XAUUSD", timeframe="M15", limit=120
        )


def test_explicit_source_switch_keeps_catalog_and_scanner_truthful(configured, monkeypatch):
    monkeypatch.setenv("VSIGNAL_CROSS_ASSET_SOURCE", "MT5_REFERENCE")
    gold = catalog_entry("XAUUSD")
    oil = catalog_entry("WTIUSD")
    assert gold.provider == "MT5_REFERENCE"
    assert gold.verified_capabilities == ()
    assert oil.provider is None
    assert "WTIUSD" in eligible_scanner_universe("M15")
    assert "WTIUSD" not in eligible_scanner_universe("D1")


def test_unknown_source_never_falls_back_to_vendor(monkeypatch):
    monkeypatch.setenv("VSIGNAL_CROSS_ASSET_SOURCE", "UNRECOGNIZED")
    with pytest.raises(CrossAssetProviderNotConfigured):
        _ = LiveCrossAssetMarketDataGateway().provenance
    with pytest.raises(CrossAssetProviderNotConfigured):
        catalog_entry("XAUUSD")


def test_selected_reference_source_reaches_existing_analysis(monkeypatch):
    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    candles = tuple(
        CrossAssetCandle(
            provider=CrossAssetProviderId.MT5_REFERENCE,
            instrument="XAUUSD",
            asset_class="METAL",
            timeframe="M15",
            open_time=now - timedelta(minutes=15 * (61 - index)),
            open=Decimal("100") + index,
            high=Decimal("102") + index,
            low=Decimal("99") + index,
            close=Decimal("101") + index,
            is_closed=True,
            source_symbol="XAUUSD.m",
            quote_basis="BID",
        )
        for index in range(60)
    )

    class FakeProvider:
        def fetch_candles(self, *, instrument, timeframe, limit):
            assert (instrument, timeframe, limit) == ("XAUUSD", "M15", 120)
            return candles

    monkeypatch.setenv("VSIGNAL_CROSS_ASSET_SOURCE", "MT5_REFERENCE")
    monkeypatch.setattr("app.api.cross_asset_analysis_service.Mt5ReferenceProvider", FakeProvider)
    result = CrossAssetAnalysisService(
        LiveCrossAssetMarketDataGateway(), clock=lambda: now
    ).analyze(
        instrument="XAUUSD", timeframe="M15", style="DAY_TRADE", strategy="AUTO"
    )
    assert result.provider == "MT5_REFERENCE"
    assert result.source_symbol == "XAUUSD.m"
    assert result.quote_basis == "BID"
    assert result.capability_provenance.scope == "RUNTIME_OBSERVATION"
