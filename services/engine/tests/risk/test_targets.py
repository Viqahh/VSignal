from decimal import Decimal

import pytest

from app.risk.engine import evaluate_risk
from app.signals.models import Direction

from .conftest import aligned

ENTRY = Decimal("100")


@pytest.mark.parametrize(
    "direction, structure_kw",
    [
        (Direction.BUY, dict(structure_low20=90.0)),
        (Direction.SELL, dict(structure_high20=110.0)),
    ],
)
def test_accepted_plan_target_invariants(direction, structure_kw):
    signal, features, candle = aligned(direction, atr14=4.0, **structure_kw)
    d = evaluate_risk(signal, features, candle, ENTRY)

    assert d.direction is direction
    assert d.risk_reasons == ()

    r = d.risk_distance
    assert r == abs(ENTRY - d.stop)
    assert r > 0

    prices = [t.price for t in d.targets]
    rrs = [t.rr for t in d.targets]
    levels = [t.level for t in d.targets]
    assert levels == [1, 2, 3]
    assert rrs == [2, 3, 4]

    if direction is Direction.BUY:
        assert d.stop < ENTRY < prices[0] < prices[1] < prices[2]
    else:
        assert prices[2] < prices[1] < prices[0] < ENTRY < d.stop

    for target in d.targets:
        assert abs(target.price - ENTRY) == r * target.rr
        assert target.price.is_finite()


def test_targets_are_empty_for_a_rejected_plan():
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=80.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.direction is Direction.NO_TRADE
    assert d.targets == ()
