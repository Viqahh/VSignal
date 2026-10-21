"""A11C against the accepted A11B repository seam, on real Postgres.

The resolver produces **validated** `ForwardOutcomeEvent` records, so the
only thing to prove here is that they satisfy every A11B model and database
constraint and replay out of the store unchanged. No migration or schema
change was needed for A11C, which is itself part of the proof.
"""

from __future__ import annotations

from datetime import timedelta

from app.forward_tracking import ForwardTargetState, SessionFamily, rebuild, resolve
from app.forward_tracking import repository as repo

from . import _a11c as a
from . import _factories as f
from .conftest import requires_db

pytestmark = requires_db

CRYPTO = SessionFamily.CRYPTO_24_7
K0 = a.FIRST_ADMISSIBLE
K1 = K0 + a.M5


def test_every_resolver_event_satisfies_the_a11b_stores(conn) -> None:
    signal = f.signal()
    repo.seal_signal(conn, signal)
    result = resolve(
        signal,
        [a.tp1(K0), a.tp_all(K1)],
        reference_time=K1 + a.M5,
        session_family=CRYPTO,
    )
    assert result.events
    for event in result.events:
        assert repo.append_event(conn, event) is not None
    stored = repo.list_events(conn, forward_signal_id=signal.forward_signal_id)
    assert len(stored) == len(result.events)
    assert [row["sequence"] for row in stored] == list(
        range(1, len(result.events) + 1)
    )


def test_a_replayed_batch_is_idempotent_in_the_store(conn) -> None:
    """Re-running the resolver and re-appending writes nothing new."""
    signal = f.signal()
    repo.seal_signal(conn, signal)
    bars = [a.tp1(K0)]
    first = resolve(signal, bars, reference_time=K0 + a.M5, session_family=CRYPTO)
    for event in first.events:
        repo.append_event(conn, event)
    again = resolve(signal, bars, reference_time=K0 + a.M5, session_family=CRYPTO)
    for event in again.events:
        assert repo.append_event(conn, event) is None
    assert len(repo.list_events(conn, forward_signal_id=signal.forward_signal_id)) == (
        len(first.events)
    )


def test_the_lifecycle_rebuilds_from_the_stored_stream(conn) -> None:
    """Round-trip through Postgres, then rebuild with no provider access."""
    from app.forward_tracking.models import ForwardOutcomeEvent

    signal = f.signal()
    repo.seal_signal(conn, signal)
    reference = signal.expires_at + timedelta(minutes=1)
    live = resolve(
        signal, [a.tp1(K0)], reference_time=reference, session_family=CRYPTO
    )
    for event in live.events:
        repo.append_event(conn, event)
    rows = repo.list_events(conn, forward_signal_id=signal.forward_signal_id)
    revived = [
        ForwardOutcomeEvent(**{k: v for k, v in row.items() if k != "recorded_at"})
        for row in rows
    ]
    replayed = rebuild(
        signal, revived, reference_time=reference, session_family=CRYPTO
    )
    assert replayed.lifecycle_state is live.snapshot.lifecycle_state
    assert replayed.target_states == live.snapshot.target_states
    assert replayed.target_states["1"] is ForwardTargetState.TP_HIT
    assert replayed.target_states["2"] is ForwardTargetState.INSUFFICIENT_DATA


def test_a11c_required_no_schema_change(conn) -> None:
    """The three A11B stores are untouched and migration 0006 is still head."""
    from sqlalchemy import inspect, text

    names = set(inspect(conn).get_table_names())
    assert {
        "forward_decision_opportunities",
        "forward_signals",
        "forward_outcome_events",
    } <= names
    assert "forward_signal_state" not in names
    assert conn.execute(text("select version_num from alembic_version")).scalar() == (
        "0006_a11b_forward_tracking"
    )
