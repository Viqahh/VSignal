"""Decimal-exact arithmetic, with inputs that would expose binary-float noise."""

from decimal import Decimal

from app.risk.engine import evaluate_risk
from app.signals.models import Direction

from .conftest import aligned


def test_small_price_decimal_arithmetic_is_exact():
    # 0.01 has an ugly binary repr; Decimal(str(0.01)) == Decimal("0.01") exactly,
    # whereas Decimal(0.01) would be 0.0100000000000000002081668...
    entry = Decimal("0.12345678")
    atr = 0.01  # feature float
    # structure_low 0.12 -> structure_stop 0.1175, structure_risk 0.00595678
    # 1.25 * 0.01 = 0.0125 minimum dominates -> risk_distance = 0.0125
    signal, features, candle = aligned(
        Direction.BUY, atr14=atr, structure_low20=0.12, close="0.12345678"
    )
    d = evaluate_risk(signal, features, candle, entry)

    assert d.atr14 == Decimal("0.01")
    assert d.risk_distance == Decimal("0.0125")
    assert d.stop == entry - Decimal("0.0125") == Decimal("0.11095678")
    assert [t.price for t in d.targets] == [
        entry + Decimal("0.025"),
        entry + Decimal("0.0375"),
        entry + Decimal("0.05"),
    ]
    for value in (d.risk_distance, d.stop, *[t.price for t in d.targets]):
        assert value.is_finite()


def test_no_decimal_nan_or_infinity_is_ever_emitted():
    signal, features, candle = aligned(Direction.SELL, atr14=3.0, structure_high20=104.0)
    d = evaluate_risk(signal, features, candle, Decimal("100"))
    numeric = [
        d.analysis_price, d.entry, d.atr14, d.structure_reference, d.structure_stop,
        d.minimum_stop, d.risk_distance, d.max_allowed_risk_distance, d.stop,
        *[t.price for t in d.targets],
    ]
    for value in numeric:
        assert isinstance(value, Decimal)
        assert value.is_finite()
