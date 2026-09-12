"""§14-15 multiclass classification metrics and naive comparators. Raw
model probabilities only — never called a "confidence". Poor per-class
performance (e.g. weak NO_TRADE recall) is never hidden."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_fscore_support,
    roc_auc_score,
)

from .protocol import R2_CLASS_ORDER

_N_CLASSES = len(R2_CLASS_ORDER)
_LABELS = list(range(_N_CLASSES))


def classification_metrics(y_true: np.ndarray, y_proba: np.ndarray) -> dict:
    y_pred = np.argmax(y_proba, axis=1)
    logloss = float(log_loss(y_true, y_proba, labels=_LABELS))
    acc = float(accuracy_score(y_true, y_pred))
    bal_acc = float(balanced_accuracy_score(y_true, y_pred))
    macro_f1 = float(f1_score(y_true, y_pred, average="macro", labels=_LABELS, zero_division=0))
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=_LABELS, zero_division=0
    )

    per_class: dict[str, dict] = {}
    pr_aucs: list[float] = []
    roc_aucs: list[float] = []
    for i, cls in enumerate(R2_CLASS_ORDER):
        y_true_bin = (y_true == i).astype(int)
        n_pos = int(y_true_bin.sum())
        if 0 < n_pos < len(y_true_bin):
            pr_auc = float(average_precision_score(y_true_bin, y_proba[:, i]))
            roc_auc = float(roc_auc_score(y_true_bin, y_proba[:, i]))
        else:  # pragma: no cover - degenerate fold with a class entirely absent/present
            pr_auc = None
            roc_auc = None
        if pr_auc is not None:
            pr_aucs.append(pr_auc)
        if roc_auc is not None:
            roc_aucs.append(roc_auc)
        per_class[cls] = {
            "precision": float(precision[i]), "recall": float(recall[i]), "f1": float(f1[i]),
            "pr_auc": pr_auc, "roc_auc": roc_auc,
            "prevalence": n_pos / len(y_true_bin) if len(y_true_bin) else None,
            "support": n_pos,
        }

    confusion = confusion_matrix(y_true, y_pred, labels=_LABELS).tolist()
    return {
        "log_loss": logloss,
        "accuracy": acc,
        "balanced_accuracy": bal_acc,
        "macro_f1": macro_f1,
        "per_class": per_class,
        "confusion_matrix": confusion,
        "macro_pr_auc": float(np.mean(pr_aucs)) if pr_aucs else None,
        "macro_roc_auc": float(np.mean(roc_aucs)) if roc_aucs else None,
        "n": int(len(y_true)),
    }


def naive_prevalence_comparator_metrics(y_true: np.ndarray, train_prevalence: np.ndarray) -> dict:
    """Constant prediction = TRAIN class prevalence, broadcast to every row."""
    proba = np.tile(train_prevalence, (len(y_true), 1))
    logloss = float(log_loss(y_true, proba, labels=_LABELS))
    per_class_pr_auc: dict[str, float | None] = {}
    pr_aucs: list[float] = []
    for i, cls in enumerate(R2_CLASS_ORDER):
        y_true_bin = (y_true == i).astype(int)
        n_pos = int(y_true_bin.sum())
        if 0 < n_pos < len(y_true_bin):
            pr_auc = float(average_precision_score(y_true_bin, proba[:, i]))
        else:  # pragma: no cover
            pr_auc = None
        per_class_pr_auc[cls] = pr_auc
        if pr_auc is not None:
            pr_aucs.append(pr_auc)
    return {
        "log_loss": logloss,
        "per_class_pr_auc": per_class_pr_auc,
        "macro_pr_auc": float(np.mean(pr_aucs)) if pr_aucs else None,
    }


def naive_majority_comparator_metrics(y_true: np.ndarray, majority_class_index: int) -> dict:
    """Always predict the single most common TRAIN class."""
    y_pred = np.full(len(y_true), majority_class_index)
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "macro_f1": float(
            f1_score(y_true, y_pred, average="macro", labels=_LABELS, zero_division=0)
        ),
    }


def mean_metrics(per_fold: list[dict]) -> dict:
    keys = (
        "log_loss", "accuracy", "balanced_accuracy", "macro_f1", "macro_pr_auc", "macro_roc_auc",
    )
    out: dict = {}
    for key in keys:
        values = [f[key] for f in per_fold if f.get(key) is not None]
        out[key] = float(np.mean(values)) if values else None
    return out
