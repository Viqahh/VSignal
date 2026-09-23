from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.cross_asset_analysis import get_clock, get_gateway
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.main import app

NOW = datetime(2026, 9, 23, 12, tzinfo=UTC)


def _candles() -> tuple[CrossAssetCandle, ...]:
    start = NOW - timedelta(minutes=15 * 61)
    return tuple(
        CrossAssetCandle(
            provider=CrossAssetProviderId.TWELVE_DATA,
            instrument="EURUSD",
            asset_class="FOREX",
            timeframe="M15",
            open_time=start + timedelta(minutes=15 * index),
            open=Decimal("1.10") + Decimal("0.001") * index,
            high=Decimal("1.103") + Decimal("0.001") * index,
            low=Decimal("1.099") + Decimal("0.001") * index,
            close=Decimal("1.102") + Decimal("0.001") * index,
            volume=None,
            is_closed=True,
        )
        for index in range(60)
    )


class Gateway:
    def __init__(self) -> None:
        self.calls = 0

    def fetch(self, *_args, **_kwargs):
        self.calls += 1
        return _candles()


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _client(gateway: Gateway) -> TestClient:
    app.dependency_overrides[get_gateway] = lambda: gateway
    app.dependency_overrides[get_clock] = lambda: lambda: NOW
    return TestClient(app, raise_server_exceptions=False)


def test_supported_analysis_uses_dedicated_cross_asset_boundary() -> None:
    gateway = Gateway()
    response = _client(gateway).post(
        "/api/v1/cross-assets/analysis",
        json={
            "instrument": "EURUSD",
            "timeframe": "M15",
            "style": "DAY_TRADE",
            "strategy": "TREND_FOLLOWING",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["instrument"] == "EURUSD"
    assert body["data_shape"] == "OHLC"
    assert body["direction"] == "BUY"
    assert body["confidence"] is None
    assert gateway.calls == 1


def test_arbitrary_provider_ticker_is_not_accepted() -> None:
    gateway = Gateway()
    response = _client(gateway).post(
        "/api/v1/cross-assets/analysis",
        json={
            "instrument": "EURUSD",
            "timeframe": "M15",
            "style": "DAY_TRADE",
            "strategy": "AUTO",
            "provider_ticker": "EVIL/USD",
        },
    )
    assert response.status_code == 422
    assert gateway.calls == 0


@pytest.mark.parametrize("instrument", ["XAGUSD", "NDX", "DAX40"])
def test_unsupported_market_returns_stable_typed_error_without_provider_call(
    instrument: str,
) -> None:
    gateway = Gateway()
    response = _client(gateway).post(
        "/api/v1/cross-assets/analysis",
        json={
            "instrument": instrument,
            "timeframe": "M15" if instrument == "XAGUSD" else "D1",
            "style": "DAY_TRADE" if instrument == "XAGUSD" else "SWING",
            "strategy": "AUTO",
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "CROSS_ASSET_ANALYSIS_UNAVAILABLE"
    assert gateway.calls == 0
