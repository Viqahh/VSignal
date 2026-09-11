"""Writes the Phase 12R evidence files under ``results/`` and the compact
console summary (§36). Never writes raw prediction rows to the committed
evidence; those go under the gitignored ``data/`` directory.
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np
import sklearn
import xgboost

from research.ml_dataset.protocol import MODEL_FEATURE_COLUMNS_V0_1

from .develop import DATA_DIR, RESULTS_DIR, check_reproducibility, run_development
from .protocol import (
    CANONICAL_CATEGORIES,
    ECONOMIC_FILTER_POLICY_VERSION,
    ECONOMIC_MODEL_PROTOCOL_VERSION,
    ECONOMIC_PREPROCESS_VERSION,
    ECONOMIC_TARGET_VERSION,
    RETENTION_POLICIES,
    RIDGE_FIXED_PARAMS,
    RIDGE_GRID,
    SEED,
    XGBR_FIXED_PARAMS,
    XGBR_GRID,
)


def _jsonify(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, dict):
        return {k: _jsonify(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonify(v) for v in obj]
    return obj


def _write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(_jsonify(obj), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_economic_target_protocol_doc() -> dict:
    import platform

    return {
        "economic_model_protocol_version": ECONOMIC_MODEL_PROTOCOL_VERSION,
        "economic_target_version": ECONOMIC_TARGET_VERSION,
        "economic_preprocess_version": ECONOMIC_PREPROCESS_VERSION,
        "economic_filter_policy_version": ECONOMIC_FILTER_POLICY_VERSION,
        "seed": SEED,
        "ridge_fixed_params": dict(RIDGE_FIXED_PARAMS),
        "ridge_grid": {k: dict(v) for k, v in RIDGE_GRID.items()},
        "xgbr_fixed_params": dict(XGBR_FIXED_PARAMS),
        "xgbr_grid": {k: dict(v) for k, v in XGBR_GRID.items()},
        "retention_policies": dict(RETENTION_POLICIES),
        "canonical_categories": {k: list(v) for k, v in CANONICAL_CATEGORIES.items()},
        "dependency_versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
        },
    }


def build_target_distribution_doc(result: dict) -> dict:
    return result["target_distribution"]


def build_target_alignment_diagnosis_doc(result: dict) -> dict:
    return result["target_alignment"]


def build_regression_results_doc(result: dict) -> dict:
    out = {}
    for key, r in result["regression"]["results"].items():
        out[key] = {
            "family": r["family"],
            "config_id": r["config_id"],
            "per_fold": {
                fold_id: {
                    "metrics": fd["metrics"],
                    "train_mean": fd["train_mean"],
                    "naive_comparator": fd["naive_comparator"],
                }
                for fold_id, fd in r["per_fold"].items()
            },
            "mean": r["mean"],
        }
    return out


def build_hyperparameter_selection_doc(result: dict) -> dict:
    return {
        "best_config": result["best_config"],
        "ranking_rule": "lowest mean MAE across WF1+WF2; ties: lowest mean RMSE, "
        "highest mean Spearman, lexicographically earlier config id",
    }


def build_filter_policy_results_doc(result: dict) -> dict:
    out = {}
    for family, w in result["winners"].items():
        out[family] = {
            "config_id": w["config_id"],
            "frozen_policy_results": {
                policy_id: [
                    {
                        "fold_id": r.fold_id,
                        "nominal_retention": r.nominal_retention,
                        "train_cutoff": r.train_cutoff,
                        "selected_count": r.selected_count,
                        "actual_retention": r.actual_retention,
                        "mean_spearman": r.mean_spearman,
                        "base": r.base,
                        "stress_medium": r.stress_medium,
                    }
                    for r in rs
                ]
                for policy_id, rs in w["policy_results"].items()
            },
            "selected_policy": w["policy_id"],
        }
    return out


def build_model_family_selection_doc(result: dict) -> dict:
    preferred = result["preferred"]
    return {
        "ranking_rule": "1. higher worst-fold BASE net expectancy; 2. higher mean "
        "STRESS_MEDIUM net expectancy; 3. higher mean BASE net profit factor; "
        "4. higher mean Spearman correlation; 5. exact tie -> prefer Ridge Regression",
        "preferred_family": preferred.family,
        "preferred_config_id": preferred.config_id,
        "preferred_policy_id": preferred.policy_id,
        "candidates": {
            family: {"config_id": w["config_id"], "policy_id": w["policy_id"]}
            for family, w in result["winners"].items()
        },
        "baseline_comparator_by_fold": result["baseline_by_fold"],
        "phase12a_comparator": result["phase12a_comparator"],
        "concentration": result["concentration"],
    }


def build_preferred_model_spec_doc(result: dict, commit_sha: str) -> dict:
    preferred = result["preferred"]
    grid = RIDGE_GRID if preferred.family == "RIDGE_REGRESSION" else XGBR_GRID
    fixed = RIDGE_FIXED_PARAMS if preferred.family == "RIDGE_REGRESSION" else XGBR_FIXED_PARAMS
    exact_hyperparameters = {**fixed, **grid[preferred.config_id]}
    import platform

    from research.ml_dataset.protocol import ML_FEATURE_SCHEMA_VERSION, ML_SPLIT_VERSION

    preferred_by_fold = result["preferred_by_fold"]
    fold_cutoffs = {fid: r.train_cutoff for fid, r in preferred_by_fold.items()}

    return {
        "economic_model_protocol_version": ECONOMIC_MODEL_PROTOCOL_VERSION,
        "economic_target_version": ECONOMIC_TARGET_VERSION,
        "preprocess_version": ECONOMIC_PREPROCESS_VERSION,
        "filter_policy_version": ECONOMIC_FILTER_POLICY_VERSION,
        "model_family": preferred.family,
        "model_config_id": preferred.config_id,
        "exact_hyperparameters": dict(exact_hyperparameters),
        "dataset_version": result["dataset_version"],
        "feature_schema_version": ML_FEATURE_SCHEMA_VERSION,
        "split_version": ML_SPLIT_VERSION,
        "model_input": {
            "numeric_feature_names": list(MODEL_FEATURE_COLUMNS_V0_1),
            "categorical_context_names": list(CANONICAL_CATEGORIES),
        },
        "filter_policy_id": preferred.policy_id,
        "nominal_retention_fraction": RETENTION_POLICIES[preferred.policy_id],
        "fold_train_cutoffs": fold_cutoffs,
        "development_fold_ids": ["WF1", "WF2"],
        "development_disposition": result["gate"].disposition,
        "dependency_versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
        },
        "seed": SEED,
        "created_from_commit": commit_sha,
    }


def build_leakage_audit_md(evidence_dict: dict) -> str:
    lines = ["# Phase 12R Leakage Audit (`ml-economic-target-v0.1`)", ""]
    lines.append(f"has_fail: **{evidence_dict['has_fail']}**")
    lines.append(f"critical_fail: **{evidence_dict['critical_fail']}**")
    lines.append("")
    for item in evidence_dict["items"]:
        tag = "CRITICAL" if item["critical"] else "informational"
        lines.append(f"## {item['index']}. {item['title']} ({tag})")
        lines.append(f"**{item['status']}** — {item['evidence']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def build_development_report_md(result: dict) -> str:
    lines = ["# VSignal Phase 12R — Development Report (`ml-economic-target-v0.1`)", ""]
    lines.append(f"Dataset: `{result['dataset_version']}`")
    lines.append("")
    lines.append("## Target distribution (development, WF2_TRAIN ∪ WF2_VALIDATION)")
    lines.append(f"overall: {result['target_distribution']['overall']}")
    lines.append("")
    lines.append("## Target-alignment diagnosis")
    ta = result["target_alignment"]
    lines.append(
        f"mean BASE net R | old label=1: {ta['mean_base_net_r_when_old_label_positive']} "
        f"| old label=0: {ta['mean_base_net_r_when_old_label_negative']}"
    )
    lines.append(
        f"fraction old-positive with net R<=0: {ta['fraction_old_positive_with_net_r_le_0']}; "
        f"fraction old-negative with net R>0: {ta['fraction_old_negative_with_net_r_gt_0']}"
    )
    lines.append("")
    for family, grid in (("RIDGE_REGRESSION", RIDGE_GRID), ("XGBOOST_REGRESSION", XGBR_GRID)):
        lines.append(f"## {family}")
        for config_id in grid:
            r = result["regression"]["results"][f"{family}:{config_id}"]
            lines.append(f"### {config_id}")
            for fold_id in ("WF1", "WF2"):
                m = r["per_fold"][fold_id]["metrics"]
                lines.append(
                    f"- {fold_id}: MAE={m['mae']} RMSE={m['rmse']} R2={m['r2']} "
                    f"spearman={m['spearman']} pearson={m['pearson']} "
                    f"actual_mean={m['actual_mean']} predicted_mean={m['predicted_mean']} "
                    f"naive={r['per_fold'][fold_id]['naive_comparator']}"
                )
            lines.append(f"- mean: {r['mean']}")
            lines.append("")
        short = "RIDGE" if family == "RIDGE_REGRESSION" else "XGBR"
        lines.append(f"**BEST_{short}_CONFIG = {result['best_config'][family]}**")
        lines.append("")

    preferred = result["preferred"]
    lines.append("## Preferred economic model")
    lines.append(
        f"family={preferred.family} config={preferred.config_id} policy={preferred.policy_id}"
    )
    lines.append("")
    lines.append("## Development gate")
    lines.append(f"criteria: {result['gate'].criteria}")
    lines.append(f"disposition: **{result['gate'].disposition}**")
    lines.append("")
    lines.append("2025 model-performance data: UNCONSUMED")
    lines.append("2026 external holdout: UNTOUCHED")
    return "\n".join(lines) + "\n"


def write_prediction_files(result: dict, data_dir: Path = DATA_DIR) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    for family, w in result["winners"].items():
        for fold_id, preds in w["preds_by_fold"].items():
            fold_rows = result["folds"][fold_id].val_rows
            val_pred = preds["val"]
            records = [
                {
                    "row_id": r.row.row_id,
                    "analysis_open_time": r.row.analysis_open_time.isoformat(),
                    "symbol": r.row.symbol,
                    "timeframe": r.row.timeframe,
                    "side": r.row.side,
                    "predicted_net_r": float(p),
                    "fold_id": fold_id,
                    "model_family": family,
                    "model_config_id": w["config_id"],
                }
                for r, p in zip(fold_rows, val_pred, strict=True)
            ]
            path = data_dir / f"{family}_{w['config_id']}_{fold_id}_predictions.jsonl"
            path.write_text(
                "\n".join(json.dumps(rec, sort_keys=True) for rec in records) + "\n",
                encoding="utf-8",
            )


def write_reports(result: dict, commit_sha: str, results_dir: Path = RESULTS_DIR) -> list[Path]:
    results_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for name, doc in (
        ("ECONOMIC_TARGET_PROTOCOL.json", build_economic_target_protocol_doc()),
        ("TARGET_DISTRIBUTION.json", build_target_distribution_doc(result)),
        ("TARGET_ALIGNMENT_DIAGNOSIS.json", build_target_alignment_diagnosis_doc(result)),
        ("REGRESSION_RESULTS.json", build_regression_results_doc(result)),
        ("HYPERPARAMETER_SELECTION.json", build_hyperparameter_selection_doc(result)),
        ("FILTER_POLICY_RESULTS.json", build_filter_policy_results_doc(result)),
        ("MODEL_FAMILY_SELECTION.json", build_model_family_selection_doc(result)),
        ("PREFERRED_ECONOMIC_MODEL_SPEC.json", build_preferred_model_spec_doc(result, commit_sha)),
    ):
        p = results_dir / name
        _write_json(p, doc)
        written.append(p)

    p = results_dir / "LEAKAGE_AUDIT.md"
    p.write_text(build_leakage_audit_md(result["leakage"].as_dict()), encoding="utf-8")
    written.append(p)

    p = results_dir / "DEVELOPMENT_REPORT.md"
    p.write_text(build_development_report_md(result), encoding="utf-8")
    written.append(p)

    write_prediction_files(result)
    return written


def _print_summary(result: dict) -> None:
    print(f"Phase 12R: {ECONOMIC_MODEL_PROTOCOL_VERSION}")
    print(f"Target: {ECONOMIC_TARGET_VERSION}")
    print()
    print(f"Dataset:\n{result['dataset_version']}")
    print()
    print("Development only counts:")
    for fold_id, fd in result["folds"].items():
        print(f"  {fold_id}: train={len(fd.train_rows)} val={len(fd.val_rows)}")
    print()
    for family in ("RIDGE_REGRESSION", "XGBOOST_REGRESSION"):
        w = result["winners"][family]
        short = "RIDGE" if family == "RIDGE_REGRESSION" else "XGBR"
        mean = result["regression"]["results"][f"{family}:{w['config_id']}"]["mean"]
        print(f"BEST {short}:")
        print(w["config_id"])
        print(f"mean MAE {mean['mae']} mean spearman {mean['spearman']}")
        print(f"policy {w['policy_id']}")
        if w["policy_id"] is not None:
            for fold_id in ("WF1", "WF2"):
                rs = w["policy_results"][w["policy_id"]]
                row = next(r for r in rs if r.fold_id == fold_id)
                print(f"{fold_id} BASE exp {row.base['net_expectancy_r']}")
        print()
    preferred = result["preferred"]
    print("PREFERRED:")
    print(f"{preferred.family}/{preferred.config_id}/{preferred.policy_id}")
    print()
    print(f"Development disposition:\n{result['gate'].disposition}")
    print()
    print("2025 model-performance data consumed: NO")
    print("2026 external holdout accessed: NO")


def main() -> int:
    import subprocess

    from .data import DatasetVerificationError
    from .develop import DevelopmentError
    from .protocol import DependencyVersionError

    try:
        result = run_development()
        repro = check_reproducibility()
        if not repro["all_ok"]:
            print("PHASE 12R BLOCKED: reproducibility check failed", file=sys.stderr)
            for c in repro["checks"]:
                if not c["ok"]:
                    print(f"  {c['check']}: {c['detail']}", file=sys.stderr)
            return 2
        result["leakage"] = result["leakage"].with_reproducibility(repro["all_ok"])
        if result["leakage"].critical_fail:
            print("PHASE 12R BLOCKED: leakage-critical FAIL", file=sys.stderr)
            return 2
        commit_sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        written = write_reports(result, commit_sha)
    except (DatasetVerificationError, DevelopmentError, DependencyVersionError) as exc:
        print(f"PHASE 12R BLOCKED: {exc}", file=sys.stderr)
        return 2

    _print_summary(result)
    print(f"Reproducibility: all_ok={repro['all_ok']}")
    print("Reports written:")
    for p in written:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
