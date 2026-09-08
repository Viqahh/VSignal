from decimal import Decimal

from app.risk.engine import evaluate_risk
from app.risk.models import STOP_TOO_WIDE
from app.signals.models import Direction

from .conftest import aligned

ENTRY = Decimal("100")


def test_buy_below_3atr_accepted():
    # ATR 4 -> max allowed 12 ; structure_low 90 -> structure_risk 11 < 12
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=90.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.direction is Direction.BUY
    assert d.risk_distance == Decimal("11.00")
    assert d.max_allowed_risk_distance == Decimal("12.00")


def test_buy_exactly_3atr_accepted():
    # structure_low 89 -> structure_stop 88 -> structure_risk 12 == 12
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=89.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.direction is Direction.BUY
    assert d.risk_distance == Decimal("12.00") == d.max_allowed_risk_distance
    assert len(d.targets) == 3


def test_buy_above_3atr_is_stop_too_wide_with_no_targets():
    # structure_low 88 -> structure_risk 13 > 12
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=88.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.candidate_direction is Direction.BUY
    assert d.direction is Direction.NO_TRADE
    assert d.risk_reasons == (STOP_TOO_WIDE,)
    assert d.targets == ()
    # diagnostics preserved
    assert d.atr14 == Decimal("4.0")
    assert d.risk_distance == Decimal("13.00")
    assert d.max_allowed_risk_distance == Decimal("12.00")
    assert d.structure_reference == Decimal("88.0")
    assert d.structure_stop == Decimal("87.00")
    assert d.stop == Decimal("87.00")
    assert d.confidence is None


def test_sell_exactly_3atr_accepted_and_above_rejected():
    ok_sig, ok_feat, ok_candle = aligned(Direction.SELL, atr14=4.0, structure_high20=111.0)
    ok = evaluate_risk(ok_sig, ok_feat, ok_candle, ENTRY)
    assert ok.direction is Direction.SELL
    assert ok.risk_distance == Decimal("12.00")

    bad_sig, bad_feat, bad_candle = aligned(Direction.SELL, atr14=4.0, structure_high20=112.0)
    bad = evaluate_risk(bad_sig, bad_feat, bad_candle, ENTRY)
    assert bad.direction is Direction.NO_TRADE
    assert bad.risk_reasons == (STOP_TOO_WIDE,)
    assert bad.targets == ()
