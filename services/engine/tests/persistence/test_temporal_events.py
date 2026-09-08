from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.persistence import record_lifecycle_event
from app.persistence.errors import PersistenceInputError
from app.signals.models import Direction

from .conftest import GENERATED_AT, persist, requires_db

pytestmark = requires_db


def _signal():
    return persist(Direction.BUY).signal


def test_event_before_generated_at_rejected():
    s = _signal()
    with pytest.raises(PersistenceInputError, match="before the signal's generated_at"):
        record_lifecycle_event(
            signal_id=s.id, event_type="TP1_HIT",
            occurred_at=GENERATED_AT - timedelta(seconds=1), price=Decimal("110"),
        )


def test_event_earlier_than_latest_event_rejected():
    s = _signal()
    record_lifecycle_event(
        signal_id=s.id, event_type="TP1_HIT",
        occurred_at=GENERATED_AT + timedelta(minutes=10), price=Decimal("110"),
    )
    with pytest.raises(PersistenceInputError, match="backwards"):
        record_lifecycle_event(
            signal_id=s.id, event_type="TP2_HIT",
            occurred_at=GENERATED_AT + timedelta(minutes=5), price=Decimal("115"),
        )


def test_target_after_expires_at_rejected():
    s = _signal()
    with pytest.raises(PersistenceInputError, match="after the signal's expires_at"):
        record_lifecycle_event(
            signal_id=s.id, event_type="SL_HIT",
            occurred_at=s.expires_at + timedelta(seconds=1), price=Decimal("95"),
        )


def test_expired_before_expires_at_rejected_exactly_allowed():
    s = _signal()
    with pytest.raises(PersistenceInputError, match="EXPIRED occurred_at is before"):
        record_lifecycle_event(
            signal_id=s.id, event_type="EXPIRED",
            occurred_at=s.expires_at - timedelta(seconds=1), price=None,
        )
    ok = record_lifecycle_event(
        signal_id=s.id, event_type="EXPIRED", occurred_at=s.expires_at, price=None
    )
    assert ok.occurred_at == s.expires_at


@pytest.mark.parametrize(
    "bad_time",
    [
        datetime(2024, 6, 1, 2),  # naive
        datetime(2024, 6, 1, 2, tzinfo=timezone(timedelta(hours=8))),  # non-UTC
    ],
)
def test_naive_or_non_utc_event_time_rejected(bad_time):
    s = _signal()
    with pytest.raises(PersistenceInputError, match="timezone-aware UTC"):
        record_lifecycle_event(
            signal_id=s.id, event_type="TP1_HIT", occurred_at=bad_time, price=Decimal("110")
        )


def test_events_are_read_back_as_utc():
    s = _signal()
    e = record_lifecycle_event(
        signal_id=s.id, event_type="TP1_HIT",
        occurred_at=GENERATED_AT + timedelta(minutes=1), price=Decimal("110"),
    )
    assert e.occurred_at.tzinfo is not None
    assert e.occurred_at.utcoffset() == timedelta(0)
    assert e.created_at.utcoffset() == timedelta(0)
