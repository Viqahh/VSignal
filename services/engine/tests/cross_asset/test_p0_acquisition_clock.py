"""Regression: one request instant across acquisition and close validation.

MockTransport handles all Twelve Data traffic. No API key, provider egress,
production state, or wall-clock dependency is used by these tests.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
from pydantic import SecretStr

from app.api import cross_asset_analysis_service as service_module
from app.api.cross_asset_analysis_service import (
    CrossAssetAnalysisService,
    LiveCrossAssetMarketDataGateway,
    resolve_runtime_capability,
)
from app.api.scanner_service import DailyScannerService
from app.cross_asset.errors import CrossAssetRateLimited
from app.cross_asset.settings import CrossAssetSettings
from app.cross_asset.twelve_data import TwelveDataCrossAssetProvider
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

# The final row (09:59) closes at 10:00:00, between the two clocks.
# The previous 60 rows are fully closed at the request's 09:59:59 instant.
REQUEST_TIME = datetime(2026, 11, 5, 9, 59, 59, tzinfo=UTC)
FETCH_END = REQUEST_TIME + timedelta(seconds=2)
FIRST_BAR = datetime(2026, 11, 5, 8, 59, tzinfo=UTC)


def _vendor_payload() -> dict:
    values = []
    for index in range(61):
        open_time = FIRST_BAR + timedelta(minutes=index)
        close = Decimal("1.1000") + Decimal("0.0001") * index
        values.append(
            {
                "datetime": open_time.strftime("%Y-%m-%d %H:%M:%S"),
                "open": str(close - Decimal("0.0001")),
                "high": str(close + Decimal("0.0002")),
                "low": str(close - Decimal("0.0002")),
                "close": str(close),
            }
        )
    return {"meta": {"symbol": "EUR/USD", "interval": "1min"}, "values": values}


def _mock_client(counter: list[str]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        counter.append(request.url.path)
        assert request.url.path == "/time_series"
        assert request.url.params["interval"] == "1min"
        return httpx.Response(200, json=_vendor_payload())

    return httpx.Client(
        base_url="https://fixture.invalid",
        transport=httpx.MockTransport(handler),
    )


def _fixture_settings() -> CrossAssetSettings:
    return CrossAssetSettings(
        twelve_data_api_key=SecretStr("offline-test-only"),
        _env_file=None,
    )


def test_boundary_during_fetch_is_not_reclassified_as_a_closed_bar(monkeypatch) -> None:
    """Without clock injection the 09:59 bar is accepted, then runtime rejects it."""
    calls: list[str] = []
    clocks: list[datetime] = []

    with _mock_client(calls) as client:
        def provider_factory(*, clock=lambda: FETCH_END):
            clocks.append(clock())
            return TwelveDataCrossAssetProvider(
                settings=_fixture_settings(), client=client, clock=clock
            )

        monkeypatch.setattr(service_module, "TwelveDataCrossAssetProvider", provider_factory)
        build = CrossAssetAnalysisService(
            LiveCrossAssetMarketDataGateway(), clock=lambda: REQUEST_TIME
        ).build(
            instrument="EURUSD",
            timeframe="M1",
            style=TradingStyle.SCALPING,
            strategy=StrategyFamily.AUTO,
        )

    assert clocks == [REQUEST_TIME]
    assert calls == ["/time_series"]
    assert len(build.observations) == 60
    assert build.analysis.latest_observation == "2026-11-05T09:58:00Z"
    assert all(bar.open_time + timedelta(minutes=1) <= REQUEST_TIME for bar in build.observations)


def test_legacy_gateway_call_without_reference_time_retains_real_time(monkeypatch) -> None:
    """Direct callers still use the default clock, not an invented request time."""
    calls: list[str] = []
    clocks: list[datetime] = []
    monkeypatch.setattr(service_module, "default_clock", lambda: FETCH_END)

    with _mock_client(calls) as client:
        def provider_factory(*, clock=lambda: FETCH_END):
            clocks.append(clock())
            return TwelveDataCrossAssetProvider(
                settings=_fixture_settings(), client=client, clock=clock
            )

        monkeypatch.setattr(service_module, "TwelveDataCrossAssetProvider", provider_factory)
        rows = LiveCrossAssetMarketDataGateway().fetch(
            resolve_runtime_capability(instrument="EURUSD", timeframe="M1"),
            instrument="EURUSD",
            limit=120,
        )

    # With a default clock the final row is complete at the later fetch time.
    # That is intentional backward compatibility for direct gateway callers.
    assert clocks == [FETCH_END]
    assert len(rows) == 61
    assert calls == ["/time_series"]


def test_scanner_uses_the_same_instant_for_each_cross_asset() -> None:
    """No wall-clock drift is admitted across a sequential scanner iteration."""
    recorded: list[datetime | None] = []
    clock_calls = 0

    def frozen_clock() -> datetime:
        nonlocal clock_calls
        clock_calls += 1
        return REQUEST_TIME

    class RateLimitedGateway:
        def fetch(
            self, capability, *, instrument: str, limit: int,
            reference_time: datetime | None = None,
        ):
            recorded.append(reference_time)
            raise CrossAssetRateLimited("offline fixture: no provider requests")

    # Crypto stubs fail locally inside the scanner's per-symbol catch block;
    # this test is specifically about the cross-asset gateway handoff.
    scanner = DailyScannerService(
        object(),
        expanded_market_data_service=object(),
        cross_asset_gateway=RateLimitedGateway(),
        clock=frozen_clock,
    )
    scanner.scan(timeframe="M1")
    assert len(recorded) >= 2
    assert clock_calls == 1
    assert all(value == REQUEST_TIME for value in recorded)
