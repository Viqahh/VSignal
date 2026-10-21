"""A11C resolver proofs: causal cut, market order, barriers, multi-target."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.forward_tracking import (
    ForwardEventType,
    ForwardLifecycleState,
    ForwardTargetState,
    SessionFamily,
    first_admissible_market_key,
    resolve,
)

from . import _a11c as a
from . import _factories as f

CRYPTO = SessionFamily.CRYPTO_24_7
LATER = datetime(2026, 10, 22, tzinfo=UTC)


def _resolve(bars, *, signal=None, reference_time=None, **over):
    """Resolve with the clock standing exactly at the newest bar's close.

    Deliberate: with the reference time at "now", every bar supplied is
    evidence and the *next* key is not yet due, so these tests isolate
    barrier and ordering behaviour from the separate gap and expiry rules.
    Tests that want an overdue key or a passed expiry pass their own clock.
    """
    bars = list(bars)
    if reference_time is None:
        reference_time = (
            max(bar.close_time for bar in bars) if bars else a.FIRST_ADMISSIBLE
        )
    return resolve(
        signal or f.signal(),
        bars,
        reference_time=reference_time,
        session_family=CRYPTO,
        **over,
    )


def _types(result):
    return [event.event_type for event in result.events]


# -- causal cut (P1-9) ----------------------------------------------------


def test_sealed_1002_rejects_the_m5_bar_that_straddles_t0() -> None:
    """The frozen P1-9 case: 10:00-10:05 began before the signal existed."""
    sealed = datetime(2026, 10, 21, 10, 2, tzinfo=UTC)
    signal = f.signal(sealed_at=sealed)
    assert signal.first_admissible_market_key == datetime(
        2026, 10, 21, 10, 5, tzinfo=UTC
    )
    straddling = a.bar(datetime(2026, 10, 21, 10, 0, tzinfo=UTC), high="999", low="1")
    result = _resolve(
        [straddling], signal=signal, reference_time=straddling.close_time
    )
    assert result.events == ()
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.SEALED
    assert set(result.snapshot.target_states.values()) == {ForwardTargetState.OPEN}


def test_sealed_exactly_on_a_boundary_admits_that_boundary_bar() -> None:
    sealed = datetime(2026, 10, 21, 10, 5, tzinfo=UTC)
    signal = f.signal(sealed_at=sealed)
    assert signal.first_admissible_market_key == sealed
    result = _resolve([a.quiet(sealed)], signal=signal)
    assert ForwardEventType.EVIDENCE_EVALUATED in _types(result)
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.ACTIVE


def test_one_millisecond_after_a_boundary_moves_to_the_next_key() -> None:
    sealed = datetime(2026, 10, 21, 10, 5, 0, 1000, tzinfo=UTC)
    assert first_admissible_market_key(
        sealed_at=sealed,
        analysis_bar_close_time=f.CLOSE,
        timeframe="M5",
    ) == datetime(2026, 10, 21, 10, 10, tzinfo=UTC)


def test_pre_seal_extremes_can_never_decide_a_forward_outcome() -> None:
    """A pre-cut bar carrying both barriers leaves every target OPEN."""
    signal = f.signal()
    killer = a.bar(f.OPEN, high="999", low="1")
    result = _resolve([killer], signal=signal, reference_time=killer.close_time)
    assert result.events == ()
    assert all(
        state is ForwardTargetState.OPEN
        for state in result.snapshot.target_states.values()
    )


def test_an_unclosed_or_future_bar_is_not_yet_evidence() -> None:
    import dataclasses

    forming = dataclasses.replace(a.quiet(a.FIRST_ADMISSIBLE), is_closed=False)
    result = _resolve([forming], reference_time=forming.close_time)
    # It is not ingested at all, so its key stays unproven rather than
    # being quietly accepted as an in-progress bar.
    assert result.snapshot.ingested_market_keys == ()
    assert _types(result) == [ForwardEventType.EVIDENCE_UNAVAILABLE]
    # Closed, but its close is still after the reference time: nothing at
    # all happens, because the key is not even due yet.
    future = a.quiet(a.FIRST_ADMISSIBLE)
    assert _resolve([future], reference_time=a.FIRST_ADMISSIBLE).events == ()


# -- market-time order (P1-3) --------------------------------------------


def test_sl_at_1005_beats_tp_at_1006_even_when_1006_arrives_first() -> None:
    """The exact P1-3 counterexample, on the M5 clock.

    Sealed 10:05 so 10:05 is admissible: SL lands at market key 10:05 and
    TP at 10:10, and the later bar is handed to the resolver first.
    """
    sealed = datetime(2026, 10, 21, 10, 5, tzinfo=UTC)
    signal = f.signal(sealed_at=sealed)
    sl_key = sealed
    tp_key = sealed + a.M5
    arrival = [a.tp_all(tp_key), a.sl(sl_key)]
    result = _resolve(arrival, signal=signal)
    assert set(result.snapshot.target_states.values()) == {ForwardTargetState.SL_HIT}
    assert result.snapshot.stop_hit_market_key == sl_key
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED
    # And the TP bar is recorded as late evidence that changed nothing.
    assert result.snapshot.target_resolution_keys == {
        "1": sl_key,
        "2": sl_key,
        "3": sl_key,
    }


def test_arrival_order_cannot_change_the_outcome() -> None:
    sealed = datetime(2026, 10, 21, 10, 5, tzinfo=UTC)
    signal = f.signal(sealed_at=sealed)
    bars = [a.sl(sealed), a.tp_all(sealed + a.M5)]
    forward = _resolve(list(bars), signal=signal).snapshot
    reversed_ = _resolve(list(reversed(bars)), signal=signal).snapshot
    assert forward.target_states == reversed_.target_states
    assert forward.stop_hit_market_key == reversed_.stop_hit_market_key


def test_a_later_bar_is_ingested_but_not_evaluated_past_an_unresolved_key() -> None:
    """A gap blocks progression; the evidence is kept, not discarded."""
    signal = f.signal()
    k0 = a.FIRST_ADMISSIBLE
    k2 = k0 + 2 * a.M5
    result = _resolve([a.quiet(k2)], signal=signal)
    assert k2 in result.snapshot.ingested_market_keys
    assert k2 not in result.snapshot.evaluated_market_keys
    assert result.snapshot.open_gap_at == k0
    assert ForwardEventType.EVIDENCE_INGESTED in _types(result)
    assert ForwardEventType.EVIDENCE_EVALUATED not in _types(result)


# -- barriers -------------------------------------------------------------


def test_target_only_is_tp_hit() -> None:
    result = _resolve([a.tp1(a.FIRST_ADMISSIBLE)])
    assert result.snapshot.target_states["1"] is ForwardTargetState.TP_HIT
    assert result.snapshot.target_states["2"] is ForwardTargetState.OPEN


def test_stop_only_is_sl_hit_for_every_unresolved_level() -> None:
    result = _resolve([a.sl(a.FIRST_ADMISSIBLE)])
    assert set(result.snapshot.target_states.values()) == {ForwardTargetState.SL_HIT}
    assert ForwardEventType.STOP_HIT in _types(result)
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED


def test_one_own_timeframe_bar_with_both_barriers_is_ambiguous() -> None:
    """No finer timeframe is inspected and neither side of TP-vs-SL wins."""
    result = _resolve([a.both(a.FIRST_ADMISSIBLE)])
    states = result.snapshot.target_states
    assert states["1"] is ForwardTargetState.AMBIGUOUS
    # Levels 2 and 3 were not reached, so the shared stop terminates them.
    assert states["2"] is ForwardTargetState.SL_HIT
    assert states["3"] is ForwardTargetState.SL_HIT
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED


def test_a_short_plan_inverts_both_barriers() -> None:
    signal = f.signal(
        direction="SELL",
        entry=Decimal("100"),
        stop=Decimal("105"),
        targets=(("1", Decimal("95")), ("2", Decimal("90")), ("3", Decimal("85"))),
    )
    hit = a.bar(a.FIRST_ADMISSIBLE, high="101", low="94", close="95")
    result = _resolve([hit], signal=signal)
    assert result.snapshot.target_states["1"] is ForwardTargetState.TP_HIT
    assert result.snapshot.target_states["2"] is ForwardTargetState.OPEN


# -- multi-target ---------------------------------------------------------


def test_crypto_levels_resolve_independently_across_bars() -> None:
    k0 = a.FIRST_ADMISSIBLE
    first = _resolve([a.tp1(k0)])
    assert first.snapshot.lifecycle_state is ForwardLifecycleState.PARTIALLY_RESOLVED
    assert first.snapshot.target_states == {
        "1": ForwardTargetState.TP_HIT,
        "2": ForwardTargetState.OPEN,
        "3": ForwardTargetState.OPEN,
    }
    full = _resolve([a.tp1(k0), a.tp_all(k0 + a.M5)])  # clock at the later close
    assert set(full.snapshot.target_states.values()) == {ForwardTargetState.TP_HIT}
    assert full.snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED
    assert full.snapshot.target_resolution_keys["1"] == k0
    assert full.snapshot.target_resolution_keys["3"] == k0 + a.M5


def test_a_shared_stop_terminates_only_still_unresolved_levels() -> None:
    k0 = a.FIRST_ADMISSIBLE
    result = _resolve([a.tp1(k0), a.sl(k0 + a.M5)])
    states = result.snapshot.target_states
    assert states["1"] is ForwardTargetState.TP_HIT  # decided earlier, kept
    assert states["2"] is ForwardTargetState.SL_HIT
    assert states["3"] is ForwardTargetState.SL_HIT
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED


def test_cross_asset_primary_resolves_alone_and_never_partially() -> None:
    signal = f.cross_signal()
    k = signal.first_admissible_market_key
    hit = a.bar(k, high="106", low="99", close="105")
    result = resolve(
        signal,
        [hit],
        reference_time=LATER,
        session_family=SessionFamily.OTC_WEEKDAY,
    )
    assert result.snapshot.target_states == {"PRIMARY": ForwardTargetState.TP_HIT}
    # Single-target families can never reach PARTIALLY_RESOLVED.
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED


# -- duplicate and conflicting evidence ----------------------------------


def test_an_exact_duplicate_is_idempotent() -> None:
    k = a.FIRST_ADMISSIBLE
    once = _resolve([a.quiet(k)])
    twice = _resolve([a.quiet(k), a.quiet(k)])
    assert _types(once) == _types(twice)
    assert twice.snapshot.ingested_market_keys == (k,)


def test_a_rescaled_duplicate_is_still_the_same_evidence() -> None:
    """Canonical decimals mean `100` and `100.00` do not look like a conflict."""
    k = a.FIRST_ADMISSIBLE
    result = _resolve([a.quiet(k), a.bar(k, open="100.00", close="100.0")])
    assert result.snapshot.ingested_market_keys == (k,)


def test_conflicting_evidence_fails_closed_without_losing_the_event() -> None:
    """P1-28: "fail closed" must not mean "lose the event".

    Raising discarded a frozen source-of-truth event before the caller
    could persist it, so an event-only rebuild could never reproduce the
    blocked condition.
    """
    k = a.FIRST_ADMISSIBLE
    result = _resolve([a.quiet(k), a.bar(k, high="500")])
    assert ForwardEventType.EVIDENCE_CONFLICT in _types(result)
    assert result.snapshot.conflict_keys == (k,)
    # Neither copy is evaluated, chosen, averaged or overwritten.
    assert result.snapshot.evaluated_market_keys == ()
    assert result.snapshot.open_gap_at == k
    assert all(
        state is ForwardTargetState.OPEN
        for state in result.snapshot.target_states.values()
    )


def test_a_conflict_at_expiry_is_insufficient_data_never_expired() -> None:
    signal = a.grid_aligned_signal()
    k = a.FIRST_ADMISSIBLE
    result = _resolve(
        [a.quiet(k), a.bar(k, high="500")],
        signal=signal,
        reference_time=signal.expires_at + timedelta(minutes=1),
    )
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.INSUFFICIENT_DATA
    assert ForwardEventType.EXPIRED in _types(result)
    assert set(result.snapshot.target_states.values()) == {
        ForwardTargetState.INSUFFICIENT_DATA
    }


def test_an_identical_restatement_is_still_not_a_conflict() -> None:
    k = a.FIRST_ADMISSIBLE
    result = _resolve([a.quiet(k), a.quiet(k)])
    assert result.snapshot.conflict_keys == ()
    assert ForwardEventType.EVIDENCE_CONFLICT not in _types(result)


# -- terminal states ------------------------------------------------------


def test_late_evidence_never_reopens_a_terminal_state() -> None:
    k0 = a.FIRST_ADMISSIBLE
    result = _resolve([a.sl(k0), a.tp_all(k0 + a.M5)])
    assert set(result.snapshot.target_states.values()) == {ForwardTargetState.SL_HIT}
    assert ForwardEventType.LATE_EVIDENCE_IGNORED in _types(result)


def test_a_provider_outage_cannot_produce_a_loss() -> None:
    """No bars at all, mid-life: nothing resolves and nothing is lost."""
    result = _resolve(
        [], reference_time=a.FIRST_ADMISSIBLE + timedelta(minutes=6)
    )
    assert all(
        state is ForwardTargetState.OPEN
        for state in result.snapshot.target_states.values()
    )
    assert result.snapshot.lifecycle_state is ForwardLifecycleState.SEALED
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(result)
    assert ForwardEventType.STATE_CHANGED not in _types(result)


def test_a_retry_regenerates_byte_identical_events() -> None:
    bars = [a.tp1(a.FIRST_ADMISSIBLE)]
    first = _resolve(list(bars))
    again = _resolve(list(bars))
    assert [e.model_dump() for e in first.events] == [
        e.model_dump() for e in again.events
    ]
