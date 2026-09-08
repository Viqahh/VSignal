"""Pure signal-lifecycle rules — no database, unit-testable in isolation.

The transition graph is frozen for Phase 6 (`docs/PERSISTENCE_SPEC.md`). Phase 6
never inspects a candle; it validates *supplied* lifecycle facts.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import Decimal
from types import MappingProxyType

from .enums import SignalEventType, SignalStatus
from .errors import InvalidLifecycleTransition, PersistenceInputError

# status -> event types that may be recorded from it.
#
# The graph is frozen for Phase 6. It is exposed as a read-only
# ``MappingProxyType`` over ``frozenset`` values so production code cannot mutate
# the transition contract at runtime (no reachable backing dict, no set that can
# be added to). There is deliberately no registry and no runtime configuration.
ALLOWED_TRANSITIONS: Mapping[SignalStatus, frozenset[SignalEventType]] = MappingProxyType(
    {
        SignalStatus.ACTIVE: frozenset(
            {
                SignalEventType.TP1_HIT,
                SignalEventType.SL_HIT,
                SignalEventType.EXPIRED,
                SignalEventType.INVALIDATED,
                SignalEventType.CANCELLED,
            }
        ),
        SignalStatus.TP1_HIT: frozenset(
            {
                SignalEventType.TP2_HIT,
                SignalEventType.SL_HIT,
                SignalEventType.EXPIRED,
                SignalEventType.INVALIDATED,
                SignalEventType.CANCELLED,
            }
        ),
        SignalStatus.TP2_HIT: frozenset(
            {
                SignalEventType.TP3_HIT,
                SignalEventType.SL_HIT,
                SignalEventType.EXPIRED,
                SignalEventType.INVALIDATED,
                SignalEventType.CANCELLED,
            }
        ),
    }
)

TERMINAL_STATUSES: frozenset[SignalStatus] = frozenset(
    {
        SignalStatus.TP3_HIT,
        SignalStatus.SL_HIT,
        SignalStatus.EXPIRED,
        SignalStatus.INVALIDATED,
        SignalStatus.CANCELLED,
    }
)

#: lifecycle event -> the status the signal moves to (1:1 by name). Read-only
#: for the same reason as ``ALLOWED_TRANSITIONS``.
_STATUS_FOR_EVENT: Mapping[SignalEventType, SignalStatus] = MappingProxyType(
    {
        SignalEventType.TP1_HIT: SignalStatus.TP1_HIT,
        SignalEventType.TP2_HIT: SignalStatus.TP2_HIT,
        SignalEventType.TP3_HIT: SignalStatus.TP3_HIT,
        SignalEventType.SL_HIT: SignalStatus.SL_HIT,
        SignalEventType.EXPIRED: SignalStatus.EXPIRED,
        SignalEventType.INVALIDATED: SignalStatus.INVALIDATED,
        SignalEventType.CANCELLED: SignalStatus.CANCELLED,
    }
)

#: events that require a positive Decimal price.
_PRICE_REQUIRED: frozenset[SignalEventType] = frozenset(
    {
        SignalEventType.TP1_HIT,
        SignalEventType.TP2_HIT,
        SignalEventType.TP3_HIT,
        SignalEventType.SL_HIT,
    }
)

_LIFECYCLE_EVENTS: frozenset[SignalEventType] = frozenset(_STATUS_FOR_EVENT)
_UTC_OFFSET = timedelta(0)


def is_terminal(status: SignalStatus) -> bool:
    return status in TERMINAL_STATUSES


def status_after(event_type: SignalEventType) -> SignalStatus:
    return _STATUS_FOR_EVENT[event_type]


def is_terminal_event(event_type: SignalEventType) -> bool:
    return _STATUS_FOR_EVENT[event_type] in TERMINAL_STATUSES


def require_utc(value: datetime, label: str) -> None:
    offset = value.utcoffset() if isinstance(value, datetime) else None
    if not isinstance(value, datetime) or value.tzinfo is None or offset != _UTC_OFFSET:
        raise PersistenceInputError(
            f"{label} must be a timezone-aware UTC datetime, got {value!r}"
        )


def validate_lifecycle_event_type(event_type: SignalEventType) -> None:
    if event_type == SignalEventType.SIGNAL_CREATED:
        raise PersistenceInputError(
            "SIGNAL_CREATED is written atomically with the signal, not as a "
            "lifecycle transition"
        )
    if event_type not in _LIFECYCLE_EVENTS:
        raise PersistenceInputError(f"unknown lifecycle event type: {event_type!r}")


def validate_event_price(event_type: SignalEventType, price: Decimal | None) -> None:
    if event_type in _PRICE_REQUIRED and price is None:
        raise PersistenceInputError(f"{event_type} requires a price")
    if price is None:
        return
    if not isinstance(price, Decimal):
        raise PersistenceInputError(
            f"event price must be a Decimal, got {type(price).__name__}"
        )
    if not price.is_finite() or price <= 0:
        raise PersistenceInputError(f"event price must be finite and > 0, got {price!r}")


def validate_transition(current: SignalStatus, event_type: SignalEventType) -> None:
    """Raise ``InvalidLifecycleTransition`` if ``event_type`` cannot follow
    ``current``. Assumes ``event_type`` is already a valid lifecycle event.
    """
    if is_terminal(current):
        raise InvalidLifecycleTransition(
            f"{current} is terminal; no further events allowed"
        )
    if event_type not in ALLOWED_TRANSITIONS[current]:
        raise InvalidLifecycleTransition(
            f"{event_type} is not allowed from {current}"
        )


def validate_event_time(
    *,
    event_type: SignalEventType,
    occurred_at: datetime,
    generated_at: datetime,
    expires_at: datetime,
    latest_event_at: datetime | None,
) -> None:
    """Temporal-consistency checks only — no market-data inspection."""
    require_utc(occurred_at, "occurred_at")
    if occurred_at < generated_at:
        raise PersistenceInputError("event occurred_at is before the signal's generated_at")
    if latest_event_at is not None and occurred_at < latest_event_at:
        raise PersistenceInputError(
            "event occurred_at moves history backwards (before the latest event)"
        )
    if event_type in _PRICE_REQUIRED and occurred_at > expires_at:
        raise PersistenceInputError(
            f"{event_type} occurred_at is after the signal's expires_at"
        )
    if event_type == SignalEventType.EXPIRED and occurred_at < expires_at:
        raise PersistenceInputError("EXPIRED occurred_at is before the signal's expires_at")
