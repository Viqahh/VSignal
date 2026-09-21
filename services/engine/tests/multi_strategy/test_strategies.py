"""A9B concrete technical evaluators: common input discipline, MEAN_REVERSION,
BREAKOUT, SYSTEMATIC_QUANT, and the `evaluate_technical_strategy` dispatcher."""

from __future__ import annotations

import math

import pytest

from app.multi_strategy.domain import (
    BREAKOUT_VERSION,
    MEAN_REVERSION_VERSION,
    SYSTEMATIC_QUANT_VERSION,
    TREND_FOLLOWING_VERSION,
    StrategyFamily,
)
from app.multi_strategy.errors import MultiStrategyInputError
from app.multi_strategy.strategies import (
    NO_BREAKOUT_EVENT,
    TREND_TOO_STRONG_FOR_MEAN_REVERSION,
    evaluate_breakout,
    evaluate_mean_reversion,
    evaluate_systematic_quant,
    evaluate_technical_strategy,
    evaluate_trend_following,
)
from app.signals.models import Direction

from .conftest import ALL_TIMEFRAMES, make_feature_row

_EVALUATORS = {
    StrategyFamily.MEAN_REVERSION: evaluate_mean_reversion,
    StrategyFamily.BREAKOUT: evaluate_breakout,
    StrategyFamily.SYSTEMATIC_QUANT: evaluate_systematic_quant,
}

_FAMILY_VERSIONS = {
    StrategyFamily.MEAN_REVERSION: MEAN_REVERSION_VERSION,
    StrategyFamily.BREAKOUT: BREAKOUT_VERSION,
    StrategyFamily.SYSTEMATIC_QUANT: SYSTEMATIC_QUANT_VERSION,
}


# --------------------------------------------------------------------------- #
# Common input discipline -- parametrized across every technical evaluator
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("family", list(_EVALUATORS))
def test_wrong_feature_version_rejected(family):
    row = make_feature_row(feature_version="features-v0.1")
    with pytest.raises(MultiStrategyInputError):
        _EVALUATORS[family](row)


@pytest.mark.parametrize("family", list(_EVALUATORS))
def test_non_canonical_symbol_rejected(family):
    row = make_feature_row(symbol="btcusdt")
    with pytest.raises(MultiStrategyInputError):
        _EVALUATORS[family](row)


@pytest.mark.parametrize("family", list(_EVALUATORS))
def test_non_canonical_timeframe_rejected(family):
    row = make_feature_row(timeframe="1h")
    with pytest.raises(MultiStrategyInputError):
        _EVALUATORS[family](row)


@pytest.mark.parametrize("family", list(_EVALUATORS))
def test_non_ready_semantics(family):
    row = make_feature_row(is_ready=False)
    decision = _EVALUATORS[family](row)
    assert decision.direction is Direction.NO_TRADE
    assert decision.strategy_score is None
    assert decision.signal_strength is None
    assert decision.quality_reasons == ("FEATURES_NOT_READY",)
    assert decision.strategy_family is family
    assert decision.strategy_version == _FAMILY_VERSIONS[family]


@pytest.mark.parametrize("family", list(_EVALUATORS))
@pytest.mark.parametrize("bad_value", [math.nan, math.inf, -math.inf])
def test_nan_infinity_rejected_for_required_field(family, bad_value):
    if family is StrategyFamily.MEAN_REVERSION:
        row = make_feature_row(adx14=bad_value)
    elif family is StrategyFamily.BREAKOUT:
        row = make_feature_row(volume_zscore20=bad_value)
    else:
        row = make_feature_row(return_3=bad_value)
    with pytest.raises(MultiStrategyInputError):
        _EVALUATORS[family](row)


# --------------------------------------------------------------------------- #
# MEAN_REVERSION v0.1
# --------------------------------------------------------------------------- #

def test_mean_reversion_fully_confirmed_bull():
    row = make_feature_row(adx14=10.0, bb_position20=0.05, rsi14=30.0, close_vs_ema20=-1.0)
    decision = evaluate_mean_reversion(row)
    assert decision.strategy_score == 5
    assert decision.direction is Direction.BUY
    assert decision.signal_strength == 100
    assert [c.rule_id for c in decision.contributions] == [
        "BB_LOW_EXTREME",
        "RSI_OVERSOLD",
        "PRICE_BELOW_EMA20",
    ]


def test_mean_reversion_fully_confirmed_bear():
    row = make_feature_row(adx14=10.0, bb_position20=0.95, rsi14=70.0, close_vs_ema20=1.0)
    decision = evaluate_mean_reversion(row)
    assert decision.strategy_score == -5
    assert decision.direction is Direction.SELL
    assert decision.signal_strength == 100
    assert [c.rule_id for c in decision.contributions] == [
        "BB_HIGH_EXTREME",
        "RSI_OVERBOUGHT",
        "PRICE_ABOVE_EMA20",
    ]


def test_mean_reversion_adx_gate_returns_zero_score_no_trade():
    row = make_feature_row(adx14=20.0, bb_position20=0.05, rsi14=30.0, close_vs_ema20=-1.0)
    decision = evaluate_mean_reversion(row)
    assert decision.strategy_score == 0
    assert decision.signal_strength == 0
    assert decision.direction is Direction.NO_TRADE
    assert decision.contributions == ()
    assert decision.quality_reasons == (TREND_TOO_STRONG_FOR_MEAN_REVERSION,)


def test_mean_reversion_partial_score_no_trade_deterministic_strength():
    row = make_feature_row(adx14=10.0, bb_position20=0.05, rsi14=50.0, close_vs_ema20=0.0)
    decision = evaluate_mean_reversion(row)
    assert decision.strategy_score == 2
    assert decision.signal_strength == 2 * 100 // 5
    assert decision.direction is Direction.NO_TRADE
    assert decision.quality_reasons == ("SCORE_BELOW_BUY_SELL_THRESHOLD",)


# --------------------------------------------------------------------------- #
# BREAKOUT v0.1
# --------------------------------------------------------------------------- #

def test_breakout_fully_confirmed_bull():
    row = make_feature_row(
        breakout_high20=True,
        breakdown_low20=False,
        volume_zscore20=2.0,
        adx14=25.0,
        plus_di14=30.0,
        minus_di14=10.0,
    )
    decision = evaluate_breakout(row)
    assert decision.strategy_score == 6
    assert decision.direction is Direction.BUY
    assert decision.signal_strength == 100
    assert [c.rule_id for c in decision.contributions] == [
        "BREAKOUT_HIGH20",
        "VOLUME_BREAKOUT_CONFIRM",
        "ADX_BREAKOUT_CONFIRM",
        "DI_BREAKOUT_CONFIRM",
    ]


def test_breakout_fully_confirmed_bear():
    row = make_feature_row(
        breakout_high20=False,
        breakdown_low20=True,
        volume_zscore20=2.0,
        adx14=25.0,
        plus_di14=10.0,
        minus_di14=30.0,
    )
    decision = evaluate_breakout(row)
    assert decision.strategy_score == -6
    assert decision.direction is Direction.SELL
    assert decision.signal_strength == 100
    assert [c.rule_id for c in decision.contributions] == [
        "BREAKDOWN_LOW20",
        "VOLUME_BREAKDOWN_CONFIRM",
        "ADX_BREAKDOWN_CONFIRM",
        "DI_BREAKDOWN_CONFIRM",
    ]


def test_breakout_no_event_zero_score_no_trade():
    row = make_feature_row(breakout_high20=False, breakdown_low20=False)
    decision = evaluate_breakout(row)
    assert decision.strategy_score == 0
    assert decision.signal_strength == 0
    assert decision.direction is Direction.NO_TRADE
    assert decision.contributions == ()
    assert decision.quality_reasons == (NO_BREAKOUT_EVENT,)


def test_breakout_both_flags_true_is_input_error():
    row = make_feature_row(breakout_high20=True, breakdown_low20=True)
    with pytest.raises(MultiStrategyInputError):
        evaluate_breakout(row)


def test_breakout_primary_only_is_no_trade():
    row = make_feature_row(
        breakout_high20=True,
        breakdown_low20=False,
        volume_zscore20=0.0,
        adx14=5.0,
        plus_di14=10.0,
        minus_di14=10.0,
    )
    decision = evaluate_breakout(row)
    assert decision.strategy_score == 3
    assert decision.direction is Direction.NO_TRADE
    assert decision.quality_reasons == ("SCORE_BELOW_BUY_SELL_THRESHOLD",)


def test_breakout_threshold_direction_behavior():
    row = make_feature_row(
        breakout_high20=True,
        breakdown_low20=False,
        volume_zscore20=2.0,
        adx14=5.0,
        plus_di14=10.0,
        minus_di14=10.0,
    )
    decision = evaluate_breakout(row)
    assert decision.strategy_score == 4
    assert decision.direction is Direction.BUY


# --------------------------------------------------------------------------- #
# SYSTEMATIC_QUANT v0.1
# --------------------------------------------------------------------------- #

def test_systematic_quant_full_bull():
    row = make_feature_row(
        return_3=1.0,
        return_12=1.0,
        return_24h_equivalent=1.0,
        close_vs_ema50=1.0,
        plus_di14=30.0,
        minus_di14=10.0,
        bb_position20=0.9,
    )
    decision = evaluate_systematic_quant(row)
    assert decision.strategy_score == 6
    assert decision.direction is Direction.BUY
    assert decision.signal_strength == 100


def test_systematic_quant_full_bear():
    row = make_feature_row(
        return_3=-1.0,
        return_12=-1.0,
        return_24h_equivalent=-1.0,
        close_vs_ema50=-1.0,
        plus_di14=10.0,
        minus_di14=30.0,
        bb_position20=0.1,
    )
    decision = evaluate_systematic_quant(row)
    assert decision.strategy_score == -6
    assert decision.direction is Direction.SELL
    assert decision.signal_strength == 100


def test_systematic_quant_zero_tie_factors_contribute_nothing():
    row = make_feature_row(
        return_3=0.0,
        return_12=1.0,
        return_24h_equivalent=1.0,
        close_vs_ema50=1.0,
        plus_di14=10.0,
        minus_di14=10.0,
        bb_position20=0.5,
    )
    decision = evaluate_systematic_quant(row)
    assert decision.strategy_score == 3
    rule_ids = [c.rule_id for c in decision.contributions]
    assert "RETURN_3_POSITIVE" not in rule_ids
    assert "RETURN_3_NEGATIVE" not in rule_ids
    assert "DI_BULLISH" not in rule_ids
    assert "DI_BEARISH" not in rule_ids
    assert "BB_ABOVE_MIDLINE" not in rule_ids
    assert "BB_BELOW_MIDLINE" not in rule_ids


def test_systematic_quant_mixed_factors_no_trade():
    row = make_feature_row(
        return_3=1.0,
        return_12=-1.0,
        return_24h_equivalent=1.0,
        close_vs_ema50=-1.0,
        plus_di14=10.0,
        minus_di14=10.0,
        bb_position20=0.5,
    )
    decision = evaluate_systematic_quant(row)
    assert decision.strategy_score == 0
    assert decision.direction is Direction.NO_TRADE
    assert decision.quality_reasons == ("SCORE_BELOW_BUY_SELL_THRESHOLD",)


def test_systematic_quant_threshold_behavior_and_strength_formula():
    row = make_feature_row(
        return_3=1.0,
        return_12=1.0,
        return_24h_equivalent=1.0,
        close_vs_ema50=1.0,
        plus_di14=10.0,
        minus_di14=10.0,
        bb_position20=0.5,
    )
    decision = evaluate_systematic_quant(row)
    assert decision.strategy_score == 4
    assert decision.direction is Direction.BUY
    assert decision.signal_strength == 4 * 100 // 6


def test_systematic_quant_no_ml_no_research_import():
    import app.multi_strategy.strategies as strategies_module

    source = strategies_module.__file__
    with open(source) as handle:
        content = handle.read()
    for forbidden in ("sklearn", "xgboost", "services.engine.research", "app.research"):
        assert forbidden not in content


# --------------------------------------------------------------------------- #
# All technical strategies -- every v2 timeframe, no TradingStyle input
# --------------------------------------------------------------------------- #

_ALL_EVALUATORS = (
    evaluate_trend_following,
    evaluate_mean_reversion,
    evaluate_breakout,
    evaluate_systematic_quant,
)


@pytest.mark.parametrize("timeframe", ALL_TIMEFRAMES)
@pytest.mark.parametrize("evaluator", _ALL_EVALUATORS)
def test_technical_strategies_support_every_v2_timeframe(evaluator, timeframe):
    row = make_feature_row(timeframe=timeframe)
    decision = evaluator(row)
    assert decision.timeframe == timeframe


def test_no_trading_style_input_exists():
    import inspect

    for evaluator in _ALL_EVALUATORS:
        params = inspect.signature(evaluator).parameters
        assert "trading_style" not in params
        assert "style" not in params


# --------------------------------------------------------------------------- #
# evaluate_technical_strategy dispatch
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    ("family", "version"),
    [
        (StrategyFamily.TREND_FOLLOWING, TREND_FOLLOWING_VERSION),
        (StrategyFamily.MEAN_REVERSION, MEAN_REVERSION_VERSION),
        (StrategyFamily.BREAKOUT, BREAKOUT_VERSION),
        (StrategyFamily.SYSTEMATIC_QUANT, SYSTEMATIC_QUANT_VERSION),
    ],
)
def test_dispatch_routes_to_correct_evaluator(family, version):
    row = make_feature_row()
    decision = evaluate_technical_strategy(row, family)
    assert decision.strategy_family is family
    assert decision.strategy_version == version


def test_dispatch_rejects_auto():
    row = make_feature_row()
    with pytest.raises(MultiStrategyInputError):
        evaluate_technical_strategy(row, StrategyFamily.AUTO)


def test_dispatch_rejects_news():
    row = make_feature_row()
    with pytest.raises(MultiStrategyInputError):
        evaluate_technical_strategy(row, StrategyFamily.NEWS)
