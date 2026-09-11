from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.ml_dataset import protocol as P


def test_frozen_version_identities():
    assert P.DATASET_PROTOCOL_VERSION == "ml-dataset-v0.1"
    assert P.ML_DATASET_VERSION_PREFIX == "vsignal-ml-dataset-v1"
    assert P.ML_FEATURE_SCHEMA_VERSION == "ml-features-v0.1"
    assert P.LABEL_VERSION == "tp1-barrier-success-v0.1"
    assert P.ML_SPLIT_VERSION == "ml-chronological-split-v0.1"
    assert P.ROW_ID_PREFIX == "vsignal-ml-row-v1"


def test_expected_universe_counts_reconcile():
    assert P.EXPECTED_CANDIDATE_ROWS == 186158
    assert P.EXPECTED_TP1_LABELED_ROWS == 186075
    assert P.EXPECTED_TP1_UNAVAILABLE_ROWS == 83
    total = P.EXPECTED_TP1_LABELED_ROWS + P.EXPECTED_TP1_UNAVAILABLE_ROWS
    assert total == P.EXPECTED_CANDIDATE_ROWS


def test_model_feature_columns_are_frozen_and_exclude_absolute_price_fields():
    for forbidden in ("ema20", "ema50", "ema100", "atr14", "structure_high20", "structure_low20"):
        assert forbidden not in P.MODEL_FEATURE_COLUMNS_V0_1
    assert len(P.MODEL_FEATURE_COLUMNS_V0_1) == len(set(P.MODEL_FEATURE_COLUMNS_V0_1))
    assert "raw_score" in P.MODEL_FEATURE_COLUMNS_V0_1
    assert "technical_score" in P.MODEL_FEATURE_COLUMNS_V0_1
    assert "signal_strength" in P.MODEL_FEATURE_COLUMNS_V0_1


def test_no_overlap_between_features_and_prohibited_fields():
    assert not (set(P.MODEL_FEATURE_COLUMNS_V0_1) & P.PROHIBITED_MODEL_FEATURE_FIELDS)


def test_prohibited_fields_cover_future_entry_risk_outcome():
    for name in (
        "reference_entry", "stop", "tp1", "tp2", "tp3", "risk_distance", "risk_distance_bps",
        "expires_at", "outcome", "resolution", "gross_r", "net_r", "label_tp1_success",
    ):
        assert name in P.PROHIBITED_MODEL_FEATURE_FIELDS


def test_holdout_guard_raises_on_or_after_start():
    assert P.HOLDOUT_START == datetime(2026, 1, 1, tzinfo=UTC)
    assert P.HOLDOUT_END == datetime(2026, 9, 1, tzinfo=UTC)
    with pytest.raises(P.HoldoutAccessError):
        P.reject_holdout_timestamp(datetime(2026, 1, 1, tzinfo=UTC))
    P.reject_holdout_timestamp(datetime(2025, 12, 31, 23, 59, 59, tzinfo=UTC))  # no raise


def test_walk_forward_folds_are_chronological_and_non_overlapping():
    fold_id, tr_start, tr_end, val_start, val_end = P.WALK_FORWARD_FOLDS[0]
    assert fold_id == "WF1"
    assert tr_start < tr_end == val_start < val_end
    fold_id2, tr_start2, tr_end2, val_start2, val_end2 = P.WALK_FORWARD_FOLDS[1]
    assert fold_id2 == "WF2"
    assert val_end == tr_end2
    assert val_end2 == P.INTERNAL_FINAL["test_start"]


def test_internal_final_ends_exactly_where_holdout_starts():
    assert P.INTERNAL_FINAL["test_end"] == P.HOLDOUT_START
