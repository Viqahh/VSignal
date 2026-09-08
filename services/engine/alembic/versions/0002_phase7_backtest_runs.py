"""phase 7: backtest_runs

Revision ID: 0002_phase7_backtest_runs
Revises: 0001_phase6_initial
Create Date: 2026-09-09

Adds only the ``backtest_runs`` metrics-summary table. Migration
``0001_phase6_initial`` is a frozen baseline and is not touched. No Phase 6
table semantics change.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_phase7_backtest_runs"
down_revision: str | None = "0001_phase6_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "backtest_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("backtest_version", sa.String(), nullable=False),
        sa.Column("strategy_version", sa.String(), nullable=False),
        sa.Column("feature_version", sa.String(), nullable=False),
        sa.Column("risk_version", sa.String(), nullable=False),
        sa.Column("dataset_version", sa.String(), nullable=False),
        sa.Column("symbols", postgresql.JSONB(), nullable=False),
        sa.Column("timeframes", postgresql.JSONB(), nullable=False),
        sa.Column("start_date", _TS, nullable=False),
        sa.Column("end_date", _TS, nullable=False),
        sa.Column("configuration_json", postgresql.JSONB(), nullable=False),
        sa.Column("metrics_json", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", _TS, nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_backtest_runs"),
        sa.CheckConstraint(
            "backtest_version = 'backtest-v0.1'", name="ck_backtest_runs_backtest_version"
        ),
        sa.CheckConstraint("start_date <= end_date", name="ck_backtest_runs_date_range"),
        sa.CheckConstraint(
            "jsonb_array_length(symbols) > 0", name="ck_backtest_runs_symbols_non_empty"
        ),
        sa.CheckConstraint(
            "jsonb_array_length(timeframes) > 0",
            name="ck_backtest_runs_timeframes_non_empty",
        ),
    )
    op.create_index("ix_backtest_runs_created_at", "backtest_runs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_backtest_runs_created_at", table_name="backtest_runs")
    op.drop_table("backtest_runs")
