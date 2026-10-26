"""A11B persistence seam. Pure SQL over an open `Connection`.

Follows `app/history/repository.py`: each function takes a connection, and
transaction scope belongs to the caller. No provider, network, resolver or
lifecycle logic lives here -- A11B stores records and nothing else.

Idempotency is the theme. A retried seal, a concurrent duplicate request and
a replayed event must each collapse to the row that already exists rather
than creating a second one, because the forward decision population A12 will
later read must not be inflated by HTTP or worker behaviour.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from .domain import ForwardTrackingError, OpportunityDisposition
from .identity import tracking_slot_key
from .models import (
    ForwardDecisionOpportunity,
    ForwardOutcomeEvent,
    ForwardSignal,
)
from .schema import (
    forward_decision_opportunities,
    forward_outcome_events,
    forward_signals,
)


def _values(record: Any) -> dict[str, Any]:
    """Dump a validated record to column values.

    Writes take **validated models**, never raw dictionaries. The models
    recompute every identity digest from the row's own fields, so a caller
    cannot store a well-shaped but unrelated 64-hex id, a slot key that does
    not match the decision slot, a geometry inconsistent with its level
    list, or an anchor_value inconsistent with its anchor. Accepting
    `dict[str, Any]` here made that trust boundary bypassable, which
    defeated the one responsibility this slice has.
    """
    data = record.model_dump()
    for key, value in list(data.items()):
        if hasattr(value, "value"):  # StrEnum -> its string
            data[key] = value.value
    return data



#: The immutable facts an opportunity and its tracked signal describe about
#: the *same* decision. A plain FK proves only that the referenced signal
#: exists, so a BTC opportunity pointing at a valid ETH signal satisfied it
#: (P1-22) -- and that link is what A12 will later read to attribute an
#: outcome back to the decision population.
_SHARED_WITH_SIGNAL = (
    "surface",
    "analysis_contract_version",
    "asset_family",
    "instrument",
    "timeframe",
    "data_shape",
    "trading_style",
    "requested_strategy_family",
    "selected_strategy_family",
    "direction",
    "analysis_bar_open_time",
    "analysis_bar_close_time",
    "feature_version",
    "strategy_version",
    "router_version",
    "risk_version",
)


def _require_matching_signal(
    conn: Connection, record: ForwardDecisionOpportunity
) -> None:
    """Fail closed unless the referenced signal is *this* decision's.

    Checked against the stored row rather than the caller's claim, and
    before the insert, so a mismatched link is never durable. The slot key
    comparison is the decisive one -- it is the signal's own notion of which
    decision slot it sealed -- and the field-by-field check is kept because
    it names *which* fact disagreed instead of only that a digest differed.
    """
    signal = find_signal(conn, forward_signal_id=record.forward_signal_id or "")
    if signal is None:
        raise ForwardTrackingError(
            f"no sealed signal {record.forward_signal_id} for this opportunity"
        )
    values = _values(record)
    disagreed = [
        field
        for field in _SHARED_WITH_SIGNAL
        if values[field] != signal[field]
    ]
    if disagreed:
        raise ForwardTrackingError(
            f"opportunity {record.forward_opportunity_id} references signal "
            f"{record.forward_signal_id}, which describes a different "
            f"decision: {disagreed}"
        )
    assert record.analysis_bar_open_time is not None  # BAR_OPEN_UTC anchor
    expected_slot = tracking_slot_key(
        asset_family=record.asset_family,
        instrument=record.instrument,
        timeframe=record.timeframe or "",
        trading_style=record.trading_style,
        requested_strategy_family=record.requested_strategy_family,
        analysis_bar_open_time=record.analysis_bar_open_time,
    )
    if signal["tracking_slot_key"] != expected_slot:
        raise ForwardTrackingError(
            f"signal {record.forward_signal_id} sealed a different decision "
            "slot than this opportunity"
        )


def record_opportunity(
    conn: Connection, record: ForwardDecisionOpportunity
) -> dict[str, Any]:
    """Insert one decision opportunity, or return the existing row.

    `ON CONFLICT DO NOTHING` on the identity primary key: a retry over the
    same preimage is a no-op, so the population counts unique decision slots
    rather than requests.

    A `TRACKED_SIGNAL` row is additionally proved to reference *its own*
    signal (P1-22), not merely an existing one.
    """
    if record.disposition is OpportunityDisposition.TRACKED_SIGNAL:
        _require_matching_signal(conn, record)
    values = _values(record)
    stmt = (
        pg_insert(forward_decision_opportunities)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["forward_opportunity_id"])
        .returning(*forward_decision_opportunities.c)
    )
    row = conn.execute(stmt).mappings().first()
    if row is not None:
        return dict(row)
    existing = find_opportunity(
        conn, forward_opportunity_id=values["forward_opportunity_id"]
    )
    assert existing is not None  # the conflict proves it exists
    return existing


def find_opportunity(
    conn: Connection, *, forward_opportunity_id: str
) -> dict[str, Any] | None:
    row = (
        conn.execute(
            select(forward_decision_opportunities).where(
                forward_decision_opportunities.c.forward_opportunity_id
                == forward_opportunity_id
            )
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def seal_signal(conn: Connection, record: ForwardSignal) -> dict[str, Any] | None:
    """Seal one immutable plan, or return `None` if the identity exists.

    Conflict is handled on the primary key only. A **different** plan for an
    already-sealed `tracking_slot_key` deliberately raises the UNIQUE
    violation instead: the first sealed plan wins, and a re-analysis of the
    same slot must be refused for tracking rather than silently replacing it.
    """
    stmt = (
        pg_insert(forward_signals)
        .values(**_values(record))
        .on_conflict_do_nothing(index_elements=["forward_signal_id"])
        .returning(*forward_signals.c)
    )
    row = conn.execute(stmt).mappings().first()
    return dict(row) if row else None


def lock_signal_for_update(conn: Connection, *, forward_signal_id: str) -> str:
    """Take the signal row lock **before** anything is read.

    `append_event()` already locks this row, but it does so at append time.
    A writer that read the event stream earlier in the same transaction
    would then resolve against a stale stream: two ingestion cycles could
    each read the same prior events, and the second would treat its bar as
    new evidence instead of seeing the first's persisted bar and deriving
    `EVIDENCE_CONFLICT` -- a gapless sequence over a semantically wrong
    stream.

    Reuses the existing `forward_signals` row lock; there is no second
    locking architecture.
    """
    locked = conn.execute(
        select(forward_signals.c.forward_signal_id)
        .where(forward_signals.c.forward_signal_id == forward_signal_id)
        .with_for_update()
    ).scalar()
    if locked is None:
        raise ForwardTrackingError(f"no sealed signal {forward_signal_id} to lock")
    return str(locked)


def find_signal(conn: Connection, *, forward_signal_id: str) -> dict[str, Any] | None:
    row = (
        conn.execute(
            select(forward_signals).where(
                forward_signals.c.forward_signal_id == forward_signal_id
            )
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def find_signal_by_slot(
    conn: Connection, *, tracking_slot_key: str
) -> dict[str, Any] | None:
    row = (
        conn.execute(
            select(forward_signals).where(
                forward_signals.c.tracking_slot_key == tracking_slot_key
            )
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def append_event(
    conn: Connection, record: ForwardOutcomeEvent, *, assign_sequence: bool = False
) -> dict[str, Any] | None:
    """Append one event gaplessly, or return `None` if already recorded.

    The signal row is locked `FOR UPDATE` first, which serialises every
    writer for that signal. Within the lock the next sequence is read and
    either allocated (`assign_sequence=True`) or the supplied one is checked
    against it exactly. Without this, `sequence=3` could be a signal's first
    event, leaving a permanent hole in a stream the contract calls gapless
    and A11C must replay in order.

    Idempotency is on `(forward_signal_id, idempotency_key)`, so replaying
    an existing event stays a no-op -- checked *before* the sequence rule,
    since a replay must not be rejected for proposing an already-used
    number.
    """
    locked = conn.execute(
        select(forward_signals.c.forward_signal_id)
        .where(forward_signals.c.forward_signal_id == record.forward_signal_id)
        .with_for_update()
    ).scalar()
    if locked is None:
        raise ForwardTrackingError(
            f"no sealed signal {record.forward_signal_id} to append to"
        )

    existing = conn.execute(
        select(forward_outcome_events)
        .where(forward_outcome_events.c.forward_signal_id == record.forward_signal_id)
        .where(forward_outcome_events.c.idempotency_key == record.idempotency_key)
    ).mappings().first()
    if existing is not None:
        return None

    expected = next_sequence(conn, forward_signal_id=record.forward_signal_id)
    if assign_sequence:
        record = record.model_copy(update={"sequence": expected})
    elif record.sequence != expected:
        raise ForwardTrackingError(
            f"sequence must be exactly {expected} for this signal, not "
            f"{record.sequence}: the event stream is gapless"
        )

    stmt = (
        pg_insert(forward_outcome_events)
        .values(**_values(record))
        .on_conflict_do_nothing(
            index_elements=["forward_signal_id", "idempotency_key"]
        )
        .returning(*forward_outcome_events.c)
    )
    row = conn.execute(stmt).mappings().first()
    return dict(row) if row else None


def list_events(conn: Connection, *, forward_signal_id: str) -> list[dict[str, Any]]:
    """Every event for one signal in `sequence` order.

    Market order lives in the evidence keys; `sequence` is arrival order.
    A11C reads this to rebuild a lifecycle with no provider access.
    """
    rows = conn.execute(
        select(forward_outcome_events)
        .where(forward_outcome_events.c.forward_signal_id == forward_signal_id)
        .order_by(forward_outcome_events.c.sequence)
    ).mappings()
    return [dict(row) for row in rows]


def next_sequence(conn: Connection, *, forward_signal_id: str) -> int:
    """The next arrival slot for this signal, starting at 1."""
    current = conn.execute(
        select(forward_outcome_events.c.sequence)
        .where(forward_outcome_events.c.forward_signal_id == forward_signal_id)
        .order_by(forward_outcome_events.c.sequence.desc())
        .limit(1)
    ).scalar()
    return 1 if current is None else int(current) + 1
