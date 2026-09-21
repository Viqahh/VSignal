"""``decision-support-analysis-v0.3`` pure builder: `build_analysis_snapshot_v3`."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.analysis import (
    EmptyMarketDataError,
    InsufficientFeatureHistoryError,
    MisalignedAnalysisInputError,
    ReferenceQuote,
)
from app.market_data.models import Candle
from app.multi_strategy.analysis import (
    DECISION_SUPPORT_ANALYSIS_VERSION_V3,
    RiskScenarioStatusV3,
    StrategyAnalysisStatus,
    build_analysis_snapshot_v3,
)
from app.multi_strategy.domain import AUTO_ROUTER_VERSION, STRATEGY_VERSIONS, StrategyFamily
from app.multi_strategy.models import AutoSelectionReason, NewsRoutingContext, NewsRoutingStatus
from app.multi_strategy.news import NEWS_PROVIDER_NOT_CONFIGURED, NewsFetchResult
from app.multi_strategy.risk import RISK_VERSION_V3
from app.multi_strategy.router import route_auto
from app.trading_modes.domain import TradingStyle
from app.trading_modes.features import FEATURE_VERSION_V2, calculate_features_v2
from tests.trading_modes.conftest import make_candles_v2, wavy_closes

REFERENCE_TIME = datetime(2024, 6, 1, tzinfo=UTC)


def _ready_candles(n: int = 150, timeframe: str = "H1", symbol: str = "BTCUSDT") -> list[Candle]:
    return make_candles_v2(wavy_closes(n), timeframe=timeframe, symbol=symbol)


_UNCONFIGURED = NewsFetchResult(
    status=NewsRoutingStatus.UNAVAILABLE, events=(), degradation_reason=NEWS_PROVIDER_NOT_CONFIGURED
)
_AVAILABLE_NO_EVENTS = NewsFetchResult(
    status=NewsRoutingStatus.AVAILABLE, events=(), degradation_reason=None
)


def _quote(candles) -> ReferenceQuote:
    return ReferenceQuote(
        symbol="BTCUSDT", price=candles[-1].close, source="TEST", as_of=REFERENCE_TIME
    )


# --------------------------------------------------------------------------- #
# Common pipeline errors
# --------------------------------------------------------------------------- #


def test_empty_candles_is_explicit_error():
    with pytest.raises(EmptyMarketDataError):
        build_analysis_snapshot_v3(
            [],
            trading_style=TradingStyle.SCALPING,
            requested_strategy_family=StrategyFamily.TREND_FOLLOWING,
            reference_time=REFERENCE_TIME,
        )


def test_insufficient_readiness_is_explicit_error():
    with pytest.raises(InsufficientFeatureHistoryError):
        build_analysis_snapshot_v3(
            _ready_candles(n=10),
            trading_style=TradingStyle.SCALPING,
            requested_strategy_family=StrategyFamily.TREND_FOLLOWING,
            reference_time=REFERENCE_TIME,
        )


# --------------------------------------------------------------------------- #
# Manual technical flow
# --------------------------------------------------------------------------- #


def test_manual_technical_requested_equals_selected_no_audit_no_evidence():
    candles = _ready_candles()
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.MEAN_REVERSION,
        reference_time=REFERENCE_TIME,
    )
    analysis = result.analysis
    assert analysis.requested_strategy_family is StrategyFamily.MEAN_REVERSION
    assert analysis.selected_strategy_family is StrategyFamily.MEAN_REVERSION
    assert analysis.strategy_analysis.status is StrategyAnalysisStatus.AVAILABLE
    assert analysis.strategy_analysis.routing_audit is None
    assert analysis.strategy_analysis.news_evidence is None
    assert analysis.strategy_analysis.decision.strategy_family is StrategyFamily.MEAN_REVERSION
    assert analysis.versions.router_version is None
    assert analysis.versions.strategy_version == STRATEGY_VERSIONS[StrategyFamily.MEAN_REVERSION]


def test_manual_technical_ignores_news_fetch_result():
    """Passing a NewsFetchResult for a manual technical request must have
    zero effect -- the NEWS provider never participates."""
    candles = _ready_candles()
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.BREAKOUT,
        reference_time=REFERENCE_TIME,
        news_fetch_result=_UNCONFIGURED,
    )
    assert result.analysis.selected_strategy_family is StrategyFamily.BREAKOUT
    assert result.news_evaluation is None


# --------------------------------------------------------------------------- #
# Manual NEWS flow
# --------------------------------------------------------------------------- #


def test_manual_news_requires_fetch_result():
    from app.multi_strategy.errors import MultiStrategyInputError

    with pytest.raises(MultiStrategyInputError):
        build_analysis_snapshot_v3(
            _ready_candles(),
            trading_style=TradingStyle.DAY_TRADE,
            requested_strategy_family=StrategyFamily.NEWS,
            reference_time=REFERENCE_TIME,
        )


def test_manual_news_provider_unavailable():
    candles = _ready_candles()
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.NEWS,
        reference_time=REFERENCE_TIME,
        news_fetch_result=_UNCONFIGURED,
        reference_quote=_quote(candles),
    )
    analysis = result.analysis
    assert analysis.requested_strategy_family is StrategyFamily.NEWS
    assert analysis.selected_strategy_family is StrategyFamily.NEWS
    assert analysis.strategy_analysis.status is StrategyAnalysisStatus.UNAVAILABLE
    assert analysis.strategy_analysis.decision is None
    assert analysis.strategy_analysis.unavailable_reason == NEWS_PROVIDER_NOT_CONFIGURED
    assert analysis.risk_scenario.status is RiskScenarioStatusV3.UNAVAILABLE_STRATEGY
    assert analysis.risk_scenario.decision is None


def test_manual_news_valid_no_trade_is_available():
    candles = _ready_candles()
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.NEWS,
        reference_time=REFERENCE_TIME,
        news_fetch_result=_AVAILABLE_NO_EVENTS,
    )
    analysis = result.analysis
    assert analysis.strategy_analysis.status is StrategyAnalysisStatus.AVAILABLE
    assert analysis.strategy_analysis.decision.strategy_family is StrategyFamily.NEWS
    assert analysis.strategy_analysis.decision.direction.value == "NO_TRADE"


# --------------------------------------------------------------------------- #
# AUTO flow
# --------------------------------------------------------------------------- #


def test_auto_requires_fetch_result():
    from app.multi_strategy.errors import MultiStrategyInputError

    with pytest.raises(MultiStrategyInputError):
        build_analysis_snapshot_v3(
            _ready_candles(),
            trading_style=TradingStyle.DAY_TRADE,
            requested_strategy_family=StrategyFamily.AUTO,
            reference_time=REFERENCE_TIME,
        )


def test_auto_news_unavailable_selects_technical_with_degradation():
    candles = _ready_candles()
    features_rows = calculate_features_v2(candles)
    expected_route = route_auto(
        features_rows[-1],
        NewsRoutingContext(
            status=NewsRoutingStatus.UNAVAILABLE,
            eligible_for_auto=False,
            degradation_reason=NEWS_PROVIDER_NOT_CONFIGURED,
        ),
    )

    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.AUTO,
        reference_time=REFERENCE_TIME,
        news_fetch_result=_UNCONFIGURED,
    )
    analysis = result.analysis
    assert analysis.requested_strategy_family is StrategyFamily.AUTO
    assert analysis.selected_strategy_family is not StrategyFamily.AUTO
    assert analysis.selected_strategy_family == expected_route.selected_strategy_family
    assert analysis.strategy_analysis.status is StrategyAnalysisStatus.AVAILABLE
    assert analysis.strategy_analysis.routing_audit.news_status is NewsRoutingStatus.UNAVAILABLE
    assert (
        analysis.strategy_analysis.routing_audit.news_degradation_reason
        == NEWS_PROVIDER_NOT_CONFIGURED
    )
    assert analysis.versions.router_version == AUTO_ROUTER_VERSION


def _auto_news_directional_candles() -> list[Candle]:
    """A crafted, fully deterministic candle sequence whose latest bar has
    a large price jump on a huge volume spike -- producing a real,
    finite, computed `volume_zscore20`/`atr14_pct` that confirms a NEWS
    directional reaction, while remaining `is_ready`."""
    start = datetime(2024, 1, 1, tzinfo=UTC)
    interval = timedelta(hours=1)
    n = 145
    candles: list[Candle] = []
    for i in range(n):
        close = 100.0 + 0.01 * i
        open_ = close - 0.005
        high = close + 0.2
        low = close - 0.2
        vol = 1000.0 + i * 0.1
        if i == n - 1:
            close = close + 10.0
            high = close + 0.2
            low = close - 10.2
            vol = 50_000.0
        open_time = start + interval * i
        candles.append(
            Candle(
                symbol="BTCUSDT",
                timeframe="H1",
                open_time=open_time,
                close_time=open_time + interval - timedelta(milliseconds=1),
                open=Decimal(str(open_)),
                high=Decimal(str(high)),
                low=Decimal(str(low)),
                close=Decimal(str(close)),
                volume=Decimal(str(vol)),
                quote_volume=Decimal(str(vol)),
                trade_count=1,
                is_closed=True,
                fetched_at=open_time + timedelta(days=1),
            )
        )
    return candles


def test_auto_news_directional_selects_news():
    from app.multi_strategy.news import ALPHA_VANTAGE_NEWS_SENTIMENT, NewsEvent, compute_event_id

    candles = _auto_news_directional_candles()
    analysis_candle = candles[-1]
    published_at = analysis_candle.open_time  # strictly before analysis_candle.close_time
    event_id = compute_event_id(
        symbol="BTCUSDT", url="https://example.com/jump", published_at=published_at
    )
    event = NewsEvent(
        event_id=event_id,
        symbol="BTCUSDT",
        provider=ALPHA_VANTAGE_NEWS_SENTIMENT,
        source="Reuters",
        title="Large move",
        url="https://example.com/jump",
        published_at=published_at,
        fetched_at=published_at,
    )
    fetch_result = NewsFetchResult(
        status=NewsRoutingStatus.AVAILABLE, events=(event,), degradation_reason=None
    )

    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.AUTO,
        reference_time=analysis_candle.close_time,
        news_fetch_result=fetch_result,
    )
    analysis = result.analysis
    assert analysis.selected_strategy_family is StrategyFamily.NEWS
    assert analysis.strategy_analysis.decision.strategy_family is StrategyFamily.NEWS
    assert analysis.strategy_analysis.decision.direction.value == "BUY"
    assert (
        analysis.strategy_analysis.routing_audit.selection_reason
        is AutoSelectionReason.NEWS_ELIGIBLE
    )
    assert analysis.strategy_analysis.news_evidence is not None
    assert analysis.versions.strategy_version == STRATEGY_VERSIONS[StrategyFamily.NEWS]


def test_auto_technical_selected_family_exact():
    candles = _ready_candles()
    features_rows = calculate_features_v2(candles)

    expected = route_auto(
        features_rows[-1],
        NewsRoutingContext(
            status=NewsRoutingStatus.UNAVAILABLE,
            eligible_for_auto=False,
            degradation_reason=NEWS_PROVIDER_NOT_CONFIGURED,
        ),
    )
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.AUTO,
        reference_time=REFERENCE_TIME,
        news_fetch_result=_UNCONFIGURED,
    )
    assert result.analysis.selected_strategy_family == expected.selected_strategy_family


# --------------------------------------------------------------------------- #
# Version provenance / contract shape
# --------------------------------------------------------------------------- #


def test_version_constants_exact():
    assert DECISION_SUPPORT_ANALYSIS_VERSION_V3 == "decision-support-analysis-v0.3"
    assert FEATURE_VERSION_V2 == "features-v0.2"
    assert RISK_VERSION_V3 == "risk-v0.3"


def test_manual_router_version_is_none():
    candles = _ready_candles()
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.TREND_FOLLOWING,
        reference_time=REFERENCE_TIME,
    )
    assert result.analysis.versions.router_version is None


def test_no_technical_analysis_field():
    from app.multi_strategy.analysis import DecisionSupportAnalysisV3

    assert "technical_analysis" not in DecisionSupportAnalysisV3.model_fields
    assert "strategy_analysis" in DecisionSupportAnalysisV3.model_fields


# --------------------------------------------------------------------------- #
# Reference-quote / risk composition
# --------------------------------------------------------------------------- #


def test_strategy_unavailable_forces_risk_unavailable_strategy():
    candles = _ready_candles()
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.NEWS,
        reference_time=REFERENCE_TIME,
        news_fetch_result=_UNCONFIGURED,
        reference_quote=_quote(candles),
    )
    assert result.analysis.risk_scenario.status is RiskScenarioStatusV3.UNAVAILABLE_STRATEGY
    assert result.analysis.risk_scenario.decision is None


def test_available_strategy_missing_quote_is_unavailable_no_reference_entry():
    candles = _ready_candles()
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.TREND_FOLLOWING,
        reference_time=REFERENCE_TIME,
    )
    assert (
        result.analysis.risk_scenario.status is RiskScenarioStatusV3.UNAVAILABLE_NO_REFERENCE_ENTRY
    )
    assert result.analysis.risk_scenario.reference_entry is None
    assert result.analysis.risk_scenario.analysis_price == candles[-1].close


def test_available_strategy_with_quote_is_available():
    candles = _ready_candles()
    quote = _quote(candles)
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.TREND_FOLLOWING,
        reference_time=REFERENCE_TIME,
        reference_quote=quote,
    )
    assert result.analysis.risk_scenario.status is RiskScenarioStatusV3.AVAILABLE
    assert result.analysis.risk_scenario.reference_entry == quote.price
    assert result.analysis.risk_scenario.decision is not None


def test_candle_close_never_substituted_as_reference_entry():
    candles = _ready_candles()
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.TREND_FOLLOWING,
        reference_time=REFERENCE_TIME,
    )
    assert result.analysis.risk_scenario.reference_entry is None
    assert result.analysis.risk_scenario.analysis_price == candles[-1].close


def test_reference_quote_symbol_mismatch_rejected():
    candles = _ready_candles(symbol="BTCUSDT")
    quote = ReferenceQuote(
        symbol="ETHUSDT", price=Decimal("100"), source="TEST", as_of=REFERENCE_TIME
    )
    with pytest.raises(MisalignedAnalysisInputError):
        build_analysis_snapshot_v3(
            candles,
            trading_style=TradingStyle.DAY_TRADE,
            requested_strategy_family=StrategyFamily.TREND_FOLLOWING,
            reference_time=REFERENCE_TIME,
            reference_quote=quote,
        )
