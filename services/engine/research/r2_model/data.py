"""R2B accepted-dataset verification and guarded fold loading.

Reuses the accepted R2A loader (`research.r2_dataset.loader.load_labeled_rows`)
unchanged — it already restricts to the frozen WF1/WF2 fold-part specs,
excludes `UNAVAILABLE` rows (`label_available` only), and purges rows whose
theoretical `label_expires_at` crosses the fold boundary. This module adds
only: (1) verification of the exact accepted R2A dataset identity before
any row is used, and (2) a defensive per-row 2025-boundary re-check.
"""

from __future__ import annotations

from pathlib import Path

from research.r2_dataset.loader import ALLOWED_FOLD_SPECS, load_labeled_rows
from research.r2_dataset.schema import R2DatasetRow
from research.r2_dataset.serialize import dataset_version, read_rows

from .protocol import (
    ACCEPTED_R2_DATASET_VERSION,
    EXPECTED_FOLD_COUNTS,
    reject_non_development_timestamp,
)


class DatasetVerificationError(RuntimeError):
    """The local R2A raw rows file does not match the accepted, frozen
    dataset identity, or a fold's row count disagrees with the accepted
    split manifest."""


def verify_accepted_dataset(path: Path, *, strict: bool = True) -> tuple[str, int]:
    """Re-verify the local raw R2A rows file's content hash against the
    accepted, frozen dataset identity before reusing it for anything.
    Returns ``(dataset_version, row_count)``."""
    rows = read_rows(path)
    actual = dataset_version(rows)
    if strict and actual != ACCEPTED_R2_DATASET_VERSION:
        raise DatasetVerificationError(
            f"{path}: dataset_version {actual!r} != accepted {ACCEPTED_R2_DATASET_VERSION!r}"
        )
    return actual, len(rows)


def load_development_fold(
    path: Path, fold_spec: str, *, strict: bool = True
) -> list[R2DatasetRow]:
    """Load one of the four accepted WF1/WF2 fold-part specs only, with a
    defensive per-row 2025-boundary re-check (in addition to, never instead
    of, R2A's own loader guard)."""
    if fold_spec not in ALLOWED_FOLD_SPECS:
        raise DatasetVerificationError(f"unknown/forbidden fold_spec {fold_spec!r}")
    rows = load_labeled_rows(path, fold_spec)
    for row in rows:
        reject_non_development_timestamp(row.analysis_open_time)
    if strict:
        expected = EXPECTED_FOLD_COUNTS[fold_spec]
        if len(rows) != expected:
            raise DatasetVerificationError(
                f"{fold_spec}: {len(rows)} eligible rows != accepted expected {expected}"
            )
    return rows
