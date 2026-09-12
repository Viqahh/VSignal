"""Ranking rules (§16, §21, §22) and the predictive development gate (§23) —
frozen before any result is seen; never re-ranked after inspecting outcomes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .protocol import DEVELOPMENT_FOLD_IDS, MIN_SELECTED_PER_VALIDATION_FOLD

# --------------------------------------------------------------------------- #
# §16 — hyperparameter selection within each family
# --------------------------------------------------------------------------- #

def select_best_config(mean_metrics_by_config: dict[str, dict]) -> str:
    """Primary: lowest mean multiclass log loss. Tie-breaks: higher mean
    macro PR AUC, higher mean balanced accuracy, lexicographically earlier
    config id."""

    def sort_key(config_id: str):
        m = mean_metrics_by_config[config_id]
        macro_pr_auc = m["macro_pr_auc"] if m["macro_pr_auc"] is not None else float("-inf")
        bal_acc = m["balanced_accuracy"] if m["balanced_accuracy"] is not None else float("-inf")
        return (m["log_loss"], -macro_pr_auc, -bal_acc, config_id)

    return min(mean_metrics_by_config, key=sort_key)


# --------------------------------------------------------------------------- #
# §17-21 — retention-policy eligibility and ranking within a family
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class PolicyFoldResult:
    policy_id: str
    fold_id: str
    nominal_retention: float
    train_cutoff: float
    selected: dict  # the action_policy.selected_metrics() dict


def is_policy_eligible(fold_results: Sequence[PolicyFoldResult]) -> bool:
    return all(
        r.selected["selected_count"] >= MIN_SELECTED_PER_VALIDATION_FOLD for r in fold_results
    )


def select_best_policy(results_by_policy: dict[str, list[PolicyFoldResult]]) -> str | None:
    """Primary: highest worst-fold directional_hit_rate. Tie-breaks: higher
    mean directional_hit_rate, higher mean Wilson lower bound, lower mean
    NO_TRADE contamination, higher mean actual retention, smaller nominal
    retention fraction. Returns ``None`` if nothing is eligible."""
    eligible = {p: rs for p, rs in results_by_policy.items() if is_policy_eligible(rs)}
    if not eligible:
        return None

    def worst_hit_rate(rs: list[PolicyFoldResult]) -> float:
        return min(r.selected["directional_hit_rate"] for r in rs)

    def mean_hit_rate(rs: list[PolicyFoldResult]) -> float:
        return sum(r.selected["directional_hit_rate"] for r in rs) / len(rs)

    def mean_wilson_lb(rs: list[PolicyFoldResult]) -> float:
        return sum(r.selected["wilson_lower"] for r in rs) / len(rs)

    def mean_contamination(rs: list[PolicyFoldResult]) -> float:
        return sum(r.selected["NO_TRADE_contamination_rate"] for r in rs) / len(rs)

    def mean_retention(rs: list[PolicyFoldResult]) -> float:
        return sum(r.selected["actual_retention_rate"] for r in rs) / len(rs)

    def sort_key(policy_id: str):
        rs = eligible[policy_id]
        nominal = rs[0].nominal_retention
        return (
            -worst_hit_rate(rs), -mean_hit_rate(rs), -mean_wilson_lb(rs),
            mean_contamination(rs), -mean_retention(rs), nominal,
        )

    return min(eligible, key=sort_key)


# --------------------------------------------------------------------------- #
# §22 — preferred R2 model-family selection
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class FamilyCandidate:
    family: str  # "MULTINOMIAL_LOGISTIC_REGRESSION" | "XGBOOST_MULTICLASS"
    config_id: str
    policy_id: str
    worst_fold_hit_rate: float
    mean_hit_rate: float
    mean_wilson_lb: float
    mean_contamination: float
    mean_log_loss: float


def select_preferred_family(candidates: Sequence[FamilyCandidate]) -> FamilyCandidate:
    """1. higher worst-fold directional_hit_rate; 2. higher mean
    directional_hit_rate; 3. higher mean Wilson lower bound; 4. lower mean
    NO_TRADE contamination; 5. lower mean multiclass log loss; 6. exact tie
    -> prefer MULTINOMIAL_LOGISTIC_REGRESSION."""

    def sort_key(c: FamilyCandidate):
        is_lr = 0 if c.family == "MULTINOMIAL_LOGISTIC_REGRESSION" else 1
        return (
            -c.worst_fold_hit_rate, -c.mean_hit_rate, -c.mean_wilson_lb,
            c.mean_contamination, c.mean_log_loss, is_lr,
        )

    return min(candidates, key=sort_key)


# --------------------------------------------------------------------------- #
# §23 — predictive development gate
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class DevelopmentGate:
    criteria: dict[str, bool]
    # SUPPORTED_FOR_ECONOMIC_RESEARCH | NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH | BLOCKED
    disposition: str


def evaluate_development_gate(
    *,
    selected_counts: dict[str, int],
    directional_hit_rates: dict[str, float],
    wilson_lower_bounds: dict[str, float],
    preferred_log_loss_by_fold: dict[str, float],
    naive_log_loss_by_fold: dict[str, float],
    buy_pr_auc_by_fold: dict[str, float | None],
    sell_pr_auc_by_fold: dict[str, float | None],
    buy_prevalence_by_fold: dict[str, float],
    sell_prevalence_by_fold: dict[str, float],
    leakage_critical_fail: bool,
) -> DevelopmentGate:
    folds = DEVELOPMENT_FOLD_IDS
    a = all(selected_counts[f] >= MIN_SELECTED_PER_VALIDATION_FOLD for f in folds)
    b = all(directional_hit_rates[f] > 0.50 for f in folds)
    c = all(wilson_lower_bounds[f] > 0.50 for f in folds)
    d = all(preferred_log_loss_by_fold[f] < naive_log_loss_by_fold[f] for f in folds)
    e = all(
        buy_pr_auc_by_fold[f] is not None and buy_pr_auc_by_fold[f] > buy_prevalence_by_fold[f]
        and sell_pr_auc_by_fold[f] is not None
        and sell_pr_auc_by_fold[f] > sell_prevalence_by_fold[f]
        for f in folds
    )
    f_ = not leakage_critical_fail

    criteria = {"A": a, "B": b, "C": c, "D": d, "E": e, "F": f_}

    if not a or not f_:
        disposition = "BLOCKED"
    elif b and c and d and e:
        disposition = "SUPPORTED_FOR_ECONOMIC_RESEARCH"
    else:
        disposition = "NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH"

    return DevelopmentGate(criteria=criteria, disposition=disposition)
