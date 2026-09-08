import math

import pytest

from app.features.engine import calculate_features
from app.features.models import READINESS_FIELDS

from .conftest import make_candles, wavy_closes

# EMA100 (first value at index 99) is the longest warm-up in the Phase 3 set for
# every timeframe: the 24h-equivalent return needs 96 (M15) / 24 (H1) / 6 (H4)
# bars, all <= 99.
EXPECTED_FIRST_READY_INDEX = 99


@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_earliest_ready_index_is_driven_by_actual_features(timeframe):
    rows = calculate_features(make_candles(wavy_closes(140), timeframe=timeframe))
    first_ready = next((i for i, r in enumerate(rows) if r.is_ready), None)
    assert first_ready == EXPECTED_FIRST_READY_INDEX


@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_no_row_is_ready_while_a_required_field_is_none(timeframe):
    rows = calculate_features(make_candles(wavy_closes(140), timeframe=timeframe))
    for row in rows:
        dump = row.model_dump()
        missing = [f for f in READINESS_FIELDS if dump[f] is None]
        if row.is_ready:
            assert missing == []
        else:
            assert missing != []


def test_ready_rows_contain_only_finite_numbers():
    rows = calculate_features(make_candles(wavy_closes(140)))
    for row in rows:
        if not row.is_ready:
            continue
        for name, value in row.model_dump().items():
            if isinstance(value, float):
                assert math.isfinite(value), name


def test_warmup_rows_keep_none_and_are_not_dropped():
    candles = make_candles(wavy_closes(50))
    rows = calculate_features(candles)
    assert len(rows) == len(candles)
    assert rows[0].ema20 is None
    assert all(r.is_ready is False for r in rows)  # 50 < 99
