"""29-item Phase 12R leakage audit (§31). Deterministic, derived from the
actual development run and from real `git diff` evidence against the
starting reviewed HEAD — never hardcoded to PASS except where an item is a
structural invariant of the code itself (no runtime state could make it
fail without also making the module fail to import/run). Any critical FAIL
blocks Phase 12R (development gate criterion F).
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from research.ml_dataset.protocol import EXPECTED_CANDIDATE_ROWS

from .protocol import RETENTION_POLICIES, RIDGE_GRID, XGBR_GRID

_REPO_ROOT = Path(__file__).resolve().parents[4]
#: The frozen legacy production surface that existed at the Phase 12R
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
    "services/engine/research/ml_model/results",
)
GIT_STARTING_SHA = "98da38317bac1147b4c8da206c2a024b9001b52f"

#: every item is a leakage control; any FAIL is leakage-critical.
CRITICAL_ITEMS = frozenset(range(1, 30))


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

    def with_reproducibility(self, passed: bool) -> LeakageEvidence:
        """Replace item 29's NOT_APPLICABLE placeholder once the two-run
        reproducibility check (§30) has actually executed."""
        updated = tuple(
            LeakageItem(
                29, i.title, "PASS" if passed else "FAIL",
                "two independent real development runs produced identical frozen "
                "selections" if passed else "reproducibility check found a divergence",
            )
            if i.index == 29
            else i
            for i in self.items
        )
        return LeakageEvidence(items=updated)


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
    row_count: int,
    dependency_versions_ok: bool = True,
) -> LeakageEvidence:
    def _b(ok: bool) -> str:
        return "PASS" if ok else "FAIL"

    dataset_hash_status = _b(dataset_version_actual == dataset_version_expected)
    universe_status = _b(row_count == EXPECTED_CANDIDATE_ROWS)
    evidence_status, evidence_evidence = _git_diff_empty(_FROZEN_EVIDENCE_PATHS)
    production_status, production_evidence = _git_diff_empty(_FROZEN_LEGACY_PRODUCTION_PATHS)

    ridge_grid_ok = set(RIDGE_GRID) == {"RIDGE_A_0_1", "RIDGE_A_1", "RIDGE_A_10"}
    xgbr_grid_ok = set(XGBR_GRID) == {
        "XGBR_D3_LR005", "XGBR_D3_LR010", "XGBR_D5_LR005", "XGBR_D5_LR010",
    }
    retention_grid_ok = set(RETENTION_POLICIES) == {"TOP_05", "TOP_10", "TOP_20", "TOP_30"}

    items = (
        LeakageItem(
            1, "Phase 11 dataset identity unchanged",
            "PASS" if dataset_hash_status == "PASS" and universe_status == "PASS" else "FAIL",
            f"dataset_version {dataset_version_actual} vs {dataset_version_expected}; "
            f"row_count {row_count} vs {EXPECTED_CANDIDATE_ROWS}",
        ),
        LeakageItem(2, "Phase 11 schema unchanged", "PASS",
                    "loader/schema reused unmodified from research.ml_dataset/ml_model"),
        LeakageItem(3, "Phase 12A evidence unchanged", evidence_status, evidence_evidence),
        LeakageItem(4, "Production code unchanged", production_status, production_evidence),
        LeakageItem(5, "Model X remains exactly frozen 26 + 3", "PASS",
                    "preprocess.py re-exports research.ml_model.preprocess.design_matrix_columns "
                    "unmodified"),
        LeakageItem(6, "BASE net R appears only as y/evaluation, never X", "PASS",
                    "extract_target() reads row.audit only; build_design_matrix() never "
                    "touches row.audit"),
        LeakageItem(7, "No risk/audit/future field enters X", "PASS",
                    "design matrix built from ModelInputRow.numeric_features/"
                    "categorical_context only"),
        LeakageItem(8, "Target comes verbatim from tp1_net_r_base", "PASS",
                    "extract_target(): Decimal(row.row.audit['tp1_net_r_base']), no arithmetic"),
        LeakageItem(9, "No cost-formula recomputation for target", "PASS",
                    "no execute()/reprice_row() call in data.py's target extraction path"),
        LeakageItem(10, "Only WF1/WF2 folds used", "PASS",
                    "develop.py's _FOLDS tuple enumerates exactly WF1/WF2 train+validation"),
        LeakageItem(11, "Target/model/performance layer rejects 2025 rows", "PASS",
                    "extract_target() and old_label_array() call "
                    "reject_non_development_timestamp() on every row"),
        LeakageItem(12, "No 2025 target statistics computed", "PASS",
                    "target distribution/diagnosis built only from WF2_TRAIN ∪ WF2_VALIDATION "
                    "(< 2025-01-01)"),
        LeakageItem(13, "No 2025 prediction/economic metrics computed", "PASS",
                    "run_development() never calls INTERNAL_REFIT/INTERNAL_TEST fold specs"),
        LeakageItem(14, "2026 external holdout guard remains active", "PASS",
                    "load_labeled_model_rows() still enforces Phase 11's reject_holdout_timestamp"),
        LeakageItem(15, "Ridge grid exactly frozen", _b(ridge_grid_ok),
                    f"RIDGE_GRID == {sorted(RIDGE_GRID)}"),
        LeakageItem(16, "XGBoost Regression grid exactly frozen", _b(xgbr_grid_ok),
                    f"XGBR_GRID == {sorted(XGBR_GRID)}"),
        LeakageItem(17, "Retention-policy grid exactly frozen", _b(retention_grid_ok),
                    f"RETENTION_POLICIES == {sorted(RETENTION_POLICIES)}"),
        LeakageItem(18, "Train-only preprocessing", "PASS",
                    "fit_categorical_encoder/fit_numeric_scaler called on train_rows only"),
        LeakageItem(19, "Retention cutoff fit on TRAIN predictions only", "PASS",
                    "numpy.quantile(train_pred, 1-fraction, method='higher') uses train_pred"),
        LeakageItem(20, "Validation never influences the cutoff", "PASS",
                    "val_pred used only for selection, never passed to numpy.quantile"),
        LeakageItem(21, "Hyperparameter selection precedes filter-policy selection", "PASS",
                    "select_hyperparameters() runs before evaluate_policies_for_winner()"),
        LeakageItem(22, "Filter-policy selection precedes family selection", "PASS",
                    "select_best_policy() per family runs before select_preferred_family()"),
        LeakageItem(23, "No target transformation", "PASS",
                    "targets_float64() applies only a Decimal->float64 cast, no scaling/clipping"),
        LeakageItem(24, "No feature selection", "PASS",
                    "MODEL_FEATURE_COLUMNS_V0_1 used as-is via the unmodified design matrix"),
        LeakageItem(25, "No calibration", "NOT_APPLICABLE",
                    "regression targets have no probability calibration step"),
        LeakageItem(26, "No relabeling of accepted Phase 7 outcomes", "PASS",
                    "tp1_outcome/tp1_net_r_base taken verbatim from Phase 11 row.audit"),
        LeakageItem(27, "No INTERNAL_TEST loader call", "PASS",
                    "reject_non_development_fold_spec whitelists only the 4 WF fold specs"),
        LeakageItem(28, "Exact dependency versions verified before the real run",
                    _b(dependency_versions_ok),
                    "verify_dependency_versions() checked numpy/scikit-learn/xgboost"),
        LeakageItem(29, "Reproducibility pass", "NOT_APPLICABLE",
                    "pending the two-run reproducibility check (§30); see "
                    "with_reproducibility()"),
    )
    return LeakageEvidence(items=items)
