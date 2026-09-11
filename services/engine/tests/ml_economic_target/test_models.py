"""§13 frozen model constructors."""

from __future__ import annotations

import pytest
from sklearn.linear_model import Ridge
from xgboost import XGBRegressor

from research.ml_economic_target.models import build_ridge, build_xgbr


def test_build_ridge_valid_config():
    model = build_ridge("RIDGE_A_1")
    assert isinstance(model, Ridge)
    assert model.alpha == 1.0
    assert model.random_state == 1729


def test_build_ridge_unknown_config_raises():
    with pytest.raises(ValueError, match="unknown Ridge config_id"):
        build_ridge("NOT_A_CONFIG")


def test_build_xgbr_valid_config():
    model = build_xgbr("XGBR_D5_LR010")
    assert isinstance(model, XGBRegressor)
    assert model.get_params()["max_depth"] == 5
    assert model.get_params()["learning_rate"] == 0.10
    assert model.get_params()["n_jobs"] == 1
    assert model.get_params()["objective"] == "reg:squarederror"


def test_build_xgbr_unknown_config_raises():
    with pytest.raises(ValueError, match="unknown XGBR config_id"):
        build_xgbr("NOT_A_CONFIG")
