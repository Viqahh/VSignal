"""VSignal Phase 4 rule-based signal engine.

Turns one causal Phase 3 ``FeatureRow`` into a deterministic directional
decision (``BUY`` / ``SELL`` / ``NO_TRADE``) under the frozen
``trend-baseline-v0.1`` strategy. This is a research benchmark, not the
predictive ML layer: no Entry/SL/TP, no risk, no persistence, no probability,
no network.
"""

from .engine import evaluate_signal
from .models import Contribution, Direction, SignalDecision
from .strategy import STRATEGY_VERSION, TREND_BASELINE_V0_1

__all__ = [
    "STRATEGY_VERSION",
    "TREND_BASELINE_V0_1",
    "Contribution",
    "Direction",
    "SignalDecision",
    "evaluate_signal",
]
