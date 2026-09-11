"""Simple deterministic local loader (§36). No pandas dependency.

``load_ml_rows`` yields the full row (identity/features/label/audit intact —
never flattened). ``load_labeled_feature_rows`` is the only function that may
hand back a bare ``(X, y)``-shaped pair, and it does so by selecting
*exactly* the frozen feature schema rather than "every column except the
label" — the explicit anti-leakage discipline §25 requires.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from .protocol import (
    INTERNAL_FINAL,
    ML_FEATURE_SCHEMA_VERSION,
    WALK_FORWARD_FOLDS,
    reject_holdout_timestamp,
)
from .schema import LABEL_VERSION, MLDatasetRow, validate_feature_schema
from .serialize import read_rows
from .splits import _eligible

FoldSpec = str | tuple[datetime, datetime]

_NAMED_WINDOWS: dict[str, tuple[datetime, datetime]] = {}
for _fold_id, _train_start, _train_end, _val_start, _val_end in WALK_FORWARD_FOLDS:
    _NAMED_WINDOWS[f"{_fold_id}_TRAIN"] = (_train_start, _train_end)
    _NAMED_WINDOWS[f"{_fold_id}_VALIDATION"] = (_val_start, _val_end)
_NAMED_WINDOWS["INTERNAL_REFIT"] = (INTERNAL_FINAL["refit_start"], INTERNAL_FINAL["refit_end"])
_NAMED_WINDOWS["INTERNAL_TEST"] = (INTERNAL_FINAL["test_start"], INTERNAL_FINAL["test_end"])


class LoaderError(RuntimeError):
    """A dataset file violates the frozen Phase 11 schema/version contract."""


def _resolve_fold_window(fold_spec: FoldSpec) -> tuple[datetime, datetime]:
    if isinstance(fold_spec, str):
        try:
            return _NAMED_WINDOWS[fold_spec]
        except KeyError as exc:
            raise LoaderError(
                f"unknown fold_spec {fold_spec!r}; known: {sorted(_NAMED_WINDOWS)}"
            ) from exc
    start, end = fold_spec
    if start >= end:
        raise LoaderError("fold window start must be strictly before end")
    return start, end


def load_ml_rows(
    path: Path, *, schema_manifest: dict | None = None
) -> Iterator[MLDatasetRow]:
    """Yield every row, chronologically ordered, schema-validated, with any
    holdout row rejected outright."""
    if schema_manifest is not None:
        if schema_manifest.get("feature_schema_version") != ML_FEATURE_SCHEMA_VERSION:
            raise LoaderError(
                f"schema_manifest feature_schema_version "
                f"{schema_manifest.get('feature_schema_version')!r} != "
                f"{ML_FEATURE_SCHEMA_VERSION!r}"
            )
        if schema_manifest.get("label_version") != LABEL_VERSION:
            raise LoaderError(
                f"schema_manifest label_version {schema_manifest.get('label_version')!r} != "
                f"{LABEL_VERSION!r}"
            )

    rows = read_rows(path)
    rows.sort(key=lambda r: (r.analysis_open_time, r.symbol, r.timeframe, r.side))
    for row in rows:
        reject_holdout_timestamp(row.analysis_open_time)
        validate_feature_schema(row.features)
        yield row


def load_labeled_feature_rows(
    path: Path, fold_spec: FoldSpec, *, schema_manifest: dict | None = None
) -> Iterator[tuple[dict, int, MLDatasetRow]]:
    """Yield ``(features, label, row)`` for every row eligible inside
    ``fold_spec`` (chronologically in-window, labeled, and not purged by the
    conservative ``expires_at`` boundary rule)."""
    window_start, window_end = _resolve_fold_window(fold_spec)
    for row in load_ml_rows(path, schema_manifest=schema_manifest):
        if _eligible(row, window_start, window_end) is True:
            yield dict(row.features), row.label_tp1_success, row
