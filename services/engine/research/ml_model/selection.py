"""Ranking rules (§16, §22, §23) and the development gate (§24) — frozen
*before* any result is seen; never re-ranked after inspecting outcomes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from .protocol import DEVELOPMENT_FOLD_IDS, MIN_SELECTED_PER_VALIDATION_FOLD

_D = Decimal


def _d(value) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


# --------------------------------------------------------------------------- #
# §16 — hyperparameter selection within each family
# --------------------------------------------------------------------------- #

def select_best_config(mean_metrics_by_config: dict[str, dict]) -> str:
    """``mean_metrics_by_config``: config_id -> {"pr_auc","log_loss","brier_score"}.
    Primary: highest mean PR AUC. Tie-breaks: lower mean log loss, lower mean
    Brier, lexicographically earlier config id."""

    def sort_key(config_id: str):
        m = mean_metrics_by_config[config_id]
        return (-m["pr_auc"], m["log_loss"], m["brier_score"], config_id)

    return min(mean_metrics_by_config, key=sort_key)


# --------------------------------------------------------------------------- #
# §18-19 — threshold eligibility and §22 ranking within a family
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class ThresholdFoldResult:
    threshold: float
    fold_id: str
    selected_count: int
    base: dict
    stress_medium: dict


def is_threshold_eligible(fold_results: Sequence[ThresholdFoldResult]) -> bool:
    """A threshold is eligible only if it selects >= MIN_SELECTED_PER_VALIDATION_FOLD
    in *every* supplied fold (WF1 and WF2 validation)."""
    return all(r.selected_count >= MIN_SELECTED_PER_VALIDATION_FOLD for r in fold_results)


def select_best_threshold(
    results_by_threshold: dict[float, list[ThresholdFoldResult]],
) -> float | None:
    """Primary: highest worst-fold BASE net expectancy
    (``max over thresholds of min over folds of BASE net_expectancy_r``).
    Tie-breaks: higher mean STRESS_MEDIUM net expectancy, higher mean BASE
    net profit factor, higher mean retention rate, lower numeric threshold.
    Returns ``None`` if no threshold is eligible."""
    eligible = {
        t: rs for t, rs in results_by_threshold.items() if is_threshold_eligible(rs)
    }
    if not eligible:
        return None

    def worst_fold_base_expectancy(rs: list[ThresholdFoldResult]) -> Decimal:
        return min(_d(r.base["net_expectancy_r"]) for r in rs)

    def mean_stress_medium_expectancy(rs: list[ThresholdFoldResult]) -> Decimal:
        values = [_d(r.stress_medium["net_expectancy_r"]) for r in rs]
        return sum(values, _D(0)) / _D(len(values))

    def mean_base_pf(rs: list[ThresholdFoldResult]) -> Decimal:
        values = [
            _d(r.base["net_profit_factor"]) for r in rs if r.base["net_profit_factor"] is not None
        ]
        return sum(values, _D(0)) / _D(len(values)) if values else _D(0)

    def mean_retention(rs: list[ThresholdFoldResult]) -> Decimal:
        values = [
            _d(r.base["retention_rate"]) for r in rs if r.base.get("retention_rate") is not None
        ]
        return sum(values, _D(0)) / _D(len(values)) if values else _D(0)

    def sort_key(threshold: float):
        rs = eligible[threshold]
        return (
            -worst_fold_base_expectancy(rs),
            -mean_stress_medium_expectancy(rs),
            -mean_base_pf(rs),
            -mean_retention(rs),
            threshold,
        )

    return min(eligible, key=sort_key)


# --------------------------------------------------------------------------- #
# §23 — model-family selection
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class FamilyCandidate:
    family: str  # "LOGISTIC_REGRESSION" | "XGBOOST"
    config_id: str
    threshold: float
    worst_fold_base_expectancy: Decimal
    mean_stress_medium_expectancy: Decimal
    mean_base_pf: Decimal
    mean_pr_auc: Decimal


def select_preferred_family(candidates: Sequence[FamilyCandidate]) -> FamilyCandidate:
    """1. higher worst-fold BASE net expectancy; 2. higher mean STRESS_MEDIUM
    net expectancy; 3. higher mean BASE net profit factor; 4. higher mean PR
    AUC; 5. exact tie -> prefer Logistic Regression."""

    def sort_key(c: FamilyCandidate):
        is_lr = 0 if c.family == "LOGISTIC_REGRESSION" else 1
        return (
            -c.worst_fold_base_expectancy,
            -c.mean_stress_medium_expectancy,
            -c.mean_base_pf,
            -c.mean_pr_auc,
            is_lr,
        )

    return min(candidates, key=sort_key)


# --------------------------------------------------------------------------- #
# §24 — development gate
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class DevelopmentGate:
    criteria: dict[str, bool]
    disposition: str  # SUPPORTED_FOR_INTERNAL_TEST | NOT_SUPPORTED_FOR_INTERNAL_TEST | BLOCKED


def evaluate_development_gate(
    *,
    selected_counts: dict[str, int],
    base_by_fold: dict[str, dict],
    stress_medium_by_fold: dict[str, dict],
    pr_auc_by_fold: dict[str, float],
    prevalence_by_fold: dict[str, float],
    leakage_critical_fail: bool,
) -> DevelopmentGate:
    folds = DEVELOPMENT_FOLD_IDS
    a = all(selected_counts[f] >= MIN_SELECTED_PER_VALIDATION_FOLD for f in folds)
    b = all(_d(base_by_fold[f]["net_expectancy_r"]) > 0 for f in folds)
    c = all(
        base_by_fold[f]["net_profit_factor"] is not None
        and _d(base_by_fold[f]["net_profit_factor"]) > 1
        for f in folds
    )
    d = all(_d(stress_medium_by_fold[f]["net_expectancy_r"]) > 0 for f in folds)
    e = all(
        pr_auc_by_fold[f] is not None and pr_auc_by_fold[f] > prevalence_by_fold[f]
        for f in folds
    )
    f_ = not leakage_critical_fail

    criteria = {"A": a, "B": b, "C": c, "D": d, "E": e, "F": f_}

    if not a or not f_:
        disposition = "BLOCKED"
    elif b and c and d and e:
        disposition = "SUPPORTED_FOR_INTERNAL_TEST"
    else:
        disposition = "NOT_SUPPORTED_FOR_INTERNAL_TEST"

    return DevelopmentGate(criteria=criteria, disposition=disposition)
