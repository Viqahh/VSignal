import math

import pytest

from app.features.indicators import adx_series

TOL = 1e-9


def _perfect_uptrend(n: int):
    highs = [10.0 + i for i in range(n)]
    lows = [8.0 + i for i in range(n)]
    closes = [9.0 + i for i in range(n)]
    return highs, lows, closes


def test_di_first_index_and_adx_first_index():
    adx, pdi, mdi = adx_series(*_perfect_uptrend(40), period=14)
    assert all(v is None for v in pdi[:13])
    assert pdi[13] is not None and mdi[13] is not None
    assert all(v is None for v in adx[:26])
    assert adx[26] is not None


def test_perfect_uptrend_frozen_values():
    highs, lows, closes = _perfect_uptrend(40)
    adx, pdi, mdi = adx_series(highs, lows, closes, period=14)
    # every step: +DM = 1, -DM = 0, TR = 2  -> -DI = 0, DX = 100 at every index
    for value in mdi[13:]:
        assert value == pytest.approx(0.0, abs=TOL)
    for value in pdi[13:]:
        assert value > 0.0
    # seed +DM RMA at index 13 = mean(0, 1*13)/... = 13/14 ; /TR 2 -> +DI
    assert pdi[13] == pytest.approx(100.0 * (13.0 / 14.0) / 2.0, abs=1e-9)
    # DX is 100 everywhere -> ADX seed and all subsequent values are exactly 100
    for value in adx[26:]:
        assert value == pytest.approx(100.0, abs=1e-9)


def test_equal_up_and_down_move_sets_neither_dm():
    # symmetric expansion: high +1, low -1 each bar -> up_move == down_move == 1
    highs = [100.0 + i for i in range(30)]
    lows = [100.0 - i for i in range(30)]
    closes = [100.0] * 30
    adx, pdi, mdi = adx_series(highs, lows, closes, period=14)
    for value in pdi[13:]:
        assert value == pytest.approx(0.0, abs=TOL)
    for value in mdi[13:]:
        assert value == pytest.approx(0.0, abs=TOL)


def test_flat_market_is_finite_and_zero():
    highs = [100.0] * 40
    lows = [100.0] * 40
    closes = [100.0] * 40
    adx, pdi, mdi = adx_series(highs, lows, closes, period=14)
    for series in (adx, pdi, mdi):
        for value in series:
            if value is not None:
                assert math.isfinite(value)
    assert pdi[13] == 0.0 and mdi[13] == 0.0  # zero smoothed TR path
    assert adx[26] == 0.0                     # DX = 0 everywhere


def test_adx_within_bounds():
    highs, lows, closes = [], [], []
    c = 100.0
    for i in range(200):
        c = max(1.0, c * (1 + 0.02 * math.sin(i / 3)))
        highs.append(c * 1.01)
        lows.append(c * 0.99)
        closes.append(c)
    adx, pdi, mdi = adx_series(highs, lows, closes, period=14)
    for value in adx:
        if value is not None:
            assert -1e-9 <= value <= 100.0 + 1e-9


def test_prefix_invariance_of_adx():
    highs, lows, closes = _perfect_uptrend(90)
    a_short = adx_series(highs[:60], lows[:60], closes[:60], period=14)
    a_long = adx_series(highs, lows, closes, period=14)
    for i in range(3):
        assert a_short[i] == a_long[i][:60]
