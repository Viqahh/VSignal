"""§11-§13 frozen grids and dependency-version verification."""

from __future__ import annotations

import pytest

from research.ml_economic_target.protocol import (
    RETENTION_POLICIES,
    RIDGE_GRID,
    XGBR_GRID,
    DependencyVersionError,
    verify_dependency_versions,
)


def test_ridge_grid_exact():
    assert set(RIDGE_GRID) == {"RIDGE_A_0_1", "RIDGE_A_1", "RIDGE_A_10"}
    assert RIDGE_GRID["RIDGE_A_0_1"]["alpha"] == 0.1
    assert RIDGE_GRID["RIDGE_A_1"]["alpha"] == 1.0
    assert RIDGE_GRID["RIDGE_A_10"]["alpha"] == 10.0


def test_xgbr_grid_exact():
    assert set(XGBR_GRID) == {
        "XGBR_D3_LR005", "XGBR_D3_LR010", "XGBR_D5_LR005", "XGBR_D5_LR010",
    }
    assert XGBR_GRID["XGBR_D3_LR005"] == {"max_depth": 3, "learning_rate": 0.05}
    assert XGBR_GRID["XGBR_D5_LR010"] == {"max_depth": 5, "learning_rate": 0.10}


def test_retention_policy_grid_exact():
    assert RETENTION_POLICIES == {"TOP_05": 0.05, "TOP_10": 0.10, "TOP_20": 0.20, "TOP_30": 0.30}


def test_verify_dependency_versions_passes_on_installed_env():
    actual = verify_dependency_versions()
    assert actual["numpy"] == "2.5.3"
    assert actual["scikit_learn"] == "1.9.1"
    assert actual["xgboost"] == "3.4.1"


def test_verify_dependency_versions_raises_on_mismatch(monkeypatch):
    import research.ml_economic_target.protocol as proto

    monkeypatch.setattr(
        proto, "REQUIRED_DEPENDENCY_VERSIONS", {"numpy": "0.0.0", "scikit_learn": "0.0.0",
                                                  "xgboost": "0.0.0"},
    )
    with pytest.raises(DependencyVersionError):
        proto.verify_dependency_versions()
