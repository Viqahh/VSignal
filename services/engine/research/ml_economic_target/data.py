"""Phase 12R development-data loading and target extraction.

Reuses Phase 11/12A's loader and guards unchanged (never re-implemented):
``research.ml_model.data.load_development_rows`` already restricts to the
four allowed WF1/WF2 fold memberships, enforces Phase 11's 2026 holdout
guard, and — critically for target availability (§7) — only ever returns
rows with ``label_available`` (i.e. accepted TP1 outcome != INSUFFICIENT_DATA),
which is exactly the Phase 12R target-availability rule too.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import numpy as np

from research.ml_dataset.loader import ModelInputRow
from research.ml_model.data import (
    DatasetVerificationError,  # noqa: F401 (re-export)
    verify_dataset_hash,  # noqa: F401 (re-export)
)
from research.ml_model.data import load_development_rows as _load_development_rows

from .protocol import reject_non_development_timestamp


class TargetUnavailableError(RuntimeError):
    """A row has no accepted TP1 outcome to derive a target from — never
    synthesized or imputed."""


def load_development_rows(
    path: Path, fold_spec: str, *, strict: bool = True
) -> list[ModelInputRow]:
    """Identical fold-membership/guard semantics to Phase 12A — re-exported
    under the Phase 12R package so this research step has its own frozen
    entry point without duplicating the loader."""
    return _load_development_rows(path, fold_spec, strict=strict)


def extract_target(row: ModelInputRow) -> Decimal:
    """``y_base_net_r = Decimal(row.audit["tp1_net_r_base"])`` — taken
    verbatim, never recomputed, never a second cost formula. Raises if the
    row somehow has no accepted TP1 outcome (should be structurally
    impossible given ``load_development_rows``'s own filtering) or reaches
    the 2025 development boundary."""
    reject_non_development_timestamp(row.row.analysis_open_time)
    if not row.row.label_available:
        raise TargetUnavailableError(
            f"{row.row.row_id}: no accepted TP1 outcome (INSUFFICIENT_DATA) — "
            "a target-unavailable row must never reach the Phase 12R target layer"
        )
    raw = row.row.audit.get("tp1_net_r_base")
    if raw is None:
        raise TargetUnavailableError(f"{row.row.row_id}: audit missing tp1_net_r_base")
    return Decimal(raw)


def targets_decimal(rows: list[ModelInputRow]) -> list[Decimal]:
    return [extract_target(r) for r in rows]


def targets_float64(rows: list[ModelInputRow]) -> np.ndarray:
    """Decimal -> finite float64 boundary, for model-library input only.
    Economic evaluation must keep using the original Decimal audit values —
    this array is never fed back into any economics computation."""
    values = np.array([float(d) for d in targets_decimal(rows)], dtype=np.float64)
    if not np.all(np.isfinite(values)):
        raise TargetUnavailableError("a non-finite BASE net R target was produced")
    return values


def old_label_array(rows: list[ModelInputRow]) -> np.ndarray:
    """The Phase 12A binary TP1-success label, for the audit-only
    target-alignment diagnosis (§28) — never a Phase 12R training target."""
    for r in rows:
        reject_non_development_timestamp(r.row.analysis_open_time)
    return np.array([r.label for r in rows], dtype=np.int64)
