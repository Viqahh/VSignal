"""Frozen Phase 12R protocol — ``ml-economic-target-v0.1``.

A separately-versioned target/objective redesign: train directly on realized
TP1 BASE net R instead of the Phase 12A binary TP1-success label. Reuses
Phase 11's loader/guards and Phase 12A's frozen categorical contract
unchanged — it never overwrites ``research/ml_model/``.
"""

from __future__ import annotations

from types import MappingProxyType

from research.ml_dataset.protocol import CATEGORICAL_CONTEXT_FIELDS  # noqa: F401 (re-export)
from research.ml_model.protocol import (
    ALLOWED_FOLD_SPECS,  # noqa: F401 (re-export)
    CANONICAL_CATEGORIES,  # noqa: F401 (re-export)
    DEVELOPMENT_FOLD_IDS,  # noqa: F401 (re-export)
    EXPECTED_DATASET_VERSION,  # noqa: F401 (re-export)
    EXPECTED_FOLD_COUNTS,  # noqa: F401 (re-export)
    EXTERNAL_HOLDOUT_START,  # noqa: F401 (re-export)
    PHASE12A_DEV_END,
    DevAccessError,
    UnknownCategoryError,  # noqa: F401 (re-export)
    reject_non_development_fold_spec,  # noqa: F401 (re-export)
    reject_non_development_timestamp,  # noqa: F401 (re-export)
)

ECONOMIC_MODEL_PROTOCOL_VERSION = "ml-economic-target-v0.1"
ECONOMIC_TARGET_VERSION = "tp1-base-net-r-v0.1"
ECONOMIC_PREPROCESS_VERSION = "ml-economic-preprocess-v0.1"
ECONOMIC_FILTER_POLICY_VERSION = "ml-economic-filter-v0.1"
SEED = 1729

#: Phase 12R's own dev-boundary alias — identical value to Phase 12A's,
#: re-exported here so this package has its own frozen name.
PHASE12R_DEV_END = PHASE12A_DEV_END

#: exact dependency versions the real Phase 12R experiment must reproduce.
REQUIRED_DEPENDENCY_VERSIONS: MappingProxyType = MappingProxyType(
    {"numpy": "2.5.3", "scikit_learn": "1.9.1", "xgboost": "3.4.1"}
)


class DependencyVersionError(RuntimeError):
    """The installed ML dependency versions do not exactly match the pinned
    Phase 12R experiment versions. Stop rather than silently run a different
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
            f"installed ML dependency versions do not match the pinned Phase 12R "
            f"experiment versions: {mismatched}"
        )
    return actual


# --------------------------------------------------------------------------- #
# Frozen Ridge Regression candidate grid (§13)
# --------------------------------------------------------------------------- #
RIDGE_FIXED_PARAMS: MappingProxyType = MappingProxyType({"random_state": SEED})
RIDGE_GRID: MappingProxyType = MappingProxyType(
    {
        "RIDGE_A_0_1": MappingProxyType({"alpha": 0.1}),
        "RIDGE_A_1": MappingProxyType({"alpha": 1.0}),
        "RIDGE_A_10": MappingProxyType({"alpha": 10.0}),
    }
)

# --------------------------------------------------------------------------- #
# Frozen XGBoost Regression candidate grid (§13)
# --------------------------------------------------------------------------- #
XGBR_FIXED_PARAMS: MappingProxyType = MappingProxyType(
    {
        "objective": "reg:squarederror",
        "eval_metric": "rmse",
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
XGBR_GRID: MappingProxyType = MappingProxyType(
    {
        "XGBR_D3_LR005": MappingProxyType({"max_depth": 3, "learning_rate": 0.05}),
        "XGBR_D3_LR010": MappingProxyType({"max_depth": 3, "learning_rate": 0.10}),
        "XGBR_D5_LR005": MappingProxyType({"max_depth": 5, "learning_rate": 0.05}),
        "XGBR_D5_LR010": MappingProxyType({"max_depth": 5, "learning_rate": 0.10}),
    }
)

# --------------------------------------------------------------------------- #
# Frozen rank/retention filter-policy grid (§17-19)
# --------------------------------------------------------------------------- #
RETENTION_POLICIES: MappingProxyType = MappingProxyType(
    {"TOP_05": 0.05, "TOP_10": 0.10, "TOP_20": 0.20, "TOP_30": 0.30}
)
MIN_SELECTED_PER_VALIDATION_FOLD = 1000
FILTER_POLICY_INELIGIBLE_LOW_SAMPLE = "FILTER_POLICY_INELIGIBLE_LOW_SAMPLE"

# --------------------------------------------------------------------------- #
# Comparator B — the accepted Phase 12A preferred classifier (descriptive
# only; frozen, never used to alter the Phase 12R grid).
# --------------------------------------------------------------------------- #
PHASE12A_PREFERRED = MappingProxyType(
    {"family": "LOGISTIC_REGRESSION", "config_id": "LR_C_10", "threshold": 0.20}
)

__all__ = [
    "ALLOWED_FOLD_SPECS",
    "CANONICAL_CATEGORIES",
    "CATEGORICAL_CONTEXT_FIELDS",
    "DEVELOPMENT_FOLD_IDS",
    "DependencyVersionError",
    "DevAccessError",
    "ECONOMIC_FILTER_POLICY_VERSION",
    "ECONOMIC_MODEL_PROTOCOL_VERSION",
    "ECONOMIC_PREPROCESS_VERSION",
    "ECONOMIC_TARGET_VERSION",
    "EXPECTED_DATASET_VERSION",
    "EXPECTED_FOLD_COUNTS",
    "EXTERNAL_HOLDOUT_START",
    "FILTER_POLICY_INELIGIBLE_LOW_SAMPLE",
    "MIN_SELECTED_PER_VALIDATION_FOLD",
    "PHASE12A_DEV_END",
    "PHASE12A_PREFERRED",
    "PHASE12R_DEV_END",
    "REQUIRED_DEPENDENCY_VERSIONS",
    "RETENTION_POLICIES",
    "RIDGE_FIXED_PARAMS",
    "RIDGE_GRID",
    "SEED",
    "UnknownCategoryError",
    "XGBR_FIXED_PARAMS",
    "XGBR_GRID",
    "reject_non_development_fold_spec",
    "reject_non_development_timestamp",
    "verify_dependency_versions",
]
