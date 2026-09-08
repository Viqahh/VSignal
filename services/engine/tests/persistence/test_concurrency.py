"""Concurrent lifecycle writes against real PostgreSQL (row lock + unique key)."""

import threading
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import text

from app.persistence import PersistenceConflict, get_signal, record_lifecycle_event
from app.persistence.db import get_engine
from app.persistence.enums import SignalStatus
from app.signals.models import Direction

from .conftest import GENERATED_AT, persist, requires_db

pytestmark = requires_db
AT = GENERATED_AT + timedelta(minutes=7)


def _run_concurrently(fn, n=2, timeout=15):
    barrier = threading.Barrier(n)
    results: list = [None] * n
    errors: list = [None] * n

    def worker(i):
        barrier.wait()
        try:
            results[i] = fn()
        except Exception as exc:  # noqa: BLE001 - recorded for assertions
            errors[i] = exc

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout)
        assert not t.is_alive(), "worker thread hung"
    return results, errors


def test_two_identical_concurrent_events_produce_exactly_one_row():
    sid = persist(Direction.BUY).signal.id

    def record():
        return record_lifecycle_event(
            signal_id=sid, event_type="TP1_HIT", occurred_at=AT, price=Decimal("110")
        )

    results, errors = _run_concurrently(record, n=4)

    assert all(e is None for e in errors), errors
    event_ids = {r.id for r in results}
    assert len(event_ids) == 1  # one canonical event, others idempotently returned

    with get_engine().connect() as conn:
        count = conn.execute(
            text(
                "SELECT count(*) FROM signal_events "
                "WHERE signal_id = :s AND event_type = 'TP1_HIT'"
            ),
            {"s": sid},
        ).scalar_one()
    assert count == 1
    assert get_signal(sid).status is SignalStatus.TP1_HIT


def test_two_conflicting_concurrent_events_one_wins_one_conflicts():
    sid = persist(Direction.BUY).signal.id
    prices = iter([Decimal("110"), Decimal("111")])
    lock = threading.Lock()

    def record():
        with lock:
            price = next(prices)
        return record_lifecycle_event(
            signal_id=sid, event_type="TP1_HIT", occurred_at=AT, price=price
        )

    results, errors = _run_concurrently(record, n=2)
    ok = [r for r in results if r is not None]
    conflicts = [e for e in errors if isinstance(e, PersistenceConflict)]
    other = [e for e in errors if e is not None and not isinstance(e, PersistenceConflict)]

    assert other == []
    assert len(ok) == 1
    assert len(conflicts) == 1
    with get_engine().connect() as conn:
        count = conn.execute(
            text(
                "SELECT count(*) FROM signal_events "
                "WHERE signal_id = :s AND event_type = 'TP1_HIT'"
            ),
            {"s": sid},
        ).scalar_one()
    assert count == 1
