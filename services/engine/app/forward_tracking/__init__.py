"""A11 forward signal lifecycle and outcome tracking.

Produces `FORWARD_OBSERVED` evidence only. Never `HISTORICAL_SIMULATED`, and
no historical record may ever be relabeled into this package -- there is no
conversion path in either direction.

A11B is the **pure, offline identity and persistence core**: it
owns the frozen vocabularies, both identity digests, the canonical decimal
format, the causal-cut derivation and the three source-of-truth stores.

A11C (`resolver`, `lifecycle`, `policy`) adds the **pure** resolver,
`forward-outcome-policy-v0.1`, the frozen lifecycle graph and
`forward-session-policy-v0.1`.

The package deliberately contains **no** provider call, acquisition job,
API route, scheduler or metric. Ingestion is A11D's; analytics are A12's.
"""

from .domain import (
    ABSENT_VERSION,
    CROSS_ASSET_ASSET_FAMILIES,
    CROSS_ASSET_INSTRUMENT_FAMILIES,
    CROSS_ASSET_TARGET_LEVEL,
    CROSS_ASSET_TRACKED_TIMEFRAMES,
    CRYPTO_TARGET_LEVELS,
    CRYPTO_V3_TRACKED_TIMEFRAMES,
    FORWARD_OPPORTUNITY_IDENTITY_VERSION,
    FORWARD_OUTCOME_POLICY_VERSION,
    FORWARD_SESSION_POLICY_VERSION,
    FORWARD_SIGNAL_IDENTITY_VERSION,
    TRACKED_SURFACE_MATRIX,
    AnchorKind,
    ForwardEventType,
    ForwardEvidenceClass,
    ForwardLifecycleState,
    ForwardSurface,
    ForwardTargetState,
    ForwardTrackingError,
    OpportunityDisposition,
)
from .identity import (
    canonical_decimal,
    canonical_target_levels,
    cross_asset_versions,
    crypto_versions,
    first_admissible_market_key,
    forward_opportunity_id,
    forward_signal_id,
    target_geometry,
    timeframe_seconds,
    tracking_slot_key,
)
from .lifecycle import (
    TERMINAL_STATES,
    TRANSITIONS,
    derive_lifecycle_state,
    require_transition,
)
from .models import (
    ForwardDecisionOpportunity,
    ForwardOutcomeEvent,
    ForwardSignal,
)
from .policy import (
    AbsenceDisposition,
    SessionExpectation,
    SessionFamily,
    VerifiedCalendarState,
    classify_absence,
    expected_close_time,
    forward_session_expectation,
    next_market_key,
    on_canonical_grid,
    session_family_for_signal,
)
from .resolver import (
    ForwardEvidenceBar,
    ForwardResolution,
    ForwardTrackingSnapshot,
    canonical_evidence_digest,
    rebuild,
    resolve,
)

__all__ = [
    "ABSENT_VERSION",
    "CROSS_ASSET_TARGET_LEVEL",
    "CROSS_ASSET_ASSET_FAMILIES",
    "CROSS_ASSET_INSTRUMENT_FAMILIES",
    "CROSS_ASSET_TRACKED_TIMEFRAMES",
    "CRYPTO_TARGET_LEVELS",
    "CRYPTO_V3_TRACKED_TIMEFRAMES",
    "FORWARD_OPPORTUNITY_IDENTITY_VERSION",
    "FORWARD_OUTCOME_POLICY_VERSION",
    "FORWARD_SESSION_POLICY_VERSION",
    "FORWARD_SIGNAL_IDENTITY_VERSION",
    "TERMINAL_STATES",
    "TRACKED_SURFACE_MATRIX",
    "TRANSITIONS",
    "AbsenceDisposition",
    "AnchorKind",
    "ForwardDecisionOpportunity",
    "ForwardEventType",
    "ForwardEvidenceBar",
    "ForwardEvidenceClass",
    "ForwardLifecycleState",
    "ForwardOutcomeEvent",
    "ForwardResolution",
    "ForwardSignal",
    "ForwardSurface",
    "ForwardTargetState",
    "ForwardTrackingError",
    "ForwardTrackingSnapshot",
    "OpportunityDisposition",
    "SessionExpectation",
    "SessionFamily",
    "VerifiedCalendarState",
    "canonical_decimal",
    "canonical_evidence_digest",
    "classify_absence",
    "derive_lifecycle_state",
    "canonical_target_levels",
    "cross_asset_versions",
    "crypto_versions",
    "expected_close_time",
    "first_admissible_market_key",
    "forward_session_expectation",
    "forward_opportunity_id",
    "forward_signal_id",
    "next_market_key",
    "on_canonical_grid",
    "rebuild",
    "require_transition",
    "resolve",
    "session_family_for_signal",
    "target_geometry",
    "timeframe_seconds",
    "tracking_slot_key",
]
