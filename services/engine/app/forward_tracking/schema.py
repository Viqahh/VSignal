"""SQLAlchemy Core tables for the three A11 forward-tracking stores.

Mirrors `app/history/schema.py`'s style: the **authoritative** schema is the
Alembic chain through `alembic/versions/0006_a11b_forward_tracking.py`; this
module is the query layer. A migration test keeps the two consistent.

Three source-of-truth stores, per A11A §7:

* `forward_decision_opportunities` -- the forward decision population, so a
  coverage denominator is reconstructible from durable facts rather than
  inference;
* `forward_signals` -- immutable sealed plans;
* `forward_outcome_events` -- append-only evidence and lifecycle.

`forward_signal_state` is deliberately **not** created (OQ-4): events are
the source of truth, and a cache is added only if A12 demonstrates a real
query need.

The accepted A5 History/Journal schema is **not** extended or altered. Its
conventions are reused -- the aware-UTC `_TS` column, `payload_json` +
`payload_digest`, `idempotency_key` -- because they fit, not because the
tables are related.

`payload_json` is `TEXT` rather than `JSONB` for the same reason A5 chose
it: these columns hold the exact canonical bytes that were hashed, and
`JSONB` would silently renormalize key order and numerics.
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
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)

from .domain import (
    CROSS_ASSET_ANALYSIS_CONTRACT_VERSION,
    CRYPTO_ASSET_FAMILY,
    CRYPTO_V3_ANALYSIS_CONTRACT_VERSION,
    FORWARD_OPPORTUNITY_IDENTITY_VERSION,
    FORWARD_SIGNAL_IDENTITY_VERSION,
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
_HEX64 = "'^[0-9a-f]{64}$'"

_FORWARD_ONLY = "evidence_class = 'FORWARD_OBSERVED'"
_SURFACE_SQL = "('CRYPTO_V3','CROSS_ASSET')"
_DISPOSITION_SQL = (
    "('TRACKED_SIGNAL','NO_TRADE','ANALYSIS_UNAVAILABLE',"
    "'SURFACE_NOT_TRACKABLE','PLAN_ALREADY_EXPIRED')"
)
_ANCHOR_KIND_SQL = "('BAR_OPEN_UTC','SESSION_DATE','OBSERVED_DATE')"
_DIRECTION_SQL = "('BUY','SELL')"
_LIFECYCLE_SQL = (
    "('SEALED','ACTIVE','PARTIALLY_RESOLVED','RESOLVED','EXPIRED',"
    "'INSUFFICIENT_DATA')"
)
_TARGET_STATE_SQL = (
    "('OPEN','TP_HIT','SL_HIT','EXPIRED','AMBIGUOUS','INSUFFICIENT_DATA')"
)
_EVENT_TYPE_SQL = (
    "('EVIDENCE_INGESTED','EVIDENCE_EVALUATED','EVIDENCE_CONFLICT',"
    "'TARGET_RESOLVED','STOP_HIT','GAP_RECORDED','EVIDENCE_UNAVAILABLE',"
    "'SESSION_UNVERIFIED','ACQUISITION_COVERAGE','LATE_EVIDENCE_IGNORED',"
    "'EXPIRED','STATE_CHANGED')"
)

#: Frozen A11A §1.4, as SQL. The canonical `target_geometry` ordering makes
#: the level set checkable with a pattern: crypto is always `1=..;2=..;3=..`
#: and cross-asset always a single `PRIMARY=..`.
_CRYPTO_TF_SQL = "('M1','M5','M15','M30','H1','H4','D1')"
_CROSS_INTRADAY_TF_SQL = "('M1','M5','M15','M30','H1','H4')"
_CROSS_FAMILY_SQL = "('FOREX','METAL','ENERGY','INDEX')"
_CRYPTO_GEOMETRY_SQL = "'^1=[^;]+;2=[^;]+;3=[^;]+$'"
_CROSS_GEOMETRY_SQL = "'^PRIMARY=[^;]+$'"

#: P1-21: a `CROSS_ASSET` signal on date-keyed `D1`, a cross-asset plan
#: carrying crypto's 1/2/3, a crypto plan carrying `PRIMARY`, or a surface
#: paired with the other surface's analysis contract were all storable.
_TRACKED_SURFACE_MATRIX_SQL = (
    "(surface = 'CRYPTO_V3' AND analysis_contract_version = "
    f"'{CRYPTO_V3_ANALYSIS_CONTRACT_VERSION}' AND asset_family = "
    f"'{CRYPTO_ASSET_FAMILY}' AND timeframe IN {_CRYPTO_TF_SQL} "
    f"AND target_geometry ~ {_CRYPTO_GEOMETRY_SQL}) OR "
    "(surface = 'CROSS_ASSET' AND analysis_contract_version = "
    f"'{CROSS_ASSET_ANALYSIS_CONTRACT_VERSION}' AND asset_family IN "
    f"{_CROSS_FAMILY_SQL} AND timeframe IN {_CROSS_INTRADAY_TF_SQL} "
    f"AND target_geometry ~ {_CROSS_GEOMETRY_SQL})"
)

#: P1-22: one honest anchor per observed surface cell. Date-keyed cells keep
#: their date -- no midnight UTC is manufactured -- and are never trackable,
#: which is also why `anchor_kind = 'BAR_OPEN_UTC'` *is* trackability here.
_SURFACE_ANCHOR_MATRIX_SQL = (
    "(surface = 'CRYPTO_V3' AND data_shape = 'OHLC' AND timeframe IN "
    f"{_CRYPTO_TF_SQL} AND anchor_kind = 'BAR_OPEN_UTC') OR "
    "(surface = 'CROSS_ASSET' AND data_shape = 'OHLC' AND timeframe IN "
    f"{_CROSS_INTRADAY_TF_SQL} AND anchor_kind = 'BAR_OPEN_UTC') OR "
    "(surface = 'CROSS_ASSET' AND data_shape = 'OHLC' AND timeframe = 'D1' "
    "AND anchor_kind = 'SESSION_DATE') OR "
    "(surface = 'CROSS_ASSET' AND data_shape = 'DAILY_REFERENCE' "
    "AND timeframe IS NULL AND anchor_kind = 'OBSERVED_DATE')"
)

#: P1-23: the remaining rebuild-carrying events. `WAITING` is not here --
#: it stays ephemeral and unpersisted.
_TERMINAL_TARGET_STATE_SQL = (
    "('TP_HIT','SL_HIT','EXPIRED','AMBIGUOUS','INSUFFICIENT_DATA')"
)

#: One row per unique accepted decision slot -- never one per HTTP retry.
#: `forward_signal_id` is set only when a trackable signal actually sealed.
forward_decision_opportunities = Table(
    "forward_decision_opportunities",
    metadata,
    Column("forward_opportunity_id", String(64), primary_key=True),
    Column("forward_opportunity_identity_version", String, nullable=False),
    Column("evidence_class", String, nullable=False),
    Column("surface", String, nullable=False),
    Column("analysis_contract_version", String, nullable=False),
    Column("asset_family", String, nullable=False),
    Column("instrument", String, nullable=False),
    # NULL for a DAILY_REFERENCE surface, which genuinely has no timeframe.
    Column("timeframe", String, nullable=True),
    Column("data_shape", String, nullable=True),
    Column("trading_style", String, nullable=False),
    Column("requested_strategy_family", String, nullable=False),
    # NULL when the analysis was unavailable, so nothing was selected.
    Column("selected_strategy_family", String, nullable=True),
    Column("direction", String, nullable=True),
    Column("anchor_kind", String, nullable=False),
    Column("anchor_value", String, nullable=False),
    # NULL only for a date-keyed non-trackable surface: no exact instant
    # exists there and none is manufactured.
    Column("analysis_bar_open_time", _TS, nullable=True),
    Column("analysis_bar_close_time", _TS, nullable=True),
    Column("disposition", String, nullable=False),
    Column("feature_version", String, nullable=False),
    Column("strategy_version", String, nullable=False),
    Column("router_version", String, nullable=False),
    Column("risk_version", String, nullable=False),
    Column("generated_at", _TS, nullable=False),
    Column("recorded_at", _TS, nullable=False, server_default=func.now()),
    Column("forward_signal_id", String(64), nullable=True),
    Column("idempotency_key", Uuid, nullable=False),
    CheckConstraint(_FORWARD_ONLY, name="evidence_class"),
    CheckConstraint(f"surface IN {_SURFACE_SQL}", name="surface"),
    CheckConstraint(f"disposition IN {_DISPOSITION_SQL}", name="disposition"),
    CheckConstraint(f"anchor_kind IN {_ANCHOR_KIND_SQL}", name="anchor_kind"),
    CheckConstraint(
        f"forward_opportunity_id ~ {_HEX64}", name="forward_opportunity_id_hex"
    ),
    # A tracked disposition must name its signal; nothing else may.
    CheckConstraint(
        "(disposition = 'TRACKED_SIGNAL') = (forward_signal_id IS NOT NULL)",
        name="tracked_signal_link",
    ),
    CheckConstraint(
        "direction IS NULL OR direction IN ('BUY','SELL','NO_TRADE')",
        name="direction",
    ),
    # P1-24: the stamp must name the algorithm that produced the digest.
    CheckConstraint(
        "forward_opportunity_identity_version = "
        f"'{FORWARD_OPPORTUNITY_IDENTITY_VERSION}'",
        name="identity_version",
    ),
    CheckConstraint(_SURFACE_ANCHOR_MATRIX_SQL, name="surface_anchor_matrix"),
    # A date-keyed cell is the only non-trackable one, and the only place
    # SURFACE_NOT_TRACKABLE belongs.
    CheckConstraint(
        "disposition <> 'SURFACE_NOT_TRACKABLE' OR anchor_kind <> 'BAR_OPEN_UTC'",
        name="not_trackable_disposition",
    ),
    CheckConstraint(
        "disposition <> 'TRACKED_SIGNAL' OR anchor_kind = 'BAR_OPEN_UTC'",
        name="tracked_requires_bar_anchor",
    ),
    ForeignKeyConstraint(
        ["forward_signal_id"],
        ["forward_signals.forward_signal_id"],
        name="fk_forward_decision_opportunities_signal_id",
        ondelete="RESTRICT",
    ),
    Index(
        "ix_forward_decision_opportunities_instrument_recorded_at",
        "instrument",
        "recorded_at",
    ),
    Index("ix_forward_decision_opportunities_disposition", "disposition"),
)

#: Immutable sealed plans. No UPDATE path, and no `dataset_hash` column --
#: ever: its absence is a structural discriminator from historical identity.
forward_signals = Table(
    "forward_signals",
    metadata,
    Column("forward_signal_id", String(64), primary_key=True),
    Column("tracking_slot_key", String(64), nullable=False),
    Column("forward_identity_version", String, nullable=False),
    Column("target_policy_version", String, nullable=False),
    Column("evidence_class", String, nullable=False),
    Column("surface", String, nullable=False),
    Column("analysis_contract_version", String, nullable=False),
    Column("asset_family", String, nullable=False),
    Column("instrument", String, nullable=False),
    # NOT NULL and OHLC-only: only intraday OHLC and crypto are trackable.
    Column("timeframe", String, nullable=False),
    Column("data_shape", String, nullable=False),
    Column("trading_style", String, nullable=False),
    Column("requested_strategy_family", String, nullable=False),
    Column("selected_strategy_family", String, nullable=False),
    Column("direction", String, nullable=False),
    Column("analysis_bar_open_time", _TS, nullable=False),
    Column("analysis_bar_close_time", _TS, nullable=False),
    Column("entry", Numeric, nullable=False),
    Column("stop", Numeric, nullable=False),
    # Canonical `level=price` pairs -- the exact geometry bound into identity.
    Column("target_geometry", Text, nullable=False),
    Column("target_levels_json", Text, nullable=False),
    Column("sealed_at", _TS, nullable=False),
    # The only live admissibility threshold, frozen at seal (A11A §3.2).
    Column("first_admissible_market_key", _TS, nullable=False),
    Column("expires_at", _TS, nullable=False),
    Column("feature_version", String, nullable=False),
    Column("strategy_version", String, nullable=False),
    Column("router_version", String, nullable=False),
    Column("risk_version", String, nullable=False),
    Column("entry_source", String, nullable=True),
    Column("entry_as_of", _TS, nullable=True),
    Column("source_provider", String, nullable=False),
    Column("data_semantics", String, nullable=False),
    Column("capability_provenance_json", Text, nullable=True),
    Column("payload_json", Text, nullable=False),
    Column("payload_digest", String(64), nullable=False),
    Column("idempotency_key", Uuid, nullable=False),
    UniqueConstraint("tracking_slot_key", name="tracking_slot_key"),
    CheckConstraint(_FORWARD_ONLY, name="evidence_class"),
    CheckConstraint(f"surface IN {_SURFACE_SQL}", name="surface"),
    CheckConstraint(f"direction IN {_DIRECTION_SQL}", name="direction"),
    CheckConstraint("data_shape = 'OHLC'", name="data_shape"),
    CheckConstraint("expires_at > sealed_at", name="expiry_after_seal"),
    CheckConstraint(
        "first_admissible_market_key >= analysis_bar_close_time",
        name="admissible_after_analysis_bar",
    ),
    # P1-14: without this a key could precede the seal -- analysis close
    # 10:00, sealed 10:06, key 10:05 -- admitting a bar whose interval began
    # before the signal existed.
    CheckConstraint(
        "first_admissible_market_key >= sealed_at",
        name="admissible_after_seal",
    ),
    # P1-20: no `timeframe_seconds` column exists -- and must not. The bar
    # duration is derived from the canonical `timeframe`, so a stored 600
    # against an `M5` plan is unrepresentable rather than merely rejected.
    CheckConstraint(_TRACKED_SURFACE_MATRIX_SQL, name="tracked_surface_matrix"),
    CheckConstraint(
        f"forward_identity_version = '{FORWARD_SIGNAL_IDENTITY_VERSION}'",
        name="identity_version",
    ),
    CheckConstraint(f"forward_signal_id ~ {_HEX64}", name="forward_signal_id_hex"),
    CheckConstraint(f"tracking_slot_key ~ {_HEX64}", name="tracking_slot_key_hex"),
    CheckConstraint(f"payload_digest ~ {_HEX64}", name="payload_digest_hex"),
    Index("ix_forward_signals_instrument_sealed_at", "instrument", "sealed_at"),
    Index("ix_forward_signals_expires_at", "expires_at"),
)

#: Append-only. `sequence` is arrival order for audit; market order lives in
#: the evidence keys and is what defines first-touch (A11A §6.5).
forward_outcome_events = Table(
    "forward_outcome_events",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("forward_signal_id", String(64), nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("event_type", String, nullable=False),
    Column("target_level", String, nullable=True),
    Column("target_state", String, nullable=True),
    Column("lifecycle_state", String, nullable=True),
    # Frozen evidence payload (A11A §7.2a) -- enough to rebuild and audit
    # the lifecycle with no provider access.
    Column("evidence_market_key", _TS, nullable=True),
    Column("evidence_close_time", _TS, nullable=True),
    Column("evidence_open", Numeric, nullable=True),
    Column("evidence_high", Numeric, nullable=True),
    Column("evidence_low", Numeric, nullable=True),
    Column("evidence_close", Numeric, nullable=True),
    Column("canonical_evidence_digest", String(64), nullable=True),
    # ACQUISITION_COVERAGE fields (A11A §7.2b).
    Column("acquisition_request_id", String, nullable=True),
    Column("requested_timeframe", String, nullable=True),
    Column("requested_window_start", _TS, nullable=True),
    Column("requested_window_end", _TS, nullable=True),
    Column("coverage_watermark", _TS, nullable=True),
    Column("provider", String, nullable=True),
    Column("data_semantics", String, nullable=True),
    Column("provider_as_of", _TS, nullable=True),
    Column("recorded_at", _TS, nullable=False, server_default=func.now()),
    Column("detail_json", Text, nullable=True),
    Column("idempotency_key", String(64), nullable=False),
    UniqueConstraint("forward_signal_id", "sequence", name="forward_signal_id_sequence"),
    UniqueConstraint(
        "forward_signal_id", "idempotency_key", name="forward_signal_id_idempotency_key"
    ),
    CheckConstraint(f"event_type IN {_EVENT_TYPE_SQL}", name="event_type"),
    CheckConstraint(
        f"lifecycle_state IS NULL OR lifecycle_state IN {_LIFECYCLE_SQL}",
        name="lifecycle_state",
    ),
    CheckConstraint("sequence >= 1", name="sequence_positive"),
    CheckConstraint(
        f"canonical_evidence_digest IS NULL OR canonical_evidence_digest ~ {_HEX64}",
        name="canonical_evidence_digest_hex",
    ),
    # Only a successful acquisition may carry a watermark (A11A §7.2b): a
    # failure must never advance it.
    CheckConstraint(
        "coverage_watermark IS NULL OR event_type = 'ACQUISITION_COVERAGE'",
        name="watermark_only_on_coverage",
    ),
    # P1-17: an arbitrary state such as 'WIN' would corrupt A11C rebuild and
    # any later A12 aggregate.
    CheckConstraint(
        f"target_state IS NULL OR target_state IN {_TARGET_STATE_SQL}",
        name="target_state",
    ),
    # P1-18: a row that cannot support the event-only rebuild invariant must
    # not be storable. EVIDENCE_EVALUATED only references an already-admitted
    # market key -- the smallest sufficient contract.
    CheckConstraint(
        "event_type <> 'EVIDENCE_INGESTED' OR ("
        "evidence_market_key IS NOT NULL AND evidence_close_time IS NOT NULL "
        "AND evidence_open IS NOT NULL AND evidence_high IS NOT NULL "
        "AND evidence_low IS NOT NULL AND evidence_close IS NOT NULL "
        "AND canonical_evidence_digest IS NOT NULL AND provider IS NOT NULL "
        "AND data_semantics IS NOT NULL AND provider_as_of IS NOT NULL)",
        name="ingested_payload_complete",
    ),
    CheckConstraint(
        "event_type <> 'EVIDENCE_EVALUATED' OR evidence_market_key IS NOT NULL",
        name="evaluated_references_market_key",
    ),
    CheckConstraint(
        "event_type <> 'ACQUISITION_COVERAGE' OR ("
        "requested_timeframe IS NOT NULL AND requested_window_start IS NOT NULL "
        "AND requested_window_end IS NOT NULL AND coverage_watermark IS NOT NULL "
        "AND provider IS NOT NULL AND provider_as_of IS NOT NULL "
        "AND data_semantics IS NOT NULL)",
        name="coverage_payload_complete",
    ),
    CheckConstraint(
        "requested_window_start IS NULL OR requested_window_end IS NULL "
        "OR requested_window_start <= requested_window_end",
        name="requested_window_ordered",
    ),
    # P1-23: a row that cannot say which target resolved, which state was
    # entered, or where the gap was cannot reproduce the event-only rebuild
    # invariant. OPEN is excluded: it is a live state, so resolving to it
    # would record a resolution that did not happen.
    CheckConstraint(
        "event_type <> 'TARGET_RESOLVED' OR (target_level IS NOT NULL "
        f"AND target_state IS NOT NULL AND target_state IN {_TERMINAL_TARGET_STATE_SQL})",
        name="target_resolved_complete",
    ),
    CheckConstraint(
        "event_type <> 'STATE_CHANGED' OR lifecycle_state IS NOT NULL",
        name="state_changed_requires_state",
    ),
    CheckConstraint(
        "event_type NOT IN ('GAP_RECORDED','EVIDENCE_UNAVAILABLE',"
        "'SESSION_UNVERIFIED') OR evidence_market_key IS NOT NULL",
        name="market_key_required",
    ),
    CheckConstraint(
        "event_type <> 'EVIDENCE_CONFLICT' OR (evidence_market_key IS NOT NULL "
        "AND canonical_evidence_digest IS NOT NULL)",
        name="conflict_requires_evidence",
    ),
    ForeignKeyConstraint(
        ["forward_signal_id"],
        ["forward_signals.forward_signal_id"],
        name="fk_forward_outcome_events_forward_signal_id_forward_signals",
        ondelete="RESTRICT",
    ),
    Index(
        "ix_forward_outcome_events_forward_signal_id_sequence",
        "forward_signal_id",
        "sequence",
    ),
)
