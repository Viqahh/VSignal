"""A11C final hardening regressions (P1-31..P1-35 + conflict digest)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.forward_tracking import (
    ForwardEventType,
    ForwardEvidenceBar,
    ForwardLifecycleState,
    ForwardOutcomeEvent,
    ForwardTargetState,
    ForwardTrackingError,
    SessionExpectation,
    SessionFamily,
    forward_session_expectation,
    rebuild,
    resolve,
    session_family_for_signal,
)

from . import _a11c as a
from . import _factories as f

K0 = a.FIRST_ADMISSIBLE
K1 = K0 + a.M5
K2 = K0 + 2 * a.M5
DUE = K0 + timedelta(minutes=6)


def _types(result):
    return [e.event_type for e in result.events]


# =====================================================================
# P1-31 -- the session family is bound to the sealed signal
# =====================================================================


def test_the_family_is_derived_from_the_sealed_signal() -> None:
    assert session_family_for_signal(f.signal()) is SessionFamily.CRYPTO_24_7
    for family, instrument in (
        ("FOREX", "EURUSD"),
        ("METAL", "XAUUSD"),
        ("ENERGY", "WTIUSD"),
    ):
        signal = f.cross_signal(asset_family=family, instrument=instrument)
        assert session_family_for_signal(signal) is SessionFamily.OTC_WEEKDAY
    index = f.cross_signal(asset_family="INDEX", instrument="SPX")
    assert session_family_for_signal(index) is SessionFamily.CASH_INDEX_EXCHANGE


def test_a_caller_can_no_longer_choose_the_family() -> None:
    """It was an argument to both entry points; passing one now fails."""
    signal = f.signal()
    with pytest.raises(TypeError):
        resolve(  # type: ignore[call-arg]
            signal,
            (),
            reference_time=K0,
            session_family=SessionFamily.OTC_WEEKDAY,
        )
    with pytest.raises(TypeError):
        rebuild(  # type: ignore[call-arg]
            signal,
            (),
            reference_time=K0,
            session_family=SessionFamily.OTC_WEEKDAY,
        )


def test_a_crypto_saturday_bar_is_still_expected() -> None:
    """The exact P1-31 hazard: `OTC_WEEKDAY` would call Saturday a closure.

    A crypto plan over a Saturday key must report uncertainty for a missing
    bar, never step over it as an expected market closure, because crypto
    trades 24/7 and a missing bar there is a real absence.
    """
    saturday_open = datetime(2026, 10, 24, 11, 55, tzinfo=UTC)
    close = saturday_open + a.M5
    signal = f.signal(
        analysis_bar_open_time=saturday_open,
        analysis_bar_close_time=close,
        sealed_at=close,
        expires_at=close + timedelta(hours=12),
    )
    assert session_family_for_signal(signal) is SessionFamily.CRYPTO_24_7
    key = signal.first_admissible_market_key
    assert key.weekday() == 5
    assert (
        forward_session_expectation(
            family=SessionFamily.CRYPTO_24_7, timeframe="M5", market_key=key
        )
        is SessionExpectation.EXPECTED_BAR
    )
    result = resolve(
        signal, (), reference_time=key + timedelta(minutes=6)
    )
    # Uncertainty, not a silent step-over.
    assert _types(result) == [ForwardEventType.EVIDENCE_UNAVAILABLE]
    assert result.snapshot.open_gap_at == key


def test_one_signal_and_one_stream_give_exactly_one_answer() -> None:
    """Determinism: there is no input left through which to vary it."""
    signal = f.signal()
    stream = resolve(signal, [a.tp1(K0)], reference_time=K0 + a.M5).events
    first = rebuild(signal, stream, reference_time=K0 + a.M5)
    for _ in range(3):
        assert rebuild(signal, stream, reference_time=K0 + a.M5) == first


def test_a_cross_index_plan_uses_the_exchange_family() -> None:
    signal = f.cross_signal(asset_family="INDEX", instrument="SPX")
    key = signal.first_admissible_market_key  # a Wednesday
    # A cash index needs a verified calendar on a weekday; without one the
    # policy fails closed rather than guessing.
    result = resolve(signal, (), reference_time=key + timedelta(minutes=6))
    assert _types(result) == [ForwardEventType.SESSION_UNVERIFIED]


# =====================================================================
# P1-32 -- the upper causal boundary
# =====================================================================


def _scalping_h4(**over):
    open_time = datetime(2026, 10, 21, 4, 0, tzinfo=UTC)
    close = open_time + timedelta(hours=4)
    base = dict(
        timeframe="H4",
        trading_style="SCALPING",
        analysis_bar_open_time=open_time,
        analysis_bar_close_time=close,
        sealed_at=close,
        expires_at=close + timedelta(hours=3),
    )
    return f.signal(**{**base, **over})


def _h4_bar(market_key, *, high, low):
    return ForwardEvidenceBar(
        market_key=market_key,
        close_time=market_key + timedelta(hours=4),
        open=Decimal("100"),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal("100"),
        provider="BINANCE",
        data_semantics="OHLC",
        provider_as_of=market_key + timedelta(hours=4),
    )


@pytest.mark.parametrize(
    ("high", "low", "forbidden"),
    [
        pytest.param("120", "99", ForwardTargetState.TP_HIT, id="tp-only"),
        pytest.param("101", "90", ForwardTargetState.SL_HIT, id="sl-only"),
        pytest.param("120", "90", ForwardTargetState.AMBIGUOUS, id="both"),
    ],
)
def test_a_bar_closing_after_expiry_cannot_resolve_anything(
    high, low, forbidden
) -> None:
    """A touch inside hour four cannot be dated relative to a +3h expiry.

    v0.1 forbids slicing, finer timeframes and tick reconstruction, so the
    whole bar is unusable for a verdict -- it is ingested and audited only.
    """
    signal = _scalping_h4()
    key = signal.first_admissible_market_key
    result = resolve(
        signal,
        [_h4_bar(key, high=high, low=low)],
        reference_time=signal.expires_at + timedelta(hours=2),
    )
    assert forbidden not in result.snapshot.target_states.values()
    assert result.snapshot.evaluated_market_keys == ()
    assert key in result.snapshot.ingested_market_keys
    assert ForwardEventType.EVIDENCE_EVALUATED not in _types(result)
    assert ForwardEventType.TARGET_RESOLVED in _types(result)  # expiry only
    assert ForwardEventType.STOP_HIT not in _types(result)
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA
    assert set(result.snapshot.target_states.values()) == {
        ForwardTargetState.INSUFFICIENT_DATA
    }


def test_a_bar_whose_close_equals_expiry_is_eligible() -> None:
    """The boundary is inclusive on the close side: that bar is covered."""
    signal = a.grid_aligned_signal()
    last = signal.expires_at - a.M5
    keys = [K0 + i * a.M5 for i in range(6)]
    assert last == keys[-1]
    result = resolve(
        signal,
        [a.tp1(k) if k == last else a.quiet(k) for k in keys],
        reference_time=signal.expires_at + timedelta(minutes=1),
    )
    assert last in result.snapshot.evaluated_market_keys
    assert result.snapshot.target_states["1"] is ForwardTargetState.TP_HIT
    assert result.snapshot.target_resolution_keys["1"] == last


def test_a_bar_opening_exactly_at_expiry_is_never_evaluated() -> None:
    signal = a.grid_aligned_signal()
    keys = [K0 + i * a.M5 for i in range(6)]
    at_expiry = signal.expires_at
    result = resolve(
        signal,
        [*[a.quiet(k) for k in keys], a.tp_all(at_expiry)],
        reference_time=at_expiry + 2 * a.M5,
    )
    assert at_expiry not in result.snapshot.evaluated_market_keys
    assert ForwardTargetState.TP_HIT not in result.snapshot.target_states.values()
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.EXPIRED


# =====================================================================
# P1-33 -- rebuild replays; only resolve advances
# =====================================================================


def _waiting_stream():
    """A stream that ends with `K1` merely not due."""
    signal = f.signal()
    first = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    assert first.snapshot.waiting_for_market_key == K1
    assert ForwardEventType.EVIDENCE_UNAVAILABLE not in _types(first)
    return signal, list(first.events)


def test_a_rebuild_under_a_later_clock_invents_no_durable_state() -> None:
    """The exact P1-33 case.

    `rebuild()` used to be `resolve()` with the delta thrown away, so a
    later clock silently produced `EVIDENCE_UNAVAILABLE` and reported
    uncertainty that no event backed.
    """
    signal, stream = _waiting_stream()
    later = K1 + timedelta(minutes=6)  # K1 is now overdue
    replayed = rebuild(signal, stream, reference_time=later)
    assert replayed.evidence_unavailable_keys == ()
    assert replayed.certified_gap_keys == ()
    assert replayed.session_unverified_keys == ()
    assert replayed.open_gap_at is None
    assert replayed.lifecycle_state is ForwardLifecycleState.ACTIVE
    assert all(
        state is ForwardTargetState.OPEN
        for state in replayed.target_states.values()
    )


def test_the_continuation_returns_the_exact_missing_delta() -> None:
    signal, stream = _waiting_stream()
    later = K1 + timedelta(minutes=6)
    delta = resolve(signal, (), reference_time=later, prior_events=stream)
    assert _types(delta) == [ForwardEventType.EVIDENCE_UNAVAILABLE]
    assert delta.snapshot.open_gap_at == K1

    # Once persisted, the rebuild reproduces it -- and only then.
    persisted = [*stream, *delta.events]
    replayed = rebuild(signal, persisted, reference_time=later)
    assert replayed.evidence_unavailable_keys == (K1,)
    assert replayed.open_gap_at == K1
    assert replayed == delta.snapshot


def test_a_rebuild_at_the_original_clock_matches_the_live_snapshot() -> None:
    signal, stream = _waiting_stream()
    replayed = rebuild(signal, stream, reference_time=K0 + a.M5)
    assert replayed.waiting_for_market_key == K1
    assert replayed.lifecycle_state is ForwardLifecycleState.ACTIVE


def test_a_rebuild_never_invents_an_expiry() -> None:
    """Same separation at the terminal boundary."""
    signal = a.grid_aligned_signal()
    keys = [K0 + i * a.M5 for i in range(6)]
    # A clock just before expiry: the last owed bar has not closed, so no
    # expiry event exists yet.
    before = signal.expires_at - timedelta(seconds=1)
    live = resolve(signal, [a.quiet(k) for k in keys], reference_time=before)
    assert ForwardEventType.EXPIRED not in _types(live)
    stream = list(live.events)

    past = signal.expires_at + timedelta(minutes=1)
    replayed = rebuild(signal, stream, reference_time=past)
    assert replayed.lifecycle_state is not ForwardLifecycleState.EXPIRED
    assert all(
        state is ForwardTargetState.OPEN
        for state in replayed.target_states.values()
    )

    # The continuation supplies the final bar and returns the real delta.
    delta = resolve(
        signal, [a.quiet(keys[-1])], reference_time=past, prior_events=stream
    )
    assert ForwardEventType.EXPIRED in _types(delta)
    assert (
        rebuild(
            signal, [*stream, *delta.events], reference_time=past
        ).lifecycle_state
        is ForwardLifecycleState.EXPIRED
    )


def test_a_stream_missing_its_own_target_resolution_fails_closed() -> None:
    """A pruned stream is internally contradictory, not merely incomplete.

    The evidence implies a resolution and the lifecycle rows assert one, so
    dropping `TARGET_RESOLVED` leaves a stream that cannot be reproduced
    either way. Silently returning `OPEN` would discard rows the stream
    calls authoritative.
    """
    signal = f.signal()
    live = resolve(signal, [a.tp1(K0)], reference_time=K0 + a.M5)
    pruned = [
        e for e in live.events if e.event_type is not ForwardEventType.TARGET_RESOLVED
    ]
    with pytest.raises(ForwardTrackingError, match="does not produce"):
        rebuild(signal, pruned, reference_time=K0 + a.M5)


# =====================================================================
# P1-34 -- restored evidence crosses the same trust boundary
# =====================================================================


def _ingested_event(signal, bar, *, sequence=1, idempotency="a" * 64):
    return ForwardOutcomeEvent(
        id=__import__("uuid").uuid4(),
        forward_signal_id=signal.forward_signal_id,
        sequence=sequence,
        event_type=ForwardEventType.EVIDENCE_INGESTED,
        evidence_market_key=bar.market_key,
        evidence_close_time=bar.close_time,
        evidence_open=bar.open,
        evidence_high=bar.high,
        evidence_low=bar.low,
        evidence_close=bar.close,
        canonical_evidence_digest=bar.canonical_digest,
        provider=bar.provider,
        data_semantics=bar.data_semantics,
        provider_as_of=bar.provider_as_of,
        idempotency_key=idempotency,
    )


def test_a_persisted_bar_of_the_wrong_duration_is_rejected() -> None:
    """An M5 signal must not evaluate a stored one-minute bar."""
    signal = f.signal()
    minute = ForwardEvidenceBar(
        market_key=K0,
        close_time=K0 + timedelta(minutes=1),
        open=Decimal("100"),
        high=Decimal("106"),
        low=Decimal("99"),
        close=Decimal("105"),
        provider="BINANCE",
        data_semantics="OHLC",
        provider_as_of=K0 + timedelta(minutes=1),
    )
    stream = [_ingested_event(signal, minute)]
    with pytest.raises(ForwardTrackingError, match="must close at"):
        rebuild(signal, stream, reference_time=K0 + a.M5)
    with pytest.raises(ForwardTrackingError, match="must close at"):
        resolve(signal, (), reference_time=K0 + a.M5, prior_events=stream)


def test_a_persisted_off_grid_key_is_rejected() -> None:
    signal = f.signal()
    off = K0 + timedelta(minutes=2)
    stream = [_ingested_event(signal, a.bar(off))]
    with pytest.raises(ForwardTrackingError, match="off the M5 UTC grid"):
        rebuild(signal, stream, reference_time=off + a.M5)


def test_a_forged_persisted_digest_is_rejected() -> None:
    signal = f.signal()
    honest = a.quiet(K0)
    event = _ingested_event(signal, honest).model_copy(
        update={"evidence_high": Decimal("500")}
    )
    with pytest.raises(ForwardTrackingError, match="does not match this bar"):
        rebuild(signal, [event], reference_time=K0 + a.M5)


def test_a_duplicate_persisted_row_with_the_same_digest_is_idempotent() -> None:
    signal = f.signal()
    bar = a.quiet(K0)
    stream = [
        _ingested_event(signal, bar, sequence=1, idempotency="1" * 64),
        _ingested_event(signal, bar, sequence=2, idempotency="2" * 64),
    ]
    replayed = rebuild(signal, stream, reference_time=K0 + a.M5)
    assert replayed.ingested_market_keys == (K0,)


def test_two_persisted_rows_for_one_key_with_different_digests_fail_closed() -> None:
    """Silently keeping the later one would pick a winner the contract
    explicitly refuses to pick."""
    signal = f.signal()
    stream = [
        _ingested_event(signal, a.quiet(K0), sequence=1, idempotency="1" * 64),
        _ingested_event(
            signal, a.bar(K0, high="500"), sequence=2, idempotency="2" * 64
        ),
    ]
    with pytest.raises(ForwardTrackingError, match="conflicting evidence"):
        rebuild(signal, stream, reference_time=K0 + a.M5)


# =====================================================================
# P1-35 -- the normalized coverage window
# =====================================================================


def _certify(signal, *, start, end, watermark, key=K0, reference=DUE):
    event = a.coverage(signal, window_start=start, watermark=watermark)
    event = event.model_copy(update={"requested_window_end": end})
    result = resolve(signal, (), reference_time=reference, prior_events=[event])
    return [e.event_type for e in result.events]


def test_a_normal_request_certifies_a_missing_key_inside_it() -> None:
    signal = f.signal()
    assert _certify(signal, start=K0, end=K1, watermark=K1) == [
        ForwardEventType.GAP_RECORDED
    ]


def test_a_watermark_beyond_the_declared_end_certifies_nothing() -> None:
    """The internally inconsistent row D174 could not refuse.

    `start = end = K0` with `watermark = K2` would have certified `K1`, a
    key the request never claimed to cover.
    """
    signal = f.signal()
    assert _certify(signal, start=K0, end=K0, watermark=K2) == [
        ForwardEventType.EVIDENCE_UNAVAILABLE
    ]


def test_a_key_beyond_the_declared_end_cannot_be_certified() -> None:
    signal = f.signal()
    # The request covered only K0; K1 is outside it.
    result = resolve(
        signal,
        [a.quiet(K0)],
        reference_time=K1 + a.M5,
        prior_events=[a.coverage(signal, window_start=K0, watermark=K0)],
    )
    assert ForwardEventType.GAP_RECORDED not in _types(result)
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(result)


def test_the_end_key_is_inclusive() -> None:
    """`requested_window_end` is the LAST canonical key requested."""
    signal = f.signal()
    # K1 is exactly the end key and the watermark reaches K2, so K1 is in
    # scope and certifiable.
    event = a.coverage(signal, window_start=K0, watermark=K2)
    event = event.model_copy(update={"requested_window_end": K2})
    result = resolve(
        signal,
        [a.quiet(K0)],
        reference_time=K2 + a.M5,
        prior_events=[event],
    )
    assert ForwardEventType.GAP_RECORDED in _types(result)
    assert K1 in result.snapshot.certified_gap_keys


def test_an_off_grid_coverage_window_is_refused_entirely() -> None:
    signal = f.signal()
    off = K0 + timedelta(minutes=2)
    assert _certify(signal, start=off, end=K2, watermark=K1) == [
        ForwardEventType.EVIDENCE_UNAVAILABLE
    ]


def test_an_inverted_coverage_window_is_refused() -> None:
    signal = f.signal()
    # A11B already forbids start > end at the model level, so the storable
    # inconsistency is a watermark outside an ordered window.
    assert _certify(signal, start=K1, end=K2, watermark=K2, key=K0) == [
        ForwardEventType.EVIDENCE_UNAVAILABLE
    ]


def test_no_raw_provider_api_semantics_are_stored() -> None:
    """The window holds normalized canonical keys, not HTTP parameters."""
    from app.forward_tracking.resolver import _admit_coverage

    signal = f.signal()
    admitted = _admit_coverage(
        signal, [a.coverage(signal, window_start=K0, watermark=K1)]
    )
    assert len(admitted) == 1
    assert admitted[0].requested_window_start == K0
    assert admitted[0].requested_window_end == K1
    assert admitted[0].watermark == K1


# =====================================================================
# conflict provenance -- the event carries the INCOMING digest
# =====================================================================


def test_the_conflict_event_carries_the_incoming_digest() -> None:
    """Otherwise the audit stream announces a conflict and shows only the
    original digest, which the EVIDENCE_INGESTED row already holds."""
    signal = f.signal()
    stored = a.quiet(K0)
    incoming = a.bar(K0, high="500")
    assert stored.canonical_digest != incoming.canonical_digest

    result = resolve(signal, [stored, incoming], reference_time=K0 + a.M5)
    ingested = [
        e for e in result.events if e.event_type is ForwardEventType.EVIDENCE_INGESTED
    ]
    conflicts = [
        e for e in result.events if e.event_type is ForwardEventType.EVIDENCE_CONFLICT
    ]
    assert len(ingested) == 1
    assert len(conflicts) == 1
    assert ingested[0].canonical_evidence_digest == stored.canonical_digest
    assert conflicts[0].canonical_evidence_digest == incoming.canonical_digest
    # The two digests differ, so the stream shows exactly what disagreed.
    assert (
        conflicts[0].canonical_evidence_digest
        != ingested[0].canonical_evidence_digest
    )
    # And the conflicting copy is neither admitted nor evaluated.
    assert result.snapshot.ingested_market_keys == (K0,)
    assert result.snapshot.evaluated_market_keys == ()
