"""Phase 3 error types.

Kept separate from ``MarketDataInvalid`` so the failure mode is unambiguous:

* ``FeatureInputError`` — the caller passed a Candle sequence that violates the
  feature-engine input contract (mixed symbol/timeframe, unclosed candle,
  out-of-order / duplicate / gapped, or an invalid Candle).
* ``FeatureCalculationError`` — a computed feature value came out non-finite,
  which indicates a bug in the feature math rather than bad input.
"""

from __future__ import annotations


class FeatureError(Exception):
    """Base class. Never raised directly."""


class FeatureInputError(FeatureError):
    pass


class FeatureCalculationError(FeatureError):
    pass
