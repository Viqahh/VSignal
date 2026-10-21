"""P1-19B: concurrent writers cannot skip or duplicate a sequence number.

Two real connections contend for one signal. The `SELECT ... FOR UPDATE` on
the signal row serialises them, so the loser either waits and takes the next
number or fails -- never commits a duplicate or leaves a hole.
"""

from __future__ import annotations

import threading

from app.forward_tracking import repository as repo

from . import _factories as f
from .conftest import requires_db

pytestmark = requires_db


def test_concurrent_writers_cannot_commit_the_same_sequence() -> None:
    from app.persistence.db import get_engine

    engine = get_engine()
    sig = f.signal()
    with engine.begin() as conn:
        repo.seal_signal(conn, sig)
    sid = sig.forward_signal_id

    results: list[object] = []
    barrier = threading.Barrier(2)

    def writer(tag: int) -> None:
        try:
            barrier.wait(timeout=10)
            with engine.begin() as conn:
                row = repo.append_event(
                    conn,
                    f.event(sid, sequence=1, idempotency_key=f"{tag:064d}"),
                )
                results.append(("ok", tag, row["sequence"] if row else None))
        except Exception as exc:  # noqa: BLE001 - recorded for assertion
            results.append(("err", tag, type(exc).__name__))

    threads = [threading.Thread(target=writer, args=(i,)) for i in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    with engine.begin() as conn:
        stored = repo.list_events(conn, forward_signal_id=sid)

    sequences = [e["sequence"] for e in stored]
    # Exactly one writer may own sequence 1; the other is refused because it
    # proposed a number that was no longer next.
    assert sequences == [1], (sequences, results)
    assert len(stored) == 1
    assert sorted(sequences) == list(range(1, len(sequences) + 1)), "gapless"


def test_concurrent_allocation_produces_a_gapless_stream() -> None:
    """With allocation, both writers succeed and the stream stays gapless."""
    from app.persistence.db import get_engine

    engine = get_engine()
    sig = f.signal(instrument="ETHUSDT")
    with engine.begin() as conn:
        repo.seal_signal(conn, sig)
    sid = sig.forward_signal_id

    barrier = threading.Barrier(4)
    errors: list[str] = []

    def writer(tag: int) -> None:
        try:
            barrier.wait(timeout=10)
            with engine.begin() as conn:
                repo.append_event(
                    conn,
                    f.event(sid, sequence=999, idempotency_key=f"{tag:064d}"),
                    assign_sequence=True,
                )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{tag}:{type(exc).__name__}")

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(1, 5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    with engine.begin() as conn:
        stored = repo.list_events(conn, forward_signal_id=sid)

    sequences = sorted(e["sequence"] for e in stored)
    assert errors == [], errors
    assert sequences == list(range(1, len(sequences) + 1)), sequences
    assert len(sequences) == 4
