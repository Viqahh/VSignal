"""Regression metrics (§15) — raw predicted values only. Never called a
'confidence'. Negative R² is never hidden."""

from __future__ import annotations

import numpy as np
from scipy.stats import pearsonr, spearmanr
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(mean_squared_error(y_true, y_pred) ** 0.5)
    r2 = float(r2_score(y_true, y_pred))
    if len(y_true) >= 2 and np.std(y_true) > 0 and np.std(y_pred) > 0:
        spearman = float(spearmanr(y_true, y_pred).statistic)
        pearson = float(pearsonr(y_true, y_pred).statistic)
    else:  # pragma: no cover - degenerate constant input
        spearman = None
        pearson = None
    return {
        "mae": mae,
        "rmse": rmse,
        "r2": r2,
        "spearman": spearman,
        "pearson": pearson,
        "actual_mean": float(np.mean(y_true)),
        "predicted_mean": float(np.mean(y_pred)),
        "actual_median": float(np.median(y_true)),
        "n": int(len(y_true)),
    }


def naive_mean_comparator_metrics(y_true: np.ndarray, train_mean: float) -> dict:
    """``prediction = TRAIN mean BASE net R`` — MAE/RMSE only (§15)."""
    constant = np.full(shape=len(y_true), fill_value=train_mean, dtype=np.float64)
    return {
        "mae": float(mean_absolute_error(y_true, constant)),
        "rmse": float(mean_squared_error(y_true, constant) ** 0.5),
        "n": int(len(y_true)),
    }


def mean_metrics(per_fold: list[dict]) -> dict:
    keys = ("mae", "rmse", "r2", "spearman", "pearson")
    out: dict = {}
    for key in keys:
        values = [f[key] for f in per_fold if f.get(key) is not None]
        out[key] = float(np.mean(values)) if values else None
    return out
