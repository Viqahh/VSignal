"""Historical market-session classification for A10 multi-market data.

The generic provider-neutral primitives -- `SessionFamily`,
`SessionExpectation`, `VerifiedCalendarState` and `classify_session_time()`
-- now live in `app.market_sessions` and are re-exported here unchanged
(A11A OQ-2: a pure move, no semantic change). **This module keeps its own
accepted wrapper, its frozen calendars and
`a10-cross-asset-session-policy-v0.2` exactly as accepted**, and every A10
import path still resolves here.

The classifier consumes metadata only: market family, timeframe, session key,
and (where needed) an answer from a verified calendar.  It never sees prices,
candles, strategy state, or outcomes, so it cannot introduce lookahead.
Unknown rollover/holiday semantics stay unknown.
"""

from __future__ import annotations

from datetime import date, datetime

from app.market_sessions import (
    SessionExpectation,
    SessionFamily,
    VerifiedCalendarState,
    classify_session_time,
)
from app.market_sessions import (
    validate_session_key as _validate_key,
)
from app.market_sessions import (
    weekday_of as _weekday,
)
from app.trading_modes.domain import validate_timeframe_v2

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
