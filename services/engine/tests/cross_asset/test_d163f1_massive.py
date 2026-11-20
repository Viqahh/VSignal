from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from pydantic import SecretStr

from app.api import cross_asset_analysis_service as service_module
from app.api.cross_asset_analysis_service import (
    CrossAssetAnalysisService,
    LiveCrossAssetMarketDataGateway,
    resolve_runtime_capability,
)
from app.cross_asset.capability import (
    D163F1_PROBE_PLAN,
    FORBIDDEN_INDEX_SUBSTITUTES,
    MASSIVE_CANDIDATES,
    NEVER_IMPLICIT_PROVIDERS,
    VERIFIED_CAPABILITIES,
    CapabilityEvidence,
    CapabilityStatus,
    DataKind,
)
from app.cross_asset.domain import CANONICAL_INSTRUMENTS
from app.cross_asset.errors import (
    CrossAssetDataInvalid,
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
from app.cross_asset.runtime import (
    INTRADAY_ACTIVE_MAX_AGE,
    CapabilityUnavailable,
    DataShape,
    RuntimeCapability,
    StaleCrossAssetData,
    analyze_cross_asset,
)
from app.cross_asset.settings import CrossAssetSettings
from app.multi_strategy.domain import StrategyFamily
from app.scanner import eligible_scanner_universe
from app.trading_modes.domain import TradingStyle

NOW = datetime(2026, 9, 24, 12, tzinfo=UTC)
SCANNER_REFERENCE_TIME = datetime(2026, 9, 24, 18, 8, tzinfo=UTC)


def _settings(key: str | None) -> CrossAssetSettings:
    return CrossAssetSettings(
        _env_file=None,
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


def test_massive_keeps_only_the_daily_cells_that_survived_the_freshness_audit() -> None:
    """D163F.1 probed 15 cells and promoted all 15; only 3 are live-usable.

    The other 12 were intraday cells whose PASS meant "the provider
    returned bars", not "the provider returned current bars" -- Massive
    publishes a UTC day only after that day closes. Silver's surviving
    daily cell then moved to cTrader with the rest of its timeframes, and
    the Nasdaq-100 daily cell left with NDX, so XAUUSD D1 is all that
    remains. The probe plan is deliberately still the wider one: probing
    a cell and accepting it are different acts.
    """
    promoted = [
        evidence
        for records in VERIFIED_CAPABILITIES.values()
        for evidence in records
        if evidence.verified_in == "D163F.1"
    ]
    assert {
        (evidence.instrument, evidence.timeframe) for evidence in promoted
    } == {("XAUUSD", "D1")}
    assert all(evidence.provider == "MASSIVE" for evidence in promoted)
    assert all(evidence.data_kind is DataKind.D1_CANDLES for evidence in promoted)
    # Every accepted cell is still one the probe plan actually covered.
    planned = {(probe.instrument, probe.timeframe) for probe in D163F1_PROBE_PLAN}
    assert {
        (evidence.instrument, evidence.timeframe) for evidence in promoted
    } <= planned
    assert PROVIDER_MAPPINGS["XAGUSD"].provider is CrossAssetProviderId.CTRADER
    assert PROVIDER_MAPPINGS["NDX"].provider is None
    assert PROVIDER_MAPPINGS["XAUUSD"].provider is CrossAssetProviderId.TWELVE_DATA


def test_d163f1_runtime_dispatches_exact_massive_timeframe(monkeypatch) -> None:
    calls: list[tuple[str, str | None, int]] = []

    class FakeMassive:
        def __init__(self, *, clock):
            self.clock = clock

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
        resolve_runtime_capability(instrument="XAUUSD", timeframe="D1"),
        instrument="XAUUSD",
        limit=120,
    )
    assert calls == [("XAUUSD", None, 120)]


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
            and record.provider not in NEVER_IMPLICIT_PROVIDERS
        ]
        assert len(cells) == len(set(cells)), instrument

    by_cell = {
        (record.timeframe): record.provider
        for record in VERIFIED_CAPABILITIES["XAUUSD"]
        if record.data_kind in ohlc and record.provider not in NEVER_IMPLICIT_PROVIDERS
    }
    assert by_cell["D1"] == "MASSIVE"
    assert {by_cell[tf] for tf in ("M1", "M5", "M15", "M30", "H1", "H4")} == {
        "TWELVE_DATA"
    }
    # The owner's own terminal is verified for Gold M15/H1 as well, and is
    # never resolved implicitly -- which is why it cannot make a cell
    # ambiguous above. Broker-first monitoring names it; nothing else can
    # land on it.
    broker = {
        record.timeframe
        for record in VERIFIED_CAPABILITIES["XAUUSD"]
        if record.provider == "MT5_BROKER"
    }
    assert broker == {"M15", "H1"}
    assert "MT5_BROKER" in NEVER_IMPLICIT_PROVIDERS


@pytest.mark.parametrize(
    ("instrument", "latest_open"),
    (
        ("XAGUSD", datetime(2026, 9, 23, 23, tzinfo=UTC)),
        ("NDX", datetime(2026, 9, 23, 21, tzinfo=UTC)),
    ),
)
def test_massive_h1_bars_still_fail_the_unchanged_freshness_budget(
    instrument: str, latest_open: datetime
) -> None:
    """The freshness rule is what caught this, and it must keep catching it.

    These are the exact D163F.1-era Massive H1 observations. They parse as
    genuine closed OHLC and are rejected only by the H1 active-session
    budget -- which this task did not widen. The capability is asserted
    directly rather than resolved, so the regression survives the cell no
    longer being promoted: this is the failure production would see were
    it ever promoted again.
    """
    assert INTRADAY_ACTIVE_MAX_AGE["H1"] == timedelta(hours=12)
    capability = RuntimeCapability(
        data_shape=DataShape.OHLC,
        timeframe="H1",
        provider="MASSIVE",
        evidence=CapabilityEvidence(
            provider="MASSIVE",
            instrument=instrument,
            data_kind=DataKind.INTRADAY_CANDLES,
            timeframe="H1",
            verified_in="D163F.1",
        ),
    )
    candles = tuple(
        CrossAssetCandle(
            provider=CrossAssetProviderId.MASSIVE,
            instrument=instrument,
            asset_class=CANONICAL_INSTRUMENTS[instrument].asset_class,
            timeframe="H1",
            open_time=latest_open - timedelta(hours=119 - index),
            open=Decimal(100 + index),
            high=Decimal(102 + index),
            low=Decimal(99 + index),
            close=Decimal(101 + index),
            volume=None,
            is_closed=True,
        )
        for index in range(120)
    )
    with pytest.raises(
        StaleCrossAssetData, match="latest H1 market data is too old for analysis"
    ):
        analyze_cross_asset(
            instrument=instrument,
            capability=capability,
            style=TradingStyle.DAY_TRADE,
            requested_strategy=StrategyFamily.AUTO,
            observations=candles,
            generated_at=SCANNER_REFERENCE_TIME,
        )


def test_unpromoted_cells_fail_before_any_provider_request(monkeypatch) -> None:
    """Fail-closed moved earlier, and got cheaper.

    Previously the Massive intraday cell resolved, a provider request was
    spent, and the stale payload was rejected at freshness. With the cell
    unpromoted the refusal happens during resolution, so a request that
    could never produce a usable answer is no longer made at all. NDX is
    the surviving example: it has no live provider in any timeframe.
    """
    instrument = "NDX"
    provider, counter = _provider(
        lambda _request: httpx.Response(200, json={}),
        clock=lambda: SCANNER_REFERENCE_TIME,
    )
    monkeypatch.setattr(service_module, "MassiveCrossAssetProvider", lambda: provider)

    service = CrossAssetAnalysisService(
        LiveCrossAssetMarketDataGateway(), clock=lambda: SCANNER_REFERENCE_TIME
    )
    with pytest.raises(CapabilityUnavailable):
        service.analyze(
            instrument=instrument,
            timeframe="H1",
            style=TradingStyle.DAY_TRADE,
            strategy=StrategyFamily.AUTO,
        )
    assert counter.count == 0


def test_scanner_universe_follows_the_evidence() -> None:
    """The Scanner universe is evidence-derived, so it moves with it.

    Silver is back in every scan on cTrader evidence; NDX is in none,
    because retiring its Massive daily cell left it with no live provider
    and US100 is not scanned under NDX's name.
    """
    for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"):
        universe = eligible_scanner_universe(timeframe)
        assert "XAGUSD" in universe
        assert "US100" in universe
        assert "NDX" not in universe
