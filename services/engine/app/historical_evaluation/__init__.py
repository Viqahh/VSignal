"""A10 historical signal evaluation (``historical-evaluation-v0.2``).

A10B1 implemented the frozen domain identities and the seven-timeframe
historical outcome resolver. A10B2A adds the pure, offline dataset core:
the frozen universe, the streaming series scanner, gap/segment detection,
the manifest and the deterministic dataset hash.

Provider acquisition, pagination, persistence, opportunity generation,
replay, aggregation, the report contract, API and UI are later A10B
slices and are deliberately absent. Nothing here performs I/O.

A10B3A adds only a proposed multi-market universe and pure session metadata
contract. A10B4 adds the offline deterministic replay seam over the sealed
v0.2 cross-asset series, and A10B5 adds Stage-C outcome resolution, streaming
aggregation and the deterministic report core on top of it. Both are
provider-free: nothing in this package performs a network request.

Produces `HISTORICAL_SIMULATED` evidence only. Never `FORWARD_OBSERVED`.
"""

from __future__ import annotations

from .aggregation import (
    AGGREGATION_CONTRACT_VERSION,
    CROSS_ASSET_TARGET_POLICY,
    AggregationError,
    DecisionClass,
    Observation,
    ShardAggregate,
    metrics_for,
    reconcile,
    stage_c,
)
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
from .full_replay import (
    REPLAY_YEARS,
    FullReplayError,
    FullReplayPreflight,
    FullReplayRun,
    preflight_full_replay,
    run_full_replay,
    verify_full_replay_report,
)
from .multimarket import (
    ACCEPTED_CRYPTO_DATASET_HASH,
    HISTORICAL_UNIVERSE,
    PROPOSED_MULTI_MARKET_DATASET_VERSION,
    HistoricalAssetClass,
    HistoricalEligibility,
    HistoricalInstrumentContract,
    historical_contract_for,
)
from .outcomes import (
    LOWER_TIMEFRAME_PREFERENCE,
    SUPPORTED_BASE_TIMEFRAMES,
    resolve_target_historical,
)
from .sessions import (
    SessionExpectation,
    SessionFamily,
    VerifiedCalendarState,
    classify_session_time,
)

__all__ = [
    "AGGREGATION_CONTRACT_VERSION",
    "AggregationError",
    "CANONICAL_SERIES_KEYS",
    "CROSS_ASSET_TARGET_POLICY",
    "DecisionClass",
    "FullReplayError",
    "FullReplayPreflight",
    "FullReplayRun",
    "Observation",
    "REPLAY_YEARS",
    "ShardAggregate",
    "metrics_for",
    "preflight_full_replay",
    "reconcile",
    "run_full_replay",
    "stage_c",
    "verify_full_replay_report",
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
    "ACCEPTED_CRYPTO_DATASET_HASH",
    "HISTORICAL_UNIVERSE",
    "PROPOSED_MULTI_MARKET_DATASET_VERSION",
    "HistoricalAssetClass",
    "HistoricalEligibility",
    "HistoricalInstrumentContract",
    "historical_contract_for",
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
    "SessionExpectation",
    "SessionFamily",
    "VerifiedCalendarState",
    "classify_session_time",
    "resolve_target_historical",
]
