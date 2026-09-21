"""``decision-support-analysis-v0.3``: the A9C analysis composition
pipeline over the accepted A9B `StrategyFamily`/`AUTO` domain.

``build_analysis_snapshot_v3(...)`` composes ``calculate_features_v2`` ->
(manual technical / manual NEWS / `AUTO`) -> optional ``evaluate_risk_v3``
into one deterministic ``DecisionSupportAnalysisV3``. No network access, no
AI provider call -- A9C does not integrate with Gemini, and no History
capture happens here.

Reuses the accepted, unmodified v1/A3A domain primitives (``ReferenceQuote``/
``MarketOverview``) where their semantics remain exactly correct; never
modifies ``app.analysis`` or A9B's own frozen ``domain.py``/``models.py``/
``strategies.py``/``router.py``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, model_validator

from app.analysis import (
    EmptyMarketDataError,
    InsufficientFeatureHistoryError,
    InvalidMarketDataError,
    MisalignedAnalysisInputError,
    ReferenceQuote,
)
from app.analysis.models import MarketOverview
from app.features.errors import FeatureCalculationError, FeatureInputError
from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.trading_modes.domain import TradingStyle
from app.trading_modes.features import FEATURE_VERSION_V2, calculate_features_v2

from .domain import AUTO_ROUTER_VERSION, STRATEGY_VERSIONS, StrategyFamily
from .errors import MultiStrategyInputError
from .models import RoutingAudit, StrategyDecision
from .news import NewsEvaluation, NewsEvidence, NewsFetchResult, evaluate_news
from .risk import RISK_VERSION_V3, RiskDecisionV3, evaluate_risk_v3
from .router import route_auto
from .strategies import evaluate_technical_strategy

__all__ = [
    "DECISION_SUPPORT_ANALYSIS_VERSION_V3",
    "StrategyAnalysisStatus",
    "StrategyAnalysisV3",
    "RiskScenarioStatusV3",
    "RiskScenarioV3",
    "AnalysisVersionsV3",
    "DecisionSupportAnalysisV3",
    "AnalysisBuildResultV3",
    "build_analysis_snapshot_v3",
]

#: A9C's own analysis-contract version. Independent of, and never a
#: substitute for, `FEATURE_VERSION_V2`/`STRATEGY_VERSIONS`/`RISK_VERSION_V3`.
DECISION_SUPPORT_ANALYSIS_VERSION_V3 = "decision-support-analysis-v0.3"


class StrategyAnalysisStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"


class StrategyAnalysisV3(BaseModel):
    """The v3 product surface for whichever concrete family was requested
    or selected. Not every family is trend-following technical analysis,
    so this replaces v2's `TechnicalAnalysis` field."""

    model_config = {"frozen": True}

    status: StrategyAnalysisStatus
    decision: StrategyDecision | None
    unavailable_reason: str | None
    routing_audit: RoutingAudit | None
    news_evidence: NewsEvidence | None

    @model_validator(mode="after")
    def _check_invariants(self) -> StrategyAnalysisV3:
        if self.status is StrategyAnalysisStatus.AVAILABLE:
            if self.decision is None:
                raise ValueError("decision must be present when status is AVAILABLE")
            if self.unavailable_reason is not None:
                raise ValueError("unavailable_reason must be None when status is AVAILABLE")
        else:
            if self.decision is not None:
                raise ValueError("decision must be None when status is UNAVAILABLE")
            if not self.unavailable_reason:
                raise ValueError("unavailable_reason must be non-empty when status is UNAVAILABLE")
        return self


class RiskScenarioStatusV3(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE_NO_REFERENCE_ENTRY = "UNAVAILABLE_NO_REFERENCE_ENTRY"
    UNAVAILABLE_STRATEGY = "UNAVAILABLE_STRATEGY"


class RiskScenarioV3(BaseModel):
    model_config = {"frozen": True}

    status: RiskScenarioStatusV3
    analysis_price: Decimal
    reference_entry: Decimal | None = None
    entry_source: str | None = None
    entry_as_of: datetime | None = None
    decision: RiskDecisionV3 | None = None

    @model_validator(mode="after")
    def _check_invariants(self) -> RiskScenarioV3:
        if self.status is RiskScenarioStatusV3.AVAILABLE:
            if self.decision is None:
                raise ValueError("decision must be present when status is AVAILABLE")
        else:
            if self.decision is not None:
                raise ValueError("decision must be None when status is not AVAILABLE")
        return self


class AnalysisVersionsV3(BaseModel):
    model_config = {"frozen": True}

    contract_version: str
    feature_version: str
    strategy_version: str
    risk_version: str
    router_version: str | None


class DecisionSupportAnalysisV3(BaseModel):
    """The deterministic v3 Decision-Support Analysis Snapshot. No
    `technical_analysis` field -- the v3 product surface is
    `strategy_analysis`."""

    model_config = {"frozen": True}

    contract_version: str
    trading_style: TradingStyle
    requested_strategy_family: StrategyFamily
    selected_strategy_family: StrategyFamily
    market_overview: MarketOverview
    strategy_analysis: StrategyAnalysisV3
    risk_scenario: RiskScenarioV3
    versions: AnalysisVersionsV3

    @model_validator(mode="after")
    def _check_invariants(self) -> DecisionSupportAnalysisV3:
        if self.selected_strategy_family is StrategyFamily.AUTO:
            raise ValueError("selected_strategy_family must never be AUTO")

        if self.requested_strategy_family is StrategyFamily.AUTO:
            if self.strategy_analysis.routing_audit is None:
                raise ValueError("an AUTO request requires a routing_audit")
            if self.versions.router_version != AUTO_ROUTER_VERSION:
                raise ValueError(
                    f"an AUTO request requires router_version == {AUTO_ROUTER_VERSION!r}"
                )
        else:
            if self.requested_strategy_family != self.selected_strategy_family:
                raise ValueError("a manual request requires requested == selected")
            if self.strategy_analysis.routing_audit is not None:
                raise ValueError("a manual request must not carry a routing_audit")
            if self.versions.router_version is not None:
                raise ValueError("a manual request must have router_version None")

        if self.strategy_analysis.status is StrategyAnalysisStatus.AVAILABLE:
            decision = self.strategy_analysis.decision
            if decision.strategy_family != self.selected_strategy_family:
                raise ValueError(
                    "strategy_analysis.decision.strategy_family must equal selected_strategy_family"
                )
            if decision.strategy_version != self.versions.strategy_version:
                raise ValueError(
                    "strategy_analysis.decision.strategy_version must equal "
                    "versions.strategy_version"
                )
        else:
            if self.selected_strategy_family is not StrategyFamily.NEWS:
                raise ValueError(
                    "an UNAVAILABLE strategy_analysis requires selected_strategy_family == NEWS"
                )
            if self.risk_scenario.status is not RiskScenarioStatusV3.UNAVAILABLE_STRATEGY:
                raise ValueError(
                    "an UNAVAILABLE strategy_analysis requires "
                    "risk_scenario.status == UNAVAILABLE_STRATEGY"
                )
        return self


@dataclass(frozen=True)
class AnalysisBuildResultV3:
    """The full result of one `build_analysis_snapshot_v3()` call. No
    Gemini context builders, no History signing helpers."""

    analysis: DecisionSupportAnalysisV3
    candle: Candle
    features: FeatureRow
    strategy_decision: StrategyDecision | None
    risk_decision: RiskDecisionV3 | None
    market_data_as_of: datetime
    recent_candles: tuple[Candle, ...]
    news_evaluation: NewsEvaluation | None


def _require_utc(value: datetime, name: str) -> None:
    if value.utcoffset() != timedelta(0):
        raise InvalidMarketDataError(
            f"{name} must be a timezone-aware UTC (+00:00) datetime, got {value!r}"
        )


def build_analysis_snapshot_v3(
    candles: Sequence[Candle],
    *,
    trading_style: TradingStyle,
    requested_strategy_family: StrategyFamily,
    reference_time: datetime,
    reference_quote: ReferenceQuote | None = None,
    news_fetch_result: NewsFetchResult | None = None,
) -> AnalysisBuildResultV3:
    """Build one deterministic `DecisionSupportAnalysisV3` from a trusted,
    ordered sequence of closed `Candle` objects. No network access occurs
    here -- `candles` must already be authoritative, normalized, closed
    candles, and `news_fetch_result` (when needed) must already be a
    completed provider-availability result."""
    candle_list = list(candles)
    if not candle_list:
        raise EmptyMarketDataError("candle sequence must not be empty")

    for i, candle in enumerate(candle_list):
        _require_utc(candle.open_time, f"candles[{i}].open_time")
        _require_utc(candle.close_time, f"candles[{i}].close_time")
        _require_utc(candle.fetched_at, f"candles[{i}].fetched_at")

    try:
        feature_rows = calculate_features_v2(candle_list)
    except (FeatureInputError, FeatureCalculationError) as exc:
        raise InvalidMarketDataError(str(exc)) from exc

    latest_candle = candle_list[-1]
    latest_features = feature_rows[-1]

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

    market_data_as_of = latest_candle.fetched_at
    market_overview = MarketOverview(
        symbol=latest_candle.symbol,
        timeframe=latest_candle.timeframe,
        latest_closed_candle=latest_candle,
        features=latest_features,
        market_data_as_of=market_data_as_of,
        market_data_provider=latest_candle.provider,
    )

    (
        selected_strategy_family,
        strategy_analysis,
        strategy_decision,
        news_evaluation,
        router_version,
    ) = _resolve_strategy(
        requested_strategy_family,
        latest_features,
        latest_candle,
        candle_list,
        reference_time,
        news_fetch_result,
    )

    risk_scenario, risk_decision = _resolve_risk(
        strategy_analysis,
        strategy_decision,
        latest_features,
        latest_candle,
        reference_quote,
        trading_style,
    )

    versions = AnalysisVersionsV3(
        contract_version=DECISION_SUPPORT_ANALYSIS_VERSION_V3,
        feature_version=FEATURE_VERSION_V2,
        strategy_version=STRATEGY_VERSIONS[selected_strategy_family],
        risk_version=RISK_VERSION_V3,
        router_version=router_version,
    )

    analysis = DecisionSupportAnalysisV3(
        contract_version=DECISION_SUPPORT_ANALYSIS_VERSION_V3,
        trading_style=trading_style,
        requested_strategy_family=requested_strategy_family,
        selected_strategy_family=selected_strategy_family,
        market_overview=market_overview,
        strategy_analysis=strategy_analysis,
        risk_scenario=risk_scenario,
        versions=versions,
    )

    return AnalysisBuildResultV3(
        analysis=analysis,
        candle=latest_candle,
        features=latest_features,
        strategy_decision=strategy_decision,
        risk_decision=risk_decision,
        market_data_as_of=market_data_as_of,
        recent_candles=tuple(candle_list),
        news_evaluation=news_evaluation,
    )


def _resolve_strategy(
    requested_strategy_family: StrategyFamily,
    features: FeatureRow,
    analysis_candle: Candle,
    history: list[Candle],
    reference_time: datetime,
    news_fetch_result: NewsFetchResult | None,
) -> tuple[
    StrategyFamily,
    StrategyAnalysisV3,
    StrategyDecision | None,
    NewsEvaluation | None,
    str | None,
]:
    if requested_strategy_family is StrategyFamily.AUTO:
        if news_fetch_result is None:
            raise MultiStrategyInputError("AUTO analysis requires a NewsFetchResult")
        news_evaluation = evaluate_news(
            news_fetch_result, features, analysis_candle, history, reference_time
        )
        route_decision = route_auto(features, news_evaluation.routing_context)
        selected = route_decision.selected_strategy_family

        if selected is StrategyFamily.NEWS:
            if news_evaluation.decision is None or news_evaluation.decision.direction.value not in (
                "BUY",
                "SELL",
            ):
                raise MultiStrategyInputError(
                    "AUTO selected NEWS but the precomputed NEWS decision is not directional"
                )
            decision = news_evaluation.decision
        else:
            decision = evaluate_technical_strategy(features, selected)

        strategy_analysis = StrategyAnalysisV3(
            status=StrategyAnalysisStatus.AVAILABLE,
            decision=decision,
            unavailable_reason=None,
            routing_audit=route_decision.audit,
            news_evidence=news_evaluation.evidence,
        )
        return selected, strategy_analysis, decision, news_evaluation, AUTO_ROUTER_VERSION

    if requested_strategy_family is StrategyFamily.NEWS:
        if news_fetch_result is None:
            raise MultiStrategyInputError("manual NEWS analysis requires a NewsFetchResult")
        news_evaluation = evaluate_news(
            news_fetch_result, features, analysis_candle, history, reference_time
        )
        if news_evaluation.status.value == "UNAVAILABLE":
            strategy_analysis = StrategyAnalysisV3(
                status=StrategyAnalysisStatus.UNAVAILABLE,
                decision=None,
                unavailable_reason=news_evaluation.unavailable_reason,
                routing_audit=None,
                news_evidence=None,
            )
            return StrategyFamily.NEWS, strategy_analysis, None, news_evaluation, None

        decision = news_evaluation.decision
        strategy_analysis = StrategyAnalysisV3(
            status=StrategyAnalysisStatus.AVAILABLE,
            decision=decision,
            unavailable_reason=None,
            routing_audit=None,
            news_evidence=news_evaluation.evidence,
        )
        return StrategyFamily.NEWS, strategy_analysis, decision, news_evaluation, None

    # Manual technical family -- the NEWS provider never participates.
    decision = evaluate_technical_strategy(features, requested_strategy_family)
    strategy_analysis = StrategyAnalysisV3(
        status=StrategyAnalysisStatus.AVAILABLE,
        decision=decision,
        unavailable_reason=None,
        routing_audit=None,
        news_evidence=None,
    )
    return requested_strategy_family, strategy_analysis, decision, None, None


def _resolve_risk(
    strategy_analysis: StrategyAnalysisV3,
    strategy_decision: StrategyDecision | None,
    features: FeatureRow,
    analysis_candle: Candle,
    reference_quote: ReferenceQuote | None,
    trading_style: TradingStyle,
) -> tuple[RiskScenarioV3, RiskDecisionV3 | None]:
    if strategy_analysis.status is not StrategyAnalysisStatus.AVAILABLE:
        return (
            RiskScenarioV3(
                status=RiskScenarioStatusV3.UNAVAILABLE_STRATEGY,
                analysis_price=analysis_candle.close,
                reference_entry=None,
                entry_source=None,
                entry_as_of=None,
                decision=None,
            ),
            None,
        )

    if reference_quote is None:
        return (
            RiskScenarioV3(
                status=RiskScenarioStatusV3.UNAVAILABLE_NO_REFERENCE_ENTRY,
                analysis_price=analysis_candle.close,
                reference_entry=None,
                entry_source=None,
                entry_as_of=None,
                decision=None,
            ),
            None,
        )

    if reference_quote.symbol != analysis_candle.symbol:
        raise MisalignedAnalysisInputError(
            f"reference quote symbol {reference_quote.symbol!r} does not "
            f"match analysis symbol {analysis_candle.symbol!r}"
        )

    risk_decision = evaluate_risk_v3(
        strategy_decision, features, analysis_candle, reference_quote.price, trading_style
    )
    return (
        RiskScenarioV3(
            status=RiskScenarioStatusV3.AVAILABLE,
            analysis_price=analysis_candle.close,
            reference_entry=reference_quote.price,
            entry_source=reference_quote.source,
            entry_as_of=reference_quote.as_of,
            decision=risk_decision,
        ),
        risk_decision,
    )
