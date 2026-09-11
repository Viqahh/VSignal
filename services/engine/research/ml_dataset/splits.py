"""Chronological, purged walk-forward splits (``ml-chronological-split-v0.1``).

No random split. A row is eligible inside a window only if its *maximum
theoretical label horizon* (``expires_at``, not the actual early TP/SL
``occurred_at``) stays inside that window — conservative purging at every
fold boundary. Purged rows are never deleted from the candidate dataset.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from .protocol import INTERNAL_FINAL, ML_SPLIT_VERSION, WALK_FORWARD_FOLDS
from .schema import MLDatasetRow


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _label_end_time(row: MLDatasetRow) -> datetime:
    """The maximum theoretical label horizon — ``expires_at`` from the audit
    record, parsed back to a datetime."""
    return datetime.fromisoformat(row.audit["expires_at"]).astimezone(UTC)


def _eligible(row: MLDatasetRow, window_start: datetime, window_end: datetime) -> bool | None:
    """Returns True (eligible), False (purged — in window but label crosses
    the boundary), or None (outside the window entirely / unlabeled)."""
    if not (window_start <= row.analysis_open_time < window_end):
        return None
    if not row.label_available:
        return None
    if _label_end_time(row) >= window_end:
        return False
    return True


def _class_counts(rows: Sequence[MLDatasetRow]) -> dict:
    pos = sum(1 for r in rows if r.label_tp1_success == 1)
    neg = sum(1 for r in rows if r.label_tp1_success == 0)
    return {"positive": pos, "negative": neg, "total": len(rows)}


def _breakdown_counts(rows: Sequence[MLDatasetRow], key) -> dict:
    out: dict[str, int] = {}
    for r in rows:
        out[key(r)] = out.get(key(r), 0) + 1
    return out


def _fold_stats(
    rows: Sequence[MLDatasetRow], window_start: datetime, window_end: datetime
) -> dict:
    eligible: list[MLDatasetRow] = []
    purged_count = 0
    for r in rows:
        status = _eligible(r, window_start, window_end)
        if status is True:
            eligible.append(r)
        elif status is False:
            purged_count += 1
    return {
        "eligible_rows": len(eligible),
        "purged_rows": purged_count,
        "class_counts": _class_counts(eligible),
        "counts_by_symbol": _breakdown_counts(eligible, lambda r: r.symbol),
        "counts_by_timeframe": _breakdown_counts(eligible, lambda r: r.timeframe),
        "counts_by_side": _breakdown_counts(eligible, lambda r: r.side),
    }


def build_split_manifest(rows: Sequence[MLDatasetRow]) -> dict:
    folds: list[dict] = []
    for fold_id, train_start, train_end, val_start, val_end in WALK_FORWARD_FOLDS:
        train_stats = _fold_stats(rows, train_start, train_end)
        val_stats = _fold_stats(rows, val_start, val_end)
        folds.append(
            {
                "fold_id": fold_id,
                "train_start": _iso(train_start),
                "train_end": _iso(train_end),
                "validation_start": _iso(val_start),
                "validation_end": _iso(val_end),
                "eligible_train_rows": train_stats["eligible_rows"],
                "eligible_validation_rows": val_stats["eligible_rows"],
                "purged_train_rows": train_stats["purged_rows"],
                "purged_validation_rows": val_stats["purged_rows"],
                "class_counts_train": train_stats["class_counts"],
                "class_counts_validation": val_stats["class_counts"],
                "train_counts_by_symbol": train_stats["counts_by_symbol"],
                "train_counts_by_timeframe": train_stats["counts_by_timeframe"],
                "train_counts_by_side": train_stats["counts_by_side"],
                "validation_counts_by_symbol": val_stats["counts_by_symbol"],
                "validation_counts_by_timeframe": val_stats["counts_by_timeframe"],
                "validation_counts_by_side": val_stats["counts_by_side"],
            }
        )

    refit_stats = _fold_stats(rows, INTERNAL_FINAL["refit_start"], INTERNAL_FINAL["refit_end"])
    test_stats = _fold_stats(rows, INTERNAL_FINAL["test_start"], INTERNAL_FINAL["test_end"])
    internal_final = {
        "fold_id": INTERNAL_FINAL["fold_id"],
        "refit_start": _iso(INTERNAL_FINAL["refit_start"]),
        "refit_end": _iso(INTERNAL_FINAL["refit_end"]),
        "test_start": _iso(INTERNAL_FINAL["test_start"]),
        "test_end": _iso(INTERNAL_FINAL["test_end"]),
        "refit_eligible_rows": refit_stats["eligible_rows"],
        "internal_test_eligible_rows": test_stats["eligible_rows"],
        "purged_refit_rows": refit_stats["purged_rows"],
        "purged_internal_test_rows": test_stats["purged_rows"],
        "class_counts_refit": refit_stats["class_counts"],
        "class_counts_internal_test": test_stats["class_counts"],
        "note": "Not the external untouched holdout — Phase 8/R1 already examined "
        "aggregate 2025 behavior. May be read only once Phase 12 model/threshold "
        "selection is frozen using only the walk-forward development folds.",
    }

    return {
        "split_version": ML_SPLIT_VERSION,
        "walk_forward_folds": folds,
        "internal_final": internal_final,
        "external_holdout": {
            "start": "2026-01-01T00:00:00+00:00",
            "end": "2026-09-01T00:00:00+00:00",
            "note": "Not part of Phase 11 artifacts; not acquired, read, inspected, hashed, "
            "summarized, or labeled.",
        },
    }
