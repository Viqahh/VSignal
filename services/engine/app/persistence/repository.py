"""Thin data-access helpers. Each takes an open ``Connection``; transaction
scope and business rules live in ``service.py``. No raw rows escape this module.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, and_, select

from .enums import SignalEventType
from .models import GenerationRunRecord, SignalEventRecord, SignalRecord
from .schema import generation_runs, signal_events, signals

LIST_LIMIT_DEFAULT = 50
LIST_LIMIT_MAX = 200


def _utc(value: datetime | None) -> datetime | None:
    return None if value is None else value.astimezone(UTC)


def _to_signal_record(row: Any) -> SignalRecord:
    m = row._mapping
    return SignalRecord(
        id=m["id"],
        signal_schema_version=m["signal_schema_version"],
        market=m["market"],
        provider=m["provider"],
        symbol=m["symbol"],
        timeframe=m["timeframe"],
        style=m["style"],
        side=m["side"],
        analysis_open_time=_utc(m["analysis_open_time"]),
        analysis_price=m["analysis_price"],
        entry=m["entry"],
        stop_loss=m["stop_loss"],
        tp1=m["tp1"],
        tp2=m["tp2"],
        tp3=m["tp3"],
        raw_score=m["raw_score"],
        technical_score=m["technical_score"],
        signal_strength=m["signal_strength"],
        confidence=None,
        strategy_version=m["strategy_version"],
        feature_version=m["feature_version"],
        risk_version=m["risk_version"],
        generated_at=_utc(m["generated_at"]),
        market_data_as_of=_utc(m["market_data_as_of"]),
        expires_at=_utc(m["expires_at"]),
        closed_at=_utc(m["closed_at"]),
        status=m["status"],
        contributions=tuple(m["contributions"]),
        quality_reasons=tuple(m["quality_reasons"]),
        risk_reasons=tuple(m["risk_reasons"]),
        generation_run_id=m["generation_run_id"],
        created_at=_utc(m["created_at"]),
        updated_at=_utc(m["updated_at"]),
    )


def _to_event_record(row: Any) -> SignalEventRecord:
    m = row._mapping
    return SignalEventRecord(
        id=m["id"],
        signal_id=m["signal_id"],
        event_type=m["event_type"],
        price=m["price"],
        occurred_at=_utc(m["occurred_at"]),
        event_metadata=dict(m["metadata"]),
        created_at=_utc(m["created_at"]),
    )


def _to_run_record(row: Any) -> GenerationRunRecord:
    m = row._mapping
    return GenerationRunRecord(
        id=m["id"],
        provider=m["provider"],
        market=m["market"],
        symbol=m["symbol"],
        timeframe=m["timeframe"],
        data_as_of=_utc(m["data_as_of"]),
        strategy_version=m["strategy_version"],
        feature_version=m["feature_version"],
        risk_version=m["risk_version"],
        result=m["result"],
        error_code=m["error_code"],
        duration_ms=m["duration_ms"],
        signal_id=m["signal_id"],
        created_at=_utc(m["created_at"]),
    )


# --------------------------------------------------------------------------- #
# signals
# --------------------------------------------------------------------------- #

def insert_signal(conn: Connection, values: dict) -> SignalRecord:
    row = conn.execute(signals.insert().returning(*signals.c).values(**values)).one()
    return _to_signal_record(row)


def get_signal(conn: Connection, signal_id: UUID) -> SignalRecord | None:
    row = conn.execute(select(signals).where(signals.c.id == signal_id)).one_or_none()
    return None if row is None else _to_signal_record(row)


def get_signal_for_update(conn: Connection, signal_id: UUID) -> SignalRecord | None:
    row = conn.execute(
        select(signals).where(signals.c.id == signal_id).with_for_update()
    ).one_or_none()
    return None if row is None else _to_signal_record(row)


def find_signal_by_identity(
    conn: Connection,
    *,
    symbol: str,
    timeframe: str,
    analysis_open_time: datetime,
    strategy_version: str,
    feature_version: str,
    risk_version: str,
) -> SignalRecord | None:
    row = conn.execute(
        select(signals).where(
            and_(
                signals.c.symbol == symbol,
                signals.c.timeframe == timeframe,
                signals.c.analysis_open_time == analysis_open_time,
                signals.c.strategy_version == strategy_version,
                signals.c.feature_version == feature_version,
                signals.c.risk_version == risk_version,
            )
        )
    ).one_or_none()
    return None if row is None else _to_signal_record(row)


def update_signal_status(
    conn: Connection, signal_id: UUID, *, status: str, closed_at: datetime | None
) -> None:
    conn.execute(
        signals.update()
        .where(signals.c.id == signal_id)
        .values(status=status, closed_at=closed_at, updated_at=datetime.now(tz=UTC))
    )


def list_signals(
    conn: Connection,
    *,
    symbol: str | None = None,
    timeframe: str | None = None,
    side: str | None = None,
    status: str | None = None,
    limit: int = LIST_LIMIT_DEFAULT,
    offset: int = 0,
) -> list[SignalRecord]:
    limit = max(1, min(limit, LIST_LIMIT_MAX))
    offset = max(0, offset)
    stmt = select(signals)
    if symbol is not None:
        stmt = stmt.where(signals.c.symbol == symbol)
    if timeframe is not None:
        stmt = stmt.where(signals.c.timeframe == timeframe)
    if side is not None:
        stmt = stmt.where(signals.c.side == side)
    if status is not None:
        stmt = stmt.where(signals.c.status == status)
    stmt = stmt.order_by(signals.c.generated_at.desc(), signals.c.id.desc())
    stmt = stmt.limit(limit).offset(offset)
    return [_to_signal_record(r) for r in conn.execute(stmt)]


# --------------------------------------------------------------------------- #
# signal_events
# --------------------------------------------------------------------------- #

def insert_event(conn: Connection, values: dict) -> SignalEventRecord:
    row = conn.execute(
        signal_events.insert().returning(*signal_events.c).values(**values)
    ).one()
    return _to_event_record(row)


def get_event(
    conn: Connection, signal_id: UUID, event_type: SignalEventType
) -> SignalEventRecord | None:
    row = conn.execute(
        select(signal_events).where(
            and_(
                signal_events.c.signal_id == signal_id,
                signal_events.c.event_type == str(event_type),
            )
        )
    ).one_or_none()
    return None if row is None else _to_event_record(row)


def get_events(conn: Connection, signal_id: UUID) -> list[SignalEventRecord]:
    rows = conn.execute(
        select(signal_events)
        .where(signal_events.c.signal_id == signal_id)
        .order_by(signal_events.c.occurred_at.asc(), signal_events.c.created_at.asc())
    )
    return [_to_event_record(r) for r in rows]


def latest_event_time(conn: Connection, signal_id: UUID) -> datetime | None:
    value = conn.execute(
        select(signal_events.c.occurred_at)
        .where(signal_events.c.signal_id == signal_id)
        .order_by(signal_events.c.occurred_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    return _utc(value)


# --------------------------------------------------------------------------- #
# generation_runs
# --------------------------------------------------------------------------- #

def insert_generation_run(conn: Connection, values: dict) -> GenerationRunRecord:
    row = conn.execute(
        generation_runs.insert().returning(*generation_runs.c).values(**values)
    ).one()
    return _to_run_record(row)


def get_generation_run(conn: Connection, run_id: UUID) -> GenerationRunRecord | None:
    row = conn.execute(
        select(generation_runs).where(generation_runs.c.id == run_id)
    ).one_or_none()
    return None if row is None else _to_run_record(row)


def signal_price_fields(record: SignalRecord) -> dict[str, Decimal]:
    """Material price fields used for idempotent-retry equivalence checks."""
    return {
        "analysis_price": record.analysis_price,
        "entry": record.entry,
        "stop_loss": record.stop_loss,
        "tp1": record.tp1,
        "tp2": record.tp2,
        "tp3": record.tp3,
    }
