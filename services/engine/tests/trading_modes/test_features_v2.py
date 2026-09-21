import copy
import math
from decimal import Decimal

import pytest

from app.features.errors import FeatureInputError
from app.trading_modes.acquisition import required_closed_history_bars
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2
from app.trading_modes.features import FEATURE_VERSION_V2, calculate_features_v2

from .conftest import make_candles_v2, wavy_closes

# EMA100 (first ready at index 99) is the longest warm-up shared by every
# timeframe whose 24h-return lookback is <= 99 bars (M15/M30/H1/H4/D1). M1/M5
# are instead driven by their own longer 24h-return lookback (1440/288 bars).
EXPECTED_FIRST_READY_INDEX = {
    "M1": 1440,
    "M5": 288,
    "M15": 99,
    "M30": 99,
    "H1": 99,
    "H4": 99,
    "D1": 99,
}


def test_empty_input_returns_empty_list():
    assert calculate_features_v2([]) == []


def test_output_length_and_alignment_match_input():
    candles = make_candles_v2(wavy_closes(120), timeframe="H1")
    rows = calculate_features_v2(candles)
    assert len(rows) == len(candles)
    for candle, row in zip(candles, rows, strict=True):
        assert row.open_time == candle.open_time
        assert row.symbol == candle.symbol
        assert row.timeframe == candle.timeframe


def test_feature_version_identity():
    rows = calculate_features_v2(make_candles_v2(wavy_closes(10), timeframe="M30"))
    assert all(r.feature_version == FEATURE_VERSION_V2 for r in rows)
    assert FEATURE_VERSION_V2 == "features-v0.2"


def test_input_candles_are_not_mutated():
    candles = make_candles_v2(wavy_closes(40), timeframe="D1")
    snapshot = copy.deepcopy(candles)
    calculate_features_v2(candles)
    assert candles == snapshot


def test_non_canonical_lowercase_timeframe_rejected():
    candles = make_candles_v2(wavy_closes(30), timeframe="H1")
    candles = [c.model_copy(update={"timeframe": "h1"}) for c in candles]
    with pytest.raises(FeatureInputError, match="canonical"):
        calculate_features_v2(candles)


def test_mixed_timeframe_rejected():
    candles = make_candles_v2(wavy_closes(30), timeframe="M30")
    bad = candles[-1].model_copy(update={"timeframe": "H4"})
    candles[-1] = bad
    with pytest.raises(FeatureInputError, match="mixed timeframes"):
        calculate_features_v2(candles)


def test_unclosed_candle_rejected():
    candles = make_candles_v2(wavy_closes(30), timeframe="D1")
    candles[-1] = candles[-1].model_copy(update={"is_closed": False})
    with pytest.raises(FeatureInputError, match="is not closed"):
        calculate_features_v2(candles)


def test_duplicate_open_time_rejected():
    candles = make_candles_v2(wavy_closes(30), timeframe="M1")
    candles[-1] = candles[-1].model_copy(update={"open_time": candles[-2].open_time})
    with pytest.raises(FeatureInputError, match="duplicate"):
        calculate_features_v2(candles)


def test_gap_rejected():
    candles = make_candles_v2(wavy_closes(30), timeframe="M5")
    del candles[15]
    with pytest.raises(FeatureInputError, match="gap"):
        calculate_features_v2(candles)


def test_non_finite_decimal_candle_field_rejected():
    candles = make_candles_v2(wavy_closes(30), timeframe="H1")
    candles[10] = candles[10].model_copy(update={"close": Decimal("NaN")})
    with pytest.raises(FeatureInputError, match="non-finite close"):
        calculate_features_v2(candles)


def test_finite_decimal_that_overflows_float_is_rejected():
    candles = make_candles_v2(wavy_closes(30), timeframe="H4")
    candles[12] = candles[12].model_copy(update={"high": Decimal("1e400")})
    with pytest.raises(FeatureInputError, match="outside float range"):
        calculate_features_v2(candles)


@pytest.mark.parametrize("timeframe", list(TIMEFRAME_SECONDS_V2))
def test_first_ready_index_for_every_v2_timeframe(timeframe):
    n = required_closed_history_bars(timeframe) + 50
    rows = calculate_features_v2(make_candles_v2(wavy_closes(n), timeframe=timeframe))
    first_ready = next((i for i, r in enumerate(rows) if r.is_ready), None)
    assert first_ready == EXPECTED_FIRST_READY_INDEX[timeframe]


@pytest.mark.parametrize("timeframe", list(TIMEFRAME_SECONDS_V2))
def test_latest_row_ready_at_required_history_length(timeframe):
    n = required_closed_history_bars(timeframe)
    rows = calculate_features_v2(make_candles_v2(wavy_closes(n), timeframe=timeframe))
    assert rows[-1].is_ready is True
    assert rows[-1].return_24h_equivalent is not None


def test_ready_rows_contain_only_finite_numbers():
    rows = calculate_features_v2(make_candles_v2(wavy_closes(140), timeframe="H4"))
    for row in rows:
        if not row.is_ready:
            continue
        for name, value in row.model_dump().items():
            if isinstance(value, float):
                assert math.isfinite(value), name


def test_prefix_causality_invariance_on_expanded_timeframe():
    candles = make_candles_v2(wavy_closes(150), timeframe="M30")
    full = calculate_features_v2(candles)
    prefix = calculate_features_v2(candles[:100])
    for a, b in zip(prefix, full[:100], strict=True):
        assert a.model_dump() == b.model_dump()
