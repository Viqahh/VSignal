"""§11 preprocessing contract: train-only fit, canonical category order,
unknown category rejection, frozen model-input column order."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest

from research.ml_dataset.protocol import MODEL_FEATURE_COLUMNS_V0_1
from research.ml_model import preprocess as pp
from research.ml_model.protocol import CANONICAL_CATEGORIES, UnknownCategoryError

from .conftest import make_fold_rows


def test_design_matrix_columns_order():
    cols = pp.design_matrix_columns()
    expected_onehot = [
        f"{field}_{cat}"
        for field in ("symbol", "timeframe", "side")
        for cat in CANONICAL_CATEGORIES[field]
    ]
    assert cols[: len(expected_onehot)] == expected_onehot
    assert cols[len(expected_onehot):] == list(MODEL_FEATURE_COLUMNS_V0_1)
    assert len(cols) == len(expected_onehot) + 26


def test_scaler_fit_on_train_only_not_on_validation():
    train = make_fold_rows(50, start=datetime(2022, 1, 1, tzinfo=UTC), seed=1)
    val = make_fold_rows(20, start=datetime(2023, 1, 1, tzinfo=UTC), seed=2)

    scaler = pp.fit_numeric_scaler(train)
    train_numeric = pp._numeric_array(train)
    np.testing.assert_allclose(scaler.mean_, train_numeric.mean(axis=0), rtol=1e-9)

    # applying to validation must not refit (mean_ unchanged)
    mean_before = scaler.mean_.copy()
    pp.build_design_matrix(
        val, encoder=pp.fit_categorical_encoder(train), numeric_scaler=scaler
    )
    np.testing.assert_array_equal(scaler.mean_, mean_before)


def test_encoder_fit_on_train_only_uses_frozen_categories():
    train = make_fold_rows(30, start=datetime(2022, 1, 1, tzinfo=UTC), seed=3)
    encoder = pp.fit_categorical_encoder(train)
    assert [list(c) for c in encoder.categories] == [
        list(CANONICAL_CATEGORIES[f]) for f in ("symbol", "timeframe", "side")
    ]


def test_unknown_category_is_rejected_not_silently_learned():
    train = make_fold_rows(10, start=datetime(2022, 1, 1, tzinfo=UTC), seed=4)
    encoder = pp.fit_categorical_encoder(train)
    bad_context = {**train[0].categorical_context, "symbol": "DOGEUSDT"}
    bad = train[0]._replace(categorical_context=bad_context)
    with pytest.raises(UnknownCategoryError):
        pp.transform_categorical(encoder, [bad])


def test_build_design_matrix_shapes_and_xgb_path_is_unscaled():
    train = make_fold_rows(40, start=datetime(2022, 1, 1, tzinfo=UTC), seed=5)
    encoder = pp.fit_categorical_encoder(train)
    scaler = pp.fit_numeric_scaler(train)
    x_scaled = pp.build_design_matrix(train, encoder=encoder, numeric_scaler=scaler)
    x_raw = pp.build_design_matrix(train, encoder=encoder, numeric_scaler=None)
    assert x_scaled.shape == x_raw.shape == (40, len(pp.design_matrix_columns()))
    # raw path preserves the exact numeric values (no scaling)
    numeric_raw = pp._numeric_array(train)
    np.testing.assert_array_equal(x_raw[:, -26:], numeric_raw)


def test_labels_array_matches_row_labels():
    rows = make_fold_rows(15, start=datetime(2022, 1, 1, tzinfo=UTC), seed=6)
    labels = pp.labels_array(rows)
    assert list(labels) == [r.label for r in rows]
