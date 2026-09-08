"""The public evaluator is locked to the frozen risk-v0.1 config."""

import inspect
from decimal import Decimal

import pytest

from app.risk import engine as risk_engine
from app.risk.config import RISK_V0_1, RISK_VERSION, RiskConfig
from app.risk.engine import evaluate_risk
from app.signals.models import Direction

from .conftest import aligned

ENTRY = Decimal("100")


def test_risk_version_string():
    assert RISK_VERSION == "risk-v0.1"


def test_result_records_the_risk_version():
    signal, features, candle = aligned(Direction.BUY)
    assert evaluate_risk(signal, features, candle, ENTRY).risk_version == "risk-v0.1"


def test_public_evaluator_has_no_config_parameter():
    params = list(inspect.signature(evaluate_risk).parameters)
    assert params == ["signal", "features", "analysis_candle", "entry_price"]


def test_config_cannot_be_injected_positionally_or_by_keyword():
    signal, features, candle = aligned(Direction.BUY)
    other = RiskConfig(min_stop_atr=Decimal("2.0"))
    with pytest.raises(TypeError):
        evaluate_risk(signal, features, candle, ENTRY, other)
    with pytest.raises(TypeError):
        evaluate_risk(signal, features, candle, ENTRY, config=other)


def test_frozen_v0_1_constants_match_the_documented_values():
    assert RISK_V0_1 == RiskConfig()
    assert RISK_V0_1.structure_buffer_atr == Decimal("0.25")
    assert RISK_V0_1.min_stop_atr == Decimal("1.25")
    assert RISK_V0_1.max_stop_atr == Decimal("3.0")
    assert (RISK_V0_1.tp1_r, RISK_V0_1.tp2_r, RISK_V0_1.tp3_r) == (2, 3, 4)


def test_config_is_frozen():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RISK_V0_1.min_stop_atr = Decimal("2.0")


def test_swapping_the_module_config_would_change_output(monkeypatch):
    # proves the production path reads exactly the module singleton
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=99.0)
    baseline = evaluate_risk(signal, features, candle, ENTRY)
    assert baseline.risk_distance == Decimal("5.00")  # 1.25 * 4

    monkeypatch.setattr(risk_engine, "RISK_V0_1", RiskConfig(min_stop_atr=Decimal("2.0")))
    changed = evaluate_risk(signal, features, candle, ENTRY)
    assert changed.risk_distance == Decimal("8.00")  # 2.0 * 4
