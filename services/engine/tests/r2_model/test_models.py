"""§12-13 frozen model constructors."""

from __future__ import annotations

import pytest
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

from research.r2_model.models import build_lr, build_xgb


def test_build_lr_valid_config():
    model = build_lr("R2_LR_C_1")
    assert isinstance(model, LogisticRegression)
    assert model.C == 1.0
    assert model.solver == "lbfgs"
    assert model.max_iter == 3000
    assert model.class_weight is None


def test_build_lr_unknown_config_raises():
    with pytest.raises(ValueError, match="unknown LR config_id"):
        build_lr("NOT_A_CONFIG")


def test_build_xgb_valid_config():
    model = build_xgb("R2_XGB_D5_LR010")
    assert isinstance(model, XGBClassifier)
    params = model.get_params()
    assert params["max_depth"] == 5
    assert params["learning_rate"] == 0.10
    assert params["n_jobs"] == 1
    assert params["objective"] == "multi:softprob"
    assert params["num_class"] == 3


def test_build_xgb_unknown_config_raises():
    with pytest.raises(ValueError, match="unknown XGB config_id"):
        build_xgb("NOT_A_CONFIG")
