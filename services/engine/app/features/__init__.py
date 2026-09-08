"""VSignal Phase 3 feature engine.

Converts a validated sequence of closed Binance candles into deterministic,
causal technical features for later signal generation and ML. No signal,
risk, persistence, ML, or network behaviour lives here.
"""

from .engine import calculate_features
from .models import FEATURE_VERSION, FeatureRow

__all__ = ["FEATURE_VERSION", "FeatureRow", "calculate_features"]
