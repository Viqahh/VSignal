import pytest

from app.features.indicators import rsi_series

TOL = 1e-9


def test_first_rsi_appears_at_index_14():
    out = rsi_series([100.0 + i for i in range(20)], period=14)
    assert all(v is None for v in out[:14])
    assert out[14] is not None


def test_strictly_rising_series_gives_rsi_100():
    out = rsi_series([100.0 + i for i in range(30)], period=14)
    for value in out[14:]:
        assert value == pytest.approx(100.0, abs=TOL)


def test_strictly_falling_series_gives_rsi_0():
    out = rsi_series([100.0 - i for i in range(30)], period=14)
    for value in out[14:]:
        assert value == pytest.approx(0.0, abs=TOL)


def test_flat_series_gives_rsi_50():
    out = rsi_series([100.0] * 30, period=14)
    for value in out[14:]:
        assert value == pytest.approx(50.0, abs=TOL)


def test_frozen_reference_sequence():
    # Alternating +2 / -1 moves. Every gain = 2, every loss = 1 in fixed slots.
    closes = [100.0]
    for i in range(20):
        closes.append(closes[-1] + (2.0 if i % 2 == 0 else -1.0))
    out = rsi_series(closes, period=14)
    # changes 1..14: +2,-1 repeating 7 times -> 7 gains of 2, 7 losses of 1
    # avg_gain = 14/14 = 1.0 ; avg_loss = 7/14 = 0.5 ; RS = 2 ; RSI = 100 - 100/3
    assert out[14] == pytest.approx(100.0 - 100.0 / 3.0, abs=1e-9)


def test_rsi_always_within_bounds_and_finite():
    import math

    closes = [100.0]
    for i in range(200):
        closes.append(max(1.0, closes[-1] * (1 + 0.03 * math.sin(i))))
    for value in rsi_series(closes, period=14):
        if value is not None:
            assert math.isfinite(value)
            assert -1e-9 <= value <= 100.0 + 1e-9
