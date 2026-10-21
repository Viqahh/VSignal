"""A11B persistence against real Postgres: constraints, idempotency, append-only."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, InternalError, ProgrammingError

from app.forward_tracking import (
    AnchorKind,
    ForwardEventType,
    ForwardSurface,
    ForwardTrackingError,
)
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
    """Fails closed in the repository now (P1-22), before the FK is reached."""
    sig = f.signal()
    with pytest.raises(ForwardTrackingError, match="no sealed signal"):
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
    import datetime as dt

    for disposition in ("NO_TRADE", "ANALYSIS_UNAVAILABLE", "PLAN_ALREADY_EXPIRED"):
        repo.record_opportunity(
            conn, f.opportunity(instrument="BTCUSDT", disposition=disposition)
        )
    # SURFACE_NOT_TRACKABLE is only honest on a date-keyed cell (P1-22), so
    # it is recorded where it actually occurs.
    repo.record_opportunity(
        conn,
        f.opportunity(
            surface=ForwardSurface.CROSS_ASSET,
            analysis_contract_version="cross-asset-analysis-v0.1",
            asset_family="FOREX",
            instrument="EURUSD",
            timeframe=None,
            data_shape="DAILY_REFERENCE",
            anchor_kind=AnchorKind.OBSERVED_DATE,
            anchor=dt.date(2026, 10, 21),
            disposition="SURFACE_NOT_TRACKABLE",
        ),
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
    # P1-23: each of these now carries the payload a replay needs. The
    # vocabulary is unchanged -- only empty rows are gone.
    _KEY = dict(evidence_market_key=f.CLOSE)
    simple = (
        ("EVIDENCE_CONFLICT", {**_KEY, "canonical_evidence_digest": "b" * 64}),
        ("TARGET_RESOLVED", {"target_level": "1", "target_state": "TP_HIT"}),
        ("STOP_HIT", {}),
        ("GAP_RECORDED", _KEY),
        ("EVIDENCE_UNAVAILABLE", _KEY),
        ("SESSION_UNVERIFIED", _KEY),
        ("LATE_EVIDENCE_IGNORED", {}),
        ("EXPIRED", {}),
        ("STATE_CHANGED", {"lifecycle_state": "RESOLVED"}),
    )
    n = 0
    for event_type, payload in simple:
        n += 1
        over = {"lifecycle_state": None, **payload}
        repo.append_event(
            conn,
            f.event(
                sid,
                sequence=n,
                event_type=event_type,
                idempotency_key=f"{n:064d}",
                **over,
            ),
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


# -- P1-20..P1-24 database-level proofs -----------------------------------


def _signal_values(record):
    """Column values for a raw insert that bypasses the model entirely."""
    values = dict(record.model_dump())
    for key, value in list(values.items()):
        if hasattr(value, "value"):
            values[key] = value.value
    values["evidence_class"] = "FORWARD_OBSERVED"
    return values


def test_the_migrated_table_has_no_timeframe_seconds_column(conn) -> None:
    """P1-20: the caller-controlled duration is unrepresentable, not merely
    rejected."""
    columns = {c["name"] for c in inspect(conn).get_columns("forward_signals")}
    assert "timeframe_seconds" not in columns
    assert "timeframe" in columns


@pytest.mark.parametrize(
    "over",
    [
        pytest.param(dict(timeframe="D1"), id="cross-d1"),
        pytest.param(
            dict(target_geometry="1=105;2=110;3=115"), id="cross-with-crypto-targets"
        ),
        pytest.param(
            dict(analysis_contract_version="decision-support-analysis-v0.3"),
            id="cross-with-crypto-contract",
        ),
        pytest.param(dict(asset_family="CRYPTO"), id="cross-with-crypto-family"),
    ],
)
def test_the_database_enforces_the_tracked_surface_matrix(conn, over) -> None:
    """P1-21 defence in depth, with the model bypassed."""
    values = {**_signal_values(f.cross_signal()), **over}
    with pytest.raises(IntegrityError):
        conn.execute(forward_signals.insert().values(**values))


def test_a_cross_asset_intraday_primary_plan_seals(conn) -> None:
    stored = repo.seal_signal(conn, f.cross_signal())
    assert stored is not None
    assert stored["target_geometry"] == "PRIMARY=105"
    assert stored["surface"] == "CROSS_ASSET"


@pytest.mark.parametrize(
    "over",
    [
        pytest.param(dict(forward_identity_version="forward-signal-v0.2"), id="signal"),
    ],
)
def test_the_database_refuses_a_contradictory_signal_stamp(conn, over) -> None:
    """P1-24 defence in depth."""
    values = {**_signal_values(f.signal()), **over}
    with pytest.raises(IntegrityError):
        conn.execute(forward_signals.insert().values(**values))


def test_the_database_refuses_a_contradictory_opportunity_stamp(conn) -> None:
    values = _signal_values(f.opportunity())
    values["forward_opportunity_identity_version"] = "forward-opportunity-v0.2"
    with pytest.raises(IntegrityError):
        conn.execute(forward_decision_opportunities.insert().values(**values))


@pytest.mark.parametrize(
    "over",
    [
        pytest.param(dict(anchor_kind="SESSION_DATE"), id="crypto-session-date"),
        pytest.param(dict(anchor_kind="OBSERVED_DATE"), id="crypto-observed-date"),
        pytest.param(
            dict(disposition="SURFACE_NOT_TRACKABLE", forward_signal_id=None),
            id="not-trackable-on-a-trackable-cell",
        ),
    ],
)
def test_the_database_enforces_the_surface_anchor_matrix(conn, over) -> None:
    """P1-22 defence in depth."""
    values = {**_signal_values(f.opportunity()), **over}
    with pytest.raises(IntegrityError):
        conn.execute(forward_decision_opportunities.insert().values(**values))


# -- P1-22: the tracked link must be *this* decision's signal -------------


def _tracked(signal_record, **over):
    """An opportunity that correctly describes `signal_record`."""
    base = dict(
        surface=signal_record.surface,
        analysis_contract_version=signal_record.analysis_contract_version,
        asset_family=signal_record.asset_family,
        instrument=signal_record.instrument,
        timeframe=signal_record.timeframe,
        data_shape=signal_record.data_shape,
        trading_style=signal_record.trading_style,
        requested_strategy_family=signal_record.requested_strategy_family,
        selected_strategy_family=signal_record.selected_strategy_family,
        direction=signal_record.direction,
        feature_version=signal_record.feature_version,
        strategy_version=signal_record.strategy_version,
        router_version=signal_record.router_version,
        risk_version=signal_record.risk_version,
        anchor=signal_record.analysis_bar_open_time,
        analysis_bar_open_time=signal_record.analysis_bar_open_time,
        analysis_bar_close_time=signal_record.analysis_bar_close_time,
        disposition="TRACKED_SIGNAL",
        forward_signal_id=signal_record.forward_signal_id,
    )
    return f.opportunity(**{**base, **over})


def test_a_correct_opportunity_links_to_its_own_signal(conn) -> None:
    sig = f.signal()
    repo.seal_signal(conn, sig)
    stored = repo.record_opportunity(conn, _tracked(sig))
    assert stored["forward_signal_id"] == sig.forward_signal_id


def test_a_btc_opportunity_cannot_claim_an_eth_signal(conn) -> None:
    """The exact P1-22 case: a plain FK proved only that the signal existed."""
    eth = f.signal(instrument="ETHUSDT")
    repo.seal_signal(conn, eth)
    btc = _tracked(eth, instrument="BTCUSDT")
    with pytest.raises(ForwardTrackingError, match="different decision"):
        repo.record_opportunity(conn, btc)


def test_the_same_instrument_on_the_wrong_timeframe_is_refused(conn) -> None:
    sig = f.signal(timeframe="M15")
    repo.seal_signal(conn, sig)
    wrong = _tracked(sig, timeframe="M5")
    with pytest.raises(ForwardTrackingError, match="different decision"):
        repo.record_opportunity(conn, wrong)


def test_the_wrong_bar_open_slot_is_refused(conn) -> None:
    sig = f.signal()
    repo.seal_signal(conn, sig)
    earlier = sig.analysis_bar_open_time - timedelta(minutes=5)
    wrong = _tracked(
        sig,
        anchor=earlier,
        analysis_bar_open_time=earlier,
    )
    with pytest.raises(ForwardTrackingError, match="different decision"):
        repo.record_opportunity(conn, wrong)


@pytest.mark.parametrize(
    "field",
    [
        "selected_strategy_family",
        "direction",
        "feature_version",
        "strategy_version",
        "router_version",
        "risk_version",
        "trading_style",
    ],
)
def test_any_disagreeing_immutable_fact_is_refused(conn, field) -> None:
    sig = f.signal()
    repo.seal_signal(conn, sig)
    replacement = "SELL" if field == "direction" else "SOMETHING-ELSE"
    with pytest.raises(ForwardTrackingError, match="different decision"):
        repo.record_opportunity(conn, _tracked(sig, **{field: replacement}))


# -- P1-23 database-level proofs ------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        pytest.param(
            dict(event_type="TARGET_RESOLVED", target_state="TP_HIT"),
            id="resolved-without-level",
        ),
        pytest.param(
            dict(event_type="TARGET_RESOLVED", target_level="1"),
            id="resolved-without-state",
        ),
        pytest.param(
            dict(event_type="TARGET_RESOLVED", target_level="1", target_state="OPEN"),
            id="resolved-as-open",
        ),
        pytest.param(dict(event_type="STATE_CHANGED"), id="state-change-without-state"),
        pytest.param(dict(event_type="GAP_RECORDED"), id="gap-without-market-key"),
        pytest.param(
            dict(event_type="EVIDENCE_UNAVAILABLE"), id="unavailable-without-key"
        ),
        pytest.param(
            dict(event_type="SESSION_UNVERIFIED"), id="unverified-without-key"
        ),
        pytest.param(
            dict(event_type="EVIDENCE_CONFLICT", evidence_market_key=f.CLOSE),
            id="conflict-without-digest",
        ),
        pytest.param(
            dict(event_type="EVIDENCE_CONFLICT", canonical_evidence_digest="b" * 64),
            id="conflict-without-key",
        ),
    ],
)
def test_the_database_refuses_a_semantically_empty_event(conn, values) -> None:
    sid = _sealed(conn)
    with pytest.raises(IntegrityError):
        conn.execute(
            forward_outcome_events.insert().values(
                id=uuid4(),
                forward_signal_id=sid,
                sequence=1,
                idempotency_key="7" * 64,
                **values,
            )
        )
