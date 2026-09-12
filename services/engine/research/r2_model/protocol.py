"""Frozen R2B protocol — ``r2-multiclass-model-v0.1``.

Every version string, class order, feature contract, hyperparameter grid,
retention-policy grid, and development boundary here is fixed **before**
any model is trained. R2B trains a model over the already accepted, frozen
R2A dataset — it never modifies R2A's protocol, schema, label, or split
versions.
"""

from __future__ import annotations

from types import MappingProxyType

from research.r2_dataset.protocol import (
    CATEGORICAL_CONTEXT_FIELDS,  # noqa: F401 (re-export)
    HOLDOUT_START,
    R2_DATASET_PREFIX,
    R2_FEATURE_COLUMNS_V0_1,
    HoldoutAccessError,
    R2BoundaryError,
    reject_holdout_timestamp,
    reject_non_development_timestamp,
)
from research.r2_dataset.protocol import (
    DEVELOPMENT_END as R2B_DEVELOPMENT_END,
)
from research.r2_dataset.protocol import (
    DEVELOPMENT_START as R2B_DEVELOPMENT_START,
)
from research.r2_dataset.protocol import (
    R2_DATASET_PROTOCOL_VERSION as ACCEPTED_R2_DATASET_PROTOCOL_VERSION,
)
from research.r2_dataset.protocol import (
    R2_FEATURE_SCHEMA_VERSION as ACCEPTED_R2_FEATURE_SCHEMA_VERSION,
)
from research.r2_dataset.protocol import (
    R2_LABEL_VERSION as ACCEPTED_R2_LABEL_VERSION,
)
from research.r2_dataset.protocol import (
    R2_SPLIT_VERSION as ACCEPTED_R2_SPLIT_VERSION,
)

R2_MODEL_PROTOCOL_VERSION = "r2-multiclass-model-v0.1"
R2_PREPROCESS_VERSION = "r2-multiclass-preprocess-v0.1"
R2_ACTION_POLICY_VERSION = "r2-directional-margin-policy-v0.1"
SEED = 1729

#: the accepted, frozen R2A dataset this R2B development run reuses verbatim.
ACCEPTED_R2_DATASET_VERSION = (
    f"{R2_DATASET_PREFIX}:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c"
)

# --------------------------------------------------------------------------- #
# Frozen class contract (§7) — UNAVAILABLE is never a training class.
# --------------------------------------------------------------------------- #
R2_CLASS_ORDER: tuple[str, ...] = ("BUY", "SELL", "NO_TRADE")
CLASS_TO_INT: MappingProxyType = MappingProxyType({"BUY": 0, "SELL": 1, "NO_TRADE": 2})
INT_TO_CLASS: MappingProxyType = MappingProxyType({v: k for k, v in CLASS_TO_INT.items()})
DIRECTIONAL_CLASSES: tuple[str, ...] = ("BUY", "SELL")

# --------------------------------------------------------------------------- #
# Frozen model input (§8) — identical to the accepted R2A feature contract.
# --------------------------------------------------------------------------- #
MODEL_FEATURE_COLUMNS: tuple[str, ...] = R2_FEATURE_COLUMNS_V0_1
CATEGORICAL_FIELDS: tuple[str, ...] = tuple(CATEGORICAL_CONTEXT_FIELDS)

#: canonical categorical orders (§10) — alphabetical, frozen before any fit.
CANONICAL_CATEGORIES: MappingProxyType = MappingProxyType(
    {
        "symbol": ("BNBUSDT", "BTCUSDT", "ETHUSDT", "SOLUSDT"),
        "timeframe": ("H1", "H4", "M15"),
    }
)

PROHIBITED_MODEL_FEATURE_FIELDS: frozenset[str] = frozenset(
    {
        "side", "raw_score", "technical_score", "signal_strength",
        "reference_entry", "atr14", "barrier_distance", "upper_barrier",
        "lower_barrier", "occurred_at", "label_expires_at", "direction_class",
        "resolution",
    }
)
assert not (set(MODEL_FEATURE_COLUMNS) & PROHIBITED_MODEL_FEATURE_FIELDS)

# --------------------------------------------------------------------------- #
# Accepted R2A walk-forward development fold identity (§5) — frozen counts,
# reused for a real-run reconciliation check only, never recomputed.
# --------------------------------------------------------------------------- #
EXPECTED_FOLD_COUNTS: MappingProxyType = MappingProxyType(
    {
        "WF1_TRAIN": 181128, "WF1_VALIDATION": 180933,
        "WF2_TRAIN": 362277, "WF2_VALIDATION": 183444,
    }
)
DEVELOPMENT_FOLD_IDS: tuple[str, ...] = ("WF1", "WF2")

# --------------------------------------------------------------------------- #
# Exact dependency versions required for the real R2B experiment (§11).
# --------------------------------------------------------------------------- #
REQUIRED_DEPENDENCY_VERSIONS: MappingProxyType = MappingProxyType(
    {"numpy": "2.5.3", "scikit_learn": "1.9.1", "xgboost": "3.4.1"}
)


class DependencyVersionError(RuntimeError):
    """Installed ML dependency versions do not match the pinned R2B
    experiment versions. Stop rather than silently run a different
    scientific experiment."""


def verify_dependency_versions() -> dict:
    import numpy
    import sklearn
    import xgboost

    actual = {
        "numpy": numpy.__version__,
        "scikit_learn": sklearn.__version__,
        "xgboost": xgboost.__version__,
    }
    mismatched = {
        k: (actual[k], v) for k, v in REQUIRED_DEPENDENCY_VERSIONS.items() if actual[k] != v
    }
    if mismatched:
        raise DependencyVersionError(
            f"installed ML dependency versions do not match the pinned R2B experiment "
            f"versions: {mismatched}"
        )
    return actual


# --------------------------------------------------------------------------- #
# Frozen Logistic Regression grid (§12)
# --------------------------------------------------------------------------- #
LR_FIXED_PARAMS: MappingProxyType = MappingProxyType(
    {"solver": "lbfgs", "max_iter": 3000, "class_weight": None}
)
LR_GRID: MappingProxyType = MappingProxyType(
    {
        "R2_LR_C_0_1": MappingProxyType({"C": 0.1}),
        "R2_LR_C_1": MappingProxyType({"C": 1.0}),
        "R2_LR_C_10": MappingProxyType({"C": 10.0}),
    }
)

# --------------------------------------------------------------------------- #
# Frozen XGBoost multiclass grid (§13)
# --------------------------------------------------------------------------- #
XGB_FIXED_PARAMS: MappingProxyType = MappingProxyType(
    {
        "objective": "multi:softprob",
        "num_class": 3,
        "eval_metric": "mlogloss",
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
        "R2_XGB_D3_LR005": MappingProxyType({"max_depth": 3, "learning_rate": 0.05}),
        "R2_XGB_D3_LR010": MappingProxyType({"max_depth": 3, "learning_rate": 0.10}),
        "R2_XGB_D5_LR005": MappingProxyType({"max_depth": 5, "learning_rate": 0.05}),
        "R2_XGB_D5_LR010": MappingProxyType({"max_depth": 5, "learning_rate": 0.10}),
    }
)

# --------------------------------------------------------------------------- #
# Frozen directional-margin retention policy grid (§17-18)
# --------------------------------------------------------------------------- #
RETENTION_POLICIES: MappingProxyType = MappingProxyType(
    {"TOP_05": 0.05, "TOP_10": 0.10, "TOP_20": 0.20, "TOP_30": 0.30}
)
MIN_SELECTED_PER_VALIDATION_FOLD = 1000
POLICY_INELIGIBLE_LOW_SAMPLE = "POLICY_INELIGIBLE_LOW_SAMPLE"

# --------------------------------------------------------------------------- #
# Concentration diagnostic thresholds (§34) — warnings only, never fail the
# gate and never change the frozen policy.
# --------------------------------------------------------------------------- #
CONCENTRATION_WARN_SYMBOL = 0.70
CONCENTRATION_WARN_TIMEFRAME = 0.85
CONCENTRATION_WARN_SIDE = 0.70

__all__ = [
    "ACCEPTED_R2_DATASET_PROTOCOL_VERSION",
    "ACCEPTED_R2_DATASET_VERSION",
    "ACCEPTED_R2_FEATURE_SCHEMA_VERSION",
    "ACCEPTED_R2_LABEL_VERSION",
    "ACCEPTED_R2_SPLIT_VERSION",
    "CANONICAL_CATEGORIES",
    "CATEGORICAL_FIELDS",
    "CLASS_TO_INT",
    "CONCENTRATION_WARN_SIDE",
    "CONCENTRATION_WARN_SYMBOL",
    "CONCENTRATION_WARN_TIMEFRAME",
    "DEVELOPMENT_FOLD_IDS",
    "DIRECTIONAL_CLASSES",
    "DependencyVersionError",
    "EXPECTED_FOLD_COUNTS",
    "HOLDOUT_START",
    "HoldoutAccessError",
    "INT_TO_CLASS",
    "LR_FIXED_PARAMS",
    "LR_GRID",
    "MIN_SELECTED_PER_VALIDATION_FOLD",
    "MODEL_FEATURE_COLUMNS",
    "POLICY_INELIGIBLE_LOW_SAMPLE",
    "PROHIBITED_MODEL_FEATURE_FIELDS",
    "R2BoundaryError",
    "R2B_DEVELOPMENT_END",
    "R2B_DEVELOPMENT_START",
    "R2_ACTION_POLICY_VERSION",
    "R2_CLASS_ORDER",
    "R2_MODEL_PROTOCOL_VERSION",
    "R2_PREPROCESS_VERSION",
    "REQUIRED_DEPENDENCY_VERSIONS",
    "RETENTION_POLICIES",
    "SEED",
    "XGB_FIXED_PARAMS",
    "XGB_GRID",
    "reject_holdout_timestamp",
    "reject_non_development_timestamp",
    "verify_dependency_versions",
]
