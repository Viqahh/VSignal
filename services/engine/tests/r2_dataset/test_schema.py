"""R2A row schema invariants: exact feature key set, finite floats, boolean
typing, direction_class/resolution/label_available consistency."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.r2_dataset.protocol import R2_FEATURE_COLUMNS_V0_1
from research.r2_dataset.schema import R2DatasetRow, SchemaError, validate_feature_schema

_NOW = datetime(2023, 6, 1, tzinfo=UTC)


def _features(**overrides) -> dict:
    out = {}
    for name in R2_FEATURE_COLUMNS_V0_1:
        out[name] = False if name in ("breakout_high20", "breakdown_low20") else 0.5
    out.update(overrides)
    return out


def _row(**overrides) -> R2DatasetRow:
    kwargs = dict(
        row_id="vsignal-r2-row-v1:" + "a" * 64,
        analysis_open_time=_NOW,
        analysis_close_time=_NOW,
        symbol="BTCUSDT",
        timeframe="H1",
        segment="SEGMENT_A",
        features=_features(),
        label_available=True,
        direction_class="BUY",
        resolution="UPPER_GAP",
        label_expires_at=_NOW,
        audit={},
    )
    kwargs.update(overrides)
    return R2DatasetRow(**kwargs)


def test_valid_row_constructs():
    row = _row()
    assert row.direction_class == "BUY"


def test_missing_feature_key_raises():
    bad = _features()
    del bad["rsi14"]
    with pytest.raises(SchemaError):
        validate_feature_schema(bad)


def test_extra_feature_key_raises():
    bad = _features()
    bad["side"] = "BUY"
    with pytest.raises(SchemaError):
        validate_feature_schema(bad)


def test_non_finite_float_raises():
    bad = _features(rsi14=float("inf"))
    with pytest.raises(SchemaError):
        validate_feature_schema(bad)


def test_boolean_field_must_be_bool():
    bad = _features(breakout_high20=1)
    with pytest.raises(SchemaError):
        validate_feature_schema(bad)


def test_unknown_direction_class_raises():
    with pytest.raises(SchemaError):
        _row(direction_class="MAYBE")


def test_unknown_resolution_raises():
    with pytest.raises(SchemaError):
        _row(resolution="SOMETHING_ELSE")


def test_label_available_must_match_direction_class():
    with pytest.raises(SchemaError):
        _row(label_available=False, direction_class="BUY")
    with pytest.raises(SchemaError):
        _row(
            label_available=True, direction_class="UNAVAILABLE",
            resolution="UNAVAILABLE_TRUNCATED",
        )


def test_unavailable_row_constructs():
    row = _row(
        label_available=False, direction_class="UNAVAILABLE",
        resolution="UNAVAILABLE_TRUNCATED", label_expires_at=None,
    )
    assert row.direction_class == "UNAVAILABLE"


def test_to_canonical_dict_separates_identity_features_label_audit():
    row = _row()
    d = row.to_canonical_dict()
    assert set(d) == {"row_id", "identity", "features", "label", "audit"}
    assert set(d["features"]) == set(R2_FEATURE_COLUMNS_V0_1)
    assert "side" not in d["features"]
    assert "reference_entry" not in d["features"]
