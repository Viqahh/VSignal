"""Chronological walk-forward splits (§20, §23)."""

from __future__ import annotations

from research.ml_dataset.protocol import WALK_FORWARD_FOLDS
from research.ml_dataset.splits import build_split_manifest


def test_split_manifest_has_required_fields_per_fold(ml_rows_btc):
    rows, *_ = ml_rows_btc
    sm = build_split_manifest(rows)
    assert sm["split_version"] == "ml-chronological-split-v0.1"
    assert [f[0] for f in WALK_FORWARD_FOLDS] == [f["fold_id"] for f in sm["walk_forward_folds"]]
    for fold in sm["walk_forward_folds"]:
        for key in (
            "fold_id", "train_start", "train_end", "validation_start", "validation_end",
            "eligible_train_rows", "eligible_validation_rows",
            "purged_train_rows", "purged_validation_rows",
            "class_counts_train", "class_counts_validation",
            "train_counts_by_symbol", "train_counts_by_timeframe", "train_counts_by_side",
        ):
            assert key in fold


def test_internal_final_plan_present(ml_rows_btc):
    rows, *_ = ml_rows_btc
    sm = build_split_manifest(rows)
    internal = sm["internal_final"]
    for key in (
        "refit_eligible_rows", "internal_test_eligible_rows",
        "purged_refit_rows", "purged_internal_test_rows",
        "class_counts_refit", "class_counts_internal_test",
    ):
        assert key in internal


def test_external_holdout_never_in_split_manifest(ml_rows_btc):
    rows, *_ = ml_rows_btc
    sm = build_split_manifest(rows)
    assert "external_holdout" in sm
    # the external holdout section carries no row counts — only a note
    assert "eligible_rows" not in sm["external_holdout"]


def test_fold_boundaries_are_half_open_and_chronological():
    for fold_id, train_start, train_end, val_start, val_end in WALK_FORWARD_FOLDS:
        assert train_start < train_end == val_start < val_end, fold_id


def test_split_manifest_is_deterministic(ml_rows_btc):
    rows, *_ = ml_rows_btc
    a = build_split_manifest(rows)
    b = build_split_manifest(list(reversed(rows)))
    assert a == b
