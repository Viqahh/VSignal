from app.signals.engine import evaluate_signal

from .conftest import ready_row

# EMA direction comes from ema20 vs ema50 only.
_BULL_EMA = dict(ema20=101.0, ema50=100.0, ema100=100.0, close_vs_ema100=0.0)
_BEAR_EMA = dict(ema20=99.0, ema50=100.0, ema100=100.0, close_vs_ema100=0.0)
_NEUTRAL_EMA = dict(ema20=100.0, ema50=100.0, ema100=100.0, close_vs_ema100=0.0)


def _contribs(**overrides):
    return {c.rule_id: c.score for c in evaluate_signal(ready_row(**overrides)).contributions}


def test_bull_ema_direction_with_adx_exactly_20_confirms():
    c = _contribs(adx14=20.0, **_BULL_EMA)
    assert c.get("ADX_BULL_CONFIRM") == 1


def test_bear_ema_direction_with_adx_exactly_20_confirms():
    c = _contribs(adx14=20.0, **_BEAR_EMA)
    assert c.get("ADX_BEAR_CONFIRM") == -1


def test_adx_just_below_threshold_gives_no_confirmation():
    c = _contribs(adx14=19.999, **_BULL_EMA)
    assert "ADX_BULL_CONFIRM" not in c


def test_neutral_ema_direction_with_high_adx_gives_no_confirmation():
    c = _contribs(adx14=60.0, **_NEUTRAL_EMA)
    assert "ADX_BULL_CONFIRM" not in c
    assert "ADX_BEAR_CONFIRM" not in c


def test_adx_alone_does_not_decide_direction():
    # high ADX, neutral EMA, nothing else -> raw 0 -> NO_TRADE
    d = evaluate_signal(ready_row(adx14=80.0, **_NEUTRAL_EMA))
    assert d.raw_score == 0
    assert d.direction.value == "NO_TRADE"
