"""Orchestrates Phase 12R: verify dataset+dependencies -> load WF1/WF2 ->
target distribution + alignment diagnosis -> train the frozen Ridge/XGBR
grids -> select hyperparameters -> fit TRAIN-only retention cutoffs ->
select retention policy -> select preferred family -> development gate ->
leakage audit -> write evidence.

Trains/evaluates on WF1 and WF2 development folds only. Never reads 2025
model-performance or the 2026 external holdout.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import numpy as np

from research.ml_dataset.loader import ModelInputRow

from . import economics as econ
from . import models as mdl
from . import preprocess as pp
from . import regression as reg
from .data import load_development_rows, old_label_array, targets_float64, verify_dataset_hash
from .protocol import (
    RETENTION_POLICIES,
    RIDGE_GRID,
    SEED,
    XGBR_GRID,
    verify_dependency_versions,
)
from .selection import (
    EconomicFamilyCandidate,
    PolicyFoldResult,
    evaluate_development_gate,
    select_best_config,
    select_best_policy,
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
    ("RIDGE_REGRESSION", RIDGE_GRID, mdl.build_ridge, True),
    ("XGBOOST_REGRESSION", XGBR_GRID, mdl.build_xgbr, False),
)


def _d(x) -> Decimal:
    return x if isinstance(x, Decimal) else Decimal(str(x))


class DevelopmentError(RuntimeError):
    """A blocking dataset/dependency/leakage failure. Phase 12R = BLOCKED."""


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


def _development_universe(folds: dict[str, FoldData]) -> list[ModelInputRow]:
    """WF2_TRAIN ∪ WF2_VALIDATION spans exactly [2022-01-01, 2025-01-01) with
    no overlap — the complete, deduplicated development row set, used only
    for the descriptive target-distribution and alignment-diagnosis reports
    (never for model fitting or economics, which stay strictly fold-scoped)."""
    return list(folds["WF2"].train_rows) + list(folds["WF2"].val_rows)


# --------------------------------------------------------------------------- #
# §27 — target distribution (development data only)
# --------------------------------------------------------------------------- #

def _distribution_stats(rows: list[ModelInputRow]) -> dict:
    if not rows:
        return {"count": 0}
    values = targets_float64(rows)
    positive = int(np.sum(values > 0))
    return {
        "count": int(len(values)),
        "mean": float(np.mean(values)),
        "median": float(np.median(values)),
        "std": float(np.std(values)),
        "p05": float(np.quantile(values, 0.05)),
        "p25": float(np.quantile(values, 0.25)),
        "p75": float(np.quantile(values, 0.75)),
        "p95": float(np.quantile(values, 0.95)),
        "positive_net_r_count": positive,
        "positive_net_r_rate": positive / len(values),
    }


def build_target_distribution(folds: dict[str, FoldData]) -> dict:
    universe = _development_universe(folds)
    by_fold = {
        "WF1": _distribution_stats(list(folds["WF1"].train_rows) + list(folds["WF1"].val_rows)),
        "WF2": _distribution_stats(universe),
    }

    def _group(key) -> dict:
        buckets: dict[str, list[ModelInputRow]] = {}
        for r in universe:
            buckets.setdefault(key(r), []).append(r)
        return {k: _distribution_stats(v) for k, v in sorted(buckets.items())}

    return {
        "overall": _distribution_stats(universe),
        "by_fold": by_fold,
        "by_symbol": _group(lambda r: r.row.symbol),
        "by_timeframe": _group(lambda r: r.row.timeframe),
        "by_side": _group(lambda r: r.row.side),
    }


# --------------------------------------------------------------------------- #
# §28 — target-alignment diagnosis (development data only, descriptive)
# --------------------------------------------------------------------------- #

def build_target_alignment_diagnosis(folds: dict[str, FoldData]) -> dict:
    universe = _development_universe(folds)
    old_labels = old_label_array(universe)
    values = targets_float64(universe)

    positive_mask = old_labels == 1
    negative_mask = old_labels == 0

    by_resolution: dict[str, dict] = {}
    for outcome in ("WIN", "LOSS", "EXPIRED"):
        subset = [r for r in universe if r.row.tp1_outcome == outcome]
        by_resolution[outcome] = _distribution_stats(subset)

    old_positive_nonpositive = int(np.sum(values[positive_mask] <= 0)) if positive_mask.any() else 0
    old_negative_positive = int(np.sum(values[negative_mask] > 0)) if negative_mask.any() else 0

    return {
        "mean_base_net_r_when_old_label_positive": (
            float(np.mean(values[positive_mask])) if positive_mask.any() else None
        ),
        "mean_base_net_r_when_old_label_negative": (
            float(np.mean(values[negative_mask])) if negative_mask.any() else None
        ),
        "distribution_by_tp1_resolution": by_resolution,
        "old_positive_count": int(positive_mask.sum()),
        "old_negative_count": int(negative_mask.sum()),
        "fraction_old_positive_with_net_r_le_0": (
            old_positive_nonpositive / int(positive_mask.sum()) if positive_mask.any() else None
        ),
        "fraction_old_negative_with_net_r_gt_0": (
            old_negative_positive / int(negative_mask.sum()) if negative_mask.any() else None
        ),
    }


# --------------------------------------------------------------------------- #
# Regression grid
# --------------------------------------------------------------------------- #

def _fit_and_predict(
    *, config_id: str, build_fn, scale: bool, train_rows, val_rows
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Returns (train_pred, val_pred, y_train, y_val)."""
    encoder = pp.fit_categorical_encoder(train_rows)
    scaler = pp.fit_numeric_scaler(train_rows) if scale else None

    x_train = pp.build_design_matrix(train_rows, encoder=encoder, numeric_scaler=scaler)
    x_val = pp.build_design_matrix(val_rows, encoder=encoder, numeric_scaler=scaler)
    y_train = targets_float64(train_rows)
    y_val = targets_float64(val_rows)

    model = build_fn(config_id)
    model.fit(x_train, y_train)
    train_pred = model.predict(x_train)
    val_pred = model.predict(x_val)
    return train_pred, val_pred, y_train, y_val


def run_regression_grid(folds: dict[str, FoldData]) -> dict:
    results: dict[str, dict] = {}
    predictions: dict[str, dict[str, dict[str, np.ndarray]]] = {}
    for family, grid, build_fn, scale in _FAMILIES:
        for config_id in grid:
            key = f"{family}:{config_id}"
            per_fold: dict[str, dict] = {}
            preds_by_fold: dict[str, dict[str, np.ndarray]] = {}
            for fold_id, fold_data in folds.items():
                train_pred, val_pred, y_train, y_val = _fit_and_predict(
                    config_id=config_id, build_fn=build_fn, scale=scale,
                    train_rows=fold_data.train_rows, val_rows=fold_data.val_rows,
                )
                metrics = reg.regression_metrics(y_val, val_pred)
                train_mean = float(np.mean(y_train))
                naive = reg.naive_mean_comparator_metrics(y_val, train_mean)
                per_fold[fold_id] = {
                    "metrics": metrics, "train_mean": train_mean, "naive_comparator": naive,
                }
                preds_by_fold[fold_id] = {"train": train_pred, "val": val_pred}
            mean = reg.mean_metrics([per_fold[f]["metrics"] for f in folds])
            results[key] = {
                "family": family, "config_id": config_id, "per_fold": per_fold, "mean": mean,
            }
            predictions[key] = preds_by_fold
    return {"results": results, "predictions": predictions}


def select_hyperparameters(regression: dict) -> dict[str, str]:
    best: dict[str, str] = {}
    for family, grid, *_ in _FAMILIES:
        mean_by_config = {
            cfg: regression["results"][f"{family}:{cfg}"]["mean"] for cfg in grid
        }
        best[family] = select_best_config(mean_by_config)
    return best


# --------------------------------------------------------------------------- #
# Retention (filter-policy) evaluation
# --------------------------------------------------------------------------- #

def evaluate_policies_for_winner(
    *, folds: dict[str, FoldData], preds_by_fold: dict[str, dict[str, np.ndarray]],
    per_fold_metrics: dict[str, dict],
) -> dict[str, list[PolicyFoldResult]]:
    results: dict[str, list[PolicyFoldResult]] = {p: [] for p in RETENTION_POLICIES}
    for fold_id, fold_data in folds.items():
        train_pred = preds_by_fold[fold_id]["train"]
        val_pred = preds_by_fold[fold_id]["val"]
        val_rows = fold_data.val_rows
        total = len(val_rows)
        fold_spearman = per_fold_metrics[fold_id]["metrics"]["spearman"]
        for policy_id, fraction in RETENTION_POLICIES.items():
            cutoff = float(np.quantile(train_pred, 1 - fraction, method="higher"))
            selected = [r for r, p in zip(val_rows, val_pred, strict=True) if p >= cutoff]
            base = econ.economics_for_subset(selected, econ.BASE_CONFIG)
            stress = econ.economics_for_subset(selected, econ.STRESS_MEDIUM_CONFIG)
            actual_retention = econ.retention_rate(len(selected), total)
            results[policy_id].append(
                PolicyFoldResult(
                    policy_id=policy_id, fold_id=fold_id, nominal_retention=fraction,
                    train_cutoff=cutoff, selected_count=len(selected),
                    actual_retention=actual_retention, mean_spearman=fold_spearman,
                    base=base, stress_medium=stress,
                )
            )
    return results


def build_family_candidate(
    *, family: str, config_id: str, policy_id: str,
    policy_results: dict[str, list[PolicyFoldResult]], mean_spearman: float,
) -> EconomicFamilyCandidate:
    rs = policy_results[policy_id]
    worst = min(_d(r.base["net_expectancy_r"]) for r in rs)
    stress_values = [_d(r.stress_medium["net_expectancy_r"]) for r in rs]
    mean_stress = sum(stress_values, Decimal(0)) / Decimal(len(stress_values))
    pf_values = [
        _d(r.base["net_profit_factor"]) for r in rs if r.base["net_profit_factor"] is not None
    ]
    mean_pf = sum(pf_values, Decimal(0)) / Decimal(len(pf_values)) if pf_values else Decimal(0)
    return EconomicFamilyCandidate(
        family=family, config_id=config_id, policy_id=policy_id,
        worst_fold_base_expectancy=worst, mean_stress_medium_expectancy=mean_stress,
        mean_base_pf=mean_pf, mean_spearman=_d(mean_spearman if mean_spearman is not None else 0),
    )


# --------------------------------------------------------------------------- #
# Comparators
# --------------------------------------------------------------------------- #

def _phase12a_comparator(results_dir: Path | None = None) -> dict | None:
    """Descriptive only (§20 Comparator B) — read directly from the
    committed, accepted Phase 12A evidence; never recomputed, never used to
    alter the Phase 12R grid."""
    path = (
        results_dir or (Path(__file__).resolve().parents[1] / "ml_model" / "results")
    ) / "MODEL_FAMILY_SELECTION.json"
    if not path.exists():  # pragma: no cover - defensive
        return None
    import json

    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- #
# Top-level orchestration
# --------------------------------------------------------------------------- #

def run_development(
    rows_path: Path = ROWS_PATH,
    *,
    strict: bool = True,
    expected_dataset_version: str | None = None,
) -> dict:
    from .protocol import EXPECTED_DATASET_VERSION

    np.random.seed(SEED)

    verify_dependency_versions()
    actual_version, actual_row_count = verify_dataset_hash(
        rows_path,
        expected_dataset_version=expected_dataset_version or EXPECTED_DATASET_VERSION,
        strict=strict,
    )
    folds = _load_folds(rows_path, strict=strict)

    target_distribution = build_target_distribution(folds)
    target_alignment = build_target_alignment_diagnosis(folds)

    regression = run_regression_grid(folds)
    best_config = select_hyperparameters(regression)

    winners: dict[str, dict] = {}
    for family, _grid, *_ in _FAMILIES:
        config_id = best_config[family]
        key = f"{family}:{config_id}"
        preds_by_fold = regression["predictions"][key]
        per_fold_metrics = regression["results"][key]["per_fold"]
        policy_results = evaluate_policies_for_winner(
            folds=folds, preds_by_fold=preds_by_fold, per_fold_metrics=per_fold_metrics,
        )
        policy_id = select_best_policy(policy_results)
        mean_spearman = regression["results"][key]["mean"]["spearman"]
        winners[family] = {
            "config_id": config_id, "preds_by_fold": preds_by_fold,
            "policy_results": policy_results, "policy_id": policy_id,
            "mean_spearman": mean_spearman,
        }

    candidates = []
    for family, w in winners.items():
        if w["policy_id"] is None:
            continue
        candidates.append(
            build_family_candidate(
                family=family, config_id=w["config_id"], policy_id=w["policy_id"],
                policy_results=w["policy_results"], mean_spearman=w["mean_spearman"],
            )
        )
    if not candidates:
        raise DevelopmentError(
            "no family produced an eligible retention policy (>=1000 selected in both "
            "WF1/WF2 validation) — Phase 12R cannot freeze a preferred model"
        )
    preferred = select_preferred_family(candidates)

    preferred_family = preferred.family
    preferred_config = winners[preferred_family]["config_id"]
    preferred_policy = preferred.policy_id
    preferred_results = winners[preferred_family]["policy_results"][preferred_policy]
    preferred_by_fold = {r.fold_id: r for r in preferred_results}

    selected_counts = {fid: r.selected_count for fid, r in preferred_by_fold.items()}
    base_by_fold = {fid: r.base for fid, r in preferred_by_fold.items()}
    stress_by_fold = {fid: r.stress_medium for fid, r in preferred_by_fold.items()}
    spearman_by_fold = {
        fid: regression["results"][f"{preferred_family}:{preferred_config}"]["per_fold"][fid][
            "metrics"
        ]["spearman"]
        for fid in folds
    }

    preferred_preds = winners[preferred_family]["preds_by_fold"]
    selected_rows_by_fold: dict[str, list] = {}
    for fold_id, fold_data in folds.items():
        # recompute the frozen cutoff exactly as evaluate_policies_for_winner did
        train_pred = preferred_preds[fold_id]["train"]
        fraction = RETENTION_POLICIES[preferred_policy]
        cutoff = float(np.quantile(train_pred, 1 - fraction, method="higher"))
        val_pred = preferred_preds[fold_id]["val"]
        selected_rows_by_fold[fold_id] = [
            r for r, p in zip(fold_data.val_rows, val_pred, strict=True) if p >= cutoff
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
    phase12a_comparator = _phase12a_comparator()

    concentration = {
        fold_id: econ.concentration_for_subset(rows, econ.BASE_CONFIG)
        for fold_id, rows in selected_rows_by_fold.items()
    }

    leakage = build_leakage_evidence(
        dataset_version_actual=actual_version,
        dataset_version_expected=expected_dataset_version or EXPECTED_DATASET_VERSION,
        row_count=actual_row_count,
        dependency_versions_ok=True,
    )

    gate = evaluate_development_gate(
        selected_counts=selected_counts,
        base_by_fold=base_by_fold,
        stress_medium_by_fold=stress_by_fold,
        spearman_by_fold=spearman_by_fold,
        leakage_critical_fail=leakage.critical_fail,
    )

    return {
        "dataset_version": actual_version,
        "folds": folds,
        "target_distribution": target_distribution,
        "target_alignment": target_alignment,
        "regression": regression,
        "best_config": best_config,
        "winners": winners,
        "preferred": preferred,
        "preferred_by_fold": preferred_by_fold,
        "baseline_by_fold": baseline_by_fold,
        "phase12a_comparator": phase12a_comparator,
        "concentration": concentration,
        "leakage": leakage,
        "gate": gate,
        "selected_rows_by_fold": selected_rows_by_fold,
    }


def _selected_row_ids(result: dict) -> dict[str, list[str]]:
    return {
        fold_id: sorted(r.row.row_id for r in rows)
        for fold_id, rows in result["selected_rows_by_fold"].items()
    }


def check_reproducibility(
    rows_path: Path = ROWS_PATH, *, tolerance: float = 1e-9, strict: bool = True
) -> dict:
    a = run_development(rows_path, strict=strict)
    b = run_development(rows_path, strict=strict)

    checks: list[dict] = []

    def _eq(name: str, x, y) -> None:
        checks.append({"check": name, "ok": x == y, "detail": f"{x!r} vs {y!r}"})

    _eq("best_config", a["best_config"], b["best_config"])
    _eq("preferred_family", a["preferred"].family, b["preferred"].family)
    _eq("preferred_config", a["preferred"].config_id, b["preferred"].config_id)
    _eq("preferred_policy", a["preferred"].policy_id, b["preferred"].policy_id)
    _eq("gate_disposition", a["gate"].disposition, b["gate"].disposition)
    _eq("selected_row_ids", _selected_row_ids(a), _selected_row_ids(b))

    for key in a["regression"]["results"]:
        ma = a["regression"]["results"][key]["mean"]
        mb = b["regression"]["results"][key]["mean"]
        for metric in ("mae", "rmse", "r2", "spearman", "pearson"):
            va, vb = ma.get(metric), mb.get(metric)
            ok = (va is None and vb is None) or (
                va is not None and vb is not None and abs(va - vb) <= tolerance
            )
            checks.append(
                {"check": f"{key}:{metric}_within_tolerance", "ok": ok, "detail": f"{va} vs {vb}"}
            )

    all_ok = all(c["ok"] for c in checks)
    return {"all_ok": all_ok, "checks": checks}
