"""Typed backtest error hierarchy.

The pure engine raises only these. Raw ``ValueError`` / SQLAlchemy exceptions
are never the normal API surface.
"""

from __future__ import annotations


class BacktestError(Exception):
    """Base class. Never raised directly."""


class BacktestInputError(BacktestError):
    """A supplied dataset, cost config, base-series selection, or mapping
    violates the frozen Phase 7 input contract (bad OHLC, gap, non-canonical
    key, float cost, negative fee, non-finite Decimal, …). Malformed data is
    rejected, never repaired."""


class BacktestCalculationError(BacktestError):
    """An already-validated backtest series unexpectedly made the reused
    Phase 3 / 4 / 5 pipeline raise its own domain error. Carries symbol,
    timeframe, historical index / open_time, and phase; chaining is preserved.
    A normal Phase 4 / Phase 5 ``NO_TRADE`` is control flow, not this error."""


class BacktestPersistenceError(BacktestError):
    """`persist_backtest_run` could not store a completed report: bad/corrupted
    report at the boundary, missing database configuration, or a database
    failure. Raw SQLAlchemy / Phase 6 persistence exceptions are wrapped in
    this (chaining preserved); no secret or database URL appears in the
    message."""
