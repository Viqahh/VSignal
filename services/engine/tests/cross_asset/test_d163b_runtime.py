from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.api.cross_asset_analysis_service import (
    CrossAssetAnalysisService,
    resolve_runtime_capability,
)
from app.cross_asset.capability import verified_capabilities_for
from app.cross_asset.domain import CANONICAL_INSTRUMENTS
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.cross_asset.quotes import DailyOhlcBar, ReferenceSeriesPoint
from app.cross_asset.runtime import (
    D1_MAX_SESSION_AGE_DAYS,
    DAILY_REFERENCE_MAX_AGE_DAYS,
    INTRADAY_ACTIVE_MAX_AGE,
    INTRADAY_CLOSED_SESSION_MAX_AGE,
    MINIMUM_OBSERVATIONS,
    CapabilityUnavailable,
    DataShape,
    IncompatibleAnalysisInput,
    InsufficientCrossAssetHistory,
    InvalidCrossAssetHistory,
    StaleCrossAssetData,
    analyze_cross_asset,
)
from app.history.models import HistoryArtifactType, validate_artifact
from app.history.service import _summarize
from app.signals.models import Direction

NOW = datetime(2026, 9, 23, 12, tzinfo=UTC)


def _candles(
    instrument: str = "EURUSD",
    *,
    timeframe: str = "M15",
    slope: Decimal = Decimal("0.001"),
) -> tuple[CrossAssetCandle, ...]:
    if instrument in ("XAUUSD", "XAGUSD"):
        asset_class = "METAL"
    elif instrument in ("WTIUSD", "BRENTUSD"):
        asset_class = "ENERGY"
    else:
        asset_class = "FOREX"
    seconds = {
        "M1": 60,
        "M5": 300,
        "M15": 900,
        "M30": 1800,
        "H1": 3600,
        "H4": 14400,
    }[timeframe]
    start = NOW - timedelta(seconds=seconds * (MINIMUM_OBSERVATIONS + 1))
    rows = []
    for index in range(MINIMUM_OBSERVATIONS):
        close = Decimal("1.1") + slope * index
        rows.append(
            CrossAssetCandle(
                provider=CrossAssetProviderId.TWELVE_DATA,
                instrument=instrument,
                asset_class=asset_class,
                timeframe=timeframe,
                open_time=start + timedelta(seconds=seconds * index),
                open=close - slope / 2,
                high=max(close, close - slope / 2) + Decimal("0.002"),
                low=min(close, close - slope / 2) - Decimal("0.002"),
                close=close,
                volume=None,
                is_closed=True,
            )
        )
    return tuple(rows)


def _daily_bars(
    instrument: str = "SPX", *, slope: Decimal = Decimal("5")
) -> tuple[DailyOhlcBar, ...]:
    start = NOW.date() - timedelta(days=MINIMUM_OBSERVATIONS - 1)
    rows = []
    for index in range(MINIMUM_OBSERVATIONS):
        close = Decimal("5000") + slope * index
        open_price = close - slope / 2
        rows.append(
            DailyOhlcBar(
                provider="FMP",
                instrument=instrument,
                session_date=start + timedelta(days=index),
                open=open_price,
                high=max(close, open_price) + Decimal("2"),
                low=min(close, open_price) - Decimal("2"),
                close=close,
                volume=None,
            )
        )
    return tuple(rows)


def _reference(
    instrument: str = "WTIUSD", *, slope: Decimal = Decimal("0.1")
) -> tuple[ReferenceSeriesPoint, ...]:
    start = NOW.date() - timedelta(days=MINIMUM_OBSERVATIONS - 1)
    return tuple(
        ReferenceSeriesPoint(
            provider="ALPHA_VANTAGE",
            instrument=instrument,
            observed_on=start + timedelta(days=index),
            value=Decimal("70") + slope * index,
        )
        for index in range(MINIMUM_OBSERVATIONS)
    )


def test_exact_runtime_capabilities_come_from_accepted_evidence() -> None:
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD"):
        capability = resolve_runtime_capability(instrument=instrument, timeframe="M15")
        assert capability.data_shape is DataShape.OHLC
        assert capability.provider == "TWELVE_DATA"
        assert capability.evidence.verified_in == "D163A1"

    for instrument in ("SPX", "DJI"):
        capability = resolve_runtime_capability(instrument=instrument, timeframe="D1")
        assert capability.data_shape is DataShape.OHLC
        assert capability.provider == "FMP"

    for instrument in ("WTIUSD", "BRENTUSD"):
        capability = resolve_runtime_capability(instrument=instrument, timeframe=None)
        assert capability.data_shape is DataShape.DAILY_REFERENCE
        assert capability.provider == "ALPHA_VANTAGE"

    silver = resolve_runtime_capability(instrument="XAGUSD", timeframe=None)
    assert silver.data_shape is DataShape.DAILY_REFERENCE
    assert silver.provider == "ALPHA_VANTAGE"
    assert silver.timeframe is None
    assert silver.evidence.verified_in == "D163D"
    assert silver.evidence.data_kind.value == "DAILY_REFERENCE"


@pytest.mark.parametrize(
    "instrument,timeframe", [("DAX40", "D1")]
)
def test_unverified_instruments_fail_closed(instrument: str, timeframe: str) -> None:
    with pytest.raises(CapabilityUnavailable):
        resolve_runtime_capability(instrument=instrument, timeframe=timeframe)


def test_freshness_budgets_are_frozen() -> None:
    """The live recovery narrowed *capability*, never the safety margin.

    Widening any of these would have made the stale Massive intraday
    feed "pass" without a single extra fresh bar existing, which is the
    one fix this repository must never take. Pinned literally so that
    relaxing a budget is an explicit, reviewable edit here.
    """
    assert dict(INTRADAY_ACTIVE_MAX_AGE) == {
        "M1": timedelta(minutes=30),
        "M5": timedelta(hours=1),
        "M15": timedelta(hours=4),
        "M30": timedelta(hours=6),
        "H1": timedelta(hours=12),
        "H4": timedelta(hours=24),
    }
    assert INTRADAY_CLOSED_SESSION_MAX_AGE == timedelta(hours=72)
    assert D1_MAX_SESSION_AGE_DAYS == 5
    assert DAILY_REFERENCE_MAX_AGE_DAYS == 7
    assert MINIMUM_OBSERVATIONS == 60


def test_massive_is_now_only_the_gold_daily_route() -> None:
    """Massive's one surviving cell, and nothing else.

    Its intraday feed publishes a UTC day only once that day is complete,
    so it never carries a current-session bar. XAUUSD D1 stayed because a
    completed previous-session daily bar is what a daily bar is; Silver
    moved to cTrader entirely, and the Nasdaq-100 route left with NDX.
    """
    gold_daily = resolve_runtime_capability(instrument="XAUUSD", timeframe="D1")
    assert gold_daily.provider == "MASSIVE"
    assert gold_daily.evidence.verified_in == "D163F.1"

    massive_cells = {
        (instrument, evidence.timeframe)
        for instrument in CANONICAL_INSTRUMENTS
        for evidence in verified_capabilities_for(instrument)
        if evidence.provider == "MASSIVE"
    }
    assert massive_cells == {("XAUUSD", "D1")}


def test_ndx_has_no_live_capability_and_is_not_aliased_to_us100() -> None:
    """The official cash index fails closed at every cell.

    US100 is a different instrument -- FP Markets' own Nasdaq-100 CFD,
    with its own price, spread and session calendar. Resolving NDX to it
    would be precisely the substitution this package refuses, so NDX
    resolves to nothing rather than quietly to US100's feed.
    """
    for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"):
        with pytest.raises(CapabilityUnavailable):
            resolve_runtime_capability(instrument="NDX", timeframe=timeframe)
        assert (
            resolve_runtime_capability(
                instrument="US100", timeframe=timeframe
            ).provider
            == "CTRADER"
        )
    assert verified_capabilities_for("NDX") == ()


def test_d163f_exact_multi_timeframe_capabilities_come_from_pass_evidence() -> None:
    expected = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD"):
        assert tuple(
            resolve_runtime_capability(instrument=instrument, timeframe=timeframe).timeframe
            for timeframe in expected
        ) == expected
    for timeframe in expected[:-1]:
        capability = resolve_runtime_capability(
            instrument="XAUUSD", timeframe=timeframe
        )
        assert capability.timeframe == timeframe
    daily = resolve_runtime_capability(instrument="XAUUSD", timeframe="D1")
    assert daily.provider == "MASSIVE"
    assert daily.evidence.verified_in == "D163F.1"


def test_d163f_intraday_analysis_accepts_exact_selected_timeframe() -> None:
    capability = resolve_runtime_capability(instrument="EURUSD", timeframe="H1")
    result = analyze_cross_asset(
        instrument="EURUSD",
        capability=capability,
        style="DAY_TRADE",
        requested_strategy="TREND_FOLLOWING",
        observations=_candles(timeframe="H1"),
        generated_at=NOW,
    )
    assert result.timeframe == "H1"
    assert result.capability_provenance.timeframe == "H1"
    assert result.capability_provenance.verified_in == "D163F"


@pytest.mark.parametrize(
    "timeframe,stale_by",
    [
        ("M1", timedelta(minutes=31)),
        ("M5", timedelta(hours=1, minutes=1)),
        ("M15", timedelta(hours=4, minutes=1)),
        ("M30", timedelta(hours=6, minutes=1)),
        ("H1", timedelta(hours=12, minutes=1)),
        ("H4", timedelta(hours=24, minutes=1)),
    ],
)
def test_d163f_intraday_staleness_fails_closed_per_timeframe(
    timeframe: str, stale_by: timedelta
) -> None:
    capability = resolve_runtime_capability(instrument="EURUSD", timeframe=timeframe)
    rows = _candles(timeframe=timeframe)
    interval = rows[-1].open_time - rows[-2].open_time
    generated_at = rows[-1].open_time + interval + stale_by
    with pytest.raises(StaleCrossAssetData):
        analyze_cross_asset(
            instrument="EURUSD",
            capability=capability,
            style="SCALPING" if timeframe in ("M1", "M5", "M15") else "SWING",
            requested_strategy="TREND_FOLLOWING",
            observations=rows,
            generated_at=generated_at,
        )


def test_forex_and_gold_m15_use_real_ohlc_path_with_ordered_buy_levels() -> None:
    for instrument in ("EURUSD", "XAUUSD"):
        result = analyze_cross_asset(
            instrument=instrument,
            capability=resolve_runtime_capability(instrument=instrument, timeframe="M15"),
            style="DAY_TRADE",
            requested_strategy="TREND_FOLLOWING",
            observations=_candles(instrument),
            generated_at=NOW,
        )
        assert result.direction is Direction.BUY
        assert result.stop_loss < result.entry < result.take_profit
        assert result.confidence is None
        assert 0 <= result.signal_strength <= 100


@pytest.mark.parametrize("instrument", ["SPX", "DJI"])
def test_index_d1_uses_date_keyed_ohlc_with_ordered_sell_levels(
    instrument: str,
) -> None:
    result = analyze_cross_asset(
        instrument=instrument,
        capability=resolve_runtime_capability(instrument=instrument, timeframe="D1"),
        style="SWING",
        requested_strategy="TREND_FOLLOWING",
        observations=_daily_bars(instrument=instrument, slope=Decimal("-5")),
        generated_at=NOW,
    )
    assert result.direction is Direction.SELL
    assert result.take_profit < result.entry < result.stop_loss
    assert result.latest_observation == NOW.date().isoformat()


@pytest.mark.parametrize("instrument", ["XAGUSD", "WTIUSD", "BRENTUSD"])
def test_reference_path_never_uses_ohlc_only_indicators(instrument: str) -> None:
    result = analyze_cross_asset(
        instrument=instrument,
        capability=resolve_runtime_capability(instrument=instrument, timeframe=None),
        style="SWING",
        requested_strategy="AUTO",
        observations=_reference(instrument),
        generated_at=NOW,
    )
    assert result.data_shape is DataShape.DAILY_REFERENCE
    names = {item.indicator for item in result.indicators}
    assert "ATR14" not in names
    assert "RANGE_BREAKOUT20" not in names
    assert "no candle indicators" in result.explanation.points[0]


def test_silver_stale_reference_data_still_fails_closed() -> None:
    stale = tuple(
        point.model_copy(update={"observed_on": point.observed_on - timedelta(days=8)})
        for point in _reference("XAGUSD")
    )
    with pytest.raises(StaleCrossAssetData) as exc_info:
        analyze_cross_asset(
            instrument="XAGUSD",
            capability=resolve_runtime_capability(instrument="XAGUSD", timeframe=None),
            style="SWING",
            requested_strategy="AUTO",
            observations=stale,
            generated_at=NOW,
        )
    assert exc_info.value.code == "CROSS_ASSET_STALE_DATA"


@pytest.mark.parametrize("instrument", ["XAGUSD", "WTIUSD"])
def test_reference_path_rejects_candles_and_breakout_strategy(instrument: str) -> None:
    capability = resolve_runtime_capability(instrument=instrument, timeframe=None)
    with pytest.raises(IncompatibleAnalysisInput):
        analyze_cross_asset(
            instrument=instrument,
            capability=capability,
            style="SWING",
            requested_strategy="BREAKOUT",
            observations=_reference(instrument),
            generated_at=NOW,
        )
    with pytest.raises(InvalidCrossAssetHistory):
        analyze_cross_asset(
            instrument=instrument,
            capability=capability,
            style="SWING",
            requested_strategy="TREND_FOLLOWING",
            observations=_candles(instrument=instrument),
            generated_at=NOW,
        )


def test_news_and_incompatible_style_fail_before_provider_call() -> None:
    calls = 0

    class Gateway:
        def fetch(self, *_args, **_kwargs):
            nonlocal calls
            calls += 1
            return _candles()

    service = CrossAssetAnalysisService(Gateway(), clock=lambda: NOW)
    with pytest.raises(IncompatibleAnalysisInput):
        service.analyze(
            instrument="EURUSD",
            timeframe="M15",
            style="POSITION",
            strategy="TREND_FOLLOWING",
        )
    with pytest.raises(IncompatibleAnalysisInput):
        service.analyze(
            instrument="EURUSD",
            timeframe="M15",
            style="DAY_TRADE",
            strategy="NEWS",
        )
    assert calls == 0


def test_insufficient_history_and_unfinished_bar_fail_closed() -> None:
    capability = resolve_runtime_capability(instrument="EURUSD", timeframe="M15")
    with pytest.raises(InsufficientCrossAssetHistory):
        analyze_cross_asset(
            instrument="EURUSD",
            capability=capability,
            style="DAY_TRADE",
            requested_strategy="TREND_FOLLOWING",
            observations=_candles()[:-1],
            generated_at=NOW,
        )
    future = list(_candles())
    future[-1] = future[-1].model_copy(update={"open_time": NOW})
    with pytest.raises(InvalidCrossAssetHistory, match="unfinished"):
        analyze_cross_asset(
            instrument="EURUSD",
            capability=capability,
            style="DAY_TRADE",
            requested_strategy="TREND_FOLLOWING",
            observations=future,
            generated_at=NOW,
        )


def test_observation_identity_must_match_requested_capability() -> None:
    with pytest.raises(InvalidCrossAssetHistory, match="identity"):
        analyze_cross_asset(
            instrument="EURUSD",
            capability=resolve_runtime_capability(instrument="EURUSD", timeframe="M15"),
            style="DAY_TRADE",
            requested_strategy="TREND_FOLLOWING",
            observations=_candles("GBPUSD"),
            generated_at=NOW,
        )

    with pytest.raises(InvalidCrossAssetHistory, match="identity"):
        analyze_cross_asset(
            instrument="WTIUSD",
            capability=resolve_runtime_capability(instrument="WTIUSD", timeframe=None),
            style="SWING",
            requested_strategy="TREND_FOLLOWING",
            observations=_reference("BRENTUSD"),
            generated_at=NOW,
        )


def test_no_trade_has_no_actionable_levels() -> None:
    result = analyze_cross_asset(
        instrument="EURUSD",
        capability=resolve_runtime_capability(instrument="EURUSD", timeframe="M15"),
        style="DAY_TRADE",
        requested_strategy="SYSTEMATIC_QUANT",
        observations=_candles(slope=Decimal(0)),
        generated_at=NOW,
    )
    assert result.direction is Direction.NO_TRADE
    assert result.entry is result.stop_loss is result.take_profit is None


def test_freshness_policy_accepts_recent_and_weekend_safe_m15() -> None:
    capability = resolve_runtime_capability(instrument="EURUSD", timeframe="M15")
    analyze_cross_asset(
        instrument="EURUSD",
        capability=capability,
        style="DAY_TRADE",
        requested_strategy="AUTO",
        observations=_candles(),
        generated_at=NOW,
    )
    friday_close = datetime(2026, 9, 25, 21, 45, tzinfo=UTC)
    weekend_now = datetime(2026, 9, 27, 12, tzinfo=UTC)
    weekend_rows = tuple(
        row.model_copy(
            update={
                "open_time": friday_close
                - timedelta(minutes=15 * (MINIMUM_OBSERVATIONS - index))
            }
        )
        for index, row in enumerate(_candles())
    )
    analyze_cross_asset(
        instrument="EURUSD",
        capability=capability,
        style="DAY_TRADE",
        requested_strategy="AUTO",
        observations=weekend_rows,
        generated_at=weekend_now,
    )


def test_clearly_stale_m15_fails_closed() -> None:
    old = tuple(
        row.model_copy(update={"open_time": row.open_time - timedelta(days=4)})
        for row in _candles()
    )
    with pytest.raises(StaleCrossAssetData) as exc_info:
        analyze_cross_asset(
            instrument="EURUSD",
            capability=resolve_runtime_capability(instrument="EURUSD", timeframe="M15"),
            style="DAY_TRADE",
            requested_strategy="AUTO",
            observations=old,
            generated_at=NOW,
        )
    assert exc_info.value.code == "CROSS_ASSET_STALE_DATA"


@pytest.mark.parametrize(
    "lag_days,stale",
    [(0, False), (3, False), (6, True)],
)
def test_d1_freshness_policy(lag_days: int, stale: bool) -> None:
    rows = tuple(
        row.model_copy(update={"session_date": row.session_date - timedelta(days=lag_days)})
        for row in _daily_bars()
    )
    def call():
        return analyze_cross_asset(
            instrument="SPX",
            capability=resolve_runtime_capability(instrument="SPX", timeframe="D1"),
            style="SWING",
            requested_strategy="AUTO",
            observations=rows,
            generated_at=NOW,
        )
    if stale:
        with pytest.raises(StaleCrossAssetData):
            call()
    else:
        call()


@pytest.mark.parametrize(
    "lag_days,stale",
    [(0, False), (6, False), (8, True)],
)
def test_daily_reference_freshness_policy(lag_days: int, stale: bool) -> None:
    rows = tuple(
        row.model_copy(update={"observed_on": row.observed_on - timedelta(days=lag_days)})
        for row in _reference()
    )
    def call():
        return analyze_cross_asset(
            instrument="WTIUSD",
            capability=resolve_runtime_capability(instrument="WTIUSD", timeframe=None),
            style="SWING",
            requested_strategy="AUTO",
            observations=rows,
            generated_at=NOW,
        )
    if stale:
        with pytest.raises(StaleCrossAssetData):
            call()
    else:
        call()


def test_cross_asset_history_summary_preserves_exact_runtime_signal() -> None:
    result = analyze_cross_asset(
        instrument="EURUSD",
        capability=resolve_runtime_capability(instrument="EURUSD", timeframe="M15"),
        style="DAY_TRADE",
        requested_strategy="AUTO",
        observations=_candles(),
        generated_at=NOW,
    )
    parsed = validate_artifact(
        HistoryArtifactType.CROSS_ASSET_ANALYSIS,
        result.model_dump(mode="json"),
    )
    summary = _summarize(HistoryArtifactType.CROSS_ASSET_ANALYSIS, parsed)
    assert summary.symbol == result.instrument
    assert summary.timeframe == result.timeframe
    assert summary.technical_bias == result.direction.value
    assert summary.strategy_version == result.strategy_used.value
    assert summary.risk_version == result.risk_version
    assert summary.data_observation == result.latest_observation
