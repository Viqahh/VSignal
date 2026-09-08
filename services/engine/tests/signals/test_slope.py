import pytest

from app.signals.engine import evaluate_signal

from .conftest import ready_row

T = 0.0001


def _slope_contribs(s20, s50):
    d = evaluate_signal(ready_row(ema20_slope=s20, ema50_slope=s50))
    return {c.rule_id: c.score for c in d.contributions}


def test_both_slopes_above_threshold_bull():
    assert _slope_contribs(0.0002, 0.0002) == {"EMA_SLOPE_BULL": 1}


def test_both_slopes_below_negative_threshold_bear():
    assert _slope_contribs(-0.0002, -0.0002) == {"EMA_SLOPE_BEAR": -1}


@pytest.mark.parametrize(
    "s20, s50",
    [
        (T, T),          # exactly +threshold -> not "beyond"
        (-T, -T),        # exactly -threshold
        (0.0002, -0.0002),  # one above, one below
        (0.0002, 0.00005),  # one above, one inside noise band
        (T, 0.0002),     # one exactly at threshold, one beyond
    ],
)
def test_slope_boundaries_give_no_contribution(s20, s50):
    assert _slope_contribs(s20, s50) == {}
