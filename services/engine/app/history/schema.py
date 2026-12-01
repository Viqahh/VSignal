"""SQLAlchemy Core table definitions for `history_entries` /
`history_note_revisions` (A5, D99).

Mirrors `app/persistence/schema.py`'s own style: the **authoritative**
schema is the Alembic migration chain through
`alembic/versions/0004_d163b_cross_asset_history.py`; this module is the query
layer used by `repository.py`. A migration test checks the two stay
consistent.

`payload_json` is `TEXT`, not `JSONB` — A5 preserves the exact canonical
JSON bytes (Decimal strings, key order from the canonicalizer) it hashed
for the capture-token digest; a `JSONB` column would silently normalize
that representation (key reordering, numeric renormalization) and break
the "exact snapshot the user saw" guarantee.
"""

from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)

_TS = DateTime(timezone=True)

_ARTIFACT_TYPE_SQL = (
    "('ANALYSIS','EXPLANATION','CHART_REVIEW','CROSS_ASSET_ANALYSIS','ANALYSIS_V3')"
)
_TIMEFRAME_SQL = "('M1','M5','M15','M30','H1','H4','D1')"
_SYMBOL_SQL = (
    "('BTCUSDT','ETHUSDT','BNBUSDT','SOLUSDT','EURUSD','GBPUSD','USDJPY',"
    "'AUDUSD','XAUUSD','XAGUSD','WTIUSD','BRENTUSD','SPX','NDX','US100','DJI',"
    "'DAX40')"
)
_HEX64_SQL = "'^[0-9a-f]{64}$'"
_HEX64_NULLABLE_SQL = f"image_digest IS NULL OR image_digest ~ {_HEX64_SQL}"

history_entries = Table(
    "history_entries",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("owner_key", String(64), nullable=False),
    Column("history_schema_version", String, nullable=False),
    Column("artifact_type", String, nullable=False),
    Column("artifact_contract_version", String, nullable=False),
    Column("symbol", String, nullable=False),
    Column("timeframe", String, nullable=False),
    Column("analysis_open_time", _TS, nullable=False),
    Column("market_data_as_of", _TS, nullable=False),
    Column("market_data_provider", String, nullable=False),
    Column("data_observation", String, nullable=True),
    Column("technical_bias", String, nullable=True),
    Column("feature_version", String, nullable=True),
    Column("strategy_version", String, nullable=True),
    Column("risk_version", String, nullable=True),
    Column("risk_status", String, nullable=True),
    Column("artifact_status", String, nullable=True),
    Column("reconciliation_classification", String, nullable=True),
    Column("image_digest", String(64), nullable=True),
    Column("payload_json", Text, nullable=False),
    Column("payload_digest", String(64), nullable=False),
    Column("idempotency_key", Uuid, nullable=False),
    Column("saved_at", _TS, nullable=False, server_default=func.now()),
    CheckConstraint("history_schema_version = 'history-entry-v0.1'", name="schema_version"),
    CheckConstraint(f"artifact_type IN {_ARTIFACT_TYPE_SQL}", name="artifact_type"),
    CheckConstraint(f"timeframe IN {_TIMEFRAME_SQL}", name="timeframe"),
    CheckConstraint(f"symbol IN {_SYMBOL_SQL}", name="symbol"),
    CheckConstraint(f"owner_key ~ {_HEX64_SQL}", name="owner_key_hex64"),
    CheckConstraint(f"payload_digest ~ {_HEX64_SQL}", name="payload_digest_hex64"),
    CheckConstraint(_HEX64_NULLABLE_SQL, name="image_digest_hex64_or_null"),
    UniqueConstraint("id", "owner_key", name="uq_history_entries_id_owner_key"),
    Index(
        "uq_history_entries_owner_key_idempotency_key", "owner_key", "idempotency_key", unique=True
    ),
    Index("ix_history_entries_owner_key_saved_at_id", "owner_key", "saved_at", "id"),
    Index(
        "ix_history_entries_owner_key_symbol_timeframe_saved_at_id",
        "owner_key",
        "symbol",
        "timeframe",
        "saved_at",
        "id",
    ),
    Index(
        "ix_history_entries_owner_key_artifact_type_saved_at_id",
        "owner_key",
        "artifact_type",
        "saved_at",
        "id",
    ),
)


history_note_revisions = Table(
    "history_note_revisions",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("entry_id", Uuid, nullable=False),
    Column("owner_key", String(64), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("base_revision", Integer, nullable=False),
    Column("note_text", Text, nullable=False),
    Column("idempotency_key", Uuid, nullable=False),
    Column("created_at", _TS, nullable=False, server_default=func.now()),
    ForeignKeyConstraint(
        ["entry_id", "owner_key"],
        ["history_entries.id", "history_entries.owner_key"],
        name="fk_history_note_revisions_entry_id_history_entries",
        ondelete="RESTRICT",
    ),
    CheckConstraint("revision >= 1", name="revision_positive"),
    CheckConstraint("base_revision >= 0", name="base_revision_non_negative"),
    CheckConstraint("revision = base_revision + 1", name="revision_sequence"),
    CheckConstraint(f"owner_key ~ {_HEX64_SQL}", name="owner_key_hex64"),
    Index("uq_history_note_revisions_entry_id_revision", "entry_id", "revision", unique=True),
    Index(
        "uq_history_note_revisions_entry_id_idempotency_key",
        "entry_id",
        "idempotency_key",
        unique=True,
    ),
    Index("ix_history_note_revisions_entry_id_created_at", "entry_id", "created_at"),
)
