import pytest

from app.signals.engine import evaluate_signal
from app.signals.models import Direction

from .conftest import ready_row


def _rsi_contribs(rsi, **overrides):
    d = evaluate_signal(ready_row(rsi14=rsi, **overrides))
    return {c.rule_id: c.score for c in d.contributions}


@pytest.mark.parametrize("rsi", [55.0, 60.0, 70.0])
def test_bull_zone_inclusive(rsi):
    assert _rsi_contribs(rsi) == {"RSI_BULL_ZONE": 1}


@pytest.mark.parametrize("rsi", [30.0, 37.0, 45.0])
def test_bear_zone_inclusive(rsi):
    assert _rsi_contribs(rsi) == {"RSI_BEAR_ZONE": -1}


@pytest.mark.parametrize("rsi", [54.999, 70.001, 29.999, 45.001, 50.0, 72.0])
def test_outside_zones_gives_no_directional_rsi_score(rsi):
    assert _rsi_contribs(rsi) == {}


# --- extreme penalty ------------------------------------------------------

def test_positive_raw_with_rsi_above_75_penalized_toward_zero():
    # full bull (+3) + slope (+1) = raw +4 ; rsi 80 -> penalty -1 -> technical +3
    d = evaluate_signal(
        ready_row(
            ema20=103, ema50=102, ema100=101, close_vs_ema100=0.02,
            ema20_slope=0.001, ema50_slope=0.001, rsi14=80.0,
        )
    )
    assert d.raw_score == 4
    assert d.technical_score == 3
    assert ("RSI_LONG_EXTREME_PENALTY", -1) in [(c.rule_id, c.score) for c in d.contributions]
    assert d.direction is Direction.NO_TRADE


def test_negative_raw_with_rsi_below_25_penalized_toward_zero():
    d = evaluate_signal(
        ready_row(
            ema20=101, ema50=102, ema100=103, close_vs_ema100=-0.02,
            ema20_slope=-0.001, ema50_slope=-0.001, rsi14=20.0,
        )
    )
    assert d.raw_score == -4
    assert d.technical_score == -3
    assert ("RSI_SHORT_EXTREME_PENALTY", 1) in [(c.rule_id, c.score) for c in d.contributions]
    assert d.direction is Direction.NO_TRADE


@pytest.mark.parametrize("rsi", [75.0, 25.0])
def test_exact_extreme_boundary_has_no_penalty(rsi):
    # build raw +4 (rsi 75) / raw -4 (rsi 25) and confirm no penalty contribution
    if rsi == 75.0:
        d = evaluate_signal(ready_row(
            ema20=103, ema50=102, ema100=101, close_vs_ema100=0.02,
            ema20_slope=0.001, ema50_slope=0.001, rsi14=75.0))
        assert d.raw_score == 4 and d.technical_score == 4
    else:
        d = evaluate_signal(ready_row(
            ema20=101, ema50=102, ema100=103, close_vs_ema100=-0.02,
            ema20_slope=-0.001, ema50_slope=-0.001, rsi14=25.0))
        assert d.raw_score == -4 and d.technical_score == -4
    assert all("PENALTY" not in c.rule_id for c in d.contributions)


def test_raw_score_zero_has_no_penalty_even_with_extreme_rsi():
    d = evaluate_signal(ready_row(rsi14=95.0))
    assert d.raw_score == 0
    assert d.technical_score == 0
    assert d.contributions == ()


def test_penalty_never_flips_direction_past_zero():
    # raw +1 (only PRICE_ABOVE_EMA100), rsi 90 -> technical 0, never SELL
    d = evaluate_signal(
        ready_row(ema20=100, ema50=100, ema100=100, close_vs_ema100=0.01, rsi14=90.0)
    )
    assert d.raw_score == 1
    assert d.technical_score == 0
    assert d.direction is Direction.NO_TRADE
