"""Frozen Phase 12A model-development protocol — ``ml-model-development-v0.1``.

Every hyperparameter grid, threshold grid, canonical category, and ranking
rule here is fixed **before** any model result is seen. Phase 12A trains and
selects on the two walk-forward development folds (WF1, WF2) only; the 2025
``INTERNAL_TEST`` and the external 2026 holdout are never read.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import MappingProxyType

from research.ml_dataset.protocol import (
    HOLDOUT_START as EXTERNAL_HOLDOUT_START,
)
from research.ml_dataset.protocol import (
    WALK_FORWARD_FOLDS,
)

ML_MODEL_PROTOCOL_VERSION = "ml-model-development-v0.1"
#: the frozen, accepted Phase 11 dataset identity — Phase 12A never rebuilds it.
EXPECTED_DATASET_VERSION = (
    "vsignal-ml-dataset-v1:"
    "2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78"
)
PREPROCESS_VERSION = "ml-preprocess-v0.1"
THRESHOLD_POLICY_VERSION = "ml-filter-threshold-v0.1"
SEED = 1729

#: development data end (exclusive) — the boundary that separates WF1/WF2
#: development from the 2025 INTERNAL_TEST Phase 12A must never read.
PHASE12A_DEV_END = datetime(2025, 1, 1, tzinfo=UTC)
assert PHASE12A_DEV_END == WALK_FORWARD_FOLDS[1][4]  # == WF2 validation_end

#: the exact fold memberships Phase 12A may use — never INTERNAL_REFIT/TEST.
ALLOWED_FOLD_SPECS: tuple[str, ...] = (
    "WF1_TRAIN",
    "WF1_VALIDATION",
    "WF2_TRAIN",
    "WF2_VALIDATION",
)
DEVELOPMENT_FOLD_IDS: tuple[str, ...] = ("WF1", "WF2")

#: Frozen expected eligible counts (§5) — a discrepancy means the Phase 11
#: dataset or split membership drifted and Phase 12A must not proceed.
EXPECTED_FOLD_COUNTS: MappingProxyType = MappingProxyType(
    {
        "WF1_TRAIN": 49652,
        "WF1_VALIDATION": 47318,
        "WF2_TRAIN": 97045,
        "WF2_VALIDATION": 45566,
    }
)


class DevAccessError(RuntimeError):
    """Raised when Phase 12A model-development code is given a row/fold
    reaching into the 2025 INTERNAL_TEST or the 2026 external holdout."""


def reject_non_development_timestamp(dt: datetime) -> None:
    """Refuse any row timestamped on/after the Phase 12A development
    boundary (2025-01-01T00:00:00Z) — in addition to, never instead of,
    Phase 11's own 2026 holdout guard."""
    if dt >= PHASE12A_DEV_END:
        raise DevAccessError(
            f"Phase 12A refuses timestamp {dt.isoformat()} at/after the "
            f"development boundary {PHASE12A_DEV_END.isoformat()} "
            "(2025 INTERNAL_TEST is locked/unconsumed in Phase 12A)"
        )


def reject_non_development_fold_spec(fold_spec: object) -> None:
    if fold_spec not in ALLOWED_FOLD_SPECS:
        raise DevAccessError(
            f"Phase 12A model-development code may only use "
            f"{ALLOWED_FOLD_SPECS}; refused fold_spec {fold_spec!r} "
            "(no INTERNAL_REFIT / INTERNAL_TEST loader call in Phase 12A)"
        )


# --------------------------------------------------------------------------- #
# Phase 12A model-input contract (§10) — 26 numeric/boolean + 3 categorical
# --------------------------------------------------------------------------- #
#: frozen canonical categories (§11) — alphabetical, deterministic column order.
CANONICAL_CATEGORIES: MappingProxyType = MappingProxyType(
    {
        "symbol": ("BNBUSDT", "BTCUSDT", "ETHUSDT", "SOLUSDT"),
        "timeframe": ("H1", "H4", "M15"),
        "side": ("BUY", "SELL"),
    }
)


class UnknownCategoryError(RuntimeError):
    """A categorical context value is outside the frozen canonical set — an
    official Phase 12A data error, never silently learned."""


# --------------------------------------------------------------------------- #
# Frozen Logistic Regression candidate grid (§13)
# --------------------------------------------------------------------------- #
LR_FIXED_PARAMS: MappingProxyType = MappingProxyType(
    {"solver": "lbfgs", "penalty": "l2", "max_iter": 3000, "class_weight": None,
     "random_state": SEED}
)
LR_GRID: MappingProxyType = MappingProxyType(
    {
        "LR_C_0_1": MappingProxyType({"C": 0.1}),
        "LR_C_1": MappingProxyType({"C": 1.0}),
        "LR_C_10": MappingProxyType({"C": 10.0}),
    }
)

# --------------------------------------------------------------------------- #
# Frozen XGBoost candidate grid (§14)
# --------------------------------------------------------------------------- #
XGB_FIXED_PARAMS: MappingProxyType = MappingProxyType(
    {
        "objective": "binary:logistic",
        "eval_metric": "logloss",
        "n_estimators": 300,
        "min_child_weight": 5,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "reg_lambda": 1.0,
        "reg_alpha": 0.0,
        "random_state": SEED,
        "n_jobs": 1,
        "tree_method": "hist",
    }
)
XGB_GRID: MappingProxyType = MappingProxyType(
    {
        "XGB_D3_LR005": MappingProxyType({"max_depth": 3, "learning_rate": 0.05}),
        "XGB_D3_LR010": MappingProxyType({"max_depth": 3, "learning_rate": 0.10}),
        "XGB_D5_LR005": MappingProxyType({"max_depth": 5, "learning_rate": 0.05}),
        "XGB_D5_LR010": MappingProxyType({"max_depth": 5, "learning_rate": 0.10}),
    }
)

# --------------------------------------------------------------------------- #
# Frozen probability-threshold grid (§18) and minimum-sample rule (§19)
# --------------------------------------------------------------------------- #
THRESHOLD_GRID: tuple[float, ...] = (0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.25, 0.30)
MIN_SELECTED_PER_VALIDATION_FOLD = 1000
THRESHOLD_INELIGIBLE_LOW_SAMPLE = "THRESHOLD_INELIGIBLE_LOW_SAMPLE"

# --------------------------------------------------------------------------- #
# Concentration warning thresholds (§36) — warnings only, never auto-fail.
# --------------------------------------------------------------------------- #
CONCENTRATION_WARN_SYMBOL = 0.70
CONCENTRATION_WARN_TIMEFRAME = 0.85
CONCENTRATION_WARN_SIDE = 0.70

__all__ = [
    "ALLOWED_FOLD_SPECS",
    "CANONICAL_CATEGORIES",
    "CONCENTRATION_WARN_SIDE",
    "CONCENTRATION_WARN_SYMBOL",
    "CONCENTRATION_WARN_TIMEFRAME",
    "DEVELOPMENT_FOLD_IDS",
    "DevAccessError",
    "EXPECTED_DATASET_VERSION",
    "EXPECTED_FOLD_COUNTS",
    "EXTERNAL_HOLDOUT_START",
    "LR_FIXED_PARAMS",
    "LR_GRID",
    "MIN_SELECTED_PER_VALIDATION_FOLD",
    "ML_MODEL_PROTOCOL_VERSION",
    "PHASE12A_DEV_END",
    "PREPROCESS_VERSION",
    "SEED",
    "THRESHOLD_GRID",
    "THRESHOLD_INELIGIBLE_LOW_SAMPLE",
    "THRESHOLD_POLICY_VERSION",
    "UnknownCategoryError",
    "XGB_FIXED_PARAMS",
    "XGB_GRID",
    "reject_non_development_fold_spec",
    "reject_non_development_timestamp",
]
