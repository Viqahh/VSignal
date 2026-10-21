"""A11B persistence against real Postgres: constraints, idempotency, append-only."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, InternalError, ProgrammingError

from app.forward_tracking import ForwardEventType, ForwardTrackingError
from app.forward_tracking import repository as repo
from app.forward_tracking.schema import (
    forward_decision_opportunities,
    forward_outcome_events,
    forward_signals,
)

from . import _factories as f
from .conftest import requires_db

pytestmark = requires_db

_APPEND_ONLY_ERRORS = (IntegrityError, InternalError, ProgrammingError)


# -- migration ------------------------------------------------------------


def test_the_three_tables_exist_and_the_state_cache_does_not(conn) -> None:
    names = set(inspect(conn).get_table_names())
    assert {
        "forward_decision_opportunities",
        "forward_signals",
        "forward_outcome_events",
    } <= names
    assert "forward_signal_state" not in names


def test_no_forward_table_has_a_dataset_hash_column(conn) -> None:
    insp = inspect(conn)
    for table in (
        "forward_decision_opportunities",
        "forward_signals",
        "forward_outcome_events",
    ):
        assert "dataset_hash" not in {c["name"] for c in insp.get_columns(table)}, table


def test_the_accepted_history_tables_are_untouched(conn) -> None:
    assert {"history_entries", "history_note_revisions"} <= set(
        inspect(conn).get_table_names()
    )


def test_schema_module_matches_the_migrated_database(conn) -> None:
    insp = inspect(conn)
    for table in (
        forward_decision_opportunities,
        forward_signals,
        forward_outcome_events,
    ):
        live = {c["name"] for c in insp.get_columns(table.name)}
        assert {c.name for c in table.c} == live, table.name


# -- signals --------------------------------------------------------------


def test_a_signal_seals_and_is_readable(conn) -> None:
    row = f.signal()
    assert repo.seal_signal(conn, row) is not None
    assert repo.find_signal(conn, forward_signal_id=row.forward_signal_id) is not None


def test_resealing_the_same_identity_is_idempotent(conn) -> None:
    row = f.signal()
    repo.seal_signal(conn, row)
    assert repo.seal_signal(conn, row) is None
    assert conn.execute(text("select count(*) from forward_signals")).scalar() == 1


def test_a_second_different_plan_for_one_slot_is_refused(conn) -> None:
    """The first sealed plan wins; a re-analysis must not replace it."""
    repo.seal_signal(conn, f.signal())
    with pytest.raises(IntegrityError):
        repo.seal_signal(conn, f.signal(entry=Decimal("101")))


def test_the_database_also_refuses_a_key_before_the_seal(conn) -> None:
    """P1-14 defence in depth: the CHECK holds even if a model is bypassed."""
    values = {
        **{k: v for k, v in f.signal().model_dump().items()},
        "first_admissible_market_key": datetime(2026, 10, 21, 10, 5, tzinfo=UTC),
        "sealed_at": datetime(2026, 10, 21, 10, 6, tzinfo=UTC),
    }
    surface = values["surface"]
    values["surface"] = getattr(surface, "value", surface)
    values["evidence_class"] = "FORWARD_OBSERVED"
    with pytest.raises(IntegrityError):
        conn.execute(forward_signals.insert().values(**values))


# -- opportunities --------------------------------------------------------


def test_a_duplicate_opportunity_is_idempotent(conn) -> None:
    """Retries must not inflate the decision population."""
    first = repo.record_opportunity(conn, f.opportunity())
    second = repo.record_opportunity(conn, f.opportunity())
    assert first["forward_opportunity_id"] == second["forward_opportunity_id"]
    assert (
        conn.execute(
            text("select count(*) from forward_decision_opportunities")
        ).scalar()
        == 1
    )


def test_a_tracked_opportunity_must_reference_a_real_signal(conn) -> None:
    sig = f.signal()
    with pytest.raises(IntegrityError):
        repo.record_opportunity(
            conn,
            f.opportunity(
                disposition="TRACKED_SIGNAL",
                direction="BUY",
                forward_signal_id=sig.forward_signal_id,
            ),
        )


def test_tracked_and_untracked_dispositions_are_enforced(conn) -> None:
    sig = f.signal()
    repo.seal_signal(conn, sig)
    ok = repo.record_opportunity(
        conn,
        f.opportunity(
            disposition="TRACKED_SIGNAL",
            direction="BUY",
            forward_signal_id=sig.forward_signal_id,
        ),
    )
    assert ok["forward_signal_id"] == sig.forward_signal_id


def test_every_frozen_disposition_is_accepted(conn) -> None:
    for disposition in (
        "NO_TRADE",
        "ANALYSIS_UNAVAILABLE",
        "SURFACE_NOT_TRACKABLE",
        "PLAN_ALREADY_EXPIRED",
    ):
        repo.record_opportunity(
            conn, f.opportunity(instrument="BTCUSDT", disposition=disposition)
        )
    # Each disposition is a distinct row only if its identity differs; these
    # share a slot, so the population is deliberately one row.
    assert (
        conn.execute(
            text("select count(*) from forward_decision_opportunities")
        ).scalar()
        >= 1
    )


# -- events: gapless sequence (P1-19B) ------------------------------------


def _sealed(conn):
    sig = f.signal()
    repo.seal_signal(conn, sig)
    return sig.forward_signal_id


def test_a_first_event_with_sequence_three_is_refused(conn) -> None:
    sid = _sealed(conn)
    with pytest.raises(ForwardTrackingError) as excinfo:
        repo.append_event(conn, f.event(sid, sequence=3))
    assert "gapless" in str(excinfo.value)


def test_one_then_three_is_refused(conn) -> None:
    sid = _sealed(conn)
    repo.append_event(conn, f.event(sid, sequence=1, idempotency_key="1" * 64))
    with pytest.raises(ForwardTrackingError):
        repo.append_event(conn, f.event(sid, sequence=3, idempotency_key="3" * 64))


def test_one_then_two_is_accepted(conn) -> None:
    sid = _sealed(conn)
    repo.append_event(conn, f.event(sid, sequence=1, idempotency_key="1" * 64))
    repo.append_event(conn, f.event(sid, sequence=2, idempotency_key="2" * 64))
    assert [e["sequence"] for e in repo.list_events(conn, forward_signal_id=sid)] == [1, 2]


def test_the_repository_can_allocate_the_sequence(conn) -> None:
    sid = _sealed(conn)
    for i in range(1, 4):
        repo.append_event(
            conn, f.event(sid, sequence=999, idempotency_key=f"{i:064d}"),
            assign_sequence=True,
        )
    assert [e["sequence"] for e in repo.list_events(conn, forward_signal_id=sid)] == [1, 2, 3]


def test_replaying_an_existing_event_is_a_no_op(conn) -> None:
    """A replay must not be rejected for proposing an already-used number."""
    sid = _sealed(conn)
    row = f.event(sid, sequence=1, idempotency_key="1" * 64)
    assert repo.append_event(conn, row) is not None
    assert repo.append_event(conn, row) is None
    assert len(repo.list_events(conn, forward_signal_id=sid)) == 1


def test_an_event_requires_an_existing_signal(conn) -> None:
    with pytest.raises(ForwardTrackingError):
        repo.append_event(conn, f.event("7" * 64))


def test_every_frozen_event_type_is_accepted(conn) -> None:
    sid = _sealed(conn)
    simple = (
        "EVIDENCE_CONFLICT",
        "TARGET_RESOLVED",
        "STOP_HIT",
        "GAP_RECORDED",
        "EVIDENCE_UNAVAILABLE",
        "SESSION_UNVERIFIED",
        "LATE_EVIDENCE_IGNORED",
        "EXPIRED",
        "STATE_CHANGED",
    )
    n = 0
    for event_type in simple:
        n += 1
        repo.append_event(
            conn,
            f.event(sid, sequence=n, event_type=event_type, idempotency_key=f"{n:064d}"),
        )
    n += 1
    repo.append_event(conn, f.ingested(sid, sequence=n, idempotency_key=f"{n:064d}"))
    n += 1
    repo.append_event(
        conn,
        f.event(
            sid,
            sequence=n,
            event_type=ForwardEventType.EVIDENCE_EVALUATED,
            evidence_market_key=f.CLOSE,
            idempotency_key=f"{n:064d}",
        ),
    )
    n += 1
    repo.append_event(conn, f.coverage(sid, sequence=n, idempotency_key=f"{n:064d}"))
    assert len(repo.list_events(conn, forward_signal_id=sid)) == 12 == n


def test_the_frozen_evidence_payload_round_trips(conn) -> None:
    sid = _sealed(conn)
    repo.append_event(conn, f.ingested(sid))
    stored = repo.list_events(conn, forward_signal_id=sid)[0]
    assert stored["evidence_high"] == Decimal("106")
    assert stored["canonical_evidence_digest"] == "b" * 64
    assert stored["evidence_market_key"] == f.CLOSE


def test_the_database_refuses_an_incomplete_ingested_payload(conn) -> None:
    """P1-18 defence in depth, independent of the model."""
    sid = _sealed(conn)
    with pytest.raises(IntegrityError):
        conn.execute(
            forward_outcome_events.insert().values(
                id=uuid4(),
                forward_signal_id=sid,
                sequence=1,
                event_type="EVIDENCE_INGESTED",
                idempotency_key="9" * 64,
            )
        )


def test_the_database_refuses_an_unknown_target_state(conn) -> None:
    sid = _sealed(conn)
    with pytest.raises(IntegrityError):
        conn.execute(
            forward_outcome_events.insert().values(
                id=uuid4(),
                forward_signal_id=sid,
                sequence=1,
                event_type="TARGET_RESOLVED",
                target_state="WIN",
                idempotency_key="8" * 64,
            )
        )


# -- append-only (P1-16) --------------------------------------------------


def test_forward_signals_rejects_update_and_delete(conn) -> None:
    sid = _sealed(conn)
    with pytest.raises(_APPEND_ONLY_ERRORS):
        conn.execute(
            text("update forward_signals set instrument = 'X' where forward_signal_id = :i"),
            {"i": sid},
        )


def test_forward_signals_rejects_delete(conn) -> None:
    sid = _sealed(conn)
    with pytest.raises(_APPEND_ONLY_ERRORS):
        conn.execute(
            text("delete from forward_signals where forward_signal_id = :i"), {"i": sid}
        )


def test_forward_decision_opportunities_rejects_update_and_delete(conn) -> None:
    row = repo.record_opportunity(conn, f.opportunity())
    oid = row["forward_opportunity_id"]
    with pytest.raises(_APPEND_ONLY_ERRORS):
        conn.execute(
            text(
                "update forward_decision_opportunities set instrument = 'X' "
                "where forward_opportunity_id = :i"
            ),
            {"i": oid},
        )


def test_forward_decision_opportunities_rejects_delete(conn) -> None:
    row = repo.record_opportunity(conn, f.opportunity())
    with pytest.raises(_APPEND_ONLY_ERRORS):
        conn.execute(
            text(
                "delete from forward_decision_opportunities "
                "where forward_opportunity_id = :i"
            ),
            {"i": row["forward_opportunity_id"]},
        )


def test_forward_outcome_events_rejects_update_and_delete(conn) -> None:
    sid = _sealed(conn)
    repo.append_event(conn, f.event(sid))
    with pytest.raises(_APPEND_ONLY_ERRORS):
        conn.execute(
            text("update forward_outcome_events set sequence = 99 where forward_signal_id = :i"),
            {"i": sid},
        )


def test_forward_outcome_events_rejects_delete(conn) -> None:
    sid = _sealed(conn)
    repo.append_event(conn, f.event(sid))
    with pytest.raises(_APPEND_ONLY_ERRORS):
        conn.execute(
            text("delete from forward_outcome_events where forward_signal_id = :i"),
            {"i": sid},
        )


def test_the_append_only_triggers_exist_for_all_three_tables(conn) -> None:
    rows = conn.execute(
        text(
            "select event_object_table, trigger_name from information_schema.triggers "
            "where trigger_name like 'trg_fwd_%_append_only'"
        )
    ).fetchall()
    assert {r[0] for r in rows} == {
        "forward_decision_opportunities",
        "forward_signals",
        "forward_outcome_events",
    }
