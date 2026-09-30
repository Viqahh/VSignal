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
    "HISTORICAL_SESSION_POLICY_VERSION",
    "NYSE_EARLY_CLOSES_2022_2024",
    "SessionFamily",
    "SessionExpectation",
    "VerifiedCalendarState",
    "classify_session_time",
    "historical_session_expectation",
]

HISTORICAL_SESSION_POLICY_VERSION = "a10-cross-asset-session-policy-v0.2"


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

# Official ICE/NYSE yearly trading calendars, frozen to the A10 evaluation
# window. An early close remains an OPEN D1 session because an EOD bar exists.
_NYSE_HOLIDAYS_2022_2024 = frozenset(
    date.fromisoformat(value)
    for value in (
        "2022-01-17", "2022-02-21", "2022-04-15", "2022-05-30",
        "2022-06-20", "2022-07-04", "2022-09-05", "2022-11-24",
        "2022-12-26", "2023-01-02", "2023-01-16", "2023-02-20",
        "2023-04-07", "2023-05-29", "2023-06-19", "2023-07-04",
        "2023-09-04", "2023-11-23", "2023-12-25", "2024-01-01",
        "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27",
        "2024-06-19", "2024-07-04", "2024-09-02", "2024-11-28",
        "2024-12-25",
    )
)
NYSE_EARLY_CLOSES_2022_2024 = frozenset(
    date.fromisoformat(value)
    for value in (
        "2022-11-25", "2023-07-03", "2023-11-24",
        "2024-07-03", "2024-11-29", "2024-12-24",
    )
)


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


def historical_session_expectation(
    *, family: SessionFamily, timeframe: str, key: date | datetime
) -> SessionExpectation:
    """Resolved v0.1 policy for the exact A10B3C included markets.

    OTC intraday asserts only Saturday as a universal weekly closure. The
    uncertain Sunday rollover and all weekday provider closures are treated
    conservatively as expected keys, so absence becomes explicit gap evidence.
    Generic OTC D1 uses weekday dates. Provider-specific D1 calendars are
    resolved by their dataset contract. Cash indices are D1-only and use the
    frozen NYSE 2022–2024 holiday calendar.
    """
    canonical = validate_timeframe_v2(timeframe)
    _validate_key(canonical, key)
    if family is SessionFamily.OTC_WEEKDAY:
        if canonical == "D1":
            return (
                SessionExpectation.EXPECTED_MARKET_CLOSURE
                if _weekday(key) >= 5
                else SessionExpectation.EXPECTED_BAR
            )
        return (
            SessionExpectation.EXPECTED_MARKET_CLOSURE
            if _weekday(key) == 5
            else SessionExpectation.EXPECTED_BAR
        )
    if family is SessionFamily.CASH_INDEX_EXCHANGE:
        if canonical != "D1":
            return SessionExpectation.UNVERIFIED_SESSION_POLICY
        assert isinstance(key, date) and not isinstance(key, datetime)
        return (
            SessionExpectation.EXPECTED_MARKET_CLOSURE
            if key.weekday() >= 5 or key in _NYSE_HOLIDAYS_2022_2024
            else SessionExpectation.EXPECTED_BAR
        )
    return classify_session_time(family=family, timeframe=canonical, key=key)
