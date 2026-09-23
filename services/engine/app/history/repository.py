"""Thin data-access helpers for `history_entries` / `history_note_revisions`.

Each function takes an open `Connection`; transaction scope and business
rules (idempotency semantics, capture verification, ownership checks)
live in `service.py`. No raw row/exception ever escapes this module —
callers see plain dicts (`row._mapping`) or `None`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, and_, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert

from .schema import history_entries, history_note_revisions


def _utc(value: datetime | None) -> datetime | None:
    return None if value is None else value.astimezone(UTC)


def _entry_row_to_dict(row: Any) -> dict[str, Any]:
    m = row._mapping
    return {
        "id": m["id"],
        "owner_key": m["owner_key"],
        "history_schema_version": m["history_schema_version"],
        "artifact_type": m["artifact_type"],
        "artifact_contract_version": m["artifact_contract_version"],
        "symbol": m["symbol"],
        "timeframe": m["timeframe"],
        "analysis_open_time": _utc(m["analysis_open_time"]),
        "market_data_as_of": _utc(m["market_data_as_of"]),
        "market_data_provider": m["market_data_provider"],
        "data_observation": m["data_observation"],
        "technical_bias": m["technical_bias"],
        "feature_version": m["feature_version"],
        "strategy_version": m["strategy_version"],
        "risk_version": m["risk_version"],
        "risk_status": m["risk_status"],
        "artifact_status": m["artifact_status"],
        "reconciliation_classification": m["reconciliation_classification"],
        "image_digest": m["image_digest"],
        "payload_json": m["payload_json"],
        "payload_digest": m["payload_digest"],
        "idempotency_key": m["idempotency_key"],
        "saved_at": _utc(m["saved_at"]),
    }


def insert_history_entry(conn: Connection, values: dict[str, Any]) -> dict[str, Any] | None:
    """Insert a new entry; on a conflicting `(owner_key, idempotency_key)`
    pair, does nothing and returns `None` (the caller then looks up the
    existing row to decide idempotent-replay vs. conflict)."""
    stmt = (
        pg_insert(history_entries)
        .values(**values)
        .on_conflict_do_nothing(
            index_elements=["owner_key", "idempotency_key"],
        )
        .returning(*history_entries.c)
    )
    row = conn.execute(stmt).one_or_none()
    return None if row is None else _entry_row_to_dict(row)


def find_entry_by_idempotency_key(
    conn: Connection, *, owner_key: str, idempotency_key: UUID
) -> dict[str, Any] | None:
    stmt = select(history_entries).where(
        and_(
            history_entries.c.owner_key == owner_key,
            history_entries.c.idempotency_key == idempotency_key,
        )
    )
    row = conn.execute(stmt).one_or_none()
    return None if row is None else _entry_row_to_dict(row)


def find_entry_by_id_owner(
    conn: Connection, *, entry_id: UUID, owner_key: str
) -> dict[str, Any] | None:
    stmt = select(history_entries).where(
        and_(history_entries.c.id == entry_id, history_entries.c.owner_key == owner_key)
    )
    row = conn.execute(stmt).one_or_none()
    return None if row is None else _entry_row_to_dict(row)


def lock_entry_for_update(
    conn: Connection, *, entry_id: UUID, owner_key: str
) -> dict[str, Any] | None:
    """`SELECT ... FOR UPDATE` on the owned entry row — used to serialize
    concurrent note-revision writers targeting the same entry. Returns
    `None` (no lock taken) if the entry does not exist or belongs to a
    different owner."""
    stmt = (
        select(history_entries)
        .where(and_(history_entries.c.id == entry_id, history_entries.c.owner_key == owner_key))
        .with_for_update()
    )
    row = conn.execute(stmt).one_or_none()
    return None if row is None else _entry_row_to_dict(row)


def list_entries(
    conn: Connection,
    *,
    owner_key: str,
    symbol: str | None,
    timeframe: str | None,
    artifact_type: str | None,
    before: tuple[datetime, UUID] | None,
    limit: int,
) -> list[dict[str, Any]]:
    """Keyset page ordered `saved_at DESC, id DESC`. `before`, when given,
    restricts to rows strictly after that cursor position in this
    ordering (i.e. the next page)."""
    conditions = [history_entries.c.owner_key == owner_key]
    if symbol is not None:
        conditions.append(history_entries.c.symbol == symbol)
    if timeframe is not None:
        conditions.append(history_entries.c.timeframe == timeframe)
    if artifact_type is not None:
        conditions.append(history_entries.c.artifact_type == artifact_type)
    if before is not None:
        saved_at, entry_id = before
        conditions.append(
            tuple_(history_entries.c.saved_at, history_entries.c.id) < tuple_(saved_at, entry_id)
        )
    stmt = (
        select(history_entries)
        .where(and_(*conditions))
        .order_by(history_entries.c.saved_at.desc(), history_entries.c.id.desc())
        .limit(limit)
    )
    return [_entry_row_to_dict(row) for row in conn.execute(stmt)]


def _note_row_to_dict(row: Any) -> dict[str, Any]:
    m = row._mapping
    return {
        "id": m["id"],
        "entry_id": m["entry_id"],
        "owner_key": m["owner_key"],
        "revision": m["revision"],
        "base_revision": m["base_revision"],
        "note_text": m["note_text"],
        "idempotency_key": m["idempotency_key"],
        "created_at": _utc(m["created_at"]),
    }


def latest_note_revision(conn: Connection, *, entry_id: UUID) -> dict[str, Any] | None:
    stmt = (
        select(history_note_revisions)
        .where(history_note_revisions.c.entry_id == entry_id)
        .order_by(history_note_revisions.c.revision.desc())
        .limit(1)
    )
    row = conn.execute(stmt).one_or_none()
    return None if row is None else _note_row_to_dict(row)


def latest_note_revision_number(conn: Connection, *, entry_id: UUID) -> int:
    stmt = select(func.max(history_note_revisions.c.revision)).where(
        history_note_revisions.c.entry_id == entry_id
    )
    value = conn.execute(stmt).scalar_one()
    return 0 if value is None else int(value)


def find_note_by_idempotency_key(
    conn: Connection, *, entry_id: UUID, idempotency_key: UUID
) -> dict[str, Any] | None:
    stmt = select(history_note_revisions).where(
        and_(
            history_note_revisions.c.entry_id == entry_id,
            history_note_revisions.c.idempotency_key == idempotency_key,
        )
    )
    row = conn.execute(stmt).one_or_none()
    return None if row is None else _note_row_to_dict(row)


def insert_note_revision(conn: Connection, values: dict[str, Any]) -> dict[str, Any]:
    stmt = pg_insert(history_note_revisions).values(**values).returning(*history_note_revisions.c)
    row = conn.execute(stmt).one()
    return _note_row_to_dict(row)
