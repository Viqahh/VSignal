"""Orchestrates R2B: verify accepted R2A identity + dependencies -> load
WF1/WF2 -> train the frozen LR/XGB grids -> select hyperparameters -> fit
TRAIN-only directional-margin cutoffs -> select retention policy -> select
preferred family -> predictive development gate -> leakage audit -> write
evidence.

Trains/evaluates on WF1 and WF2 development folds only, over the accepted,
frozen R2A dataset. Never reads 2025 model-performance or the 2026 external
holdout. No economic optimization, no calibration, no feature/label change.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from research.r2_dataset.schema import R2DatasetRow

from . import action_policy as ap
from . import models as mdl
from . import preprocess as pp
from .data import load_development_fold, verify_accepted_dataset
from .metrics import (
    classification_metrics,
    mean_metrics,
    naive_majority_comparator_metrics,
    naive_prevalence_comparator_metrics,
)
from .protocol import (
    CLASS_TO_INT,
    LR_GRID,
    RETENTION_POLICIES,
    SEED,
    XGB_GRID,
    verify_dependency_versions,
)
from .selection import (
    FamilyCandidate,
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
    / "r2_dataset" / "data" / "r2-full-market-dataset-v0.1" / "rows.jsonl.gz"
)

_FOLDS = (
    ("WF1", "WF1_TRAIN", "WF1_VALIDATION"),
    ("WF2", "WF2_TRAIN", "WF2_VALIDATION"),
)
_FAMILIES = (
    ("MULTINOMIAL_LOGISTIC_REGRESSION", LR_GRID, mdl.build_lr, True),
    ("XGBOOST_MULTICLASS", XGB_GRID, mdl.build_xgb, False),
)


class DevelopmentError(RuntimeError):
    """A blocking dataset/dependency/leakage failure. R2B = BLOCKED."""


@dataclass(frozen=True)
class FoldData:
    train_rows: list[R2DatasetRow]
    val_rows: list[R2DatasetRow]


def _load_folds(rows_path: Path, *, strict: bool = True) -> dict[str, FoldData]:
    out: dict[str, FoldData] = {}
    for fold_id, train_spec, val_spec in _FOLDS:
        train_rows = load_development_fold(rows_path, train_spec, strict=strict)
        val_rows = load_development_fold(rows_path, val_spec, strict=strict)
        out[fold_id] = FoldData(train_rows=train_rows, val_rows=val_rows)
    return out


def _fit_and_predict(
    *, config_id: str, build_fn, scale: bool, train_rows, val_rows,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Returns (train_proba, val_proba, y_train, y_val)."""
    encoder = pp.fit_categorical_encoder(train_rows)
    scaler = pp.fit_numeric_scaler(train_rows) if scale else None

    x_train = pp.build_design_matrix(train_rows, encoder=encoder, numeric_scaler=scaler)
    x_val = pp.build_design_matrix(val_rows, encoder=encoder, numeric_scaler=scaler)
    y_train = pp.labels_array(train_rows)
    y_val = pp.labels_array(val_rows)

    model = build_fn(config_id)
    model.fit(x_train, y_train)
    train_proba = model.predict_proba(x_train)
    val_proba = model.predict_proba(x_val)
    return train_proba, val_proba, y_train, y_val


def run_classification_grid(folds: dict[str, FoldData]) -> dict:
    """Train every frozen LR/XGB config on every fold; return per-(family,
    config,fold) classification metrics + naive comparators + train/val
    probabilities (needed later for the winner's action-policy evaluation —
    never refit)."""
    results: dict[str, dict] = {}
    predictions: dict[str, dict[str, dict[str, np.ndarray]]] = {}
    for family, grid, build_fn, scale in _FAMILIES:
        for config_id in grid:
            key = f"{family}:{config_id}"
            per_fold: dict[str, dict] = {}
            preds_by_fold: dict[str, dict[str, np.ndarray]] = {}
            for fold_id, fold_data in folds.items():
                train_proba, val_proba, y_train, y_val = _fit_and_predict(
                    config_id=config_id, build_fn=build_fn, scale=scale,
                    train_rows=fold_data.train_rows, val_rows=fold_data.val_rows,
                )
                metrics = classification_metrics(y_val, val_proba)
                train_prevalence = np.array(
                    [np.mean(y_train == i) for i in range(len(CLASS_TO_INT))]
                )
                majority_class = int(np.argmax(np.bincount(y_train, minlength=3)))
                naive_prev = naive_prevalence_comparator_metrics(y_val, train_prevalence)
                naive_maj = naive_majority_comparator_metrics(y_val, majority_class)
                per_fold[fold_id] = {
                    "metrics": metrics, "naive_prevalence_comparator": naive_prev,
                    "naive_majority_comparator": naive_maj,
                }
                preds_by_fold[fold_id] = {"train": train_proba, "val": val_proba}
            mean = mean_metrics([per_fold[f]["metrics"] for f in folds])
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


def evaluate_policies_for_winner(
    *, folds: dict[str, FoldData], preds_by_fold: dict[str, dict[str, np.ndarray]],
) -> dict[str, list[PolicyFoldResult]]:
    results: dict[str, list[PolicyFoldResult]] = {p: [] for p in RETENTION_POLICIES}
    for fold_id, fold_data in folds.items():
        train_proba = preds_by_fold[fold_id]["train"]
        val_proba = preds_by_fold[fold_id]["val"]
        val_rows = fold_data.val_rows
        y_val = pp.labels_array(val_rows)

        _train_pred, train_margin, train_eligible = ap.directional_margins(train_proba)
        train_margin_eligible = train_margin[train_eligible]

        val_predicted, val_margin, val_eligible = ap.directional_margins(val_proba)

        for policy_id, fraction in RETENTION_POLICIES.items():
            cutoff = ap.train_cutoff(train_margin_eligible, fraction)
            selected = ap.select_validation(val_predicted, val_margin, val_eligible, cutoff)
            selected_metrics = ap.selected_metrics(
                val_rows=val_rows, predicted=val_predicted, y_true=y_val, selected=selected,
            )
            results[policy_id].append(
                PolicyFoldResult(
                    policy_id=policy_id, fold_id=fold_id, nominal_retention=fraction,
                    train_cutoff=cutoff, selected=selected_metrics,
                )
            )
    return results


def build_family_candidate(
    *, family: str, config_id: str, policy_id: str,
    policy_results: dict[str, list[PolicyFoldResult]], mean_log_loss: float,
) -> FamilyCandidate:
    rs = policy_results[policy_id]
    worst = min(r.selected["directional_hit_rate"] for r in rs)
    mean_hit = sum(r.selected["directional_hit_rate"] for r in rs) / len(rs)
    mean_wilson = sum(r.selected["wilson_lower"] for r in rs) / len(rs)
    mean_contam = sum(r.selected["NO_TRADE_contamination_rate"] for r in rs) / len(rs)
    return FamilyCandidate(
        family=family, config_id=config_id, policy_id=policy_id,
        worst_fold_hit_rate=worst, mean_hit_rate=mean_hit, mean_wilson_lb=mean_wilson,
        mean_contamination=mean_contam, mean_log_loss=mean_log_loss,
    )


def build_concentration_report(
    selected_rows_by_fold: dict[str, list[R2DatasetRow]],
    preferred_by_fold: dict[str, PolicyFoldResult],
) -> dict:
    """§34 concentration diagnostics for the preferred selected validation
    subsets, by symbol/timeframe/predicted side. ``by_predicted_side`` is
    derived from the frozen preferred policy's own selected-metrics counts
    (``predicted_BUY_count``/``predicted_SELL_count``/``selected_count`` —
    the same numbers already reported per fold/policy), never from true
    labels. Warnings are diagnostic only — they never alter the frozen
    policy or the development gate."""
    from .protocol import (
        CONCENTRATION_WARN_SIDE,
        CONCENTRATION_WARN_SYMBOL,
        CONCENTRATION_WARN_TIMEFRAME,
    )

    out: dict = {}
    for fold_id, rows in selected_rows_by_fold.items():
        total = len(rows)
        if total == 0:
            out[fold_id] = {
                "warnings": [], "by_symbol": {}, "by_timeframe": {}, "by_predicted_side": {},
                "total_selected": 0,
            }
            continue

        def _shares(key, rows=rows, total=total):
            counts: dict[str, int] = {}
            for r in rows:
                k = key(r)
                counts[k] = counts.get(k, 0) + 1
            return {k: v / total for k, v in sorted(counts.items())}

        by_symbol = _shares(lambda r: r.symbol)
        by_timeframe = _shares(lambda r: r.timeframe)

        selected = preferred_by_fold[fold_id].selected
        assert selected["selected_count"] == total, (
            f"{fold_id}: selected_count {selected['selected_count']} != "
            f"len(selected_rows_by_fold) {total}"
        )
        by_predicted_side = {
            "BUY": selected["predicted_BUY_count"] / total,
            "SELL": selected["predicted_SELL_count"] / total,
        }

        warnings: list[str] = []
        for sym, share in by_symbol.items():
            if share > CONCENTRATION_WARN_SYMBOL:
                warnings.append(f"symbol {sym} share {share:.3f} > {CONCENTRATION_WARN_SYMBOL}")
        for tf, share in by_timeframe.items():
            if share > CONCENTRATION_WARN_TIMEFRAME:
                warnings.append(
                    f"timeframe {tf} share {share:.3f} > {CONCENTRATION_WARN_TIMEFRAME}"
                )
        for side, share in by_predicted_side.items():
            if share > CONCENTRATION_WARN_SIDE:
                warnings.append(
                    f"predicted side {side} share {share:.3f} > {CONCENTRATION_WARN_SIDE}"
                )

        out[fold_id] = {
            "warnings": warnings, "by_symbol": by_symbol, "by_timeframe": by_timeframe,
            "by_predicted_side": by_predicted_side, "total_selected": total,
        }
    return out


def run_development(rows_path: Path = ROWS_PATH, *, strict: bool = True) -> dict:
    np.random.seed(SEED)

    verify_dependency_versions()
    actual_version, actual_row_count = verify_accepted_dataset(rows_path, strict=strict)

    folds = _load_folds(rows_path, strict=strict)
    all_fold_rows = [
        r for fd in folds.values() for r in (*fd.train_rows, *fd.val_rows)
    ]

    classification = run_classification_grid(folds)
    best_config = select_hyperparameters(classification)

    winners: dict[str, dict] = {}
    for family, _grid, *_ in _FAMILIES:
        config_id = best_config[family]
        key = f"{family}:{config_id}"
        preds_by_fold = classification["predictions"][key]
        policy_results = evaluate_policies_for_winner(folds=folds, preds_by_fold=preds_by_fold)
        policy_id = select_best_policy(policy_results)
        mean_log_loss = classification["results"][key]["mean"]["log_loss"]
        winners[family] = {
            "config_id": config_id, "preds_by_fold": preds_by_fold,
            "policy_results": policy_results, "policy_id": policy_id,
            "mean_log_loss": mean_log_loss,
        }

    candidates = []
    for family, w in winners.items():
        if w["policy_id"] is None:
            continue
        candidates.append(
            build_family_candidate(
                family=family, config_id=w["config_id"], policy_id=w["policy_id"],
                policy_results=w["policy_results"], mean_log_loss=w["mean_log_loss"],
            )
        )
    if not candidates:
        raise DevelopmentError(
            "no family produced an eligible retention policy (>=1000 selected in both "
            "WF1/WF2 validation) — R2B cannot freeze a preferred model"
        )
    preferred = select_preferred_family(candidates)

    preferred_family = preferred.family
    preferred_config = winners[preferred_family]["config_id"]
    preferred_policy = preferred.policy_id
    preferred_results = winners[preferred_family]["policy_results"][preferred_policy]
    preferred_by_fold = {r.fold_id: r for r in preferred_results}

    selected_counts = {fid: r.selected["selected_count"] for fid, r in preferred_by_fold.items()}
    hit_rates = {fid: r.selected["directional_hit_rate"] for fid, r in preferred_by_fold.items()}
    wilson_lbs = {fid: r.selected["wilson_lower"] for fid, r in preferred_by_fold.items()}

    preferred_key = f"{preferred_family}:{preferred_config}"
    preferred_metrics_by_fold = classification["results"][preferred_key]["per_fold"]
    preferred_log_loss = {
        fid: preferred_metrics_by_fold[fid]["metrics"]["log_loss"] for fid in folds
    }
    naive_log_loss = {
        fid: preferred_metrics_by_fold[fid]["naive_prevalence_comparator"]["log_loss"]
        for fid in folds
    }
    buy_pr_auc = {
        fid: preferred_metrics_by_fold[fid]["metrics"]["per_class"]["BUY"]["pr_auc"]
        for fid in folds
    }
    sell_pr_auc = {
        fid: preferred_metrics_by_fold[fid]["metrics"]["per_class"]["SELL"]["pr_auc"]
        for fid in folds
    }
    buy_prevalence = {
        fid: preferred_metrics_by_fold[fid]["metrics"]["per_class"]["BUY"]["prevalence"]
        for fid in folds
    }
    sell_prevalence = {
        fid: preferred_metrics_by_fold[fid]["metrics"]["per_class"]["SELL"]["prevalence"]
        for fid in folds
    }

    preferred_preds = winners[preferred_family]["preds_by_fold"]
    selected_rows_by_fold: dict[str, list[R2DatasetRow]] = {}
    for fold_id, fold_data in folds.items():
        train_proba = preferred_preds[fold_id]["train"]
        _tp, train_margin, train_eligible = ap.directional_margins(train_proba)
        fraction = RETENTION_POLICIES[preferred_policy]
        cutoff = ap.train_cutoff(train_margin[train_eligible], fraction)
        val_proba = preferred_preds[fold_id]["val"]
        val_predicted, val_margin, val_eligible = ap.directional_margins(val_proba)
        selected = ap.select_validation(val_predicted, val_margin, val_eligible, cutoff)
        selected_rows_by_fold[fold_id] = [
            r for r, s in zip(fold_data.val_rows, selected, strict=True) if s
        ]

    concentration = build_concentration_report(selected_rows_by_fold, preferred_by_fold)

    leak = build_leakage_evidence(
        dataset_version_actual=actual_version, all_fold_rows=all_fold_rows,
    )
    leak_dict = leak.as_dict()

    gate = evaluate_development_gate(
        selected_counts=selected_counts, directional_hit_rates=hit_rates,
        wilson_lower_bounds=wilson_lbs, preferred_log_loss_by_fold=preferred_log_loss,
        naive_log_loss_by_fold=naive_log_loss, buy_pr_auc_by_fold=buy_pr_auc,
        sell_pr_auc_by_fold=sell_pr_auc, buy_prevalence_by_fold=buy_prevalence,
        sell_prevalence_by_fold=sell_prevalence, leakage_critical_fail=leak.critical_fail,
    )

    return {
        "dataset_version": actual_version,
        "row_count": actual_row_count,
        "folds": folds,
        "classification": classification,
        "best_config": best_config,
        "winners": winners,
        "preferred": preferred,
        "preferred_by_fold": preferred_by_fold,
        "concentration": concentration,
        "leakage": leak_dict,
        "gate": gate,
        "selected_rows_by_fold": selected_rows_by_fold,
    }


def _selected_row_ids(result: dict) -> dict[str, list[str]]:
    return {
        fold_id: sorted(r.row_id for r in rows)
        for fold_id, rows in result["selected_rows_by_fold"].items()
    }


def check_reproducibility(
    rows_path: Path = ROWS_PATH, *, tolerance: float = 1e-9, strict: bool = True
) -> dict:
    a = run_development(rows_path, strict=strict)
    b = run_development(rows_path, strict=strict)

    checks: list[dict] = []

    def _eq(name: str, x, y) -> None:
        checks.append({"check": name, "ok": x == y, "detail": f"{x!r} vs {y!r}"[:500]})

    _eq("best_config", a["best_config"], b["best_config"])
    _eq("preferred_family", a["preferred"].family, b["preferred"].family)
    _eq("preferred_config", a["preferred"].config_id, b["preferred"].config_id)
    _eq("preferred_policy", a["preferred"].policy_id, b["preferred"].policy_id)
    _eq("gate_disposition", a["gate"].disposition, b["gate"].disposition)
    _eq("selected_row_ids", _selected_row_ids(a), _selected_row_ids(b))

    for family, w_a in a["winners"].items():
        w_b = b["winners"][family]
        if w_a["policy_id"] is None or w_b["policy_id"] is None:
            _eq(f"{family}:policy_id", w_a["policy_id"], w_b["policy_id"])
            continue
        for fold_id in a["folds"]:
            ra = next(r for r in w_a["policy_results"][w_a["policy_id"]] if r.fold_id == fold_id)
            rb = next(r for r in w_b["policy_results"][w_b["policy_id"]] if r.fold_id == fold_id)
            _eq(f"{family}:{fold_id}:train_cutoff",
                round(ra.train_cutoff, 9), round(rb.train_cutoff, 9))

    for key in a["classification"]["results"]:
        ma = a["classification"]["results"][key]["mean"]
        mb = b["classification"]["results"][key]["mean"]
        for metric in ("log_loss", "accuracy", "balanced_accuracy", "macro_f1", "macro_pr_auc"):
            va, vb = ma.get(metric), mb.get(metric)
            ok = (va is None and vb is None) or (
                va is not None and vb is not None and abs(va - vb) <= tolerance
            )
            checks.append(
                {"check": f"{key}:{metric}_within_tolerance", "ok": ok, "detail": f"{va} vs {vb}"}
            )

    all_ok = all(c["ok"] for c in checks)
    return {"all_ok": all_ok, "checks": checks, "first": a, "second": b}
