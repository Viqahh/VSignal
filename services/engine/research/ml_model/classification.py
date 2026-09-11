"""Classification metrics (§15, §37) — raw probability diagnostics only.
Never call a raw model probability "confidence"."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score


def classification_metrics(y_true: np.ndarray, predicted_probability: np.ndarray) -> dict:
    """ROC AUC, PR AUC, log loss, Brier score, and the fold's own prevalence.
    ``predicted_probability`` is the raw model output — never "confidence"
    (Phase 13 owns calibration)."""
    prevalence = float(np.mean(y_true))
    n_classes = len(set(y_true.tolist()))
    roc_auc = float(roc_auc_score(y_true, predicted_probability)) if n_classes > 1 else None
    pr_auc = float(average_precision_score(y_true, predicted_probability))
    logloss = float(log_loss(y_true, predicted_probability, labels=[0, 1]))
    brier = float(brier_score_loss(y_true, predicted_probability))
    return {
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "log_loss": logloss,
        "brier_score": brier,
        "prevalence": prevalence,
        "n": int(len(y_true)),
    }


def naive_constant_probability_metrics(
    y_true: np.ndarray, train_positive_rate: float
) -> dict:
    """The §37 naive comparator: a constant model ``p = TRAIN positive
    rate``. Not a trading strategy — no economic threshold is ever applied
    to it."""
    constant = np.full(shape=len(y_true), fill_value=train_positive_rate, dtype=np.float64)
    return classification_metrics(y_true, constant)


def mean_metrics(per_fold: list[dict]) -> dict:
    keys = ("roc_auc", "pr_auc", "log_loss", "brier_score")
    out: dict = {}
    for key in keys:
        values = [f[key] for f in per_fold if f.get(key) is not None]
        out[key] = float(np.mean(values)) if values else None
    return out
