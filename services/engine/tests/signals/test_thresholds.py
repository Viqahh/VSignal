"""Decision thresholds are applied to technical_score AFTER the RSI penalty."""

import pytest

from app.signals.engine import evaluate_signal
from app.signals.models import Direction

from .conftest import ready_row


# Builders that reach an exact technical_score with no RSI penalty (rsi 50).
# Starting point ema20 > ema50 == ema100 gives +1 TREND_EMA20_ABOVE_EMA50; each
# extra part adds exactly one more point.
def _bull_row_for_score(target):
    data = dict(ema20=101.0, ema50=100.0, ema100=100.0)  # +1, bullish EMA direction
    if target >= 2:
        data.update(close_vs_ema100=0.01)               # +1 PRICE_ABOVE_EMA100
    if target >= 3:
        data.update(ema20_slope=0.001, ema50_slope=0.001)  # +1 EMA_SLOPE_BULL
    if target >= 4:
        data.update(adx14=25.0)                         # +1 ADX_BULL_CONFIRM
    if target >= 5:
        data.update(breakout_high20=True)              # +1 BREAKOUT_HIGH20
    if target >= 6:
        data.update(volume_zscore20=1.5)              # +1 VOLUME_BREAKOUT_CONFIRM
    return ready_row(**data)


@pytest.mark.parametrize(
    "score, direction",
    [
        (3, Direction.NO_TRADE),
        (4, Direction.BUY),
        (5, Direction.BUY),
    ],
)
def test_buy_side_thresholds(score, direction):
    d = evaluate_signal(_bull_row_for_score(score))
    assert d.technical_score == score
    assert d.direction is direction


def _bear_row_for_score(target):
    data = dict(ema20=99.0, ema50=100.0, ema100=100.0)
    if target >= 2:
        data.update(close_vs_ema100=-0.01)
    if target >= 3:
        data.update(ema20_slope=-0.001, ema50_slope=-0.001)
    if target >= 4:
        data.update(adx14=25.0)
    if target >= 5:
        data.update(breakdown_low20=True)
    if target >= 6:
        data.update(volume_zscore20=1.5)
    return ready_row(**data)


@pytest.mark.parametrize(
    "score, direction",
    [
        (3, Direction.NO_TRADE),
        (4, Direction.SELL),
        (5, Direction.SELL),
    ],
)
def test_sell_side_thresholds(score, direction):
    d = evaluate_signal(_bear_row_for_score(score))
    assert d.technical_score == -score
    assert d.direction is direction


def test_raw_plus_4_with_rsi_over_75_becomes_technical_3_no_trade():
    d = evaluate_signal(ready_row(
        ema20=103, ema50=102, ema100=101, close_vs_ema100=0.02,
        ema20_slope=0.001, ema50_slope=0.001, rsi14=76.0,
    ))
    assert d.raw_score == 4
    assert d.technical_score == 3
    assert d.direction is Direction.NO_TRADE


def test_raw_minus_4_with_rsi_under_25_becomes_technical_minus_3_no_trade():
    d = evaluate_signal(ready_row(
        ema20=101, ema50=102, ema100=103, close_vs_ema100=-0.02,
        ema20_slope=-0.001, ema50_slope=-0.001, rsi14=24.0,
    ))
    assert d.raw_score == -4
    assert d.technical_score == -3
    assert d.direction is Direction.NO_TRADE
