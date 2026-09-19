"""A3A analysis pipeline: `build_analysis_snapshot(candles, reference_quote)`.

Composes the already-accepted, unmodified production engines —
`app.features.calculate_features` -> `app.signals.evaluate_signal` ->
optional `app.risk.evaluate_risk` — into one deterministic
`DecisionSupportAnalysis`, and retains the exact same authoritative
candle/features/signal/risk objects so a caller can build the server-owned
A1 `AnalysisContext` and A2 `ChartReviewContext` from them without ever
hand-constructing a lookalike dictionary. No network access, no AI
provider call, no HTTP parsing — this module has no runtime dependency on
`GEMINI_API_KEY` or any provider availability.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.chart_review.context import ChartReviewContext
from app.chart_review.context import build_chart_review_context as _build_chart_review_context
from app.explanations.context import AnalysisContext
from app.explanations.context import build_analysis_context as _build_analysis_context
from app.features import calculate_features
from app.features.errors import FeatureCalculationError, FeatureInputError
from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.risk import evaluate_risk
from app.risk.models import RiskDecision
from app.signals import evaluate_signal
from app.signals.models import Direction, SignalDecision

from .errors import (
    EmptyMarketDataError,
    ExplanationContextUnrepresentableRiskStateError,
    InsufficientFeatureHistoryError,
    InvalidMarketDataError,
    MisalignedAnalysisInputError,
)
from .models import (
    DECISION_SUPPORT_ANALYSIS_VERSION,
    DecisionSupportAnalysis,
    MarketOverview,
    ReferenceQuote,
    RiskScenario,
    RiskScenarioStatus,
    TechnicalAnalysis,
    _canonical_versions,
)


def _require_utc(value: datetime, name: str) -> None:
    """Reject anything that is not exactly UTC — a naive datetime (whose
    `utcoffset()` is `None`) or a timezone-aware datetime at a non-zero
    offset (e.g. `+07:00`) are both rejected. Only an offset of exactly
    `timedelta(0)` passes. The same semantic rule A1's/A2's own accepted
    context builders already enforce (`_require_utc` in
    `app.explanations.context`/`app.chart_review.context`) — applied here,
    at the A3A boundary, so a snapshot can never be built from a candle
    whose timestamps would later fail those builders."""
    if value.utcoffset() != timedelta(0):
        raise InvalidMarketDataError(
            f"{name} must be a timezone-aware UTC (+00:00) datetime, got {value!r}"
        )


@dataclass(frozen=True)
class AnalysisBuildResult:
    """The full result of one `build_analysis_snapshot()` call: the
    public-shaped `analysis` snapshot, plus the exact authoritative
    domain objects it was built from — so a caller can construct A1's
    `AnalysisContext` / A2's `ChartReviewContext` from the *same* candle,
    features, signal, and risk decision, never a freshly re-derived or
    hand-shaped copy."""

    analysis: DecisionSupportAnalysis
    candle: Candle
    features: FeatureRow
    signal: SignalDecision
    risk_decision: RiskDecision | None
    market_data_as_of: datetime
    recent_candles: tuple[Candle, ...]

    def build_analysis_context(self) -> AnalysisContext:
        """Build A1's server-owned `AnalysisContext` from this result's
        own candle/features/signal/risk — never a re-fetched or
        hand-shaped substitute. A1's own `build_analysis_context()`
        requires `risk=None` whenever the Technical Bias is `NO_TRADE`
        (risk-v0.1's own fast-path carries no meaningful trade-level
        data for a non-directional signal); this mirrors that invariant
        rather than forwarding a `RiskDecision` A1 would reject.

        Raises `ExplanationContextUnrepresentableRiskStateError` instead
        of silently building a misleading A1 context when the Technical
        Bias is directional, A3A's own `risk_scenario.status` is
        `AVAILABLE` (a trusted quote existed and `evaluate_risk()` ran),
        but `risk_decision.entry` is `None` — A1 v0.1 cannot distinguish
        that state from "no reference quote was ever supplied" and would
        otherwise report `RiskContextStatus.UNAVAILABLE_NO_REFERENCE_
        ENTRY`, contradicting this result's own `risk_scenario.status`.
        This never affects the deterministic snapshot itself (`self.
        analysis` remains fully valid) — only building A1's context for a
        subsequent AI Explanation call is refused; a future A3B must
        catch this and degrade only AI Explanation to unavailable."""
        risk_scenario = self.analysis.risk_scenario
        if (
            self.signal.direction is not Direction.NO_TRADE
            and risk_scenario.status is RiskScenarioStatus.AVAILABLE
            and self.risk_decision is not None
            and self.risk_decision.entry is None
        ):
            raise ExplanationContextUnrepresentableRiskStateError(
                "a trusted reference quote existed and evaluate_risk() ran "
                "for this directional Technical Bias, but the resulting "
                "RiskDecision.entry is None — A1 v0.1's AnalysisContext "
                "cannot represent this without falsely reporting "
                "UNAVAILABLE_NO_REFERENCE_ENTRY; degrade only AI "
                "Explanation to unavailable for this analysis"
            )
        risk_for_context = (
            None if self.signal.direction is Direction.NO_TRADE else self.risk_decision
        )
        return _build_analysis_context(
            candle=self.candle,
            features=self.features,
            signal=self.signal,
            risk=risk_for_context,
            entry_source=risk_scenario.entry_source,
            entry_as_of=risk_scenario.entry_as_of,
            market_data_as_of=self.market_data_as_of,
        )

    def build_chart_review_context(
        self, *, max_recent_bars: int | None = None
    ) -> ChartReviewContext:
        """Build A2's server-owned `ChartReviewContext` from this result's
        own candle/features/signal. `recent_candles` is always derived
        from this result's own trusted window (the same input candles
        `build_analysis_snapshot()` was given) — there is no parameter
        that accepts caller-supplied `Candle` objects. `max_recent_bars`
        is a harmless, non-authoritative sizing option: when given, only
        the most recent `max_recent_bars` entries of this result's own
        trusted window are used; it can only shrink the window, never
        substitute a different one."""
        if max_recent_bars is None:
            recent_candles = self.recent_candles
        elif max_recent_bars < 0:
            raise ValueError("max_recent_bars must be >= 0")
        elif max_recent_bars == 0:
            recent_candles = ()
        else:
            recent_candles = self.recent_candles[-max_recent_bars:]

        return _build_chart_review_context(
            symbol=self.candle.symbol,
            timeframe=self.candle.timeframe,
            candle=self.candle,
            features=self.features,
            signal=self.signal,
            market_data_as_of=self.market_data_as_of,
            recent_candles=recent_candles,
        )


def build_analysis_snapshot(
    candles: Sequence[Candle],
    reference_quote: ReferenceQuote | None = None,
) -> AnalysisBuildResult:
    """Build one deterministic `DecisionSupportAnalysis` from a trusted,
    ordered sequence of closed `Candle` objects and an optional trusted
    `ReferenceQuote`.

    No network access occurs here. `candles` must already be
    authoritative, normalized, closed candles — the caller (a future A3B
    data-source adapter) is responsible for fetching them; this function
    only validates and composes.
    """
    candle_list = list(candles)
    if not candle_list:
        raise EmptyMarketDataError("candle sequence must not be empty")

    for i, candle in enumerate(candle_list):
        _require_utc(candle.open_time, f"candles[{i}].open_time")
        _require_utc(candle.close_time, f"candles[{i}].close_time")
        _require_utc(candle.fetched_at, f"candles[{i}].fetched_at")

    try:
        feature_rows = calculate_features(candle_list)
    except (FeatureInputError, FeatureCalculationError) as exc:
        raise InvalidMarketDataError(str(exc)) from exc

    latest_candle = candle_list[-1]
    latest_features = feature_rows[-1]

    # `calculate_features` guarantees one FeatureRow per input Candle,
    # aligned by open_time, in input order — never trust that silently.
    if latest_features.open_time != latest_candle.open_time:
        raise MisalignedAnalysisInputError(
            "latest FeatureRow is not aligned to the latest closed candle "
            f"(feature open_time={latest_features.open_time.isoformat()}, "
            f"candle open_time={latest_candle.open_time.isoformat()})"
        )

    if not latest_features.is_ready:
        raise InsufficientFeatureHistoryError(
            "latest FeatureRow is not ready for deterministic analysis "
            f"(insufficient warm-up history at {latest_candle.open_time.isoformat()})"
        )

    signal = evaluate_signal(latest_features)

    market_data_as_of = latest_candle.fetched_at

    risk_decision: RiskDecision | None = None
    entry_source: str | None = None
    entry_as_of: datetime | None = None
    if reference_quote is not None:
        if reference_quote.symbol != latest_candle.symbol:
            raise MisalignedAnalysisInputError(
                f"reference quote symbol {reference_quote.symbol!r} does not "
                f"match analysis symbol {latest_candle.symbol!r}"
            )
        risk_decision = evaluate_risk(
            signal, latest_features, latest_candle, reference_quote.price
        )
        entry_source = reference_quote.source
        entry_as_of = reference_quote.as_of

    risk_scenario = _build_risk_scenario(
        latest_candle,
        risk_decision,
        reference_quote,
        entry_source=entry_source,
        entry_as_of=entry_as_of,
    )

    market_overview = MarketOverview(
        symbol=latest_candle.symbol,
        timeframe=latest_candle.timeframe,
        latest_closed_candle=latest_candle,
        features=latest_features,
        market_data_as_of=market_data_as_of,
        market_data_provider=latest_candle.provider,
    )

    technical_analysis = TechnicalAnalysis(
        technical_bias=signal.direction,
        technical_score=signal.technical_score,
        signal_strength=signal.signal_strength,
        contributions=signal.contributions,
        quality_notes=signal.quality_reasons,
    )

    analysis = DecisionSupportAnalysis(
        contract_version=DECISION_SUPPORT_ANALYSIS_VERSION,
        market_overview=market_overview,
        technical_analysis=technical_analysis,
        risk_scenario=risk_scenario,
        versions=_canonical_versions(),
    )

    return AnalysisBuildResult(
        analysis=analysis,
        candle=latest_candle,
        features=latest_features,
        signal=signal,
        risk_decision=risk_decision,
        market_data_as_of=market_data_as_of,
        recent_candles=tuple(candle_list),
    )


def _build_risk_scenario(
    candle: Candle,
    risk_decision: RiskDecision | None,
    reference_quote: ReferenceQuote | None,
    *,
    entry_source: str | None,
    entry_as_of: datetime | None,
) -> RiskScenario:
    if reference_quote is None:
        # No silent substitution of candle.close / a next-bar open / an
        # image-extracted or user-entered price as the reference entry.
        return RiskScenario(
            status=RiskScenarioStatus.UNAVAILABLE_NO_REFERENCE_ENTRY,
            analysis_price=candle.close,
            reference_entry=None,
            entry_source=None,
            entry_as_of=None,
            decision=None,
        )

    # A valid ReferenceQuote existed and evaluate_risk() actually ran —
    # the product-level status is AVAILABLE even if risk-v0.1's own
    # filters reduced risk_decision.direction to NO_TRADE; that is a
    # completed risk evaluation carrying its own risk_reasons, not a
    # missing one. reference_entry records the quote price that was
    # actually considered, which may differ from risk_decision.entry
    # (None whenever risk-v0.1 itself rejected the trade).
    return RiskScenario(
        status=RiskScenarioStatus.AVAILABLE,
        analysis_price=candle.close,
        reference_entry=reference_quote.price,
        entry_source=entry_source,
        entry_as_of=entry_as_of,
        decision=risk_decision,
    )
