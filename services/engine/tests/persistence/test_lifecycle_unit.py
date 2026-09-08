"""Pure lifecycle-rule tests — no database."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.persistence import lifecycle as lc
from app.persistence.enums import SignalEventType, SignalStatus
from app.persistence.errors import InvalidLifecycleTransition, PersistenceInputError
from app.persistence.lifecycle import (
    ALLOWED_TRANSITIONS,
    is_terminal,
    is_terminal_event,
    require_utc,
    status_after,
    validate_event_price,
    validate_event_time,
    validate_lifecycle_event_type,
    validate_transition,
)

S = SignalStatus
E = SignalEventType
T0 = datetime(2024, 6, 1, 1, tzinfo=UTC)
EXP = datetime(2024, 6, 1, 13, tzinfo=UTC)


@pytest.mark.parametrize(
    "current, event",
    [
        (S.ACTIVE, E.TP1_HIT),
        (S.ACTIVE, E.SL_HIT),
        (S.ACTIVE, E.EXPIRED),
        (S.ACTIVE, E.INVALIDATED),
        (S.ACTIVE, E.CANCELLED),
        (S.TP1_HIT, E.TP2_HIT),
        (S.TP1_HIT, E.SL_HIT),
        (S.TP2_HIT, E.TP3_HIT),
        (S.TP2_HIT, E.SL_HIT),
    ],
)
def test_allowed_transitions(current, event):
    validate_transition(current, event)  # no raise


@pytest.mark.parametrize(
    "current, event",
    [
        (S.ACTIVE, E.TP2_HIT),
        (S.ACTIVE, E.TP3_HIT),
        (S.TP1_HIT, E.TP3_HIT),
        (S.TP1_HIT, E.TP1_HIT),
    ],
)
def test_rejected_skips(current, event):
    with pytest.raises(InvalidLifecycleTransition):
        validate_transition(current, event)


@pytest.mark.parametrize(
    "current", [S.TP3_HIT, S.SL_HIT, S.EXPIRED, S.INVALIDATED, S.CANCELLED]
)
def test_no_transition_out_of_terminal(current):
    assert is_terminal(current)
    with pytest.raises(InvalidLifecycleTransition):
        validate_transition(current, E.CANCELLED)


def test_tp_then_sl_is_allowed():
    validate_transition(S.TP1_HIT, E.SL_HIT)
    validate_transition(S.TP2_HIT, E.SL_HIT)


def test_transition_graph_is_read_only():
    from types import MappingProxyType

    assert isinstance(ALLOWED_TRANSITIONS, MappingProxyType)
    assert isinstance(lc._STATUS_FOR_EVENT, MappingProxyType)

    with pytest.raises(TypeError):
        ALLOWED_TRANSITIONS[S.ACTIVE] = frozenset()
    with pytest.raises(TypeError):
        del ALLOWED_TRANSITIONS[S.ACTIVE]
    with pytest.raises(TypeError):
        lc._STATUS_FOR_EVENT[E.SL_HIT] = S.ACTIVE
    # values are frozensets — no in-place mutation either
    with pytest.raises(AttributeError):
        ALLOWED_TRANSITIONS[S.ACTIVE].add(E.SIGNAL_CREATED)

    # graph unchanged after the mutation attempts
    assert ALLOWED_TRANSITIONS[S.ACTIVE] == frozenset(
        {E.TP1_HIT, E.SL_HIT, E.EXPIRED, E.INVALIDATED, E.CANCELLED}
    )
    validate_transition(S.ACTIVE, E.TP1_HIT)
    with pytest.raises(InvalidLifecycleTransition):
        validate_transition(S.ACTIVE, E.TP2_HIT)


def test_status_after_and_terminal_event():
    assert status_after(E.TP1_HIT) is S.TP1_HIT
    assert status_after(E.SL_HIT) is S.SL_HIT
    assert is_terminal_event(E.TP3_HIT) is True
    assert is_terminal_event(E.SL_HIT) is True
    assert is_terminal_event(E.TP1_HIT) is False
    assert is_terminal_event(E.TP2_HIT) is False


def test_signal_created_is_not_a_lifecycle_event():
    with pytest.raises(PersistenceInputError, match="SIGNAL_CREATED"):
        validate_lifecycle_event_type(E.SIGNAL_CREATED)


@pytest.mark.parametrize("event", [E.TP1_HIT, E.TP2_HIT, E.TP3_HIT, E.SL_HIT])
def test_price_required_for_targets_and_stop(event):
    with pytest.raises(PersistenceInputError, match="requires a price"):
        validate_event_price(event, None)
    validate_event_price(event, Decimal("100"))


@pytest.mark.parametrize("event", [E.EXPIRED, E.INVALIDATED, E.CANCELLED])
def test_price_optional_for_expired_invalidated_cancelled(event):
    validate_event_price(event, None)  # no raise


@pytest.mark.parametrize("bad", [Decimal("0"), Decimal("-1"), Decimal("NaN"), 100.0, 100])
def test_bad_event_price_rejected(bad):
    with pytest.raises(PersistenceInputError):
        validate_event_price(E.TP1_HIT, bad)


def test_require_utc_rejects_naive_and_offset():
    require_utc(T0, "x")  # ok
    with pytest.raises(PersistenceInputError):
        require_utc(datetime(2024, 6, 1, 1), "x")  # naive
    with pytest.raises(PersistenceInputError):
        require_utc(datetime(2024, 6, 1, 1, tzinfo=timezone(timedelta(hours=8))), "x")


def test_event_time_before_generated_at_rejected():
    with pytest.raises(PersistenceInputError, match="before the signal's generated_at"):
        validate_event_time(
            event_type=E.TP1_HIT,
            occurred_at=T0 - timedelta(seconds=1),
            generated_at=T0,
            expires_at=EXP,
            latest_event_at=None,
        )


def test_event_time_backwards_rejected():
    with pytest.raises(PersistenceInputError, match="backwards"):
        validate_event_time(
            event_type=E.TP2_HIT,
            occurred_at=T0 + timedelta(minutes=5),
            generated_at=T0,
            expires_at=EXP,
            latest_event_at=T0 + timedelta(minutes=10),
        )


def test_target_after_expiry_rejected():
    with pytest.raises(PersistenceInputError, match="after the signal's expires_at"):
        validate_event_time(
            event_type=E.TP1_HIT,
            occurred_at=EXP + timedelta(seconds=1),
            generated_at=T0,
            expires_at=EXP,
            latest_event_at=None,
        )


def test_expired_before_expiry_rejected_exactly_at_allowed():
    with pytest.raises(PersistenceInputError, match="EXPIRED occurred_at is before"):
        validate_event_time(
            event_type=E.EXPIRED,
            occurred_at=EXP - timedelta(seconds=1),
            generated_at=T0,
            expires_at=EXP,
            latest_event_at=None,
        )
    validate_event_time(
        event_type=E.EXPIRED,
        occurred_at=EXP,
        generated_at=T0,
        expires_at=EXP,
        latest_event_at=None,
    )
