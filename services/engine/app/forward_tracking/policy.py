"""`forward-session-policy-v0.1` and the forward bar clock (A11A §6.4a).

**A11 does not reuse `historical_session_expectation()` as the forward
authority.** That function is backed by `_NYSE_HOLIDAYS_2022_2024` and
`NYSE_EARLY_CLOSES_2022_2024`, literal calendars whose own comment says they
are frozen to the A10 evaluation window. A 2022-2024 calendar cannot define
a 2026 forward session: using it forward would either mis-classify or imply
calendar knowledge A11 does not have. `a10-cross-asset-session-policy-v0.2`
is **not** bumped and A10's wrapper is untouched.

What is reused is the provider-neutral classifier in `app.market_sessions`,
extracted under OQ-2 as a pure move. It knows only universal weekend
closures and whatever verified calendar is supplied, which is exactly the
forward policy's own rule set.

Pure metadata. No provider request, no network, no candle values.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType

from app.market_data.symbols import SUPPORTED_SYMBOLS
from app.market_sessions import (
    SessionExpectation,
    SessionFamily,
    VerifiedCalendarState,
    classify_session_time,
)

from .domain import (
    CROSS_ASSET_INSTRUMENT_FAMILIES,
    CRYPTO_ASSET_FAMILY,
    FORWARD_SESSION_POLICY_VERSION,
    ForwardSurface,
    ForwardTrackingError,
)
from .identity import timeframe_seconds

__all__ = [
    "FORWARD_SESSION_POLICY_VERSION",
    "AbsenceDisposition",
    "SessionExpectation",
    "SessionFamily",
    "VerifiedCalendarState",
    "expected_close_time",
    "forward_session_expectation",
    "on_canonical_grid",
    "session_family_for_signal",
    "next_market_key",
]

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class AbsenceDisposition(StrEnum):
    """Why a canonical market key has no evidence (A11A §6.5b, P1-7).

    Three states, not two. Classifying every absence as a gap would let an
    operational problem masquerade as market evidence -- a provider outage
    becoming a certified gap, and from there a loss.

    `WAITING_NOT_DUE` is **ephemeral and never persisted**: it is recomputed
    from the supplied `reference_time`, because the same key is "not due"
    today and overdue tomorrow with no event in between. That is why no
    `WAITING` event type exists in the frozen vocabulary.
    """

    WAITING_NOT_DUE = "WAITING_NOT_DUE"
    EXPECTED_MARKET_CLOSURE = "EXPECTED_MARKET_CLOSURE"
    SESSION_UNVERIFIED = "SESSION_UNVERIFIED"
    EVIDENCE_UNAVAILABLE = "EVIDENCE_UNAVAILABLE"
    CERTIFIED_GAP = "CERTIFIED_GAP"


def _require_utc(value: datetime, field: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ForwardTrackingError(f"{field} must be timezone-aware")
    if value.utcoffset() != UTC.utcoffset(value):
        raise ForwardTrackingError(f"{field} must be UTC")


def expected_close_time(market_key: datetime, timeframe: str) -> datetime:
    """When the bar opening at `market_key` closes.

    The duration comes from the canonical timeframe (P1-20); there is no
    caller-supplied second.
    """
    _require_utc(market_key, "market_key")
    return market_key + timedelta(seconds=timeframe_seconds(timeframe))


def next_market_key(market_key: datetime, timeframe: str) -> datetime:
    """The next canonical bar-open key on the exact UTC bar clock."""
    return expected_close_time(market_key, timeframe)


def forward_session_expectation(
    *,
    family: SessionFamily,
    timeframe: str,
    market_key: datetime,
    verified_calendar_state: VerifiedCalendarState | None = None,
) -> SessionExpectation:
    """`forward-session-policy-v0.1`: what an absent forward key means.

    * crypto is 24/7, so every key is an `EXPECTED_BAR`;
    * a universal weekend closure may be asserted without a calendar;
    * anything else -- weekday holidays, rollover windows,
      provider-session semantics -- requires an explicitly supplied
      `VerifiedCalendarState` and is otherwise `UNVERIFIED_SESSION_POLICY`.

    **Regularity never establishes a closure**, and `UNVERIFIED_SESSION_POLICY`
    is never silently read as either a closure or a gap: it fails closed and
    blocks progression (§6.5), and may contribute to `INSUFFICIENT_DATA` at
    expiry.

    A11 tracks intraday bars only, so a `date`-keyed `D1` session key cannot
    arrive here -- the trackable-surface matrix already refuses date-keyed
    cells.
    """
    _require_utc(market_key, "market_key")
    if family is SessionFamily.CRYPTO_24_7:
        # P1-25: crypto is trackable on **every** accepted timeframe
        # including D1, and its D1 key is a real aware-UTC bar open on the
        # exact 86400s clock -- Binance publishes a daily candle, not a
        # session date. The generic classifier keys D1 by `date`, which is
        # right for cross-asset (P1-2: no midnight may be invented for a
        # date-keyed surface) and wrong here, so crypto is classified
        # against its own grid instead of being routed through the
        # date-keyed validation. The cross-asset rule is untouched.
        if verified_calendar_state is not None:
            raise ForwardTrackingError(
                "crypto 24/7 classification does not accept a calendar override"
            )
        interval = timeframe_seconds(timeframe)
        if (market_key - _EPOCH).total_seconds() % interval:
            raise ForwardTrackingError(
                f"{market_key.isoformat()} is off the {timeframe} UTC grid"
            )
        return SessionExpectation.EXPECTED_BAR
    if timeframe == "D1":
        # Cross-asset D1 is date-keyed and not forward-trackable (§1.4); it
        # has no intraday key to classify, and inventing midnight here is
        # exactly what the contract forbids.
        raise ForwardTrackingError(
            "cross-asset D1 is date-keyed and not forward-trackable"
        )
    return classify_session_time(
        family=family,
        timeframe=timeframe,
        key=market_key,
        verified_calendar_state=verified_calendar_state,
    )


def on_canonical_grid(instant: datetime, timeframe: str) -> bool:
    """Whether `instant` is an exact canonical bar-open key (P1-29/P1-30)."""
    _require_utc(instant, "instant")
    return not (instant - _EPOCH).total_seconds() % timeframe_seconds(timeframe)


def classify_absence(
    *,
    family: SessionFamily,
    timeframe: str,
    market_key: datetime,
    reference_time: datetime,
    certifies_gap: bool,
    verified_calendar_state: VerifiedCalendarState | None = None,
) -> AbsenceDisposition:
    """The frozen three-way distinction for one missing market key.

    Order matters. "Not due yet" is checked first, because a key whose bar
    has not closed is not missing at all. Only once a key is genuinely
    overdue does the session policy get a say, and only once the policy says
    a bar was expected does coverage decide between *proven skipped* and
    *not proven at all*.

    A key is a `CERTIFIED_GAP` only when `certifies_gap` is true, which the
    resolver computes from **durable `ACQUISITION_COVERAGE` events** and
    never from a bare in-memory instant (P1-26). Absence of that proof is
    `EVIDENCE_UNAVAILABLE`, which blocks as uncertainty rather than
    certifying anything. A provider outage therefore can never become a
    market gap.
    """
    _require_utc(reference_time, "reference_time")
    if expected_close_time(market_key, timeframe) > reference_time:
        return AbsenceDisposition.WAITING_NOT_DUE
    expectation = forward_session_expectation(
        family=family,
        timeframe=timeframe,
        market_key=market_key,
        verified_calendar_state=verified_calendar_state,
    )
    if expectation is SessionExpectation.EXPECTED_MARKET_CLOSURE:
        return AbsenceDisposition.EXPECTED_MARKET_CLOSURE
    if expectation is SessionExpectation.UNVERIFIED_SESSION_POLICY:
        return AbsenceDisposition.SESSION_UNVERIFIED
    if certifies_gap:
        return AbsenceDisposition.CERTIFIED_GAP
    return AbsenceDisposition.EVIDENCE_UNAVAILABLE


#: The session family each tracked surface genuinely belongs to (P1-31).
#:
#: Derived from the **sealed signal**, never chosen by a caller. A crypto M5
#: plan handed `OTC_WEEKDAY` would classify a missing Saturday bar as an
#: expected market closure even though crypto is 24/7, which silently alters
#: expected-next progression, gaps, session uncertainty, expiry completeness
#: and the final lifecycle verdict -- and would let one signal and one event
#: stream rebuild to different answers depending on the caller. Forward
#: policy has to be deterministic, so the mapping is frozen here.
#:
#: Provider-neutral: a family is a market-structure fact about the surface,
#: not a provider's opinion. A `VerifiedCalendarState` remains an explicit
#: policy input where a weekday answer is genuinely needed.
_SESSION_FAMILY_BY_FAMILY: Mapping[str, SessionFamily] = MappingProxyType(
    {
        "FOREX": SessionFamily.OTC_WEEKDAY,
        "METAL": SessionFamily.OTC_WEEKDAY,
        "ENERGY": SessionFamily.OTC_WEEKDAY,
        "INDEX": SessionFamily.CASH_INDEX_EXCHANGE,
    }
)


def session_family_for_signal(signal) -> SessionFamily:
    """The one session family this sealed plan can honestly be classified in.

    `signal` is a `ForwardSignal`; it is not annotated to avoid importing
    `models`, which imports this module.
    """
    if signal.surface is ForwardSurface.CRYPTO_V3:
        if signal.asset_family != CRYPTO_ASSET_FAMILY:
            raise ForwardTrackingError(
                f"a {ForwardSurface.CRYPTO_V3.value} signal cannot carry "
                f"asset_family {signal.asset_family!r}"
            )
        # Defence in depth: the seal already refuses an off-universe
        # instrument, and a malformed object reaching policy must not
        # obtain 24/7 semantics either.
        if signal.instrument not in SUPPORTED_SYMBOLS:
            raise ForwardTrackingError(
                f"{signal.instrument!r} is not an accepted crypto symbol: "
                f"{sorted(SUPPORTED_SYMBOLS)}"
            )
        return SessionFamily.CRYPTO_24_7
    # P1-38: `asset_family` is not taken on trust here either -- the
    # instrument has to belong to it, or the derived family is wrong.
    actual = CROSS_ASSET_INSTRUMENT_FAMILIES.get(signal.instrument)
    if actual is None:
        raise ForwardTrackingError(
            f"{signal.instrument!r} is not a canonical cross-asset instrument"
        )
    if actual != signal.asset_family:
        raise ForwardTrackingError(
            f"{signal.instrument} is a {actual} instrument, not "
            f"{signal.asset_family}"
        )
    try:
        return _SESSION_FAMILY_BY_FAMILY[actual]
    except KeyError:
        raise ForwardTrackingError(
            f"no frozen session family for {signal.surface.value} / {actual!r}"
        ) from None
