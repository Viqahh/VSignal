from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import SecretStr

from app.api import cross_asset_analysis_service as service_module
from app.api.cross_asset_analysis_service import (
    CrossAssetAnalysisService,
    LiveCrossAssetMarketDataGateway,
    resolve_runtime_capability,
)
from app.api.scanner_service import DailyScannerService
from app.cross_asset.capability import (
    D163F1_PROBE_PLAN,
    FORBIDDEN_INDEX_SUBSTITUTES,
    MASSIVE_CANDIDATES,
    VERIFIED_CAPABILITIES,
    CapabilityStatus,
    DataKind,
)
from app.cross_asset.errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetEntitlementUnavailable,
    CrossAssetProviderNotConfigured,
    CrossAssetRateLimited,
)
from app.cross_asset.massive import MassiveCrossAssetProvider
from app.cross_asset.preflight import run_free_preflight
from app.cross_asset.providers import (
    PROVIDER_MAPPINGS,
    CrossAssetCandle,
    CrossAssetProviderId,
)
from app.cross_asset.quotes import DailyOhlcBar
from app.cross_asset.runtime import StaleCrossAssetData
from app.cross_asset.settings import CrossAssetSettings
from app.multi_strategy.domain import StrategyFamily
from app.scanner import ScannerItemStatus, ScannerUnavailableReason
from app.trading_modes.domain import TradingStyle

NOW = datetime(2026, 9, 24, 12, tzinfo=UTC)
SCANNER_REFERENCE_TIME = datetime(2026, 9, 24, 18, 8, tzinfo=UTC)


def _settings(key: str | None) -> CrossAssetSettings:
    return CrossAssetSettings(
        massive_base_url="https://massive.invalid",
        massive_api_key=SecretStr(key) if key is not None else None,
    )


class Counter:
    def __init__(self, handler):
        self.handler = handler
        self.count = 0
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.count += 1
        self.requests.append(request)
        return self.handler(request)


def _provider(handler, *, key: str | None = "k", clock=lambda: NOW):
    counter = Counter(handler)
    client = httpx.Client(
        transport=httpx.MockTransport(counter), base_url="https://massive.invalid"
    )
    return MassiveCrossAssetProvider(
        _settings(key), client=client, clock=clock
    ), counter


def _rows(*, count: int = 61, step: timedelta = timedelta(minutes=1)):
    start = NOW - step * (count + 1)
    return [
        {
            "t": int((start + step * index).timestamp() * 1000),
            "o": 100 + index,
            "h": 102 + index,
            "l": 99 + index,
            "c": 101 + index,
            "v": 999,
        }
        for index in range(count)
    ]


def _rows_ending_at(latest_open: datetime, *, count: int = 120):
    start = latest_open - timedelta(hours=count - 1)
    return [
        {
            "t": int((start + timedelta(hours=index)).timestamp() * 1000),
            "o": 100 + index,
            "h": 102 + index,
            "l": 99 + index,
            "c": 101 + index,
            "v": 999,
        }
        for index in range(count)
    ]


def test_d163f1_candidate_plan_is_closed_and_does_not_repeat_d163f() -> None:
    assert dict(MASSIVE_CANDIDATES) == {
        "XAUUSD": "C:XAUUSD",
        "XAGUSD": "C:XAGUSD",
        "NDX": "I:NDX",
    }
    assert len(D163F1_PROBE_PLAN) == 15
    assert len(
        {(probe.instrument, probe.timeframe) for probe in D163F1_PROBE_PLAN}
    ) == 15
    assert {(probe.instrument, probe.timeframe) for probe in D163F1_PROBE_PLAN} == {
        ("XAUUSD", "D1"),
        *(("XAGUSD", timeframe) for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4", "D1")),
        *(("NDX", timeframe) for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4", "D1")),
    }
    assert set(MASSIVE_CANDIDATES.values()).isdisjoint(FORBIDDEN_INDEX_SUBSTITUTES)


def test_d163f1_intraday_is_real_closed_ohlc_with_no_fake_volume() -> None:
    body = {"ticker": "C:XAGUSD", "status": "OK", "results": _rows()}
    provider, counter = _provider(lambda _request: httpx.Response(200, json=body))
    candles = provider.probe_candidate(
        instrument="XAGUSD", timeframe="M1", limit=60
    )
    assert counter.count == 1
    assert len(candles) == 60
    assert all(isinstance(candle, CrossAssetCandle) for candle in candles)
    assert all(candle.provider is CrossAssetProviderId.MASSIVE for candle in candles)
    assert all(candle.instrument == "XAGUSD" for candle in candles)
    assert all(candle.timeframe == "M1" and candle.is_closed for candle in candles)
    assert all(candle.volume is None for candle in candles)
    assert [candle.open_time for candle in candles] == sorted(
        candle.open_time for candle in candles
    )
    assert "apiKey" not in str(counter.requests[0].url)
    assert counter.requests[0].headers["Authorization"] == "Bearer k"


def test_d163f1_daily_stays_date_keyed() -> None:
    rows = _rows(count=61, step=timedelta(days=1))
    body = {"ticker": "I:NDX", "status": "OK", "results": rows}
    provider, _ = _provider(lambda _request: httpx.Response(200, json=body))
    bars = provider.probe_candidate_daily(instrument="NDX", limit=60)
    assert len(bars) == 60
    assert all(isinstance(bar, DailyOhlcBar) for bar in bars)
    assert all(bar.provider == "MASSIVE" and bar.volume is None for bar in bars)
    assert "open_time" not in bars[0].model_dump()


def test_d163f1_missing_credential_and_non_candidate_make_zero_requests() -> None:
    provider, counter = _provider(
        lambda _request: pytest.fail("request must not be made"), key=None
    )
    with pytest.raises(CrossAssetProviderNotConfigured):
        provider.probe_candidate(instrument="XAGUSD", timeframe="M1")
    assert counter.count == 0

    configured, configured_counter = _provider(
        lambda _request: pytest.fail("request must not be made")
    )
    with pytest.raises(CrossAssetProviderNotConfigured):
        configured.probe_candidate(instrument="SPX", timeframe="M1")
    assert configured_counter.count == 0


def test_d163f1_identity_and_free_boundaries_fail_closed() -> None:
    wrong, _ = _provider(
        lambda _request: httpx.Response(
            200, json={"ticker": "C:XAUUSD", "status": "OK", "results": _rows()}
        )
    )
    with pytest.raises(CrossAssetDataInvalid):
        wrong.probe_candidate(instrument="XAGUSD", timeframe="M1")

    for status, expected in ((403, CrossAssetEntitlementUnavailable), (429, CrossAssetRateLimited)):
        provider, counter = _provider(
            lambda _request, code=status: httpx.Response(code, text="secret refusal")
        )
        with pytest.raises(expected) as excinfo:
            provider.probe_candidate(instrument="XAGUSD", timeframe="M1")
        assert counter.count == 1
        assert "secret refusal" not in str(excinfo.value)


def test_d163f1_preflight_requires_60_rows_and_never_leaks_key() -> None:
    body = {"ticker": "C:XAGUSD", "status": "OK", "results": _rows(count=59)}
    provider, counter = _provider(lambda _request: httpx.Response(200, json=body))
    probe = next(
        item
        for item in D163F1_PROBE_PLAN
        if item.instrument == "XAGUSD" and item.timeframe == "M1"
    )
    report = run_free_preflight(
        settings=_settings("massive-secret"),
        plan=(probe,),
        massive_factory=lambda: provider,
    )
    assert counter.count == report.total_requests == 1
    assert report[0].status is CapabilityStatus.BLOCKED
    assert report[0].sample_count == 59
    assert "massive-secret" not in report[0].model_dump_json()


def test_d163f1_missing_credential_preflight_spends_zero_requests() -> None:
    probe = D163F1_PROBE_PLAN[0]
    report = run_free_preflight(settings=_settings(None), plan=(probe,))
    assert report.total_requests == 0
    assert report[0].status is CapabilityStatus.CREDENTIAL_MISSING


def test_d163f1_promotes_exactly_the_15_pass_rows() -> None:
    promoted = [
        evidence
        for records in VERIFIED_CAPABILITIES.values()
        for evidence in records
        if evidence.verified_in == "D163F.1"
    ]
    assert len(promoted) == 15
    assert {
        (evidence.instrument, evidence.timeframe) for evidence in promoted
    } == {(probe.instrument, probe.timeframe) for probe in D163F1_PROBE_PLAN}
    assert all(evidence.provider == "MASSIVE" for evidence in promoted)
    assert PROVIDER_MAPPINGS["XAGUSD"].provider is CrossAssetProviderId.MASSIVE
    assert PROVIDER_MAPPINGS["NDX"].provider is CrossAssetProviderId.MASSIVE
    assert PROVIDER_MAPPINGS["XAUUSD"].provider is CrossAssetProviderId.TWELVE_DATA


def test_d163f1_runtime_dispatches_exact_massive_timeframe(monkeypatch) -> None:
    calls: list[tuple[str, str | None, int]] = []

    class FakeMassive:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def fetch_candles(self, *, instrument: str, timeframe: str, limit: int):
            calls.append((instrument, timeframe, limit))
            return ()

        def fetch_daily(self, *, instrument: str, limit: int):
            calls.append((instrument, None, limit))
            return ()

    monkeypatch.setattr(service_module, "MassiveCrossAssetProvider", FakeMassive)
    gateway = LiveCrossAssetMarketDataGateway()
    gateway.fetch(
        resolve_runtime_capability(instrument="XAGUSD", timeframe="H4"),
        instrument="XAGUSD",
        limit=120,
    )
    gateway.fetch(
        resolve_runtime_capability(instrument="XAUUSD", timeframe="D1"),
        instrument="XAUUSD",
        limit=120,
    )
    assert calls == [("XAGUSD", "H4", 120), ("XAUUSD", None, 120)]


def test_d163f1_one_provider_per_ohlc_cell() -> None:
    """Runtime dispatch resolves a cell by scanning evidence, so a second
    provider for the same cell would make the served feed depend on evidence
    ordering. XAUUSD is genuinely mixed (Twelve Data intraday, Massive D1),
    which is exactly where such ambiguity would bite."""
    ohlc = (DataKind.INTRADAY_CANDLES, DataKind.D1_CANDLES)
    for instrument, records in VERIFIED_CAPABILITIES.items():
        cells = [
            (record.data_kind, record.timeframe)
            for record in records
            if record.data_kind in ohlc
        ]
        assert len(cells) == len(set(cells)), instrument

    by_cell = {
        (record.timeframe): record.provider
        for record in VERIFIED_CAPABILITIES["XAUUSD"]
        if record.data_kind in ohlc
    }
    assert by_cell["D1"] == "MASSIVE"
    assert {by_cell[tf] for tf in ("M1", "M5", "M15", "M30", "H1", "H4")} == {
        "TWELVE_DATA"
    }


@pytest.mark.parametrize(
    ("instrument", "ticker", "latest_open"),
    (
        ("XAGUSD", "C:XAGUSD", datetime(2026, 9, 23, 23, tzinfo=UTC)),
        ("NDX", "I:NDX", datetime(2026, 9, 23, 21, tzinfo=UTC)),
    ),
)
def test_d163g2_massive_h1_payload_is_rejected_only_at_freshness(
    monkeypatch, instrument: str, ticker: str, latest_open: datetime
) -> None:
    """The D163F.1-safe observations parse as real closed OHLC, then fail
    the unchanged H1 active-session freshness budget at Scanner time."""
    body = {
        "ticker": ticker,
        "status": "OK",
        "results": _rows_ending_at(latest_open),
    }
    provider, counter = _provider(
        lambda _request: httpx.Response(200, json=body),
        clock=lambda: SCANNER_REFERENCE_TIME,
    )
    monkeypatch.setattr(
        service_module, "MassiveCrossAssetProvider", lambda: provider
    )

    service = CrossAssetAnalysisService(
        LiveCrossAssetMarketDataGateway(), clock=lambda: SCANNER_REFERENCE_TIME
    )
    with pytest.raises(
        StaleCrossAssetData,
        match="latest H1 market data is too old for analysis",
    ):
        service.analyze(
            instrument=instrument,
            timeframe="H1",
            style=TradingStyle.DAY_TRADE,
            strategy=StrategyFamily.AUTO,
        )

    assert counter.count == 1


def test_d163g2_scanner_maps_stale_massive_payloads_to_unavailable() -> None:
    bodies = {
        "XAGUSD": {
            "ticker": "C:XAGUSD",
            "status": "OK",
            "results": _rows_ending_at(datetime(2026, 9, 23, 23, tzinfo=UTC)),
        },
        "NDX": {
            "ticker": "I:NDX",
            "status": "OK",
            "results": _rows_ending_at(datetime(2026, 9, 23, 21, tzinfo=UTC)),
        },
    }

    class MassiveFixtureGateway:
        def fetch(self, capability, *, instrument: str, limit: int):
            if capability.provider != "MASSIVE":
                raise CrossAssetDataUnavailable("not part of this fixture")
            provider, _ = _provider(
                lambda _request: httpx.Response(200, json=bodies[instrument]),
                clock=lambda: SCANNER_REFERENCE_TIME,
            )
            return provider.fetch_candles(
                instrument=instrument, timeframe="H1", limit=limit
            )

    class EmptyCryptoMarketData:
        def get_candles(self, **_kwargs):
            return ()

    result = DailyScannerService(
        EmptyCryptoMarketData(),
        cross_asset_gateway=MassiveFixtureGateway(),
        clock=lambda: SCANNER_REFERENCE_TIME,
    ).scan(timeframe="H1")
    by_symbol = {item.symbol: item for item in result.items}

    for instrument in ("XAGUSD", "NDX"):
        assert by_symbol[instrument].status is ScannerItemStatus.UNAVAILABLE
        assert (
            by_symbol[instrument].unavailable_reason
            is ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE
        )
