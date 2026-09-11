"""Preprocessing contract — ``ml-economic-preprocess-v0.1``.

Identical discipline to Phase 12A (§14): fresh fit per fold, one-hot on the
frozen canonical categories (error on an unknown category, never silently
learned), ``StandardScaler`` fit on TRAIN only for Ridge, raw values for
XGBoost. Reuses ``research.ml_model.preprocess`` directly rather than
re-implementing it — the design-matrix contract (categorical context +
``MODEL_FEATURE_COLUMNS_V0_1``, exact frozen column order) is identical; only
the target changes in Phase 12R, not the feature/preprocessing pipeline.
"""

from __future__ import annotations

from research.ml_model.preprocess import (
    build_design_matrix,
    design_matrix_columns,
    fit_categorical_encoder,
    fit_numeric_scaler,
    transform_categorical,
)

__all__ = [
    "build_design_matrix",
    "design_matrix_columns",
    "fit_categorical_encoder",
    "fit_numeric_scaler",
    "transform_categorical",
]
