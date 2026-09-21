from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.analysis import (
    EmptyMarketDataError,
    InsufficientFeatureHistoryError,
    MisalignedAnalysisInputError,
    ReferenceQuote,
)
from app.analysis.models import RiskScenarioStatus
from app.trading_modes.analysis import (
    DECISION_SUPPORT_ANALYSIS_VERSION_V2,
    build_analysis_snapshot_v2,
)
from app.trading_modes.domain import TradingStyle
from app.trading_modes.features import FEATURE_VERSION_V2
from app.trading_modes.risk import RISK_VERSION_V2
from app.trading_modes.signal import BASELINE_STRATEGY_VERSION_V2

from .conftest import make_candles_v2, wavy_closes

REF = datetime(2024, 6, 1, tzinfo=UTC)


def _ready_candles(timeframe="H1", n=150, symbol="BTCUSDT"):
    return make_candles_v2(wavy_closes(n), timeframe=timeframe, symbol=symbol)


def test_empty_candles_is_explicit_error():
    with pytest.raises(EmptyMarketDataError):
        build_analysis_snapshot_v2([], trading_style=TradingStyle.SCALPING)


def test_insufficient_readiness_is_explicit_error():
    with pytest.raises(InsufficientFeatureHistoryError):
        build_analysis_snapshot_v2(
            _ready_candles(n=10), trading_style=TradingStyle.SCALPING
        )


def test_reference_quote_symbol_mismatch_is_misaligned_error():
    quote = ReferenceQuote(symbol="ETHUSDT", price=Decimal("100"), source="TEST", as_of=REF)
    with pytest.raises(MisalignedAnalysisInputError):
        build_analysis_snapshot_v2(
            _ready_candles(symbol="BTCUSDT"),
            trading_style=TradingStyle.SCALPING,
            reference_quote=quote,
        )


def test_version_provenance_exact():
    result = build_analysis_snapshot_v2(_ready_candles(), trading_style=TradingStyle.DAY_TRADE)
    versions = result.analysis.versions
    assert result.analysis.contract_version == DECISION_SUPPORT_ANALYSIS_VERSION_V2
    assert DECISION_SUPPORT_ANALYSIS_VERSION_V2 == "decision-support-analysis-v0.2"
    assert versions.contract_version == "decision-support-analysis-v0.2"
    assert versions.feature_version == FEATURE_VERSION_V2 == "features-v0.2"
    assert versions.strategy_version == BASELINE_STRATEGY_VERSION_V2 == "trend-baseline-v0.2"
    assert versions.risk_version == RISK_VERSION_V2 == "risk-v0.2"


def test_trading_style_is_top_level_even_when_risk_unavailable():
    result = build_analysis_snapshot_v2(_ready_candles(), trading_style=TradingStyle.SWING)
    assert result.analysis.trading_style is TradingStyle.SWING
    assert result.analysis.risk_scenario.status is RiskScenarioStatus.UNAVAILABLE_NO_REFERENCE_ENTRY
    assert result.analysis.risk_scenario.decision is None
    assert result.analysis.risk_scenario.reference_entry is None


def test_no_reference_quote_degrades_only_risk_scenario():
    result = build_analysis_snapshot_v2(_ready_candles(), trading_style=TradingStyle.SCALPING)
    assert result.analysis.risk_scenario.status is RiskScenarioStatus.UNAVAILABLE_NO_REFERENCE_ENTRY
    # Deterministic technical analysis still succeeds.
    assert result.analysis.technical_analysis.technical_bias is not None
    assert result.analysis.market_overview.latest_closed_candle is not None


def test_available_reference_quote_produces_available_risk_scenario():
    candles = _ready_candles()
    quote = ReferenceQuote(
        symbol="BTCUSDT", price=candles[-1].close, source="TEST", as_of=REF
    )
    result = build_analysis_snapshot_v2(
        candles, trading_style=TradingStyle.DAY_TRADE, reference_quote=quote
    )
    assert result.analysis.risk_scenario.status is RiskScenarioStatus.AVAILABLE
    assert result.analysis.risk_scenario.reference_entry == quote.price
    assert result.analysis.risk_scenario.decision is not None
    assert result.analysis.risk_scenario.decision.trading_style is TradingStyle.DAY_TRADE


def test_candle_close_never_becomes_reference_entry():
    candles = _ready_candles()
    result = build_analysis_snapshot_v2(candles, trading_style=TradingStyle.SCALPING)
    assert result.analysis.risk_scenario.reference_entry is None
    assert result.analysis.risk_scenario.analysis_price == candles[-1].close


def test_style_independence_from_technical_analysis():
    """Same candle history + same reference quote, only TradingStyle
    differs -- features/technical result/reference entry/risk geometry
    (excluding horizon metadata) must be identical; only
    trading_style/holding_horizon_seconds/expires_at may differ."""
    candles = _ready_candles()
    quote = ReferenceQuote(
        symbol="BTCUSDT", price=candles[-1].close, source="TEST", as_of=REF
    )

    scalping = build_analysis_snapshot_v2(
        candles, trading_style=TradingStyle.SCALPING, reference_quote=quote
    )
    position = build_analysis_snapshot_v2(
        candles, trading_style=TradingStyle.POSITION, reference_quote=quote
    )

    assert scalping.analysis.market_overview.features == position.analysis.market_overview.features
    assert scalping.analysis.technical_analysis == position.analysis.technical_analysis
    assert (
        scalping.analysis.risk_scenario.reference_entry
        == position.analysis.risk_scenario.reference_entry
    )
    assert scalping.analysis.risk_scenario.status == position.analysis.risk_scenario.status

    a = scalping.analysis.risk_scenario.decision
    b = position.analysis.risk_scenario.decision
    if a is not None and b is not None:
        assert a.model_dump(exclude={"trading_style", "holding_horizon_seconds", "expires_at"}) == (
            b.model_dump(exclude={"trading_style", "holding_horizon_seconds", "expires_at"})
        )
        assert a.trading_style != b.trading_style
        # Only an accepted (directional) plan actually carries horizon
        # metadata; a rejected/NO_TRADE plan has holding_horizon_seconds
        # None regardless of style.
        if a.direction != "NO_TRADE":
            assert a.holding_horizon_seconds != b.holding_horizon_seconds
        else:
            assert a.holding_horizon_seconds is None
            assert b.holding_horizon_seconds is None

    assert scalping.analysis.trading_style is TradingStyle.SCALPING
    assert position.analysis.trading_style is TradingStyle.POSITION
