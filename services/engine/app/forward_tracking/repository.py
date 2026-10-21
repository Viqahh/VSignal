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

from .schema import (
    forward_decision_opportunities,
    forward_outcome_events,
    forward_signals,
)


def record_opportunity(conn: Connection, values: dict[str, Any]) -> dict[str, Any]:
    """Insert one decision opportunity, or return the existing row.

    `ON CONFLICT DO NOTHING` on the identity primary key: a retry over the
    same preimage is a no-op, so the population counts unique decision slots
    rather than requests.
    """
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


def seal_signal(conn: Connection, values: dict[str, Any]) -> dict[str, Any] | None:
    """Seal one immutable plan, or return `None` if the identity exists.

    Conflict is handled on the primary key only. A **different** plan for an
    already-sealed `tracking_slot_key` deliberately raises the UNIQUE
    violation instead: the first sealed plan wins, and a re-analysis of the
    same slot must be refused for tracking rather than silently replacing it.
    """
    stmt = (
        pg_insert(forward_signals)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["forward_signal_id"])
        .returning(*forward_signals.c)
    )
    row = conn.execute(stmt).mappings().first()
    return dict(row) if row else None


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


def append_event(conn: Connection, values: dict[str, Any]) -> dict[str, Any] | None:
    """Append one event, or return `None` when it was already recorded.

    Idempotency is on `(forward_signal_id, idempotency_key)`, so
    re-processing the same evidence is a no-op. The `(forward_signal_id,
    sequence)` UNIQUE is left to raise: two writers claiming one sequence
    number is a real conflict for the caller to retry, not something to
    swallow.
    """
    stmt = (
        pg_insert(forward_outcome_events)
        .values(**values)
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
