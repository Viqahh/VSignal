"""§9-10 model-input allowlist and preprocessing contract: train-only fit,
canonical category order, unknown category rejection, frozen column order."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest

from research.r2_model import preprocess as pp
from research.r2_model.protocol import (
    CANONICAL_CATEGORIES,
    MODEL_FEATURE_COLUMNS,
    PROHIBITED_MODEL_FEATURE_FIELDS,
)

from .conftest import make_fold_rows


def test_prohibited_fields_absent_from_model_columns():
    assert not (set(MODEL_FEATURE_COLUMNS) & PROHIBITED_MODEL_FEATURE_FIELDS)
    for forbidden in (
        "side", "raw_score", "technical_score", "signal_strength", "reference_entry",
        "atr14", "barrier_distance", "upper_barrier", "lower_barrier", "occurred_at",
        "label_expires_at", "direction_class", "resolution",
    ):
        assert forbidden not in MODEL_FEATURE_COLUMNS


def test_design_matrix_columns_order():
    cols = pp.design_matrix_columns()
    expected_onehot = [
        f"{field}_{cat}" for field in ("symbol", "timeframe") for cat in CANONICAL_CATEGORIES[field]
    ]
    assert cols[: len(expected_onehot)] == expected_onehot
    assert cols[len(expected_onehot):] == list(MODEL_FEATURE_COLUMNS)
    assert len(cols) == len(expected_onehot) + 23


def test_scaler_fit_on_train_only_not_on_validation():
    train = make_fold_rows(50, start=datetime(2022, 1, 1, tzinfo=UTC), seed=1)
    val = make_fold_rows(20, start=datetime(2023, 1, 1, tzinfo=UTC), seed=2)

    scaler = pp.fit_numeric_scaler(train)
    train_numeric = pp._numeric_array(train)
    np.testing.assert_allclose(scaler.mean_, train_numeric.mean(axis=0), rtol=1e-9)

    mean_before = scaler.mean_.copy()
    pp.build_design_matrix(val, encoder=pp.fit_categorical_encoder(train), numeric_scaler=scaler)
    np.testing.assert_array_equal(scaler.mean_, mean_before)


def test_encoder_fit_on_train_only_uses_frozen_categories():
    train = make_fold_rows(30, start=datetime(2022, 1, 1, tzinfo=UTC), seed=3)
    encoder = pp.fit_categorical_encoder(train)
    assert [list(c) for c in encoder.categories] == [
        list(CANONICAL_CATEGORIES[f]) for f in ("symbol", "timeframe")
    ]


def test_unknown_category_is_rejected_not_silently_learned():
    train = make_fold_rows(10, start=datetime(2022, 1, 1, tzinfo=UTC), seed=4)
    encoder = pp.fit_categorical_encoder(train)
    from dataclasses import replace

    bad = replace(train[0], symbol="DOGEUSDT")
    with pytest.raises(pp.UnknownCategoryError):
        pp.transform_categorical(encoder, [bad])


def test_build_design_matrix_shapes_and_xgb_path_is_unscaled():
    train = make_fold_rows(40, start=datetime(2022, 1, 1, tzinfo=UTC), seed=5)
    encoder = pp.fit_categorical_encoder(train)
    scaler = pp.fit_numeric_scaler(train)
    x_scaled = pp.build_design_matrix(train, encoder=encoder, numeric_scaler=scaler)
    x_raw = pp.build_design_matrix(train, encoder=encoder, numeric_scaler=None)
    assert x_scaled.shape == x_raw.shape == (40, len(pp.design_matrix_columns()))
    numeric_raw = pp._numeric_array(train)
    np.testing.assert_array_equal(x_raw[:, -23:], numeric_raw)


def test_labels_array_matches_class_mapping():
    rows = make_fold_rows(15, start=datetime(2022, 1, 1, tzinfo=UTC), seed=6)
    from research.r2_model.protocol import CLASS_TO_INT

    labels = pp.labels_array(rows)
    assert list(labels) == [CLASS_TO_INT[r.direction_class] for r in rows]
