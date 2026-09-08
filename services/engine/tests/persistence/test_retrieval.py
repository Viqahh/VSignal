from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.persistence import (
    PersistenceNotFound,
    get_signal,
    get_signal_events,
    list_signals,
    record_lifecycle_event,
)
from app.persistence.enums import SignalStatus
from app.signals.models import Contribution, Direction, SignalDecision

from .conftest import ANALYSIS_OPEN_TIME, persist, requires_db

pytestmark = requires_db


def _sell_signal(symbol="ETHUSDT"):
    return SignalDecision(
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        symbol=symbol,
        timeframe="H4",
        analysis_open_time=ANALYSIS_OPEN_TIME,
        direction=Direction.SELL,
        raw_score=-8,
        technical_score=-8,
        signal_strength=100,
        confidence=None,
        contributions=(Contribution(rule_id="TREND_FULL_BEAR", score=-3),),
        quality_reasons=(),
    )


def _seed():
    buy = persist(Direction.BUY, symbol="BTCUSDT", timeframe="H1").signal
    sell = persist(signal=_sell_signal(), structure_high20=101.0, atr14=4.0).signal
    # drive the SELL to a loss so history contains a terminal SL_HIT
    record_lifecycle_event(
        signal_id=sell.id, event_type="SL_HIT",
        occurred_at=sell.generated_at + timedelta(minutes=1), price=Decimal("105"),
    )
    return buy, sell


def test_get_signal_and_not_found():
    buy, _ = _seed()
    assert get_signal(buy.id).id == buy.id
    with pytest.raises(PersistenceNotFound):
        get_signal(uuid4())


def test_get_events_are_ordered_and_not_found():
    _, sell = _seed()
    types = [e.event_type for e in get_signal_events(sell.id)]
    assert types == ["SIGNAL_CREATED", "SL_HIT"]
    with pytest.raises(PersistenceNotFound):
        get_signal_events(uuid4())


def test_list_all_history_includes_losses():
    buy, sell = _seed()
    all_signals = list_signals()
    ids = {s.id for s in all_signals}
    assert {buy.id, sell.id} <= ids
    by_id = {s.id: s for s in all_signals}
    assert by_id[sell.id].status is SignalStatus.SL_HIT  # loss is not hidden


def test_filters():
    buy, sell = _seed()
    assert [s.id for s in list_signals(symbol="BTCUSDT")] == [buy.id]
    assert [s.id for s in list_signals(timeframe="H4")] == [sell.id]
    assert [s.id for s in list_signals(side="SELL")] == [sell.id]
    assert [s.id for s in list_signals(status="SL_HIT")] == [sell.id]
    assert [s.id for s in list_signals(status="ACTIVE")] == [buy.id]


def test_bounded_limit_and_newest_first_order():
    _seed()
    # limit is clamped to [1, 200]
    assert len(list_signals(limit=0)) == 1
    assert len(list_signals(limit=9999)) == 2
    ordered = list_signals()
    times = [s.generated_at for s in ordered]
    assert times == sorted(times, reverse=True)
