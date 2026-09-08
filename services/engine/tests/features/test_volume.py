import math
import statistics

import pytest

from app.features.indicators import volume_change_series, volume_zscore_series

TOL = 1e-9


def test_first_volume_change_is_none():
    out = volume_change_series([100.0, 110.0, 120.0])
    assert out[0] is None
    assert out[1] == pytest.approx(0.1, abs=TOL)


def test_previous_volume_zero_gives_none():
    out = volume_change_series([0.0, 50.0, 50.0])
    assert out[1] is None
    assert out[2] == pytest.approx(0.0, abs=TOL)


def test_zscore_unavailable_before_20_prior_volumes():
    out = volume_zscore_series([100.0] * 20, period=20)
    assert all(v is None for v in out[:20])


def test_zscore_excludes_current_volume_from_baseline():
    volumes = [100.0] * 20 + [400.0]
    out = volume_zscore_series(volumes, period=20)
    # baseline = twenty 100s -> sigma 0 -> None (current 400 must not enter baseline)
    assert out[20] is None


def test_zscore_hand_calculated():
    baseline = [10.0, 12.0, 8.0, 11.0, 9.0] * 4  # 20 values
    current = 20.0
    volumes = baseline + [current]
    out = volume_zscore_series(volumes, period=20)
    mean = statistics.fmean(baseline)
    sigma = statistics.pstdev(baseline)
    assert out[20] == pytest.approx((current - mean) / sigma, abs=TOL)


def test_zero_baseline_std_gives_none_not_infinity():
    volumes = [5.0] * 20 + [123.0]
    out = volume_zscore_series(volumes, period=20)
    assert out[20] is None
    for value in out:
        if value is not None:
            assert math.isfinite(value)
