"""Stable A10 historical-evaluation error surface.

Deliberately small. Only *input-contract* violations raise; ordinary
market-evidence insufficiency is a normal result
(``TargetState.INSUFFICIENT_DATA``), never an exception.
"""

from __future__ import annotations

__all__ = [
    "HistoricalEvaluationError",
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
