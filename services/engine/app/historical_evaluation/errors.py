"""Stable A10 historical-evaluation error surface.

Deliberately small. Only *input-contract* violations raise; ordinary
market-evidence insufficiency is a normal result
(``TargetState.INSUFFICIENT_DATA``), never an exception.
"""

from __future__ import annotations

__all__ = [
    "HistoricalEvaluationError",
    "HistoricalDatasetError",
    "InvalidDatasetUniverseError",
    "DatasetCandleMismatchError",
    "CandleOutOfWindowError",
    "CandleNotClosedError",
    "DuplicateCandleError",
    "OutOfOrderCandleError",
    "OffGridCandleError",
    "IncompleteDatasetError",
    "DatasetHashStreamError",
    "UnsealedManifestError",
    "PersistedDatasetError",
    "HistoricalAcquisitionError",
    "UnsupportedHistoricalTimeframeError",
    "InvalidBarrierSideError",
    "InvalidBarrierGeometryError",
    "NonUtcTimestampError",
    "InconsistentLowerTimeframeInputError",
]


class HistoricalEvaluationError(Exception):
    """Base class for A10 historical-evaluation input-contract errors."""

    code = "HISTORICAL_EVALUATION_ERROR"


class UnsupportedHistoricalTimeframeError(HistoricalEvaluationError):
    code = "UNSUPPORTED_HISTORICAL_TIMEFRAME"


class InvalidBarrierSideError(HistoricalEvaluationError):
    code = "INVALID_BARRIER_SIDE"


class InvalidBarrierGeometryError(HistoricalEvaluationError):
    code = "INVALID_BARRIER_GEOMETRY"


class NonUtcTimestampError(HistoricalEvaluationError):
    code = "NON_UTC_TIMESTAMP"


class InconsistentLowerTimeframeInputError(HistoricalEvaluationError):
    """A lower-timeframe series whose *metadata* contradicts its key.

    This is an input-contract error, not evidence insufficiency: a caller
    labelled a series ``M5`` but handed candles of another timeframe or
    another symbol. Evidence that is merely incomplete or inconsistent in
    *coverage* is never an error -- that candidate is skipped and the next
    accepted candidate is tried (see ``outcomes``).
    """

    code = "INCONSISTENT_LOWER_TIMEFRAME_INPUT"


# --------------------------------------------------------------------------- #
# A10B2A dataset core
#
# A detected GAP is never an error -- it is legitimate manifest evidence
# (accepted design §6.3). Only genuine input-contract violations raise.
# --------------------------------------------------------------------------- #


class HistoricalDatasetError(HistoricalEvaluationError):
    """Base class for `historical-dataset-v0.1` input-contract errors."""

    code = "HISTORICAL_DATASET_ERROR"


class InvalidDatasetUniverseError(HistoricalDatasetError):
    """Symbol/timeframe/window/provider outside the accepted frozen universe,
    or window bounds that do not align to the timeframe grid."""

    code = "INVALID_DATASET_UNIVERSE"


class DatasetCandleMismatchError(HistoricalDatasetError):
    """A candle's provider/market/symbol/timeframe contradicts its series."""

    code = "DATASET_CANDLE_MISMATCH"


class CandleOutOfWindowError(HistoricalDatasetError):
    """A candle falls outside the frozen evaluation window. The dataset core
    validates already-materialized data and never silently clips it."""

    code = "CANDLE_OUT_OF_WINDOW"


class CandleNotClosedError(HistoricalDatasetError):
    code = "CANDLE_NOT_CLOSED"


class DuplicateCandleError(HistoricalDatasetError):
    code = "DUPLICATE_CANDLE_OPEN_TIME"


class OutOfOrderCandleError(HistoricalDatasetError):
    """Candles must arrive in ascending open-time order. The core verifies
    order; it never repairs it."""

    code = "OUT_OF_ORDER_CANDLE"


class OffGridCandleError(HistoricalDatasetError):
    """An open time that is not an exact integral number of intervals from
    the window start -- the series is off-grid, not merely gapped."""

    code = "OFF_GRID_CANDLE"


class IncompleteDatasetError(HistoricalDatasetError):
    """A finalized manifest must cover every accepted symbol x timeframe
    series; a wholly empty or missing series is not a valid dataset."""

    code = "INCOMPLETE_DATASET"


class UnsealedManifestError(HistoricalDatasetError):
    """A production `HistoricalDatasetManifest` was constructed without the
    seal minted by a successfully finalized `HistoricalDatasetHasher`, or
    with a digest that is not that hasher's own.

    The production manifest is evidence that a specific pass-2 stream was
    validated end to end. A syntactically valid hex string is not that
    evidence, so it cannot stand in for it.
    """

    code = "UNSEALED_MANIFEST"


class PersistedDatasetError(HistoricalDatasetError):
    """The persisted dataset on disk is unusable: a corrupt record, a
    checkpoint ahead of durable bytes, an incompatible snapshot, or a
    manifest sidecar that disagrees with the candles it claims to
    describe.

    Persistence is an operational storage layer, not a second source of
    truth: a fault here is always an error, never something to repair by
    guessing at the missing bytes.
    """

    code = "PERSISTED_DATASET"


class HistoricalAcquisitionError(HistoricalDatasetError):
    """Acquisition could not make deterministic forward progress -- a
    non-advancing cursor, out-of-order provider output, or a transient
    provider failure that survived the bounded retry policy.

    Raised with the original cause attached; acquisition never silently
    skips a page or bridges a gap it could not fetch.
    """

    code = "HISTORICAL_ACQUISITION"


class DatasetHashStreamError(HistoricalDatasetError):
    """The second-pass candle stream does not match the summaries the hasher
    was constructed with (missing, duplicated, reordered, or miscounted)."""

    code = "DATASET_HASH_STREAM"
