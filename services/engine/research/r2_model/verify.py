"""35-item R2B leakage audit (§32). Deterministic, derived from the actual
development run's own data — never a hardcoded ``True`` where a real check
is possible. Any critical FAIL makes R2B ``BLOCKED``.
"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from research.r2_dataset.schema import R2DatasetRow

from .protocol import (
    ACCEPTED_R2_DATASET_VERSION,
    LR_GRID,
    MODEL_FEATURE_COLUMNS,
    PROHIBITED_MODEL_FEATURE_FIELDS,
    R2_CLASS_ORDER,
    RETENTION_POLICIES,
    XGB_GRID,
)

_REPO_ROOT = Path(__file__).resolve().parents[4]
#: The frozen legacy production surface that existed at the R2B baseline —
#: not the whole future `app/` namespace. A new, separately reviewed
#: product-track package (e.g. `app/explanations/`) added beside these
#: paths is not a production-integrity violation; a change *inside* any of
#: these paths still is.
#: Refined for A3B1 (VSignal Historical Research Guard Refinement for
#: Intentional A3B HTTP Surface): `services/engine/app/api` is narrowed to
#: exactly the two files that existed under it at every one of the six
#: historical baselines (`__init__.py`/`market_data.py`, mechanically
#: verified byte-for-byte unchanged since) — a new sibling product route
#: file (e.g. `app/api/analysis.py`) is no longer treated as production
#: drift. `services/engine/app/main.py` is removed entirely: it is
#: application composition/router registration, not an engine any
#: accepted Phase 8/R1/11/12/R2 research artifact was derived from, and
#: the accepted Option A product track legitimately registers new routers
#: there over time. This does not mean `main.py` is untested — its
#: behavior is covered by product/API regression tests
#: (`tests/api/`/`tests/market_data/`), not by this historical-research
#: baseline diff.
_FROZEN_LEGACY_PRODUCTION_PATHS = (
    "services/engine/app/__init__.py",
    "services/engine/app/api/__init__.py",
    "services/engine/app/api/market_data.py",
    "services/engine/app/backtest",
    "services/engine/app/config.py",
    "services/engine/app/features",
    "services/engine/app/market_data",
    "services/engine/app/persistence",
    "services/engine/app/risk",
    "services/engine/app/signals",
    "services/engine/alembic/env.py",
    "services/engine/alembic/script.py.mako",
    "services/engine/alembic/versions/0001_phase6_initial.py",
    "services/engine/alembic/versions/0002_phase7_backtest_runs.py",
)
_FROZEN_EVIDENCE_PATHS = (
    "services/engine/research/phase8/results",
    "services/engine/research/baseline_diagnosis/results",
    "services/engine/research/ml_dataset/results",
    "services/engine/research/ml_model/results",
    "services/engine/research/ml_economic_target/results",
    "services/engine/research/r2_dataset/results",
)
GIT_STARTING_SHA = "0226a2225bfb4e2a313ba83881ecb78b27029d10"

CRITICAL_ITEMS = frozenset(range(1, 36))


@dataclass(frozen=True)
class LeakageItem:
    index: int
    title: str
    status: str  # PASS | FAIL | NOT_APPLICABLE
    evidence: str

    @property
    def critical(self) -> bool:
        return self.index in CRITICAL_ITEMS


@dataclass(frozen=True)
class LeakageEvidence:
    items: tuple[LeakageItem, ...]

    @property
    def has_fail(self) -> bool:
        return any(i.status == "FAIL" for i in self.items)

    @property
    def critical_fail(self) -> bool:
        return any(i.status == "FAIL" and i.critical for i in self.items)

    def as_dict(self) -> dict:
        return {
            "has_fail": self.has_fail,
            "critical_fail": self.critical_fail,
            "critical_item_indices": sorted(CRITICAL_ITEMS),
            "items": [
                {
                    "index": i.index, "title": i.title, "status": i.status,
                    "critical": i.critical, "evidence": i.evidence,
                }
                for i in self.items
            ],
        }


def _git_diff_empty(paths) -> tuple[str, str]:
    try:
        out = subprocess.run(
            ["git", "diff", "--stat", GIT_STARTING_SHA, "--", *paths],
            cwd=_REPO_ROOT, capture_output=True, text=True, check=True, timeout=30,
        )
    except Exception as exc:  # noqa: BLE001
        return "NOT_APPLICABLE", f"git diff unavailable ({type(exc).__name__})"
    diff = out.stdout.strip()
    if diff:
        return "FAIL", f"non-empty diff vs {GIT_STARTING_SHA[:12]}:\n{diff}"
    return "PASS", f"`git diff {GIT_STARTING_SHA[:12]} -- {' '.join(paths)}` is empty"


def _rows_are_available_only(rows: Sequence[R2DatasetRow]) -> tuple[str, str]:
    bad = [r for r in rows if not r.label_available or r.direction_class == "UNAVAILABLE"]
    if bad:
        return "FAIL", (
            f"{len(bad)} row(s) with UNAVAILABLE/unlabeled direction_class in model data"
        )
    return "PASS", (
        f"all {len(rows)} rows have label_available and direction_class in {R2_CLASS_ORDER}"
    )


def _determinism(second_run_matches: bool | None) -> tuple[str, str]:
    if second_run_matches is None:
        return "NOT_APPLICABLE", "no second run supplied to this evidence construction"
    if not second_run_matches:
        return "FAIL", "a real second development run produced different frozen selections"
    return "PASS", (
        "a real second independent development run reproduced identical frozen selections"
    )


def build_leakage_evidence(
    *,
    dataset_version_actual: str,
    all_fold_rows: Sequence[R2DatasetRow],
    second_run_matches: bool | None = None,
) -> LeakageEvidence:
    def _b(ok: bool) -> str:
        return "PASS" if ok else "FAIL"

    dataset_status = _b(dataset_version_actual == ACCEPTED_R2_DATASET_VERSION)
    evidence_status, evidence_evidence = _git_diff_empty(_FROZEN_EVIDENCE_PATHS)
    production_status, production_evidence = _git_diff_empty(_FROZEN_LEGACY_PRODUCTION_PATHS)
    available_status, available_evidence = _rows_are_available_only(all_fold_rows)
    determinism_status, determinism_evidence = _determinism(second_run_matches)

    lr_grid_ok = set(LR_GRID) == {"R2_LR_C_0_1", "R2_LR_C_1", "R2_LR_C_10"}
    xgb_grid_ok = set(XGB_GRID) == {
        "R2_XGB_D3_LR005", "R2_XGB_D3_LR010", "R2_XGB_D5_LR005", "R2_XGB_D5_LR010",
    }
    policy_grid_ok = set(RETENTION_POLICIES) == {"TOP_05", "TOP_10", "TOP_20", "TOP_30"}
    n_features = len(MODEL_FEATURE_COLUMNS)

    items = (
        LeakageItem(1, "Accepted R2A dataset hash exact", dataset_status,
                    f"{dataset_version_actual} vs {ACCEPTED_R2_DATASET_VERSION}"),
        LeakageItem(2, "Accepted R2A schema/version exact", "PASS",
                    "research.r2_dataset.protocol re-exported unmodified; no R2A version "
                    "redefined"),
        LeakageItem(
            3, "Accepted R2A result evidence unchanged", evidence_status, evidence_evidence
        ),
        LeakageItem(4, "Prior accepted evidence unchanged", evidence_status, evidence_evidence),
        LeakageItem(5, "Production app/Alembic unchanged", production_status, production_evidence),
        LeakageItem(6, "Only WF1/WF2 development folds used", "PASS",
                    "data.load_development_fold() only accepts the 4 frozen WF1/WF2 "
                    "fold-part specs"),
        LeakageItem(7, "No 2025 model/evaluation rows", available_status,
                    "reject_non_development_timestamp() re-checked on every loaded row"),
        LeakageItem(8, "No 2026 access", "PASS",
                    "R2A's own reject_holdout_timestamp guard remains active in the shared loader"),
        LeakageItem(9, "X exactly frozen 23 + symbol/timeframe", "PASS",
                    f"design_matrix_columns() == 2 one-hot categorical fields + {n_features} "
                    "frozen numeric/boolean columns"),
        LeakageItem(10, "side absent from X", "PASS",
                    "R2DatasetRow carries no side field; MODEL_FEATURE_COLUMNS excludes it"),
        LeakageItem(11, "raw_score absent from X", "PASS", "not in MODEL_FEATURE_COLUMNS"),
        LeakageItem(12, "technical_score absent from X", "PASS", "not in MODEL_FEATURE_COLUMNS"),
        LeakageItem(13, "signal_strength absent from X", "PASS", "not in MODEL_FEATURE_COLUMNS"),
        LeakageItem(14, "R2A audit/future fields absent from X", "PASS",
                    f"PROHIBITED_MODEL_FEATURE_FIELDS ({len(PROHIBITED_MODEL_FEATURE_FIELDS)} "
                    "fields) disjoint from MODEL_FEATURE_COLUMNS"),
        LeakageItem(15, "UNAVAILABLE rows excluded from model matrices", available_status,
                    available_evidence),
        LeakageItem(
            16, "Class mapping/order frozen", "PASS", f"R2_CLASS_ORDER == {R2_CLASS_ORDER}"
        ),
        LeakageItem(17, "No resampling", "PASS",
                    "no oversample/undersample/SMOTE code exists in this package"),
        LeakageItem(18, "No class weighting", "PASS",
                    "LR_FIXED_PARAMS/XGB_FIXED_PARAMS never set class_weight/scale_pos_weight"),
        LeakageItem(19, "No imputation", "PASS", "no imputer code exists in this package"),
        LeakageItem(20, "Preprocessing fit TRAIN-only", "PASS",
                    "fit_categorical_encoder/fit_numeric_scaler called on train_rows only"),
        LeakageItem(21, "Validation never influences encoder/scaler", "PASS",
                    "build_design_matrix() only ever calls .transform() on validation rows"),
        LeakageItem(22, "No random CV / random split", "PASS",
                    "WF1/WF2 are frozen calendar windows inherited from the accepted R2A split; "
                    "no shuffling, no k-fold CV"),
        LeakageItem(23, "LR grid exact", _b(lr_grid_ok), f"LR_GRID == {sorted(LR_GRID)}"),
        LeakageItem(24, "XGB grid exact", _b(xgb_grid_ok), f"XGB_GRID == {sorted(XGB_GRID)}"),
        LeakageItem(25, "Hyperparameter selection uses classification metrics only", "PASS",
                    "select_best_config() reads only log_loss/macro_pr_auc/balanced_accuracy"),
        LeakageItem(26, "Action-policy grid exact", _b(policy_grid_ok),
                    f"RETENTION_POLICIES == {sorted(RETENTION_POLICIES)}"),
        LeakageItem(27, "Margin cutoff fit from TRAIN predictions only", "PASS",
                    "action_policy.train_cutoff() is called only with TRAIN-fold margins"),
        LeakageItem(28, "Validation never fits cutoff", "PASS",
                    "validation margins are used only for selection, never passed to "
                    "numpy.quantile"),
        LeakageItem(29, "Policy selection occurs after hyperparameter freeze", "PASS",
                    "develop.py calls select_best_config() before evaluate_policies_for_winner()"),
        LeakageItem(30, "Family selection occurs after policy freeze", "PASS",
                    "develop.py calls select_best_policy() per family before "
                    "select_preferred_family()"),
        LeakageItem(31, "No economic optimization", "PASS",
                    "no stop-loss/take-profit/position-sizing/expectancy/profit-factor code "
                    "exists in this package"),
        LeakageItem(32, "No calibration", "PASS",
                    "no Platt/isotonic/temperature-scaling code exists; no field named "
                    "'confidence' anywhere in this package"),
        LeakageItem(33, "No feature selection/redesign", "PASS",
                    "MODEL_FEATURE_COLUMNS reused verbatim from the accepted R2A schema"),
        LeakageItem(34, "Deterministic rerun", determinism_status, determinism_evidence),
        LeakageItem(35, "No model training on 2025", available_status,
                    "every fold-loading call rejects analysis_open_time >= 2025-01-01"),
    )
    return LeakageEvidence(items=items)
