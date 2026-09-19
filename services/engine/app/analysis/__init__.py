"""A3A — Decision-Support Analysis Orchestration Core.

Composes the already-accepted, unmodified production engines
(`app.features.calculate_features` -> `app.signals.evaluate_signal` ->
optional `app.risk.evaluate_risk`) into one deterministic
`DecisionSupportAnalysis`, and retains the authoritative candle/features/
signal/risk objects needed to build A1's `AnalysisContext` and A2's
`ChartReviewContext`. No HTTP endpoint, no network access, no AI provider
call lives here — see `docs/A3_DECISION_SUPPORT_API.md`.
"""

from .errors import (
    AnalysisError,
    EmptyMarketDataError,
    ExplanationContextUnrepresentableRiskStateError,
    InsufficientFeatureHistoryError,
    InvalidMarketDataError,
    InvalidReferenceQuoteError,
    MisalignedAnalysisInputError,
)
from .models import (
    DECISION_SUPPORT_ANALYSIS_VERSION,
    AnalysisVersions,
    DecisionSupportAnalysis,
    MarketOverview,
    ReferenceQuote,
    RiskScenario,
    RiskScenarioStatus,
    TechnicalAnalysis,
    build_reference_quote,
)
from .service import AnalysisBuildResult, build_analysis_snapshot

__all__ = [
    "DECISION_SUPPORT_ANALYSIS_VERSION",
    "AnalysisBuildResult",
    "AnalysisError",
    "AnalysisVersions",
    "DecisionSupportAnalysis",
    "EmptyMarketDataError",
    "ExplanationContextUnrepresentableRiskStateError",
    "InsufficientFeatureHistoryError",
    "InvalidMarketDataError",
    "InvalidReferenceQuoteError",
    "MarketOverview",
    "MisalignedAnalysisInputError",
    "ReferenceQuote",
    "RiskScenario",
    "RiskScenarioStatus",
    "TechnicalAnalysis",
    "build_analysis_snapshot",
    "build_reference_quote",
]
