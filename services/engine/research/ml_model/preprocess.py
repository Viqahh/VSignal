"""Preprocessing contract — ``ml-preprocess-v0.1`` (§11).

Every fold gets a fresh fit. Categorical one-hot encoding uses the frozen
canonical categories (error, never silently learn, on an unknown category).
Numeric scaling (Logistic Regression only) is fit on the TRAIN fold and
applied to validation — validation never influences the fitted statistics.
XGBoost uses the raw frozen numeric/boolean values, unscaled.

Deterministic column order: one-hot categorical columns first
(``symbol_*``, ``timeframe_*``, ``side_*``, each in the frozen canonical
order), then the 26 numeric/boolean columns in ``MODEL_FEATURE_COLUMNS_V0_1``
order.
"""

from __future__ import annotations

import numpy as np
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from research.ml_dataset.loader import ModelInputRow
from research.ml_dataset.protocol import CATEGORICAL_CONTEXT_FIELDS, MODEL_FEATURE_COLUMNS_V0_1

from .protocol import CANONICAL_CATEGORIES, UnknownCategoryError


def design_matrix_columns() -> list[str]:
    cols: list[str] = []
    for field in CATEGORICAL_CONTEXT_FIELDS:
        for category in CANONICAL_CATEGORIES[field]:
            cols.append(f"{field}_{category}")
    cols.extend(MODEL_FEATURE_COLUMNS_V0_1)
    return cols


def _categorical_array(rows: list[ModelInputRow]) -> np.ndarray:
    return np.array(
        [[r.categorical_context[f] for f in CATEGORICAL_CONTEXT_FIELDS] for r in rows],
        dtype=object,
    )


def _numeric_array(rows: list[ModelInputRow]) -> np.ndarray:
    return np.array(
        [[float(r.numeric_features[c]) for c in MODEL_FEATURE_COLUMNS_V0_1] for r in rows],
        dtype=np.float64,
    )


def fit_categorical_encoder(train_rows: list[ModelInputRow]) -> OneHotEncoder:
    """Construct the encoder from the frozen canonical categories (never
    data-derived) and fit it on the TRAIN fold only; unknown categories raise
    (``handle_unknown="error"``) rather than being silently learned."""
    categories = [list(CANONICAL_CATEGORIES[f]) for f in CATEGORICAL_CONTEXT_FIELDS]
    encoder = OneHotEncoder(categories=categories, handle_unknown="error", sparse_output=False)
    encoder.fit(_categorical_array(train_rows))
    return encoder


def transform_categorical(encoder: OneHotEncoder, rows: list[ModelInputRow]) -> np.ndarray:
    try:
        return encoder.transform(_categorical_array(rows))
    except ValueError as exc:
        raise UnknownCategoryError(
            f"a categorical context value is outside the frozen canonical set: {exc}"
        ) from exc


def fit_numeric_scaler(train_rows: list[ModelInputRow]) -> StandardScaler:
    """Fit ``StandardScaler`` on the TRAIN numeric features only."""
    scaler = StandardScaler()
    scaler.fit(_numeric_array(train_rows))
    return scaler


def build_design_matrix(
    rows: list[ModelInputRow],
    *,
    encoder: OneHotEncoder,
    numeric_scaler: StandardScaler | None,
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


def labels_array(rows: list[ModelInputRow]) -> np.ndarray:
    return np.array([r.label for r in rows], dtype=np.int64)
