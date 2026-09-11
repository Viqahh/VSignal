"""Writes the Phase 12A evidence files under ``results/`` and the compact
console summary (§29, §43). Never writes raw prediction rows to the
committed evidence; those go under the gitignored ``data/`` directory.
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
    LR_FIXED_PARAMS,
    LR_GRID,
    ML_MODEL_PROTOCOL_VERSION,
    PREPROCESS_VERSION,
    SEED,
    THRESHOLD_GRID,
    THRESHOLD_POLICY_VERSION,
    XGB_FIXED_PARAMS,
    XGB_GRID,
)


def _jsonify(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, dict):
        return {k: _jsonify(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonify(v) for v in obj]
    return obj


def _write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(_jsonify(obj), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_development_protocol_doc() -> dict:
    import platform

    return {
        "model_protocol_version": ML_MODEL_PROTOCOL_VERSION,
        "preprocess_version": PREPROCESS_VERSION,
        "threshold_policy_version": THRESHOLD_POLICY_VERSION,
        "seed": SEED,
        "lr_fixed_params": dict(LR_FIXED_PARAMS),
        "lr_grid": {k: dict(v) for k, v in LR_GRID.items()},
        "xgb_fixed_params": dict(XGB_FIXED_PARAMS),
        "xgb_grid": {k: dict(v) for k, v in XGB_GRID.items()},
        "threshold_grid": list(THRESHOLD_GRID),
        "canonical_categories": {k: list(v) for k, v in CANONICAL_CATEGORIES.items()},
        "dependency_versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
        },
    }


def build_classification_results_doc(result: dict) -> dict:
    out = {}
    for key, r in result["classification"]["results"].items():
        out[key] = {
            "family": r["family"],
            "config_id": r["config_id"],
            "per_fold": {
                fold_id: {
                    "metrics": fd["metrics"],
                    "train_positive_rate": fd["train_positive_rate"],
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
        "ranking_rule": "highest mean PR AUC across WF1+WF2; ties: lower mean log loss, "
        "lower mean Brier score, lexicographically earlier config id",
    }


def build_threshold_results_doc(result: dict) -> dict:
    out = {}
    for family, w in result["winners"].items():
        out[family] = {
            "config_id": w["config_id"],
            "frozen_threshold_results": {
                str(t): [
                    {
                        "fold_id": r.fold_id,
                        "selected_count": r.selected_count,
                        "base": r.base,
                        "stress_medium": r.stress_medium,
                    }
                    for r in rs
                ]
                for t, rs in w["threshold_results"].items()
            },
            "selected_threshold": w["threshold"],
        }
    return out


def build_model_family_selection_doc(result: dict) -> dict:
    preferred = result["preferred"]
    return {
        "ranking_rule": "1. higher worst-fold BASE net expectancy; 2. higher mean "
        "STRESS_MEDIUM net expectancy; 3. higher mean BASE net profit factor; "
        "4. higher mean PR AUC; 5. exact tie -> prefer Logistic Regression",
        "preferred_family": preferred.family,
        "preferred_config_id": preferred.config_id,
        "preferred_threshold": preferred.threshold,
        "candidates": {
            family: {
                "config_id": w["config_id"],
                "threshold": w["threshold"],
            }
            for family, w in result["winners"].items()
        },
        "baseline_comparator_by_fold": result["baseline_by_fold"],
        "concentration": result["concentration"],
    }


def build_preferred_model_spec_doc(result: dict, commit_sha: str) -> dict:
    preferred = result["preferred"]
    grid = LR_GRID if preferred.family == "LOGISTIC_REGRESSION" else XGB_GRID
    fixed = LR_FIXED_PARAMS if preferred.family == "LOGISTIC_REGRESSION" else XGB_FIXED_PARAMS
    exact_hyperparameters = {**fixed, **grid[preferred.config_id]}
    import platform

    from research.ml_dataset.protocol import (
        LABEL_VERSION,
        ML_FEATURE_SCHEMA_VERSION,
        ML_SPLIT_VERSION,
    )

    return {
        "model_protocol_version": ML_MODEL_PROTOCOL_VERSION,
        "model_family": preferred.family,
        "model_config_id": preferred.config_id,
        "exact_hyperparameters": dict(exact_hyperparameters),
        "preprocess_version": PREPROCESS_VERSION,
        "dataset_version": result["dataset_version"],
        "feature_schema_version": ML_FEATURE_SCHEMA_VERSION,
        "label_version": LABEL_VERSION,
        "split_version": ML_SPLIT_VERSION,
        "model_input": {
            "numeric_feature_names": list(MODEL_FEATURE_COLUMNS_V0_1),
            "categorical_context_names": list(CANONICAL_CATEGORIES),
        },
        "threshold_policy_version": THRESHOLD_POLICY_VERSION,
        "raw_probability_threshold": preferred.threshold,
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
    lines = ["# Phase 12A Leakage Audit (`ml-model-development-v0.1`)", ""]
    lines.append(f"has_fail: **{evidence_dict['has_fail']}**")
    lines.append(f"critical_fail: **{evidence_dict['critical_fail']}**")
    lines.append("")
    for item in evidence_dict["items"]:
        lines.append(f"## {item['index']}. {item['title']} (CRITICAL)")
        lines.append(f"**{item['status']}** — {item['evidence']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def build_development_report_md(result: dict) -> str:
    lines = ["# VSignal Phase 12A — Development Report (`ml-model-development-v0.1`)", ""]
    lines.append(f"Dataset: `{result['dataset_version']}`")
    lines.append("")
    for family, grid in (("LOGISTIC_REGRESSION", LR_GRID), ("XGBOOST", XGB_GRID)):
        lines.append(f"## {family}")
        for config_id in grid:
            r = result["classification"]["results"][f"{family}:{config_id}"]
            lines.append(f"### {config_id}")
            for fold_id in ("WF1", "WF2"):
                m = r["per_fold"][fold_id]["metrics"]
                lines.append(
                    f"- {fold_id}: ROC_AUC={m['roc_auc']} PR_AUC={m['pr_auc']} "
                    f"log_loss={m['log_loss']} brier={m['brier_score']} "
                    f"prevalence={m['prevalence']} "
                    f"train_positive_rate={r['per_fold'][fold_id]['train_positive_rate']}"
                )
            lines.append(f"- mean: {r['mean']}")
            lines.append("")
        lines.append(f"**BEST_{('LR' if family == 'LOGISTIC_REGRESSION' else 'XGB')}_CONFIG = "
                      f"{result['best_config'][family]}**")
        lines.append("")

    preferred = result["preferred"]
    lines.append("## Preferred model")
    lines.append(
        f"family={preferred.family} config={preferred.config_id} "
        f"threshold={preferred.threshold}"
    )
    lines.append("")
    lines.append("## Development gate")
    lines.append(f"criteria: {result['gate'].criteria}")
    lines.append(f"disposition: **{result['gate'].disposition}**")
    lines.append("")
    lines.append("2025 internal test accessed: NO")
    lines.append("2026 external holdout accessed: NO")
    return "\n".join(lines) + "\n"


def write_prediction_files(result: dict, data_dir: Path = DATA_DIR) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    for family, w in result["winners"].items():
        for fold_id, proba in w["proba_by_fold"].items():
            fold_rows = (
                result["folds"][fold_id].val_rows
            )
            records = [
                {
                    "row_id": r.row.row_id,
                    "analysis_open_time": r.row.analysis_open_time.isoformat(),
                    "symbol": r.row.symbol,
                    "timeframe": r.row.timeframe,
                    "side": r.row.side,
                    "y_true": r.label,
                    "predicted_probability": float(p),
                    "fold_id": fold_id,
                    "model_family": family,
                    "model_config_id": w["config_id"],
                }
                for r, p in zip(fold_rows, proba, strict=True)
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
        ("DEVELOPMENT_PROTOCOL.json", build_development_protocol_doc()),
        ("CLASSIFICATION_RESULTS.json", build_classification_results_doc(result)),
        ("HYPERPARAMETER_SELECTION.json", build_hyperparameter_selection_doc(result)),
        ("THRESHOLD_RESULTS.json", build_threshold_results_doc(result)),
        ("MODEL_FAMILY_SELECTION.json", build_model_family_selection_doc(result)),
        ("PREFERRED_MODEL_SPEC.json", build_preferred_model_spec_doc(result, commit_sha)),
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
    print(f"Phase 12A: {ML_MODEL_PROTOCOL_VERSION}")
    print()
    print(f"Dataset:\n{result['dataset_version']}")
    print()
    for family in ("LOGISTIC_REGRESSION", "XGBOOST"):
        w = result["winners"][family]
        short = "LR" if family == "LOGISTIC_REGRESSION" else "XGB"
        mean = result["classification"]["results"][f"{family}:{w['config_id']}"]["mean"]
        print(f"BEST {short}:")
        print(w["config_id"])
        print(f"mean PR AUC {mean['pr_auc']}")
        print(f"threshold {w['threshold']}")
        for fold_id in ("WF1", "WF2"):
            if w["threshold"] is not None:
                rs = w["threshold_results"][w["threshold"]]
                row = next(r for r in rs if r.fold_id == fold_id)
                print(f"{fold_id} BASE exp {row.base['net_expectancy_r']}")
        print()
    preferred = result["preferred"]
    print("PREFERRED:")
    print(f"{preferred.family}/{preferred.config_id}/{preferred.threshold}")
    print()
    print(f"Development disposition:\n{result['gate'].disposition}")
    print()
    print("2025 internal test accessed: NO")
    print("2026 external holdout accessed: NO")


def main() -> int:
    import subprocess

    from .data import DatasetVerificationError
    from .develop import DevelopmentError

    try:
        result = run_development()
        repro = check_reproducibility()
        if not repro["all_ok"]:
            print("PHASE 12A BLOCKED: reproducibility check failed", file=sys.stderr)
            for c in repro["checks"]:
                if not c["ok"]:
                    print(f"  {c['check']}: {c['detail']}", file=sys.stderr)
            return 2
        if result["leakage"].critical_fail:
            print("PHASE 12A BLOCKED: leakage-critical FAIL", file=sys.stderr)
            return 2
        commit_sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        written = write_reports(result, commit_sha)
    except (DatasetVerificationError, DevelopmentError) as exc:
        print(f"PHASE 12A BLOCKED: {exc}", file=sys.stderr)
        return 2

    _print_summary(result)
    print(f"Reproducibility: all_ok={repro['all_ok']}")
    print("Reports written:")
    for p in written:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
