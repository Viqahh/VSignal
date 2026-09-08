"""Frozen BacktestConfig contract (§4)."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.backtest import (
    AMBIGUITY_POLICY,
    BACKTEST_V0_1,
    BACKTEST_VERSION,
    ENTRY_POLICY,
    BacktestConfig,
)
from app.backtest.errors import BacktestInputError

D = Decimal


def test_frozen_identifiers():
    assert BACKTEST_VERSION == "backtest-v0.1"
    assert ENTRY_POLICY == "NEXT_BAR_OPEN"
    assert AMBIGUITY_POLICY == "LOWER_TIMEFRAME_THEN_SL_FIRST"


def test_default_research_assumptions():
    assert BACKTEST_V0_1.fee_bps == D("10")
    assert BACKTEST_V0_1.slippage_bps == D("2")
    assert BACKTEST_V0_1.spread_bps == D("0")


def test_config_is_frozen():
    with pytest.raises(ValidationError):
        BACKTEST_V0_1.fee_bps = D("1")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"fee_bps": 10.0},
        {"slippage_bps": 2.0},
        {"fee_bps": D("-1")},
        {"slippage_bps": D("-0.0001")},
        {"fee_bps": D("NaN")},
        {"spread_bps": D("Infinity")},
        {"fee_bps": D("10000")},
        {"slippage_bps": D("9999"), "spread_bps": D("2")},  # 9999 + 1 == 10000
    ],
)
def test_invalid_cost_inputs_rejected(kwargs):
    with pytest.raises(BacktestInputError):
        BacktestConfig(**kwargs)


def test_derived_rates_are_decimal():
    cfg = BacktestConfig(fee_bps=D("10"), slippage_bps=D("2"), spread_bps=D("4"))
    assert cfg.fee_rate == D("0.001")
    assert cfg.slippage_rate == D("0.0002")
    assert cfg.half_spread_rate == D("0.0002")
    assert cfg.adverse_rate == D("0.0004")


def test_canonical_dict_exposes_assumptions():
    cfg = BacktestConfig(fee_bps=D("10.0"), slippage_bps=D("2"), spread_bps=D("0"))
    d = cfg.as_canonical_dict()
    assert d == {
        "backtest_version": "backtest-v0.1",
        "entry_policy": "NEXT_BAR_OPEN",
        "ambiguity_policy": "LOWER_TIMEFRAME_THEN_SL_FIRST",
        "fee_bps": "10",
        "slippage_bps": "2",
        "spread_bps": "0",
    }
