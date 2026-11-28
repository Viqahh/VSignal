from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.api.cross_asset_analysis_service import (
    CrossAssetAnalysisService,
    LiveCrossAssetMarketDataGateway,
)
from app.api.cross_assets import get_reference_health
from app.cross_asset.catalog import catalog_entry
from app.cross_asset.errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetProviderNotConfigured,
)
from app.cross_asset.mt5_reference import Mt5ReferenceProvider
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.scanner.models import eligible_scanner_universe

BASE = (int(datetime.now(UTC).timestamp()) // 900 - 4) * 900


@pytest.fixture
def configured(monkeypatch, tmp_path):
    terminal = tmp_path / "terminal64.exe"
    terminal.touch()
    files = tmp_path / "MQL5" / "Files"
    files.mkdir(parents=True)
    (files / "VSignalReferenceOnly.marker").touch()
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_TERMINAL", str(terminal))
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_FILES", str(files))
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_SERVER", "Reference-Demo")
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_LOGIN", "12345")
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_SYMBOLS", '{"XAUUSD":"XAUUSD.m"}')
    return files


def write_page(files, *, bars=None, **changes):
    now = int(datetime.now(UTC).timestamp())
    page = {
        "schema": 1, "login": "12345", "server": "Reference-Demo",
        "instrument": "XAUUSD", "symbol": "XAUUSD.m", "timeframe": "M15",
        "read_utc_epoch": now, "broker_epoch": now + 7200,
        "quote_basis": "BID", "currency_base": "XAU", "currency_profit": "USD",
        "sessions": "", "bars": bars or [
            {"time": BASE + 900 * index + 7200,
             "open": "10", "high": "11", "low": "9", "close": "10.5"}
            for index in range(2)
        ],
    }
    page.update(changes)
    path = files / "VSignalReference_XAUUSD_M15.json"
    path.write_text(json.dumps(page))
    return path


def fetch():
    return Mt5ReferenceProvider().fetch_candles(
        instrument="XAUUSD", timeframe="M15", limit=120
    )


def test_file_feed_normalizes_broker_time_and_preserves_identity(configured):
    write_page(configured)
    candles = fetch()
    assert [bar.open_time for bar in candles] == [
        datetime.fromtimestamp(BASE + 900 * index, UTC) for index in range(2)
    ]
    assert all(bar.source_symbol == "XAUUSD.m" and bar.quote_basis == "BID" for bar in candles)


@pytest.mark.parametrize("changes", [
    {"login": "99999"}, {"symbol": "XAGUSD.m"}, {"currency_base": "XAG"},
    {"quote_basis": "ASK"}, {"broker_epoch": 0},
])
def test_wrong_identity_or_offset_fails_closed(configured, changes):
    write_page(configured, **changes)
    with pytest.raises(CrossAssetDataInvalid):
        fetch()


def test_stale_export_fails_closed(configured):
    path = write_page(configured, read_utc_epoch=1)
    os.utime(path, (1, 1))
    with pytest.raises(CrossAssetDataUnavailable):
        fetch()


def test_unfinished_bar_is_rejected(configured):
    row = {"time": int(datetime.now(UTC).timestamp()) + 7200,
           "open": "10", "high": "11", "low": "9", "close": "10"}
    write_page(configured, bars=[row])
    with pytest.raises(CrossAssetDataInvalid, match="unfinished bar"):
        fetch()


def test_duplicate_and_unverified_gap_fail_closed(configured):
    row = {"time": BASE, "open": "10", "high": "11", "low": "9", "close": "10"}
    write_page(configured, bars=[row, row])
    with pytest.raises(CrossAssetDataInvalid):
        fetch()
    write_page(configured, bars=[row, {**row, "time": row["time"] + 3600}])
    with pytest.raises(CrossAssetDataInvalid, match="unverified session gap"):
        fetch()


def test_changed_overlap_is_rejected_without_replacing_cached_bar(configured):
    write_page(configured)
    assert len(fetch()) == 2
    changed = [
        {"time": BASE + 900 * index + 7200,
         "open": "10", "high": "11", "low": "9", "close": "10.6"}
        for index in range(2)
    ]
    write_page(configured, bars=changed)
    with pytest.raises(CrossAssetDataInvalid, match="overlap conflict"):
        fetch()


def test_cache_gap_rejection_rolls_back_new_bars(configured):
    write_page(configured)
    assert len(fetch()) == 2
    later = [
        {"time": BASE + 900 * index + 7200,
         "open": "10", "high": "11", "low": "9", "close": "10.5"}
        for index in (3,)
    ]
    write_page(configured, bars=later)
    with pytest.raises(CrossAssetDataInvalid, match="cached history has an unverified gap"):
        fetch()
    with sqlite3.connect(configured.parents[1] / "reference-cache.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM candles").fetchone()[0] == 2


def test_missing_export_and_daily_are_unavailable(configured):
    with pytest.raises(CrossAssetDataUnavailable):
        fetch()
    with pytest.raises(CrossAssetProviderNotConfigured):
        Mt5ReferenceProvider().fetch_candles(instrument="XAUUSD", timeframe="D1", limit=120)


def test_health_reports_each_timeframe_from_validated_exports(configured, monkeypatch):
    monkeypatch.setenv("VSIGNAL_CROSS_ASSET_SOURCE", "MT5_REFERENCE")
    write_page(configured)
    health = get_reference_health()
    gold = health["markets"]["XAUUSD"]
    assert gold["M15"]["status"] == "AVAILABLE"
    assert gold["H1"]["status"] == "UNAVAILABLE"
    assert gold["D1"] == "SESSION_DATE_UNVERIFIED"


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
            instrument="XAUUSD", asset_class="METAL", timeframe="M15",
            open_time=now - timedelta(minutes=15 * (61 - index)),
            open=Decimal("100") + index, high=Decimal("102") + index,
            low=Decimal("99") + index, close=Decimal("101") + index,
            is_closed=True, source_symbol="XAUUSD.m", quote_basis="BID",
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
    ).analyze(instrument="XAUUSD", timeframe="M15", style="DAY_TRADE", strategy="AUTO")
    assert result.provider == "MT5_REFERENCE"
    assert result.source_symbol == "XAUUSD.m"
    assert result.quote_basis == "BID"
    assert result.capability_provenance.scope == "RUNTIME_OBSERVATION"
