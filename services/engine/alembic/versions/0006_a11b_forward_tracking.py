"""A11B forward tracking: identity + persistence core.

Adds the three A11 source-of-truth stores. Purely additive: no existing
table, constraint or index is touched, so the accepted A5 History/Journal
schema and the Phase 6/7 tables are unchanged.

`forward_signal_state` is deliberately **not** created (A11A OQ-4). Events
are the source of truth, and a materialized cache is added only if A12
demonstrates a real query need.

No `dataset_hash` column exists on any forward table -- and must not. Its
absence is a structural discriminator from historical identity, which always
carries one, so the two identity spaces can never be confused.

Revision ID: 0006_a11b_forward_tracking
Revises: 0005_us100_history_symbol
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_a11b_forward_tracking"
down_revision: str | None = "0005_us100_history_symbol"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TS = sa.DateTime(timezone=True)
_HEX64 = "'^[0-9a-f]{64}$'"
_FORWARD_ONLY = "evidence_class = 'FORWARD_OBSERVED'"
_SURFACE = "('CRYPTO_V3','CROSS_ASSET')"
_DISPOSITION = (
    "('TRACKED_SIGNAL','NO_TRADE','ANALYSIS_UNAVAILABLE',"
    "'SURFACE_NOT_TRACKABLE','PLAN_ALREADY_EXPIRED')"
)
_ANCHOR_KIND = "('BAR_OPEN_UTC','SESSION_DATE','OBSERVED_DATE')"
_LIFECYCLE = (
    "('SEALED','ACTIVE','PARTIALLY_RESOLVED','RESOLVED','EXPIRED',"
    "'INSUFFICIENT_DATA')"
)
_TARGET_STATE = "('OPEN','TP_HIT','SL_HIT','EXPIRED','AMBIGUOUS','INSUFFICIENT_DATA')"
_EVENT_TYPE = (
    "('EVIDENCE_INGESTED','EVIDENCE_EVALUATED','EVIDENCE_CONFLICT',"
    "'TARGET_RESOLVED','STOP_HIT','GAP_RECORDED','EVIDENCE_UNAVAILABLE',"
    "'SESSION_UNVERIFIED','ACQUISITION_COVERAGE','LATE_EVIDENCE_IGNORED',"
    "'EXPIRED','STATE_CHANGED')"
)

#: Frozen A11A §1.4, as SQL (P1-20..P1-24). Mirrors
#: `app/forward_tracking/schema.py`; a migration test keeps the two equal.
_CRYPTO_TF = "('M1','M5','M15','M30','H1','H4','D1')"
_CROSS_INTRADAY_TF = "('M1','M5','M15','M30','H1','H4')"
_CROSS_FAMILY = "('FOREX','METAL','ENERGY','INDEX')"
_TRACKED_SURFACE_MATRIX = (
    "(surface = 'CRYPTO_V3' AND analysis_contract_version = "
    "'decision-support-analysis-v0.3' AND asset_family = 'CRYPTO' "
    f"AND timeframe IN {_CRYPTO_TF} "
    "AND target_geometry ~ '^1=[^;]+;2=[^;]+;3=[^;]+$') OR "
    "(surface = 'CROSS_ASSET' AND analysis_contract_version = "
    f"'cross-asset-analysis-v0.1' AND asset_family IN {_CROSS_FAMILY} "
    f"AND timeframe IN {_CROSS_INTRADAY_TF} "
    "AND target_geometry ~ '^PRIMARY=[^;]+$')"
)
_SURFACE_ANCHOR_MATRIX = (
    "(surface = 'CRYPTO_V3' AND data_shape = 'OHLC' AND timeframe IN "
    f"{_CRYPTO_TF} AND anchor_kind = 'BAR_OPEN_UTC') OR "
    "(surface = 'CROSS_ASSET' AND data_shape = 'OHLC' AND timeframe IN "
    f"{_CROSS_INTRADAY_TF} AND anchor_kind = 'BAR_OPEN_UTC') OR "
    "(surface = 'CROSS_ASSET' AND data_shape = 'OHLC' AND timeframe = 'D1' "
    "AND anchor_kind = 'SESSION_DATE') OR "
    "(surface = 'CROSS_ASSET' AND data_shape = 'DAILY_REFERENCE' "
    "AND timeframe IS NULL AND anchor_kind = 'OBSERVED_DATE')"
)
_TERMINAL_TARGET_STATE = (
    "('TP_HIT','SL_HIT','EXPIRED','AMBIGUOUS','INSUFFICIENT_DATA')"
)
_SIGNAL_IDENTITY_VERSION = "forward-signal-v0.1"
_OPPORTUNITY_IDENTITY_VERSION = "forward-opportunity-v0.1"


#: Append-only protection, following the accepted pattern in
#: `0003_a5_history_journal.py`. These three tables are the audit and
#: rebuild source of truth: a direct UPDATE or DELETE would silently rewrite
#: evidence that A11C must be able to replay and A12 must be able to trust.
#: Function names are kept well inside Postgres's 63-character identifier
#: limit. TRUNCATE is deliberately still permitted so test cleanup works.
_APPEND_ONLY_TABLES = (
    ("forward_decision_opportunities", "fwd_opportunities"),
    ("forward_signals", "fwd_signals"),
    ("forward_outcome_events", "fwd_events"),
)


def _append_only_function(table: str, short: str) -> str:
    return f"""
CREATE FUNCTION vsignal_{short}_no_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '{table} is append-only: % is not permitted', TG_OP;
END;
$$;
"""


def _append_only_trigger(table: str, short: str) -> str:
    return f"""
CREATE TRIGGER trg_{short}_append_only
BEFORE UPDATE OR DELETE ON {table}
FOR EACH ROW EXECUTE FUNCTION vsignal_{short}_no_change();
"""


def upgrade() -> None:
    # forward_signals first: the other two reference it.
    op.create_table(
        "forward_signals",
        sa.Column("forward_signal_id", sa.String(64), primary_key=True),
        sa.Column("tracking_slot_key", sa.String(64), nullable=False),
        sa.Column("forward_identity_version", sa.String(), nullable=False),
        sa.Column("target_policy_version", sa.String(), nullable=False),
        sa.Column("evidence_class", sa.String(), nullable=False),
        sa.Column("surface", sa.String(), nullable=False),
        sa.Column("analysis_contract_version", sa.String(), nullable=False),
        sa.Column("asset_family", sa.String(), nullable=False),
        sa.Column("instrument", sa.String(), nullable=False),
        sa.Column("timeframe", sa.String(), nullable=False),
        sa.Column("data_shape", sa.String(), nullable=False),
        sa.Column("trading_style", sa.String(), nullable=False),
        sa.Column("requested_strategy_family", sa.String(), nullable=False),
        sa.Column("selected_strategy_family", sa.String(), nullable=False),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("analysis_bar_open_time", _TS, nullable=False),
        sa.Column("analysis_bar_close_time", _TS, nullable=False),
        sa.Column("entry", sa.Numeric(), nullable=False),
        sa.Column("stop", sa.Numeric(), nullable=False),
        sa.Column("target_geometry", sa.Text(), nullable=False),
        sa.Column("target_levels_json", sa.Text(), nullable=False),
        sa.Column("sealed_at", _TS, nullable=False),
        sa.Column("first_admissible_market_key", _TS, nullable=False),
        sa.Column("expires_at", _TS, nullable=False),
        sa.Column("feature_version", sa.String(), nullable=False),
        sa.Column("strategy_version", sa.String(), nullable=False),
        sa.Column("router_version", sa.String(), nullable=False),
        sa.Column("risk_version", sa.String(), nullable=False),
        sa.Column("entry_source", sa.String(), nullable=True),
        sa.Column("entry_as_of", _TS, nullable=True),
        sa.Column("source_provider", sa.String(), nullable=False),
        sa.Column("data_semantics", sa.String(), nullable=False),
        sa.Column("capability_provenance_json", sa.Text(), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.UniqueConstraint(
            "tracking_slot_key", name="uq_forward_signals_tracking_slot_key"
        ),
        sa.CheckConstraint(_FORWARD_ONLY, name="ck_forward_signals_evidence_class"),
        sa.CheckConstraint(f"surface IN {_SURFACE}", name="ck_forward_signals_surface"),
        sa.CheckConstraint(
            "direction IN ('BUY','SELL')", name="ck_forward_signals_direction"
        ),
        sa.CheckConstraint("data_shape = 'OHLC'", name="ck_forward_signals_data_shape"),
        sa.CheckConstraint(
            "expires_at > sealed_at", name="ck_forward_signals_expiry_after_seal"
        ),
        sa.CheckConstraint(
            "first_admissible_market_key >= analysis_bar_close_time",
            name="ck_forward_signals_admissible_after_analysis_bar",
        ),
        sa.CheckConstraint(
            "first_admissible_market_key >= sealed_at",
            name="ck_forward_signals_admissible_after_seal",
        ),
        sa.CheckConstraint(
            _TRACKED_SURFACE_MATRIX,
            name="ck_forward_signals_tracked_surface_matrix",
        ),
        sa.CheckConstraint(
            f"forward_identity_version = '{_SIGNAL_IDENTITY_VERSION}'",
            name="ck_forward_signals_identity_version",
        ),
        sa.CheckConstraint(
            f"forward_signal_id ~ {_HEX64}",
            name="ck_forward_signals_forward_signal_id_hex",
        ),
        sa.CheckConstraint(
            f"tracking_slot_key ~ {_HEX64}",
            name="ck_forward_signals_tracking_slot_key_hex",
        ),
        sa.CheckConstraint(
            f"payload_digest ~ {_HEX64}", name="ck_forward_signals_payload_digest_hex"
        ),
    )
    op.create_index(
        "ix_forward_signals_instrument_sealed_at",
        "forward_signals",
        ["instrument", "sealed_at"],
    )
    op.create_index("ix_forward_signals_expires_at", "forward_signals", ["expires_at"])

    op.create_table(
        "forward_decision_opportunities",
        sa.Column("forward_opportunity_id", sa.String(64), primary_key=True),
        sa.Column(
            "forward_opportunity_identity_version", sa.String(), nullable=False
        ),
        sa.Column("evidence_class", sa.String(), nullable=False),
        sa.Column("surface", sa.String(), nullable=False),
        sa.Column("analysis_contract_version", sa.String(), nullable=False),
        sa.Column("asset_family", sa.String(), nullable=False),
        sa.Column("instrument", sa.String(), nullable=False),
        sa.Column("timeframe", sa.String(), nullable=True),
        sa.Column("data_shape", sa.String(), nullable=True),
        sa.Column("trading_style", sa.String(), nullable=False),
        sa.Column("requested_strategy_family", sa.String(), nullable=False),
        sa.Column("selected_strategy_family", sa.String(), nullable=True),
        sa.Column("direction", sa.String(), nullable=True),
        sa.Column("anchor_kind", sa.String(), nullable=False),
        sa.Column("anchor_value", sa.String(), nullable=False),
        sa.Column("analysis_bar_open_time", _TS, nullable=True),
        sa.Column("analysis_bar_close_time", _TS, nullable=True),
        sa.Column("disposition", sa.String(), nullable=False),
        sa.Column("feature_version", sa.String(), nullable=False),
        sa.Column("strategy_version", sa.String(), nullable=False),
        sa.Column("router_version", sa.String(), nullable=False),
        sa.Column("risk_version", sa.String(), nullable=False),
        sa.Column("generated_at", _TS, nullable=False),
        sa.Column(
            "recorded_at", _TS, nullable=False, server_default=sa.func.now()
        ),
        sa.Column("forward_signal_id", sa.String(64), nullable=True),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            _FORWARD_ONLY, name="ck_forward_decision_opportunities_evidence_class"
        ),
        sa.CheckConstraint(
            f"surface IN {_SURFACE}", name="ck_forward_decision_opportunities_surface"
        ),
        sa.CheckConstraint(
            f"disposition IN {_DISPOSITION}",
            name="ck_forward_decision_opportunities_disposition",
        ),
        sa.CheckConstraint(
            f"anchor_kind IN {_ANCHOR_KIND}",
            name="ck_forward_decision_opportunities_anchor_kind",
        ),
        sa.CheckConstraint(
            f"forward_opportunity_id ~ {_HEX64}",
            name="ck_forward_decision_opportunities_forward_opportunity_id_hex",
        ),
        sa.CheckConstraint(
            "(disposition = 'TRACKED_SIGNAL') = (forward_signal_id IS NOT NULL)",
            name="ck_forward_decision_opportunities_tracked_signal_link",
        ),
        sa.CheckConstraint(
            "direction IS NULL OR direction IN ('BUY','SELL','NO_TRADE')",
            name="ck_forward_decision_opportunities_direction",
        ),
        sa.CheckConstraint(
            "forward_opportunity_identity_version = "
            f"'{_OPPORTUNITY_IDENTITY_VERSION}'",
            name="ck_forward_decision_opportunities_identity_version",
        ),
        sa.CheckConstraint(
            _SURFACE_ANCHOR_MATRIX,
            name="ck_forward_decision_opportunities_surface_anchor_matrix",
        ),
        sa.CheckConstraint(
            "disposition <> 'SURFACE_NOT_TRACKABLE' "
            "OR anchor_kind <> 'BAR_OPEN_UTC'",
            name="ck_forward_decision_opportunities_not_trackable_disposition",
        ),
        sa.CheckConstraint(
            "disposition <> 'TRACKED_SIGNAL' OR anchor_kind = 'BAR_OPEN_UTC'",
            name="ck_forward_decision_opportunities_tracked_requires_bar_anchor",
        ),
        sa.ForeignKeyConstraint(
            ["forward_signal_id"],
            ["forward_signals.forward_signal_id"],
            name="fk_forward_decision_opportunities_signal_id",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_forward_decision_opportunities_instrument_recorded_at",
        "forward_decision_opportunities",
        ["instrument", "recorded_at"],
    )
    op.create_index(
        "ix_forward_decision_opportunities_disposition",
        "forward_decision_opportunities",
        ["disposition"],
    )

    op.create_table(
        "forward_outcome_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("forward_signal_id", sa.String(64), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("target_level", sa.String(), nullable=True),
        sa.Column("target_state", sa.String(), nullable=True),
        sa.Column("lifecycle_state", sa.String(), nullable=True),
        sa.Column("evidence_market_key", _TS, nullable=True),
        sa.Column("evidence_close_time", _TS, nullable=True),
        sa.Column("evidence_open", sa.Numeric(), nullable=True),
        sa.Column("evidence_high", sa.Numeric(), nullable=True),
        sa.Column("evidence_low", sa.Numeric(), nullable=True),
        sa.Column("evidence_close", sa.Numeric(), nullable=True),
        sa.Column("canonical_evidence_digest", sa.String(64), nullable=True),
        sa.Column("acquisition_request_id", sa.String(), nullable=True),
        sa.Column("requested_timeframe", sa.String(), nullable=True),
        sa.Column("requested_window_start", _TS, nullable=True),
        sa.Column("requested_window_end", _TS, nullable=True),
        sa.Column("coverage_watermark", _TS, nullable=True),
        sa.Column("provider", sa.String(), nullable=True),
        sa.Column("data_semantics", sa.String(), nullable=True),
        sa.Column("provider_as_of", _TS, nullable=True),
        sa.Column(
            "recorded_at", _TS, nullable=False, server_default=sa.func.now()
        ),
        sa.Column("detail_json", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.UniqueConstraint(
            "forward_signal_id",
            "sequence",
            name="uq_forward_outcome_events_forward_signal_id_sequence",
        ),
        sa.UniqueConstraint(
            "forward_signal_id",
            "idempotency_key",
            name="uq_forward_outcome_events_forward_signal_id_idempotency_key",
        ),
        sa.CheckConstraint(
            f"event_type IN {_EVENT_TYPE}", name="ck_forward_outcome_events_event_type"
        ),
        sa.CheckConstraint(
            f"lifecycle_state IS NULL OR lifecycle_state IN {_LIFECYCLE}",
            name="ck_forward_outcome_events_lifecycle_state",
        ),
        sa.CheckConstraint(
            "sequence >= 1", name="ck_forward_outcome_events_sequence_positive"
        ),
        sa.CheckConstraint(
            f"canonical_evidence_digest IS NULL OR canonical_evidence_digest ~ {_HEX64}",
            name="ck_forward_outcome_events_canonical_evidence_digest_hex",
        ),
        sa.CheckConstraint(
            "coverage_watermark IS NULL OR event_type = 'ACQUISITION_COVERAGE'",
            name="ck_forward_outcome_events_watermark_only_on_coverage",
        ),
        sa.CheckConstraint(
            f"target_state IS NULL OR target_state IN {_TARGET_STATE}",
            name="ck_forward_outcome_events_target_state",
        ),
        sa.CheckConstraint(
            "event_type <> 'EVIDENCE_INGESTED' OR ("
            "evidence_market_key IS NOT NULL AND evidence_close_time IS NOT NULL "
            "AND evidence_open IS NOT NULL AND evidence_high IS NOT NULL "
            "AND evidence_low IS NOT NULL AND evidence_close IS NOT NULL "
            "AND canonical_evidence_digest IS NOT NULL AND provider IS NOT NULL "
            "AND data_semantics IS NOT NULL AND provider_as_of IS NOT NULL)",
            name="ck_forward_outcome_events_ingested_payload_complete",
        ),
        sa.CheckConstraint(
            "event_type <> 'EVIDENCE_EVALUATED' OR evidence_market_key IS NOT NULL",
            name="ck_forward_outcome_events_evaluated_references_market_key",
        ),
        sa.CheckConstraint(
            "event_type <> 'ACQUISITION_COVERAGE' OR ("
            "requested_timeframe IS NOT NULL AND requested_window_start IS NOT NULL "
            "AND requested_window_end IS NOT NULL AND coverage_watermark IS NOT NULL "
            "AND provider IS NOT NULL AND provider_as_of IS NOT NULL "
            "AND data_semantics IS NOT NULL)",
            name="ck_forward_outcome_events_coverage_payload_complete",
        ),
        sa.CheckConstraint(
            "requested_window_start IS NULL OR requested_window_end IS NULL "
            "OR requested_window_start <= requested_window_end",
            name="ck_forward_outcome_events_requested_window_ordered",
        ),
        sa.CheckConstraint(
            "event_type <> 'TARGET_RESOLVED' OR (target_level IS NOT NULL "
            f"AND target_state IS NOT NULL AND target_state IN {_TERMINAL_TARGET_STATE})",
            name="ck_forward_outcome_events_target_resolved_complete",
        ),
        sa.CheckConstraint(
            "event_type <> 'STATE_CHANGED' OR lifecycle_state IS NOT NULL",
            name="ck_forward_outcome_events_state_changed_requires_state",
        ),
        sa.CheckConstraint(
            "event_type NOT IN ('GAP_RECORDED','EVIDENCE_UNAVAILABLE',"
            "'SESSION_UNVERIFIED') OR evidence_market_key IS NOT NULL",
            name="ck_forward_outcome_events_market_key_required",
        ),
        sa.CheckConstraint(
            "event_type <> 'EVIDENCE_CONFLICT' OR ("
            "evidence_market_key IS NOT NULL "
            "AND canonical_evidence_digest IS NOT NULL)",
            name="ck_forward_outcome_events_conflict_requires_evidence",
        ),
        sa.ForeignKeyConstraint(
            ["forward_signal_id"],
            ["forward_signals.forward_signal_id"],
            name="fk_forward_outcome_events_forward_signal_id_forward_signals",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_forward_outcome_events_forward_signal_id_sequence",
        "forward_outcome_events",
        ["forward_signal_id", "sequence"],
    )

    for table, short in _APPEND_ONLY_TABLES:
        op.execute(_append_only_function(table, short))
        op.execute(_append_only_trigger(table, short))


def downgrade() -> None:
    for table, short in _APPEND_ONLY_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{short}_append_only ON {table}")
        op.execute(f"DROP FUNCTION IF EXISTS vsignal_{short}_no_change()")
    op.drop_table("forward_outcome_events")
    op.drop_table("forward_decision_opportunities")
    op.drop_table("forward_signals")
