"""End-to-end Phase 12A development on a synthetic (hand-built, fast)
dataset large enough to exercise real threshold eligibility, gate
evaluation, reproducibility, and report/spec serialization — no real
multi-year candle pipeline needed.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.ml_model import develop as dv
from research.ml_model import report as rpt
from research.ml_model.develop import FoldData

from .conftest import make_fold_rows


def _big_synthetic_folds() -> dict[str, FoldData]:
    wf1_train = make_fold_rows(2500, start=datetime(2022, 1, 1, tzinfo=UTC), seed=10)
    wf1_val = make_fold_rows(1200, start=datetime(2023, 1, 1, tzinfo=UTC), seed=11)
    wf2_train = make_fold_rows(3500, start=datetime(2022, 1, 1, tzinfo=UTC), seed=12)
    wf2_val = make_fold_rows(1200, start=datetime(2024, 1, 1, tzinfo=UTC), seed=13)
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
    assert set(result["best_config"]) == {"LOGISTIC_REGRESSION", "XGBOOST"}
    assert result["preferred"].family in ("LOGISTIC_REGRESSION", "XGBOOST")
    assert result["gate"].disposition in (
        "SUPPORTED_FOR_INTERNAL_TEST", "NOT_SUPPORTED_FOR_INTERNAL_TEST", "BLOCKED",
    )
    # every winner's per-threshold result covers the full frozen grid
    for w in result["winners"].values():
        assert set(w["threshold_results"]) == {0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.25, 0.30}


def test_reproducibility_identical_on_rerun(patched_development):
    repro = dv.check_reproducibility()
    assert repro["all_ok"] is True, [c for c in repro["checks"] if not c["ok"]]


def test_preferred_model_spec_serializes_with_no_2025_or_2026_fields(patched_development):
    result = dv.run_development()
    spec = rpt.build_preferred_model_spec_doc(result, commit_sha="deadbeef")
    for key in (
        "model_protocol_version", "model_family", "model_config_id",
        "exact_hyperparameters", "preprocess_version", "dataset_version",
        "feature_schema_version", "label_version", "split_version", "model_input",
        "threshold_policy_version", "raw_probability_threshold", "development_fold_ids",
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
    assert "2025 internal test accessed: NO" in md
    assert "2026 external holdout accessed: NO" in md
    leakage_md = rpt.build_leakage_audit_md(result["leakage"].as_dict())
    assert "has_fail" in leakage_md
