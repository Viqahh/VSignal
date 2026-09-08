from decimal import Decimal

import pytest

from app.risk.engine import evaluate_risk
from app.risk.errors import RiskInputError
from app.signals.models import Direction

from .conftest import aligned


def _eval(entry):
    signal, features, candle = aligned(Direction.BUY)
    return evaluate_risk(signal, features, candle, entry)


def test_valid_positive_decimal_accepted():
    d = _eval(Decimal("100"))
    assert d.direction is Direction.BUY
    assert d.entry == Decimal("100")


@pytest.mark.parametrize("entry", [Decimal("0"), Decimal("-1"), Decimal("-0.00000001")])
def test_zero_or_negative_decimal_rejected(entry):
    with pytest.raises(RiskInputError, match="strictly > 0"):
        _eval(entry)


@pytest.mark.parametrize("entry", [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")])
def test_non_finite_decimal_rejected(entry):
    with pytest.raises(RiskInputError, match="not finite"):
        _eval(entry)


@pytest.mark.parametrize("entry", [100.0, 100, "100", True])
def test_non_decimal_entry_rejected(entry):
    with pytest.raises(RiskInputError, match="must be a Decimal"):
        _eval(entry)
