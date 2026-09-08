from app.signals.engine import evaluate_signal
from app.signals.models import (
    FEATURES_NOT_READY,
    RSI_EXTREME_REDUCED_CANDIDATE,
    SCORE_BELOW_BUY_SELL_THRESHOLD,
    Direction,
)

from .conftest import not_ready_row, ready_row


def test_features_not_ready_no_trade():
    d = evaluate_signal(not_ready_row())
    assert d.direction is Direction.NO_TRADE
    assert d.raw_score is None
    assert d.technical_score is None
    assert d.signal_strength is None
    assert d.confidence is None
    assert FEATURES_NOT_READY in d.quality_reasons


def test_ready_but_weak_score_no_trade():
    d = evaluate_signal(ready_row(close_vs_ema100=0.01))  # raw +1
    assert d.direction is Direction.NO_TRADE
    assert isinstance(d.raw_score, int) and d.raw_score == 1
    assert isinstance(d.technical_score, int) and d.technical_score == 1
    assert isinstance(d.signal_strength, int)
    assert d.quality_reasons == (SCORE_BELOW_BUY_SELL_THRESHOLD,)


def test_rsi_penalty_reduced_candidate_adds_extra_reason():
    d = evaluate_signal(ready_row(
        ema20=103, ema50=102, ema100=101, close_vs_ema100=0.02,
        ema20_slope=0.001, ema50_slope=0.001, rsi14=80.0,
    ))
    assert d.direction is Direction.NO_TRADE
    assert d.raw_score == 4
    assert d.technical_score == 3
    assert d.quality_reasons == (
        SCORE_BELOW_BUY_SELL_THRESHOLD,
        RSI_EXTREME_REDUCED_CANDIDATE,
    )


def test_weak_score_with_extreme_rsi_but_raw_below_threshold_has_no_extra_reason():
    # raw +1, rsi 90 -> penalty -1 -> technical 0; raw never met the BUY threshold
    d = evaluate_signal(
        ready_row(ema20=100, ema50=100, ema100=100, close_vs_ema100=0.01, rsi14=90.0)
    )
    assert d.raw_score == 1
    assert d.technical_score == 0
    assert d.quality_reasons == (SCORE_BELOW_BUY_SELL_THRESHOLD,)


def test_buy_and_sell_have_no_quality_reasons():
    from .conftest import full_bear_row, full_bull_row

    assert evaluate_signal(full_bull_row()).quality_reasons == ()
    assert evaluate_signal(full_bear_row()).quality_reasons == ()
