"""The 0.25 * ATR structure buffer must be explicit (the older SIGNAL_SPEC
summary omitted it)."""

from decimal import Decimal

from app.risk.config import RISK_V0_1
from app.risk.engine import evaluate_risk
from app.signals.models import Direction

from .conftest import aligned

ENTRY = Decimal("100")


def test_buy_structure_stop_subtracts_quarter_atr_from_structure_low():
    atr = 6.0
    low = 88.0
    signal, features, candle = aligned(Direction.BUY, atr14=atr, structure_low20=low)
    d = evaluate_risk(signal, features, candle, ENTRY)
    expected = Decimal(str(low)) - RISK_V0_1.structure_buffer_atr * Decimal(str(atr))
    assert d.structure_stop == expected
    assert RISK_V0_1.structure_buffer_atr == Decimal("0.25")


def test_sell_structure_stop_adds_quarter_atr_to_structure_high():
    atr = 6.0
    high = 112.0
    signal, features, candle = aligned(Direction.SELL, atr14=atr, structure_high20=high)
    d = evaluate_risk(signal, features, candle, ENTRY)
    expected = Decimal(str(high)) + RISK_V0_1.structure_buffer_atr * Decimal(str(atr))
    assert d.structure_stop == expected


def test_minimum_stop_uses_1_25_atr():
    assert RISK_V0_1.min_stop_atr == Decimal("1.25")
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=99.5)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.minimum_stop == ENTRY - Decimal("1.25") * Decimal("4.0")
