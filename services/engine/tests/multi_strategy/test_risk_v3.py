"""``risk-v0.3``: `RiskDecisionV3` contract, frozen geometry, `TradingStyle`
horizons, and rejection paths."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.multi_strategy.domain import StrategyFamily
from app.multi_strategy.errors import MultiStrategyInputError
from app.multi_strategy.risk import RISK_VERSION_V3, RiskDecisionV3, evaluate_risk_v3
from app.risk.config import RISK_V0_1
from app.risk.models import ATR_TOO_SMALL, SIGNAL_NOT_DIRECTIONAL, STOP_TOO_WIDE
from app.signals.models import Direction
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2, TradingStyle
from app.trading_modes.risk import STYLE_HORIZON_SECONDS

from .helpers_a9c import aligned_v3

ALL_STYLES = tuple(TradingStyle)
ALL_TIMEFRAMES = tuple(TIMEFRAME_SECONDS_V2)


def test_risk_version_identity():
    assert RISK_VERSION_V3 == "risk-v0.3"


def test_risk_geometry_reused_unretuned():
    assert RISK_V0_1.structure_buffer_atr == Decimal("0.25")
    assert RISK_V0_1.min_stop_atr == Decimal("1.25")
    assert RISK_V0_1.max_stop_atr == Decimal("3.0")
    assert RISK_V0_1.tp1_r == 2
    assert RISK_V0_1.tp2_r == 3
    assert RISK_V0_1.tp3_r == 4


def test_exact_style_horizon_values_reused():
    assert STYLE_HORIZON_SECONDS == {
        TradingStyle.SCALPING: 10_800,
        TradingStyle.DAY_TRADE: 43_200,
        TradingStyle.SWING: 432_000,
        TradingStyle.POSITION: 2_592_000,
    }


def test_risk_decision_v3_frozen():
    decision, features, candle = aligned_v3(Direction.BUY)
    result = evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle.SCALPING)
    assert isinstance(result, RiskDecisionV3)
    with pytest.raises(ValidationError):
        result.direction = Direction.SELL  # type: ignore[misc]


def test_field_contract_no_legacy_fields():
    fields = RiskDecisionV3.model_fields
    assert "strategy_family" in fields
    assert "strategy_version" in fields
    assert "trading_style" in fields
    assert "holding_horizon_seconds" in fields
    assert "expires_at" in fields
    assert "style" not in fields
    assert "horizon_bars" not in fields


def test_concrete_strategy_identity_preserved():
    decision, features, candle = aligned_v3(Direction.BUY, family=StrategyFamily.BREAKOUT)
    result = evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle.SCALPING)
    assert result.strategy_family is StrategyFamily.BREAKOUT
    assert result.strategy_version == "breakout-v0.1"


@pytest.mark.parametrize("timeframe", ALL_TIMEFRAMES)
@pytest.mark.parametrize("style", ALL_STYLES)
def test_all_style_timeframe_horizons_exact(style, timeframe):
    decision, features, candle = aligned_v3(Direction.BUY, timeframe=timeframe)
    result = evaluate_risk_v3(decision, features, candle, Decimal("100"), style)
    assert result.trading_style is style
    assert result.holding_horizon_seconds == STYLE_HORIZON_SECONDS[style]
    assert result.expires_at == candle.close_time + timedelta(seconds=STYLE_HORIZON_SECONDS[style])


def test_no_style_timeframe_compatibility_matrix():
    for style, timeframe in [("SCALPING", "D1"), ("POSITION", "M1")]:
        decision, features, candle = aligned_v3(Direction.BUY, timeframe=timeframe)
        result = evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle(style))
        assert result.direction is Direction.BUY


def test_buy_geometry():
    decision, features, candle = aligned_v3(
        Direction.BUY, atr14=4.0, structure_low20=95.0, close="100"
    )
    result = evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle.DAY_TRADE)
    assert result.direction is Direction.BUY
    assert result.entry == Decimal("100")
    assert (
        result.stop
        < result.entry
        < result.targets[0].price
        < result.targets[1].price
        < result.targets[2].price
    )


def test_sell_geometry():
    decision, features, candle = aligned_v3(
        Direction.SELL, atr14=4.0, structure_high20=105.0, close="100"
    )
    result = evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle.DAY_TRADE)
    assert result.direction is Direction.SELL
    assert (
        result.targets[2].price
        < result.targets[1].price
        < result.targets[0].price
        < result.entry
        < result.stop
    )


def test_signal_not_directional_rejection():
    decision, features, candle = aligned_v3(Direction.NO_TRADE)
    result = evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle.POSITION)
    assert result.direction is Direction.NO_TRADE
    assert result.risk_reasons == (SIGNAL_NOT_DIRECTIONAL,)
    assert result.trading_style is TradingStyle.POSITION
    assert result.holding_horizon_seconds is None


def test_atr_too_small_rejection():
    decision, features, candle = aligned_v3(Direction.BUY, atr14=0.0)
    result = evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle.DAY_TRADE)
    assert result.direction is Direction.NO_TRADE
    assert result.risk_reasons == (ATR_TOO_SMALL,)


def test_stop_too_wide_rejection():
    decision, features, candle = aligned_v3(
        Direction.BUY, atr14=1.0, structure_low20=50.0, structure_high20=150.0
    )
    result = evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle.SWING)
    assert result.direction is Direction.NO_TRADE
    assert result.risk_reasons == (STOP_TOO_WIDE,)


def test_news_directional_decision_with_null_strength_gets_valid_plan():
    decision, features, candle = aligned_v3(Direction.BUY, family=StrategyFamily.NEWS)
    assert decision.signal_strength is None
    result = evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle.DAY_TRADE)
    assert result.direction is Direction.BUY
    assert result.signal_strength is None
    assert len(result.targets) == 3


def test_wrong_strategy_version_rejected():
    decision, features, candle = aligned_v3(Direction.BUY)
    tampered = decision.model_copy(update={"strategy_version": "trend-following-v9.9"})
    with pytest.raises(MultiStrategyInputError):
        evaluate_risk_v3(tampered, features, candle, Decimal("100"), TradingStyle.SCALPING)


def test_wrong_feature_version_rejected():
    decision, features, candle = aligned_v3(Direction.BUY)
    features = features.model_copy(update={"feature_version": "features-v0.1"})
    with pytest.raises(MultiStrategyInputError):
        evaluate_risk_v3(decision, features, candle, Decimal("100"), TradingStyle.SCALPING)


def test_no_risk_geometry_retuning():
    """Every geometry multiplier is imported unmodified from the accepted
    `RISK_V0_1` -- this module defines no multiplier literal of its own."""
    import inspect

    from app.multi_strategy import risk as risk_module

    source = inspect.getsource(risk_module)
    assert 'Decimal("0.25")' not in source
    assert 'Decimal("1.25")' not in source
    assert 'Decimal("3.0")' not in source
