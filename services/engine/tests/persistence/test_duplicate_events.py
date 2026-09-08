from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.persistence import (
    PersistenceConflict,
    get_signal,
    get_signal_events,
    record_lifecycle_event,
)
from app.persistence.db import get_engine
from app.persistence.enums import SignalStatus
from app.signals.models import Direction

from .conftest import GENERATED_AT, persist, requires_db

pytestmark = requires_db
AT = GENERATED_AT + timedelta(minutes=5)


def _signal_id():
    return persist(Direction.BUY).signal.id


def test_exact_duplicate_event_is_idempotent():
    sid = _signal_id()
    first = record_lifecycle_event(
        signal_id=sid, event_type="TP1_HIT", occurred_at=AT, price=Decimal("110"),
        metadata={"src": "test"},
    )
    again = record_lifecycle_event(
        signal_id=sid, event_type="TP1_HIT", occurred_at=AT, price=Decimal("110"),
        metadata={"src": "test"},
    )
    assert again.id == first.id
    assert get_signal(sid).status is SignalStatus.TP1_HIT
    with get_engine().connect() as conn:
        assert conn.execute(
            text("SELECT count(*) FROM signal_events WHERE event_type = 'TP1_HIT'")
        ).scalar_one() == 1


@pytest.mark.parametrize(
    "occurred_at, price, metadata",
    [
        (AT + timedelta(seconds=1), Decimal("110"), {}),
        (AT, Decimal("111"), {}),
        (AT, Decimal("110"), {"src": "other"}),
    ],
)
def test_conflicting_duplicate_event_raises(occurred_at, price, metadata):
    sid = _signal_id()
    record_lifecycle_event(
        signal_id=sid, event_type="TP1_HIT", occurred_at=AT, price=Decimal("110"), metadata={}
    )
    with pytest.raises(PersistenceConflict):
        record_lifecycle_event(
            signal_id=sid, event_type="TP1_HIT",
            occurred_at=occurred_at, price=price, metadata=metadata,
        )
    assert len(get_signal_events(sid)) == 2  # SIGNAL_CREATED + one TP1_HIT
