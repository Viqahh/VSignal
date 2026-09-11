"""Frozen model constructors — exactly the §13 Ridge / XGBoost-regression
grids, nothing else."""

from __future__ import annotations

from sklearn.linear_model import Ridge
from xgboost import XGBRegressor

from .protocol import RIDGE_FIXED_PARAMS, RIDGE_GRID, XGBR_FIXED_PARAMS, XGBR_GRID


def build_ridge(config_id: str) -> Ridge:
    if config_id not in RIDGE_GRID:
        raise ValueError(f"unknown Ridge config_id {config_id!r}; frozen grid: {list(RIDGE_GRID)}")
    params = {**RIDGE_FIXED_PARAMS, **RIDGE_GRID[config_id]}
    return Ridge(**params)


def build_xgbr(config_id: str) -> XGBRegressor:
    if config_id not in XGBR_GRID:
        raise ValueError(f"unknown XGBR config_id {config_id!r}; frozen grid: {list(XGBR_GRID)}")
    params = {**XGBR_FIXED_PARAMS, **XGBR_GRID[config_id]}
    return XGBRegressor(**params)
