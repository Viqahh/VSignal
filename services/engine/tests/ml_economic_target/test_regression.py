"""§15 regression metrics — never a 'confidence', negative R² never hidden."""

from __future__ import annotations

import numpy as np

from research.ml_economic_target.regression import (
    mean_metrics,
    naive_mean_comparator_metrics,
    regression_metrics,
)


def test_regression_metrics_perfect_prediction():
    y = np.array([1.0, 2.0, 3.0, 4.0])
    m = regression_metrics(y, y.copy())
    assert m["mae"] == 0.0
    assert m["rmse"] == 0.0
    assert m["r2"] == 1.0
    assert m["spearman"] == 1.0
    assert m["pearson"] == 1.0
    assert m["n"] == 4


def test_regression_metrics_does_not_hide_negative_r2():
    y_true = np.array([1.0, 2.0, 3.0, 4.0])
    y_pred = np.array([10.0, -5.0, 20.0, -8.0])
    m = regression_metrics(y_true, y_pred)
    assert m["r2"] < 0


def test_regression_metrics_degenerate_constant_input_returns_none_correlations():
    y_true = np.array([1.0, 1.0, 1.0])
    y_pred = np.array([1.0, 1.0, 1.0])
    m = regression_metrics(y_true, y_pred)
    assert m["spearman"] is None
    assert m["pearson"] is None


def test_naive_mean_comparator_uses_train_mean_only():
    y_true = np.array([1.0, 2.0, 3.0])
    out = naive_mean_comparator_metrics(y_true, train_mean=2.0)
    assert out["mae"] == np.mean(np.abs(y_true - 2.0))
    assert out["n"] == 3


def test_mean_metrics_skips_none_values():
    per_fold = [
        {"mae": 1.0, "rmse": 2.0, "r2": 0.5, "spearman": None, "pearson": 0.3},
        {"mae": 3.0, "rmse": 4.0, "r2": -0.5, "spearman": 0.2, "pearson": 0.1},
    ]
    out = mean_metrics(per_fold)
    assert out["mae"] == 2.0
    assert out["spearman"] == 0.2
