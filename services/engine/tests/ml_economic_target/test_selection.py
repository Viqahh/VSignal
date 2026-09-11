"""§16/§21/§22/§23 ranking rules and the development gate — frozen before
any result is seen."""

from __future__ import annotations

from decimal import Decimal

from research.ml_economic_target.selection import (
    EconomicFamilyCandidate,
    PolicyFoldResult,
    evaluate_development_gate,
    select_best_config,
    select_best_policy,
    select_preferred_family,
)


def test_hyperparameter_selection_primary_lowest_mae():
    means = {
        "RIDGE_A_0_1": {"mae": 0.50, "rmse": 0.6, "spearman": 0.2},
        "RIDGE_A_1": {"mae": 0.40, "rmse": 0.5, "spearman": 0.15},
        "RIDGE_A_10": {"mae": 0.45, "rmse": 0.4, "spearman": 0.1},
    }
    assert select_best_config(means) == "RIDGE_A_1"


def test_hyperparameter_selection_tiebreak_rmse_then_spearman_then_lexicographic():
    means = {
        "RIDGE_A_0_1": {"mae": 0.4, "rmse": 0.5, "spearman": 0.2},
        "RIDGE_A_1": {"mae": 0.4, "rmse": 0.4, "spearman": 0.1},
        "RIDGE_A_10": {"mae": 0.4, "rmse": 0.4, "spearman": 0.1},
    }
    assert select_best_config(means) == "RIDGE_A_1"


def _result(policy_id, fold_id, selected, base_exp, stress_exp, pf=1.5, retention="0.1",
            spearman=0.2, cutoff=0.05):
    return PolicyFoldResult(
        policy_id=policy_id, fold_id=fold_id, nominal_retention=0.10, train_cutoff=cutoff,
        selected_count=selected, actual_retention=retention, mean_spearman=spearman,
        base={"net_expectancy_r": str(base_exp), "net_profit_factor": str(pf)},
        stress_medium={"net_expectancy_r": str(stress_exp)},
    )


def test_policy_ineligible_below_min_sample_in_either_fold():
    results = {
        "TOP_05": [_result("TOP_05", "WF1", 999, "0.5", "0.3"),
                   _result("TOP_05", "WF2", 2000, "0.5", "0.3")],
        "TOP_10": [_result("TOP_10", "WF1", 1500, "0.2", "0.1"),
                   _result("TOP_10", "WF2", 1500, "0.1", "0.05")],
    }
    assert select_best_policy(results) == "TOP_10"  # TOP_05 ineligible: WF1 selected=999


def test_policy_selection_returns_none_when_nothing_eligible():
    results = {
        "TOP_05": [_result("TOP_05", "WF1", 10, "0.5", "0.3"),
                   _result("TOP_05", "WF2", 10, "0.5", "0.3")],
    }
    assert select_best_policy(results) is None


def test_policy_selection_primary_worst_fold_base_expectancy():
    results = {
        "TOP_05": [_result("TOP_05", "WF1", 1500, "0.10", "0.05"),
                   _result("TOP_05", "WF2", 1500, "0.30", "0.05")],
        "TOP_10": [_result("TOP_10", "WF1", 1200, "0.25", "0.05"),
                   _result("TOP_10", "WF2", 1200, "0.25", "0.05")],
    }
    # TOP_05: worst=min(0.10,0.30)=0.10 ; TOP_10: worst=0.25 -> TOP_10 wins
    assert select_best_policy(results) == "TOP_10"


def test_model_family_selection_ranking_and_ridge_tiebreak():
    ridge = EconomicFamilyCandidate(
        family="RIDGE_REGRESSION", config_id="RIDGE_A_1", policy_id="TOP_10",
        worst_fold_base_expectancy=Decimal("0.2"), mean_stress_medium_expectancy=Decimal("0.1"),
        mean_base_pf=Decimal("1.5"), mean_spearman=Decimal("0.3"),
    )
    xgbr = EconomicFamilyCandidate(
        family="XGBOOST_REGRESSION", config_id="XGBR_D3_LR005", policy_id="TOP_10",
        worst_fold_base_expectancy=Decimal("0.2"), mean_stress_medium_expectancy=Decimal("0.1"),
        mean_base_pf=Decimal("1.5"), mean_spearman=Decimal("0.3"),
    )
    # exact tie on all 4 criteria -> prefer Ridge Regression
    assert select_preferred_family([ridge, xgbr]).family == "RIDGE_REGRESSION"

    xgbr_better = EconomicFamilyCandidate(
        family="XGBOOST_REGRESSION", config_id="XGBR_D3_LR005", policy_id="TOP_10",
        worst_fold_base_expectancy=Decimal("0.5"), mean_stress_medium_expectancy=Decimal("0.1"),
        mean_base_pf=Decimal("1.5"), mean_spearman=Decimal("0.3"),
    )
    assert select_preferred_family([ridge, xgbr_better]).family == "XGBOOST_REGRESSION"


def _gm(exp, pf):
    return {"net_expectancy_r": str(exp), "net_profit_factor": str(pf)}


def test_development_gate_all_pass_supported():
    gate = evaluate_development_gate(
        selected_counts={"WF1": 1200, "WF2": 1300},
        base_by_fold={"WF1": _gm("0.2", "1.5"), "WF2": _gm("0.3", "1.6")},
        stress_medium_by_fold={"WF1": _gm("0.05", "1.1"), "WF2": _gm("0.1", "1.2")},
        spearman_by_fold={"WF1": 0.1, "WF2": 0.12},
        leakage_critical_fail=False,
    )
    assert gate.criteria == {"A": True, "B": True, "C": True, "D": True, "E": True, "F": True}
    assert gate.disposition == "SUPPORTED_FOR_INTERNAL_TEST"


def test_development_gate_negative_expectancy_not_supported():
    gate = evaluate_development_gate(
        selected_counts={"WF1": 1200, "WF2": 1300},
        base_by_fold={"WF1": _gm("-0.1", "0.8"), "WF2": _gm("0.3", "1.6")},
        stress_medium_by_fold={"WF1": _gm("0.05", "1.1"), "WF2": _gm("0.1", "1.2")},
        spearman_by_fold={"WF1": 0.1, "WF2": 0.12},
        leakage_critical_fail=False,
    )
    assert gate.criteria["B"] is False
    assert gate.disposition == "NOT_SUPPORTED_FOR_INTERNAL_TEST"


def test_development_gate_nonpositive_spearman_not_supported():
    gate = evaluate_development_gate(
        selected_counts={"WF1": 1200, "WF2": 1300},
        base_by_fold={"WF1": _gm("0.2", "1.5"), "WF2": _gm("0.3", "1.6")},
        stress_medium_by_fold={"WF1": _gm("0.05", "1.1"), "WF2": _gm("0.1", "1.2")},
        spearman_by_fold={"WF1": -0.02, "WF2": 0.12},
        leakage_critical_fail=False,
    )
    assert gate.criteria["E"] is False
    assert gate.disposition == "NOT_SUPPORTED_FOR_INTERNAL_TEST"


def test_development_gate_leakage_critical_fail_blocks():
    gate = evaluate_development_gate(
        selected_counts={"WF1": 1200, "WF2": 1300},
        base_by_fold={"WF1": _gm("0.2", "1.5"), "WF2": _gm("0.3", "1.6")},
        stress_medium_by_fold={"WF1": _gm("0.05", "1.1"), "WF2": _gm("0.1", "1.2")},
        spearman_by_fold={"WF1": 0.1, "WF2": 0.12},
        leakage_critical_fail=True,
    )
    assert gate.criteria["F"] is False
    assert gate.disposition == "BLOCKED"


def test_development_gate_low_sample_blocks():
    gate = evaluate_development_gate(
        selected_counts={"WF1": 500, "WF2": 1300},
        base_by_fold={"WF1": _gm("0.2", "1.5"), "WF2": _gm("0.3", "1.6")},
        stress_medium_by_fold={"WF1": _gm("0.05", "1.1"), "WF2": _gm("0.1", "1.2")},
        spearman_by_fold={"WF1": 0.1, "WF2": 0.12},
        leakage_critical_fail=False,
    )
    assert gate.criteria["A"] is False
    assert gate.disposition == "BLOCKED"
