"""Mandatory A8B acceptance gate: features-v0.2 must be exactly identical to
features-v0.1 on the original M15/H1/H4 domain, field-for-field, except
``feature_version``. Approximate equality is never used here — the exact
same indicator primitives and formulas must yield the exact same values.
"""

from __future__ import annotations

import pytest

from app.features.engine import calculate_features
from app.features.models import FEATURE_VERSION
from app.trading_modes.features import FEATURE_VERSION_V2, calculate_features_v2

from ..features.conftest import make_candles as make_candles_v1
from ..features.conftest import wavy_closes


@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_v2_matches_v1_exactly_except_version(timeframe):
    candles = make_candles_v1(wavy_closes(150), timeframe=timeframe)

    v1_rows = calculate_features(candles)
    v2_rows = calculate_features_v2(candles)

    assert len(v1_rows) == len(v2_rows) == len(candles)
    ready_count = sum(1 for r in v1_rows if r.is_ready)
    assert ready_count > 0, "expected some ready rows to make parity meaningful"

    for v1_row, v2_row in zip(v1_rows, v2_rows, strict=True):
        v1_dump = v1_row.model_dump()
        v2_dump = v2_row.model_dump()

        assert v1_dump["feature_version"] == FEATURE_VERSION
        assert v2_dump["feature_version"] == FEATURE_VERSION_V2

        del v1_dump["feature_version"]
        del v2_dump["feature_version"]

        assert v1_dump == v2_dump
