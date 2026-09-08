"""Immutable typed read models returned by the persistence layer.

Raw SQLAlchemy rows never leak past the repository. UUIDs are ``uuid.UUID``,
prices are ``Decimal``, datetimes are timezone-aware UTC.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from .enums import GenerationResult, SignalEventType, SignalSide, SignalStatus


class SignalRecord(BaseModel):
    model_config = {"frozen": True}

    id: UUID
    signal_schema_version: str
    market: str
    provider: str
    symbol: str
    timeframe: str
    style: str
    side: SignalSide

    analysis_open_time: datetime
    analysis_price: Decimal

    entry: Decimal
    stop_loss: Decimal
    tp1: Decimal
    tp2: Decimal
    tp3: Decimal

    raw_score: int | None
    technical_score: int | None
    signal_strength: int | None
    confidence: None

    strategy_version: str
    feature_version: str
    risk_version: str

    generated_at: datetime
    market_data_as_of: datetime
    expires_at: datetime
    closed_at: datetime | None

    status: SignalStatus

    contributions: tuple[dict, ...]
    quality_reasons: tuple[str, ...]
    risk_reasons: tuple[str, ...]

    generation_run_id: UUID | None
    created_at: datetime
    updated_at: datetime


class SignalEventRecord(BaseModel):
    model_config = {"frozen": True}

    id: UUID
    signal_id: UUID
    event_type: SignalEventType
    price: Decimal | None
    occurred_at: datetime
    event_metadata: dict
    created_at: datetime


class GenerationRunRecord(BaseModel):
    model_config = {"frozen": True}

    id: UUID
    provider: str
    market: str
    symbol: str
    timeframe: str
    data_as_of: datetime
    strategy_version: str
    feature_version: str
    risk_version: str
    result: GenerationResult
    error_code: str | None
    duration_ms: int
    signal_id: UUID | None
    created_at: datetime


class PersistedGenerationResult(BaseModel):
    model_config = {"frozen": True}

    generation_run: GenerationRunRecord
    signal: SignalRecord | None
    #: True when this call created the signals row; False for an idempotent reuse
    #: and for NO_TRADE.
    created_signal: bool
