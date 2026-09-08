from decimal import Decimal

from app.risk.engine import evaluate_risk
from app.signals.models import Direction

from .conftest import aligned

ENTRY = Decimal("100")


def test_sell_atr_minimum_dominates():
    # entry 100, ATR 4, structure_high 101
    #   0.25*ATR = 1  -> structure_stop = 102, structure_risk = 2
    #   1.25*ATR = 5  -> minimum_risk = 5  (wins)
    signal, features, candle = aligned(Direction.SELL, atr14=4.0, structure_high20=101.0)
    d = evaluate_risk(signal, features, candle, ENTRY)

    assert d.direction is Direction.SELL
    assert d.risk_reasons == ()
    assert d.structure_stop == Decimal("102.00")
    assert d.minimum_stop == Decimal("105.00")
    assert d.risk_distance == Decimal("5.00")
    assert d.stop == Decimal("105.00")
    assert [t.price for t in d.targets] == [Decimal("90.00"), Decimal("85.00"), Decimal("80.00")]
    assert [t.rr for t in d.targets] == [2, 3, 4]


def test_sell_structure_dominates():
    signal, features, candle = aligned(Direction.SELL, atr14=4.0, structure_high20=110.0)
    d = evaluate_risk(signal, features, candle, ENTRY)

    assert d.direction is Direction.SELL
    assert d.structure_reference == Decimal("110.0")
    assert d.structure_stop == Decimal("111.00")
    assert d.risk_distance == Decimal("11.00")
    assert d.stop == Decimal("111.00")
    assert [t.price for t in d.targets] == [Decimal("78.00"), Decimal("67.00"), Decimal("56.00")]


def test_sell_stop_is_the_farther_higher_of_structure_and_minimum_stop():
    signal, features, candle = aligned(Direction.SELL, atr14=3.0, structure_high20=105.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.stop == ENTRY + d.risk_distance
    assert d.stop == max(d.structure_stop, d.minimum_stop)


def test_buy_and_sell_are_symmetric_for_mirrored_inputs():
    buy_sig, buy_feat, buy_candle = aligned(
        Direction.BUY, atr14=4.0, structure_low20=99.0
    )
    sell_sig, sell_feat, sell_candle = aligned(
        Direction.SELL, atr14=4.0, structure_high20=101.0
    )
    buy = evaluate_risk(buy_sig, buy_feat, buy_candle, ENTRY)
    sell = evaluate_risk(sell_sig, sell_feat, sell_candle, ENTRY)

    assert buy.risk_distance == sell.risk_distance
    assert (buy.stop - ENTRY) == -(sell.stop - ENTRY)
    for bt, st in zip(buy.targets, sell.targets, strict=True):
        assert (bt.price - ENTRY) == -(st.price - ENTRY)
        assert bt.rr == st.rr
