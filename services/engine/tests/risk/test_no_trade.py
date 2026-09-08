from decimal import Decimal

from app.risk.engine import evaluate_risk
from app.risk.models import SIGNAL_NOT_DIRECTIONAL
from app.signals.models import Direction

from .conftest import aligned, make_signal


def test_upstream_no_trade_passes_through_without_a_plan():
    signal, features, candle = aligned(Direction.NO_TRADE)
    d = evaluate_risk(signal, features, candle, Decimal("100"))

    assert d.candidate_direction is Direction.NO_TRADE
    assert d.direction is Direction.NO_TRADE
    assert d.risk_reasons == (SIGNAL_NOT_DIRECTIONAL,)
    assert d.analysis_price == candle.close
    assert d.entry is None
    assert d.stop is None
    assert d.risk_distance is None
    assert d.targets == ()
    assert d.confidence is None


def test_no_trade_does_not_require_a_valid_entry_or_ready_features():
    # a weak/non-ready upstream NO_TRADE must not be forced into a plan or an error
    signal = make_signal(Direction.NO_TRADE, signal_strength=None)
    _, features, candle = aligned(Direction.NO_TRADE, is_ready=False, atr14=None)
    d = evaluate_risk(signal, features, candle, Decimal("0"))  # entry not validated on this path
    assert d.direction is Direction.NO_TRADE
    assert d.risk_reasons == (SIGNAL_NOT_DIRECTIONAL,)
    assert d.signal_strength is None


def test_phase4_decision_is_not_mutated():
    signal, features, candle = aligned(Direction.NO_TRADE)
    before = signal.model_dump()
    evaluate_risk(signal, features, candle, Decimal("100"))
    assert signal.model_dump() == before
