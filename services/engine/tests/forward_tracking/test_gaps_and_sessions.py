"""A11C gap, session and expiry proofs (A11A §6.4a, §6.5b, §6.5c)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.forward_tracking import (
    AbsenceDisposition,
    ForwardEventType,
    ForwardLifecycleState,
    ForwardTargetState,
    ForwardTrackingError,
    SessionExpectation,
    SessionFamily,
    VerifiedCalendarState,
    classify_absence,
    forward_session_expectation,
    resolve,
)

from . import _a11c as a
from . import _factories as f

CRYPTO = SessionFamily.CRYPTO_24_7
K0 = a.FIRST_ADMISSIBLE
K1 = K0 + a.M5
K2 = K0 + 2 * a.M5
DUE = K0 + timedelta(minutes=6)  # past K0's close, before K1's


def _resolve(bars, *, reference_time, signal=None, family=CRYPTO, covers=None, **over):
    """`covers` is a (window_start, watermark) pair turned into a **durable**
    `ACQUISITION_COVERAGE` event -- the only thing that may certify a gap."""
    signal = signal or f.signal()
    prior = list(over.pop("prior_events", ()))
    if covers is not None:
        prior.append(a.coverage(signal, window_start=covers[0], watermark=covers[1]))
    return resolve(
        signal,
        bars,
        reference_time=reference_time,
        prior_events=prior,
        **over,
    )


def _types(result):
    return [e.event_type for e in result.events]


# -- the three-way absence distinction (P1-7) -----------------------------


def test_a_key_whose_bar_has_not_closed_is_merely_waiting() -> None:
    assert (
        classify_absence(
            family=CRYPTO,
            timeframe="M5",
            market_key=K0,
            reference_time=K0,
            certifies_gap=False,
        )
        is AbsenceDisposition.WAITING_NOT_DUE
    )
    result = _resolve([], reference_time=K0)
    assert result.events == ()
    assert result.snapshot.waiting_for_market_key == K0
    assert result.snapshot.open_gap_at is None


def test_a_due_key_with_no_proven_coverage_is_evidence_unavailable() -> None:
    assert (
        classify_absence(
            family=CRYPTO,
            timeframe="M5",
            market_key=K0,
            reference_time=DUE,
            certifies_gap=False,
        )
        is AbsenceDisposition.EVIDENCE_UNAVAILABLE
    )
    result = _resolve([], reference_time=DUE)
    assert _types(result) == [ForwardEventType.EVIDENCE_UNAVAILABLE]
    assert result.snapshot.open_gap_at == K0
    assert result.snapshot.certified_gap_keys == ()


def test_only_coverage_proven_beyond_the_key_certifies_a_gap() -> None:
    assert (
        classify_absence(
            family=CRYPTO,
            timeframe="M5",
            market_key=K0,
            reference_time=DUE,
            certifies_gap=True,
        )
        is AbsenceDisposition.CERTIFIED_GAP
    )
    result = _resolve([], reference_time=DUE, covers=(K0, K1))
    assert _types(result) == [ForwardEventType.GAP_RECORDED]
    assert result.snapshot.certified_gap_keys == (K0,)


def test_coverage_only_up_to_the_key_does_not_certify_it() -> None:
    """The watermark must reach *beyond* the missing key, not merely to it."""
    assert (
        classify_absence(
            family=CRYPTO,
            timeframe="M5",
            market_key=K0,
            reference_time=DUE,
            certifies_gap=False,
        )
        is AbsenceDisposition.EVIDENCE_UNAVAILABLE
    )


def test_a_provider_failure_can_never_certify_a_gap() -> None:
    """No watermark is the signature of a failed acquisition (P1-12)."""
    result = _resolve([], reference_time=DUE, covers=None)
    assert ForwardEventType.GAP_RECORDED not in _types(result)
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(result)
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.SEALED


# -- blocking and resuming -----------------------------------------------


def test_a_gap_blocks_later_evaluation_but_keeps_the_evidence() -> None:
    result = _resolve([a.tp_all(K1)], reference_time=K1 + a.M5, covers=(K0, K1))
    assert result.snapshot.certified_gap_keys == (K0,)
    assert result.snapshot.open_gap_at == K0
    assert K1 in result.snapshot.ingested_market_keys
    assert K1 not in result.snapshot.evaluated_market_keys
    assert all(
        state is ForwardTargetState.OPEN
        for state in result.snapshot.target_states.values()
    )


def test_filling_the_missing_key_resumes_chronological_evaluation() -> None:
    """The later bar arrives first; K0 then fills and both evaluate in order."""
    result = _resolve(
        [a.tp1(K1), a.quiet(K0)], reference_time=K1 + a.M5, covers=(K0, K1)
    )
    assert result.snapshot.open_gap_at is None
    assert result.snapshot.evaluated_market_keys == (K0, K1)
    assert result.snapshot.target_states["1"] is ForwardTargetState.TP_HIT
    assert result.snapshot.target_resolution_keys["1"] == K1


def test_an_earlier_barrier_still_wins_once_the_gap_fills() -> None:
    """The gap-fill path must not let the later bar decide first touch."""
    result = _resolve(
        [a.tp_all(K1), a.sl(K0)], reference_time=K1 + a.M5, covers=(K0, K1)
    )
    assert result.snapshot.evaluated_market_keys == (K0,)
    assert set(result.snapshot.target_states.values()) == {ForwardTargetState.SL_HIT}
    assert result.snapshot.stop_hit_market_key == K0
    assert ForwardEventType.LATE_EVIDENCE_IGNORED in _types(result)


def test_a_later_candle_cannot_jump_over_an_unresolved_expected_key() -> None:
    result = _resolve([a.sl(K2)], reference_time=K2 + a.M5)
    assert result.snapshot.open_gap_at == K0
    assert result.snapshot.evaluated_market_keys == ()
    assert all(
        state is ForwardTargetState.OPEN
        for state in result.snapshot.target_states.values()
    )


# -- forward-session-policy-v0.1 (§6.4a) ---------------------------------


def test_crypto_is_always_an_expected_bar() -> None:
    saturday = datetime(2026, 10, 24, 3, 0, tzinfo=UTC)  # a Saturday
    assert (
        forward_session_expectation(
            family=CRYPTO, timeframe="M5", market_key=saturday
        )
        is SessionExpectation.EXPECTED_BAR
    )


def test_a_universal_weekend_closure_needs_no_calendar() -> None:
    saturday = datetime(2026, 10, 24, 12, 0, tzinfo=UTC)
    assert (
        forward_session_expectation(
            family=SessionFamily.OTC_WEEKDAY, timeframe="M5", market_key=saturday
        )
        is SessionExpectation.EXPECTED_MARKET_CLOSURE
    )


def test_an_unverifiable_weekday_calendar_fails_closed() -> None:
    weekday = datetime(2026, 10, 22, 12, 0, tzinfo=UTC)  # a Thursday
    assert (
        forward_session_expectation(
            family=SessionFamily.OTC_WEEKDAY, timeframe="M5", market_key=weekday
        )
        is SessionExpectation.UNVERIFIED_SESSION_POLICY
    )


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (VerifiedCalendarState.OPEN, SessionExpectation.EXPECTED_BAR),
        (VerifiedCalendarState.CLOSED, SessionExpectation.EXPECTED_MARKET_CLOSURE),
    ],
)
def test_a_supplied_verified_calendar_decides(state, expected) -> None:
    weekday = datetime(2026, 10, 22, 12, 0, tzinfo=UTC)
    assert (
        forward_session_expectation(
            family=SessionFamily.OTC_WEEKDAY,
            timeframe="M5",
            market_key=weekday,
            verified_calendar_state=state,
        )
        is expected
    )


def test_an_unverified_session_blocks_as_uncertainty_not_as_a_gap() -> None:
    signal = f.cross_signal()
    k = signal.first_admissible_market_key
    result = _resolve(
        [],
        signal=signal,
        family=SessionFamily.OTC_WEEKDAY,
        reference_time=k + timedelta(minutes=6),
        covers=(k, k + a.M5),
    )
    # Coverage *would* have certified a gap; an unverified session must not
    # let it, because the key may not have been a trading bar at all.
    assert _types(result) == [ForwardEventType.SESSION_UNVERIFIED]
    assert result.snapshot.certified_gap_keys == ()
    assert result.snapshot.open_gap_at == k


def test_an_expected_closure_is_stepped_over_without_an_event() -> None:
    """Not evidence and not a gap: the clock simply advances."""
    signal = f.cross_signal()
    k = signal.first_admissible_market_key
    # Mark the first key CLOSED and the next OPEN with a real bar.
    result = _resolve(
        [a.bar(k + a.M5, high="106", close="105")],
        signal=signal,
        family=SessionFamily.OTC_WEEKDAY,
        reference_time=k + 2 * a.M5,
        verified_calendar={
            k: VerifiedCalendarState.CLOSED,
            k + a.M5: VerifiedCalendarState.OPEN,
        },
    )
    assert ForwardEventType.SESSION_UNVERIFIED not in _types(result)
    assert ForwardEventType.GAP_RECORDED not in _types(result)
    assert result.snapshot.evaluated_market_keys == (k + a.M5,)
    assert result.snapshot.target_states["PRIMARY"] is ForwardTargetState.TP_HIT


def test_the_frozen_historical_calendars_are_not_the_forward_authority() -> None:
    """A 2022-2024 calendar cannot classify a 2026 session.

    `historical_session_expectation` would call 2024-12-25 a closure from
    its frozen NYSE list; the forward policy has no such knowledge and says
    so instead of implying it. A10's own answer is left untouched.
    """
    from datetime import date

    from app.historical_evaluation.sessions import (
        HISTORICAL_SESSION_POLICY_VERSION,
        historical_session_expectation,
    )

    assert HISTORICAL_SESSION_POLICY_VERSION == "a10-cross-asset-session-policy-v0.2"
    assert (
        historical_session_expectation(
            family=SessionFamily.CASH_INDEX_EXCHANGE,
            timeframe="D1",
            key=date(2024, 12, 25),
        )
        is SessionExpectation.EXPECTED_MARKET_CLOSURE
    )
    # The forward policy, asked about a 2026 weekday, admits it cannot know.
    assert (
        forward_session_expectation(
            family=SessionFamily.CASH_INDEX_EXCHANGE,
            timeframe="M5",
            market_key=datetime(2026, 12, 25, 15, 0, tzinfo=UTC),
        )
        is SessionExpectation.UNVERIFIED_SESSION_POLICY
    )


def test_a_date_keyed_cross_asset_d1_has_no_forward_session_to_classify() -> None:
    with pytest.raises(ForwardTrackingError, match="not forward-trackable"):
        forward_session_expectation(
            family=SessionFamily.OTC_WEEKDAY,
            timeframe="D1",
            market_key=datetime(2026, 10, 22, tzinfo=UTC),
        )


# -- expiry vs insufficient data (§6.5c) ---------------------------------


def _past_expiry(signal):
    return signal.expires_at + timedelta(minutes=1)


def test_complete_evidence_through_a_grid_aligned_horizon_is_expired() -> None:
    """P1-30: `expires_at` lands exactly on an M5 boundary and every owed
    bar closed, so the horizon is genuinely covered."""
    signal = a.grid_aligned_signal()
    assert signal.expires_at == K0 + 6 * a.M5
    keys = [K0 + i * a.M5 for i in range(6)]
    result = _resolve(
        [a.quiet(key) for key in keys],
        signal=signal,
        reference_time=_past_expiry(signal),
    )
    assert set(result.snapshot.target_states.values()) == {ForwardTargetState.EXPIRED}
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.EXPIRED
    assert ForwardEventType.EXPIRED in _types(result)


def test_an_uncertain_horizon_at_expiry_is_insufficient_data() -> None:
    signal = f.signal()
    result = _resolve([], signal=signal, reference_time=_past_expiry(signal))
    assert set(result.snapshot.target_states.values()) == {
        ForwardTargetState.INSUFFICIENT_DATA
    }
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(result)


def test_a_certified_gap_at_expiry_is_also_insufficient_data() -> None:
    # The coverage window must itself be canonical keys (P1-35), so a
    # grid-aligned plan is used rather than the default 22:06 expiry.
    signal = a.grid_aligned_signal()
    result = _resolve(
        [],
        signal=signal,
        reference_time=_past_expiry(signal),
        covers=(K0, signal.expires_at),
    )
    assert result.snapshot.certified_gap_keys == (K0,)
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA


def test_the_wall_clock_alone_can_never_produce_expired() -> None:
    """Far past expiry with no evidence at all is still not `EXPIRED`."""
    signal = f.signal()
    result = _resolve(
        [], signal=signal, reference_time=signal.expires_at + timedelta(days=30)
    )
    assert result.snapshot.lifecycle_state is not ForwardLifecycleState.EXPIRED
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA


def test_a_partially_resolved_plan_can_reach_insufficient_data(  # P1-4
) -> None:
    """TP1 resolves honestly, then a genuine gap prevents any TP2/TP3 verdict.

    Forcing `EXPIRED` here would assert those levels genuinely failed to
    resolve when the evidence was simply missing. The resolved TP1 is kept.
    """
    signal = f.signal()
    result = _resolve(
        [a.tp1(K0)],
        signal=signal,
        reference_time=_past_expiry(signal),
        covers=None,
    )
    states = result.snapshot.target_states
    assert states["1"] is ForwardTargetState.TP_HIT
    assert states["2"] is ForwardTargetState.INSUFFICIENT_DATA
    assert states["3"] is ForwardTargetState.INSUFFICIENT_DATA
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA


def test_a_resolved_plan_is_untouched_by_expiry() -> None:
    signal = f.signal()
    result = _resolve(
        [a.sl(K0)], signal=signal, reference_time=_past_expiry(signal)
    )
    assert set(result.snapshot.target_states.values()) == {ForwardTargetState.SL_HIT}
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED
    assert ForwardEventType.EXPIRED not in _types(result)
