"""Phase 12A development-data loading — a thin, guarded wrapper around the
accepted Phase 11 loader. Never rebuilds or modifies the Phase 11 dataset.
"""

from __future__ import annotations

from pathlib import Path

from research.ml_dataset.loader import ModelInputRow, load_labeled_model_rows
from research.ml_dataset.protocol import EXPECTED_CANDIDATE_ROWS
from research.ml_dataset.serialize import dataset_version, read_rows

from .protocol import (
    EXPECTED_FOLD_COUNTS,
    reject_non_development_fold_spec,
    reject_non_development_timestamp,
)


class DatasetVerificationError(RuntimeError):
    """The local Phase 11 dataset does not match the accepted, frozen hash."""


def verify_dataset_hash(
    path: Path, *, expected_dataset_version: str, strict: bool = True
) -> tuple[str, int]:
    """Re-verify the local raw Phase 11 rows file's content hash against the
    frozen, accepted dataset identity before reusing it for anything.
    Returns ``(dataset_version, row_count)``. ``strict=False`` (tests only)
    skips the official-universe row-count check, still requiring the
    dataset_version to match whatever was passed in."""
    rows = read_rows(path)
    if strict and len(rows) != EXPECTED_CANDIDATE_ROWS:
        raise DatasetVerificationError(
            f"{path}: {len(rows)} rows != frozen candidate universe "
            f"{EXPECTED_CANDIDATE_ROWS}"
        )
    actual = dataset_version(rows)
    if actual != expected_dataset_version:
        raise DatasetVerificationError(
            f"{path}: dataset_version {actual!r} != frozen "
            f"{expected_dataset_version!r}"
        )
    return actual, len(rows)


def load_development_rows(
    path: Path, fold_spec: str, *, strict: bool = True
) -> list[ModelInputRow]:
    """Load one of the four allowed WF1/WF2 fold memberships only.

    Raises ``DevAccessError`` for any other fold_spec (incl. any attempt to
    pass ``INTERNAL_REFIT``/``INTERNAL_TEST``) and for any row whose
    ``analysis_open_time`` reaches the 2025 development boundary — in
    addition to, never instead of, the Phase 11 loader's own 2026 holdout
    guard, which ``load_labeled_model_rows`` already enforces.
    """
    reject_non_development_fold_spec(fold_spec)
    rows: list[ModelInputRow] = []
    for model_row in load_labeled_model_rows(path, fold_spec):
        reject_non_development_timestamp(model_row.row.analysis_open_time)
        rows.append(model_row)
    if strict:
        expected = EXPECTED_FOLD_COUNTS[fold_spec]
        if len(rows) != expected:
            raise DatasetVerificationError(
                f"{fold_spec}: {len(rows)} eligible rows != frozen expected {expected}"
            )
    return rows
