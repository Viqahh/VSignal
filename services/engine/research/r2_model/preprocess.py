"""Preprocessing contract — ``r2-multiclass-preprocess-v0.1`` (§10).

Every fold gets a fresh fit. Categorical one-hot encoding uses the frozen
canonical categories (error, never silently learn, on an unknown category).
Numeric scaling (Logistic Regression only) is fit on the TRAIN fold and
applied to validation — validation never influences the fitted statistics.
XGBoost uses the raw frozen numeric/boolean values, unscaled.

Deterministic column order: one-hot categorical columns first (``symbol_*``,
``timeframe_*``, each in the frozen canonical order), then the 23
numeric/boolean columns in ``MODEL_FEATURE_COLUMNS`` order.
"""

from __future__ import annotations

import numpy as np
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from research.r2_dataset.schema import R2DatasetRow

from .protocol import CANONICAL_CATEGORIES, CATEGORICAL_FIELDS, CLASS_TO_INT, MODEL_FEATURE_COLUMNS


class UnknownCategoryError(RuntimeError):
    """A row's categorical context value is outside the frozen canonical set."""


def design_matrix_columns() -> list[str]:
    cols: list[str] = []
    for field in CATEGORICAL_FIELDS:
        for category in CANONICAL_CATEGORIES[field]:
            cols.append(f"{field}_{category}")
    cols.extend(MODEL_FEATURE_COLUMNS)
    return cols


def _categorical_array(rows: list[R2DatasetRow]) -> np.ndarray:
    return np.array([[r.symbol, r.timeframe] for r in rows], dtype=object)


def _numeric_array(rows: list[R2DatasetRow]) -> np.ndarray:
    return np.array(
        [[float(r.features[c]) for c in MODEL_FEATURE_COLUMNS] for r in rows], dtype=np.float64
    )


def fit_categorical_encoder(train_rows: list[R2DatasetRow]) -> OneHotEncoder:
    """Construct the encoder from the frozen canonical categories (never
    data-derived) and fit it on the TRAIN fold only; unknown categories raise
    (``handle_unknown="error"``) rather than being silently learned."""
    categories = [list(CANONICAL_CATEGORIES[f]) for f in CATEGORICAL_FIELDS]
    encoder = OneHotEncoder(categories=categories, handle_unknown="error", sparse_output=False)
    encoder.fit(_categorical_array(train_rows))
    return encoder


def transform_categorical(encoder: OneHotEncoder, rows: list[R2DatasetRow]) -> np.ndarray:
    try:
        return encoder.transform(_categorical_array(rows))
    except ValueError as exc:
        raise UnknownCategoryError(
            f"a categorical context value is outside the frozen canonical set: {exc}"
        ) from exc


def fit_numeric_scaler(train_rows: list[R2DatasetRow]) -> StandardScaler:
    """Fit ``StandardScaler`` on the TRAIN numeric features only."""
    scaler = StandardScaler()
    scaler.fit(_numeric_array(train_rows))
    return scaler


def build_design_matrix(
    rows: list[R2DatasetRow], *, encoder: OneHotEncoder, numeric_scaler: StandardScaler | None,
) -> np.ndarray:
    """``[one-hot categorical | numeric]`` in the frozen deterministic column
    order. ``numeric_scaler=None`` uses the raw numeric values (XGBoost);
    otherwise the already-fitted scaler is applied (Logistic Regression) —
    it is never fit here, only applied."""
    categorical = transform_categorical(encoder, rows)
    numeric = _numeric_array(rows)
    if numeric_scaler is not None:
        numeric = numeric_scaler.transform(numeric)
    return np.concatenate([categorical, numeric], axis=1)


def labels_array(rows: list[R2DatasetRow]) -> np.ndarray:
    return np.array([CLASS_TO_INT[r.direction_class] for r in rows], dtype=np.int64)
