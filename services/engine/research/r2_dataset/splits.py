"""Chronological, purged walk-forward splits (``r2-chronological-split-v0.1``).

No random split. A row is eligible inside a window only if its *theoretical*
label horizon (``label_expires_at``, not the actual first-touch
``occurred_at``) stays inside that window — conservative purging at every
fold boundary, identical discipline to Phase 11's own splits.py. Purged rows
are never deleted from the candidate dataset. No 2025 fold exists here — the
2025 internal-test period is reserved for a future, separately reviewed R2
protocol.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from .protocol import R2_SPLIT_VERSION, WALK_FORWARD_FOLDS
from .schema import R2DatasetRow


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _eligible(row: R2DatasetRow, window_start: datetime, window_end: datetime) -> bool | None:
    """Returns True (eligible), False (purged — in window but label crosses
    the boundary), or None (outside the window entirely / unavailable)."""
    if not (window_start <= row.analysis_open_time < window_end):
        return None
    if not row.label_available or row.label_expires_at is None:
        return None
    if row.label_expires_at >= window_end:
        return False
    return True


def _class_counts(rows: Sequence[R2DatasetRow]) -> dict:
    return {
        "BUY": sum(1 for r in rows if r.direction_class == "BUY"),
        "SELL": sum(1 for r in rows if r.direction_class == "SELL"),
        "NO_TRADE": sum(1 for r in rows if r.direction_class == "NO_TRADE"),
        "total": len(rows),
    }


def _breakdown_counts(rows: Sequence[R2DatasetRow], key) -> dict:
    out: dict[str, int] = {}
    for r in rows:
        out[key(r)] = out.get(key(r), 0) + 1
    return out


def _fold_stats(rows: Sequence[R2DatasetRow], window_start: datetime, window_end: datetime) -> dict:
    eligible: list[R2DatasetRow] = []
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
    }


def build_split_manifest(rows: Sequence[R2DatasetRow]) -> dict:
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
                "validation_counts_by_symbol": val_stats["counts_by_symbol"],
                "validation_counts_by_timeframe": val_stats["counts_by_timeframe"],
            }
        )

    return {
        "split_version": R2_SPLIT_VERSION,
        "walk_forward_folds": folds,
        "reserved_2025_internal_test": {
            "start": "2025-01-01T00:00:00+00:00",
            "end": "2026-01-01T00:00:00+00:00",
            "note": "Reserved for a future, separately reviewed R2 one-shot internal test. "
            "Not built or evaluated by R2A.",
        },
        "external_holdout": {
            "start": "2026-01-01T00:00:00+00:00",
            "end": "2026-09-01T00:00:00+00:00",
            "note": "Not part of R2A artifacts; not acquired, read, inspected, hashed, "
            "summarized, or labeled.",
        },
    }
