"""VSignal Phase 5 deterministic risk / trade-level engine.

Takes an audited Phase 4 ``SignalDecision`` plus its aligned Phase 3
``FeatureRow`` and closed analysis ``Candle``, and an explicitly supplied
``Decimal`` entry price, and computes the trade plan (Entry, Stop, R, TP1/2/3
at 2R/3R/4R) under the frozen ``risk-v0.1`` config — or an explicit risk
``NO_TRADE`` when the required stop is too wide or ATR cannot form a
meaningful risk distance. No persistence, no execution quote, no costs, no
network.
"""

from .config import RISK_V0_1, RISK_VERSION
from .engine import evaluate_risk
from .models import RiskDecision, Target

__all__ = ["RISK_V0_1", "RISK_VERSION", "RiskDecision", "Target", "evaluate_risk"]
