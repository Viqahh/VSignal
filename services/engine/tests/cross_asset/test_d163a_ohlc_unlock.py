"""D163A free OHLC capability acceptance regressions — offline only."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from pydantic import SecretStr

import app.api.cross_assets as cross_assets_api
from app.cross_asset import (
    VERIFIED_CAPABILITIES,
    CrossAssetDataStatus,
    CrossAssetProviderId,
    DataKind,
    build_catalog,
)
from app.cross_asset.providers import PROVIDER_MAPPINGS
from app.cross_asset.quotes import DailyOhlcBar
from app.cross_asset.settings import CrossAssetSettings
from app.main import app


def test_d163a_01_only_live_verified_indices_are_promoted():
    assert PROVIDER_MAPPINGS["SPX"].provider is CrossAssetProviderId.FMP
    assert PROVIDER_MAPPINGS["SPX"].provider_ticker == "^GSPC"
    assert PROVIDER_MAPPINGS["DJI"].provider is CrossAssetProviderId.FMP
    assert PROVIDER_MAPPINGS["DJI"].provider_ticker == "^DJI"

    # NDX has no live provider: the live Nasdaq-100 product is the separately
    # identified FP Markets cTrader instrument US100, never an NDX alias.
    assert PROVIDER_MAPPINGS["NDX"].provider is None
    assert PROVIDER_MAPPINGS["NDX"].provider_ticker is None
    assert PROVIDER_MAPPINGS["US100"].provider is CrossAssetProviderId.CTRADER
    assert PROVIDER_MAPPINGS["US100"].provider_ticker == "US100"
    assert PROVIDER_MAPPINGS["DAX40"].provider is None
    assert PROVIDER_MAPPINGS["DAX40"].provider_ticker is None


def test_d163a_02_new_passes_are_exact_evidence():
    for instrument in ("SPX", "DJI"):
        records = [
            record
            for record in VERIFIED_CAPABILITIES[instrument]
            if record.verified_in == "D163A"
        ]
        assert len(records) == 1
        record = records[0]
        assert record.provider == "FMP"
        assert record.instrument == instrument
        assert record.data_kind is DataKind.D1_CANDLES
        assert record.timeframe == "D1"


def test_d163a_03_catalog_recognizes_fmp_credential_presence():
    settings = CrossAssetSettings(
        _env_file=None,
        fmp_api_key=SecretStr("configured"), massive_api_key=None
    )
    by_instrument = {
        entry.instrument: entry for entry in build_catalog(settings=settings).instruments
    }

    for instrument in ("SPX", "DJI"):
        assert by_instrument[instrument].provider == "FMP"
        assert (
            by_instrument[instrument].data_status
            is CrossAssetDataStatus.PROVIDER_CONFIGURED
        )
    # NDX retains no live provider; US100 is its own product on cTrader.
    assert by_instrument["NDX"].provider is None
    assert by_instrument["US100"].provider == "CTRADER"
    assert by_instrument["NDX"].data_status is CrossAssetDataStatus.PROVIDER_NOT_AVAILABLE
    assert by_instrument["DAX40"].provider is None
    assert by_instrument["DAX40"].data_status is CrossAssetDataStatus.PROVIDER_NOT_AVAILABLE


class _FakeFmp:
    def fetch_index_daily(self, *, instrument: str, limit: int):
        assert instrument == "SPX"
        assert limit == 5
        return (
            DailyOhlcBar(
                provider="FMP",
                instrument="SPX",
                session_date=date(2026, 9, 22),
                open=Decimal("1"),
                high=Decimal("2"),
                low=Decimal("0.5"),
                close=Decimal("1.5"),
                volume=None,
            ),
        )

    def close(self) -> None:
        pass


def test_d163a_04_d1_endpoint_dispatches_to_fmp_without_inventing_time(monkeypatch):
    monkeypatch.setattr(cross_assets_api, "FmpIndexProvider", _FakeFmp)

    response = TestClient(app).get(
        "/api/v1/cross-assets/SPX/candles?timeframe=D1&limit=5"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["instrument"] == "SPX"
    assert body["timeframe"] == "D1"
    assert body["count"] == 1
    assert body["candles"][0]["session_date"] == "2026-09-22"
    assert body["candles"][0]["volume"] is None
    assert "open_time" not in body["candles"][0]


def test_d163a_05_fmp_mapping_remains_d1_only():
    response = TestClient(app).get(
        "/api/v1/cross-assets/SPX/candles?timeframe=H1&limit=5"
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == (
        "CROSS_ASSET_PROVIDER_TIMEFRAME_UNSUPPORTED"
    )
