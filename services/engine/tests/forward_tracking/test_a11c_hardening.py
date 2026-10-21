"""A11C hardening regressions (P1-25..P1-30)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.forward_tracking import (
    AbsenceDisposition,
    ForwardEventType,
    ForwardEvidenceBar,
    ForwardLifecycleState,
    ForwardTargetState,
    ForwardTrackingError,
    SessionExpectation,
    SessionFamily,
    classify_absence,
    forward_session_expectation,
    rebuild,
    resolve,
)

from . import _a11c as a
from . import _factories as f

CRYPTO = SessionFamily.CRYPTO_24_7
D1 = timedelta(days=1)


def _types(result):
    return [e.event_type for e in result.events]


# =====================================================================
# P1-25 -- crypto D1 is trackable and keys on its own UTC bar clock
# =====================================================================


def _crypto_d1_signal(**over):
    """A crypto D1 plan. §1.4 accepts *any* crypto timeframe, so A11B seals
    this and the session policy must be able to classify its keys."""
    open_time = datetime(2026, 10, 20, tzinfo=UTC)
    close = open_time + D1
    sealed = close + timedelta(minutes=1)
    base = dict(
        timeframe="D1",
        analysis_bar_open_time=open_time,
        analysis_bar_close_time=close,
        sealed_at=sealed,
        expires_at=sealed + 10 * D1,
    )
    return f.signal(**{**base, **over})


def _d1_bar(market_key, **over):
    values = dict(open="100", high="101", low="99", close="100")
    values.update(over)
    return ForwardEvidenceBar(
        market_key=market_key,
        close_time=market_key + D1,
        open=Decimal(values["open"]),
        high=Decimal(values["high"]),
        low=Decimal(values["low"]),
        close=Decimal(values["close"]),
        provider="BINANCE",
        data_semantics="OHLC",
        provider_as_of=market_key + D1,
    )


def test_the_forward_policy_classifies_a_crypto_d1_datetime_key() -> None:
    """The generic classifier keys D1 by `date`, which is right for
    cross-asset (P1-2) and wrong for Binance's real daily candle."""
    key = datetime(2026, 10, 22, tzinfo=UTC)
    assert (
        forward_session_expectation(family=CRYPTO, timeframe="D1", market_key=key)
        is SessionExpectation.EXPECTED_BAR
    )


def test_an_off_grid_crypto_d1_key_is_still_rejected() -> None:
    off = datetime(2026, 10, 22, 7, 0, tzinfo=UTC)
    with pytest.raises(ForwardTrackingError, match="off the D1 UTC grid"):
        forward_session_expectation(family=CRYPTO, timeframe="D1", market_key=off)


def test_a_crypto_d1_bar_resolves_normally() -> None:
    signal = _crypto_d1_signal()
    key = signal.first_admissible_market_key
    assert key == datetime(2026, 10, 22, tzinfo=UTC)
    hit = _d1_bar(key, high="106", close="105")
    result = resolve(
        signal, [hit], reference_time=key + D1, session_family=CRYPTO
    )
    assert result.snapshot.target_states["1"] is ForwardTargetState.TP_HIT
    assert result.snapshot.evaluated_market_keys == (key,)


def test_a_future_crypto_d1_key_is_waiting_with_no_event() -> None:
    signal = _crypto_d1_signal()
    key = signal.first_admissible_market_key
    result = resolve(signal, (), reference_time=key, session_family=CRYPTO)
    assert result.events == ()
    assert result.snapshot.waiting_for_market_key == key
    assert result.snapshot.open_gap_at is None


def test_a_due_crypto_d1_key_with_no_proof_is_evidence_unavailable() -> None:
    signal = _crypto_d1_signal()
    key = signal.first_admissible_market_key
    result = resolve(
        signal, (), reference_time=key + D1 + timedelta(hours=1), session_family=CRYPTO
    )
    assert _types(result) == [ForwardEventType.EVIDENCE_UNAVAILABLE]
    assert result.snapshot.certified_gap_keys == ()


def test_durable_coverage_can_certify_a_crypto_d1_gap() -> None:
    signal = _crypto_d1_signal()
    key = signal.first_admissible_market_key
    result = resolve(
        signal,
        (),
        reference_time=key + D1 + timedelta(hours=1),
        session_family=CRYPTO,
        prior_events=[a.coverage(signal, window_start=key, watermark=key + D1)],
    )
    assert _types(result) == [ForwardEventType.GAP_RECORDED]
    assert result.snapshot.certified_gap_keys == (key,)


def test_cross_asset_d1_remains_outside_forward_tracking() -> None:
    """The P1-2 rule is untouched: no midnight is invented for a date-keyed
    surface, and A11B still refuses cross-asset D1 as a tracked signal."""
    with pytest.raises(ForwardTrackingError, match="not forward-trackable"):
        forward_session_expectation(
            family=SessionFamily.OTC_WEEKDAY,
            timeframe="D1",
            market_key=datetime(2026, 10, 22, tzinfo=UTC),
        )
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="not trackable"):
        f.cross_signal(timeframe="D1")


# =====================================================================
# P1-26 -- only durable ACQUISITION_COVERAGE may certify a gap
# =====================================================================

K0 = a.FIRST_ADMISSIBLE
K1 = K0 + a.M5
DUE = K0 + timedelta(minutes=6)


def _gap_attempt(signal, prior):
    return resolve(
        signal,
        (),
        reference_time=DUE,
        session_family=CRYPTO,
        prior_events=prior,
    )


def test_a_gap_cannot_be_certified_without_any_coverage_event() -> None:
    """There is no longer an in-memory path that can manufacture one."""
    signal = f.signal()
    result = _gap_attempt(signal, [])
    assert _types(result) == [ForwardEventType.EVIDENCE_UNAVAILABLE]
    with pytest.raises(TypeError):
        resolve(  # type: ignore[call-arg]
            signal,
            (),
            reference_time=DUE,
            session_family=CRYPTO,
            coverage_watermark=K1,
        )


def test_durable_coverage_beyond_the_key_certifies_it() -> None:
    signal = f.signal()
    result = _gap_attempt(
        signal, [a.coverage(signal, window_start=K0, watermark=K1)]
    )
    assert _types(result) == [ForwardEventType.GAP_RECORDED]


@pytest.mark.parametrize(
    ("over", "why"),
    [
        pytest.param(dict(timeframe="M15"), "another series", id="wrong-timeframe"),
        pytest.param(dict(window_start=K1), "request began after the key", id="late-window"),
        pytest.param(dict(watermark=K0), "watermark only reaches the key", id="watermark-at-key"),
    ],
)
def test_coverage_that_does_not_cover_the_key_certifies_nothing(over, why) -> None:
    signal = f.signal()
    base = dict(window_start=K0, watermark=K1)
    base.update(over)
    result = _gap_attempt(signal, [a.coverage(signal, **base)])
    assert _types(result) == [ForwardEventType.EVIDENCE_UNAVAILABLE], why


def test_only_a_coverage_event_can_license_certifying_absence() -> None:
    """A successful acquisition is the *only* licence (§7.2b).

    An incomplete coverage row is not even constructible -- A11B's P1-18
    constraints make every provider stamp and the watermark mandatory -- so
    the licence chain is: no coverage event, no certified gap.
    """
    from pydantic import ValidationError

    signal = f.signal()
    # Some other durable event, however well-formed, proves nothing.
    result = _gap_attempt(signal, [a.ingested_at(signal, K1)])
    assert ForwardEventType.GAP_RECORDED not in _types(result)
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(result)
    # And a watermark-less "coverage" row cannot exist to be abused.
    with pytest.raises(ValidationError, match="coverage evidence"):
        a.coverage(signal, window_start=K0, watermark=K1).model_copy(
            update={"coverage_watermark": None}
        ).model_validate(
            a.coverage(signal, window_start=K0, watermark=K1)
            .model_dump()
            | {"coverage_watermark": None}
        )


def test_a_stream_from_another_signal_is_refused_outright() -> None:
    signal = f.signal()
    foreign = a.coverage(
        f.signal(instrument="ETHUSDT"), window_start=K0, watermark=K1
    )
    with pytest.raises(ForwardTrackingError, match="another signal"):
        _gap_attempt(signal, [foreign])


def test_classify_absence_no_longer_takes_a_bare_instant() -> None:
    with pytest.raises(TypeError):
        classify_absence(  # type: ignore[call-arg]
            family=CRYPTO,
            timeframe="M5",
            market_key=K0,
            reference_time=DUE,
            coverage_watermark=K1,
        )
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


# =====================================================================
# P1-27 -- genuinely incremental continuation across calls
# =====================================================================


def test_two_calls_fill_a_gap_and_evaluate_in_market_order() -> None:
    """The real runtime sequence, not one batched invocation.

    Call 1: K0 is missing and overdue, K1 arrives -- so K1 is ingested but
    not evaluated. Call 2 supplies only K0, and the resolver must evaluate
    K0 first and then K1 **from its already-stored payload**, without K1
    being re-supplied or re-fetched.
    """
    signal = f.signal()
    first = resolve(
        signal,
        [a.tp1(K1)],
        reference_time=K1 + a.M5,
        session_family=CRYPTO,
    )
    assert K1 in first.snapshot.ingested_market_keys
    assert first.snapshot.evaluated_market_keys == ()
    assert first.snapshot.open_gap_at == K0
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(first)

    second = resolve(
        signal,
        [a.quiet(K0)],  # K1 is NOT supplied again
        reference_time=K1 + a.M5,
        session_family=CRYPTO,
        prior_events=first.events,
    )
    assert second.snapshot.evaluated_market_keys == (K0, K1)
    assert second.snapshot.open_gap_at is None
    assert second.snapshot.target_states["1"] is ForwardTargetState.TP_HIT
    assert second.snapshot.target_resolution_keys["1"] == K1
    # The earlier uncertainty stays in the audit history.
    assert second.snapshot.evidence_unavailable_keys == (K0,)
    # Sequences continue the persisted stream rather than restarting.
    assert min(e.sequence for e in second.events) == (
        max(e.sequence for e in first.events) + 1
    )


def test_a_continuation_returns_delta_events_only() -> None:
    signal = f.signal()
    first = resolve(
        signal, [a.quiet(K0)], reference_time=K0 + a.M5, session_family=CRYPTO
    )
    again = resolve(
        signal,
        [a.quiet(K0)],
        reference_time=K0 + a.M5,
        session_family=CRYPTO,
        prior_events=first.events,
    )
    assert again.events == ()
    assert again.snapshot.lifecycle_state is first.snapshot.lifecycle_state


def test_the_combined_stream_rebuilds_to_the_live_snapshot() -> None:
    signal = f.signal()
    first = resolve(
        signal, [a.tp1(K1)], reference_time=K1 + a.M5, session_family=CRYPTO
    )
    second = resolve(
        signal,
        [a.quiet(K0)],
        reference_time=K1 + a.M5,
        session_family=CRYPTO,
        prior_events=first.events,
    )
    stream = [*first.events, *second.events]
    replayed = rebuild(
        signal, stream, reference_time=K1 + a.M5, session_family=CRYPTO
    )
    assert replayed == second.snapshot


def test_a_stale_blocker_clears_on_rebuild_once_its_key_arrives() -> None:
    """A durable stream must not stay blocked forever.

    `rebuild` previously set `open_gap_at` from `EVIDENCE_UNAVAILABLE` and
    never cleared it when the same key was later ingested and evaluated.
    """
    signal = f.signal()
    first = resolve(
        signal, [a.tp1(K1)], reference_time=K1 + a.M5, session_family=CRYPTO
    )
    second = resolve(
        signal,
        [a.quiet(K0)],
        reference_time=K1 + a.M5,
        session_family=CRYPTO,
        prior_events=first.events,
    )
    replayed = rebuild(
        signal,
        [*first.events, *second.events],
        reference_time=K1 + a.M5,
        session_family=CRYPTO,
    )
    assert replayed.open_gap_at is None
    assert replayed.evidence_unavailable_keys == (K0,)  # audit preserved


def test_there_is_no_caller_controlled_start_sequence() -> None:
    with pytest.raises(TypeError):
        resolve(  # type: ignore[call-arg]
            f.signal(),
            (),
            reference_time=K0,
            session_family=CRYPTO,
            start_sequence=7,
        )


# =====================================================================
# P1-29 -- the evidence trust boundary
# =====================================================================


def test_a_non_utc_timestamp_is_rejected() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    shifted = datetime(2026, 10, 21, 10, 10, tzinfo=ist)
    with pytest.raises(ForwardTrackingError, match="must be UTC"):
        ForwardEvidenceBar(
            market_key=shifted,
            close_time=shifted + a.M5,
            open=Decimal("100"),
            high=Decimal("101"),
            low=Decimal("99"),
            close=Decimal("100"),
            provider="BINANCE",
            data_semantics="OHLC",
            provider_as_of=shifted + a.M5,
        )


def test_a_naive_reference_time_is_rejected() -> None:
    with pytest.raises(ForwardTrackingError, match="timezone-aware"):
        resolve(
            f.signal(),
            (),
            reference_time=datetime(2026, 10, 21, 10, 10),
            session_family=CRYPTO,
        )


def test_a_bar_of_the_wrong_duration_is_rejected() -> None:
    """An M5 plan must not evaluate a one-minute bar sharing its open key."""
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
    with pytest.raises(ForwardTrackingError, match="must close at"):
        resolve(
            f.signal(), [minute], reference_time=K0 + a.M5, session_family=CRYPTO
        )


def test_an_off_grid_market_key_is_rejected() -> None:
    off = K0 + timedelta(minutes=2)
    with pytest.raises(ForwardTrackingError, match="off the M5 UTC grid"):
        resolve(
            f.signal(),
            [a.bar(off)],
            reference_time=off + a.M5,
            session_family=CRYPTO,
        )


def test_a_forged_digest_over_different_ohlc_is_rejected() -> None:
    """Two different payloads could otherwise share a caller-authored digest
    and be mistaken for an idempotent duplicate."""
    honest = a.quiet(K0)
    with pytest.raises(ForwardTrackingError, match="does not match this bar"):
        ForwardEvidenceBar(
            market_key=K0,
            close_time=K0 + a.M5,
            open=Decimal("100"),
            high=Decimal("500"),
            low=Decimal("1"),
            close=Decimal("100"),
            provider="BINANCE",
            data_semantics="OHLC",
            provider_as_of=K0 + a.M5,
            canonical_digest=honest.canonical_digest,
        )


def test_the_digest_is_derived_when_not_supplied() -> None:
    from app.forward_tracking import canonical_evidence_digest

    bar = a.quiet(K0)
    assert bar.canonical_digest == canonical_evidence_digest(
        market_key=K0,
        close_time=K0 + a.M5,
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100"),
    )


def test_scale_equivalent_decimals_give_one_canonical_digest() -> None:
    assert a.quiet(K0).canonical_digest == a.bar(
        K0, open="100.00", high="101.0", low="99.000", close="100.0"
    ).canonical_digest


def test_a_non_finite_price_is_rejected() -> None:
    with pytest.raises(ForwardTrackingError, match="must be finite"):
        a.bar(K0, high="NaN")


# =====================================================================
# P1-30 -- a partial own-timeframe horizon is never EXPIRED
# =====================================================================


def test_scalping_h4_expiring_before_the_first_close_is_insufficient_data() -> None:
    """The accepted runtime case: SCALPING's 3h horizon inside a 4h bar.

    No full H4 bar closes before expiry, and v0.1 forbids slicing, finer
    timeframes and tick reconstruction -- so those three hours are simply
    unobserved. Claiming `EXPIRED` would assert complete evidence over them.
    """
    open_time = datetime(2026, 10, 21, 4, 0, tzinfo=UTC)
    close = open_time + timedelta(hours=4)
    signal = f.signal(
        timeframe="H4",
        trading_style="SCALPING",
        analysis_bar_open_time=open_time,
        analysis_bar_close_time=close,
        sealed_at=close,
        expires_at=close + timedelta(hours=3),
    )
    assert signal.first_admissible_market_key == close
    result = resolve(
        signal,
        (),
        reference_time=signal.expires_at + timedelta(minutes=1),
        session_family=CRYPTO,
    )
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA
    assert set(result.snapshot.target_states.values()) == {
        ForwardTargetState.INSUFFICIENT_DATA
    }


def test_a_complete_h4_bar_still_cannot_expire_a_mid_bar_horizon() -> None:
    """Even with the bar present, expiry inside it is not covered."""
    open_time = datetime(2026, 10, 21, 4, 0, tzinfo=UTC)
    close = open_time + timedelta(hours=4)
    signal = f.signal(
        timeframe="H4",
        trading_style="SCALPING",
        analysis_bar_open_time=open_time,
        analysis_bar_close_time=close,
        sealed_at=close,
        expires_at=close + timedelta(hours=3),
    )
    bar = ForwardEvidenceBar(
        market_key=close,
        close_time=close + timedelta(hours=4),
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100"),
        provider="BINANCE",
        data_semantics="OHLC",
        provider_as_of=close + timedelta(hours=4),
    )
    result = resolve(
        signal,
        [bar],
        reference_time=close + timedelta(hours=5),
        session_family=CRYPTO,
    )
    assert result.snapshot.evaluated_market_keys == (close,)
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA


def test_a_d1_plan_with_a_shorter_style_horizon_is_insufficient_data() -> None:
    signal = _crypto_d1_signal(
        trading_style="SCALPING",
        expires_at=datetime(2026, 10, 22, 3, 0, tzinfo=UTC),
    )
    result = resolve(
        signal,
        (),
        reference_time=signal.expires_at + timedelta(minutes=1),
        session_family=CRYPTO,
    )
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA


def test_expiry_exactly_on_a_bar_boundary_with_full_coverage_is_expired() -> None:
    signal = a.grid_aligned_signal()
    keys = [K0 + i * a.M5 for i in range(6)]
    result = resolve(
        signal,
        [a.quiet(k) for k in keys],
        reference_time=signal.expires_at + timedelta(minutes=1),
        session_family=CRYPTO,
    )
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.EXPIRED


def test_a_gap_inside_a_grid_aligned_horizon_is_still_insufficient_data() -> None:
    signal = a.grid_aligned_signal()
    keys = [K0 + i * a.M5 for i in range(6) if i != 2]
    result = resolve(
        signal,
        [a.quiet(k) for k in keys],
        reference_time=signal.expires_at + timedelta(minutes=1),
        session_family=CRYPTO,
    )
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA
