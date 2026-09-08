"""Phase 5 error hierarchy. Distinct from market-data, feature, and signal errors."""

from __future__ import annotations


class RiskError(Exception):
    """Base class. Never raised directly."""


class RiskInputError(RiskError):
    """The inputs violate the risk-engine contract: metadata/version/alignment
    mismatch, non-canonical symbol/timeframe, a directional signal with a
    non-ready or corrupted FeatureRow, a non-closed analysis candle, or an
    invalid (non-Decimal / non-finite / non-positive) entry price.
    """


class RiskCalculationError(RiskError):
    """An internal invariant broke after calculation: risk distance <= 0,
    ``R != abs(entry - stop)``, broken target ordering, or a target R-multiple
    that does not reconcile.
    """
