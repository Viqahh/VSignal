"""End-to-end Phase 12R development on a synthetic (hand-built, fast)
dataset large enough to exercise real retention-policy eligibility, gate
evaluation, reproducibility, and report/spec serialization — no real
multi-year candle pipeline needed."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.ml_economic_target import develop as dv
from research.ml_economic_target import report as rpt
from research.ml_economic_target.develop import FoldData

from .conftest import make_fold_rows


def _big_synthetic_folds() -> dict[str, FoldData]:
    # validation folds must be large enough that even TOP_05 (5% retention)
    # can clear MIN_SELECTED_PER_VALIDATION_FOLD = 1000.
    wf1_train = make_fold_rows(4000, start=datetime(2022, 1, 1, tzinfo=UTC), seed=10)
    wf1_val = make_fold_rows(4000, start=datetime(2023, 1, 1, tzinfo=UTC), seed=11)
    wf2_train = make_fold_rows(5000, start=datetime(2022, 1, 1, tzinfo=UTC), seed=12)
    wf2_val = make_fold_rows(4000, start=datetime(2024, 1, 1, tzinfo=UTC), seed=13)
    return {
        "WF1": FoldData(train_rows=wf1_train, val_rows=wf1_val),
        "WF2": FoldData(train_rows=wf2_train, val_rows=wf2_val),
    }


@pytest.fixture
def patched_development(monkeypatch):
    folds = _big_synthetic_folds()

    def _fake_load_folds(rows_path, *, strict=True):
        return folds

    def _fake_verify_dataset_hash(path, *, expected_dataset_version, strict=True):
        return expected_dataset_version, 186158

    monkeypatch.setattr(dv, "_load_folds", _fake_load_folds)
    monkeypatch.setattr(dv, "verify_dataset_hash", _fake_verify_dataset_hash)
    return folds


def test_run_development_end_to_end(patched_development):
    result = dv.run_development()
    assert set(result["best_config"]) == {"RIDGE_REGRESSION", "XGBOOST_REGRESSION"}
    assert result["preferred"].family in ("RIDGE_REGRESSION", "XGBOOST_REGRESSION")
    assert result["gate"].disposition in (
        "SUPPORTED_FOR_INTERNAL_TEST", "NOT_SUPPORTED_FOR_INTERNAL_TEST", "BLOCKED",
    )
    for w in result["winners"].values():
        assert set(w["policy_results"]) == {"TOP_05", "TOP_10", "TOP_20", "TOP_30"}
    assert result["leakage"].items[28].index == 29  # reproducibility deferred at this point
    assert result["leakage"].items[28].status == "NOT_APPLICABLE"


def test_target_distribution_and_alignment_exclude_2025(patched_development):
    result = dv.run_development()
    blob = str(result["target_distribution"]) + str(result["target_alignment"])
    assert "2025" not in blob


def test_reproducibility_identical_on_rerun(patched_development):
    repro = dv.check_reproducibility()
    assert repro["all_ok"] is True, [c for c in repro["checks"] if not c["ok"]]


def test_preferred_model_spec_serializes_with_no_2025_or_2026_fields(patched_development):
    result = dv.run_development()
    spec = rpt.build_preferred_model_spec_doc(result, commit_sha="deadbeef")
    for key in (
        "economic_model_protocol_version", "economic_target_version", "model_family",
        "model_config_id", "exact_hyperparameters", "preprocess_version", "dataset_version",
        "feature_schema_version", "model_input", "filter_policy_id",
        "nominal_retention_fraction", "fold_train_cutoffs", "development_fold_ids",
        "development_disposition", "dependency_versions", "seed", "created_from_commit",
    ):
        assert key in spec
    assert spec["development_fold_ids"] == ["WF1", "WF2"]
    blob = str(spec)
    assert "2025" not in blob
    assert "2026" not in blob
    assert set(spec["model_input"]["categorical_context_names"]) == {"symbol", "timeframe", "side"}
    assert len(spec["model_input"]["numeric_feature_names"]) == 26


def test_development_report_and_leakage_audit_render(patched_development):
    result = dv.run_development()
    md = rpt.build_development_report_md(result)
    assert "2025 model-performance data: UNCONSUMED" in md
    assert "2026 external holdout: UNTOUCHED" in md
    leakage_md = rpt.build_leakage_audit_md(result["leakage"].as_dict())
    assert "has_fail" in leakage_md
