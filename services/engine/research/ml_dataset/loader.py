"""Simple deterministic local loader (§36). No pandas dependency.

``load_ml_rows`` yields the full row (identity/features/label/audit intact —
never flattened). Two functions may hand back a bare model-input shape, and
both do so by selecting *exactly* the frozen schema rather than "every column
except the label" — the explicit anti-leakage discipline §25 requires:

- ``load_labeled_feature_rows`` — numeric/boolean features only
  (``MODEL_FEATURE_COLUMNS_V0_1``), for callers that intentionally want the
  26-column matrix alone.
- ``load_labeled_model_rows`` — the **full frozen Phase 12 model-input
  contract**: the 26 numeric/boolean features *and* the 3 categorical
  context fields (``symbol``/``timeframe``/``side``) kept in a separate
  dict, so a caller cannot accidentally select only ``row.features`` and
  silently drop the categorical context. Categorical encoding itself is a
  Phase 12 concern, fit on TRAIN data only — this loader never encodes.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from .protocol import (
    CATEGORICAL_CONTEXT_FIELDS,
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
    conservative ``expires_at`` boundary rule).

    ``features`` is exactly the 26-column ``MODEL_FEATURE_COLUMNS_V0_1``
    matrix — it intentionally does **not** include the categorical context
    (``symbol``/``timeframe``/``side``). Use ``load_labeled_model_rows``
    when the caller needs the full frozen Phase 12 model-input contract.
    """
    window_start, window_end = _resolve_fold_window(fold_spec)
    for row in load_ml_rows(path, schema_manifest=schema_manifest):
        if _eligible(row, window_start, window_end) is True:
            yield dict(row.features), row.label_tp1_success, row


class ModelInputRow(NamedTuple):
    """The full frozen Phase 12 model-input contract for one eligible row."""

    numeric_features: dict
    categorical_context: dict
    label: int
    row: MLDatasetRow


def categorical_context_of(row: MLDatasetRow) -> dict:
    """Exactly ``{"symbol", "timeframe", "side"}`` — the causal categorical
    context known at prediction time. Never an audit/future field."""
    return {name: getattr(row, name) for name in CATEGORICAL_CONTEXT_FIELDS}


def load_labeled_model_rows(
    path: Path, fold_spec: FoldSpec, *, schema_manifest: dict | None = None
) -> Iterator[ModelInputRow]:
    """Yield the full frozen Phase 12 model-input contract for every row
    eligible inside ``fold_spec``: the 26 numeric/boolean causal features
    (``MODEL_FEATURE_COLUMNS_V0_1``) **and** the 3 categorical context
    fields (``symbol``/``timeframe``/``side``), kept in two separate dicts
    so a caller cannot accidentally select only the numeric features and
    silently drop the categorical context. No future/audit/label field is
    ever present in either component. Categorical encoding is a Phase 12
    concern, fit on TRAIN data only — never performed here.
    """
    window_start, window_end = _resolve_fold_window(fold_spec)
    for row in load_ml_rows(path, schema_manifest=schema_manifest):
        if _eligible(row, window_start, window_end) is True:
            yield ModelInputRow(
                numeric_features=dict(row.features),
                categorical_context=categorical_context_of(row),
                label=row.label_tp1_success,
                row=row,
            )
