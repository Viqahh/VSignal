"""Stable, sanitized error codes for the A3A decision-support analysis
orchestration pipeline.

Every failure raised by `app.analysis` is one of these named subclasses,
carrying a stable machine-readable `code` and a plain, safe message — never
a raw stack trace, a bare `repr()` of internal state, a raw third-party
error body, or a secret. A future A3B (or any other caller) maps these
codes to its own response shape; no HTTP status is assigned here, since
that mapping decision belongs to the boundary layer that actually serves
HTTP, not to this provider-neutral analysis core.
"""

from __future__ import annotations


class AnalysisError(Exception):
    """Base class. Never raised directly."""

    code = "ANALYSIS_ERROR"


class EmptyMarketDataError(AnalysisError):
    """The trusted candle sequence supplied to the analysis pipeline was
    empty. Never silently treated as "no analysis" — an explicit error."""

    code = "EMPTY_MARKET_DATA"


class InvalidMarketDataError(AnalysisError):
    """The trusted candle sequence violated an existing engine contract
    (mixed symbol/timeframe, a non-closed candle, a non-canonical
    symbol/timeframe, a chronological gap/duplicate/out-of-order entry, or
    a non-finite computed feature), or carried a candle timestamp
    (`open_time`/`close_time`/`fetched_at`) that is not exact,
    timezone-aware UTC. Wraps `app.features`'
    `FeatureInputError`/`FeatureCalculationError` without exposing their
    raw type to callers outside this package."""

    code = "INVALID_MARKET_DATA"


class InsufficientFeatureHistoryError(AnalysisError):
    """The latest `FeatureRow` aligned to the latest closed candle is not
    `is_ready` — there is not enough warm-up history for a deterministic
    analysis. Distinct from `evaluate_signal`'s own graceful
    `FEATURES_NOT_READY` handling: A3A requires a ready row before it will
    build a product-level analysis at all."""

    code = "INSUFFICIENT_FEATURE_HISTORY"


class MisalignedAnalysisInputError(AnalysisError):
    """Two otherwise individually valid trusted inputs do not describe the
    same analysis — e.g. a `ReferenceQuote` whose `symbol` does not match
    the candle sequence's own symbol, or an internal candle/FeatureRow
    alignment invariant that unexpectedly failed."""

    code = "MISALIGNED_ANALYSIS_INPUT"


class InvalidReferenceQuoteError(AnalysisError):
    """A supplied `ReferenceQuote` itself is invalid — a non-finite or
    non-positive price, a symbol outside the canonical product universe,
    or a timestamp that is not exact, timezone-aware UTC."""

    code = "INVALID_REFERENCE_QUOTE"


class ExplanationContextUnrepresentableRiskStateError(AnalysisError):
    """A1's `AnalysisContext`/`RiskContext` (v0.1) cannot truthfully
    represent this analysis's risk state: the Technical Bias is
    directional, A3A's own `risk_scenario.status` is `AVAILABLE` (a
    trusted `ReferenceQuote` existed and `evaluate_risk()` actually ran),
    but the resulting `RiskDecision.entry` is `None` — a combination A1's
    `build_analysis_context()` cannot distinguish from "no reference
    quote was ever supplied" (`RiskContextStatus.UNAVAILABLE_NO_REFERENCE_
    ENTRY`). Raised only by `AnalysisBuildResult.build_analysis_context()`,
    never by `build_analysis_snapshot()` itself — the deterministic
    `DecisionSupportAnalysis` snapshot (`market_overview`/
    `technical_analysis`/`risk_scenario`) is unaffected and remains fully
    valid; only building A1's *own* context for a subsequent AI
    Explanation call is refused. A future A3B caller must catch this and
    degrade *only* AI Explanation to unavailable, never the deterministic
    snapshot already produced."""

    code = "EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE"
