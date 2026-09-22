"""A10 historical signal evaluation (``historical-evaluation-v0.2``).

A10B1 implements the pure foundation only: the frozen domain identities
and the seven-timeframe historical outcome resolver. Dataset acquisition,
opportunity generation, replay, aggregation, the report contract, API and
UI are later A10B slices and are deliberately absent.

Produces `HISTORICAL_SIMULATED` evidence only. Never `FORWARD_OBSERVED`.
"""

from __future__ import annotations

from .domain import (
    HISTORICAL_DATASET_VERSION,
    HISTORICAL_EVALUATION_VERSION,
    HISTORICAL_OUTCOME_POLICY_VERSION,
    EvidenceClass,
    HistoricalResolution,
    HistoricalTargetOutcome,
    TargetState,
)
from .errors import (
    HistoricalEvaluationError,
    InconsistentLowerTimeframeInputError,
    InvalidBarrierGeometryError,
    InvalidBarrierSideError,
    NonUtcTimestampError,
    UnsupportedHistoricalTimeframeError,
)
from .outcomes import (
    LOWER_TIMEFRAME_PREFERENCE,
    SUPPORTED_BASE_TIMEFRAMES,
    resolve_target_historical,
)

__all__ = [
    "HISTORICAL_DATASET_VERSION",
    "HISTORICAL_EVALUATION_VERSION",
    "HISTORICAL_OUTCOME_POLICY_VERSION",
    "EvidenceClass",
    "HistoricalEvaluationError",
    "HistoricalResolution",
    "HistoricalTargetOutcome",
    "InconsistentLowerTimeframeInputError",
    "InvalidBarrierGeometryError",
    "InvalidBarrierSideError",
    "LOWER_TIMEFRAME_PREFERENCE",
    "NonUtcTimestampError",
    "SUPPORTED_BASE_TIMEFRAMES",
    "TargetState",
    "UnsupportedHistoricalTimeframeError",
    "resolve_target_historical",
]
