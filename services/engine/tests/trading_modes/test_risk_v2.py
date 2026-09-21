from datetime import timedelta
from decimal import Decimal

import pytest

from app.risk.config import RISK_V0_1
from app.risk.errors import RiskInputError
from app.risk.models import ATR_TOO_SMALL, SIGNAL_NOT_DIRECTIONAL, STOP_TOO_WIDE
from app.signals.models import Direction
from app.trading_modes.domain import TradingStyle
from app.trading_modes.risk import (
    RISK_VERSION_V2,
    STYLE_HORIZON_SECONDS,
    RiskDecisionV2,
    evaluate_risk_v2,
)

from .helpers_a8c import ALL_STYLES, ALL_TIMEFRAMES, aligned_v2


def test_risk_version_identity():
    assert RISK_VERSION_V2 == "risk-v0.2"


def test_risk_geometry_reused_unretuned():
    assert RISK_V0_1.structure_buffer_atr == Decimal("0.25")
    assert RISK_V0_1.min_stop_atr == Decimal("1.25")
    assert RISK_V0_1.max_stop_atr == Decimal("3.0")
    assert RISK_V0_1.tp1_r == 2
    assert RISK_V0_1.tp2_r == 3
    assert RISK_V0_1.tp3_r == 4


def test_exact_style_horizon_values():
    assert STYLE_HORIZON_SECONDS == {
        TradingStyle.SCALPING: 10_800,
        TradingStyle.DAY_TRADE: 43_200,
        TradingStyle.SWING: 432_000,
        TradingStyle.POSITION: 2_592_000,
    }


def test_style_horizon_policy_is_mechanically_immutable():
    """D115 hardening: STYLE_HORIZON_SECONDS is a MappingProxyType-backed
    Mapping with no reachable mutable backing dict -- a caller cannot
    mutate the production policy at runtime, so risk_version == 'risk-v0.2'
    can never silently diverge from the horizon values it implies."""
    with pytest.raises(TypeError):
        STYLE_HORIZON_SECONDS[TradingStyle.SCALPING] = 1

    # The attempted mutation above must have been impossible in the first
    # place -- nothing here "restores" a value that was never changed.
    assert STYLE_HORIZON_SECONDS[TradingStyle.SCALPING] == 10_800

    signal, features, candle = aligned_v2(Direction.BUY)
    decision = evaluate_risk_v2(
        signal, features, candle, Decimal("100"), TradingStyle.SCALPING
    )
    assert decision.holding_horizon_seconds == 10_800


def test_risk_decision_v2_field_contract():
    signal, features, candle = aligned_v2(Direction.BUY)
    decision = evaluate_risk_v2(signal, features, candle, Decimal("100"), TradingStyle.SCALPING)
    assert isinstance(decision, RiskDecisionV2)
    fields = RiskDecisionV2.model_fields
    assert "trading_style" in fields
    assert "holding_horizon_seconds" in fields
    assert "expires_at" in fields
    assert "style" not in fields
    assert "horizon_bars" not in fields
    assert decision.trading_style is TradingStyle.SCALPING


def test_no_trade_still_carries_trading_style():
    signal, features, candle = aligned_v2(Direction.NO_TRADE)
    decision = evaluate_risk_v2(
        signal, features, candle, Decimal("100"), TradingStyle.POSITION
    )
    assert decision.direction is Direction.NO_TRADE
    assert decision.trading_style is TradingStyle.POSITION
    assert decision.holding_horizon_seconds is None
    assert decision.expires_at is None
    assert decision.risk_reasons == (SIGNAL_NOT_DIRECTIONAL,)


def test_atr_too_small_rejection():
    signal, features, candle = aligned_v2(Direction.BUY, atr14=0.0)
    decision = evaluate_risk_v2(
        signal, features, candle, Decimal("100"), TradingStyle.DAY_TRADE
    )
    assert decision.direction is Direction.NO_TRADE
    assert decision.risk_reasons == (ATR_TOO_SMALL,)
    assert decision.trading_style is TradingStyle.DAY_TRADE


def test_stop_too_wide_rejection():
    # A huge ATR pushes the structure-based risk distance above max_stop_atr*ATR.
    signal, features, candle = aligned_v2(
        Direction.BUY, atr14=1.0, structure_low20=50.0, structure_high20=150.0
    )
    decision = evaluate_risk_v2(
        signal, features, candle, Decimal("100"), TradingStyle.SWING
    )
    assert decision.direction is Direction.NO_TRADE
    assert decision.risk_reasons == (STOP_TOO_WIDE,)


def test_wrong_strategy_version_rejected():
    signal, features, candle = aligned_v2(Direction.BUY)
    signal = signal.model_copy(update={"strategy_version": "trend-baseline-v0.1"})
    with pytest.raises(RiskInputError):
        evaluate_risk_v2(signal, features, candle, Decimal("100"), TradingStyle.SCALPING)


def test_wrong_feature_version_rejected():
    signal, features, candle = aligned_v2(Direction.BUY)
    features = features.model_copy(update={"feature_version": "features-v0.1"})
    with pytest.raises(RiskInputError):
        evaluate_risk_v2(signal, features, candle, Decimal("100"), TradingStyle.SCALPING)


# --- all 28 runtime combinations --------------------------------------------


@pytest.mark.parametrize("timeframe", list(ALL_TIMEFRAMES))
@pytest.mark.parametrize("style", list(ALL_STYLES))
def test_all_28_style_timeframe_combinations_are_valid(style, timeframe):
    signal, features, candle = aligned_v2(Direction.BUY, timeframe=timeframe)
    decision = evaluate_risk_v2(signal, features, candle, Decimal("100"), style)
    assert decision.trading_style is style
    assert decision.holding_horizon_seconds == STYLE_HORIZON_SECONDS[style]
    assert decision.expires_at == candle.close_time + timedelta(
        seconds=STYLE_HORIZON_SECONDS[style]
    )


def test_scalping_plus_d1_uses_3_hour_horizon():
    signal, features, candle = aligned_v2(Direction.BUY, timeframe="D1")
    decision = evaluate_risk_v2(
        signal, features, candle, Decimal("100"), TradingStyle.SCALPING
    )
    assert decision.holding_horizon_seconds == 10_800


def test_position_plus_m1_uses_30_day_horizon():
    signal, features, candle = aligned_v2(Direction.BUY, timeframe="M1")
    decision = evaluate_risk_v2(
        signal, features, candle, Decimal("100"), TradingStyle.POSITION
    )
    assert decision.holding_horizon_seconds == 2_592_000


def test_unconventional_combination_not_rejected_solely_for_being_unconventional():
    # SCALPING + D1 and POSITION + M1 are both valid product inputs -- no
    # compatibility-matrix rejection exists.
    for style, timeframe in [("SCALPING", "D1"), ("POSITION", "M1")]:
        signal, features, candle = aligned_v2(Direction.BUY, timeframe=timeframe)
        decision = evaluate_risk_v2(
            signal, features, candle, Decimal("100"), TradingStyle(style)
        )
        assert decision.direction is Direction.BUY
