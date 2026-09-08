"""Phase 4 error hierarchy. Kept separate from market-data and feature errors."""

from __future__ import annotations


class SignalError(Exception):
    """Base class. Never raised directly."""


class SignalInputError(SignalError):
    """The supplied FeatureRow violates the signal-engine input contract:
    wrong feature version, non-canonical symbol/timeframe, a corrupted ready
    row (missing / non-finite scoring field), or both breakout and breakdown
    true at once.
    """


class SignalCalculationError(SignalError):
    """An internal invariant broke: score outside the allowed range, or the
    contribution audit trail does not reconcile with the reported scores.
    """
