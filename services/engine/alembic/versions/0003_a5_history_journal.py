"""A5 history / journal: history_entries, history_note_revisions

Revision ID: 0003_a5_history_journal
Revises: 0002_phase7_backtest_runs
Create Date: 2026-09-20

Adds only the two A5-owned tables and their append-only triggers.
Migrations ``0001_phase6_initial`` and ``0002_phase7_backtest_runs`` are
frozen baselines and are not touched; no Phase 6/7 table semantics
change. Mirrors ``0001``'s own append-only-trigger technique
(``signal_events``) for both new tables.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_a5_history_journal"
down_revision: str | None = "0002_phase7_backtest_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TS = sa.DateTime(timezone=True)

_ARTIFACT_TYPES = "('ANALYSIS','EXPLANATION','CHART_REVIEW')"
_TIMEFRAMES = "('M15','H1','H4')"
_SYMBOLS = "('BTCUSDT','ETHUSDT','BNBUSDT','SOLUSDT')"
_HEX64 = "'^[0-9a-f]{64}$'"

_HISTORY_ENTRIES_APPEND_ONLY_FN = """
CREATE FUNCTION vsignal_history_entries_no_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'history_entries is append-only: % is not permitted', TG_OP;
END;
$$;
"""

_HISTORY_ENTRIES_APPEND_ONLY_TRIGGER = """
CREATE TRIGGER trg_history_entries_append_only
BEFORE UPDATE OR DELETE ON history_entries
FOR EACH ROW EXECUTE FUNCTION vsignal_history_entries_no_change();
"""

_HISTORY_NOTE_REVISIONS_APPEND_ONLY_FN = """
CREATE FUNCTION vsignal_history_note_revisions_no_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'history_note_revisions is append-only: % is not permitted', TG_OP;
END;
$$;
"""

_HISTORY_NOTE_REVISIONS_APPEND_ONLY_TRIGGER = """
CREATE TRIGGER trg_history_note_revisions_append_only
BEFORE UPDATE OR DELETE ON history_note_revisions
FOR EACH ROW EXECUTE FUNCTION vsignal_history_note_revisions_no_change();
"""


def upgrade() -> None:
    op.create_table(
        "history_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_key", sa.String(length=64), nullable=False),
        sa.Column("history_schema_version", sa.String(), nullable=False),
        sa.Column("artifact_type", sa.String(), nullable=False),
        sa.Column("artifact_contract_version", sa.String(), nullable=False),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("timeframe", sa.String(), nullable=False),
        sa.Column("analysis_open_time", _TS, nullable=False),
        sa.Column("market_data_as_of", _TS, nullable=False),
        sa.Column("market_data_provider", sa.String(), nullable=False),
        sa.Column("technical_bias", sa.String(), nullable=True),
        sa.Column("feature_version", sa.String(), nullable=True),
        sa.Column("strategy_version", sa.String(), nullable=True),
        sa.Column("risk_version", sa.String(), nullable=True),
        sa.Column("risk_status", sa.String(), nullable=True),
        sa.Column("artifact_status", sa.String(), nullable=True),
        sa.Column("reconciliation_classification", sa.String(), nullable=True),
        sa.Column("image_digest", sa.String(length=64), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("payload_digest", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("saved_at", _TS, nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_history_entries"),
        sa.UniqueConstraint("id", "owner_key", name="uq_history_entries_id_owner_key"),
        sa.CheckConstraint(
            "history_schema_version = 'history-entry-v0.1'",
            name="ck_history_entries_schema_version",
        ),
        sa.CheckConstraint(
            f"artifact_type IN {_ARTIFACT_TYPES}", name="ck_history_entries_artifact_type"
        ),
        sa.CheckConstraint(f"timeframe IN {_TIMEFRAMES}", name="ck_history_entries_timeframe"),
        sa.CheckConstraint(f"symbol IN {_SYMBOLS}", name="ck_history_entries_symbol"),
        sa.CheckConstraint(f"owner_key ~ {_HEX64}", name="ck_history_entries_owner_key_hex64"),
        sa.CheckConstraint(
            f"payload_digest ~ {_HEX64}", name="ck_history_entries_payload_digest_hex64"
        ),
        sa.CheckConstraint(
            f"image_digest IS NULL OR image_digest ~ {_HEX64}",
            name="ck_history_entries_image_digest_hex64_or_null",
        ),
    )
    op.create_index(
        "uq_history_entries_owner_key_idempotency_key",
        "history_entries",
        ["owner_key", "idempotency_key"],
        unique=True,
    )
    op.create_index(
        "ix_history_entries_owner_key_saved_at_id",
        "history_entries",
        ["owner_key", "saved_at", "id"],
    )
    op.create_index(
        "ix_history_entries_owner_key_symbol_timeframe_saved_at_id",
        "history_entries",
        ["owner_key", "symbol", "timeframe", "saved_at", "id"],
    )
    op.create_index(
        "ix_history_entries_owner_key_artifact_type_saved_at_id",
        "history_entries",
        ["owner_key", "artifact_type", "saved_at", "id"],
    )
    op.execute(_HISTORY_ENTRIES_APPEND_ONLY_FN)
    op.execute(_HISTORY_ENTRIES_APPEND_ONLY_TRIGGER)

    op.create_table(
        "history_note_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entry_id", sa.Uuid(), nullable=False),
        sa.Column("owner_key", sa.String(length=64), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("base_revision", sa.Integer(), nullable=False),
        sa.Column("note_text", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("created_at", _TS, nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_history_note_revisions"),
        sa.ForeignKeyConstraint(
            ["entry_id", "owner_key"],
            ["history_entries.id", "history_entries.owner_key"],
            name="fk_history_note_revisions_entry_id_history_entries",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("revision >= 1", name="ck_history_note_revisions_revision_positive"),
        sa.CheckConstraint(
            "base_revision >= 0", name="ck_history_note_revisions_base_revision_non_negative"
        ),
        sa.CheckConstraint(
            "revision = base_revision + 1", name="ck_history_note_revisions_revision_sequence"
        ),
        sa.CheckConstraint(
            f"owner_key ~ {_HEX64}", name="ck_history_note_revisions_owner_key_hex64"
        ),
    )
    op.create_index(
        "uq_history_note_revisions_entry_id_revision",
        "history_note_revisions",
        ["entry_id", "revision"],
        unique=True,
    )
    op.create_index(
        "uq_history_note_revisions_entry_id_idempotency_key",
        "history_note_revisions",
        ["entry_id", "idempotency_key"],
        unique=True,
    )
    op.create_index(
        "ix_history_note_revisions_entry_id_created_at",
        "history_note_revisions",
        ["entry_id", "created_at"],
    )
    op.execute(_HISTORY_NOTE_REVISIONS_APPEND_ONLY_FN)
    op.execute(_HISTORY_NOTE_REVISIONS_APPEND_ONLY_TRIGGER)


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_history_note_revisions_append_only ON history_note_revisions"
    )
    op.execute("DROP FUNCTION IF EXISTS vsignal_history_note_revisions_no_change()")
    op.drop_table("history_note_revisions")

    op.execute("DROP TRIGGER IF EXISTS trg_history_entries_append_only ON history_entries")
    op.execute("DROP FUNCTION IF EXISTS vsignal_history_entries_no_change()")
    op.drop_table("history_entries")
