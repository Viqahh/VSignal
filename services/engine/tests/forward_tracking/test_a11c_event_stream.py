"""A11C event-stream trust-boundary regressions (P1-39, P1-40)."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest

from app.forward_tracking import (
    ForwardEventType,
    ForwardLifecycleState,
    ForwardTargetState,
    ForwardTrackingError,
    rebuild,
    resolve,
)

from . import _a11c as a
from . import _factories as f

K0 = a.FIRST_ADMISSIBLE
K1 = K0 + a.M5
K2 = K0 + 2 * a.M5
DUE = K0 + timedelta(minutes=6)


def _one(events, event_type):
    return next(e for e in events if e.event_type is event_type)


def _types(events):
    return [e.event_type for e in events]


# =====================================================================
# P1-39 -- the stored row must BE the event the resolver expects
# =====================================================================


def test_one_event_type_cannot_stand_in_for_another() -> None:
    """The exact P1-39 masquerade.

    A row reading `event_type = EVIDENCE_EVALUATED` while carrying the
    idempotency key and full target payload the resolver expects for
    `TARGET_RESOLVED`. The genuine `EVIDENCE_EVALUATED` is present under
    its own key, so replay consumed that, derived `TARGET_RESOLVED`, found
    this row by the expected key, matched every compared field, and treated
    it as the resolution -- the stream asserting one event type while the
    snapshot acted on another.
    """
    signal = f.signal()
    live = resolve(signal, [a.tp1(K0)], reference_time=K0 + a.M5)
    resolved = _one(live.events, ForwardEventType.TARGET_RESOLVED)
    evaluated = _one(live.events, ForwardEventType.EVIDENCE_EVALUATED)

    masquerade = resolved.model_copy(
        update={
            "id": uuid4(),
            "sequence": 99,
            # Same identity the resolver will look up...
            "idempotency_key": resolved.idempotency_key,
            # ...but a different event type on the row.
            "event_type": ForwardEventType.EVIDENCE_EVALUATED,
        }
    )
    forged = [
        e for e in live.events if e.event_type is not ForwardEventType.TARGET_RESOLVED
    ] + [masquerade]
    # The genuine evaluation row is still there under its own key.
    assert evaluated in forged
    assert masquerade.idempotency_key != evaluated.idempotency_key

    with pytest.raises(ForwardTrackingError, match="may never stand in for"):
        rebuild(signal, forged, reference_time=K0 + a.M5)


def test_a_state_changed_key_backed_by_another_type_is_rejected() -> None:
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    changed = _one(live.events, ForwardEventType.STATE_CHANGED)
    forged = [
        e for e in live.events if e is not changed
    ] + [
        changed.model_copy(
            update={
                "id": uuid4(),
                "event_type": ForwardEventType.LATE_EVIDENCE_IGNORED,
                "lifecycle_state": None,
            }
        )
    ]
    with pytest.raises(ForwardTrackingError, match="may never stand in for"):
        rebuild(signal, forged, reference_time=K0 + a.M5)


def test_a_signal_scoped_event_cannot_carry_a_target_level() -> None:
    """The NULL direction: comparing only when the expectation is non-null
    left a target-scoped row free to back a signal-scoped event."""
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    changed = _one(live.events, ForwardEventType.STATE_CHANGED)
    assert changed.target_level is None
    forged = [e for e in live.events if e is not changed] + [
        changed.model_copy(update={"id": uuid4(), "target_level": "1"})
    ]
    with pytest.raises(ForwardTrackingError, match="is signal-scoped"):
        rebuild(signal, forged, reference_time=K0 + a.M5)


def test_an_evaluation_row_cannot_carry_a_target_level() -> None:
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    evaluated = _one(live.events, ForwardEventType.EVIDENCE_EVALUATED)
    forged = [e for e in live.events if e is not evaluated] + [
        evaluated.model_copy(update={"id": uuid4(), "target_level": "2"})
    ]
    with pytest.raises(ForwardTrackingError, match="is signal-scoped"):
        rebuild(signal, forged, reference_time=K0 + a.M5)


def test_a_target_scoped_row_naming_the_wrong_level_is_rejected() -> None:
    signal = f.signal()
    live = resolve(signal, [a.tp1(K0)], reference_time=K0 + a.M5)
    resolved = _one(live.events, ForwardEventType.TARGET_RESOLVED)
    forged = [e for e in live.events if e is not resolved] + [
        resolved.model_copy(update={"id": uuid4(), "target_level": "3"})
    ]
    with pytest.raises(ForwardTrackingError, match="names target"):
        rebuild(signal, forged, reference_time=K0 + a.M5)


def test_the_frozen_preimage_was_not_widened() -> None:
    """Identity is still the lookup key, not a payload hash."""
    signal = f.signal()
    live = resolve(signal, [a.tp1(K0)], reference_time=K0 + a.M5)
    resolved = _one(live.events, ForwardEventType.TARGET_RESOLVED)
    for update in (
        {"event_type": ForwardEventType.EVIDENCE_EVALUATED},
        {"target_state": ForwardTargetState.SL_HIT},
        {"target_level": "3"},
    ):
        assert (
            resolved.model_copy(update=update).idempotency_key
            == resolved.idempotency_key
        )


# =====================================================================
# P1-40 -- one invariant, both entry points
# =====================================================================


def _extra_verdict(signal, live, **update):
    """A persisted verdict row the evidence never produces."""
    template = live.events[0]
    return [
        *live.events,
        template.model_copy(
            update={
                "id": uuid4(),
                "sequence": 99,
                "idempotency_key": "f" * 64,
                **update,
            }
        ),
    ]


@pytest.mark.parametrize(
    ("update", "label"),
    [
        pytest.param(
            {
                "event_type": ForwardEventType.TARGET_RESOLVED,
                "target_level": "1",
                "target_state": ForwardTargetState.TP_HIT,
            },
            "TARGET_RESOLVED",
            id="target-resolved",
        ),
        pytest.param(
            {
                "event_type": ForwardEventType.STATE_CHANGED,
                "lifecycle_state": ForwardLifecycleState.RESOLVED,
            },
            "STATE_CHANGED",
            id="state-changed",
        ),
        pytest.param(
            {
                "event_type": ForwardEventType.EVIDENCE_EVALUATED,
                "evidence_market_key": K2,
            },
            "EVIDENCE_EVALUATED",
            id="evidence-evaluated",
        ),
    ],
)
def test_rebuild_and_continuation_reject_the_same_contradiction(
    update, label
) -> None:
    """Both entry points, one shared invariant.

    The check lived only in `rebuild()`, so a continuation could carry a
    contradictory verdict forward and keep appending to a stream whose
    authoritative verdict its own evidence denies. A11D uses continuation
    almost exclusively.
    """
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    contradictory = _extra_verdict(signal, live, **update)

    with pytest.raises(ForwardTrackingError, match="does not produce"):
        rebuild(signal, contradictory, reference_time=K0 + a.M5)
    with pytest.raises(ForwardTrackingError, match="does not produce"):
        resolve(
            signal,
            [a.quiet(K1)],
            reference_time=K1 + a.M5,
            prior_events=contradictory,
        )


def test_a_stop_hit_the_evidence_never_produced_is_rejected_both_ways() -> None:
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    contradictory = _extra_verdict(
        signal,
        live,
        event_type=ForwardEventType.STOP_HIT,
        evidence_market_key=K0,
    )
    for call in (
        lambda: rebuild(signal, contradictory, reference_time=K0 + a.M5),
        lambda: resolve(
            signal, (), reference_time=K0 + a.M5, prior_events=contradictory
        ),
    ):
        with pytest.raises(ForwardTrackingError, match="does not produce"):
            call()


def test_an_expiry_the_evidence_never_produced_is_rejected_both_ways() -> None:
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    contradictory = _extra_verdict(
        signal, live, event_type=ForwardEventType.EXPIRED
    )
    for call in (
        lambda: rebuild(signal, contradictory, reference_time=K0 + a.M5),
        lambda: resolve(
            signal, (), reference_time=K0 + a.M5, prior_events=contradictory
        ),
    ):
        with pytest.raises(ForwardTrackingError, match="does not produce"):
            call()


def test_events_this_call_emits_are_never_stale_persisted_rows() -> None:
    """A fresh `resolve()` emits plenty of verdicts and must not trip."""
    signal = f.signal()
    result = resolve(signal, [a.tp1(K0), a.tp_all(K1)], reference_time=K1 + a.M5)
    assert ForwardEventType.TARGET_RESOLVED in _types(result.events)
    assert set(result.snapshot.target_states.values()) == {
        ForwardTargetState.TP_HIT
    }


# -- superseded audit facts remain legal ---------------------------------


def test_a_superseded_evidence_unavailable_still_continues() -> None:
    """P1-27's gap fill must stay legal under the shared check.

    The Monday row is true audit history; Tuesday's evidence does not
    re-derive it, and that is not a contradiction.
    """
    signal = f.signal()
    first = resolve(signal, [a.tp1(K1)], reference_time=K1 + a.M5)
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(first.events)

    second = resolve(
        signal,
        [a.quiet(K0)],
        reference_time=K1 + a.M5,
        prior_events=first.events,
    )
    assert second.snapshot.evaluated_market_keys == (K0, K1)
    assert second.snapshot.open_gap_at is None
    assert second.snapshot.evidence_unavailable_keys == (K0,)
    combined = [*first.events, *second.events]
    assert rebuild(signal, combined, reference_time=K1 + a.M5) == second.snapshot


def test_a_superseded_certified_gap_still_continues() -> None:
    signal = f.signal()
    coverage = a.coverage(signal, window_start=K0, watermark=K1)
    first = resolve(
        signal, (), reference_time=DUE, prior_events=[coverage]
    )
    assert ForwardEventType.GAP_RECORDED in _types(first.events)

    stream = [coverage, *first.events]
    second = resolve(
        signal,
        [a.tp1(K0)],  # the missing key finally arrives
        reference_time=K1 + a.M5,
        prior_events=stream,
    )
    # K0's blocker cleared and K0 resolved; the clock has since moved on,
    # so a *new* blocker legitimately stands at the next unproven key.
    assert K0 in second.snapshot.evaluated_market_keys
    assert second.snapshot.open_gap_at == K1
    assert second.snapshot.certified_gap_keys == (K0,)  # audit preserved
    assert second.snapshot.target_states["1"] is ForwardTargetState.TP_HIT


def test_a_superseded_session_unverified_still_continues() -> None:
    signal = f.cross_signal()
    key = signal.first_admissible_market_key
    first = resolve(signal, (), reference_time=key + timedelta(minutes=6))
    assert ForwardEventType.SESSION_UNVERIFIED in _types(first.events)

    from app.forward_tracking import VerifiedCalendarState

    second = resolve(
        signal,
        [a.bar(key, high="106", close="105")],
        reference_time=key + 2 * a.M5,
        prior_events=first.events,
        verified_calendar={key: VerifiedCalendarState.OPEN},
    )
    assert second.snapshot.open_gap_at is None
    assert second.snapshot.session_unverified_keys == (key,)
    assert second.snapshot.target_states["PRIMARY"] is ForwardTargetState.TP_HIT


def test_the_required_consumption_set_is_exactly_the_verdict_events() -> None:
    from app.forward_tracking.resolver import _MUST_BE_CONSUMED

    assert _MUST_BE_CONSUMED == frozenset(
        {
            ForwardEventType.EVIDENCE_EVALUATED,
            ForwardEventType.TARGET_RESOLVED,
            ForwardEventType.STOP_HIT,
            ForwardEventType.STATE_CHANGED,
            ForwardEventType.EXPIRED,
        }
    )
    for excluded in (
        ForwardEventType.GAP_RECORDED,
        ForwardEventType.EVIDENCE_UNAVAILABLE,
        ForwardEventType.SESSION_UNVERIFIED,
    ):
        assert excluded not in _MUST_BE_CONSUMED


def test_a_normal_two_call_continuation_still_passes() -> None:
    signal = f.signal()
    first = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    second = resolve(
        signal,
        [a.tp1(K1)],
        reference_time=K1 + a.M5,
        prior_events=first.events,
    )
    assert second.snapshot.evaluated_market_keys == (K0, K1)
    assert second.snapshot.target_states["1"] is ForwardTargetState.TP_HIT
    assert rebuild(
        signal, [*first.events, *second.events], reference_time=K1 + a.M5
    ) == second.snapshot
