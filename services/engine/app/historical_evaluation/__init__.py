"""A10 historical signal evaluation (``historical-evaluation-v0.2``).

A10B1 implemented the frozen domain identities and the seven-timeframe
historical outcome resolver. A10B2A adds the pure, offline dataset core:
the frozen universe, the streaming series scanner, gap/segment detection,
the manifest and the deterministic dataset hash.

Provider acquisition, pagination, persistence, opportunity generation,
replay, aggregation, the report contract, API and UI are later A10B
slices and are deliberately absent. Nothing here performs I/O.

Produces `HISTORICAL_SIMULATED` evidence only. Never `FORWARD_OBSERVED`.
"""

from __future__ import annotations

from .dataset import (
    CANONICAL_SERIES_KEYS,
    DATASET_PROVIDER_IDENTITY,
    DATASET_SYMBOLS,
    DATASET_TIMEFRAMES,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
    DatasetGap,
    DatasetSegment,
    DatasetSeriesKey,
    DatasetSeriesScan,
    DatasetSeriesSummary,
    HistoricalDatasetHasher,
    HistoricalDatasetManifest,
    SyntheticDatasetManifest,
    build_synthetic_manifest,
    canonical_timestamp,
    finalize_manifest,
    scan_series,
)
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
    HistoricalDatasetError,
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
    "CANONICAL_SERIES_KEYS",
    "DATASET_PROVIDER_IDENTITY",
    "DATASET_SYMBOLS",
    "DATASET_TIMEFRAMES",
    "DatasetGap",
    "DatasetSegment",
    "DatasetSeriesKey",
    "DatasetSeriesScan",
    "DatasetSeriesSummary",
    "FROZEN_WINDOW_END",
    "FROZEN_WINDOW_START",
    "HISTORICAL_DATASET_VERSION",
    "HistoricalDatasetError",
    "HistoricalDatasetHasher",
    "HistoricalDatasetManifest",
    "SyntheticDatasetManifest",
    "build_synthetic_manifest",
    "canonical_timestamp",
    "finalize_manifest",
    "scan_series",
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
