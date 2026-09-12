"""§7, §12-13, §17-18 frozen grids and dependency-version verification."""

from __future__ import annotations

import pytest

from research.r2_model.protocol import (
    ACCEPTED_R2_DATASET_VERSION,
    CLASS_TO_INT,
    LR_GRID,
    MODEL_FEATURE_COLUMNS,
    R2_CLASS_ORDER,
    RETENTION_POLICIES,
    XGB_GRID,
    DependencyVersionError,
    verify_dependency_versions,
)


def test_class_order_and_mapping_frozen():
    assert R2_CLASS_ORDER == ("BUY", "SELL", "NO_TRADE")
    assert CLASS_TO_INT == {"BUY": 0, "SELL": 1, "NO_TRADE": 2}


def test_model_feature_columns_exactly_23():
    assert len(MODEL_FEATURE_COLUMNS) == 23


def test_accepted_dataset_hash_frozen():
    assert ACCEPTED_R2_DATASET_VERSION == (
        "vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c"
    )


def test_lr_grid_exact():
    assert set(LR_GRID) == {"R2_LR_C_0_1", "R2_LR_C_1", "R2_LR_C_10"}
    assert LR_GRID["R2_LR_C_0_1"]["C"] == 0.1
    assert LR_GRID["R2_LR_C_1"]["C"] == 1.0
    assert LR_GRID["R2_LR_C_10"]["C"] == 10.0


def test_xgb_grid_exact():
    assert set(XGB_GRID) == {
        "R2_XGB_D3_LR005", "R2_XGB_D3_LR010", "R2_XGB_D5_LR005", "R2_XGB_D5_LR010",
    }
    assert XGB_GRID["R2_XGB_D3_LR005"] == {"max_depth": 3, "learning_rate": 0.05}
    assert XGB_GRID["R2_XGB_D5_LR010"] == {"max_depth": 5, "learning_rate": 0.10}


def test_retention_policy_grid_exact():
    assert RETENTION_POLICIES == {"TOP_05": 0.05, "TOP_10": 0.10, "TOP_20": 0.20, "TOP_30": 0.30}


def test_verify_dependency_versions_passes_on_installed_env():
    actual = verify_dependency_versions()
    assert actual["numpy"] == "2.5.3"
    assert actual["scikit_learn"] == "1.9.1"
    assert actual["xgboost"] == "3.4.1"


def test_verify_dependency_versions_raises_on_mismatch(monkeypatch):
    import research.r2_model.protocol as proto

    monkeypatch.setattr(
        proto, "REQUIRED_DEPENDENCY_VERSIONS",
        {"numpy": "0.0.0", "scikit_learn": "0.0.0", "xgboost": "0.0.0"},
    )
    with pytest.raises(DependencyVersionError):
        proto.verify_dependency_versions()
