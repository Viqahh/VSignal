import pytest

from app.signals.engine import evaluate_signal
from app.signals.models import Direction

from .conftest import full_bear_row, full_bull_row, not_ready_row, ready_row

# floor(abs(score) * 100 / 8)
EXPECTED = {0: 0, 1: 12, 2: 25, 3: 37, 4: 50, 5: 62, 6: 75, 7: 87, 8: 100}


def _bull_score(target):
    data = dict(ema20=101.0, ema50=100.0, ema100=100.0)
    if target >= 2:
        data.update(close_vs_ema100=0.01)
    if target >= 3:
        data.update(ema20_slope=0.001, ema50_slope=0.001)
    if target >= 4:
        data.update(adx14=25.0)
    if target >= 5:
        data.update(breakout_high20=True)
    if target >= 6:
        data.update(volume_zscore20=1.5)
    return ready_row(**data)


@pytest.mark.parametrize("score, strength", list(EXPECTED.items()))
def test_signal_strength_positive_mapping(score, strength):
    if score == 0:
        d = evaluate_signal(ready_row())
    elif score <= 6:
        d = evaluate_signal(_bull_score(score))
    elif score == 7:
        # full bull (+8) minus the EMA slope point
        d = evaluate_signal(full_bull_row(ema20_slope=0.0, ema50_slope=0.0))
    else:
        d = evaluate_signal(full_bull_row())
    assert d.technical_score == score
    assert d.signal_strength == strength


def _bear_score(target):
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


@pytest.mark.parametrize("score, strength", list(EXPECTED.items()))
def test_signal_strength_is_symmetric_for_negative_scores(score, strength):
    if score == 0:
        d = evaluate_signal(ready_row())
    elif score <= 6:
        d = evaluate_signal(_bear_score(score))
    elif score == 7:
        d = evaluate_signal(full_bear_row(ema20_slope=0.0, ema50_slope=0.0))
    else:
        d = evaluate_signal(full_bear_row())
    assert d.technical_score == -score
    assert d.signal_strength == strength


@pytest.mark.parametrize("row", [full_bull_row(), full_bear_row(), ready_row()])
def test_confidence_is_none_for_every_evaluated_direction(row):
    d = evaluate_signal(row)
    assert d.confidence is None


def test_confidence_and_strength_none_for_non_ready():
    d = evaluate_signal(not_ready_row())
    assert d.signal_strength is None
    assert d.confidence is None
    assert d.direction is Direction.NO_TRADE
