"""Typed backtest error hierarchy.

The pure engine raises only these. Raw ``ValueError`` / SQLAlchemy exceptions
are never the normal API surface.
"""

from __future__ import annotations


class BacktestError(Exception):
    """Base class. Never raised directly."""


class BacktestInputError(BacktestError):
    """A supplied dataset, cost config, or mapping violates the frozen
    Phase 7 input contract (bad OHLC, gap, non-canonical key, float cost,
    negative fee, …). Malformed data is rejected, never repaired."""
