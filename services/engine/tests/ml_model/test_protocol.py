from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.ml_model import protocol as P


def test_frozen_identities():
    assert P.ML_MODEL_PROTOCOL_VERSION == "ml-model-development-v0.1"
    assert P.PREPROCESS_VERSION == "ml-preprocess-v0.1"
    assert P.THRESHOLD_POLICY_VERSION == "ml-filter-threshold-v0.1"
    assert P.SEED == 1729


def test_dev_end_matches_wf2_validation_end():
    assert P.PHASE12A_DEV_END == datetime(2025, 1, 1, tzinfo=UTC)


def test_lr_grid_exact():
    assert set(P.LR_GRID) == {"LR_C_0_1", "LR_C_1", "LR_C_10"}
    assert P.LR_GRID["LR_C_0_1"]["C"] == 0.1
    assert P.LR_GRID["LR_C_1"]["C"] == 1.0
    assert P.LR_GRID["LR_C_10"]["C"] == 10.0
    assert P.LR_FIXED_PARAMS["solver"] == "lbfgs"
    assert P.LR_FIXED_PARAMS["penalty"] == "l2"
    assert P.LR_FIXED_PARAMS["max_iter"] == 3000
    assert P.LR_FIXED_PARAMS["class_weight"] is None
    assert P.LR_FIXED_PARAMS["random_state"] == 1729


def test_xgb_grid_exact():
    assert set(P.XGB_GRID) == {
        "XGB_D3_LR005", "XGB_D3_LR010", "XGB_D5_LR005", "XGB_D5_LR010",
    }
    assert P.XGB_GRID["XGB_D3_LR005"] == {"max_depth": 3, "learning_rate": 0.05}
    assert P.XGB_GRID["XGB_D5_LR010"] == {"max_depth": 5, "learning_rate": 0.10}
    assert P.XGB_FIXED_PARAMS["n_jobs"] == 1
    assert P.XGB_FIXED_PARAMS["tree_method"] == "hist"
    assert P.XGB_FIXED_PARAMS["random_state"] == 1729
    assert P.XGB_FIXED_PARAMS["objective"] == "binary:logistic"
    assert P.XGB_FIXED_PARAMS["eval_metric"] == "logloss"


def test_threshold_grid_exact():
    assert P.THRESHOLD_GRID == (0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.25, 0.30)
    assert P.MIN_SELECTED_PER_VALIDATION_FOLD == 1000


def test_canonical_categories_frozen():
    assert P.CANONICAL_CATEGORIES["symbol"] == ("BNBUSDT", "BTCUSDT", "ETHUSDT", "SOLUSDT")
    assert P.CANONICAL_CATEGORIES["timeframe"] == ("H1", "H4", "M15")
    assert P.CANONICAL_CATEGORIES["side"] == ("BUY", "SELL")


def test_allowed_fold_specs_excludes_internal():
    assert set(P.ALLOWED_FOLD_SPECS) == {
        "WF1_TRAIN", "WF1_VALIDATION", "WF2_TRAIN", "WF2_VALIDATION",
    }
    assert "INTERNAL_REFIT" not in P.ALLOWED_FOLD_SPECS
    assert "INTERNAL_TEST" not in P.ALLOWED_FOLD_SPECS


def test_expected_fold_counts_frozen():
    assert P.EXPECTED_FOLD_COUNTS == {
        "WF1_TRAIN": 49652, "WF1_VALIDATION": 47318,
        "WF2_TRAIN": 97045, "WF2_VALIDATION": 45566,
    }


def test_reject_non_development_timestamp():
    with pytest.raises(P.DevAccessError):
        P.reject_non_development_timestamp(P.PHASE12A_DEV_END)
    with pytest.raises(P.DevAccessError):
        P.reject_non_development_timestamp(datetime(2025, 6, 1, tzinfo=UTC))
    P.reject_non_development_timestamp(datetime(2024, 12, 31, tzinfo=UTC))  # no raise


def test_reject_non_development_fold_spec():
    with pytest.raises(P.DevAccessError):
        P.reject_non_development_fold_spec("INTERNAL_TEST")
    with pytest.raises(P.DevAccessError):
        P.reject_non_development_fold_spec("INTERNAL_REFIT")
    P.reject_non_development_fold_spec("WF1_TRAIN")  # no raise
