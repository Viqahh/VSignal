"""`advance_forward_signal()` — one controlled ingestion cycle.

**No scheduler, no worker, no polling loop.** A11D exposes a callable that
advances exactly one signal by exactly one acquisition attempt, so A11E can
drive a controlled smoke later and nothing drives itself now.

Causal ordering is the whole point of the orchestration (P1-37): a
`GAP_RECORDED` must be justified by a **prior** `ACQUISITION_COVERAGE`, so
the coverage event is appended *first* and then handed to the accepted A11C
resolver as part of `prior_events`. The resolver is never called with an
in-memory watermark that no durable event represents.

The provider call happens **outside** the database transaction, so no
network round trip is made while holding the signal row lock -- and when
the owed market key is not due yet, **no provider call happens at all**.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import Connection

from .. import repository as repo
from ..domain import ForwardEventType, ForwardTrackingError
from ..models import ForwardOutcomeEvent, ForwardSignal
from ..policy import expected_close_time
from ..resolver import ForwardResolution, rebuild, resolve
from .acquisition import AcquisitionOutcome

__all__ = ["IngestionResult", "advance_forward_signal"]


@dataclass(frozen=True)
class IngestionResult:
    signal_id: str
    #: `None` when **no provider call was made at all** because the owed
    #: market key is not due yet (A11C `WAITING / NOT_DUE`). A non-call is
    #: not modelled as a failed acquisition: there is no
    #: `acquisition_request_id`, no `failure`, and no fabricated provider
    #: instant to report.
    acquisition: AcquisitionOutcome | None
    coverage_recorded: bool
    events_appended: int
    resolution: ForwardResolution

    @property
    def provider_called(self) -> bool:
        """Whether a real outbound provider call was actually issued.

        `acquisition is not None` is not the same question: a cross-asset
        capability rejection produces an outcome -- the accepted
        fail-closed `EVIDENCE_UNAVAILABLE` path -- without touching a
        transport. The `acquisition_request_id` is minted only immediately
        before a real call, so its presence is the honest test, and a call
        that was issued and then failed still counts as one.
        """
        return (
            self.acquisition is not None
            and self.acquisition.acquisition_request_id is not None
        )


def _load(conn: Connection, forward_signal_id: str) -> tuple[ForwardSignal, list]:
    row = repo.find_signal(conn, forward_signal_id=forward_signal_id)
    if row is None:
        raise ForwardTrackingError(f"no sealed signal {forward_signal_id}")
    signal = ForwardSignal(**{k: v for k, v in row.items() if k != "recorded_at"})
    events = [
        ForwardOutcomeEvent(**{k: v for k, v in event.items() if k != "recorded_at"})
        for event in repo.list_events(conn, forward_signal_id=forward_signal_id)
    ]
    return signal, events


def _coverage_event(
    signal: ForwardSignal, outcome: AcquisitionOutcome
) -> ForwardOutcomeEvent | None:
    """A durable coverage fact, or `None` when nothing was proven.

    Only a **successful** acquisition that knows its real request scope and
    proves a canonical watermark qualifies. Timeout, rate limit, auth
    failure, malformed payload, unavailable service, an empty response, and
    every count-only adapter that cannot name the canonical key interval it
    actually requested all produce `None`, so coverage can never advance
    without evidence and the resolver ends at `EVIDENCE_UNAVAILABLE`
    instead. Bars acquired alongside a `None` here are still ingested with
    their provenance; they simply certify no absence.

    The window persisted here is the **actual normalized provider-request
    range**, exactly as A11A/A11C froze these fields -- never the desired
    range, and never the observed response span.
    """
    if not outcome.proves_coverage:
        return None
    return ForwardOutcomeEvent(
        id=uuid4(),
        forward_signal_id=signal.forward_signal_id,
        sequence=1,  # reallocated by the repository under the row lock
        event_type=ForwardEventType.ACQUISITION_COVERAGE,
        acquisition_request_id=outcome.acquisition_request_id,
        requested_timeframe=outcome.requested_timeframe,
        requested_window_start=outcome.requested_window_start,
        requested_window_end=outcome.requested_window_end,
        coverage_watermark=outcome.coverage_watermark,
        provider=outcome.provider,
        provider_as_of=outcome.provider_as_of,
        data_semantics=outcome.data_semantics,
        idempotency_key=_coverage_key(signal, outcome),
    )


def _coverage_key(signal: ForwardSignal, outcome: AcquisitionOutcome) -> str:
    """One coverage row per **acquisition**, per the frozen §7.2b wording.

    Bound to the server-owned `acquisition_request_id`, minted once
    immediately before each real provider call. Keying on the result
    instead -- provider, window and watermark -- collapsed two genuinely
    distinct successful acquisitions that happened to return the same bars
    into one row, losing the audit fact that a second acquisition occurred.

    Retrying the *persistence* of one outcome reuses that outcome and
    therefore its id, so a retry stays a no-op.
    """
    import hashlib

    assert outcome.acquisition_request_id is not None
    parts = (
        signal.forward_signal_id,
        ForwardEventType.ACQUISITION_COVERAGE.value,
        outcome.acquisition_request_id,
    )
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def advance_forward_signal(
    *,
    forward_signal_id: str,
    begin: Callable[[], object],
    acquisition,
    reference_time: datetime | None = None,
    verified_calendar=None,
) -> IngestionResult:
    """Acquire once, then resolve, for one sealed signal.

    `begin` is the caller's transaction factory -- the accepted
    `get_engine().begin` -- so no second engine is created and the existing
    per-request connection pattern is reused.

    Two transactions on purpose. The first only *reads* the signal and its
    stream, to compute the next needed market-time range; the provider call
    then happens with no lock held; the second does the whole durable write
    atomically, re-reading under the signal-row `FOR UPDATE` lock that A11B
    already uses for gapless sequencing.

    One short-circuit between them: if that first rebuild answers
    `WAITING / NOT_DUE`, this returns after the read with no provider call
    and no second transaction, so polling early is a genuine no-op.
    """
    now = reference_time or datetime.now(tz=UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ForwardTrackingError("reference_time must be timezone-aware")

    with begin() as conn:
        signal, events = _load(conn, forward_signal_id)
        snapshot = rebuild(
            signal, events, reference_time=now, verified_calendar=verified_calendar
        )
        next_key = snapshot.expected_next_market_key

    if expected_close_time(next_key, signal.timeframe) > now:
        # -- the owed key is not due: no provider call at all ------------
        # The owed key's canonical close is still in the future, so no
        # evidence can exist for it yet. Asking anyway would contradict
        # `WAITING / NOT_DUE`, spend provider quota before evidence could
        # exist, add avoidable rate-limit pressure, and let an A11E poll a
        # minute before bar close make a request that cannot advance state.
        #
        # **The condition is "not due", not "`waiting_for_market_key` is
        # set".** They coincide for a live signal -- A11C sets that field
        # from exactly this predicate in `classify_absence()` -- but not
        # for a **terminal** one: the resolver stops at a terminal state
        # before it classifies the next key, so it reports no waiting key
        # even though `expected_next_market_key` has already advanced past
        # the bar that resolved the signal. Re-polling a signal at the very
        # instant it resolved then fell through to `_window()` and raised,
        # turning a harmless duplicate poll into an error. The predicate
        # below is the same one `classify_absence()` and `_window()` use,
        # so there is one rule, and the exact close instant is due --
        # which is what keeps a genuinely due late bar on the normal path.
        #
        # This is **not** a failed acquisition: no `acquisition_request_id`
        # is minted, because none was ever needed, and `failure` stays
        # `None` because nothing failed. No coverage, no evidence event, no
        # lifecycle event, and no second transaction. The `WAITING`
        # result stays ephemeral and unpersisted, exactly as A11C requires.
        return IngestionResult(
            signal_id=forward_signal_id,
            acquisition=None,
            coverage_recorded=False,
            events_appended=0,
            resolution=ForwardResolution(events=(), snapshot=snapshot),
        )

    # -- provider call: outside any transaction, no lock held -------------
    outcome = acquisition.acquire(
        signal, next_market_key=next_key, reference_time=now
    )

    with begin() as conn:
        # -- lock FIRST, then read (P1-2) --------------------------------
        # `append_event()` locks this row too, but only at append time. A
        # writer that read the stream before taking the lock would resolve
        # against a stale stream: two cycles could each read the same prior
        # events, and the second would treat its bar as new evidence rather
        # than seeing the first's persisted bar and deriving
        # EVIDENCE_CONFLICT.
        repo.lock_signal_for_update(conn, forward_signal_id=forward_signal_id)
        signal, events = _load(conn, forward_signal_id)
        coverage = _coverage_event(signal, outcome)
        appended = 0
        if coverage is not None:
            # Appended FIRST so the certification it justifies is already
            # durable and lower-sequence when the resolver runs (P1-37).
            stored = repo.append_event(conn, coverage, assign_sequence=True)
            if stored is not None:
                appended += 1
                events.append(
                    ForwardOutcomeEvent(
                        **{k: v for k, v in stored.items() if k != "recorded_at"}
                    )
                )
        resolution = resolve(
            signal,
            outcome.bars,
            reference_time=now,
            prior_events=events,
            verified_calendar=verified_calendar,
        )
        for event in resolution.events:
            if repo.append_event(conn, event, assign_sequence=True) is not None:
                appended += 1

    return IngestionResult(
        signal_id=forward_signal_id,
        acquisition=outcome,
        coverage_recorded=coverage is not None,
        events_appended=appended,
        resolution=resolution,
    )
