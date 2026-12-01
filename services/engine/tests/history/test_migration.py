"""History migration chain through the current head — DB-gated (§40).

Proves: 0001 -> 0002 -> 0003 -> 0004 upgrades cleanly; existing Phase 6/7
tables and data survive; the A5 tables plus D163B column/constraints/indexes/
append-only triggers exist; downgrading to 0002 removes only History-owned
objects, leaving 0001/0002 fully intact.
"""

from __future__ import annotations

import os

from sqlalchemy import inspect, text

from app.persistence.db import get_engine

from .conftest import requires_db

pytestmark = requires_db

_PHASE6_TABLES = {"signals", "signal_events", "generation_runs"}
_PHASE7_TABLE = "backtest_runs"
_A5_TABLES = {"history_entries", "history_note_revisions"}


def _cfg():
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", os.environ["VSIGNAL_TEST_DATABASE_URL"])
    return cfg


def test_a5_tables_present_at_head():
    insp = inspect(get_engine())
    names = set(insp.get_table_names())
    assert _A5_TABLES <= names
    assert _PHASE6_TABLES <= names
    assert _PHASE7_TABLE in names


def test_history_entries_columns():
    insp = inspect(get_engine())
    cols = {c["name"] for c in insp.get_columns("history_entries")}
    for expected in (
        "id",
        "owner_key",
        "history_schema_version",
        "artifact_type",
        "artifact_contract_version",
        "symbol",
        "timeframe",
        "analysis_open_time",
        "market_data_as_of",
        "data_observation",
        "market_data_provider",
        "technical_bias",
        "feature_version",
        "strategy_version",
        "risk_version",
        "risk_status",
        "artifact_status",
        "reconciliation_classification",
        "image_digest",
        "payload_json",
        "payload_digest",
        "idempotency_key",
        "saved_at",
    ):
        assert expected in cols, expected
    assert insp.get_pk_constraint("history_entries")["constrained_columns"] == ["id"]

    typed = {c["name"]: c for c in insp.get_columns("history_entries")}
    assert typed["payload_json"]["type"].__class__.__name__ == "TEXT"
    assert typed["saved_at"]["type"].timezone is True
    assert typed["data_observation"]["nullable"] is True


def test_history_note_revisions_columns():
    insp = inspect(get_engine())
    cols = {c["name"] for c in insp.get_columns("history_note_revisions")}
    for expected in (
        "id",
        "entry_id",
        "owner_key",
        "revision",
        "base_revision",
        "note_text",
        "idempotency_key",
        "created_at",
    ):
        assert expected in cols, expected
    assert insp.get_pk_constraint("history_note_revisions")["constrained_columns"] == ["id"]


def test_history_entries_check_constraints_present():
    with get_engine().connect() as conn:
        connames = set(conn.execute(text("SELECT conname FROM pg_constraint")).scalars())
    for expected in (
        "ck_history_entries_schema_version",
        "ck_history_entries_artifact_type",
        "ck_history_entries_timeframe",
        "ck_history_entries_symbol",
        "ck_history_entries_owner_key_hex64",
        "ck_history_entries_payload_digest_hex64",
        "ck_history_entries_image_digest_hex64_or_null",
        "uq_history_entries_id_owner_key",
        "ck_history_note_revisions_revision_positive",
        "ck_history_note_revisions_base_revision_non_negative",
        "ck_history_note_revisions_revision_sequence",
        "fk_history_note_revisions_entry_id_history_entries",
    ):
        assert expected in connames, expected


def test_history_entries_unique_and_indexes_present():
    insp = inspect(get_engine())
    entry_indexes = {ix["name"]: ix for ix in insp.get_indexes("history_entries")}
    assert entry_indexes["uq_history_entries_owner_key_idempotency_key"]["unique"] is True
    assert entry_indexes["uq_history_entries_owner_key_idempotency_key"]["column_names"] == [
        "owner_key",
        "idempotency_key",
    ]
    assert "ix_history_entries_owner_key_saved_at_id" in entry_indexes
    assert "ix_history_entries_owner_key_symbol_timeframe_saved_at_id" in entry_indexes
    assert "ix_history_entries_owner_key_artifact_type_saved_at_id" in entry_indexes

    note_indexes = {ix["name"]: ix for ix in insp.get_indexes("history_note_revisions")}
    assert note_indexes["uq_history_note_revisions_entry_id_revision"]["unique"] is True
    assert note_indexes["uq_history_note_revisions_entry_id_idempotency_key"]["unique"] is True


def test_append_only_triggers_exist():
    with get_engine().connect() as conn:
        trg = (
            conn.execute(text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal"))
            .scalars()
            .all()
        )
    assert "trg_history_entries_append_only" in trg
    assert "trg_history_note_revisions_append_only" in trg


def test_downgrade_to_phase7_removes_only_a5_objects_and_phase6_data_survives():
    from alembic import command
    from app.persistence.db import dispose_engines
    from app.signals.models import Direction
    from tests.persistence.conftest import persist

    persist(Direction.BUY)
    with get_engine().connect() as conn:
        before_count = conn.execute(text("SELECT COUNT(*) FROM signals")).scalar_one()
    assert before_count >= 1

    cfg = _cfg()
    command.downgrade(cfg, "0002_phase7_backtest_runs")
    dispose_engines()
    insp = inspect(get_engine())
    names = set(insp.get_table_names())
    assert not (_A5_TABLES & names)
    assert _PHASE6_TABLES <= names
    assert _PHASE7_TABLE in names
    with get_engine().connect() as conn:
        during_count = conn.execute(text("SELECT COUNT(*) FROM signals")).scalar_one()
    assert during_count == before_count

    command.upgrade(cfg, "head")
    dispose_engines()
    names = set(inspect(get_engine()).get_table_names())
    assert _A5_TABLES <= names
    with get_engine().connect() as conn:
        after_count = conn.execute(text("SELECT COUNT(*) FROM signals")).scalar_one()
    assert after_count == before_count


def test_artifact_type_constraint_admits_every_application_type():
    """Regression: ANALYSIS_V3 saves failed because the CHECK lagged the enum."""
    from app.history.models import HistoryArtifactType

    with get_engine().connect() as conn:
        definition = conn.execute(
            text(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conname = 'ck_history_entries_artifact_type'"
            )
        ).scalar_one()
    for member in HistoryArtifactType:
        assert f"'{member.value}'" in definition, member
