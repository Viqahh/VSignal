"""§15/§37 classification metrics and the naive constant-probability
comparator. Raw probability only — never called 'confidence'."""

from __future__ import annotations

import numpy as np

from research.ml_model import classification as clf


def test_classification_metrics_shape_and_prevalence():
    y_true = np.array([0, 0, 1, 1, 1])
    proba = np.array([0.1, 0.2, 0.6, 0.8, 0.9])
    m = clf.classification_metrics(y_true, proba)
    for key in ("roc_auc", "pr_auc", "log_loss", "brier_score", "prevalence", "n"):
        assert key in m
    assert m["prevalence"] == 0.6
    assert m["n"] == 5
    assert m["roc_auc"] == 1.0  # perfectly separated


def test_classification_metrics_single_class_roc_auc_is_none():
    y_true = np.array([0, 0, 0])
    proba = np.array([0.1, 0.2, 0.3])
    m = clf.classification_metrics(y_true, proba)
    assert m["roc_auc"] is None
    assert m["pr_auc"] is not None


def test_naive_comparator_uses_constant_train_positive_rate():
    y_true = np.array([0, 1, 1, 0, 1])
    naive = clf.naive_constant_probability_metrics(y_true, train_positive_rate=0.4)
    # a constant predictor has no discrimination -> brier == variance-like value,
    # but roc_auc is undefined for a constant score (ties everywhere) -> None-ish
    assert naive["n"] == 5
    assert abs(naive["brier_score"] - np.mean((y_true - 0.4) ** 2)) < 1e-9


def test_mean_metrics_averages_across_folds_and_skips_none_roc_auc():
    per_fold = [
        {"roc_auc": 0.8, "pr_auc": 0.5, "log_loss": 0.6, "brier_score": 0.2},
        {"roc_auc": None, "pr_auc": 0.7, "log_loss": 0.4, "brier_score": 0.1},
    ]
    mean = clf.mean_metrics(per_fold)
    assert mean["roc_auc"] == 0.8  # only the non-None value averaged
    assert abs(mean["pr_auc"] - 0.6) < 1e-9
    assert abs(mean["log_loss"] - 0.5) < 1e-9
    assert abs(mean["brier_score"] - 0.15) < 1e-9
