"""The frozen A11A §4.2 lifecycle transition graph.

Six states, no `CANCELLED`/`INVALID`: no runtime case exists for either, and
an unreachable state is a tempting place to hide an inconvenient outcome.

State is **derived**, never stored: the events are the source of truth and
`forward_signal_state` is deliberately not created (OQ-4). This module owns
only the graph and the derivation; the resolver owns when to apply it.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from .domain import (
    ForwardLifecycleState,
    ForwardTargetState,
    ForwardTrackingError,
)

__all__ = [
    "TRANSITIONS",
    "TERMINAL_STATES",
    "derive_lifecycle_state",
    "require_transition",
]

_S = ForwardLifecycleState

#: Exactly A11A §4.2. Nothing leaves a terminal state and nothing returns to
#: `SEALED`.
TRANSITIONS: Mapping[ForwardLifecycleState, frozenset[ForwardLifecycleState]] = (
    MappingProxyType(
        {
            _S.SEALED: frozenset(
                {_S.ACTIVE, _S.EXPIRED, _S.INSUFFICIENT_DATA}
            ),
            _S.ACTIVE: frozenset(
                {
                    _S.PARTIALLY_RESOLVED,
                    _S.RESOLVED,
                    _S.EXPIRED,
                    _S.INSUFFICIENT_DATA,
                }
            ),
            _S.PARTIALLY_RESOLVED: frozenset(
                # `PARTIALLY_RESOLVED -> INSUFFICIENT_DATA` (P1-4) is
                # required, not cosmetic: TP1 can resolve honestly on
                # complete evidence and a genuine gap can then prevent any
                # honest TP2/TP3 verdict through expiry. Forcing EXPIRED
                # instead would assert those levels genuinely failed to
                # resolve when the evidence was simply missing.
                {_S.RESOLVED, _S.EXPIRED, _S.INSUFFICIENT_DATA}
            ),
            _S.RESOLVED: frozenset(),
            _S.EXPIRED: frozenset(),
            _S.INSUFFICIENT_DATA: frozenset(),
        }
    )
)

TERMINAL_STATES = frozenset(
    state for state, onward in TRANSITIONS.items() if not onward
)


def require_transition(
    current: ForwardLifecycleState, proposed: ForwardLifecycleState
) -> None:
    """Refuse any edge the frozen graph does not contain.

    A no-op re-entry (`current is proposed`) is allowed so an idempotent
    replay does not have to special-case itself, but a terminal state is
    never left -- which is what makes "late evidence never reopens a result"
    structural rather than a convention.
    """
    if current is proposed:
        return
    if current in TERMINAL_STATES:
        raise ForwardTrackingError(
            f"{current.value} is terminal and can never transition to "
            f"{proposed.value}"
        )
    if proposed not in TRANSITIONS[current]:
        raise ForwardTrackingError(
            f"{current.value} -> {proposed.value} is not a frozen A11A "
            f"transition; allowed: "
            f"{sorted(s.value for s in TRANSITIONS[current])}"
        )


def derive_lifecycle_state(
    *,
    target_states: Mapping[str, ForwardTargetState],
    any_evidence_evaluated: bool,
    stop_hit: bool,
    expiry_reached: bool,
    evidence_complete_through_expiry: bool,
) -> ForwardLifecycleState:
    """The lifecycle state implied by the per-target states.

    `expiry_reached` alone can never produce `EXPIRED`: a wall clock past
    `expires_at` says nothing about whether the evidence that would have
    resolved the plan ever arrived. `EXPIRED` asserts something strong --
    the evidence was complete and the plan simply did not resolve -- so it
    additionally requires `evidence_complete_through_expiry`. Otherwise the
    honest answer is `INSUFFICIENT_DATA` (§6.5c).
    """
    if not target_states:
        raise ForwardTrackingError("a tracked signal has at least one target")
    states = tuple(target_states.values())
    # `RESOLVED` means every level was decided by a **barrier on a real
    # bar**. `EXPIRED`/`INSUFFICIENT_DATA` are the expiry fallback, so
    # counting them as resolutions would turn "the evidence ran out" into
    # "the plan resolved" -- which is exactly the claim §6.5c forbids.
    decided = [
        s
        for s in states
        if s
        in (
            ForwardTargetState.TP_HIT,
            ForwardTargetState.SL_HIT,
            ForwardTargetState.AMBIGUOUS,
        )
    ]

    if stop_hit:
        # The stop is shared: one hit terminates every unresolved level and
        # the signal is fully resolved.
        return ForwardLifecycleState.RESOLVED
    if len(decided) == len(states):
        return ForwardLifecycleState.RESOLVED
    if expiry_reached:
        if evidence_complete_through_expiry:
            return ForwardLifecycleState.EXPIRED
        return ForwardLifecycleState.INSUFFICIENT_DATA
    if decided:
        # Multi-target families only; single-target plans go straight from
        # ACTIVE to RESOLVED, which the resolver asserts.
        return ForwardLifecycleState.PARTIALLY_RESOLVED
    if any_evidence_evaluated:
        return ForwardLifecycleState.ACTIVE
    return ForwardLifecycleState.SEALED
