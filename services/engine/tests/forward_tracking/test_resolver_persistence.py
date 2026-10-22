"""A11C against the accepted A11B repository seam, on real Postgres.

The resolver produces **validated** `ForwardOutcomeEvent` records, so the
only thing to prove here is that they satisfy every A11B model and database
constraint and replay out of the store unchanged. No migration or schema
change was needed for A11C, which is itself part of the proof.
"""

from __future__ import annotations

from datetime import timedelta

from app.forward_tracking import (
    ForwardEventType,
    ForwardTargetState,
    SessionFamily,
    rebuild,
    resolve,
)
from app.forward_tracking import repository as repo
from app.forward_tracking.models import ForwardOutcomeEvent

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
    first = resolve(signal, bars, reference_time=K0 + a.M5)
    for event in first.events:
        repo.append_event(conn, event)
    again = resolve(signal, bars, reference_time=K0 + a.M5)
    for event in again.events:
        assert repo.append_event(conn, event) is None
    assert len(repo.list_events(conn, forward_signal_id=signal.forward_signal_id)) == (
        len(first.events)
    )


def test_the_lifecycle_rebuilds_from_the_stored_stream(conn) -> None:
    """Round-trip through Postgres, then rebuild with no provider access."""
    signal = f.signal()
    repo.seal_signal(conn, signal)
    reference = signal.expires_at + timedelta(minutes=1)
    live = resolve(
        signal, [a.tp1(K0)], reference_time=reference)
    for event in live.events:
        repo.append_event(conn, event)
    rows = repo.list_events(conn, forward_signal_id=signal.forward_signal_id)
    revived = [
        ForwardOutcomeEvent(**{k: v for k, v in row.items() if k != "recorded_at"})
        for row in rows
    ]
    replayed = rebuild(
        signal, revived, reference_time=reference)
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


def _stored_stream(conn, signal):
    """The durable stream, revived as validated models."""
    return [
        ForwardOutcomeEvent(
            **{k: v for k, v in row.items() if k != "recorded_at"}
        )
        for row in repo.list_events(
            conn, forward_signal_id=signal.forward_signal_id
        )
    ]


# -- P1-27: a real two-call continuation over the persisted stream -------


def test_a_persisted_gap_fill_continues_across_two_calls(conn) -> None:
    """The real runtime sequence, with the stream actually in Postgres.

    Call 1 leaves K0 overdue and K1 ingested-but-unevaluated. Call 2 reads
    the persisted stream, is handed **only** K0, and must evaluate K0 then
    K1 from K1's own stored payload.
    """
    signal = f.signal()
    repo.seal_signal(conn, signal)
    reference = K1 + a.M5

    first = resolve(
        signal, [a.tp1(K1)], reference_time=reference)
    for event in first.events:
        assert repo.append_event(conn, event) is not None
    assert first.snapshot.open_gap_at == K0
    assert first.snapshot.evaluated_market_keys == ()

    prior = _stored_stream(conn, signal)
    second = resolve(
        signal,
        [a.quiet(K0)],  # K1 is never re-supplied
        reference_time=reference,
        prior_events=prior,
    )
    for event in second.events:
        assert repo.append_event(conn, event) is not None

    assert second.snapshot.evaluated_market_keys == (K0, K1)
    assert second.snapshot.open_gap_at is None
    assert second.snapshot.target_states["1"] is ForwardTargetState.TP_HIT
    # The earlier uncertainty survives as audit history.
    assert second.snapshot.evidence_unavailable_keys == (K0,)

    # The combined stored stream rebuilds to the exact live snapshot.
    replayed = rebuild(
        signal,
        _stored_stream(conn, signal),
        reference_time=reference,
    )
    assert replayed == second.snapshot
    sequences = [
        row["sequence"]
        for row in repo.list_events(conn, forward_signal_id=signal.forward_signal_id)
    ]
    assert sequences == list(range(1, len(sequences) + 1))  # gapless


def test_a_certified_gap_rests_on_a_stored_coverage_event(conn) -> None:
    """P1-26 end to end: the licence is a row, not an argument."""
    signal = f.signal()
    repo.seal_signal(conn, signal)
    coverage = a.coverage(signal, window_start=K0, watermark=K1)
    assert repo.append_event(conn, coverage) is not None

    result = resolve(
        signal,
        (),
        reference_time=K0 + timedelta(minutes=6),
        prior_events=_stored_stream(conn, signal),
    )
    assert ForwardEventType.GAP_RECORDED in [e.event_type for e in result.events]
    for event in result.events:
        assert repo.append_event(conn, event) is not None

    replayed = rebuild(
        signal,
        _stored_stream(conn, signal),
        reference_time=K0 + timedelta(minutes=6),
    )
    assert replayed.certified_gap_keys == (K0,)
    assert replayed.coverage_watermarks == (K1,)


# -- P1-28: the conflict event is durable --------------------------------


def test_an_evidence_conflict_is_durably_persisted(conn) -> None:
    signal = f.signal()
    repo.seal_signal(conn, signal)
    result = resolve(
        signal,
        [a.quiet(K0), a.bar(K0, high="500")],
        reference_time=K0 + a.M5,
    )
    conflicts = [
        e for e in result.events if e.event_type is ForwardEventType.EVIDENCE_CONFLICT
    ]
    assert len(conflicts) == 1
    for event in result.events:
        assert repo.append_event(conn, event) is not None

    rows = repo.list_events(conn, forward_signal_id=signal.forward_signal_id)
    stored = [r for r in rows if r["event_type"] == "EVIDENCE_CONFLICT"]
    assert len(stored) == 1
    assert stored[0]["evidence_market_key"] == K0
    assert stored[0]["canonical_evidence_digest"] is not None

    # The blocked condition rebuilds from the stream alone.
    replayed = rebuild(
        signal,
        _stored_stream(conn, signal),
        reference_time=K0 + a.M5,
    )
    assert replayed.conflict_keys == (K0,)
    assert replayed.open_gap_at == K0
    assert replayed.evaluated_market_keys == ()


def test_a_persisted_conflict_at_expiry_is_insufficient_data(conn) -> None:
    signal = a.grid_aligned_signal()
    repo.seal_signal(conn, signal)
    first = resolve(
        signal,
        [a.quiet(K0), a.bar(K0, high="500")],
        reference_time=K0 + a.M5,
    )
    for event in first.events:
        repo.append_event(conn, event)
    second = resolve(
        signal,
        (),
        reference_time=signal.expires_at + timedelta(minutes=1),
        prior_events=_stored_stream(conn, signal),
    )
    for event in second.events:
        assert repo.append_event(conn, event) is not None
    from app.forward_tracking import ForwardLifecycleState

    assert second.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA
    assert ForwardEventType.EXPIRED in [e.event_type for e in second.events]


# -- P1-31..P1-35 against the real store ---------------------------------


def test_a_persisted_conflict_row_carries_the_incoming_digest(conn) -> None:
    """Audit provenance: the conflict row must show what differed."""
    signal = f.signal()
    repo.seal_signal(conn, signal)
    stored_bar = a.quiet(K0)
    incoming = a.bar(K0, high="500")
    result = resolve(signal, [stored_bar, incoming], reference_time=K0 + a.M5)
    for event in result.events:
        repo.append_event(conn, event)

    rows = repo.list_events(conn, forward_signal_id=signal.forward_signal_id)
    ingested = [r for r in rows if r["event_type"] == "EVIDENCE_INGESTED"]
    conflict = [r for r in rows if r["event_type"] == "EVIDENCE_CONFLICT"]
    assert len(ingested) == 1 and len(conflict) == 1
    assert ingested[0]["canonical_evidence_digest"] == stored_bar.canonical_digest
    assert conflict[0]["canonical_evidence_digest"] == incoming.canonical_digest
    assert (
        conflict[0]["canonical_evidence_digest"]
        != ingested[0]["canonical_evidence_digest"]
    )


def test_a_rebuild_of_a_stored_waiting_stream_invents_nothing(conn) -> None:
    """P1-33 end to end, with the stream actually durable."""
    signal = f.signal()
    repo.seal_signal(conn, signal)
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    for event in live.events:
        repo.append_event(conn, event)

    later = K1 + timedelta(minutes=6)
    replayed = rebuild(signal, _stored_stream(conn, signal), reference_time=later)
    assert replayed.evidence_unavailable_keys == ()
    assert replayed.open_gap_at is None

    delta = resolve(
        signal,
        (),
        reference_time=later,
        prior_events=_stored_stream(conn, signal),
    )
    assert [e.event_type for e in delta.events] == [
        ForwardEventType.EVIDENCE_UNAVAILABLE
    ]
    for event in delta.events:
        assert repo.append_event(conn, event) is not None
    assert (
        rebuild(
            signal, _stored_stream(conn, signal), reference_time=later
        ).evidence_unavailable_keys
        == (K1,)
    )


def test_a_coverage_row_outside_its_window_certifies_nothing(conn) -> None:
    """P1-35 against the store: start = end = K0, watermark K2."""
    signal = f.signal()
    repo.seal_signal(conn, signal)
    inconsistent = a.coverage(signal, window_start=K0, watermark=K0 + 2 * a.M5)
    inconsistent = inconsistent.model_copy(update={"requested_window_end": K0})
    assert repo.append_event(conn, inconsistent) is not None

    result = resolve(
        signal,
        (),
        reference_time=K0 + timedelta(minutes=6),
        prior_events=_stored_stream(conn, signal),
    )
    assert [e.event_type for e in result.events] == [
        ForwardEventType.EVIDENCE_UNAVAILABLE
    ]
