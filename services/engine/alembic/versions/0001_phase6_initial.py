"""phase 6 initial: signals, signal_events, generation_runs

Revision ID: 0001_phase6_initial
Revises:
Create Date: 2026-09-08
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_phase6_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TS = sa.DateTime(timezone=True)
_PRICE = sa.Numeric()  # unbounded NUMERIC — exact, no scale/rounding

_STATUS = "('ACTIVE','TP1_HIT','TP2_HIT','TP3_HIT','SL_HIT','EXPIRED','INVALIDATED','CANCELLED')"
_OPEN_STATUS = "('ACTIVE','TP1_HIT','TP2_HIT')"
_TERMINAL_STATUS = "('TP3_HIT','SL_HIT','EXPIRED','INVALIDATED','CANCELLED')"
_EVENT_TYPES = (
    "('SIGNAL_CREATED','TP1_HIT','TP2_HIT','TP3_HIT','SL_HIT','EXPIRED','INVALIDATED','CANCELLED')"
)

_APPEND_ONLY_FN = """
CREATE FUNCTION vsignal_signal_events_no_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'signal_events is append-only: % is not permitted', TG_OP;
END;
$$;
"""

_APPEND_ONLY_TRIGGER = """
CREATE TRIGGER trg_signal_events_append_only
BEFORE UPDATE OR DELETE ON signal_events
FOR EACH ROW EXECUTE FUNCTION vsignal_signal_events_no_change();
"""


def upgrade() -> None:
    op.create_table(
        "signals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("signal_schema_version", sa.String(), nullable=False),
        sa.Column("market", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("timeframe", sa.String(), nullable=False),
        sa.Column("style", sa.String(), nullable=False),
        sa.Column("side", sa.String(), nullable=False),
        sa.Column("analysis_open_time", _TS, nullable=False),
        sa.Column("analysis_price", _PRICE, nullable=False),
        sa.Column("entry", _PRICE, nullable=False),
        sa.Column("stop_loss", _PRICE, nullable=False),
        sa.Column("tp1", _PRICE, nullable=False),
        sa.Column("tp2", _PRICE, nullable=False),
        sa.Column("tp3", _PRICE, nullable=False),
        sa.Column("raw_score", sa.Integer(), nullable=True),
        sa.Column("technical_score", sa.Integer(), nullable=True),
        sa.Column("signal_strength", sa.Integer(), nullable=True),
        sa.Column("confidence", _PRICE, nullable=True),
        sa.Column("strategy_version", sa.String(), nullable=False),
        sa.Column("feature_version", sa.String(), nullable=False),
        sa.Column("risk_version", sa.String(), nullable=False),
        sa.Column("generated_at", _TS, nullable=False),
        sa.Column("market_data_as_of", _TS, nullable=False),
        sa.Column("expires_at", _TS, nullable=False),
        sa.Column("closed_at", _TS, nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("contributions", postgresql.JSONB(), nullable=False),
        sa.Column("quality_reasons", postgresql.JSONB(), nullable=False),
        sa.Column("risk_reasons", postgresql.JSONB(), nullable=False),
        sa.Column("generation_run_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", _TS, nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", _TS, nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_signals"),
        sa.CheckConstraint(
            "signal_schema_version = 'vsignal-signal-v1'", name="ck_signals_schema_version"
        ),
        sa.CheckConstraint("market = 'CRYPTO'", name="ck_signals_market"),
        sa.CheckConstraint("provider = 'BINANCE'", name="ck_signals_provider"),
        sa.CheckConstraint("side IN ('BUY','SELL')", name="ck_signals_side"),
        sa.CheckConstraint(
            "style IN ('SCALPING','DAY_TRADE','SWING')", name="ck_signals_style"
        ),
        sa.CheckConstraint("timeframe IN ('M15','H1','H4')", name="ck_signals_timeframe"),
        sa.CheckConstraint(f"status IN {_STATUS}", name="ck_signals_status"),
        sa.CheckConstraint(
            "signal_strength IS NULL OR (signal_strength BETWEEN 0 AND 100)",
            name="ck_signals_signal_strength_range",
        ),
        sa.CheckConstraint(
            "raw_score IS NULL OR (raw_score BETWEEN -8 AND 8)",
            name="ck_signals_raw_score_range",
        ),
        sa.CheckConstraint(
            "technical_score IS NULL OR (technical_score BETWEEN -8 AND 8)",
            name="ck_signals_technical_score_range",
        ),
        sa.CheckConstraint(
            "entry > 0 AND stop_loss > 0 AND tp1 > 0 AND tp2 > 0 AND tp3 > 0",
            name="ck_signals_positive_prices",
        ),
        sa.CheckConstraint(
            "(side = 'BUY' AND stop_loss < entry AND entry < tp1 "
            "AND tp1 < tp2 AND tp2 < tp3) OR "
            "(side = 'SELL' AND tp3 < tp2 AND tp2 < tp1 "
            "AND tp1 < entry AND entry < stop_loss)",
            name="ck_signals_trade_level_ordering",
        ),
        sa.CheckConstraint(
            f"(status IN {_OPEN_STATUS} AND closed_at IS NULL) OR "
            f"(status IN {_TERMINAL_STATUS} AND closed_at IS NOT NULL)",
            name="ck_signals_closed_at_matches_status",
        ),
        sa.CheckConstraint(
            "generated_at >= market_data_as_of AND generated_at < expires_at",
            name="ck_signals_timestamp_ordering",
        ),
    )
    op.create_index("ix_signals_generated_at", "signals", ["generated_at"])
    op.create_index(
        "ix_signals_symbol_timeframe_generated_at",
        "signals",
        ["symbol", "timeframe", "generated_at"],
    )
    op.create_index(
        "ix_signals_status_generated_at", "signals", ["status", "generated_at"]
    )
    op.create_index(
        "uq_signals_identity",
        "signals",
        [
            "symbol",
            "timeframe",
            "analysis_open_time",
            "strategy_version",
            "feature_version",
            "risk_version",
        ],
        unique=True,
    )

    op.create_table(
        "generation_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("market", sa.String(), nullable=False),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("timeframe", sa.String(), nullable=False),
        sa.Column("data_as_of", _TS, nullable=False),
        sa.Column("strategy_version", sa.String(), nullable=False),
        sa.Column("feature_version", sa.String(), nullable=False),
        sa.Column("risk_version", sa.String(), nullable=False),
        sa.Column("result", sa.String(), nullable=False),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("signal_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", _TS, nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_generation_runs"),
        sa.ForeignKeyConstraint(
            ["signal_id"],
            ["signals.id"],
            name="fk_generation_runs_signal_id_signals",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("provider = 'BINANCE'", name="ck_generation_runs_provider"),
        sa.CheckConstraint("market = 'CRYPTO'", name="ck_generation_runs_market"),
        sa.CheckConstraint(
            "timeframe IN ('M15','H1','H4')", name="ck_generation_runs_timeframe"
        ),
        sa.CheckConstraint(
            "result IN ('SIGNAL','NO_TRADE','ERROR')", name="ck_generation_runs_result"
        ),
        sa.CheckConstraint(
            "duration_ms >= 0", name="ck_generation_runs_duration_non_negative"
        ),
        sa.CheckConstraint(
            "(result = 'SIGNAL' AND signal_id IS NOT NULL AND error_code IS NULL) OR "
            "(result = 'NO_TRADE' AND signal_id IS NULL AND error_code IS NULL) OR "
            "(result = 'ERROR' AND signal_id IS NULL AND error_code IS NOT NULL)",
            name="ck_generation_runs_result_shape",
        ),
    )
    op.create_index(
        "ix_generation_runs_created_at", "generation_runs", ["created_at"]
    )
    op.create_index(
        "ix_generation_runs_symbol_timeframe_created_at",
        "generation_runs",
        ["symbol", "timeframe", "created_at"],
    )

    op.create_table(
        "signal_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("signal_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("price", _PRICE, nullable=True),
        sa.Column("occurred_at", _TS, nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", _TS, nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_signal_events"),
        sa.ForeignKeyConstraint(
            ["signal_id"],
            ["signals.id"],
            name="fk_signal_events_signal_id_signals",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            f"event_type IN {_EVENT_TYPES}", name="ck_signal_events_event_type"
        ),
        sa.CheckConstraint("price IS NULL OR price > 0", name="ck_signal_events_price_positive"),
    )
    op.create_index(
        "uq_signal_events_signal_id_event_type",
        "signal_events",
        ["signal_id", "event_type"],
        unique=True,
    )
    op.create_index(
        "ix_signal_events_signal_id_occurred_at",
        "signal_events",
        ["signal_id", "occurred_at"],
    )

    op.execute(_APPEND_ONLY_FN)
    op.execute(_APPEND_ONLY_TRIGGER)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_signal_events_append_only ON signal_events")
    op.execute("DROP FUNCTION IF EXISTS vsignal_signal_events_no_change()")
    op.drop_table("signal_events")
    op.drop_table("generation_runs")
    op.drop_table("signals")
