"""Provider-neutral market-session primitives, shared by A10 and A11.

Extracted from `historical_evaluation/sessions.py` under A11A OQ-2, which
authorises "a narrow provider-neutral extraction of generic primitives" and
requires it to be **a pure move with no semantic change**. The generic
vocabularies and `classify_session_time()` moved here verbatim; the
historical module keeps its own accepted wrapper, its frozen 2022-2024
calendars and `a10-cross-asset-session-policy-v0.2` unchanged and re-exports
these names, so every A10 import path and behaviour is preserved.

The extraction exists because A11's forward policy needs exactly these
primitives and forward production code must not import
`app.historical_evaluation`. Re-declaring the classifier inside
`forward_tracking` would leave two copies of subtle logic -- including the
UTC bar-grid check -- free to drift; one provider-neutral module cannot.

This module consumes **metadata only**: family, timeframe, session key and,
where needed, an answer from a verified calendar. It never sees prices,
candles, strategy state or outcomes, so it cannot introduce lookahead.
Unknown rollover/holiday semantics stay unknown.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from enum import StrEnum

from app.trading_modes.domain import TIMEFRAME_SECONDS_V2, validate_timeframe_v2

__all__ = [
    "SessionFamily",
    "SessionExpectation",
    "VerifiedCalendarState",
    "classify_session_time",
]

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class SessionFamily(StrEnum):
    CRYPTO_24_7 = "CRYPTO_24_7"
    OTC_WEEKDAY = "OTC_WEEKDAY"
    CASH_INDEX_EXCHANGE = "CASH_INDEX_EXCHANGE"


class SessionExpectation(StrEnum):
    """Meaning of an absent canonical session key.

    ``EXPECTED_BAR`` means the absence is a candidate data gap.  Unknown is
    fail-closed: it is never treated as either a valid closure or a gap.
    """

    EXPECTED_BAR = "EXPECTED_BAR"
    EXPECTED_MARKET_CLOSURE = "EXPECTED_MARKET_CLOSURE"
    UNVERIFIED_SESSION_POLICY = "UNVERIFIED_SESSION_POLICY"


class VerifiedCalendarState(StrEnum):
    """Answer supplied by an accepted rollover/exchange calendar."""

    OPEN = "OPEN"
    CLOSED = "CLOSED"


def weekday_of(key: date | datetime) -> int:
    return key.weekday()


def validate_session_key(timeframe: str, key: date | datetime) -> None:
    if timeframe == "D1":
        if isinstance(key, datetime) or not isinstance(key, date):
            raise TypeError("D1 session keys must be dates, not invented datetimes")
        return
    if not isinstance(key, datetime):
        raise TypeError("intraday session keys must be timezone-aware UTC datetimes")
    if key.tzinfo is None or key.utcoffset() != timedelta(0):
        raise ValueError("intraday session keys must be timezone-aware UTC datetimes")


def classify_session_time(
    *,
    family: SessionFamily,
    timeframe: str,
    key: date | datetime,
    verified_calendar_state: VerifiedCalendarState | None = None,
) -> SessionExpectation:
    """Classify one canonical bar/session key without reading market values.

    Non-crypto weekday/holiday answers require an accepted calendar. The only
    calendar-free closures asserted here are universal weekend closures:
    Saturday for OTC markets (Sunday reopening time is unverified), and
    Saturday/Sunday for cash indices.
    """

    canonical_timeframe = validate_timeframe_v2(timeframe)
    validate_session_key(canonical_timeframe, key)
    if verified_calendar_state is not None and not isinstance(
        verified_calendar_state, VerifiedCalendarState
    ):
        raise TypeError("verified_calendar_state must be a VerifiedCalendarState")

    if family is SessionFamily.CRYPTO_24_7:
        if verified_calendar_state is not None:
            raise ValueError(
                "crypto 24/7 classification does not accept a calendar override"
            )
        if canonical_timeframe != "D1":
            assert isinstance(key, datetime)
            interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[canonical_timeframe])
            if (key - EPOCH) % interval:
                raise ValueError(
                    f"{key.isoformat()} is off the {canonical_timeframe} UTC grid"
                )
        return SessionExpectation.EXPECTED_BAR

    weekday = weekday_of(key)
    if family is SessionFamily.OTC_WEEKDAY and weekday == 5:
        return SessionExpectation.EXPECTED_MARKET_CLOSURE
    if family is SessionFamily.CASH_INDEX_EXCHANGE and weekday >= 5:
        return SessionExpectation.EXPECTED_MARKET_CLOSURE

    if verified_calendar_state is None:
        return SessionExpectation.UNVERIFIED_SESSION_POLICY
    if verified_calendar_state is VerifiedCalendarState.OPEN:
        return SessionExpectation.EXPECTED_BAR
    return SessionExpectation.EXPECTED_MARKET_CLOSURE
