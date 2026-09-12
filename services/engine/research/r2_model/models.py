"""Frozen model constructors — exactly the §12 multinomial Logistic
Regression grid and the §13 XGBoost multiclass grid, nothing else."""

from __future__ import annotations

from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

from .protocol import LR_FIXED_PARAMS, LR_GRID, XGB_FIXED_PARAMS, XGB_GRID


def build_lr(config_id: str) -> LogisticRegression:
    if config_id not in LR_GRID:
        raise ValueError(f"unknown LR config_id {config_id!r}; frozen grid: {list(LR_GRID)}")
    params = {**LR_FIXED_PARAMS, **LR_GRID[config_id]}
    return LogisticRegression(**params)


def build_xgb(config_id: str) -> XGBClassifier:
    if config_id not in XGB_GRID:
        raise ValueError(f"unknown XGB config_id {config_id!r}; frozen grid: {list(XGB_GRID)}")
    params = {**XGB_FIXED_PARAMS, **XGB_GRID[config_id]}
    return XGBClassifier(**params)
