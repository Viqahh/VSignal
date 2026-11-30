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
from app.cross_asset.mt5_reference import (
    Mt5ReferenceProvider,
    _check_continuity,
    _clock_proof,
    _session_proof,
)
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.scanner.models import eligible_scanner_universe

BASE = (int(datetime.now(UTC).timestamp()) // 900 - 4) * 900
ALL_WEEK = "".join(f"{day}:0-86400;" for day in range(7))
PRODUCT = {
    "symbol": "XAUUSD.m", "product_kind": "SPOT_METAL", "evidence_id": "broker-spec-001",
    "description": "Gold spot", "currency_base": "XAU", "currency_profit": "USD",
    "contract_size": "100.00000000", "tick_size": "0.01000000", "digits": 2,
    "trade_calc_mode": 0, "quote_basis": "BID",
}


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
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF", json.dumps({"XAUUSD": PRODUCT}))
    now = int(datetime.now(UTC).timestamp())
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_CLOCK_PROOF", json.dumps([
        {"utc_start": now - 30 * 86400, "offset_seconds": 7200,
         "evidence_id": "broker-clock-1"},
    ]))
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_SESSION_PROOF", json.dumps({
        "XAUUSD.m": {"sessions": ALL_WEEK, "quote_sessions": ALL_WEEK,
                     "valid_from": now - 30 * 86400,
                     "valid_until": now + 86400, "evidence_id": "broker-session-1"},
    }))
    return files


def write_page(files, *, bars=None, **changes):
    now = int(datetime.now(UTC).timestamp())
    page = {
        "schema": 1, "login": "12345", "server": "Reference-Demo",
        "instrument": "XAUUSD", "symbol": "XAUUSD.m", "timeframe": "M15",
        "read_utc_epoch": now, "broker_epoch": now + 7200,
        "quote_basis": "BID", "currency_base": "XAU", "currency_profit": "USD",
        "description": "Gold spot", "contract_size": "100.00000000",
        "tick_size": "0.01000000", "digits": 2, "trade_calc_mode": 0,
        "sessions": ALL_WEEK, "quote_sessions": ALL_WEEK, "bars": bars or [
            {"time": BASE + 900 * index + 7200,
             "open": "10", "high": "11", "low": "9", "close": "10.5"}
            for index in (2, 3)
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
        datetime.fromtimestamp(BASE + 900 * index, UTC) for index in (2, 3)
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


def test_product_identity_requires_reviewed_exact_spec(configured, monkeypatch):
    write_page(configured, contract_size="1.00000000")
    with pytest.raises(CrossAssetDataInvalid, match="specifications changed"):
        fetch()
    monkeypatch.delenv("VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF")
    with pytest.raises(CrossAssetProviderNotConfigured, match="PRODUCT_PROOF"):
        fetch()


def test_reviewed_gold_cfd_uses_cfd_identity_not_metal_currency(configured, monkeypatch):
    cfd = {**PRODUCT, "product_kind": "GOLD_CFD", "currency_base": "USD",
           "trade_calc_mode": 4, "evidence_id": "broker-gold-cfd-001"}
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF", json.dumps({"XAUUSD": cfd}))
    write_page(configured, currency_base="USD", trade_calc_mode=4)
    assert len(fetch()) == 2
    write_page(configured, currency_base="USD", trade_calc_mode=4,
               description="Unrelated index")
    with pytest.raises(CrossAssetDataInvalid):
        fetch()


def test_stale_export_fails_closed(configured):
    path = write_page(configured, read_utc_epoch=1)
    os.utime(path, (1, 1))
    with pytest.raises(CrossAssetDataUnavailable):
        fetch()


def test_open_session_without_latest_closed_bar_is_stale(configured):
    older = [
        {"time": BASE + 900 * index + 7200,
         "open": "10", "high": "11", "low": "9", "close": "10.5"}
        for index in (0, 1)
    ]
    write_page(configured, bars=older)
    with pytest.raises(CrossAssetDataInvalid, match="unexpected trading-session gap"):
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
    with pytest.raises(CrossAssetDataInvalid, match="unexpected trading-session gap"):
        fetch()


def test_changed_overlap_is_rejected_without_replacing_cached_bar(configured):
    write_page(configured)
    assert len(fetch()) == 2
    changed = [
        {"time": BASE + 900 * index + 7200,
         "open": "10", "high": "11", "low": "9", "close": "10.6"}
        for index in (2, 3)
    ]
    write_page(configured, bars=changed)
    with pytest.raises(CrossAssetDataInvalid, match="overlap conflict"):
        fetch()


def test_cache_gap_rejection_rolls_back_new_bars(configured):
    write_page(configured)
    assert len(fetch()) == 2
    later = tuple(CrossAssetCandle(
        provider=CrossAssetProviderId.MT5_REFERENCE, instrument="XAUUSD",
        asset_class="METAL", timeframe="M15",
        open_time=datetime.fromtimestamp(BASE + 900 * index, UTC),
        open="10", high="11", low="9", close="10.5", volume=None,
        is_closed=True, source_symbol="XAUUSD.m", quote_basis="BID",
    ) for index in (5, 6))
    now = int(datetime.now(UTC).timestamp())
    offset_at, _ = _clock_proof(now, now + 7200)
    with pytest.raises(CrossAssetDataInvalid, match="unexpected trading-session gap"):
        Mt5ReferenceProvider._remember(
            later, login="12345", server="Reference-Demo", limit=120,
            session_proof=_session_proof("XAUUSD.m", ALL_WEEK, ALL_WEEK, now),
            offset_at=offset_at,
        )
    with sqlite3.connect(configured.parents[1] / "reference-cache.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM candles").fetchone()[0] == 2


def test_changed_broker_proof_cannot_mix_cached_history(configured, monkeypatch):
    write_page(configured)
    assert len(fetch()) == 2
    changed = {**PRODUCT, "evidence_id": "broker-spec-002"}
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF", json.dumps({"XAUUSD": changed}))
    with pytest.raises(CrossAssetDataInvalid, match="proof changed"):
        fetch()


def test_verified_weekend_closure_and_unexpected_gap():
    friday = int(datetime(2026, 11, 27, 21, tzinfo=UTC).timestamp())
    monday = int(datetime(2026, 11, 30, 0, tzinfo=UTC).timestamp())
    def bar(epoch):
        return CrossAssetCandle(
            provider=CrossAssetProviderId.MT5_REFERENCE, instrument="XAUUSD",
            asset_class="METAL", timeframe="H1",
            open_time=datetime.fromtimestamp(epoch, UTC), open="10", high="11",
            low="9", close="10", volume=None, is_closed=True,
            source_symbol="XAUUSD.m", quote_basis="BID",
        )
    proof = ({"valid_from": friday, "valid_until": monday + 86400},
             [(day * 86400, day * 86400 + 22 * 3600) for day in range(1, 6)])
    _check_continuity((bar(friday), bar(monday)), proof, lambda _epoch: 0)
    with pytest.raises(CrossAssetDataInvalid, match="unexpected trading-session gap"):
        _check_continuity((bar(friday - 3600), bar(friday + 3600)), proof,
                          lambda _epoch: 0)


def test_ambiguous_dst_local_hour_is_refused(monkeypatch):
    transition = int(datetime(2026, 10, 25, 1, tzinfo=UTC).timestamp())
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_CLOCK_PROOF", json.dumps([
        {"utc_start": transition - 90 * 86400, "offset_seconds": 10800,
         "evidence_id": "broker-summer-001"},
        {"utc_start": transition, "offset_seconds": 7200,
         "evidence_id": "broker-winter-001"},
    ]))
    read = transition + 86400
    _, utc_of = _clock_proof(read, read + 7200)
    ambiguous = int(datetime(2026, 10, 25, 3, 30, tzinfo=UTC).timestamp())
    with pytest.raises(CrossAssetDataInvalid, match="ambiguous"):
        utc_of(ambiguous)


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


def test_cache_keeps_recent_bars_by_count_across_long_closure(configured):
    start = BASE - 900 * 700
    def bar(epoch):
        return CrossAssetCandle(
            provider=CrossAssetProviderId.MT5_REFERENCE, instrument="XAUUSD",
            asset_class="METAL", timeframe="M15",
            open_time=datetime.fromtimestamp(epoch, UTC), open="10", high="11",
            low="9", close="10", volume=None, is_closed=True,
            source_symbol="XAUUSD.m", quote_basis="BID",
        )
    candles = tuple(bar(start + 900 * index) for index in (0, 1, 2, 600, 601))
    proof = ({"valid_from": start, "valid_until": BASE + 86400,
              "evidence_id": "broker-session-1"}, [])
    history = Mt5ReferenceProvider._remember(
        candles, login="12345", server="Reference-Demo", limit=120,
        session_proof=proof, offset_at=lambda _epoch: 7200,
    )
    assert [item.open_time for item in history] == [item.open_time for item in candles]


def _h1(epoch):
    return CrossAssetCandle(
        provider=CrossAssetProviderId.MT5_REFERENCE, instrument="XAUUSD",
        asset_class="METAL", timeframe="H1",
        open_time=datetime.fromtimestamp(epoch, UTC), open="10", high="11",
        low="9", close="10", volume=None, is_closed=True,
        source_symbol="XAUUSD.m", quote_basis="BID",
    )


HOLIDAY = int(datetime(2026, 11, 26, 18, tzinfo=UTC).timestamp())
TRADING = [(day * 86400, day * 86400 + 22 * 3600) for day in range(1, 6)]


def _holiday_proof(closures):
    return ({"valid_from": HOLIDAY - 86400, "valid_until": HOLIDAY + 86400,
             "evidence_id": "broker-session-1", "closures": closures}, TRADING)


def test_verified_early_close_accepts_only_fully_covered_missing_bars():
    bars = (_h1(HOLIDAY), _h1(HOLIDAY + 5 * 3600))  # 19:00-22:00 missing, in session
    closure = {"utc_start": HOLIDAY + 3600, "utc_end": HOLIDAY + 4 * 3600,
               "evidence_id": "broker-holiday-20261126"}
    _check_continuity(bars, _holiday_proof([closure]), lambda _epoch: 0)
    short = {**closure, "utc_end": HOLIDAY + 3 * 3600}
    with pytest.raises(CrossAssetDataInvalid, match="unexpected trading-session gap"):
        _check_continuity(bars, _holiday_proof([short]), lambda _epoch: 0)
    with pytest.raises(CrossAssetDataInvalid, match="unexpected trading-session gap"):
        _check_continuity(bars, _holiday_proof([]), lambda _epoch: 0)


@pytest.mark.parametrize("closure", [
    {"utc_start": 10, "utc_end": 5, "evidence_id": "broker-holiday-1"},
    {"utc_start": 0, "utc_end": 8 * 86400, "evidence_id": "broker-holiday-1"},
    {"utc_start": 0, "utc_end": 3600, "evidence_id": "short"},
    {"utc_start": 0, "utc_end": 3600, "evidence_id": "broker-holiday-1", "note": "x"},
    {"utc_start": -90000, "utc_end": 3600, "evidence_id": "broker-holiday-1"},
])
def test_invalid_or_out_of_window_closure_evidence_is_refused(configured, monkeypatch, closure):
    now = int(datetime.now(UTC).timestamp())
    bounded = {key: value + now if key.startswith("utc_") else value
               for key, value in closure.items()}
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_SESSION_PROOF", json.dumps({"XAUUSD.m": {
        "sessions": ALL_WEEK, "quote_sessions": ALL_WEEK, "valid_from": now - 86400,
        "valid_until": now + 86400, "evidence_id": "broker-session-1",
        "closures": [bounded],
    }}))
    with pytest.raises(CrossAssetProviderNotConfigured, match="closure evidence"):
        _session_proof("XAUUSD.m", ALL_WEEK, ALL_WEEK, now)


def test_expired_session_evidence_is_refused(configured, monkeypatch):
    now = int(datetime.now(UTC).timestamp())
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_SESSION_PROOF", json.dumps({"XAUUSD.m": {
        "sessions": ALL_WEEK, "quote_sessions": ALL_WEEK, "valid_from": now - 86400,
        "valid_until": now - 60, "evidence_id": "broker-session-1", "closures": [],
    }}))
    write_page(configured)
    with pytest.raises(CrossAssetProviderNotConfigured, match="session evidence"):
        fetch()


def test_calendar_update_keeps_cache_but_clock_change_requires_recovery(configured, monkeypatch):
    write_page(configured)
    assert len(fetch()) == 2
    now = int(datetime.now(UTC).timestamp())
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_SESSION_PROOF", json.dumps({"XAUUSD.m": {
        "sessions": ALL_WEEK, "quote_sessions": ALL_WEEK, "valid_from": now - 30 * 86400,
        "valid_until": now + 86400, "evidence_id": "broker-session-2",
        "closures": [{"utc_start": now - 86400, "utc_end": now - 82800,
                      "evidence_id": "broker-holiday-2"}],
    }}))
    assert len(fetch()) == 2
    with sqlite3.connect(configured.parents[1] / "reference-cache.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM candles").fetchone()[0] == 2
    monkeypatch.setenv("VSIGNAL_MT5_REFERENCE_CLOCK_PROOF", json.dumps([
        {"utc_start": now - 30 * 86400, "offset_seconds": 7200,
         "evidence_id": "broker-clock-2"},
    ]))
    with pytest.raises(CrossAssetDataInvalid, match="recover cache"):
        fetch()
