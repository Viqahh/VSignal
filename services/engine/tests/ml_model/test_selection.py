"""§16/§22/§23/§24 ranking rules and the development gate — frozen before
any result is seen."""

from __future__ import annotations

from decimal import Decimal

from research.ml_model.selection import (
    FamilyCandidate,
    ThresholdFoldResult,
    evaluate_development_gate,
    select_best_config,
    select_best_threshold,
    select_preferred_family,
)


def test_hyperparameter_selection_primary_pr_auc():
    means = {
        "LR_C_0_1": {"pr_auc": 0.50, "log_loss": 0.6, "brier_score": 0.2},
        "LR_C_1": {"pr_auc": 0.60, "log_loss": 0.5, "brier_score": 0.15},
        "LR_C_10": {"pr_auc": 0.55, "log_loss": 0.4, "brier_score": 0.1},
    }
    assert select_best_config(means) == "LR_C_1"


def test_hyperparameter_selection_tiebreak_log_loss_then_brier_then_lexicographic():
    means = {
        "LR_C_0_1": {"pr_auc": 0.6, "log_loss": 0.5, "brier_score": 0.2},
        "LR_C_1": {"pr_auc": 0.6, "log_loss": 0.4, "brier_score": 0.1},
        "LR_C_10": {"pr_auc": 0.6, "log_loss": 0.4, "brier_score": 0.1},
    }
    # LR_C_1 and LR_C_10 tie on pr_auc/log_loss/brier -> lexicographically earlier wins
    assert select_best_config(means) == "LR_C_1"


def _result(threshold, fold_id, selected, base_exp, stress_exp, pf=1.5, retention="0.1"):
    return ThresholdFoldResult(
        threshold=threshold, fold_id=fold_id, selected_count=selected,
        base={"net_expectancy_r": str(base_exp), "net_profit_factor": str(pf),
              "retention_rate": retention},
        stress_medium={"net_expectancy_r": str(stress_exp)},
    )


def test_threshold_ineligible_below_min_sample_in_either_fold():
    results = {
        0.10: [_result(0.10, "WF1", 999, "0.5", "0.3"), _result(0.10, "WF2", 2000, "0.5", "0.3")],
        0.20: [_result(0.20, "WF1", 1500, "0.2", "0.1"), _result(0.20, "WF2", 1500, "0.1", "0.05")],
    }
    best = select_best_threshold(results)
    assert best == 0.20  # 0.10 is ineligible (WF1 selected=999 < 1000)


def test_threshold_selection_returns_none_when_nothing_eligible():
    results = {
        0.10: [_result(0.10, "WF1", 10, "0.5", "0.3"), _result(0.10, "WF2", 10, "0.5", "0.3")],
    }
    assert select_best_threshold(results) is None


def test_threshold_selection_primary_worst_fold_base_expectancy():
    results = {
        0.10: [
            _result(0.10, "WF1", 1500, "0.10", "0.05"), _result(0.10, "WF2", 1500, "0.30", "0.05"),
        ],
        0.20: [
            _result(0.20, "WF1", 1200, "0.25", "0.05"), _result(0.20, "WF2", 1200, "0.25", "0.05"),
        ],
    }
    # 0.10: worst=min(0.10,0.30)=0.10 ; 0.20: worst=min(0.25,0.25)=0.25 -> 0.20 wins
    assert select_best_threshold(results) == 0.20


def test_threshold_selection_tiebreak_stress_medium_then_pf_then_retention_then_lower_threshold():
    results = {
        0.10: [_result(0.10, "WF1", 1500, "0.20", "0.10", pf=2.0, retention="0.3"),
               _result(0.10, "WF2", 1500, "0.20", "0.10", pf=2.0, retention="0.3")],
        0.20: [_result(0.20, "WF1", 1200, "0.20", "0.05", pf=1.5, retention="0.1"),
               _result(0.20, "WF2", 1200, "0.20", "0.05", pf=1.5, retention="0.1")],
    }
    # tied worst-fold base expectancy (0.20 both); 0.10 has higher stress_medium -> wins
    assert select_best_threshold(results) == 0.10


def test_model_family_selection_ranking_and_lr_tiebreak():
    lr = FamilyCandidate(
        family="LOGISTIC_REGRESSION", config_id="LR_C_1", threshold=0.2,
        worst_fold_base_expectancy=Decimal("0.2"), mean_stress_medium_expectancy=Decimal("0.1"),
        mean_base_pf=Decimal("1.5"), mean_pr_auc=Decimal("0.5"),
    )
    xgb = FamilyCandidate(
        family="XGBOOST", config_id="XGB_D3_LR005", threshold=0.2,
        worst_fold_base_expectancy=Decimal("0.2"), mean_stress_medium_expectancy=Decimal("0.1"),
        mean_base_pf=Decimal("1.5"), mean_pr_auc=Decimal("0.5"),
    )
    # exact tie on all 4 criteria -> prefer Logistic Regression
    assert select_preferred_family([lr, xgb]).family == "LOGISTIC_REGRESSION"

    xgb_better = FamilyCandidate(
        family="XGBOOST", config_id="XGB_D3_LR005", threshold=0.2,
        worst_fold_base_expectancy=Decimal("0.5"), mean_stress_medium_expectancy=Decimal("0.1"),
        mean_base_pf=Decimal("1.5"), mean_pr_auc=Decimal("0.5"),
    )
    assert select_preferred_family([lr, xgb_better]).family == "XGBOOST"


def _gm(exp, pf):
    return {"net_expectancy_r": str(exp), "net_profit_factor": str(pf)}


def test_development_gate_all_pass_supported():
    gate = evaluate_development_gate(
        selected_counts={"WF1": 1200, "WF2": 1300},
        base_by_fold={"WF1": _gm("0.2", "1.5"), "WF2": _gm("0.3", "1.6")},
        stress_medium_by_fold={"WF1": _gm("0.05", "1.1"), "WF2": _gm("0.1", "1.2")},
        pr_auc_by_fold={"WF1": 0.3, "WF2": 0.35},
        prevalence_by_fold={"WF1": 0.12, "WF2": 0.12},
        leakage_critical_fail=False,
    )
    assert gate.criteria == {"A": True, "B": True, "C": True, "D": True, "E": True, "F": True}
    assert gate.disposition == "SUPPORTED_FOR_INTERNAL_TEST"


def test_development_gate_negative_expectancy_not_supported():
    gate = evaluate_development_gate(
        selected_counts={"WF1": 1200, "WF2": 1300},
        base_by_fold={"WF1": _gm("-0.1", "0.8"), "WF2": _gm("0.3", "1.6")},
        stress_medium_by_fold={"WF1": _gm("0.05", "1.1"), "WF2": _gm("0.1", "1.2")},
        pr_auc_by_fold={"WF1": 0.3, "WF2": 0.35},
        prevalence_by_fold={"WF1": 0.12, "WF2": 0.12},
        leakage_critical_fail=False,
    )
    assert gate.criteria["B"] is False
    assert gate.disposition == "NOT_SUPPORTED_FOR_INTERNAL_TEST"


def test_development_gate_leakage_critical_fail_blocks():
    gate = evaluate_development_gate(
        selected_counts={"WF1": 1200, "WF2": 1300},
        base_by_fold={"WF1": _gm("0.2", "1.5"), "WF2": _gm("0.3", "1.6")},
        stress_medium_by_fold={"WF1": _gm("0.05", "1.1"), "WF2": _gm("0.1", "1.2")},
        pr_auc_by_fold={"WF1": 0.3, "WF2": 0.35},
        prevalence_by_fold={"WF1": 0.12, "WF2": 0.12},
        leakage_critical_fail=True,
    )
    assert gate.criteria["F"] is False
    assert gate.disposition == "BLOCKED"


def test_development_gate_low_sample_blocks():
    gate = evaluate_development_gate(
        selected_counts={"WF1": 500, "WF2": 1300},
        base_by_fold={"WF1": _gm("0.2", "1.5"), "WF2": _gm("0.3", "1.6")},
        stress_medium_by_fold={"WF1": _gm("0.05", "1.1"), "WF2": _gm("0.1", "1.2")},
        pr_auc_by_fold={"WF1": 0.3, "WF2": 0.35},
        prevalence_by_fold={"WF1": 0.12, "WF2": 0.12},
        leakage_critical_fail=False,
    )
    assert gate.criteria["A"] is False
    assert gate.disposition == "BLOCKED"
