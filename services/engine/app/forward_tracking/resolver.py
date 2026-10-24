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
from datetime import UTC, datetime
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
    on_canonical_grid,
    session_family_for_signal,
)

__all__ = [
    "FORWARD_OUTCOME_POLICY_VERSION",
    "ForwardEvidenceBar",
    "ForwardResolution",
    "ForwardTrackingSnapshot",
    "rebuild",
    "resolve",
    "session_family_for_signal",
]

#: Stable namespace so a retry regenerates byte-identical event rows: the
#: row id is derived from the frozen idempotency key rather than randomly,
#: which makes "re-running reproduces identical events" (§4.4) literal.
_EVENT_NAMESPACE = uuid5(NAMESPACE_URL, "vsignal/forward-outcome-policy-v0.1")


def _require_utc(value: datetime, field: str) -> None:
    """Exact UTC, not merely aware (§3.4, P1-29).

    An aware `+05:30` timestamp would silently shift every market key off
    the canonical grid, so the offset is checked and not just the presence
    of a tzinfo.
    """
    if value.tzinfo is None or value.utcoffset() is None:
        raise ForwardTrackingError(f"{field} must be timezone-aware")
    if value.utcoffset() != UTC.utcoffset(value):
        raise ForwardTrackingError(f"{field} must be UTC")


@dataclass(frozen=True)
class _Coverage:
    """One admitted durable `ACQUISITION_COVERAGE` fact (§7.2b).

    **The window is normalized VSignal facts, not raw provider HTTP
    parameters (P1-35).** `requested_window_start` and
    `requested_window_end` are the first and last canonical bar-open keys
    requested, both **inclusive**; translating each provider's own
    inclusive/exclusive API into this representation is A11D's job.
    """

    requested_window_start: datetime
    requested_window_end: datetime
    watermark: datetime

    def certifies(self, market_key: datetime) -> bool:
        """Whether this acquisition proves `market_key` was genuinely skipped.

        The key must lie **inside the declared request scope** and the
        watermark must reach beyond it. D174 ignored the end bound on the
        grounds that doing so was strictly conservative; that is not true
        for an internally inconsistent event -- `start = end = K0` with
        `watermark = K2` would certify `K1`, a key the request never claimed
        to cover. The window is now frozen and enforced.
        """
        return (
            self.requested_window_start <= market_key <= self.requested_window_end
            and market_key < self.watermark
        )


def _admit_coverage(
    signal: ForwardSignal, events: Iterable[ForwardOutcomeEvent]
) -> tuple[_Coverage, ...]:
    """Durable coverage facts for this signal, validated (P1-26, P1-35).

    A certified gap may rest only on a **successful acquisition recorded as
    an event**. Taking a bare `datetime` argument instead let a caller
    manufacture `GAP_RECORDED` with no provider, no requested series, no
    window and nothing for an event-only rebuild to reproduce.

    A coverage row for a different series proves nothing about this
    signal's keys, so `requested_timeframe` must match. The provider stamps
    are already mandatory at the A11B model and database level; they are
    re-checked here because this function is what turns them into a licence
    to certify absence.

    An **internally inconsistent** row is refused outright rather than
    partially believed: the window must be ordered on the canonical grid and
    the watermark must lie within it. A watermark past the declared end
    describes coverage the request never claimed, so the row cannot be
    trusted at all. No migration is needed for this -- the resolver
    boundary fails closed.
    """
    admitted: list[_Coverage] = []
    for event in events:
        if event.event_type is not ForwardEventType.ACQUISITION_COVERAGE:
            continue
        if event.forward_signal_id != signal.forward_signal_id:
            continue
        if event.requested_timeframe != signal.timeframe:
            continue
        start = event.requested_window_start
        end = event.requested_window_end
        watermark = event.coverage_watermark
        if (
            watermark is None
            or start is None
            or end is None
            or event.provider is None
            or event.provider_as_of is None
            or event.data_semantics is None
        ):
            continue
        if not (start <= watermark <= end):
            continue
        if not all(
            on_canonical_grid(value, signal.timeframe)
            for value in (start, end, watermark)
        ):
            continue
        admitted.append(
            _Coverage(
                requested_window_start=start,
                requested_window_end=end,
                watermark=watermark,
            )
        )
    return tuple(admitted)


@dataclass(frozen=True)
class ForwardEvidenceBar:
    """One closed, provider-stamped forward bar.

    Mirrors the frozen A11B evidence payload (§7.2a) rather than reusing
    `app.market_data.models.Candle`: that model pins
    `provider: Literal["BINANCE"]` and `market: Literal["CRYPTO"]`, so it
    cannot represent a cross-asset bar at all. The OHLC invariants from
    `validate_candle` are enforced here for the same reason -- it takes a
    `Candle`.

    **The caller is not trusted (P1-29).** Timestamps must be exact UTC, not
    merely aware; OHLC must be finite and internally consistent; and
    `canonical_digest` is **derived** from the frozen payload rather than
    believed. Accepting a caller-authored digest let two different OHLC
    payloads share one digest and be treated as an idempotent duplicate --
    the opposite of what the digest exists for. A supplied value is still
    accepted, but only if it equals the derivation.

    The own-timeframe checks -- `close_time == market_key + interval` and
    `market_key` on the canonical grid -- need the signal's timeframe and so
    are enforced at the resolver boundary, per signal.
    """

    market_key: datetime
    close_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    provider: str
    data_semantics: str
    provider_as_of: datetime
    canonical_digest: str | None = None
    is_closed: bool = True

    def __post_init__(self) -> None:
        for name in ("market_key", "close_time", "provider_as_of"):
            _require_utc(getattr(self, name), name)
        if self.market_key >= self.close_time:
            raise ForwardTrackingError("market_key must precede close_time")
        for name in ("open", "high", "low", "close"):
            value = getattr(self, name)
            if not isinstance(value, Decimal):
                raise ForwardTrackingError(f"{name} must be a Decimal")
            if not value.is_finite():
                raise ForwardTrackingError(f"{name} must be finite")
        if self.high < self.open or self.high < self.close:
            raise ForwardTrackingError("high is below open/close")
        if self.low > self.open or self.low > self.close:
            raise ForwardTrackingError("low is above open/close")
        if self.high < self.low:
            raise ForwardTrackingError("high is below low")
        derived = canonical_evidence_digest(
            market_key=self.market_key,
            close_time=self.close_time,
            open=self.open,
            high=self.high,
            low=self.low,
            close=self.close,
        )
        if self.canonical_digest is None:
            object.__setattr__(self, "canonical_digest", derived)
        elif self.canonical_digest != derived:
            raise ForwardTrackingError(
                "canonical_digest does not match this bar's payload: a digest "
                "is derived from the evidence, never asserted over it"
            )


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
    #: Keys whose canonical evidence disagreed. Derived, never a new table:
    #: `forward_signal_state` stays deferred (OQ-4).
    conflict_keys: tuple[datetime, ...]
    #: Durable `ACQUISITION_COVERAGE` watermarks admitted for this signal.
    coverage_watermarks: tuple[datetime, ...]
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


#: Sentinel for a key this call emitted rather than read from the stream;
#: it must never be payload-compared against a later re-derivation.
_NOT_STORED: ForwardOutcomeEvent = None  # type: ignore[assignment]

#: Verdict events a replay must actually consume. Leaving one unread would
#: let a persisted verdict be silently ignored -- the second half of P1-36.
#:
#: `GAP_RECORDED`, `EVIDENCE_UNAVAILABLE` and `SESSION_UNVERIFIED` are
#: deliberately **excluded**. They record what was true of a key *at the
#: time of observation*, and P1-27 establishes that a later arrival
#: legitimately supersedes them: a key reported unavailable on Monday and
#: filled on Tuesday leaves a true Monday row that Tuesday's evidence does
#: not re-derive. Requiring their consumption would make correct audit
#: history look contradictory. A verdict about evidence is different -- the
#: same frozen OHLC always implies the same barrier outcome -- so those
#: must still line up exactly.
#:
#: `EVIDENCE_INGESTED`, `ACQUISITION_COVERAGE` and `EVIDENCE_CONFLICT` are
#: consumed by `_restore`/`_admit_coverage`, and `LATE_EVIDENCE_IGNORED` is
#: pure audit.
_MUST_BE_CONSUMED = frozenset(
    {
        ForwardEventType.EVIDENCE_EVALUATED,
        ForwardEventType.TARGET_RESOLVED,
        ForwardEventType.STOP_HIT,
        ForwardEventType.STATE_CHANGED,
        ForwardEventType.EXPIRED,
    }
)


def _validate_consumed_persisted_verdicts(builder: _Builder) -> None:
    """Every persisted verdict must be one the evidence actually produces.

    Run at the end of **both** `rebuild()` and `resolve()` (P1-40). It was
    originally only in `rebuild()`, so a continuation could carry a
    contradictory `TARGET_RESOLVED` forward and keep appending to a stream
    whose authoritative verdict its own evidence denies -- and A11D will
    use continuation almost exclusively.

    Only **pre-existing** rows are checked: a key this call emitted holds
    the `_NOT_STORED` sentinel and is already consumed, so it can never be
    mistaken for a stale persisted row.
    """
    unconsumed = [
        event
        for key, event in builder.persisted.items()
        if event is not None
        and key not in builder.consumed
        and event.event_type in _MUST_BE_CONSUMED
    ]
    if unconsumed:
        raise ForwardTrackingError(
            "the persisted stream contains state-carrying events its own "
            "evidence does not produce: "
            f"{sorted((e.sequence, e.event_type.value) for e in unconsumed)}"
        )


def _verify_persisted(
    stored: ForwardOutcomeEvent | None,
    payload: Mapping[str, object],
    *,
    event_type: ForwardEventType,
    target_level: str | None,
) -> None:
    """Hold a persisted row to the event the evidence re-derives.

    **Payload (P1-36).** The frozen §4.4/§4.4a preimage binds *identity*,
    never the semantic payload, so a matching idempotency key proves only
    that the event exists. A row saying `TARGET_RESOLVED(TP_HIT)` over
    frozen OHLC that implies `SL_HIT` shares its key with the correct
    event, and simply applying the re-derivation would quietly contradict
    the source of truth while claiming to reproduce it. The fix validates
    payload separately from identity rather than widening the preimage,
    which would hide the contradiction instead of surfacing it.

    **Event type (P1-39).** The A11B model does not forbid `target_level`
    or `target_state` from appearing on another event type, so a storable
    row could read `event_type = EVIDENCE_EVALUATED` while carrying the
    idempotency key and the whole target payload the resolver expects for
    `TARGET_RESOLVED`. With the genuine `EVIDENCE_EVALUATED` row present
    under its own key, replay would consume that one, derive
    `TARGET_RESOLVED`, find the masquerading row by the expected key, match
    every compared field and treat it as the resolution -- the append-only
    stream asserting one event type while the derived snapshot acted on
    another. The stored row must therefore **be** the expected event.

    `target_level` is checked exactly, **including the NULL case**: a
    signal-scoped event may not be backed by a target-scoped row. Comparing
    only when the expectation is non-null left that direction open.

    Incidental fields -- the row UUID, `sequence`, `recorded_at` -- are
    never compared; only what the resolver itself derived. Identity is
    still the frozen preimage: it is the lookup key.
    """
    if stored is None:
        return  # emitted by this call, not read from the stream
    if stored.event_type is not event_type:
        raise ForwardTrackingError(
            f"the persisted row under this event's identity is a "
            f"{stored.event_type.value}, not a {event_type.value}; one event "
            "type may never stand in for another"
        )
    if stored.target_level != target_level:
        scope = "signal-scoped" if target_level is None else f"target {target_level!r}"
        raise ForwardTrackingError(
            f"persisted {stored.event_type.value} names target "
            f"{stored.target_level!r}, but this event is {scope}"
        )
    for name, derived in payload.items():
        actual = getattr(stored, name)
        if actual != derived:
            raise ForwardTrackingError(
                f"persisted {stored.event_type.value} disagrees with its own "
                f"evidence on {name}: stored {actual!r}, derived {derived!r}"
            )


class _StreamExhausted(Exception):
    """A replay needed an event the persisted stream does not contain.

    Not an error: it marks exactly where the durable record stops. The
    derived state up to that point is the honest answer, and `resolve()` is
    the function that produces the missing delta.
    """

    def __init__(self, event_type: ForwardEventType) -> None:
        super().__init__(event_type.value)
        self.event_type = event_type


@dataclass
class _Builder:
    """Accumulates **delta** events, numbering `sequence` as it goes.

    An event whose idempotency key is already in the persisted stream is
    dropped rather than returned (P1-27): a continuation must hand the
    caller only what is new, while its *state* effect still applies, which
    is what makes a re-walk of the whole chain safe and makes rebuild
    identical to a live resolve by construction.
    """

    signal: ForwardSignal
    sequence: int
    #: Persisted events indexed by idempotency key (P1-36). A set was not
    #: enough: the frozen preimage binds identity, not payload, so a row
    #: claiming `TARGET_RESOLVED(TP_HIT)` and a re-derivation saying
    #: `SL_HIT` share a key. Matching the key proves the event exists;
    #: it does not prove the stream and the evidence agree.
    persisted: dict[str, ForwardOutcomeEvent] = field(default_factory=dict)
    consumed: set[str] = field(default_factory=set)
    events: list[ForwardOutcomeEvent] = field(default_factory=list)
    #: Replay mode (P1-33): a rebuild may only re-apply what is already
    #: durable. An event the stream does not contain halts the walk via
    #: `_StreamExhausted` instead of being invented, so a rebuild can never
    #: claim uncertainty, a gap or an expiry that was never persisted.
    replay_only: bool = False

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
        stored = self.persisted.get(key)
        if stored is not None:
            _verify_persisted(
                stored,
                payload,
                event_type=event_type,
                target_level=target_level,
            )
            self.consumed.add(key)
            return
        if self.replay_only:
            raise _StreamExhausted(event_type)
        self.persisted[key] = _NOT_STORED
        self.consumed.add(key)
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


def _add(keys: list[datetime], key: datetime) -> None:
    """Append once, preserving order.

    The chain is re-walked on every call, so a key restored from the stream
    would otherwise be recorded twice and a rebuild would stop matching the
    live snapshot it is supposed to reproduce.
    """
    if key not in keys:
        keys.append(key)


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
    conflicts: list[datetime] = field(default_factory=list)
    coverage: tuple[_Coverage, ...] = ()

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


def _validate_stream_causality(
    signal: ForwardSignal, events: Sequence[ForwardOutcomeEvent]
) -> None:
    """Every justified event must have its proof **earlier** in the stream.

    §7.2b freezes that `GAP_RECORDED` is justified by a **prior**
    `ACQUISITION_COVERAGE`. Admitting coverage by scanning the whole
    collection first made that ordering invisible, so

        seq 1: GAP_RECORDED(K0)
        seq 2: ACQUISITION_COVERAGE(watermark > K0)

    replayed as though the gap had been proven -- backwards causality in an
    append-only audit stream, where a later acquisition retroactively
    licensed an earlier certification.

    `EVIDENCE_CONFLICT` carries the same relationship: it means "a differing
    canonical digest arrived for an already-stored key", so it is
    impossible without a lower-sequence `EVIDENCE_INGESTED` for that key
    carrying a *different* digest.

    Pure sequence arithmetic over the persisted rows. No provider access and
    no schema change.
    """
    ordered = sorted(events, key=lambda e: e.sequence)
    for event in ordered:
        if event.event_type is ForwardEventType.GAP_RECORDED:
            key = event.evidence_market_key
            assert key is not None
            earlier = _admit_coverage(
                signal, (e for e in ordered if e.sequence < event.sequence)
            )
            if not any(c.certifies(key) for c in earlier):
                raise ForwardTrackingError(
                    f"GAP_RECORDED at sequence {event.sequence} for "
                    f"{key.isoformat()} has no prior qualifying "
                    "ACQUISITION_COVERAGE; a later acquisition can never "
                    "retroactively certify an earlier gap"
                )
        elif event.event_type is ForwardEventType.EVIDENCE_CONFLICT:
            key = event.evidence_market_key
            assert key is not None
            if not any(
                e.sequence < event.sequence
                and e.event_type is ForwardEventType.EVIDENCE_INGESTED
                and e.evidence_market_key == key
                and e.canonical_evidence_digest
                != event.canonical_evidence_digest
                for e in ordered
            ):
                raise ForwardTrackingError(
                    f"EVIDENCE_CONFLICT at sequence {event.sequence} for "
                    f"{key.isoformat()} has no prior EVIDENCE_INGESTED with a "
                    "different canonical digest, so no evidence can have "
                    "conflicted"
                )


def _restore(
    signal: ForwardSignal, prior_events: Sequence[ForwardOutcomeEvent]
) -> tuple[_Progress, dict[str, ForwardOutcomeEvent], int]:
    """Rehydrate everything a continuation needs from the persisted stream.

    The frozen `EVIDENCE_INGESTED` payload is what makes this possible: a
    bar ingested in an earlier call while a gap blocked progression is
    **reconstructed from its own event** and evaluated later without being
    re-supplied or re-fetched. That is the whole point of persisting the
    payload, and it is why A11D does not have to keep resolver state of its
    own.

    Lifecycle and target states are deliberately **not** copied from the
    stream. The chain is re-walked from `first_admissible_market_key`, so
    they are re-derived; a stale blocker whose key has since been filled
    therefore clears itself instead of blocking the signal forever. The
    audit key lists *are* restored, because a past
    `EVIDENCE_UNAVAILABLE` really happened even once the key arrives.
    """
    _validate_stream_causality(signal, prior_events)
    progress = _initial_progress(signal)
    progress.coverage = _admit_coverage(signal, prior_events)
    persisted: dict[str, ForwardOutcomeEvent] = {}
    highest = 0
    for event in sorted(prior_events, key=lambda e: e.sequence):
        if event.forward_signal_id != signal.forward_signal_id:
            raise ForwardTrackingError("event stream belongs to another signal")
        persisted[event.idempotency_key] = event
        highest = max(highest, event.sequence)
        key = event.evidence_market_key
        kind = event.event_type
        if kind is ForwardEventType.EVIDENCE_INGESTED:
            assert key is not None
            restored = ForwardEvidenceBar(
                market_key=key,
                close_time=_required(event.evidence_close_time, "evidence_close_time"),
                open=_required(event.evidence_open, "evidence_open"),
                high=_required(event.evidence_high, "evidence_high"),
                low=_required(event.evidence_low, "evidence_low"),
                close=_required(event.evidence_close, "evidence_close"),
                provider=_required(event.provider, "provider"),
                data_semantics=_required(event.data_semantics, "data_semantics"),
                provider_as_of=_required(event.provider_as_of, "provider_as_of"),
                canonical_digest=event.canonical_evidence_digest,
            )
            # -- P1-34: a stored bar is not more trusted than a new one ---
            # `ForwardEvidenceBar` cannot know the signal's timeframe, so
            # the own-timeframe relationship was never checked on restore:
            # an M5 signal could evaluate a persisted one-minute bar whose
            # market key happened to be a canonical M5 key. The accepted
            # event shape does not forbid that relationship by itself, so
            # the same boundary runs here before the bar becomes evaluable.
            _require_own_timeframe(signal, restored)
            stored = progress.bars.get(key)
            if stored is not None and stored.canonical_digest != (
                restored.canonical_digest
            ):
                # Two EVIDENCE_INGESTED rows for one key with different
                # canonical evidence. Silently keeping the later one would
                # pick a winner the contract explicitly refuses to pick.
                raise ForwardTrackingError(
                    f"the stored stream holds conflicting evidence for market "
                    f"key {key.isoformat()}: {stored.canonical_digest} vs "
                    f"{restored.canonical_digest}"
                )
            progress.bars[key] = restored
            _add(progress.ingested, key)
        elif kind is ForwardEventType.EVIDENCE_UNAVAILABLE:
            assert key is not None
            _add(progress.unavailable, key)
        elif kind is ForwardEventType.GAP_RECORDED:
            assert key is not None
            _add(progress.certified_gaps, key)
        elif kind is ForwardEventType.SESSION_UNVERIFIED:
            assert key is not None
            _add(progress.session_unverified, key)
        elif kind is ForwardEventType.EVIDENCE_CONFLICT:
            assert key is not None
            progress.conflicts.append(key)
    return progress, persisted, highest + 1


def _required(value, field_name: str):
    if value is None:
        raise ForwardTrackingError(
            f"a stored EVIDENCE_INGESTED row is missing {field_name}; the "
            "frozen payload is what makes an event-only rebuild possible"
        )
    return value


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
        # Emission is the gate: in replay mode an unpersisted transition
        # halts here *before* the state is applied.
        builder.emit(
            ForwardEventType.STATE_CHANGED,
            reference_close_time=reference_close_time,
            discriminator=state.value,
            lifecycle_state=state,
        )
        progress.lifecycle_state = state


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
    _add(progress.evaluated, bar.market_key)  # only once the emit is allowed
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
        builder.emit(
            ForwardEventType.TARGET_RESOLVED,
            target_level=level,
            reference_close_time=bar.close_time,
            target_state=state,
            evidence_market_key=bar.market_key,
            evidence_close_time=bar.close_time,
        )
        stop_hit = stop_hit or hit_stop
        progress.target_states[level] = state
        progress.target_resolution_keys[level] = bar.market_key
    if stop_hit:
        # The stop is shared: one hit terminates the plan.
        builder.emit(
            ForwardEventType.STOP_HIT,
            reference_close_time=bar.close_time,
            evidence_market_key=bar.market_key,
            evidence_close_time=bar.close_time,
        )
        progress.stop_hit_market_key = bar.market_key


def _advance_in_market_order(
    progress: _Progress,
    builder: _Builder,
    signal: ForwardSignal,
    *,
    reference_time: datetime,
    session_family: SessionFamily,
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
        if key in progress.conflicts:
            # Neither copy of disagreeing evidence is evaluated or chosen,
            # so progression stops here. Earlier verdicts stand: they were
            # decided on gap-free, market-ordered evidence.
            progress.open_gap_at = key
            return
        bar = progress.bars.get(key)
        if bar is not None and bar.close_time > signal.expires_at:
            # -- P1-32: the upper causal boundary -----------------------
            # A bar straddling `expires_at`, or opening at or after it, mixes
            # pre- and post-expiry activity. The accepted case is real:
            # crypto SCALPING has a 3h horizon on a 4h H4 bar, so a TP touch
            # inside hour four cannot be dated relative to expiry. v0.1
            # forbids slicing, finer timeframes and tick reconstruction, so
            # the bar simply cannot decide the outcome. It stays ingested and
            # audited; it produces no EVIDENCE_EVALUATED, TARGET_RESOLVED or
            # STOP_HIT. Expiry handling then classifies the horizon.
            return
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
            certifies_gap=any(c.certifies(key) for c in progress.coverage),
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
            _add(progress.session_unverified, key)
        elif disposition is AbsenceDisposition.CERTIFIED_GAP:
            builder.emit(
                ForwardEventType.GAP_RECORDED,
                reference_close_time=close_time,
                evidence_market_key=key,
            )
            _add(progress.certified_gaps, key)
        else:
            builder.emit(
                ForwardEventType.EVIDENCE_UNAVAILABLE,
                reference_close_time=close_time,
                evidence_market_key=key,
            )
            _add(progress.unavailable, key)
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
    # -- P1-30: `EXPIRED` needs the horizon genuinely covered -----------
    # The previous rule accepted "the next owed bar closes after expiry",
    # which is not sufficient: if `expires_at` falls strictly *inside* an
    # own-timeframe bar, the interval between that bar's open and expiry
    # contains unresolved market activity. A11 v0.1 forbids partial-bar
    # slicing, finer-timeframe resolution and tick reconstruction, so that
    # interval cannot be evaluated at all -- and "no complete bar existed
    # before expiry" does not prove TP/SL was never touched in it.
    #
    # The accepted runtime case is real: crypto `SCALPING` has a 3h horizon
    # and `H4` is a 4h bar, so a signal can expire before its first
    # admissible bar ever closes. Claiming `EXPIRED` there would assert
    # complete evidence over three unobserved hours.
    #
    # Frozen for v0.1: `expires_at` must land exactly on the signal's own
    # canonical bar grid, every owed key through it must be behind the
    # pointer, and nothing may be blocking. Anything else is
    # `INSUFFICIENT_DATA`.
    complete = (
        progress.open_gap_at is None
        and on_canonical_grid(signal.expires_at, signal.timeframe)
        and progress.expected_next_market_key >= signal.expires_at
    )
    # With the upper causal boundary in place (P1-32) a plan whose expiry
    # falls inside a bar stops with the pointer still on that bar, so
    # `expected_next_market_key < expires_at` and `complete` is already
    # false -- the two rules agree rather than one patching the other.
    state = (
        ForwardTargetState.EXPIRED if complete else ForwardTargetState.INSUFFICIENT_DATA
    )
    for level in unresolved:
        builder.emit(
            ForwardEventType.TARGET_RESOLVED,
            target_level=level,
            reference_close_time=signal.expires_at,
            target_state=state,
        )
        progress.target_states[level] = state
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
        conflict_keys=tuple(progress.conflicts),
        coverage_watermarks=tuple(c.watermark for c in progress.coverage),
        waiting_for_market_key=progress.waiting_for_market_key,
    )


def resolve(
    signal: ForwardSignal,
    new_bars: Iterable[ForwardEvidenceBar] = (),
    *,
    reference_time: datetime,
    prior_events: Sequence[ForwardOutcomeEvent] = (),
    verified_calendar: Mapping[datetime, VerifiedCalendarState] | None = None,
) -> ForwardResolution:
    """Resolve one sealed plan, continuing from its persisted event stream.

    `prior_events` is the signal's durable stream. It rehydrates the bars
    already ingested, the durable `ACQUISITION_COVERAGE` facts, the audit
    history and the next `sequence`, so a continuation is genuinely
    incremental: a bar ingested while a gap blocked progression is
    evaluated in a later call **from its own stored payload**, and
    `resolve()` returns only the **delta** events. There is no
    caller-supplied sequence; it is derived from the stream.

    The session family is **derived** from the sealed signal (P1-31), and
    the only policy input a caller still supplies is `verified_calendar`,
    which is a genuine external fact rather than a choice about this
    signal's market structure.

    `new_bars` is in **arrival** order, which is deliberately allowed to be
    wrong: ingestion follows it, evaluation does not. Admissibility is
    open-vs-cut for the causal boundary and close-vs-reference for
    closedness -- the two clocks are never mixed, and a bar straddling T0
    is rejected outright rather than sliced.
    """
    _require_utc(reference_time, "reference_time")
    # P1-31: the session family is derived from the sealed signal, never
    # supplied. A caller choosing it could make one signal and one stream
    # produce different verdicts.
    session_family = session_family_for_signal(signal)
    calendar = dict(verified_calendar or {})
    progress, persisted, next_sequence = _restore(signal, prior_events)
    builder = _Builder(
        signal=signal, sequence=next_sequence, persisted=persisted
    )

    for bar in new_bars:
        _require_own_timeframe(signal, bar)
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
            # -- P1-28: fail closed WITHOUT losing the event --------------
            # The conflict is a frozen source-of-truth event, so it is
            # returned for the caller to persist rather than raised away.
            # Neither copy is evaluated, chosen, averaged or overwritten,
            # and the key blocks progression, so an unresolved conflict can
            # only end as INSUFFICIENT_DATA -- never EXPIRED.
            if bar.market_key not in progress.conflicts:
                progress.conflicts.append(bar.market_key)
            builder.emit(
                ForwardEventType.EVIDENCE_CONFLICT,
                reference_close_time=bar.close_time,
                evidence_market_key=bar.market_key,
                # The **incoming** digest: the event that says "a differing
                # canonical digest arrived" has to show what differed. The
                # stored digest is already on this key's EVIDENCE_INGESTED
                # row, so repeating it would make the audit stream announce
                # a conflict while showing only the original.
                canonical_evidence_digest=bar.canonical_digest,
            )
            continue
        progress.bars[bar.market_key] = bar
        _add(progress.ingested, bar.market_key)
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
    _validate_consumed_persisted_verdicts(builder)
    return ForwardResolution(tuple(builder.events), _snapshot(progress))


def _require_own_timeframe(signal: ForwardSignal, bar: ForwardEvidenceBar) -> None:
    """The bar must be an exact canonical bar of the signal's own timeframe.

    Without this an `M5` plan could evaluate a malformed one-minute bar
    whose `market_key` happened to equal the expected `M5` key -- a barrier
    decided by evidence covering a twelfth of the interval it claimed. The
    duration comes from the canonical timeframe (P1-20), never from the
    bar.
    """
    if not on_canonical_grid(bar.market_key, signal.timeframe):
        raise ForwardTrackingError(
            f"{bar.market_key.isoformat()} is off the {signal.timeframe} UTC grid"
        )
    expected = expected_close_time(bar.market_key, signal.timeframe)
    if bar.close_time != expected:
        raise ForwardTrackingError(
            f"a {signal.timeframe} bar opening at {bar.market_key.isoformat()} "
            f"must close at {expected.isoformat()}, not "
            f"{bar.close_time.isoformat()}"
        )


def rebuild(
    signal: ForwardSignal,
    events: Sequence[ForwardOutcomeEvent],
    *,
    reference_time: datetime,
    verified_calendar: Mapping[datetime, VerifiedCalendarState] | None = None,
) -> ForwardTrackingSnapshot:
    """Rebuild derived state from the **persisted stream only**.

    **No provider access and no candle source.** Every verdict rested on
    the frozen evidence payload, so the stream is sufficient; that is what
    the payload requirements exist for.

    **A rebuild never invents durable state (P1-33).** It re-applies what
    the stream contains and stops at the first event the stream does not --
    so a snapshot can never claim an `EVIDENCE_UNAVAILABLE`, `GAP_RECORDED`,
    `SESSION_UNVERIFIED`, `TARGET_RESOLVED`, `EXPIRED` or `STATE_CHANGED`
    that was never recorded. Previously this was `resolve()` with its delta
    discarded, which meant advancing the clock silently fabricated exactly
    those states: a stream ending with `K1` merely not due would, replayed
    later, report uncertainty that no event backed.

    Exactly two things are recomputed from the clock and the policy, because
    neither is ever persisted: `WAITING / NOT_DUE`, which emits no event,
    and expected market closures, which are not evidence. Everything else
    comes from the record.

    When the clock has moved past what the stream covers, `resolve()` is the
    function that returns the missing delta for the caller to persist.
    """
    session_family = session_family_for_signal(signal)
    calendar = dict(verified_calendar or {})
    _require_utc(reference_time, "reference_time")
    progress, persisted, next_sequence = _restore(signal, events)
    builder = _Builder(
        signal=signal,
        sequence=next_sequence,
        persisted=persisted,
        replay_only=True,
    )
    try:
        _advance_in_market_order(
            progress,
            builder,
            signal,
            reference_time=reference_time,
            session_family=session_family,
            verified_calendar=calendar,
        )
        _apply_expiry(progress, builder, signal, reference_time=reference_time)
    except _StreamExhausted:
        # The durable record stops here. The state derived so far is the
        # honest answer; nothing beyond it is asserted.
        pass
    assert builder.events == []  # replay mode emits nothing by construction
    _validate_consumed_persisted_verdicts(builder)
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
