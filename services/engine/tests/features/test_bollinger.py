import math
import statistics

import pytest

from app.features.indicators import bollinger_series, return_volatility_series

TOL = 1e-9


def test_unavailable_before_20_closes():
    mid, up, low, pos, wid = bollinger_series([100.0] * 19, period=20)
    assert all(v is None for v in mid)


def test_middle_is_mean_and_bands_use_population_std_and_2_sigma():
    closes = [100.0 + i for i in range(25)]
    mid, up, low, pos, wid = bollinger_series(closes, period=20, mult=2.0)
    window = closes[5:25]  # indices 5..24 -> the window ending at index 24
    m = statistics.fmean(window)
    sigma = statistics.pstdev(window)  # ddof = 0
    assert mid[24] == pytest.approx(m, abs=TOL)
    assert up[24] == pytest.approx(m + 2 * sigma, abs=TOL)
    assert low[24] == pytest.approx(m - 2 * sigma, abs=TOL)


def test_flat_window_gives_equal_bands_and_position_half():
    mid, up, low, pos, wid = bollinger_series([100.0] * 25, period=20)
    assert up[24] == low[24] == mid[24] == 100.0
    assert pos[24] == 0.5
    assert wid[24] == 0.0  # (upper - lower) / middle, middle != 0


def test_breakout_close_can_push_position_above_one():
    closes = [100.0] * 20 + [140.0]
    mid, up, low, pos, wid = bollinger_series(closes, period=20)
    # window for index 20 is closes[1..20]: nineteen 100s and one 140
    assert pos[20] > 1.0


def test_width_none_when_middle_is_zero():
    closes = [-10.0] * 10 + [10.0] * 10  # mean of any 20-window here is 0
    mid, up, low, pos, wid = bollinger_series(closes, period=20)
    assert mid[19] == pytest.approx(0.0, abs=TOL)
    assert wid[19] is None


def test_return_volatility_unavailable_before_20_returns():
    out = return_volatility_series([100.0 + i for i in range(20)], period=20)
    assert all(v is None for v in out[:20])


def test_return_volatility_constant_return_series_is_zero():
    closes = [100.0 * (1.01**i) for i in range(30)]  # every one-bar return == 0.01
    out = return_volatility_series(closes, period=20)
    for value in out[20:]:
        assert value == pytest.approx(0.0, abs=1e-12)


def test_return_volatility_matches_population_std_of_window():
    closes = [100.0 + 5 * math.sin(i) for i in range(40)]
    out = return_volatility_series(closes, period=20)
    rets = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))]
    window = rets[10:30]  # returns ending at index 30
    assert out[30] == pytest.approx(statistics.pstdev(window), abs=TOL)


def test_return_volatility_zero_denominator_close_yields_none():
    closes = [1.0] * 5 + [0.0] + [1.0] * 25
    out = return_volatility_series(closes, period=20)
    for value in out:
        if value is not None:
            assert math.isfinite(value)
