"""§39 strict-inequality boundary tests. Equality at a boundary must never
silently use ``<=``."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from research.r2_dataset.protocol import (
    DEVELOPMENT_END,
    DEVELOPMENT_START,
    HOLDOUT_START,
    R2BoundaryError,
    reject_non_development_timestamp,
)
from research.r2_dataset.splits import build_split_manifest

from .test_splits import _row


def test_development_start_is_inclusive():
    reject_non_development_timestamp(DEVELOPMENT_START)  # does not raise


def test_development_end_is_exclusive():
    with pytest.raises(R2BoundaryError):
        reject_non_development_timestamp(DEVELOPMENT_END)


def test_just_before_development_end_is_accepted():
    reject_non_development_timestamp(DEVELOPMENT_END - timedelta(microseconds=1))


def test_just_before_development_start_is_rejected():
    reject_non_development_timestamp(DEVELOPMENT_START)
    with pytest.raises(R2BoundaryError):
        reject_non_development_timestamp(DEVELOPMENT_START - timedelta(seconds=1))


def test_holdout_start_boundary_is_reserved():
    # DEVELOPMENT_END (2025-01-01) is strictly before HOLDOUT_START (2026-01-01)
    assert DEVELOPMENT_END < HOLDOUT_START


def test_label_expires_at_exactly_at_fold_end_is_purged_not_eligible():
    # label_expires_at == window_end must be purged (>=), never eligible
    rows = [_row(
        open_time=datetime(2022, 6, 1, tzinfo=UTC),
        expires_at=datetime(2023, 1, 1, tzinfo=UTC),  # exactly WF1 train_end
    )]
    manifest = build_split_manifest(rows)
    wf1 = next(f for f in manifest["walk_forward_folds"] if f["fold_id"] == "WF1")
    assert wf1["eligible_train_rows"] == 0
    assert wf1["purged_train_rows"] == 1


def test_label_expires_at_one_microsecond_before_fold_end_is_eligible():
    rows = [_row(
        open_time=datetime(2022, 6, 1, tzinfo=UTC),
        expires_at=datetime(2022, 12, 31, 23, 59, 59, tzinfo=UTC),
    )]
    manifest = build_split_manifest(rows)
    wf1 = next(f for f in manifest["walk_forward_folds"] if f["fold_id"] == "WF1")
    assert wf1["eligible_train_rows"] == 1
    assert wf1["purged_train_rows"] == 0


def test_analysis_open_time_exactly_at_window_end_is_excluded():
    rows = [_row(
        open_time=datetime(2023, 1, 1, tzinfo=UTC),  # exactly WF1 train_end -> not in train
        expires_at=datetime(2023, 1, 2, tzinfo=UTC),
    )]
    manifest = build_split_manifest(rows)
    wf1 = next(f for f in manifest["walk_forward_folds"] if f["fold_id"] == "WF1")
    assert wf1["eligible_train_rows"] == 0
    # it falls into WF1 validation instead, since validation_start == 2023-01-01
    assert wf1["eligible_validation_rows"] == 1
