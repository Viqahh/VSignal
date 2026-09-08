"""SQLAlchemy Core table definitions for the query layer.

The **authoritative** schema is the Alembic migration
(`alembic/versions/0001_phase6_initial.py`); this module mirrors it for
``SELECT`` / ``INSERT`` / ``UPDATE`` statements. A schema-consistency
integration test checks the migrated database against these definitions.

Price columns are ``Numeric`` with **no scale** → PostgreSQL ``NUMERIC``
(exact, unrounded). Timestamps are ``DateTime(timezone=True)`` → ``timestamptz``.
"""

from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)

_PRICE = Numeric(asdecimal=True)  # unbounded NUMERIC — no rounding
_TS = DateTime(timezone=True)

_STATUS_SQL = (
    "('ACTIVE','TP1_HIT','TP2_HIT','TP3_HIT','SL_HIT',"
    "'EXPIRED','INVALIDATED','CANCELLED')"
)
_EVENT_TYPE_SQL = (
    "('SIGNAL_CREATED','TP1_HIT','TP2_HIT','TP3_HIT','SL_HIT',"
    "'EXPIRED','INVALIDATED','CANCELLED')"
)
_TERMINAL_STATUS_SQL = "('TP3_HIT','SL_HIT','EXPIRED','INVALIDATED','CANCELLED')"
_OPEN_STATUS_SQL = "('ACTIVE','TP1_HIT','TP2_HIT')"


signals = Table(
    "signals",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("signal_schema_version", String, nullable=False),
    Column("market", String, nullable=False),
    Column("provider", String, nullable=False),
    Column("symbol", String, nullable=False),
    Column("timeframe", String, nullable=False),
    Column("style", String, nullable=False),
    Column("side", String, nullable=False),
    Column("analysis_open_time", _TS, nullable=False),
    Column("analysis_price", _PRICE, nullable=False),
    Column("entry", _PRICE, nullable=False),
    Column("stop_loss", _PRICE, nullable=False),
    Column("tp1", _PRICE, nullable=False),
    Column("tp2", _PRICE, nullable=False),
    Column("tp3", _PRICE, nullable=False),
    Column("raw_score", Integer, nullable=True),
    Column("technical_score", Integer, nullable=True),
    Column("signal_strength", Integer, nullable=True),
    Column("confidence", _PRICE, nullable=True),
    Column("strategy_version", String, nullable=False),
    Column("feature_version", String, nullable=False),
    Column("risk_version", String, nullable=False),
    Column("generated_at", _TS, nullable=False),
    Column("market_data_as_of", _TS, nullable=False),
    Column("expires_at", _TS, nullable=False),
    Column("closed_at", _TS, nullable=True),
    Column("status", String, nullable=False),
    Column("contributions", JSONB, nullable=False),
    Column("quality_reasons", JSONB, nullable=False),
    Column("risk_reasons", JSONB, nullable=False),
    Column("generation_run_id", Uuid, nullable=True),
    Column("created_at", _TS, nullable=False, server_default=func.now()),
    Column("updated_at", _TS, nullable=False, server_default=func.now()),
    CheckConstraint("signal_schema_version = 'vsignal-signal-v1'", name="schema_version"),
    CheckConstraint("market = 'CRYPTO'", name="market"),
    CheckConstraint("provider = 'BINANCE'", name="provider"),
    CheckConstraint("side IN ('BUY','SELL')", name="side"),
    CheckConstraint("style IN ('SCALPING','DAY_TRADE','SWING')", name="style"),
    CheckConstraint("timeframe IN ('M15','H1','H4')", name="timeframe"),
    CheckConstraint(f"status IN {_STATUS_SQL}", name="status"),
    CheckConstraint(
        "signal_strength IS NULL OR (signal_strength BETWEEN 0 AND 100)",
        name="signal_strength_range",
    ),
    CheckConstraint(
        "raw_score IS NULL OR (raw_score BETWEEN -8 AND 8)", name="raw_score_range"
    ),
    CheckConstraint(
        "technical_score IS NULL OR (technical_score BETWEEN -8 AND 8)",
        name="technical_score_range",
    ),
    CheckConstraint(
        "entry > 0 AND stop_loss > 0 AND tp1 > 0 AND tp2 > 0 AND tp3 > 0",
        name="positive_prices",
    ),
    CheckConstraint(
        "(side = 'BUY' AND stop_loss < entry AND entry < tp1 "
        "AND tp1 < tp2 AND tp2 < tp3) OR "
        "(side = 'SELL' AND tp3 < tp2 AND tp2 < tp1 "
        "AND tp1 < entry AND entry < stop_loss)",
        name="trade_level_ordering",
    ),
    CheckConstraint(
        f"(status IN {_OPEN_STATUS_SQL} AND closed_at IS NULL) OR "
        f"(status IN {_TERMINAL_STATUS_SQL} AND closed_at IS NOT NULL)",
        name="closed_at_matches_status",
    ),
    CheckConstraint(
        "generated_at >= market_data_as_of AND generated_at < expires_at",
        name="timestamp_ordering",
    ),
    Index("ix_signals_generated_at", "generated_at"),
    Index("ix_signals_symbol_timeframe_generated_at", "symbol", "timeframe", "generated_at"),
    Index("ix_signals_status_generated_at", "status", "generated_at"),
)

# unique deterministic signal identity (see PERSISTENCE_SPEC §"Duplicate signals")
Index(
    "uq_signals_identity",
    signals.c.symbol,
    signals.c.timeframe,
    signals.c.analysis_open_time,
    signals.c.strategy_version,
    signals.c.feature_version,
    signals.c.risk_version,
    unique=True,
)


generation_runs = Table(
    "generation_runs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("provider", String, nullable=False),
    Column("market", String, nullable=False),
    Column("symbol", String, nullable=False),
    Column("timeframe", String, nullable=False),
    Column("data_as_of", _TS, nullable=False),
    Column("strategy_version", String, nullable=False),
    Column("feature_version", String, nullable=False),
    Column("risk_version", String, nullable=False),
    Column("result", String, nullable=False),
    Column("error_code", String(100), nullable=True),  # machine-readable code only
    Column("duration_ms", Integer, nullable=False),
    Column(
        "signal_id",
        Uuid,
        ForeignKey("signals.id", ondelete="RESTRICT", name="fk_generation_runs_signal_id_signals"),
        nullable=True,
    ),
    Column("created_at", _TS, nullable=False, server_default=func.now()),
    CheckConstraint("provider = 'BINANCE'", name="provider"),
    CheckConstraint("market = 'CRYPTO'", name="market"),
    CheckConstraint("timeframe IN ('M15','H1','H4')", name="timeframe"),
    CheckConstraint("result IN ('SIGNAL','NO_TRADE','ERROR')", name="result"),
    CheckConstraint("duration_ms >= 0", name="duration_non_negative"),
    CheckConstraint(
        "(result = 'SIGNAL' AND signal_id IS NOT NULL AND error_code IS NULL) OR "
        "(result = 'NO_TRADE' AND signal_id IS NULL AND error_code IS NULL) OR "
        "(result = 'ERROR' AND signal_id IS NULL AND error_code IS NOT NULL)",
        name="result_shape",
    ),
    Index("ix_generation_runs_created_at", "created_at"),
    Index(
        "ix_generation_runs_symbol_timeframe_created_at",
        "symbol",
        "timeframe",
        "created_at",
    ),
)


signal_events = Table(
    "signal_events",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "signal_id",
        Uuid,
        ForeignKey("signals.id", ondelete="RESTRICT", name="fk_signal_events_signal_id_signals"),
        nullable=False,
    ),
    Column("event_type", String, nullable=False),
    Column("price", _PRICE, nullable=True),
    Column("occurred_at", _TS, nullable=False),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("created_at", _TS, nullable=False, server_default=func.now()),
    CheckConstraint(f"event_type IN {_EVENT_TYPE_SQL}", name="event_type"),
    CheckConstraint("price IS NULL OR price > 0", name="price_positive"),
    Index("uq_signal_events_signal_id_event_type", "signal_id", "event_type", unique=True),
    Index("ix_signal_events_signal_id_occurred_at", "signal_id", "occurred_at"),
)


# --------------------------------------------------------------------------- #
# Phase 7 — backtest run summaries (migration 0002). Phase 7 stores only the
# completed metrics summary; simulated trades never enter the Phase 6 tables.
# --------------------------------------------------------------------------- #

backtest_runs = Table(
    "backtest_runs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("backtest_version", String, nullable=False),
    Column("strategy_version", String, nullable=False),
    Column("feature_version", String, nullable=False),
    Column("risk_version", String, nullable=False),
    Column("dataset_version", String, nullable=False),
    Column("symbols", JSONB, nullable=False),
    Column("timeframes", JSONB, nullable=False),
    Column("start_date", _TS, nullable=False),
    Column("end_date", _TS, nullable=False),
    Column("configuration_json", JSONB, nullable=False),
    Column("metrics_json", JSONB, nullable=False),
    Column("created_at", _TS, nullable=False, server_default=func.now()),
    CheckConstraint("backtest_version = 'backtest-v0.1'", name="backtest_version"),
    CheckConstraint("start_date <= end_date", name="date_range"),
    CheckConstraint("jsonb_array_length(symbols) > 0", name="symbols_non_empty"),
    CheckConstraint("jsonb_array_length(timeframes) > 0", name="timeframes_non_empty"),
    Index("ix_backtest_runs_created_at", "created_at"),
)
