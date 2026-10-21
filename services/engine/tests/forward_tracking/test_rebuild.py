"""A11C event-only rebuild proofs (A11A §6.5c, §7.2a/b).

Every assertion here runs with no provider, no candle source and no
database: the event stream plus a supplied `reference_time` is all the
rebuild is given. That is what the frozen evidence payload exists for.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.forward_tracking import (
    ForwardEventType,
    ForwardLifecycleState,
    ForwardTargetState,
    SessionFamily,
    rebuild,
    resolve,
)

from . import _a11c as a
from . import _factories as f

CRYPTO = SessionFamily.CRYPTO_24_7
K0 = a.FIRST_ADMISSIBLE
K1 = K0 + a.M5
K2 = K0 + 2 * a.M5
DUE = K0 + timedelta(minutes=6)


def _roundtrip(bars, *, reference_time, signal=None, covers=None, **over):
    signal = signal or f.signal()
    prior = list(over.pop("prior_events", ()))
    if covers is not None:
        prior.append(a.coverage(signal, window_start=covers[0], watermark=covers[1]))
    result = resolve(
        signal,
        bars,
        reference_time=reference_time,
        session_family=CRYPTO,
        prior_events=prior,
        **over,
    )
    # The stream a caller would hold: what was already durable plus the
    # delta this call produced.
    stream = [*prior, *result.events]
    replayed = rebuild(
        signal,
        stream,
        reference_time=reference_time,
        session_family=CRYPTO,
    )
    # At the clock the stream was produced under, a replay must derive
    # nothing new: that is what "the event stream is sufficient" means.
    assert (
        resolve(
            signal,
            (),
            reference_time=reference_time,
            session_family=CRYPTO,
            prior_events=stream,
        ).events
        == ()
    )
    return result, replayed


def _compare(live, replayed) -> None:
    assert replayed.lifecycle_state is live.lifecycle_state
    assert replayed.target_states == live.target_states
    assert replayed.target_resolution_keys == live.target_resolution_keys
    assert replayed.stop_hit_market_key == live.stop_hit_market_key
    assert replayed.last_evaluated_market_key == live.last_evaluated_market_key
    assert replayed.expected_next_market_key == live.expected_next_market_key
    assert replayed.open_gap_at == live.open_gap_at
    assert replayed.evaluated_market_keys == live.evaluated_market_keys
    assert replayed.evidence_unavailable_keys == live.evidence_unavailable_keys
    assert replayed.certified_gap_keys == live.certified_gap_keys
    assert replayed.session_unverified_keys == live.session_unverified_keys


def test_a_resolved_plan_rebuilds_exactly() -> None:
    result, replayed = _roundtrip([a.tp1(K0), a.tp_all(K1)], reference_time=K1 + a.M5)
    _compare(result.snapshot, replayed)
    assert set(replayed.target_states.values()) == {ForwardTargetState.TP_HIT}


def test_first_touch_ordering_survives_replay() -> None:
    """The SL/TP ordering is reproduced from the stream, not re-derived."""
    sealed = f.CLOSE  # admits the 10:05 bar
    signal = f.signal(sealed_at=sealed)
    bars = [a.tp_all(sealed + a.M5), a.sl(sealed)]
    result = resolve(
        signal, bars, reference_time=sealed + 2 * a.M5, session_family=CRYPTO
    )
    replayed = rebuild(
        signal,
        result.events,
        reference_time=sealed + 2 * a.M5,
        session_family=CRYPTO,
    )
    _compare(result.snapshot, replayed)
    assert replayed.stop_hit_market_key == sealed
    assert set(replayed.target_states.values()) == {ForwardTargetState.SL_HIT}


def test_a_partially_resolved_plan_rebuilds_exactly() -> None:
    result, replayed = _roundtrip([a.tp1(K0)], reference_time=K0 + a.M5)
    _compare(result.snapshot, replayed)
    assert replayed.lifecycle_state is ForwardLifecycleState.PARTIALLY_RESOLVED


def test_evidence_unavailable_survives_replay() -> None:
    result, replayed = _roundtrip([], reference_time=DUE)
    _compare(result.snapshot, replayed)
    assert replayed.evidence_unavailable_keys == (K0,)
    assert replayed.open_gap_at == K0


def test_a_certified_gap_and_its_coverage_survive_replay() -> None:
    """The `GAP_RECORDED` is reproduced from the stream alone.

    The `ACQUISITION_COVERAGE` watermark that justified it is a durable fact
    of the same stream, so the relationship is auditable without re-asking
    a provider how far it reached.
    """
    result, replayed = _roundtrip([], reference_time=DUE, covers=(K0, K1))
    _compare(result.snapshot, replayed)
    assert replayed.certified_gap_keys == (K0,)
    assert replayed.evidence_unavailable_keys == ()
    # The ACQUISITION_COVERAGE that justified it is itself in the stream, so
    # the justification is auditable without re-asking a provider.
    assert replayed.coverage_watermarks == (K1,)


def test_session_unverified_survives_replay() -> None:
    signal = f.cross_signal()
    k = signal.first_admissible_market_key
    reference = k + timedelta(minutes=6)
    result = resolve(
        signal,
        [],
        reference_time=reference,
        session_family=SessionFamily.OTC_WEEKDAY,
    )
    replayed = rebuild(
        signal,
        result.events,
        reference_time=reference,
        session_family=SessionFamily.OTC_WEEKDAY,
    )
    assert replayed.session_unverified_keys == (k,)
    assert replayed.open_gap_at == k
    _compare(result.snapshot, replayed)


def test_an_expired_plan_rebuilds_exactly() -> None:
    signal = a.grid_aligned_signal()
    keys = [K0 + i * a.M5 for i in range(6)]
    result, replayed = _roundtrip(
        [a.quiet(key) for key in keys],
        signal=signal,
        reference_time=signal.expires_at + timedelta(minutes=1),
    )
    _compare(result.snapshot, replayed)
    assert replayed.lifecycle_state is ForwardLifecycleState.EXPIRED


def test_an_insufficient_data_plan_rebuilds_exactly() -> None:
    signal = f.signal()
    result, replayed = _roundtrip(
        [a.tp1(K0)],
        signal=signal,
        reference_time=signal.expires_at + timedelta(minutes=1),
    )
    _compare(result.snapshot, replayed)
    assert replayed.target_states["1"] is ForwardTargetState.TP_HIT
    assert replayed.target_states["2"] is ForwardTargetState.INSUFFICIENT_DATA


def test_an_ingested_but_unevaluated_bar_rebuilds_as_such() -> None:
    result, replayed = _roundtrip([a.quiet(K2)], reference_time=K2 + a.M5)
    _compare(result.snapshot, replayed)
    assert K2 in replayed.ingested_market_keys
    assert K2 not in replayed.evaluated_market_keys


# -- WAITING is recomputed, never replayed -------------------------------


def test_waiting_is_never_persisted_as_an_event() -> None:
    result = resolve(
        f.signal(), [], reference_time=K0, session_family=CRYPTO
    )
    assert result.events == ()
    assert result.snapshot.waiting_for_market_key == K0
    assert "WAITING" not in {e.value for e in ForwardEventType}


def test_waiting_is_recomputed_from_the_supplied_reference_time() -> None:
    """One event stream, two clocks, two different answers.

    The same `K1` is "not due" at `K1` and overdue a minute after its close
    -- with no event in between, which is exactly why it is unpersisted.
    """
    signal = f.signal()
    result = resolve(
        signal, [a.quiet(K0)], reference_time=K0 + a.M5, session_family=CRYPTO
    )
    assert result.snapshot.waiting_for_market_key == K1

    early = rebuild(
        signal, result.events, reference_time=K0 + a.M5, session_family=CRYPTO
    )
    assert early.waiting_for_market_key == K1

    later = rebuild(
        signal,
        result.events,
        reference_time=K1 + timedelta(minutes=6),
        session_family=CRYPTO,
    )
    assert later.waiting_for_market_key is None
    assert later.expected_next_market_key == K1


def test_an_expected_closure_is_recomputed_not_replayed() -> None:
    """A closure records no event, so replay re-derives it from the policy."""
    from app.forward_tracking import VerifiedCalendarState

    signal = f.cross_signal()
    k = signal.first_admissible_market_key
    calendar = {k: VerifiedCalendarState.CLOSED, k + a.M5: VerifiedCalendarState.OPEN}
    reference = k + 2 * a.M5
    result = resolve(
        signal,
        [a.bar(k + a.M5, high="106", close="105")],
        reference_time=reference,
        session_family=SessionFamily.OTC_WEEKDAY,
        verified_calendar=calendar,
    )
    replayed = rebuild(
        signal,
        result.events,
        reference_time=reference,
        session_family=SessionFamily.OTC_WEEKDAY,
        verified_calendar=calendar,
    )
    _compare(result.snapshot, replayed)
    assert replayed.target_states["PRIMARY"] is ForwardTargetState.TP_HIT


def test_a_stream_from_another_signal_is_refused() -> None:
    from app.forward_tracking import ForwardTrackingError

    result = resolve(
        f.signal(), [a.tp1(K0)], reference_time=K0 + a.M5, session_family=CRYPTO
    )
    with pytest.raises(ForwardTrackingError, match="another signal"):
        rebuild(
            f.signal(instrument="ETHUSDT"),
            result.events,
            reference_time=K0 + a.M5,
            session_family=CRYPTO,
        )
