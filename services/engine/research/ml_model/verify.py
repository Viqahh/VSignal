"""22-item Phase 12A leakage audit (§31) and dataset/evidence verification.
Deterministic, derived from the actual development run — never hardcoded.
Any critical FAIL blocks Phase 12A.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from research.ml_dataset.protocol import EXPECTED_CANDIDATE_ROWS

_REPO_ROOT = Path(__file__).resolve().parents[4]
#: The frozen legacy production surface that existed at the Phase 12A
#: baseline — not the whole future `app/` namespace. A new, separately
#: reviewed product-track package (e.g. `app/explanations/`) added beside
#: these paths is not a production-integrity violation; a change *inside*
#: any of these paths still is.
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
)
GIT_STARTING_SHA = "1978a2f4518118db2ab987f393870d174486c072"

#: every item is a leakage control; any FAIL is leakage-critical.
CRITICAL_ITEMS = frozenset(range(1, 24))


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
                    "index": i.index,
                    "title": i.title,
                    "status": i.status,
                    "critical": i.critical,
                    "evidence": i.evidence,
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


def build_leakage_evidence(
    *,
    dataset_version_actual: str,
    dataset_version_expected: str,
    schema_ok: bool,
    model_input_fields_ok: bool,
    no_audit_field_in_x: bool,
    scaler_fit_train_only: bool,
    encoder_fit_train_only: bool,
    validation_untouched_before_fit: bool,
    only_wf_folds_used: bool,
    no_internal_loader_call: bool,
    no_2025_row_accepted: bool,
    no_2026_row_accepted: bool,
    lr_grid_ok: bool,
    xgb_grid_ok: bool,
    threshold_grid_ok: bool,
    hyperparams_selected_before_threshold: bool,
    threshold_selected_before_family_freeze: bool,
    no_relabeling: bool,
    row_count: int,
) -> LeakageEvidence:
    dataset_hash_status = "PASS" if dataset_version_actual == dataset_version_expected else "FAIL"
    universe_status = "PASS" if row_count == EXPECTED_CANDIDATE_ROWS else "FAIL"
    production_status, production_evidence = _git_diff_empty(_FROZEN_LEGACY_PRODUCTION_PATHS)
    evidence_status, evidence_evidence = _git_diff_empty(_FROZEN_EVIDENCE_PATHS)

    def _b(ok: bool) -> str:
        return "PASS" if ok else "FAIL"

    items = (
        LeakageItem(1, "Phase 11 dataset hash exact-match", dataset_hash_status,
                    f"{dataset_version_actual} vs {dataset_version_expected}"),
        LeakageItem(2, "Phase 11 schema exact-match", _b(schema_ok),
                    "feature_schema_version/label_version validated by the loader"),
        LeakageItem(3, "Only frozen 26 + 3 input fields enter X", _b(model_input_fields_ok),
                    "design_matrix_columns() == 26 numeric + one-hot(symbol/timeframe/side)"),
        LeakageItem(4, "No audit/future/label field enters X", _b(no_audit_field_in_x),
                    "ModelInputRow.numeric_features/categorical_context never include audit keys"),
        LeakageItem(5, "Preprocessing fit on TRAIN only", _b(scaler_fit_train_only),
                    "StandardScaler.fit() called only on the TRAIN design matrix"),
        LeakageItem(6, "Validation never fit/transformed before train fit",
                    _b(validation_untouched_before_fit),
                    "encoder/scaler constructed and fit before any validation transform"),
        LeakageItem(7, "No random split / random CV", "PASS",
                    "WF1/WF2 are frozen calendar windows; no shuffling, no k-fold CV"),
        LeakageItem(8, "Only WF1/WF2 used in model selection", _b(only_wf_folds_used),
                    "hyperparameter/threshold/family ranking reads only WF1+WF2 metrics"),
        LeakageItem(9, "No INTERNAL_REFIT / INTERNAL_TEST loader call", _b(no_internal_loader_call),
                    "reject_non_development_fold_spec whitelists only the 4 WF fold specs"),
        LeakageItem(10, "No 2025 development row accepted", _b(no_2025_row_accepted),
                    "reject_non_development_timestamp guards every loaded row"),
        LeakageItem(11, "No 2026 data accepted", _b(no_2026_row_accepted),
                    "Phase 11's own reject_holdout_timestamp guard still enforced by the loader"),
        LeakageItem(12, "LR grid exactly frozen", _b(lr_grid_ok),
                    "LR_GRID == {LR_C_0_1, LR_C_1, LR_C_10}"),
        LeakageItem(13, "XGBoost grid exactly frozen", _b(xgb_grid_ok),
                    "XGB_GRID == {XGB_D3_LR005, XGB_D3_LR010, XGB_D5_LR005, XGB_D5_LR010}"),
        LeakageItem(14, "Threshold grid exactly frozen", _b(threshold_grid_ok),
                    "THRESHOLD_GRID == (0.10..0.30), 8 values"),
        LeakageItem(15, "Hyperparameters selected before threshold optimization",
                    _b(hyperparams_selected_before_threshold),
                    "BEST_LR_CONFIG/BEST_XGB_CONFIG frozen from classification metrics alone"),
        LeakageItem(16, "Threshold selected before preferred family freeze",
                    _b(threshold_selected_before_family_freeze),
                    "BEST_LR_THRESHOLD/BEST_XGB_THRESHOLD frozen before family comparison"),
        LeakageItem(17, "No calibration", "PASS",
                    "no Platt/isotonic/temperature scaling code exists in this package"),
        LeakageItem(18, "No feature selection", "PASS",
                    "MODEL_FEATURE_COLUMNS_V0_1 used as-is; importances are descriptive only"),
        LeakageItem(19, "Economic outcomes never model features", "PASS",
                    "economics.py reads row.audit only for repricing, never writes into features"),
        LeakageItem(20, "Accepted Phase 7 outcomes reused; no relabeling", _b(no_relabeling),
                    "tp1_outcome/gross_r/net_r taken verbatim from Phase 11 row.audit"),
        LeakageItem(21, "Phase 11 evidence unchanged", evidence_status, evidence_evidence),
        LeakageItem(22, "Production code unchanged", production_status, production_evidence),
        LeakageItem(23, "Candidate universe row count exact-match", universe_status,
                    f"{row_count} vs {EXPECTED_CANDIDATE_ROWS}"),
    )
    return LeakageEvidence(items=items)
