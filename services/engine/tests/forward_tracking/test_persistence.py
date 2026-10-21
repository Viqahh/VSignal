"""A11B persistence: migration, constraints and idempotency against real Postgres."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.forward_tracking import repository as repo
from app.forward_tracking.schema import (
    forward_decision_opportunities,
    forward_outcome_events,
    forward_signals,
)

from .conftest import requires_db

pytestmark = requires_db

_OPEN = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)
_CLOSE = _OPEN + timedelta(minutes=5)
_SEAL = _CLOSE + timedelta(minutes=1)


def _signal_values(signal_id: str = "a" * 64, slot: str = "b" * 64, **over):
    base = dict(
        forward_signal_id=signal_id,
        tracking_slot_key=slot,
        forward_identity_version="forward-signal-v0.1",
        target_policy_version="risk-v0.3",
        evidence_class="FORWARD_OBSERVED",
        surface="CRYPTO_V3",
        analysis_contract_version="decision-support-analysis-v0.3",
        asset_family="CRYPTO",
        instrument="BTCUSDT",
        timeframe="M5",
        data_shape="OHLC",
        trading_style="DAY_TRADE",
        requested_strategy_family="AUTO",
        selected_strategy_family="TREND_FOLLOWING",
        direction="BUY",
        analysis_bar_open_time=_OPEN,
        analysis_bar_close_time=_CLOSE,
        entry=Decimal("100"),
        stop=Decimal("95"),
        target_geometry="1=105;2=110;3=115",
        target_levels_json=json.dumps([["1", "105"], ["2", "110"], ["3", "115"]]),
        sealed_at=_SEAL,
        first_admissible_market_key=_CLOSE + timedelta(minutes=5),
        expires_at=_SEAL + timedelta(hours=12),
        feature_version="features-v0.2",
        strategy_version="trend-following-v0.1",
        router_version="auto-router-v0.1",
        risk_version="risk-v0.3",
        entry_source="BINANCE_SPOT_LAST_TRADE",
        entry_as_of=_SEAL,
        source_provider="BINANCE",
        data_semantics="OHLC",
        capability_provenance_json=None,
        payload_json="{}",
        payload_digest="c" * 64,
        idempotency_key=uuid4(),
    )
    return {**base, **over}


def _opportunity_values(opp_id: str = "d" * 64, **over):
    base = dict(
        forward_opportunity_id=opp_id,
        forward_opportunity_identity_version="forward-opportunity-v0.1",
        evidence_class="FORWARD_OBSERVED",
        surface="CRYPTO_V3",
        analysis_contract_version="decision-support-analysis-v0.3",
        asset_family="CRYPTO",
        instrument="BTCUSDT",
        timeframe="M5",
        data_shape="OHLC",
        trading_style="DAY_TRADE",
        requested_strategy_family="AUTO",
        selected_strategy_family="TREND_FOLLOWING",
        direction="NO_TRADE",
        anchor_kind="BAR_OPEN_UTC",
        anchor_value=_OPEN.isoformat(timespec="seconds"),
        analysis_bar_open_time=_OPEN,
        analysis_bar_close_time=_CLOSE,
        disposition="NO_TRADE",
        feature_version="features-v0.2",
        strategy_version="trend-following-v0.1",
        router_version="auto-router-v0.1",
        risk_version="risk-v0.3",
        generated_at=_SEAL,
        forward_signal_id=None,
        idempotency_key=uuid4(),
    )
    return {**base, **over}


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
        columns = {c["name"] for c in insp.get_columns(table)}
        assert "dataset_hash" not in columns, table


def test_the_accepted_history_tables_are_untouched(conn) -> None:
    names = set(inspect(conn).get_table_names())
    assert {"history_entries", "history_note_revisions"} <= names


def test_schema_module_matches_the_migrated_database(conn) -> None:
    """Keeps the query layer and the authoritative migration consistent."""
    insp = inspect(conn)
    for table in (forward_decision_opportunities, forward_signals, forward_outcome_events):
        live = {c["name"] for c in insp.get_columns(table.name)}
        declared = {c.name for c in table.c}
        assert declared == live, table.name


# -- constraints ----------------------------------------------------------


def test_a_signal_seals_and_is_readable(conn) -> None:
    assert repo.seal_signal(conn, _signal_values()) is not None
    assert repo.find_signal(conn, forward_signal_id="a" * 64) is not None


def test_resealing_the_same_identity_is_idempotent(conn) -> None:
    repo.seal_signal(conn, _signal_values())
    assert repo.seal_signal(conn, _signal_values()) is None
    assert conn.execute(text("select count(*) from forward_signals")).scalar() == 1


def test_a_second_different_signal_for_one_slot_is_refused(conn) -> None:
    """The first sealed plan wins; a re-analysis must not replace it."""
    repo.seal_signal(conn, _signal_values())
    with pytest.raises(IntegrityError):
        repo.seal_signal(
            conn,
            _signal_values(signal_id="f" * 64, entry=Decimal("101")),
        )


def test_a_non_forward_evidence_class_is_refused(conn) -> None:
    with pytest.raises(IntegrityError):
        repo.seal_signal(conn, _signal_values(evidence_class="HISTORICAL_SIMULATED"))


def test_a_non_directional_signal_is_refused(conn) -> None:
    with pytest.raises(IntegrityError):
        repo.seal_signal(conn, _signal_values(direction="NO_TRADE"))


def test_a_non_ohlc_signal_is_refused(conn) -> None:
    with pytest.raises(IntegrityError):
        repo.seal_signal(conn, _signal_values(data_shape="DAILY_REFERENCE"))


def test_an_already_expired_plan_is_refused_at_the_database(conn) -> None:
    with pytest.raises(IntegrityError):
        repo.seal_signal(conn, _signal_values(expires_at=_SEAL))


# -- opportunities --------------------------------------------------------


def test_a_duplicate_opportunity_is_idempotent(conn) -> None:
    """Retries must not inflate the decision population."""
    first = repo.record_opportunity(conn, _opportunity_values())
    second = repo.record_opportunity(conn, _opportunity_values(idempotency_key=uuid4()))
    assert first["forward_opportunity_id"] == second["forward_opportunity_id"]
    assert (
        conn.execute(
            text("select count(*) from forward_decision_opportunities")
        ).scalar()
        == 1
    )


def test_a_tracked_opportunity_must_reference_a_real_signal(conn) -> None:
    with pytest.raises(IntegrityError):
        repo.record_opportunity(
            conn,
            _opportunity_values(
                disposition="TRACKED_SIGNAL", direction="BUY", forward_signal_id="9" * 64
            ),
        )


def test_tracked_and_untracked_dispositions_are_enforced(conn) -> None:
    repo.seal_signal(conn, _signal_values())
    ok = repo.record_opportunity(
        conn,
        _opportunity_values(
            disposition="TRACKED_SIGNAL", direction="BUY", forward_signal_id="a" * 64
        ),
    )
    assert ok["forward_signal_id"] == "a" * 64
    with pytest.raises(IntegrityError):
        repo.record_opportunity(
            conn,
            _opportunity_values(opp_id="e" * 64, forward_signal_id="a" * 64),
        )


def test_every_frozen_disposition_is_accepted(conn) -> None:
    repo.seal_signal(conn, _signal_values())
    for index, disposition in enumerate(
        ("NO_TRADE", "ANALYSIS_UNAVAILABLE", "SURFACE_NOT_TRACKABLE", "PLAN_ALREADY_EXPIRED")
    ):
        repo.record_opportunity(
            conn, _opportunity_values(opp_id=f"{index}" * 64, disposition=disposition)
        )
    assert (
        conn.execute(text("select count(*) from forward_decision_opportunities")).scalar()
        == 4
    )


def test_an_unknown_disposition_is_refused(conn) -> None:
    with pytest.raises(IntegrityError):
        repo.record_opportunity(conn, _opportunity_values(disposition="LEGACY_V2"))


# -- events ---------------------------------------------------------------


def _event_values(**over):
    base = dict(
        id=uuid4(),
        forward_signal_id="a" * 64,
        sequence=1,
        event_type="EVIDENCE_INGESTED",
        idempotency_key="1" * 64,
    )
    return {**base, **over}


def test_events_append_and_read_back_in_sequence_order(conn) -> None:
    repo.seal_signal(conn, _signal_values())
    for seq in (1, 2, 3):
        repo.append_event(
            conn, _event_values(sequence=seq, idempotency_key=str(seq) * 64)
        )
    events = repo.list_events(conn, forward_signal_id="a" * 64)
    assert [e["sequence"] for e in events] == [1, 2, 3]
    assert repo.next_sequence(conn, forward_signal_id="a" * 64) == 4


def test_replaying_the_same_event_is_idempotent(conn) -> None:
    repo.seal_signal(conn, _signal_values())
    assert repo.append_event(conn, _event_values()) is not None
    assert repo.append_event(conn, _event_values(id=uuid4())) is None
    assert len(repo.list_events(conn, forward_signal_id="a" * 64)) == 1


def test_two_events_cannot_claim_one_sequence(conn) -> None:
    repo.seal_signal(conn, _signal_values())
    repo.append_event(conn, _event_values())
    with pytest.raises(IntegrityError):
        repo.append_event(conn, _event_values(idempotency_key="2" * 64))


def test_an_event_requires_an_existing_signal(conn) -> None:
    with pytest.raises(IntegrityError):
        repo.append_event(conn, _event_values(forward_signal_id="7" * 64))


def test_every_frozen_event_type_is_accepted(conn) -> None:
    repo.seal_signal(conn, _signal_values())
    types = (
        "EVIDENCE_INGESTED",
        "EVIDENCE_EVALUATED",
        "EVIDENCE_CONFLICT",
        "TARGET_RESOLVED",
        "STOP_HIT",
        "GAP_RECORDED",
        "EVIDENCE_UNAVAILABLE",
        "SESSION_UNVERIFIED",
        "ACQUISITION_COVERAGE",
        "LATE_EVIDENCE_IGNORED",
        "EXPIRED",
        "STATE_CHANGED",
    )
    for index, event_type in enumerate(types, start=1):
        repo.append_event(
            conn,
            _event_values(
                sequence=index,
                event_type=event_type,
                idempotency_key=f"{index:064d}",
            ),
        )
    assert len(repo.list_events(conn, forward_signal_id="a" * 64)) == len(types)


def test_an_unknown_event_type_is_refused(conn) -> None:
    repo.seal_signal(conn, _signal_values())
    with pytest.raises(IntegrityError):
        repo.append_event(conn, _event_values(event_type="WAITING"))


def test_only_acquisition_coverage_may_carry_a_watermark(conn) -> None:
    """A failed acquisition must never advance coverage, or it could certify a gap."""
    repo.seal_signal(conn, _signal_values())
    repo.append_event(
        conn,
        _event_values(
            event_type="ACQUISITION_COVERAGE",
            coverage_watermark=_CLOSE,
            provider="BINANCE",
        ),
    )
    with pytest.raises(IntegrityError):
        repo.append_event(
            conn,
            _event_values(
                sequence=2,
                idempotency_key="3" * 64,
                event_type="EVIDENCE_UNAVAILABLE",
                coverage_watermark=_CLOSE,
            ),
        )


def test_the_frozen_evidence_payload_round_trips(conn) -> None:
    """Stored evidence must be sufficient to rebuild without a provider."""
    repo.seal_signal(conn, _signal_values())
    repo.append_event(
        conn,
        _event_values(
            event_type="EVIDENCE_EVALUATED",
            evidence_market_key=_CLOSE,
            evidence_close_time=_CLOSE + timedelta(minutes=5),
            evidence_open=Decimal("100"),
            evidence_high=Decimal("106"),
            evidence_low=Decimal("99"),
            evidence_close=Decimal("104"),
            canonical_evidence_digest="b" * 64,
            provider="BINANCE",
            data_semantics="OHLC",
            provider_as_of=_CLOSE,
        ),
    )
    stored = repo.list_events(conn, forward_signal_id="a" * 64)[0]
    assert stored["evidence_high"] == Decimal("106")
    assert stored["canonical_evidence_digest"] == "b" * 64
    assert stored["evidence_market_key"] == _CLOSE
