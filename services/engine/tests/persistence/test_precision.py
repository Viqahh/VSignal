"""Decimal / JSONB / timestamptz round-trip fidelity."""

from datetime import UTC, timedelta
from decimal import Decimal

import pytest

from app.persistence import get_signal, get_signal_events, record_lifecycle_event
from app.signals.models import Contribution, Direction, SignalDecision

from .conftest import ANALYSIS_OPEN_TIME, GENERATED_AT, make_risk, persist, requires_db

pytestmark = requires_db


def test_decimal_prices_round_trip_without_float_conversion():
    # entry with 8 decimal places; ATR-min dominates -> R = 1.25 * 0.01 = 0.0125
    signal = SignalDecision(
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=ANALYSIS_OPEN_TIME,
        direction=Direction.BUY,
        raw_score=8,
        technical_score=8,
        signal_strength=100,
        confidence=None,
        contributions=(Contribution(rule_id="TREND_FULL_BULL", score=3),),
        quality_reasons=(),
    )
    risk = make_risk(signal, entry=Decimal("0.12345678"), structure_low20=0.12, atr14=0.01)

    result = persist(signal=signal, risk=risk)
    s = get_signal(result.signal.id)

    assert isinstance(s.entry, Decimal)
    assert s.entry == Decimal("0.12345678")
    assert s.stop_loss == Decimal("0.12345678") - Decimal("0.0125")
    assert s.stop_loss == Decimal("0.11095678")
    assert s.tp1 == Decimal("0.12345678") + Decimal("0.025")
    assert s.tp3 == Decimal("0.12345678") + Decimal("0.05")
    # no binary-float artefact
    assert str(s.tp1) == "0.14845678"


def test_event_price_round_trips_as_decimal():
    sid = persist(Direction.BUY).signal.id
    e = record_lifecycle_event(
        signal_id=sid, event_type="TP1_HIT",
        occurred_at=GENERATED_AT + timedelta(minutes=1),
        price=Decimal("109.87654321"),
    )
    stored = get_signal_events(sid)[-1]
    assert isinstance(stored.price, Decimal)
    assert stored.price == Decimal("109.87654321")
    assert e.price == stored.price


def test_jsonb_contributions_preserve_order_and_types():
    signal = SignalDecision(
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=ANALYSIS_OPEN_TIME,
        direction=Direction.BUY,
        raw_score=8,
        technical_score=8,
        signal_strength=100,
        confidence=None,
        contributions=(
            Contribution(rule_id="TREND_FULL_BULL", score=3),
            Contribution(rule_id="EMA_SLOPE_BULL", score=1),
            Contribution(rule_id="RSI_BULL_ZONE", score=1),
        ),
        quality_reasons=(),
    )
    result = persist(signal=signal)
    s = get_signal(result.signal.id)
    assert list(s.contributions) == [
        {"rule_id": "TREND_FULL_BULL", "score": 3},
        {"rule_id": "EMA_SLOPE_BULL", "score": 1},
        {"rule_id": "RSI_BULL_ZONE", "score": 1},
    ]


def test_timestamps_round_trip_as_utc():
    result = persist(Direction.BUY)
    s = get_signal(result.signal.id)
    for value in (
        s.analysis_open_time, s.generated_at, s.market_data_as_of, s.expires_at,
        s.created_at, s.updated_at,
    ):
        assert value.tzinfo is not None
        assert value.utcoffset() == UTC.utcoffset(None)
    assert s.analysis_open_time == ANALYSIS_OPEN_TIME
    assert s.generated_at == GENERATED_AT


def test_signal_events_are_append_only_at_the_database_level():
    from sqlalchemy import text

    from app.persistence.db import get_engine

    sid = persist(Direction.BUY).signal.id
    with get_engine().begin() as conn:
        with pytest.raises(Exception, match="append-only"):
            conn.execute(
                text("UPDATE signal_events SET price = 1 WHERE signal_id = :s"), {"s": sid}
            )
    with get_engine().begin() as conn:
        with pytest.raises(Exception, match="append-only"):
            conn.execute(
                text("DELETE FROM signal_events WHERE signal_id = :s"), {"s": sid}
            )
