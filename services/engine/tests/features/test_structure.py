import pytest

from app.features.indicators import structure_series

TOL = 1e-9


def _series(highs, lows, closes):
    return structure_series(highs, lows, closes, lookback=20)


def test_requires_20_prior_candles():
    highs = [float(i) for i in range(25)]
    s_high, s_low, d_high, d_low, brk_up, brk_dn = _series(highs, highs, highs)
    assert all(v is None for v in s_high[:20])
    assert all(v is None for v in d_high[:20])
    assert all(f is False for f in brk_up[:20])
    assert s_high[20] is not None


def test_prior_high_and_low_exclude_current_candle():
    highs = [10.0] * 20 + [999.0]
    lows = [5.0] * 20 + [0.1]
    closes = [8.0] * 21
    s_high, s_low, d_high, d_low, brk_up, brk_dn = _series(highs, lows, closes)
    assert s_high[20] == 10.0   # not 999
    assert s_low[20] == 5.0     # not 0.1


def test_signed_distances():
    highs = [12.0] * 20 + [12.0]
    lows = [8.0] * 20 + [8.0]
    closes = [10.0] * 21
    s_high, s_low, d_high, d_low, *_ = _series(highs, lows, closes)
    assert d_high[20] == pytest.approx((12.0 - 10.0) / 10.0, abs=TOL)   # +0.2
    assert d_low[20] == pytest.approx((10.0 - 8.0) / 10.0, abs=TOL)     # +0.2


def test_breakout_is_strict_greater_than():
    highs = [10.0] * 20 + [10.0]
    equal = _series(highs, [1.0] * 21, [10.0] * 21)   # close == prior high
    above = _series(highs, [1.0] * 21, [9.0] * 20 + [10.0001])
    assert equal[4][20] is False        # brk_up, exact equality is not a breakout
    assert above[4][20] is True


def test_breakdown_is_strict_less_than():
    lows = [10.0] * 20 + [10.0]
    highs = [50.0] * 21
    equal = _series(highs, lows, [10.0] * 21)          # close == prior low
    below = _series(highs, lows, [11.0] * 20 + [9.9999])
    assert equal[5][20] is False        # brk_dn
    assert below[5][20] is True
