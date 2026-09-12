"""§14-15 multiclass classification metrics and naive comparators. Raw
probabilities only; poor per-class performance never hidden."""

from __future__ import annotations

import numpy as np

from research.r2_model.metrics import (
    classification_metrics,
    mean_metrics,
    naive_majority_comparator_metrics,
    naive_prevalence_comparator_metrics,
)


def _one_hot_proba(y, n_classes=3, correct=0.9):
    proba = np.full((len(y), n_classes), (1 - correct) / (n_classes - 1))
    proba[np.arange(len(y)), y] = correct
    return proba


def test_classification_metrics_perfect_prediction():
    y = np.array([0, 1, 2, 0, 1, 2])
    proba = _one_hot_proba(y, correct=0.999999)
    m = classification_metrics(y, proba)
    assert m["accuracy"] == 1.0
    assert m["balanced_accuracy"] == 1.0
    assert m["log_loss"] < 0.01
    assert m["macro_f1"] == 1.0
    assert m["per_class"]["BUY"]["precision"] == 1.0
    assert len(m["confusion_matrix"]) == 3


def test_classification_metrics_does_not_hide_poor_performance():
    y = np.array([0, 0, 0, 1, 1, 2])
    # always predicts class 2 (NO_TRADE) -> BUY/SELL recall = 0
    proba = np.tile([0.1, 0.1, 0.8], (len(y), 1))
    m = classification_metrics(y, proba)
    assert m["per_class"]["BUY"]["recall"] == 0.0
    assert m["per_class"]["SELL"]["recall"] == 0.0


def test_naive_prevalence_comparator_uses_constant_prevalence():
    y = np.array([0, 0, 1, 1, 2])
    prevalence = np.array([0.4, 0.4, 0.2])
    out = naive_prevalence_comparator_metrics(y, prevalence)
    assert "log_loss" in out
    assert "macro_pr_auc" in out


def test_naive_majority_comparator_always_predicts_majority():
    y = np.array([0, 0, 0, 1, 2])
    out = naive_majority_comparator_metrics(y, majority_class_index=0)
    assert out["accuracy"] == 3 / 5


def test_mean_metrics_skips_none_values():
    per_fold = [
        {"log_loss": 1.0, "accuracy": 0.5, "balanced_accuracy": 0.5, "macro_f1": 0.5,
         "macro_pr_auc": None, "macro_roc_auc": 0.6},
        {"log_loss": 2.0, "accuracy": 0.6, "balanced_accuracy": 0.6, "macro_f1": 0.6,
         "macro_pr_auc": 0.7, "macro_roc_auc": 0.7},
    ]
    out = mean_metrics(per_fold)
    assert out["log_loss"] == 1.5
    assert out["macro_pr_auc"] == 0.7
