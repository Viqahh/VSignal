"""A11 forward signal lifecycle and outcome tracking.

Produces `FORWARD_OBSERVED` evidence only. Never `HISTORICAL_SIMULATED`, and
no historical record may ever be relabeled into this package -- there is no
conversion path in either direction.

A11B (this slice) is the **pure, offline identity and persistence core**: it
owns the frozen vocabularies, both identity digests, the canonical decimal
format, the causal-cut derivation and the three source-of-truth stores.

It deliberately contains **no** resolver, lifecycle engine, session policy,
provider call, acquisition job, API route or metric. Outcome resolution is
A11C's; ingestion is A11D's; analytics are A12's.
"""

from .domain import (
    ABSENT_VERSION,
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
from .models import (
    ForwardDecisionOpportunity,
    ForwardOutcomeEvent,
    ForwardSignal,
)

__all__ = [
    "ABSENT_VERSION",
    "CROSS_ASSET_TARGET_LEVEL",
    "CROSS_ASSET_TRACKED_TIMEFRAMES",
    "CRYPTO_TARGET_LEVELS",
    "CRYPTO_V3_TRACKED_TIMEFRAMES",
    "FORWARD_OPPORTUNITY_IDENTITY_VERSION",
    "FORWARD_OUTCOME_POLICY_VERSION",
    "FORWARD_SESSION_POLICY_VERSION",
    "FORWARD_SIGNAL_IDENTITY_VERSION",
    "TRACKED_SURFACE_MATRIX",
    "AnchorKind",
    "ForwardDecisionOpportunity",
    "ForwardEventType",
    "ForwardEvidenceClass",
    "ForwardLifecycleState",
    "ForwardOutcomeEvent",
    "ForwardSignal",
    "ForwardSurface",
    "ForwardTargetState",
    "ForwardTrackingError",
    "OpportunityDisposition",
    "canonical_decimal",
    "canonical_target_levels",
    "cross_asset_versions",
    "crypto_versions",
    "first_admissible_market_key",
    "forward_opportunity_id",
    "forward_signal_id",
    "target_geometry",
    "timeframe_seconds",
    "tracking_slot_key",
]
