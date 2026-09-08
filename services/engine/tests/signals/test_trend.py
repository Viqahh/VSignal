from app.signals.engine import evaluate_signal

from .conftest import ready_row


def _contribs(**overrides):
    return {c.rule_id: c.score for c in evaluate_signal(ready_row(**overrides)).contributions}


def test_full_bull_stack_is_plus_3_only():
    c = _contribs(ema20=103, ema50=102, ema100=101, close_vs_ema100=0.02)
    assert c == {"TREND_FULL_BULL": 3}


def test_full_bear_stack_is_minus_3_only():
    c = _contribs(ema20=101, ema50=102, ema100=103, close_vs_ema100=-0.02)
    assert c == {"TREND_FULL_BEAR": -3}


def test_full_stack_does_not_also_emit_partial_rules():
    c = _contribs(ema20=103, ema50=102, ema100=101, close_vs_ema100=0.5)
    assert "TREND_EMA20_ABOVE_EMA50" not in c
    assert "PRICE_ABOVE_EMA100" not in c


def test_partial_ema20_above_ema50():
    # not a full stack: ema50 < ema100
    c = _contribs(ema20=103, ema50=100, ema100=101, close_vs_ema100=0.0)
    assert c == {"TREND_EMA20_ABOVE_EMA50": 1}


def test_partial_ema20_below_ema50():
    c = _contribs(ema20=99, ema50=102, ema100=101, close_vs_ema100=0.0)
    assert c == {"TREND_EMA20_BELOW_EMA50": -1}


def test_price_above_ema100_via_positive_close_vs_ema100():
    c = _contribs(ema20=100, ema50=100, ema100=100, close_vs_ema100=0.01)
    assert c == {"PRICE_ABOVE_EMA100": 1}


def test_price_below_ema100_via_negative_close_vs_ema100():
    c = _contribs(ema20=100, ema50=100, ema100=100, close_vs_ema100=-0.01)
    assert c == {"PRICE_BELOW_EMA100": -1}


def test_all_equal_gives_no_trend_contribution():
    assert _contribs(ema20=100, ema50=100, ema100=100, close_vs_ema100=0.0) == {}


def test_mixed_partial_signals_offset_to_zero():
    # ema20 > ema50 (+1) but close below EMA100 (-1); not a full stack
    c = _contribs(ema20=103, ema50=100, ema100=105, close_vs_ema100=-0.01)
    assert c == {"TREND_EMA20_ABOVE_EMA50": 1, "PRICE_BELOW_EMA100": -1}
    assert sum(c.values()) == 0
