"""`forward-outcome-policy-v0.1`: the pure forward resolver (A11A §6.5).

A pure function of (sealed plan + closed evidence bars + an authoritative
reference time) to append-only events and derived state. **No provider
request, no network client, no database, no strategy/risk/feature/router
evaluation, no metric.** A11D owns ingestion; A12 owns analytics.

Two properties carry the design:

* **market-time order, never arrival order.** The 10:05 bar hits SL and the
  10:06 bar hits TP; if 10:06 arrives first and resolved TP, the later 10:05
  bar could never correct it and the signal would record a win the market
  did not give. Evaluation therefore walks the exact UTC bar clock, and
  `sequence` keeps arrival order for audit only.
* **the signal's own timeframe and nothing else.** One bar containing both
  barriers is `AMBIGUOUS`. No finer timeframe is fetched or inferred,
  because A11 v0.1 freezes no lower-timeframe source, identity, coverage or
  request budget -- claiming a capability the design does not provide would
  be worse than declaring the limit. This deliberately differs from
  `historical-outcome-policy-v0.2`, whose sealed corpus genuinely supported
  finest-first disambiguation, and that policy is **not** modified.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from app.market_sessions import SessionFamily, VerifiedCalendarState

from .domain import (
    FORWARD_OUTCOME_POLICY_VERSION,
    ForwardEventType,
    ForwardLifecycleState,
    ForwardTargetState,
    ForwardTrackingError,
)
from .identity import canonical_decimal
from .lifecycle import (
    TERMINAL_STATES,
    TRANSITIONS,
    derive_lifecycle_state,
    require_transition,
)
from .models import ForwardOutcomeEvent, ForwardSignal
from .policy import (
    AbsenceDisposition,
    classify_absence,
    expected_close_time,
    next_market_key,
)

__all__ = [
    "FORWARD_OUTCOME_POLICY_VERSION",
    "ForwardEvidenceBar",
    "ForwardResolution",
    "ForwardTrackingSnapshot",
    "rebuild",
    "resolve",
]

#: Stable namespace so a retry regenerates byte-identical event rows: the
#: row id is derived from the frozen idempotency key rather than randomly,
#: which makes "re-running reproduces identical events" (§4.4) literal.
_EVENT_NAMESPACE = uuid5(NAMESPACE_URL, "vsignal/forward-outcome-policy-v0.1")


@dataclass(frozen=True)
class ForwardEvidenceBar:
    """One closed, provider-stamped forward bar.

    Mirrors the frozen A11B evidence payload (§7.2a) rather than reusing
    `app.market_data.models.Candle`: that model pins
    `provider: Literal["BINANCE"]` and `market: Literal["CRYPTO"]`, so it
    cannot represent a cross-asset bar at all. The OHLC invariants from
    `validate_candle` are enforced here for the same reason -- it takes a
    `Candle`.
    """

    market_key: datetime
    close_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    canonical_digest: str
    provider: str
    data_semantics: str
    provider_as_of: datetime
    is_closed: bool = True

    def __post_init__(self) -> None:
        for name in ("market_key", "close_time", "provider_as_of"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() is None:
                raise ForwardTrackingError(f"{name} must be timezone-aware")
        if self.market_key >= self.close_time:
            raise ForwardTrackingError("market_key must precede close_time")
        if self.high < self.open or self.high < self.close:
            raise ForwardTrackingError("high is below open/close")
        if self.low > self.open or self.low > self.close:
            raise ForwardTrackingError("low is above open/close")
        if self.high < self.low:
            raise ForwardTrackingError("high is below low")


@dataclass(frozen=True)
class ForwardTrackingSnapshot:
    """Derived state. Never stored -- `forward_signal_state` stays deferred
    (OQ-4), so this is rebuildable from the event stream by construction."""

    lifecycle_state: ForwardLifecycleState
    target_states: Mapping[str, ForwardTargetState]
    #: Which market key decided each target -- the first-touch ordering an
    #: event-only rebuild has to reproduce.
    target_resolution_keys: Mapping[str, datetime | None]
    stop_hit_market_key: datetime | None
    last_evaluated_market_key: datetime | None
    expected_next_market_key: datetime
    open_gap_at: datetime | None
    ingested_market_keys: tuple[datetime, ...]
    evaluated_market_keys: tuple[datetime, ...]
    evidence_unavailable_keys: tuple[datetime, ...]
    certified_gap_keys: tuple[datetime, ...]
    session_unverified_keys: tuple[datetime, ...]
    #: Recomputed from the supplied `reference_time`, never replayed: the
    #: same key is "not due" today and overdue tomorrow with no event in
    #: between, which is why no `WAITING` event type exists.
    waiting_for_market_key: datetime | None


@dataclass(frozen=True)
class ForwardResolution:
    events: tuple[ForwardOutcomeEvent, ...]
    snapshot: ForwardTrackingSnapshot


def _idempotency_key(
    *,
    forward_signal_id: str,
    target_level: str | None,
    event_type: ForwardEventType,
    reference_close_time: datetime | None,
    discriminator: str = "",
) -> str:
    """The frozen §4.4 four-tuple digest, plus one necessary discriminator.

    Signal-level events carry no `target_level`. For an expiry event the
    reference instant is the plan's own sealed `expires_at` -- a real
    instant of the plan, not an invented candle -- so two expiry events of
    different types still differ, and re-processing one is a no-op.

    **`STATE_CHANGED` additionally keys on the state entered.** One bar can
    legitimately cause two transitions -- the first admissible bar makes the
    signal `ACTIVE` and, if it also hits a barrier, `RESOLVED` -- and the
    frozen evidence tuple cannot tell those two rows apart. The alternative
    was to hide one real transition, so the state (already a column on the
    row) discriminates. Evidence events keep the frozen tuple exactly.
    """
    parts = (
        forward_signal_id,
        target_level or "",
        event_type.value,
        reference_close_time.isoformat() if reference_close_time else "",
        discriminator,
    )
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


@dataclass
class _Builder:
    """Accumulates events in arrival order, numbering `sequence` as it goes."""

    signal: ForwardSignal
    sequence: int
    events: list[ForwardOutcomeEvent] = field(default_factory=list)

    def emit(
        self,
        event_type: ForwardEventType,
        *,
        target_level: str | None = None,
        reference_close_time: datetime | None = None,
        discriminator: str = "",
        **payload: object,
    ) -> None:
        key = _idempotency_key(
            forward_signal_id=self.signal.forward_signal_id,
            target_level=target_level,
            event_type=event_type,
            reference_close_time=reference_close_time,
            discriminator=discriminator,
        )
        self.events.append(
            ForwardOutcomeEvent(
                id=UUID(hex=uuid5(_EVENT_NAMESPACE, key).hex),
                forward_signal_id=self.signal.forward_signal_id,
                sequence=self.sequence,
                event_type=event_type,
                target_level=target_level,
                idempotency_key=key,
                **payload,  # type: ignore[arg-type]
            )
        )
        self.sequence += 1


def _targets(signal: ForwardSignal) -> dict[str, tuple[Decimal, Decimal]]:
    """`level -> (target_price, stop)`. The stop is shared by every level."""
    return {
        level: (Decimal(price), signal.stop)
        for level, price in json.loads(signal.target_levels_json)
    }


def _touches(
    bar: ForwardEvidenceBar, *, direction: str, target: Decimal, stop: Decimal
) -> tuple[bool, bool]:
    """Barrier comparison, reused verbatim from
    `historical-outcome-policy-v0.2`: a long target is hit when
    `high >= target` and a long stop when `low <= stop`, inverted for short."""
    if direction == "BUY":
        return bar.high >= target, bar.low <= stop
    return bar.low <= target, bar.high >= stop


@dataclass
class _Progress:
    """Mutable market-order progression for one signal."""

    target_states: dict[str, ForwardTargetState]
    target_resolution_keys: dict[str, datetime | None]
    lifecycle_state: ForwardLifecycleState
    expected_next_market_key: datetime
    last_evaluated_market_key: datetime | None = None
    stop_hit_market_key: datetime | None = None
    open_gap_at: datetime | None = None
    waiting_for_market_key: datetime | None = None
    bars: dict[datetime, ForwardEvidenceBar] = field(default_factory=dict)
    ingested: list[datetime] = field(default_factory=list)
    evaluated: list[datetime] = field(default_factory=list)
    unavailable: list[datetime] = field(default_factory=list)
    certified_gaps: list[datetime] = field(default_factory=list)
    session_unverified: list[datetime] = field(default_factory=list)

    @property
    def unresolved(self) -> list[str]:
        return [
            level
            for level, state in self.target_states.items()
            if state is ForwardTargetState.OPEN
        ]


def _initial_progress(signal: ForwardSignal) -> _Progress:
    levels = list(_targets(signal))
    return _Progress(
        target_states={level: ForwardTargetState.OPEN for level in levels},
        target_resolution_keys={level: None for level in levels},
        lifecycle_state=ForwardLifecycleState.SEALED,
        expected_next_market_key=signal.first_admissible_market_key,
    )


def _sync_lifecycle(
    progress: _Progress,
    builder: _Builder,
    *,
    expiry_reached: bool,
    evidence_complete_through_expiry: bool,
    reference_close_time: datetime | None,
) -> None:
    """Derive the lifecycle state, validate the edge, emit `STATE_CHANGED`."""
    proposed = derive_lifecycle_state(
        target_states=progress.target_states,
        any_evidence_evaluated=bool(progress.evaluated),
        stop_hit=progress.stop_hit_market_key is not None,
        expiry_reached=expiry_reached,
        evidence_complete_through_expiry=evidence_complete_through_expiry,
    )
    if proposed is progress.lifecycle_state:
        return
    # The frozen graph routes every live signal through `ACTIVE` (§4.2):
    # `SEALED -> RESOLVED` is not an edge, because the first admissible bar
    # both activates the signal and may resolve it. Both transitions are
    # genuine, so both are recorded rather than one being collapsed away.
    path = [proposed]
    if (
        progress.lifecycle_state is ForwardLifecycleState.SEALED
        and proposed not in (*TRANSITIONS[ForwardLifecycleState.SEALED], proposed)
    ) or (
        progress.lifecycle_state is ForwardLifecycleState.SEALED
        and proposed
        in (
            ForwardLifecycleState.PARTIALLY_RESOLVED,
            ForwardLifecycleState.RESOLVED,
        )
    ):
        path.insert(0, ForwardLifecycleState.ACTIVE)
    for state in path:
        require_transition(progress.lifecycle_state, state)
        progress.lifecycle_state = state
        builder.emit(
            ForwardEventType.STATE_CHANGED,
            reference_close_time=reference_close_time,
            discriminator=state.value,
            lifecycle_state=state,
        )


def _evaluate_bar(
    progress: _Progress,
    builder: _Builder,
    signal: ForwardSignal,
    bar: ForwardEvidenceBar,
) -> None:
    """Apply one bar's barriers to every still-unresolved level."""
    builder.emit(
        ForwardEventType.EVIDENCE_EVALUATED,
        reference_close_time=bar.close_time,
        evidence_market_key=bar.market_key,
        evidence_close_time=bar.close_time,
    )
    progress.evaluated.append(bar.market_key)
    progress.last_evaluated_market_key = bar.market_key

    specs = _targets(signal)
    stop_hit = False
    for level in progress.unresolved:
        target, stop = specs[level]
        hit_target, hit_stop = _touches(
            bar, direction=signal.direction, target=target, stop=stop
        )
        if hit_target and hit_stop:
            # Both barriers inside one own-timeframe bar. Order cannot be
            # determined from it, and no finer bar is fetched (§5.4), so the
            # honest answer biases neither side of TP-vs-SL.
            state = ForwardTargetState.AMBIGUOUS
        elif hit_target:
            state = ForwardTargetState.TP_HIT
        elif hit_stop:
            state = ForwardTargetState.SL_HIT
        else:
            continue
        stop_hit = stop_hit or hit_stop
        progress.target_states[level] = state
        progress.target_resolution_keys[level] = bar.market_key
        builder.emit(
            ForwardEventType.TARGET_RESOLVED,
            target_level=level,
            reference_close_time=bar.close_time,
            target_state=state,
            evidence_market_key=bar.market_key,
            evidence_close_time=bar.close_time,
        )
    if stop_hit:
        # The stop is shared: one hit terminates the plan.
        progress.stop_hit_market_key = bar.market_key
        builder.emit(
            ForwardEventType.STOP_HIT,
            reference_close_time=bar.close_time,
            evidence_market_key=bar.market_key,
            evidence_close_time=bar.close_time,
        )


def _advance_in_market_order(
    progress: _Progress,
    builder: _Builder,
    signal: ForwardSignal,
    *,
    reference_time: datetime,
    session_family: SessionFamily,
    coverage_watermark: datetime | None,
    verified_calendar: Mapping[datetime, VerifiedCalendarState],
) -> None:
    """Walk the bar clock chronologically until something blocks.

    A gap blocks: later bars are kept as evidence but may not resolve past
    an unresolved earlier key, because that is exactly how arrival order
    would otherwise decide first touch.
    """
    progress.waiting_for_market_key = None
    if progress.open_gap_at is not None and progress.open_gap_at in progress.bars:
        # The missing bar arrived: the gap clears and resolution continues
        # chronologically from that point (§6.5c). Targets resolved before
        # the gap stay resolved -- they were decided on complete evidence.
        progress.open_gap_at = None
    while progress.open_gap_at is None:
        if progress.lifecycle_state in TERMINAL_STATES:
            return
        key = progress.expected_next_market_key
        bar = progress.bars.get(key)
        if bar is not None:
            _evaluate_bar(progress, builder, signal, bar)
            progress.expected_next_market_key = next_market_key(key, signal.timeframe)
            _sync_lifecycle(
                progress,
                builder,
                expiry_reached=False,
                evidence_complete_through_expiry=False,
                reference_close_time=bar.close_time,
            )
            continue
        disposition = classify_absence(
            family=session_family,
            timeframe=signal.timeframe,
            market_key=key,
            reference_time=reference_time,
            coverage_watermark=coverage_watermark,
            verified_calendar_state=verified_calendar.get(key),
        )
        close_time = expected_close_time(key, signal.timeframe)
        if disposition is AbsenceDisposition.WAITING_NOT_DUE:
            # No event, no gap, no failure: the bar simply has not closed.
            progress.waiting_for_market_key = key
            return
        if disposition is AbsenceDisposition.EXPECTED_MARKET_CLOSURE:
            # Not evidence and not a gap -- step over it.
            progress.expected_next_market_key = next_market_key(key, signal.timeframe)
            continue
        if disposition is AbsenceDisposition.SESSION_UNVERIFIED:
            builder.emit(
                ForwardEventType.SESSION_UNVERIFIED,
                reference_close_time=close_time,
                evidence_market_key=key,
            )
            progress.session_unverified.append(key)
        elif disposition is AbsenceDisposition.CERTIFIED_GAP:
            builder.emit(
                ForwardEventType.GAP_RECORDED,
                reference_close_time=close_time,
                evidence_market_key=key,
            )
            progress.certified_gaps.append(key)
        else:
            builder.emit(
                ForwardEventType.EVIDENCE_UNAVAILABLE,
                reference_close_time=close_time,
                evidence_market_key=key,
            )
            progress.unavailable.append(key)
        progress.open_gap_at = key
        return


def _apply_expiry(
    progress: _Progress,
    builder: _Builder,
    signal: ForwardSignal,
    *,
    reference_time: datetime,
) -> None:
    """Terminal disposition at expiry (§6.5c).

    `EXPIRED` asserts the evidence was complete and the plan simply did not
    resolve, so it requires proof: no open gap, and the progression already
    past every key whose bar closes within the horizon. Anything else is
    `INSUFFICIENT_DATA`. A wall clock alone never produces `EXPIRED`.
    """
    if progress.lifecycle_state in TERMINAL_STATES:
        return
    if reference_time < signal.expires_at:
        return
    unresolved = progress.unresolved
    if not unresolved:
        return
    # The horizon ends at `expires_at`, so it is covered once the next key
    # still owed is one whose bar *closes* after expiry: that bar's interval
    # extends past the plan's life and its activity is out of scope. Waiting
    # on such a key is therefore not incompleteness -- and a key still owed
    # *inside* the horizon fails this test on its own, with no need to look
    # at `waiting_for_market_key` at all.
    complete = (
        progress.open_gap_at is None
        and expected_close_time(
            progress.expected_next_market_key, signal.timeframe
        )
        > signal.expires_at
    )
    state = (
        ForwardTargetState.EXPIRED if complete else ForwardTargetState.INSUFFICIENT_DATA
    )
    for level in unresolved:
        progress.target_states[level] = state
        builder.emit(
            ForwardEventType.TARGET_RESOLVED,
            target_level=level,
            reference_close_time=signal.expires_at,
            target_state=state,
        )
    builder.emit(
        ForwardEventType.EXPIRED, reference_close_time=signal.expires_at
    )
    _sync_lifecycle(
        progress,
        builder,
        expiry_reached=True,
        evidence_complete_through_expiry=complete,
        reference_close_time=signal.expires_at,
    )


def _snapshot(progress: _Progress) -> ForwardTrackingSnapshot:
    return ForwardTrackingSnapshot(
        lifecycle_state=progress.lifecycle_state,
        target_states=dict(progress.target_states),
        target_resolution_keys=dict(progress.target_resolution_keys),
        stop_hit_market_key=progress.stop_hit_market_key,
        last_evaluated_market_key=progress.last_evaluated_market_key,
        expected_next_market_key=progress.expected_next_market_key,
        open_gap_at=progress.open_gap_at,
        ingested_market_keys=tuple(progress.ingested),
        evaluated_market_keys=tuple(progress.evaluated),
        evidence_unavailable_keys=tuple(progress.unavailable),
        certified_gap_keys=tuple(progress.certified_gaps),
        session_unverified_keys=tuple(progress.session_unverified),
        waiting_for_market_key=progress.waiting_for_market_key,
    )


def resolve(
    signal: ForwardSignal,
    bars: Iterable[ForwardEvidenceBar],
    *,
    reference_time: datetime,
    session_family: SessionFamily,
    coverage_watermark: datetime | None = None,
    verified_calendar: Mapping[datetime, VerifiedCalendarState] | None = None,
    start_sequence: int = 1,
) -> ForwardResolution:
    """Resolve one sealed plan against the evidence that has arrived.

    `bars` is in **arrival** order, which is deliberately allowed to be
    wrong: ingestion follows it, evaluation does not. Admissibility is
    open-vs-cut for the causal boundary and close-vs-reference for
    closedness -- the two clocks are never mixed, and a bar straddling T0 is
    rejected outright rather than sliced.
    """
    if reference_time.tzinfo is None or reference_time.utcoffset() is None:
        raise ForwardTrackingError("reference_time must be timezone-aware")
    if start_sequence < 1:
        raise ForwardTrackingError("sequence starts at 1")
    calendar = dict(verified_calendar or {})
    progress = _initial_progress(signal)
    builder = _Builder(signal=signal, sequence=start_sequence)

    for bar in bars:
        if bar.market_key < signal.first_admissible_market_key:
            # Straddles or predates the causal cut: pre-seal high/low can
            # never decide a forward outcome. No event, no state change.
            continue
        if not bar.is_closed or bar.close_time > reference_time:
            continue  # not yet evidence
        stored = progress.bars.get(bar.market_key)
        if stored is not None:
            if stored.canonical_digest == bar.canonical_digest:
                continue  # idempotent duplicate
            builder.emit(
                ForwardEventType.EVIDENCE_CONFLICT,
                reference_close_time=bar.close_time,
                evidence_market_key=bar.market_key,
                canonical_evidence_digest=stored.canonical_digest,
            )
            raise ForwardTrackingError(
                f"conflicting evidence for market key {bar.market_key.isoformat()}: "
                f"stored {stored.canonical_digest} vs {bar.canonical_digest}; "
                "frozen evidence is never overwritten and neither copy is chosen"
            )
        progress.bars[bar.market_key] = bar
        progress.ingested.append(bar.market_key)
        builder.emit(
            ForwardEventType.EVIDENCE_INGESTED,
            reference_close_time=bar.close_time,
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
        )

    # Every bar that arrived is ingested *before* anything is evaluated.
    # Doing it per-bar instead would let arrival order manufacture an
    # `EVIDENCE_UNAVAILABLE` for a key already in hand further down the
    # batch -- uncertainty invented by nothing but ordering.
    _advance_in_market_order(
        progress,
        builder,
        signal,
        reference_time=reference_time,
        session_family=session_family,
        coverage_watermark=coverage_watermark,
        verified_calendar=calendar,
    )
    _apply_expiry(progress, builder, signal, reference_time=reference_time)

    if progress.lifecycle_state in TERMINAL_STATES:
        # Evidence past a terminal result is kept and audited, never applied.
        # Safe precisely because a terminal state can only have been reached
        # on gap-free, market-ordered evidence.
        evaluated = set(progress.evaluated)
        for key in progress.ingested:
            if key in evaluated:
                continue
            builder.emit(
                ForwardEventType.LATE_EVIDENCE_IGNORED,
                reference_close_time=progress.bars[key].close_time,
                evidence_market_key=key,
            )
    return ForwardResolution(tuple(builder.events), _snapshot(progress))


def rebuild(
    signal: ForwardSignal,
    events: Sequence[ForwardOutcomeEvent],
    *,
    reference_time: datetime,
    session_family: SessionFamily,
    verified_calendar: Mapping[datetime, VerifiedCalendarState] | None = None,
) -> ForwardTrackingSnapshot:
    """Rebuild derived state from the event stream alone.

    **No provider access and no candle source.** Everything a verdict rested
    on is in the frozen evidence payload, so the stream is sufficient; that
    is what the payload requirements exist for.

    `WAITING / NOT_DUE` is deliberately **not** replayed -- it emits no
    event -- and is recomputed from the supplied `reference_time`. Expected
    market closures are likewise recomputed, from the provider-neutral
    session policy, since a closure is not evidence and records none.
    """
    calendar = dict(verified_calendar or {})
    progress = _initial_progress(signal)
    for event in sorted(events, key=lambda e: e.sequence):
        if event.forward_signal_id != signal.forward_signal_id:
            raise ForwardTrackingError("event stream belongs to another signal")
        kind = event.event_type
        if kind is ForwardEventType.EVIDENCE_INGESTED:
            assert event.evidence_market_key is not None
            progress.ingested.append(event.evidence_market_key)
        elif kind is ForwardEventType.EVIDENCE_EVALUATED:
            assert event.evidence_market_key is not None
            progress.evaluated.append(event.evidence_market_key)
            progress.last_evaluated_market_key = event.evidence_market_key
        elif kind is ForwardEventType.TARGET_RESOLVED:
            assert event.target_level is not None
            assert event.target_state is not None
            progress.target_states[event.target_level] = event.target_state
            progress.target_resolution_keys[event.target_level] = (
                event.evidence_market_key
            )
        elif kind is ForwardEventType.STOP_HIT:
            progress.stop_hit_market_key = event.evidence_market_key
        elif kind is ForwardEventType.GAP_RECORDED:
            assert event.evidence_market_key is not None
            progress.certified_gaps.append(event.evidence_market_key)
            progress.open_gap_at = event.evidence_market_key
        elif kind is ForwardEventType.EVIDENCE_UNAVAILABLE:
            assert event.evidence_market_key is not None
            progress.unavailable.append(event.evidence_market_key)
            progress.open_gap_at = event.evidence_market_key
        elif kind is ForwardEventType.SESSION_UNVERIFIED:
            assert event.evidence_market_key is not None
            progress.session_unverified.append(event.evidence_market_key)
            progress.open_gap_at = event.evidence_market_key
        elif kind is ForwardEventType.STATE_CHANGED:
            assert event.lifecycle_state is not None
            progress.lifecycle_state = event.lifecycle_state

    # Re-derive the chronological pointer: a key is behind us when it was
    # evaluated or was a recomputed closure. Nothing else may be skipped.
    evaluated = set(progress.evaluated)
    key = signal.first_admissible_market_key
    while progress.open_gap_at is None or key < progress.open_gap_at:
        if key in evaluated:
            key = next_market_key(key, signal.timeframe)
            continue
        disposition = classify_absence(
            family=session_family,
            timeframe=signal.timeframe,
            market_key=key,
            reference_time=reference_time,
            coverage_watermark=None,
            verified_calendar_state=calendar.get(key),
        )
        if disposition is AbsenceDisposition.EXPECTED_MARKET_CLOSURE:
            key = next_market_key(key, signal.timeframe)
            continue
        if disposition is AbsenceDisposition.WAITING_NOT_DUE:
            progress.waiting_for_market_key = key
        break
    progress.expected_next_market_key = key
    return _snapshot(progress)


def canonical_evidence_digest(
    *,
    market_key: datetime,
    close_time: datetime,
    open: Decimal,
    high: Decimal,
    low: Decimal,
    close: Decimal,
) -> str:
    """One deterministic digest over a bar's canonical values.

    Reuses the identity module's exact decimal rendering, so a bar restated
    with a different scale is recognised as the same evidence rather than
    raising a false `EVIDENCE_CONFLICT`.
    """
    parts = (
        market_key.isoformat(timespec="seconds"),
        close_time.isoformat(timespec="seconds"),
        canonical_decimal(open),
        canonical_decimal(high),
        canonical_decimal(low),
        canonical_decimal(close),
    )
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()
