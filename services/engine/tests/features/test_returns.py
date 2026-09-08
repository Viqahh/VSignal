import pytest

from app.features.engine import calculate_features
from app.features.indicators import return_k_series

from .conftest import make_candles

TOL = 1e-9


def test_return_k_warmup_positions():
    closes = [100.0 + i for i in range(15)]
    assert return_k_series(closes, 1)[0] is None
    assert return_k_series(closes, 3)[2] is None
    assert return_k_series(closes, 3)[3] is not None
    assert return_k_series(closes, 12)[11] is None
    assert return_k_series(closes, 12)[12] is not None


def test_return_k_value_is_simple_return():
    closes = [10.0, 11.0, 12.0, 13.0]
    assert return_k_series(closes, 1)[1] == pytest.approx(0.1, abs=TOL)
    assert return_k_series(closes, 3)[3] == pytest.approx(13.0 / 10.0 - 1, abs=TOL)


def test_return_k_zero_denominator_is_none():
    closes = [0.0, 5.0, 6.0]
    assert return_k_series(closes, 1)[1] is None
    assert return_k_series(closes, 2)[2] is None


@pytest.mark.parametrize("timeframe, bars", [("M15", 96), ("H1", 24), ("H4", 6)])
def test_24h_equivalent_mapping_per_timeframe(timeframe, bars):
    # geometric series so close_t / close_(t-bars) - 1 is exactly (1.001**bars) - 1
    closes = [100.0 * (1.001**i) for i in range(bars + 5)]
    candles = make_candles(closes, timeframe=timeframe)
    rows = calculate_features(candles)
    assert rows[bars - 1].return_24h_equivalent is None
    assert rows[bars].return_24h_equivalent == pytest.approx(1.001**bars - 1, abs=1e-9)
