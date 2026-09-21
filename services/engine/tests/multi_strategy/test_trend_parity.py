"""Proves `evaluate_trend_following()` is an exact compatibility wrapper
around the accepted `app.trading_modes.signal.evaluate_signal_v2` --
only strategy_version/family/score-field naming changes; the scoring
itself, its direction, and every contribution/quality-reason are
byte-identical to the wrapped call."""

from __future__ import annotations

import pytest

from app.multi_strategy.domain import TREND_FOLLOWING_VERSION, StrategyFamily
from app.multi_strategy.strategies import evaluate_trend_following
from app.trading_modes.signal import evaluate_signal_v2

from .conftest import ALL_TIMEFRAMES, make_feature_row


def _assert_parity(row):
    wrapped = evaluate_trend_following(row)
    baseline = evaluate_signal_v2(row)

    assert wrapped.strategy_family is StrategyFamily.TREND_FOLLOWING
    assert wrapped.strategy_version == TREND_FOLLOWING_VERSION
    assert wrapped.feature_version == baseline.feature_version
    assert wrapped.symbol == baseline.symbol
    assert wrapped.timeframe == baseline.timeframe
    assert wrapped.analysis_open_time == baseline.analysis_open_time
    assert wrapped.direction == baseline.direction
    assert wrapped.strategy_score == baseline.technical_score
    assert wrapped.max_abs_strategy_score == 8
    assert wrapped.signal_strength == baseline.signal_strength
    assert wrapped.confidence is None
    assert wrapped.contributions == baseline.contributions
    assert wrapped.quality_reasons == baseline.quality_reasons


def test_parity_ready_buy():
    row = make_feature_row(
        ema20=110.0,
        ema50=105.0,
        ema100=100.0,
        ema20_slope=0.0,
        ema50_slope=0.0,
        close_vs_ema100=1.0,
        rsi14=60.0,
        adx14=25.0,
        volume_zscore20=0.0,
    )
    _assert_parity(row)
    assert evaluate_trend_following(row).direction.value == "BUY"


def test_parity_ready_sell():
    row = make_feature_row(
        ema20=90.0,
        ema50=95.0,
        ema100=100.0,
        ema20_slope=0.0,
        ema50_slope=0.0,
        close_vs_ema100=-1.0,
        rsi14=40.0,
        adx14=25.0,
        volume_zscore20=0.0,
    )
    _assert_parity(row)
    assert evaluate_trend_following(row).direction.value == "SELL"


def test_parity_ready_no_trade():
    row = make_feature_row(
        ema20=100.0,
        ema50=100.0,
        ema100=100.0,
        ema20_slope=0.0,
        ema50_slope=0.0,
        close_vs_ema100=0.0,
        rsi14=50.0,
        adx14=5.0,
        volume_zscore20=0.0,
    )
    _assert_parity(row)
    assert evaluate_trend_following(row).direction.value == "NO_TRADE"


def test_parity_non_ready():
    row = make_feature_row(is_ready=False)
    _assert_parity(row)
    decision = evaluate_trend_following(row)
    assert decision.strategy_score is None
    assert decision.max_abs_strategy_score == 8
    assert decision.signal_strength is None
    assert decision.quality_reasons == ("FEATURES_NOT_READY",)


@pytest.mark.parametrize("timeframe", ALL_TIMEFRAMES)
def test_parity_across_all_seven_v2_timeframes(timeframe):
    row = make_feature_row(
        timeframe=timeframe,
        ema20=110.0,
        ema50=105.0,
        ema100=100.0,
        ema20_slope=0.0,
        ema50_slope=0.0,
        close_vs_ema100=1.0,
        rsi14=60.0,
        adx14=25.0,
        volume_zscore20=0.0,
    )
    _assert_parity(row)
