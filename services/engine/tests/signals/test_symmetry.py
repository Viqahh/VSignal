"""Paired long/short tests to catch accidental directional bias."""

from app.signals.engine import evaluate_signal
from app.signals.models import Direction

from .conftest import ready_row


def _score(**overrides):
    return evaluate_signal(ready_row(**overrides)).raw_score


def test_full_stack_symmetry():
    assert _score(ema20=103, ema50=102, ema100=101, close_vs_ema100=0.02) == 3
    assert _score(ema20=101, ema50=102, ema100=103, close_vs_ema100=-0.02) == -3


def test_slope_symmetry():
    assert _score(ema20_slope=0.001, ema50_slope=0.001) == 1
    assert _score(ema20_slope=-0.001, ema50_slope=-0.001) == -1


def test_rsi_zone_symmetry():
    assert _score(rsi14=62.0) == 1
    assert _score(rsi14=38.0) == -1


def test_adx_confirm_symmetry():
    assert _score(adx14=25.0, ema20=101, ema50=100, ema100=100) == 1 + 1  # +ADX +partial trend
    assert _score(adx14=25.0, ema20=99, ema50=100, ema100=100) == -1 - 1


def test_breakout_breakdown_symmetry():
    assert _score(breakout_high20=True) == 1
    assert _score(breakdown_low20=True) == -1


def test_volume_confirm_symmetry():
    assert _score(breakout_high20=True, volume_zscore20=2.0) == 2
    assert _score(breakdown_low20=True, volume_zscore20=2.0) == -2


def test_buy_sell_threshold_symmetry():
    buy = evaluate_signal(ready_row(
        ema20=101, ema50=100, ema100=100, close_vs_ema100=0.01,
        ema20_slope=0.001, ema50_slope=0.001, adx14=25.0,
    ))
    sell = evaluate_signal(ready_row(
        ema20=99, ema50=100, ema100=100, close_vs_ema100=-0.01,
        ema20_slope=-0.001, ema50_slope=-0.001, adx14=25.0,
    ))
    assert buy.technical_score == 4 and buy.direction is Direction.BUY
    assert sell.technical_score == -4 and sell.direction is Direction.SELL
    assert buy.signal_strength == sell.signal_strength == 50
