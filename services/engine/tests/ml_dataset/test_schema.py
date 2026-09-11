from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.ml_dataset.protocol import MODEL_FEATURE_COLUMNS_V0_1
from research.ml_dataset.schema import (
    MLDatasetRow,
    SchemaError,
    build_dataset_schema_artifact,
    validate_feature_schema,
)

_GOOD_FEATURES = {name: (False if name in ("breakout_high20", "breakdown_low20") else (
    1 if name in ("raw_score", "technical_score", "signal_strength") else 0.1
)) for name in MODEL_FEATURE_COLUMNS_V0_1}


def _row(**overrides) -> MLDatasetRow:
    base = dict(
        row_id="vsignal-ml-row-v1:" + "a" * 64,
        analysis_open_time=datetime(2022, 6, 1, tzinfo=UTC),
        analysis_close_time=datetime(2022, 6, 1, 0, 59, 59, tzinfo=UTC),
        symbol="BTCUSDT",
        timeframe="H1",
        side="BUY",
        segment="SEGMENT_A",
        features=dict(_GOOD_FEATURES),
        label_available=True,
        label_tp1_success=1,
        tp1_outcome="WIN",
        audit={},
    )
    base.update(overrides)
    return MLDatasetRow(**base)


def test_valid_row_constructs():
    row = _row()
    assert row.features == _GOOD_FEATURES


def test_features_keys_equal_frozen_columns_exactly():
    validate_feature_schema(dict(_GOOD_FEATURES))
    bad = dict(_GOOD_FEATURES)
    del bad["rsi14"]
    with pytest.raises(SchemaError):
        validate_feature_schema(bad)
    bad2 = dict(_GOOD_FEATURES)
    bad2["extra_field"] = 1.0
    with pytest.raises(SchemaError):
        validate_feature_schema(bad2)


def test_nonfinite_feature_rejected():
    bad = dict(_GOOD_FEATURES)
    bad["rsi14"] = float("nan")
    with pytest.raises(SchemaError):
        validate_feature_schema(bad)
    bad["rsi14"] = float("inf")
    with pytest.raises(SchemaError):
        validate_feature_schema(bad)


def test_boolean_features_must_be_bool_not_int():
    bad = dict(_GOOD_FEATURES)
    bad["breakout_high20"] = 1  # int, not bool
    with pytest.raises(SchemaError):
        validate_feature_schema(bad)


def test_labeled_row_requires_binary_label():
    with pytest.raises(SchemaError):
        _row(label_available=True, label_tp1_success=None)
    with pytest.raises(SchemaError):
        _row(label_available=True, label_tp1_success=2)


def test_unavailable_row_must_have_no_label_value():
    with pytest.raises(SchemaError):
        _row(label_available=False, label_tp1_success=0)
    row = _row(label_available=False, label_tp1_success=None, tp1_outcome="INSUFFICIENT_DATA")
    assert row.label_tp1_success is None


def test_to_canonical_dict_separates_identity_features_label_audit():
    row = _row(audit={"tp1_gross_r": "2.0"})
    d = row.to_canonical_dict()
    assert set(d) == {"row_id", "identity", "features", "label", "audit"}
    assert set(d["identity"]) == {
        "analysis_open_time", "analysis_close_time", "symbol", "timeframe", "side", "segment",
    }
    assert set(d["features"]) == set(MODEL_FEATURE_COLUMNS_V0_1)
    assert set(d["label"]) == {
        "label_version", "label_available", "label_tp1_success", "tp1_outcome"
    }
    # no audit/future field ever inside features
    assert "tp1_gross_r" not in d["features"]
    assert "reference_entry" not in d["features"]
    assert "expires_at" not in d["features"]


def test_dataset_schema_artifact_lists_every_required_section():
    artifact = build_dataset_schema_artifact()
    for key in (
        "feature_schema_version", "label_version", "identity_fields", "feature_fields",
        "feature_types", "label_fields", "audit_fields", "prohibited_model_feature_fields",
        "versions",
    ):
        assert key in artifact
    assert artifact["feature_fields"] == list(MODEL_FEATURE_COLUMNS_V0_1)
