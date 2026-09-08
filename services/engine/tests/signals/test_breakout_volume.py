import pytest

from app.signals.engine import evaluate_signal
from app.signals.errors import SignalInputError

from .conftest import ready_row


def _contribs(**overrides):
    return {c.rule_id: c.score for c in evaluate_signal(ready_row(**overrides)).contributions}


def test_breakout_high20_adds_plus_1():
    assert _contribs(breakout_high20=True) == {"BREAKOUT_HIGH20": 1}


def test_breakdown_low20_adds_minus_1():
    assert _contribs(breakdown_low20=True) == {"BREAKDOWN_LOW20": -1}


def test_neither_breakout_nor_breakdown_gives_zero():
    assert _contribs() == {}


def test_both_true_raises_signal_input_error():
    with pytest.raises(SignalInputError, match="both breakout"):
        evaluate_signal(ready_row(breakout_high20=True, breakdown_low20=True))


def test_volume_confirms_breakout_when_z_above_1():
    c = _contribs(breakout_high20=True, volume_zscore20=1.01)
    assert c == {"BREAKOUT_HIGH20": 1, "VOLUME_BREAKOUT_CONFIRM": 1}


def test_volume_confirms_breakdown_when_z_above_1():
    c = _contribs(breakdown_low20=True, volume_zscore20=1.01)
    assert c == {"BREAKDOWN_LOW20": -1, "VOLUME_BREAKDOWN_CONFIRM": -1}


def test_z_exactly_1_awards_no_volume_point():
    c = _contribs(breakout_high20=True, volume_zscore20=1.0)
    assert c == {"BREAKOUT_HIGH20": 1}


def test_high_z_without_breakout_gives_no_volume_point():
    assert _contribs(volume_zscore20=5.0) == {}


def test_breakout_with_low_z_is_breakout_point_only():
    assert _contribs(breakout_high20=True, volume_zscore20=0.2) == {"BREAKOUT_HIGH20": 1}


def test_breakdown_with_low_z_is_breakdown_point_only():
    assert _contribs(breakdown_low20=True, volume_zscore20=0.2) == {"BREAKDOWN_LOW20": -1}
