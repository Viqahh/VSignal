from decimal import Decimal

from app.risk.engine import evaluate_risk
from app.signals.models import Direction

from .conftest import aligned

ENTRY = Decimal("100")


def test_buy_atr_minimum_dominates():
    # entry 100, ATR 4, structure_low 99
    #   0.25*ATR = 1  -> structure_stop = 98, structure_risk = 2
    #   1.25*ATR = 5  -> minimum_risk = 5  (wins)
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=99.0)
    d = evaluate_risk(signal, features, candle, ENTRY)

    assert d.direction is Direction.BUY
    assert d.risk_reasons == ()
    assert d.structure_stop == Decimal("98.00")
    assert d.minimum_stop == Decimal("95.00")
    assert d.risk_distance == Decimal("5.00")
    assert d.stop == Decimal("95.00")
    assert [t.price for t in d.targets] == [Decimal("110.00"), Decimal("115.00"), Decimal("120.00")]
    assert [t.rr for t in d.targets] == [2, 3, 4]


def test_buy_structure_dominates():
    # structure_low 90 -> structure_stop 89, structure_risk = 11 > 1.25*ATR (5)
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=90.0)
    d = evaluate_risk(signal, features, candle, ENTRY)

    assert d.direction is Direction.BUY
    assert d.structure_reference == Decimal("90.0")
    assert d.structure_stop == Decimal("89.00")
    assert d.risk_distance == Decimal("11.00")
    assert d.stop == Decimal("89.00")
    assert [t.price for t in d.targets] == [Decimal("122.00"), Decimal("133.00"), Decimal("144.00")]


def test_buy_stop_and_risk_distance_formulations_are_equivalent():
    signal, features, candle = aligned(Direction.BUY, atr14=3.0, structure_low20=95.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    # distance form: stop == entry - risk_distance, and R == abs(entry - stop)
    assert d.stop == ENTRY - d.risk_distance
    assert abs(ENTRY - d.stop) == d.risk_distance
    # price form: stop == the farther (lower) of structure_stop / minimum_stop
    assert d.stop == min(d.structure_stop, d.minimum_stop)
