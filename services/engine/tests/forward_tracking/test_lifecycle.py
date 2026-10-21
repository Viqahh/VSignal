"""A11C lifecycle-graph proofs (A11A §4.2)."""

from __future__ import annotations

import pytest

from app.forward_tracking import (
    TERMINAL_STATES,
    TRANSITIONS,
    ForwardLifecycleState,
    ForwardTargetState,
    ForwardTrackingError,
    derive_lifecycle_state,
    require_transition,
)

_S = ForwardLifecycleState
_T = ForwardTargetState

_FROZEN_EDGES = {
    (_S.SEALED, _S.ACTIVE),
    (_S.SEALED, _S.EXPIRED),
    (_S.SEALED, _S.INSUFFICIENT_DATA),
    (_S.ACTIVE, _S.PARTIALLY_RESOLVED),
    (_S.ACTIVE, _S.RESOLVED),
    (_S.ACTIVE, _S.EXPIRED),
    (_S.ACTIVE, _S.INSUFFICIENT_DATA),
    (_S.PARTIALLY_RESOLVED, _S.RESOLVED),
    (_S.PARTIALLY_RESOLVED, _S.EXPIRED),
    (_S.PARTIALLY_RESOLVED, _S.INSUFFICIENT_DATA),
}


def test_the_graph_is_exactly_the_frozen_one() -> None:
    edges = {
        (state, onward) for state, nexts in TRANSITIONS.items() for onward in nexts
    }
    assert edges == _FROZEN_EDGES


def test_the_six_states_are_the_only_states() -> None:
    assert set(TRANSITIONS) == set(ForwardLifecycleState)
    assert {s.value for s in ForwardLifecycleState} == {
        "SEALED",
        "ACTIVE",
        "PARTIALLY_RESOLVED",
        "RESOLVED",
        "EXPIRED",
        "INSUFFICIENT_DATA",
    }
    # No invented recovery or cancellation state.
    for forbidden in ("CANCELLED", "INVALID", "REOPENED", "WAITING"):
        assert forbidden not in {s.value for s in ForwardLifecycleState}


def test_the_three_terminal_states() -> None:
    assert TERMINAL_STATES == {_S.RESOLVED, _S.EXPIRED, _S.INSUFFICIENT_DATA}


@pytest.mark.parametrize("terminal", sorted(TERMINAL_STATES, key=lambda s: s.value))
@pytest.mark.parametrize(
    "target", [_S.SEALED, _S.ACTIVE, _S.PARTIALLY_RESOLVED, _S.RESOLVED]
)
def test_a_terminal_state_never_reopens(terminal, target) -> None:
    if terminal is target:
        require_transition(terminal, target)  # idempotent replay is fine
        return
    with pytest.raises(ForwardTrackingError, match="terminal"):
        require_transition(terminal, target)


@pytest.mark.parametrize(
    ("current", "proposed"),
    [
        (_S.SEALED, _S.PARTIALLY_RESOLVED),
        (_S.SEALED, _S.RESOLVED),
        (_S.ACTIVE, _S.SEALED),
        (_S.PARTIALLY_RESOLVED, _S.ACTIVE),
        (_S.PARTIALLY_RESOLVED, _S.SEALED),
    ],
)
def test_an_edge_outside_the_graph_is_refused(current, proposed) -> None:
    with pytest.raises(ForwardTrackingError, match="not a frozen A11A transition"):
        require_transition(current, proposed)


def test_partially_resolved_to_insufficient_data_is_a_real_edge() -> None:
    """P1-4: required, not cosmetic."""
    require_transition(_S.PARTIALLY_RESOLVED, _S.INSUFFICIENT_DATA)
    assert _S.INSUFFICIENT_DATA in TRANSITIONS[_S.PARTIALLY_RESOLVED]


# -- derivation -----------------------------------------------------------


def _derive(states, **over):
    kwargs = dict(
        any_evidence_evaluated=True,
        stop_hit=False,
        expiry_reached=False,
        evidence_complete_through_expiry=False,
    )
    kwargs.update(over)
    return derive_lifecycle_state(target_states=states, **kwargs)


def test_no_evidence_yet_is_sealed() -> None:
    assert (
        _derive({"1": _T.OPEN}, any_evidence_evaluated=False) is _S.SEALED
    )


def test_evidence_with_no_barrier_is_active() -> None:
    assert _derive({"1": _T.OPEN, "2": _T.OPEN}) is _S.ACTIVE


def test_some_levels_decided_is_partially_resolved() -> None:
    assert _derive({"1": _T.TP_HIT, "2": _T.OPEN}) is _S.PARTIALLY_RESOLVED


def test_every_level_decided_by_a_barrier_is_resolved() -> None:
    assert _derive({"1": _T.TP_HIT, "2": _T.AMBIGUOUS}) is _S.RESOLVED


def test_a_stop_hit_resolves_the_whole_plan() -> None:
    assert _derive({"1": _T.SL_HIT, "2": _T.OPEN}, stop_hit=True) is _S.RESOLVED


def test_expiry_with_complete_evidence_is_expired() -> None:
    assert (
        _derive(
            {"1": _T.OPEN},
            expiry_reached=True,
            evidence_complete_through_expiry=True,
        )
        is _S.EXPIRED
    )


def test_expiry_without_complete_evidence_is_insufficient_data() -> None:
    assert (
        _derive({"1": _T.OPEN}, expiry_reached=True) is _S.INSUFFICIENT_DATA
    )


def test_the_expiry_fallback_is_never_counted_as_a_resolution() -> None:
    """`INSUFFICIENT_DATA` on every level must not read as `RESOLVED`."""
    assert (
        _derive(
            {"1": _T.INSUFFICIENT_DATA, "2": _T.INSUFFICIENT_DATA},
            expiry_reached=True,
        )
        is _S.INSUFFICIENT_DATA
    )
    assert (
        _derive(
            {"1": _T.EXPIRED},
            expiry_reached=True,
            evidence_complete_through_expiry=True,
        )
        is _S.EXPIRED
    )


def test_a_plan_with_no_targets_is_impossible() -> None:
    with pytest.raises(ForwardTrackingError, match="at least one target"):
        _derive({})
