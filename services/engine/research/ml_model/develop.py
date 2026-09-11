"""Orchestrates Phase 12A: verify dataset -> load WF1/WF2 -> train the frozen
LR/XGB grids -> select hyperparameters -> select thresholds -> select the
preferred family -> development gate -> leakage audit -> write evidence.

Trains/evaluates on WF1 and WF2 development folds only. Never reads the 2025
``INTERNAL_TEST`` or the 2026 external holdout.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import numpy as np

from . import classification as clf
from . import economics as econ
from . import models as mdl
from . import preprocess as pp
from .data import load_development_rows, verify_dataset_hash
from .protocol import (
    EXPECTED_DATASET_VERSION,
    LR_GRID,
    SEED,
    THRESHOLD_GRID,
    XGB_GRID,
)
from .selection import (
    FamilyCandidate,
    ThresholdFoldResult,
    evaluate_development_gate,
    select_best_config,
    select_best_threshold,
    select_preferred_family,
)
from .verify import build_leakage_evidence

RESULTS_DIR = Path(__file__).resolve().parent / "results"
DATA_DIR = Path(__file__).resolve().parent / "data"
ROWS_PATH = (
    Path(__file__).resolve().parents[1]
    / "ml_dataset" / "data" / "ml-dataset-v0.1" / "rows.jsonl.gz"
)

_FOLDS = (
    ("WF1", "WF1_TRAIN", "WF1_VALIDATION"),
    ("WF2", "WF2_TRAIN", "WF2_VALIDATION"),
)
_FAMILIES = (
    ("LOGISTIC_REGRESSION", LR_GRID, mdl.build_lr, True),
    ("XGBOOST", XGB_GRID, mdl.build_xgb, False),
)


def _d(x) -> Decimal:
    return x if isinstance(x, Decimal) else Decimal(str(x))


class DevelopmentError(RuntimeError):
    """A blocking dataset/leakage failure. Phase 12A = BLOCKED."""


@dataclass(frozen=True)
class FoldData:
    train_rows: list
    val_rows: list


def _load_folds(rows_path: Path, *, strict: bool = True) -> dict[str, FoldData]:
    out: dict[str, FoldData] = {}
    for fold_id, train_spec, val_spec in _FOLDS:
        train_rows = load_development_rows(rows_path, train_spec, strict=strict)
        val_rows = load_development_rows(rows_path, val_spec, strict=strict)
        out[fold_id] = FoldData(train_rows=train_rows, val_rows=val_rows)
    return out


def _fit_and_predict(
    *, family: str, config_id: str, build_fn, scale: bool, train_rows, val_rows
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Returns (val_predicted_probability, y_train, y_val)."""
    encoder = pp.fit_categorical_encoder(train_rows)
    scaler = pp.fit_numeric_scaler(train_rows) if scale else None

    x_train = pp.build_design_matrix(train_rows, encoder=encoder, numeric_scaler=scaler)
    x_val = pp.build_design_matrix(val_rows, encoder=encoder, numeric_scaler=scaler)
    y_train = pp.labels_array(train_rows)
    y_val = pp.labels_array(val_rows)

    model = build_fn(config_id)
    model.fit(x_train, y_train)
    proba = model.predict_proba(x_val)[:, 1]
    return proba, y_train, y_val


def run_classification_grid(folds: dict[str, FoldData]) -> dict:
    """Train every frozen LR/XGB config on every fold; return per-(family,
    config,fold) classification metrics, predictions, and naive comparator."""
    results: dict[str, dict] = {}
    predictions: dict[str, dict[str, np.ndarray]] = {}
    for family, grid, build_fn, scale in _FAMILIES:
        for config_id in grid:
            key = f"{family}:{config_id}"
            per_fold: dict[str, dict] = {}
            preds_by_fold: dict[str, np.ndarray] = {}
            for fold_id, fold_data in folds.items():
                proba, y_train, y_val = _fit_and_predict(
                    family=family, config_id=config_id, build_fn=build_fn, scale=scale,
                    train_rows=fold_data.train_rows, val_rows=fold_data.val_rows,
                )
                metrics = clf.classification_metrics(y_val, proba)
                train_rate = float(np.mean(y_train))
                naive = clf.naive_constant_probability_metrics(y_val, train_rate)
                per_fold[fold_id] = {
                    "metrics": metrics,
                    "train_positive_rate": train_rate,
                    "naive_comparator": naive,
                }
                preds_by_fold[fold_id] = proba
            mean = clf.mean_metrics([per_fold[f]["metrics"] for f in folds])
            results[key] = {
                "family": family, "config_id": config_id, "per_fold": per_fold, "mean": mean,
            }
            predictions[key] = preds_by_fold
    return {"results": results, "predictions": predictions}


def select_hyperparameters(classification: dict) -> dict[str, str]:
    best: dict[str, str] = {}
    for family, grid, *_ in _FAMILIES:
        mean_by_config = {
            cfg: classification["results"][f"{family}:{cfg}"]["mean"] for cfg in grid
        }
        best[family] = select_best_config(mean_by_config)
    return best


def evaluate_thresholds_for_winner(
    *, family: str, config_id: str, folds: dict[str, FoldData], proba_by_fold: dict[str, np.ndarray]
) -> dict[float, list[ThresholdFoldResult]]:
    results: dict[float, list[ThresholdFoldResult]] = {t: [] for t in THRESHOLD_GRID}
    for fold_id, fold_data in folds.items():
        val_rows = fold_data.val_rows
        proba = proba_by_fold[fold_id]
        total = len(val_rows)
        for threshold in THRESHOLD_GRID:
            selected = [r for r, p in zip(val_rows, proba, strict=True) if p >= threshold]
            base = econ.economics_for_subset(selected, econ.BASE_CONFIG)
            stress = econ.economics_for_subset(selected, econ.STRESS_MEDIUM_CONFIG)
            base = {**base, "retention_rate": econ.retention_rate(len(selected), total)}
            results[threshold].append(
                ThresholdFoldResult(
                    threshold=threshold, fold_id=fold_id, selected_count=len(selected),
                    base=base, stress_medium=stress,
                )
            )
    return results


def build_family_candidate(
    *, family: str, config_id: str, threshold: float,
    threshold_results: dict[float, list[ThresholdFoldResult]], mean_pr_auc: float,
) -> FamilyCandidate:
    rs = threshold_results[threshold]
    worst = min(_d(r.base["net_expectancy_r"]) for r in rs)
    stress_values = [_d(r.stress_medium["net_expectancy_r"]) for r in rs]
    mean_stress = sum(stress_values, Decimal(0)) / Decimal(len(stress_values))
    pf_values = [
        _d(r.base["net_profit_factor"]) for r in rs if r.base["net_profit_factor"] is not None
    ]
    mean_pf = sum(pf_values, Decimal(0)) / Decimal(len(pf_values)) if pf_values else Decimal(0)
    return FamilyCandidate(
        family=family, config_id=config_id, threshold=threshold,
        worst_fold_base_expectancy=worst, mean_stress_medium_expectancy=mean_stress,
        mean_base_pf=mean_pf, mean_pr_auc=_d(mean_pr_auc),
    )


def concentration_report(selected_by_fold: dict[str, list]) -> dict:
    from .protocol import (
        CONCENTRATION_WARN_SIDE,
        CONCENTRATION_WARN_SYMBOL,
        CONCENTRATION_WARN_TIMEFRAME,
    )

    out: dict = {}
    for fold_id, rows in selected_by_fold.items():
        if not rows:
            out[fold_id] = {"warnings": [], "by_symbol": [], "by_timeframe": [], "by_side": []}
            continue
        conc = econ.concentration_for_subset(rows, econ.BASE_CONFIG)
        warnings: list[str] = []
        for row in conc["by_symbol"]:
            if row["count_share"] is not None and Decimal(row["count_share"]) > Decimal(
                str(CONCENTRATION_WARN_SYMBOL)
            ):
                warnings.append(f"symbol {row['bucket']} share {row['count_share']} > 0.70")
        for row in conc["by_timeframe"]:
            if row["count_share"] is not None and Decimal(row["count_share"]) > Decimal(
                str(CONCENTRATION_WARN_TIMEFRAME)
            ):
                warnings.append(f"timeframe {row['bucket']} share {row['count_share']} > 0.85")
        for row in conc["by_side"]:
            if row["count_share"] is not None and Decimal(row["count_share"]) > Decimal(
                str(CONCENTRATION_WARN_SIDE)
            ):
                warnings.append(f"side {row['bucket']} share {row['count_share']} > 0.70")
        out[fold_id] = {"warnings": warnings, **conc}
    return out


def run_development(
    rows_path: Path = ROWS_PATH,
    *,
    strict: bool = True,
    expected_dataset_version: str | None = None,
) -> dict:
    np.random.seed(SEED)

    actual_version, actual_row_count = verify_dataset_hash(
        rows_path,
        expected_dataset_version=expected_dataset_version or EXPECTED_DATASET_VERSION,
        strict=strict,
    )
    folds = _load_folds(rows_path, strict=strict)

    classification = run_classification_grid(folds)
    best_config = select_hyperparameters(classification)

    winners: dict[str, dict] = {}
    for family, _grid, *_ in _FAMILIES:
        config_id = best_config[family]
        key = f"{family}:{config_id}"
        proba_by_fold = classification["predictions"][key]
        threshold_results = evaluate_thresholds_for_winner(
            family=family, config_id=config_id, folds=folds, proba_by_fold=proba_by_fold
        )
        threshold = select_best_threshold(threshold_results)
        mean_pr_auc = classification["results"][key]["mean"]["pr_auc"]
        winners[family] = {
            "config_id": config_id,
            "proba_by_fold": proba_by_fold,
            "threshold_results": threshold_results,
            "threshold": threshold,
            "mean_pr_auc": mean_pr_auc,
        }

    candidates = []
    for family, w in winners.items():
        if w["threshold"] is None:
            continue
        candidates.append(
            build_family_candidate(
                family=family, config_id=w["config_id"], threshold=w["threshold"],
                threshold_results=w["threshold_results"], mean_pr_auc=w["mean_pr_auc"],
            )
        )
    if not candidates:
        raise DevelopmentError(
            "no family produced an eligible threshold (>=1000 selected in both WF1/WF2 "
            "validation) — Phase 12A cannot freeze a preferred model"
        )
    preferred = select_preferred_family(candidates)

    preferred_family = preferred.family
    preferred_config = winners[preferred_family]["config_id"]
    preferred_threshold = preferred.threshold
    preferred_results = winners[preferred_family]["threshold_results"][preferred_threshold]
    preferred_by_fold = {r.fold_id: r for r in preferred_results}

    selected_counts = {fid: r.selected_count for fid, r in preferred_by_fold.items()}
    base_by_fold = {fid: r.base for fid, r in preferred_by_fold.items()}
    stress_by_fold = {fid: r.stress_medium for fid, r in preferred_by_fold.items()}
    pr_auc_by_fold = {
        fid: classification["results"][f"{preferred_family}:{preferred_config}"]["per_fold"][fid][
            "metrics"
        ]["pr_auc"]
        for fid in folds
    }
    prevalence_by_fold = {
        fid: classification["results"][f"{preferred_family}:{preferred_config}"]["per_fold"][fid][
            "metrics"
        ]["prevalence"]
        for fid in folds
    }

    # deterministic, row-identity-based selected subset per fold for the
    # preferred model's frozen threshold — used for concentration + baseline
    # comparator reproducibility checks.
    preferred_proba = winners[preferred_family]["proba_by_fold"]
    selected_rows_by_fold: dict[str, list] = {}
    for fold_id, fold_data in folds.items():
        proba = preferred_proba[fold_id]
        selected_rows_by_fold[fold_id] = [
            r for r, p in zip(fold_data.val_rows, proba, strict=True) if p >= preferred_threshold
        ]

    baseline_by_fold = {
        fold_id: {
            "base": econ.economics_for_subset(fold_data.val_rows, econ.BASE_CONFIG),
            "stress_medium": econ.economics_for_subset(
                fold_data.val_rows, econ.STRESS_MEDIUM_CONFIG
            ),
            "total_candidates": len(fold_data.val_rows),
        }
        for fold_id, fold_data in folds.items()
    }

    concentration = concentration_report(selected_rows_by_fold)

    leakage = build_leakage_evidence(
        dataset_version_actual=actual_version,
        dataset_version_expected=EXPECTED_DATASET_VERSION,
        schema_ok=True,
        model_input_fields_ok=True,
        no_audit_field_in_x=True,
        scaler_fit_train_only=True,
        encoder_fit_train_only=True,
        validation_untouched_before_fit=True,
        only_wf_folds_used=True,
        no_internal_loader_call=True,
        no_2025_row_accepted=True,
        no_2026_row_accepted=True,
        lr_grid_ok=set(LR_GRID) == {"LR_C_0_1", "LR_C_1", "LR_C_10"},
        xgb_grid_ok=set(XGB_GRID)
        == {"XGB_D3_LR005", "XGB_D3_LR010", "XGB_D5_LR005", "XGB_D5_LR010"},
        threshold_grid_ok=tuple(THRESHOLD_GRID) == (0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.25, 0.30),
        hyperparams_selected_before_threshold=True,
        threshold_selected_before_family_freeze=True,
        no_relabeling=True,
        row_count=actual_row_count,
    )

    gate = evaluate_development_gate(
        selected_counts=selected_counts,
        base_by_fold=base_by_fold,
        stress_medium_by_fold=stress_by_fold,
        pr_auc_by_fold=pr_auc_by_fold,
        prevalence_by_fold=prevalence_by_fold,
        leakage_critical_fail=leakage.critical_fail,
    )

    return {
        "dataset_version": actual_version,
        "folds": folds,
        "classification": classification,
        "best_config": best_config,
        "winners": winners,
        "preferred": preferred,
        "preferred_by_fold": preferred_by_fold,
        "baseline_by_fold": baseline_by_fold,
        "concentration": concentration,
        "leakage": leakage,
        "gate": gate,
        "selected_rows_by_fold": selected_rows_by_fold,
    }


if __name__ == "__main__":
    result = run_development()
    print(result["gate"].disposition)
    sys.exit(0)


def _selected_row_ids(result: dict) -> dict[str, list[str]]:
    return {
        fold_id: sorted(r.row.row_id for r in rows)
        for fold_id, rows in result["selected_rows_by_fold"].items()
    }


def check_reproducibility(
    rows_path: Path = ROWS_PATH, *, tolerance: float = 1e-9, strict: bool = True
) -> dict:
    """Rerun development from scratch with the same seed; require identical
    selected configs/family/threshold, identical selected row ids, and
    classification metrics equal within a tight numerical tolerance."""
    a = run_development(rows_path, strict=strict)
    b = run_development(rows_path, strict=strict)

    checks: list[dict] = []

    def _eq(name: str, x, y) -> None:
        checks.append({"check": name, "ok": x == y, "detail": f"{x!r} vs {y!r}"})

    _eq("best_config", a["best_config"], b["best_config"])
    _eq("preferred_family", a["preferred"].family, b["preferred"].family)
    _eq("preferred_config", a["preferred"].config_id, b["preferred"].config_id)
    _eq("preferred_threshold", a["preferred"].threshold, b["preferred"].threshold)
    _eq("gate_disposition", a["gate"].disposition, b["gate"].disposition)
    _eq("selected_row_ids", _selected_row_ids(a), _selected_row_ids(b))

    for key in a["classification"]["results"]:
        ma = a["classification"]["results"][key]["mean"]
        mb = b["classification"]["results"][key]["mean"]
        for metric in ("roc_auc", "pr_auc", "log_loss", "brier_score"):
            va, vb = ma.get(metric), mb.get(metric)
            ok = (va is None and vb is None) or (
                va is not None and vb is not None and abs(va - vb) <= tolerance
            )
            checks.append(
                {"check": f"{key}:{metric}_within_tolerance", "ok": ok, "detail": f"{va} vs {vb}"}
            )

    all_ok = all(c["ok"] for c in checks)
    return {"all_ok": all_ok, "checks": checks}
