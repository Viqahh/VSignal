"""§16/§21/§22/§23 ranking rules and the predictive development gate —
frozen before any result is seen."""

from __future__ import annotations

from research.r2_model.selection import (
    FamilyCandidate,
    PolicyFoldResult,
    evaluate_development_gate,
    select_best_config,
    select_best_policy,
    select_preferred_family,
)


def test_hyperparameter_selection_primary_lowest_log_loss():
    means = {
        "R2_LR_C_0_1": {"log_loss": 0.9, "macro_pr_auc": 0.5, "balanced_accuracy": 0.5},
        "R2_LR_C_1": {"log_loss": 0.7, "macro_pr_auc": 0.6, "balanced_accuracy": 0.55},
        "R2_LR_C_10": {"log_loss": 0.8, "macro_pr_auc": 0.7, "balanced_accuracy": 0.6},
    }
    assert select_best_config(means) == "R2_LR_C_1"


def test_hyperparameter_selection_tiebreak_pr_auc_then_bal_acc_then_lexicographic():
    means = {
        "R2_LR_C_0_1": {"log_loss": 0.7, "macro_pr_auc": 0.6, "balanced_accuracy": 0.6},
        "R2_LR_C_1": {"log_loss": 0.7, "macro_pr_auc": 0.7, "balanced_accuracy": 0.5},
        "R2_LR_C_10": {"log_loss": 0.7, "macro_pr_auc": 0.7, "balanced_accuracy": 0.5},
    }
    # LR_C_1 and LR_C_10 tie on log_loss/pr_auc/bal_acc -> lexicographically earlier wins
    assert select_best_config(means) == "R2_LR_C_1"


def _pfr(policy_id, fold_id, selected_count, hit_rate, wilson_lb, contamination=0.1,
         retention=0.1, nominal=0.1, cutoff=0.5):
    return PolicyFoldResult(
        policy_id=policy_id, fold_id=fold_id, nominal_retention=nominal, train_cutoff=cutoff,
        selected={
            "selected_count": selected_count, "directional_hit_rate": hit_rate,
            "wilson_lower": wilson_lb, "NO_TRADE_contamination_rate": contamination,
            "actual_retention_rate": retention,
        },
    )


def test_policy_ineligible_below_min_sample_in_either_fold():
    results = {
        "TOP_05": [_pfr("TOP_05", "WF1", 999, 0.6, 0.55), _pfr("TOP_05", "WF2", 2000, 0.6, 0.55)],
        "TOP_10": [_pfr("TOP_10", "WF1", 1500, 0.55, 0.5), _pfr("TOP_10", "WF2", 1500, 0.55, 0.5)],
    }
    assert select_best_policy(results) == "TOP_10"


def test_policy_selection_returns_none_when_nothing_eligible():
    results = {
        "TOP_05": [_pfr("TOP_05", "WF1", 10, 0.6, 0.5), _pfr("TOP_05", "WF2", 10, 0.6, 0.5)],
    }
    assert select_best_policy(results) is None


def test_policy_selection_primary_worst_fold_hit_rate():
    results = {
        "TOP_05": [
            _pfr("TOP_05", "WF1", 1500, 0.51, 0.505), _pfr("TOP_05", "WF2", 1500, 0.70, 0.6),
        ],
        "TOP_10": [
            _pfr("TOP_10", "WF1", 1200, 0.60, 0.55), _pfr("TOP_10", "WF2", 1200, 0.60, 0.55),
        ],
    }
    # TOP_05 worst=0.51, TOP_10 worst=0.60 -> TOP_10 wins
    assert select_best_policy(results) == "TOP_10"


def test_family_selection_ranking_and_lr_tiebreak():
    lr = FamilyCandidate(
        family="MULTINOMIAL_LOGISTIC_REGRESSION", config_id="R2_LR_C_1", policy_id="TOP_10",
        worst_fold_hit_rate=0.55, mean_hit_rate=0.6, mean_wilson_lb=0.52, mean_contamination=0.1,
        mean_log_loss=0.8,
    )
    xgb = FamilyCandidate(
        family="XGBOOST_MULTICLASS", config_id="R2_XGB_D3_LR005", policy_id="TOP_10",
        worst_fold_hit_rate=0.55, mean_hit_rate=0.6, mean_wilson_lb=0.52, mean_contamination=0.1,
        mean_log_loss=0.8,
    )
    # exact tie on all criteria -> prefer LR
    assert select_preferred_family([lr, xgb]).family == "MULTINOMIAL_LOGISTIC_REGRESSION"

    xgb_better = FamilyCandidate(
        family="XGBOOST_MULTICLASS", config_id="R2_XGB_D3_LR005", policy_id="TOP_10",
        worst_fold_hit_rate=0.65, mean_hit_rate=0.7, mean_wilson_lb=0.6, mean_contamination=0.05,
        mean_log_loss=0.7,
    )
    assert select_preferred_family([lr, xgb_better]).family == "XGBOOST_MULTICLASS"


def _gate_kwargs(**overrides):
    kwargs = dict(
        selected_counts={"WF1": 1200, "WF2": 1300},
        directional_hit_rates={"WF1": 0.55, "WF2": 0.60},
        wilson_lower_bounds={"WF1": 0.51, "WF2": 0.55},
        preferred_log_loss_by_fold={"WF1": 0.8, "WF2": 0.75},
        naive_log_loss_by_fold={"WF1": 1.0, "WF2": 1.0},
        buy_pr_auc_by_fold={"WF1": 0.5, "WF2": 0.55},
        sell_pr_auc_by_fold={"WF1": 0.5, "WF2": 0.55},
        buy_prevalence_by_fold={"WF1": 0.47, "WF2": 0.47},
        sell_prevalence_by_fold={"WF1": 0.48, "WF2": 0.48},
        leakage_critical_fail=False,
    )
    kwargs.update(overrides)
    return kwargs


def test_development_gate_all_pass_supported():
    gate = evaluate_development_gate(**_gate_kwargs())
    assert gate.criteria == {"A": True, "B": True, "C": True, "D": True, "E": True, "F": True}
    assert gate.disposition == "SUPPORTED_FOR_ECONOMIC_RESEARCH"


def test_development_gate_low_hit_rate_not_supported():
    gate = evaluate_development_gate(
        **_gate_kwargs(directional_hit_rates={"WF1": 0.45, "WF2": 0.60})
    )
    assert gate.criteria["B"] is False
    assert gate.disposition == "NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH"


def test_development_gate_wilson_lb_fails():
    gate = evaluate_development_gate(
        **_gate_kwargs(wilson_lower_bounds={"WF1": 0.49, "WF2": 0.55})
    )
    assert gate.criteria["C"] is False
    assert gate.disposition == "NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH"


def test_development_gate_log_loss_not_better_than_naive_fails():
    gate = evaluate_development_gate(
        **_gate_kwargs(preferred_log_loss_by_fold={"WF1": 1.1, "WF2": 0.75})
    )
    assert gate.criteria["D"] is False
    assert gate.disposition == "NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH"


def test_development_gate_pr_auc_not_better_than_prevalence_fails():
    gate = evaluate_development_gate(
        **_gate_kwargs(buy_pr_auc_by_fold={"WF1": 0.4, "WF2": 0.55})
    )
    assert gate.criteria["E"] is False
    assert gate.disposition == "NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH"


def test_development_gate_leakage_critical_fail_blocks():
    gate = evaluate_development_gate(**_gate_kwargs(leakage_critical_fail=True))
    assert gate.criteria["F"] is False
    assert gate.disposition == "BLOCKED"


def test_development_gate_low_sample_blocks():
    gate = evaluate_development_gate(
        **_gate_kwargs(selected_counts={"WF1": 500, "WF2": 1300})
    )
    assert gate.criteria["A"] is False
    assert gate.disposition == "BLOCKED"
