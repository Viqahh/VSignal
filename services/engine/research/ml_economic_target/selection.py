"""Ranking rules (§16, §21, §22) and the development gate (§23) — frozen
before any result is seen; never re-ranked after inspecting outcomes.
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
    """Primary: lowest mean MAE. Tie-breaks: lowest mean RMSE, highest mean
    Spearman, lexicographically earlier config id."""

    def sort_key(config_id: str):
        m = mean_metrics_by_config[config_id]
        spearman = m["spearman"] if m["spearman"] is not None else float("-inf")
        return (m["mae"], m["rmse"], -spearman, config_id)

    return min(mean_metrics_by_config, key=sort_key)


# --------------------------------------------------------------------------- #
# §17-19 — retention-policy eligibility and §21 ranking within a family
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class PolicyFoldResult:
    policy_id: str
    fold_id: str
    nominal_retention: float
    train_cutoff: float
    selected_count: int
    actual_retention: str | None
    mean_spearman: float | None
    base: dict
    stress_medium: dict


def is_policy_eligible(fold_results: Sequence[PolicyFoldResult]) -> bool:
    return all(r.selected_count >= MIN_SELECTED_PER_VALIDATION_FOLD for r in fold_results)


def select_best_policy(
    results_by_policy: dict[str, list[PolicyFoldResult]],
) -> str | None:
    """Primary: highest worst-fold BASE net expectancy. Tie-breaks: higher
    mean STRESS_MEDIUM net expectancy, higher mean BASE net profit factor,
    higher mean Spearman, higher mean actual retention, smaller nominal
    retention percentage. Returns ``None`` if nothing is eligible."""
    eligible = {p: rs for p, rs in results_by_policy.items() if is_policy_eligible(rs)}
    if not eligible:
        return None

    def worst_fold_base_expectancy(rs: list[PolicyFoldResult]) -> Decimal:
        return min(_d(r.base["net_expectancy_r"]) for r in rs)

    def mean_stress(rs: list[PolicyFoldResult]) -> Decimal:
        values = [_d(r.stress_medium["net_expectancy_r"]) for r in rs]
        return sum(values, _D(0)) / _D(len(values))

    def mean_pf(rs: list[PolicyFoldResult]) -> Decimal:
        values = [
            _d(r.base["net_profit_factor"]) for r in rs if r.base["net_profit_factor"] is not None
        ]
        return sum(values, _D(0)) / _D(len(values)) if values else _D(0)

    def mean_spearman(rs: list[PolicyFoldResult]) -> Decimal:
        values = [_d(r.mean_spearman) for r in rs if r.mean_spearman is not None]
        return sum(values, _D(0)) / _D(len(values)) if values else _D(0)

    def mean_retention(rs: list[PolicyFoldResult]) -> Decimal:
        values = [_d(r.actual_retention) for r in rs if r.actual_retention is not None]
        return sum(values, _D(0)) / _D(len(values)) if values else _D(0)

    def sort_key(policy_id: str):
        rs = eligible[policy_id]
        nominal = rs[0].nominal_retention
        return (
            -worst_fold_base_expectancy(rs),
            -mean_stress(rs),
            -mean_pf(rs),
            -mean_spearman(rs),
            -mean_retention(rs),
            nominal,
        )

    return min(eligible, key=sort_key)


# --------------------------------------------------------------------------- #
# §22 — preferred economic model-family selection
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class EconomicFamilyCandidate:
    family: str  # "RIDGE_REGRESSION" | "XGBOOST_REGRESSION"
    config_id: str
    policy_id: str
    worst_fold_base_expectancy: Decimal
    mean_stress_medium_expectancy: Decimal
    mean_base_pf: Decimal
    mean_spearman: Decimal


def select_preferred_family(
    candidates: Sequence[EconomicFamilyCandidate],
) -> EconomicFamilyCandidate:
    """1. higher worst-fold BASE net expectancy; 2. higher mean STRESS_MEDIUM
    net expectancy; 3. higher mean BASE net profit factor; 4. higher mean
    Spearman; 5. exact tie -> prefer RIDGE_REGRESSION."""

    def sort_key(c: EconomicFamilyCandidate):
        is_ridge = 0 if c.family == "RIDGE_REGRESSION" else 1
        return (
            -c.worst_fold_base_expectancy,
            -c.mean_stress_medium_expectancy,
            -c.mean_base_pf,
            -c.mean_spearman,
            is_ridge,
        )

    return min(candidates, key=sort_key)


# --------------------------------------------------------------------------- #
# §23 — development gate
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
    spearman_by_fold: dict[str, float | None],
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
        spearman_by_fold[f] is not None and spearman_by_fold[f] > 0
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
