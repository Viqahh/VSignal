import copy

import pytest

from app.features.engine import calculate_features
from app.features.errors import FeatureInputError
from app.features.models import FEATURE_VERSION

from .conftest import make_candles, wavy_closes


def test_empty_input_returns_empty_list():
    assert calculate_features([]) == []


def test_single_closed_candle_produces_one_warmup_row():
    rows = calculate_features(make_candles([100.0]))
    assert len(rows) == 1
    row = rows[0]
    assert row.feature_version == FEATURE_VERSION
    assert row.symbol == "BTCUSDT"
    assert row.timeframe == "H1"
    assert row.is_ready is False
    assert row.ema20 is None
    assert row.breakout_high20 is False


def test_output_length_and_alignment_match_input():
    candles = make_candles(wavy_closes(120))
    rows = calculate_features(candles)
    assert len(rows) == len(candles)
    for candle, row in zip(candles, rows, strict=True):
        assert row.open_time == candle.open_time
        assert row.symbol == candle.symbol
        assert row.timeframe == candle.timeframe


def test_input_candles_are_not_mutated():
    candles = make_candles(wavy_closes(40))
    snapshot = copy.deepcopy(candles)
    calculate_features(candles)
    assert candles == snapshot


def test_mixed_symbol_rejected():
    candles = make_candles(wavy_closes(30))
    other = make_candles(wavy_closes(1), symbol="ETHUSDT")[0]
    candles.append(other)
    with pytest.raises(FeatureInputError, match="mixed symbols"):
        calculate_features(candles)


def test_mixed_timeframe_rejected():
    candles = make_candles(wavy_closes(30))
    bad = candles[-1].model_copy(update={"timeframe": "H4"})
    candles[-1] = bad
    with pytest.raises(FeatureInputError, match="mixed timeframes"):
        calculate_features(candles)


def test_unclosed_candle_rejected():
    candles = make_candles(wavy_closes(30))
    candles[-1] = candles[-1].model_copy(update={"is_closed": False})
    with pytest.raises(FeatureInputError, match="is not closed"):
        calculate_features(candles)


def test_duplicate_open_time_rejected():
    candles = make_candles(wavy_closes(30))
    candles[-1] = candles[-1].model_copy(update={"open_time": candles[-2].open_time})
    with pytest.raises(FeatureInputError, match="duplicate"):
        calculate_features(candles)


def test_out_of_order_rejected():
    candles = make_candles(wavy_closes(30))
    candles[10], candles[11] = candles[11], candles[10]
    with pytest.raises(FeatureInputError):
        calculate_features(candles)


def test_gap_rejected():
    candles = make_candles(wavy_closes(30))
    del candles[15]
    with pytest.raises(FeatureInputError, match="gap"):
        calculate_features(candles)
