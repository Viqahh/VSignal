from datetime import timedelta
from decimal import Decimal

import pytest

from app.persistence import (
    InvalidLifecycleTransition,
    get_signal,
    get_signal_events,
    record_lifecycle_event,
)
from app.persistence.enums import SignalStatus
from app.signals.models import Direction

from .conftest import GENERATED_AT, persist, requires_db

pytestmark = requires_db


def _active_signal():
    return persist(Direction.BUY).signal


def _t(minutes: int):
    return GENERATED_AT + timedelta(minutes=minutes)


def _rec(sid, event, minutes, price):
    return record_lifecycle_event(
        signal_id=sid,
        event_type=event,
        occurred_at=_t(minutes),
        price=None if price is None else Decimal(price),
    )


def test_active_tp1_tp2_tp3_progression():
    s = _active_signal()
    _rec(s.id, "TP1_HIT", 1, "110")
    assert get_signal(s.id).status is SignalStatus.TP1_HIT
    assert get_signal(s.id).closed_at is None

    _rec(s.id, "TP2_HIT", 2, "115")
    assert get_signal(s.id).status is SignalStatus.TP2_HIT
    assert get_signal(s.id).closed_at is None

    _rec(s.id, "TP3_HIT", 3, "120")
    final = get_signal(s.id)
    assert final.status is SignalStatus.TP3_HIT
    assert final.closed_at == _t(3)

    assert [e.event_type for e in get_signal_events(s.id)] == [
        "SIGNAL_CREATED", "TP1_HIT", "TP2_HIT", "TP3_HIT",
    ]


def test_active_straight_to_sl():
    s = _active_signal()
    _rec(s.id, "SL_HIT", 5, "95")
    assert get_signal(s.id).status is SignalStatus.SL_HIT
    assert get_signal(s.id).closed_at == _t(5)


def test_tp1_then_sl_history_is_preserved():
    s = _active_signal()
    _rec(s.id, "TP1_HIT", 1, "110")
    _rec(s.id, "SL_HIT", 2, "95")
    assert get_signal(s.id).status is SignalStatus.SL_HIT
    types = [e.event_type for e in get_signal_events(s.id)]
    assert types == ["SIGNAL_CREATED", "TP1_HIT", "SL_HIT"]


def test_tp1_tp2_then_sl():
    s = _active_signal()
    _rec(s.id, "TP1_HIT", 1, "110")
    _rec(s.id, "TP2_HIT", 2, "115")
    _rec(s.id, "SL_HIT", 3, "95")
    assert get_signal(s.id).status is SignalStatus.SL_HIT
    assert [e.event_type for e in get_signal_events(s.id)][-1] == "SL_HIT"


def test_new_event_after_terminal_is_rejected():
    s = _active_signal()
    _rec(s.id, "SL_HIT", 2, "95")
    with pytest.raises(InvalidLifecycleTransition):
        record_lifecycle_event(
            signal_id=s.id, event_type="CANCELLED", occurred_at=_t(3), price=None
        )


@pytest.mark.parametrize(
    "path",
    [
        [("TP2_HIT", "110")],                      # ACTIVE -> TP2_HIT
        [("TP3_HIT", "110")],                      # ACTIVE -> TP3_HIT
        [("TP1_HIT", "110"), ("TP3_HIT", "120")],  # TP1_HIT -> TP3_HIT
    ],
)
def test_invalid_skips_are_rejected(path):
    s = _active_signal()
    with pytest.raises(InvalidLifecycleTransition):
        for i, (event, price) in enumerate(path, start=1):
            record_lifecycle_event(
                signal_id=s.id, event_type=event, occurred_at=_t(i), price=Decimal(price)
            )


def test_expired_terminal_uses_expires_at():
    s = _active_signal()
    record_lifecycle_event(
        signal_id=s.id, event_type="EXPIRED", occurred_at=s.expires_at, price=None
    )
    final = get_signal(s.id)
    assert final.status is SignalStatus.EXPIRED
    assert final.closed_at == s.expires_at
