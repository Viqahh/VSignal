"""Thin, guarded R2A row loader for future use (e.g. a separately reviewed
R2B). Not used by R2A itself, which only builds and freezes the dataset —
no model is trained here. Restricts fold access to the frozen WF1/WF2
walk-forward fold specs only; the 2025 internal-test and 2026 external
holdout periods have no fold spec here at all because R2A never builds them.
"""

from __future__ import annotations

from pathlib import Path

from .protocol import WALK_FORWARD_FOLDS
from .schema import R2DatasetRow
from .serialize import read_rows

ALLOWED_FOLD_SPECS: tuple[str, ...] = tuple(
    f"{fold_id}_{part}" for fold_id, *_ in WALK_FORWARD_FOLDS for part in ("TRAIN", "VALIDATION")
)

_FOLD_WINDOWS = {
    f"{fold_id}_TRAIN": (train_start, train_end)
    for fold_id, train_start, train_end, _val_start, _val_end in WALK_FORWARD_FOLDS
} | {
    f"{fold_id}_VALIDATION": (val_start, val_end)
    for fold_id, _train_start, _train_end, val_start, val_end in WALK_FORWARD_FOLDS
}


class R2LoaderError(RuntimeError):
    """An unknown/forbidden fold spec was requested, or a row's label is
    ineligible for the requested fold."""


def load_labeled_rows(path: Path, fold_spec: str) -> list[R2DatasetRow]:
    """Load rows eligible for one frozen WF1/WF2 fold-part: inside the
    calendar window, label-available, and not purged (``label_expires_at``
    stays inside the window)."""
    if fold_spec not in ALLOWED_FOLD_SPECS:
        raise R2LoaderError(
            f"unknown/forbidden fold_spec {fold_spec!r}; allowed: {ALLOWED_FOLD_SPECS}"
        )
    window_start, window_end = _FOLD_WINDOWS[fold_spec]
    out: list[R2DatasetRow] = []
    for row in read_rows(path):
        if not (window_start <= row.analysis_open_time < window_end):
            continue
        if not row.label_available or row.label_expires_at is None:
            continue
        if row.label_expires_at >= window_end:
            continue  # purged at the fold boundary
        out.append(row)
    return out
