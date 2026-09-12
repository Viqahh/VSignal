"""Writes the R2B evidence files under ``results/`` and the compact console
summary (§37). Never writes raw prediction rows to the committed evidence;
those go under the gitignored ``data/`` directory. Never writes a 2025 or
economic-result artifact.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import sklearn
import xgboost

from . import action_policy as ap
from .develop import DATA_DIR, RESULTS_DIR, check_reproducibility, run_development
from .protocol import (
    ACCEPTED_R2_DATASET_PROTOCOL_VERSION,
    ACCEPTED_R2_FEATURE_SCHEMA_VERSION,
    ACCEPTED_R2_LABEL_VERSION,
    ACCEPTED_R2_SPLIT_VERSION,
    CANONICAL_CATEGORIES,
    LR_FIXED_PARAMS,
    LR_GRID,
    MODEL_FEATURE_COLUMNS,
    R2_ACTION_POLICY_VERSION,
    R2_CLASS_ORDER,
    R2_MODEL_PROTOCOL_VERSION,
    R2_PREPROCESS_VERSION,
    RETENTION_POLICIES,
    SEED,
    XGB_FIXED_PARAMS,
    XGB_GRID,
)


def _jsonify(obj):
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
        "r2_model_protocol_version": R2_MODEL_PROTOCOL_VERSION,
        "preprocess_version": R2_PREPROCESS_VERSION,
        "action_policy_version": R2_ACTION_POLICY_VERSION,
        "seed": SEED,
        "class_order": list(R2_CLASS_ORDER),
        "lr_fixed_params": {k: v for k, v in LR_FIXED_PARAMS.items()},
        "lr_grid": {k: dict(v) for k, v in LR_GRID.items()},
        "xgb_fixed_params": dict(XGB_FIXED_PARAMS),
        "xgb_grid": {k: dict(v) for k, v in XGB_GRID.items()},
        "retention_policies": dict(RETENTION_POLICIES),
        "canonical_categories": {k: list(v) for k, v in CANONICAL_CATEGORIES.items()},
        "model_feature_columns": list(MODEL_FEATURE_COLUMNS),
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
            "family": r["family"], "config_id": r["config_id"],
            "per_fold": {
                fold_id: {
                    "metrics": fd["metrics"],
                    "naive_prevalence_comparator": fd["naive_prevalence_comparator"],
                    "naive_majority_comparator": fd["naive_majority_comparator"],
                }
                for fold_id, fd in r["per_fold"].items()
            },
            "mean": r["mean"],
        }
    return out


def build_hyperparameter_selection_doc(result: dict) -> dict:
    return {
        "best_config": result["best_config"],
        "ranking_rule": "lowest mean multiclass log loss across WF1+WF2; ties: higher mean "
        "macro PR AUC, higher mean balanced accuracy, lexicographically earlier config id",
    }


def build_action_policy_results_doc(result: dict) -> dict:
    out = {}
    for family, w in result["winners"].items():
        out[family] = {
            "config_id": w["config_id"],
            "frozen_policy_results": {
                policy_id: [
                    {
                        "fold_id": r.fold_id, "nominal_retention": r.nominal_retention,
                        "train_cutoff": r.train_cutoff, "selected": r.selected,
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
        "ranking_rule": "1. higher worst-fold directional_hit_rate; 2. higher mean "
        "directional_hit_rate; 3. higher mean Wilson lower bound; 4. lower mean NO_TRADE "
        "contamination; 5. lower mean multiclass log loss; 6. exact tie -> prefer "
        "MULTINOMIAL_LOGISTIC_REGRESSION",
        "preferred_family": preferred.family,
        "preferred_config_id": preferred.config_id,
        "preferred_policy_id": preferred.policy_id,
        "candidates": {
            family: {"config_id": w["config_id"], "policy_id": w["policy_id"]}
            for family, w in result["winners"].items()
        },
        "concentration": result["concentration"],
    }


def build_preferred_model_spec_doc(result: dict, commit_sha: str) -> dict:
    preferred = result["preferred"]
    grid = LR_GRID if preferred.family == "MULTINOMIAL_LOGISTIC_REGRESSION" else XGB_GRID
    fixed = (
        LR_FIXED_PARAMS if preferred.family == "MULTINOMIAL_LOGISTIC_REGRESSION"
        else XGB_FIXED_PARAMS
    )
    exact_hyperparameters = {**fixed, **grid[preferred.config_id]}
    import platform

    preferred_by_fold = result["preferred_by_fold"]
    fold_cutoffs = {fid: r.train_cutoff for fid, r in preferred_by_fold.items()}

    return {
        "r2_model_protocol_version": R2_MODEL_PROTOCOL_VERSION,
        "preprocess_version": R2_PREPROCESS_VERSION,
        "action_policy_version": R2_ACTION_POLICY_VERSION,
        "accepted_r2_dataset_version": result["dataset_version"],
        "feature_schema_version": ACCEPTED_R2_FEATURE_SCHEMA_VERSION,
        "label_version": ACCEPTED_R2_LABEL_VERSION,
        "split_version": ACCEPTED_R2_SPLIT_VERSION,
        "dataset_protocol_version": ACCEPTED_R2_DATASET_PROTOCOL_VERSION,
        "class_order": list(R2_CLASS_ORDER),
        "model_family": preferred.family,
        "model_config_id": preferred.config_id,
        "exact_hyperparameters": dict(exact_hyperparameters),
        "action_policy_id": preferred.policy_id,
        "nominal_retention_fraction": RETENTION_POLICIES[preferred.policy_id],
        "fold_train_cutoffs": fold_cutoffs,
        "development_fold_ids": ["WF1", "WF2"],
        "development_disposition": result["gate"].disposition,
        "seed": SEED,
        "dependency_versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
        },
        "created_from_commit": commit_sha,
    }


def build_leakage_audit_md(evidence_dict: dict) -> str:
    lines = ["# R2B Leakage Audit (`r2-multiclass-model-v0.1`)", ""]
    lines.append(f"has_fail: **{evidence_dict['has_fail']}**")
    lines.append(f"critical_fail: **{evidence_dict['critical_fail']}**")
    lines.append("")
    lines.append(
        "**Protocol-compliance note:** the predicted-side concentration diagnostic "
        "(§34 — `by_symbol`/`by_timeframe`/`by_predicted_side`, `>70%` predicted-direction "
        "warning threshold) is complete; see `R2B_MODEL_FAMILY_SELECTION.json`'s "
        "`concentration` field for the preferred selected subsets' `by_predicted_side` shares "
        "and any warnings."
    )
    lines.append("")
    for item in evidence_dict["items"]:
        lines.append(f"## {item['index']}. {item['title']} (CRITICAL)")
        lines.append(f"**{item['status']}** — {item['evidence']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def build_development_report_md(result: dict) -> str:
    lines = ["# VSignal R2B — Full-Market Predictive Model Development Report "
             "(`r2-multiclass-model-v0.1`)", ""]
    lines.append(f"Accepted dataset: `{result['dataset_version']}`")
    lines.append("")
    for family, grid in (
        ("MULTINOMIAL_LOGISTIC_REGRESSION", LR_GRID), ("XGBOOST_MULTICLASS", XGB_GRID),
    ):
        lines.append(f"## {family}")
        for config_id in grid:
            r = result["classification"]["results"][f"{family}:{config_id}"]
            lines.append(f"### {config_id}")
            for fold_id in ("WF1", "WF2"):
                m = r["per_fold"][fold_id]["metrics"]
                lines.append(
                    f"- {fold_id}: log_loss={m['log_loss']} accuracy={m['accuracy']} "
                    f"balanced_accuracy={m['balanced_accuracy']} macro_f1={m['macro_f1']} "
                    f"macro_pr_auc={m['macro_pr_auc']}"
                )
            lines.append(f"- mean: {r['mean']}")
            lines.append("")
        short = "LR" if family == "MULTINOMIAL_LOGISTIC_REGRESSION" else "XGB"
        lines.append(f"**BEST_R2_{short}_CONFIG = {result['best_config'][family]}**")
        lines.append("")

    preferred = result["preferred"]
    lines.append("## Preferred R2 model")
    lines.append(
        f"family={preferred.family} config={preferred.config_id} policy={preferred.policy_id}"
    )
    lines.append("")
    lines.append("## Concentration diagnostics (by symbol/timeframe/predicted side)")
    for fold_id, conc in result["concentration"].items():
        lines.append(f"- {fold_id}: by_predicted_side={conc['by_predicted_side']} "
                      f"warnings={conc['warnings']}")
    lines.append("")
    lines.append("## Predictive development gate")
    lines.append(f"criteria: {result['gate'].criteria}")
    lines.append(f"disposition: **{result['gate'].disposition}**")
    lines.append("")
    lines.append("No profitability claim. No economic strategy was optimized.")
    lines.append("2025 model performance consumed: NO")
    lines.append("2026 external holdout accessed: NO")
    return "\n".join(lines) + "\n"


def write_prediction_files(result: dict, data_dir: Path = DATA_DIR) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    for family, w in result["winners"].items():
        for fold_id, proba in w["preds_by_fold"].items():
            val_rows = result["folds"][fold_id].val_rows
            val_proba = proba["val"]
            predicted, margin, _eligible = ap.directional_margins(val_proba)
            records = [
                {
                    "row_id": r.row_id, "analysis_open_time": r.analysis_open_time.isoformat(),
                    "symbol": r.symbol, "timeframe": r.timeframe,
                    "true_class": r.direction_class,
                    "predicted_class": R2_CLASS_ORDER[predicted[i]],
                    "p_buy": float(val_proba[i, 0]), "p_sell": float(val_proba[i, 1]),
                    "p_no_trade": float(val_proba[i, 2]),
                    "directional_margin": None if np.isnan(margin[i]) else float(margin[i]),
                    "fold_id": fold_id, "model_family": family, "config_id": w["config_id"],
                }
                for i, r in enumerate(val_rows)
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
        ("R2B_DEVELOPMENT_PROTOCOL.json", build_development_protocol_doc()),
        ("R2B_CLASSIFICATION_RESULTS.json", build_classification_results_doc(result)),
        ("R2B_HYPERPARAMETER_SELECTION.json", build_hyperparameter_selection_doc(result)),
        ("R2B_ACTION_POLICY_RESULTS.json", build_action_policy_results_doc(result)),
        ("R2B_MODEL_FAMILY_SELECTION.json", build_model_family_selection_doc(result)),
        ("R2B_PREFERRED_MODEL_SPEC.json", build_preferred_model_spec_doc(result, commit_sha)),
    ):
        p = results_dir / name
        _write_json(p, doc)
        written.append(p)

    p = results_dir / "R2B_LEAKAGE_AUDIT.md"
    p.write_text(build_leakage_audit_md(result["leakage"]), encoding="utf-8")
    written.append(p)

    p = results_dir / "R2B_DEVELOPMENT_REPORT.md"
    p.write_text(build_development_report_md(result), encoding="utf-8")
    written.append(p)

    write_prediction_files(result)
    return written


def _print_summary(result: dict) -> None:
    print(f"R2B protocol:\n{R2_MODEL_PROTOCOL_VERSION}")
    print()
    print(f"Dataset:\n{result['dataset_version']}")
    print()
    for fold_id, fd in result["folds"].items():
        print(f"{fold_id} train / validation: {len(fd.train_rows)} / {len(fd.val_rows)}")
    print()
    for family in ("MULTINOMIAL_LOGISTIC_REGRESSION", "XGBOOST_MULTICLASS"):
        w = result["winners"][family]
        short = "LR" if family == "MULTINOMIAL_LOGISTIC_REGRESSION" else "XGB"
        mean = result["classification"]["results"][f"{family}:{w['config_id']}"]["mean"]
        print(f"BEST {short}:")
        print(w["config_id"])
        print(f"mean log_loss {mean['log_loss']} mean macro_pr_auc {mean['macro_pr_auc']}")
        print(f"policy {w['policy_id']}")
        if w["policy_id"] is not None:
            for fold_id in ("WF1", "WF2"):
                rs = w["policy_results"][w["policy_id"]]
                row = next(r for r in rs if r.fold_id == fold_id)
                print(
                    f"{fold_id} hit rate {row.selected['directional_hit_rate']} "
                    f"Wilson LB {row.selected['wilson_lower']}"
                )
        print()
    preferred = result["preferred"]
    print("PREFERRED:")
    print(f"{preferred.family}/{preferred.config_id}/{preferred.policy_id}")
    print()
    print(f"Development disposition:\n{result['gate'].disposition}")
    print()
    print("2025 model performance consumed:\nNO")
    print()
    print("2026 external holdout accessed:\nNO")


def main() -> int:
    import subprocess

    from .data import DatasetVerificationError
    from .develop import DevelopmentError
    from .protocol import DependencyVersionError
    from .verify import build_leakage_evidence

    try:
        result = run_development()
        repro = check_reproducibility()
        if not repro["all_ok"]:
            print("R2B BLOCKED: reproducibility check failed", file=sys.stderr)
            for c in repro["checks"]:
                if not c["ok"]:
                    print(f"  {c['check']}: {c['detail']}", file=sys.stderr)
            return 2
        all_fold_rows = [
            r for fd in result["folds"].values() for r in (*fd.train_rows, *fd.val_rows)
        ]
        leak = build_leakage_evidence(
            dataset_version_actual=result["dataset_version"], all_fold_rows=all_fold_rows,
            second_run_matches=True,
        )
        result["leakage"] = leak.as_dict()
        if leak.critical_fail:
            print("R2B BLOCKED: leakage-critical FAIL", file=sys.stderr)
            return 2
        commit_sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        written = write_reports(result, commit_sha)
    except (DatasetVerificationError, DevelopmentError, DependencyVersionError) as exc:
        print(f"R2B BLOCKED: {exc}", file=sys.stderr)
        return 2

    _print_summary(result)
    print(f"Reproducibility: all_ok={repro['all_ok']}")
    print("Reports written:")
    for p in written:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
