from __future__ import annotations

import pytest
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

from research.ml_model import models as mdl


def test_build_lr_applies_fixed_and_grid_params():
    model = mdl.build_lr("LR_C_10")
    assert isinstance(model, LogisticRegression)
    assert model.C == 10.0
    assert model.solver == "lbfgs"
    assert model.penalty == "l2"
    assert model.max_iter == 3000
    assert model.class_weight is None
    assert model.random_state == 1729


def test_build_lr_rejects_unknown_config():
    with pytest.raises(ValueError, match="unknown LR config_id"):
        mdl.build_lr("LR_C_999")


def test_build_xgb_applies_fixed_and_grid_params():
    model = mdl.build_xgb("XGB_D5_LR010")
    assert isinstance(model, XGBClassifier)
    assert model.max_depth == 5
    assert model.learning_rate == 0.10
    assert model.n_estimators == 300
    assert model.min_child_weight == 5
    assert model.subsample == 0.8
    assert model.colsample_bytree == 0.8
    assert model.reg_lambda == 1.0
    assert model.reg_alpha == 0.0
    assert model.random_state == 1729
    assert model.n_jobs == 1
    assert model.tree_method == "hist"


def test_build_xgb_rejects_unknown_config():
    with pytest.raises(ValueError, match="unknown XGB config_id"):
        mdl.build_xgb("XGB_D9_LR999")
