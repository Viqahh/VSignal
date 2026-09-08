import pytest

from app.features.indicators import atr_pct_series, true_range_series, wilder_rma

TOL = 1e-9


def test_true_range_first_candle_is_high_minus_low():
    tr = true_range_series([10.0, 11.0], [8.0, 9.0], [9.0, 10.0])
    assert tr[0] == pytest.approx(2.0, abs=TOL)


def test_true_range_uses_previous_close_on_gap():
    # gap up: prev close 9, current low 20 -> |low - prev_close| dominates
    highs = [10.0, 25.0]
    lows = [8.0, 20.0]
    closes = [9.0, 22.0]
    tr = true_range_series(highs, lows, closes)
    assert tr[1] == pytest.approx(max(25.0 - 20.0, abs(25.0 - 9.0), abs(20.0 - 9.0)), abs=TOL)
    assert tr[1] == pytest.approx(16.0, abs=TOL)


def test_atr_warmup_and_seed_is_mean_of_first_14_true_ranges():
    highs = [10.0 + i for i in range(20)]
    lows = [8.0 + i for i in range(20)]
    closes = [9.0 + i for i in range(20)]
    tr = true_range_series(highs, lows, closes)
    atr = wilder_rma(tr, 14)
    assert all(v is None for v in atr[:13])
    assert atr[13] == pytest.approx(sum(tr[:14]) / 14, abs=TOL)
    # next value follows the Wilder update
    assert atr[14] == pytest.approx((atr[13] * 13 + tr[14]) / 14, abs=TOL)


def test_constant_range_constant_close_gives_stable_atr():
    # high = C+1, low = C-1, close = C -> TR = 2 for every bar
    highs = [101.0] * 30
    lows = [99.0] * 30
    closes = [100.0] * 30
    atr = wilder_rma(true_range_series(highs, lows, closes), 14)
    for value in atr[13:]:
        assert value == pytest.approx(2.0, abs=TOL)


def test_atr_is_non_negative():
    import math

    highs, lows, closes = [], [], []
    c = 100.0
    for i in range(120):
        c = max(1.0, c * (1 + 0.02 * math.sin(i)))
        highs.append(c * 1.01)
        lows.append(c * 0.99)
        closes.append(c)
    for value in wilder_rma(true_range_series(highs, lows, closes), 14):
        if value is not None:
            assert value >= 0.0


def test_atr_pct_is_atr_over_close():
    atr = [None, None, 2.0, 4.0]
    closes = [10.0, 10.0, 10.0, 0.0]
    pct = atr_pct_series(atr, closes)
    assert pct[2] == pytest.approx(0.2, abs=TOL)
    assert pct[3] is None  # zero close
