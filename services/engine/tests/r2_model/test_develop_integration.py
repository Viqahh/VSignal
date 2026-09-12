"""End-to-end R2B development on a synthetic (hand-built, fast) dataset
large enough to exercise real retention-policy eligibility, gate
evaluation, reproducibility, and report/spec serialization — no real
multi-year candle pipeline needed."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.r2_model import develop as dv
from research.r2_model import report as rpt
from research.r2_model.develop import FoldData

from .conftest import make_fold_rows


def _big_synthetic_folds() -> dict[str, FoldData]:
    wf1_train = make_fold_rows(2500, start=datetime(2022, 1, 1, tzinfo=UTC), seed=10)
    wf1_val = make_fold_rows(4000, start=datetime(2023, 1, 1, tzinfo=UTC), seed=11)
    wf2_train = make_fold_rows(3500, start=datetime(2022, 1, 1, tzinfo=UTC), seed=12)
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

    def _fake_verify_accepted_dataset(rows_path, *, strict=True):
        from research.r2_model.protocol import ACCEPTED_R2_DATASET_VERSION

        return ACCEPTED_R2_DATASET_VERSION, 549840

    monkeypatch.setattr(dv, "_load_folds", _fake_load_folds)
    monkeypatch.setattr(dv, "verify_accepted_dataset", _fake_verify_accepted_dataset)
    return folds


def test_run_development_end_to_end(patched_development):
    result = dv.run_development()
    assert set(result["best_config"]) == {"MULTINOMIAL_LOGISTIC_REGRESSION", "XGBOOST_MULTICLASS"}
    assert result["preferred"].family in (
        "MULTINOMIAL_LOGISTIC_REGRESSION", "XGBOOST_MULTICLASS",
    )
    assert result["gate"].disposition in (
        "SUPPORTED_FOR_ECONOMIC_RESEARCH", "NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH", "BLOCKED",
    )
    for w in result["winners"].values():
        if w["policy_id"] is not None:
            assert set(w["policy_results"]) == {"TOP_05", "TOP_10", "TOP_20", "TOP_30"}


def test_reproducibility_identical_on_rerun(patched_development):
    repro = dv.check_reproducibility()
    assert repro["all_ok"] is True, [c for c in repro["checks"] if not c["ok"]]


def test_preferred_model_spec_serializes_with_no_2025_or_2026_fields(patched_development):
    result = dv.run_development()
    spec = rpt.build_preferred_model_spec_doc(result, commit_sha="deadbeef")
    for key in (
        "r2_model_protocol_version", "preprocess_version", "action_policy_version",
        "accepted_r2_dataset_version", "feature_schema_version", "label_version",
        "split_version", "class_order", "model_family", "model_config_id",
        "exact_hyperparameters", "action_policy_id", "nominal_retention_fraction",
        "fold_train_cutoffs", "development_fold_ids", "development_disposition", "seed",
        "dependency_versions", "created_from_commit",
    ):
        assert key in spec
    assert spec["development_fold_ids"] == ["WF1", "WF2"]
    blob = str(spec)
    assert "2025" not in blob
    assert "2026" not in blob
    assert spec["class_order"] == ["BUY", "SELL", "NO_TRADE"]


def test_development_report_and_leakage_audit_render(patched_development):
    result = dv.run_development()
    md = rpt.build_development_report_md(result)
    assert "2025 model performance consumed: NO" in md
    assert "2026 external holdout accessed: NO" in md
    leakage_md = rpt.build_leakage_audit_md(result["leakage"])
    assert "has_fail" in leakage_md
