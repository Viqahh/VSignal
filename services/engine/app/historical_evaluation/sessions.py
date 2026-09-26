"""Pure market-session classification for proposed A10 multi-market data.

The classifier consumes metadata only: market family, timeframe, session key,
and (where needed) an answer from a future verified calendar.  It never sees
prices, candles, strategy state, or outcomes, so it cannot introduce
lookahead.  Unknown rollover/holiday semantics stay unknown.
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
    """Answer supplied by a future accepted rollover/exchange calendar."""

    OPEN = "OPEN"
    CLOSED = "CLOSED"


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _weekday(key: date | datetime) -> int:
    return key.weekday()


def _validate_key(timeframe: str, key: date | datetime) -> None:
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

    Non-crypto weekday/holiday answers require a future accepted calendar.
    The only calendar-free closures asserted here are universal weekend
    closures: Saturday for OTC markets (Sunday reopening time is unverified),
    and Saturday/Sunday for cash indices.
    """

    canonical_timeframe = validate_timeframe_v2(timeframe)
    _validate_key(canonical_timeframe, key)
    if verified_calendar_state is not None and not isinstance(
        verified_calendar_state, VerifiedCalendarState
    ):
        raise TypeError("verified_calendar_state must be a VerifiedCalendarState")

    if family is SessionFamily.CRYPTO_24_7:
        if verified_calendar_state is not None:
            raise ValueError("crypto 24/7 classification does not accept a calendar override")
        if canonical_timeframe != "D1":
            assert isinstance(key, datetime)
            interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[canonical_timeframe])
            if (key - _EPOCH) % interval:
                raise ValueError(f"{key.isoformat()} is off the {canonical_timeframe} UTC grid")
        return SessionExpectation.EXPECTED_BAR

    weekday = _weekday(key)
    if family is SessionFamily.OTC_WEEKDAY and weekday == 5:
        return SessionExpectation.EXPECTED_MARKET_CLOSURE
    if family is SessionFamily.CASH_INDEX_EXCHANGE and weekday >= 5:
        return SessionExpectation.EXPECTED_MARKET_CLOSURE

    if verified_calendar_state is None:
        return SessionExpectation.UNVERIFIED_SESSION_POLICY
    if verified_calendar_state is VerifiedCalendarState.OPEN:
        return SessionExpectation.EXPECTED_BAR
    return SessionExpectation.EXPECTED_MARKET_CLOSURE
