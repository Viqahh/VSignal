import pytest

from app.features.indicators import ema_series, normalized_slope, ratio_minus_one

TOL = 1e-9


def test_warmup_positions_are_none():
    out = ema_series([1, 2, 3, 4, 5], period=3)
    assert out[0] is None and out[1] is None
    assert out[2] is not None


def test_seed_is_exact_simple_mean_and_recursion_is_hand_checkable():
    # closes 2,4,6,8,10 ; period 3 ; alpha = 2/(3+1) = 0.5
    out = ema_series([2, 4, 6, 8, 10], period=3)
    assert out[2] == pytest.approx(4.0, abs=TOL)          # mean(2,4,6)
    assert out[3] == pytest.approx(0.5 * 8 + 0.5 * 4, abs=TOL)   # 6.0
    assert out[4] == pytest.approx(0.5 * 10 + 0.5 * 6, abs=TOL)  # 8.0


def test_constant_price_stays_constant_once_initialized():
    out = ema_series([50.0] * 30, period=20)
    for value in out[19:]:
        assert value == pytest.approx(50.0, abs=TOL)


def test_slope_and_distance_are_zero_for_constant_price():
    closes = [50.0] * 30
    ema = ema_series(closes, period=20)
    slope = normalized_slope(ema)
    dist = ratio_minus_one(closes, ema)
    for value in slope[20:]:
        assert value == pytest.approx(0.0, abs=TOL)
    for value in dist[19:]:
        assert value == pytest.approx(0.0, abs=TOL)


def test_slope_none_until_two_emas_available():
    ema = ema_series(list(range(1, 40)), period=20)
    slope = normalized_slope(ema)
    assert slope[19] is None       # only the seed exists at index 19
    assert slope[20] is not None


def test_prefix_invariance_of_ema():
    closes = [100 + i * 0.7 for i in range(80)]
    short = ema_series(closes[:50], period=20)
    long = ema_series(closes, period=20)
    assert short == long[:50]
