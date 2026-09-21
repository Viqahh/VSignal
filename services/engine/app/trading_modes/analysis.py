"""``decision-support-analysis-v0.2``: the v2 analysis composition pipeline.

``build_analysis_snapshot_v2(candles, *, trading_style, reference_quote=None)``
composes ``calculate_features_v2`` -> ``evaluate_signal_v2`` -> optional
``evaluate_risk_v2`` into one deterministic ``DecisionSupportAnalysisV2``,
mirroring the accepted A3A ``build_analysis_snapshot()`` pipeline exactly,
over the expanded v2 timeframe/style domain. No network access, no AI
provider call, no A1/A2 context-builder methods — A8 does not integrate v2
with Gemini.

Reuses the accepted, unmodified v1 domain primitives
(``ReferenceQuote``/``RiskScenarioStatus``/``MarketOverview``/
``TechnicalAnalysis``/``AnalysisVersions``) and the accepted, unmodified v1
analysis error classes — their semantics are still exactly correct for v2.
Never modifies ``app.analysis``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel

from app.analysis import (
    EmptyMarketDataError,
    InsufficientFeatureHistoryError,
    InvalidMarketDataError,
    MisalignedAnalysisInputError,
    ReferenceQuote,
)
from app.analysis.models import (
    AnalysisVersions,
    MarketOverview,
    RiskScenarioStatus,
    TechnicalAnalysis,
)
from app.features.errors import FeatureCalculationError, FeatureInputError
from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.signals.models import SignalDecision

from .domain import TradingStyle
from .features import FEATURE_VERSION_V2, calculate_features_v2
from .risk import RISK_VERSION_V2, RiskDecisionV2, evaluate_risk_v2
from .signal import BASELINE_STRATEGY_VERSION_V2, evaluate_signal_v2

#: A8C's own analysis-contract version. Independent of, and never a
#: substitute for, `FEATURE_VERSION_V2`/`BASELINE_STRATEGY_VERSION_V2`/
#: `RISK_VERSION_V2` — all of those remain the canonical, unmodified
#: constants imported from their own modules.
DECISION_SUPPORT_ANALYSIS_VERSION_V2 = "decision-support-analysis-v0.2"


class RiskScenarioV2(BaseModel):
    """v2 equivalent of the accepted `RiskScenario` — same field names,
    `decision` typed as `RiskDecisionV2 | None`."""

    model_config = {"frozen": True}

    status: RiskScenarioStatus
    analysis_price: Decimal
    reference_entry: Decimal | None = None
    entry_source: str | None = None
    entry_as_of: datetime | None = None
    decision: RiskDecisionV2 | None = None


class DecisionSupportAnalysisV2(BaseModel):
    """The deterministic v2 Decision-Support Analysis Snapshot. `trading_style`
    is always top-level and present — even when `risk_scenario` is
    unavailable — since it is the explicit authoritative selected style, not
    a risk-derived fact. The authoritative primary timeframe/symbol remain
    `market_overview.timeframe`/`market_overview.symbol`; no duplicate
    top-level fields are added."""

    model_config = {"frozen": True}

    contract_version: str
    trading_style: TradingStyle
    market_overview: MarketOverview
    technical_analysis: TechnicalAnalysis
    risk_scenario: RiskScenarioV2
    versions: AnalysisVersions


def _canonical_versions_v2() -> AnalysisVersions:
    return AnalysisVersions(
        contract_version=DECISION_SUPPORT_ANALYSIS_VERSION_V2,
        feature_version=FEATURE_VERSION_V2,
        strategy_version=BASELINE_STRATEGY_VERSION_V2,
        risk_version=RISK_VERSION_V2,
    )


@dataclass(frozen=True)
class AnalysisBuildResultV2:
    """The full result of one `build_analysis_snapshot_v2()` call. No
    A1/A2 context-builder methods — A8 does not integrate v2 with Gemini."""

    analysis: DecisionSupportAnalysisV2
    candle: Candle
    features: FeatureRow
    signal: SignalDecision
    risk_decision: RiskDecisionV2 | None
    market_data_as_of: datetime
    recent_candles: tuple[Candle, ...]


def _require_utc(value: datetime, name: str) -> None:
    if value.utcoffset() != timedelta(0):
        raise InvalidMarketDataError(
            f"{name} must be a timezone-aware UTC (+00:00) datetime, got {value!r}"
        )


def build_analysis_snapshot_v2(
    candles: Sequence[Candle],
    *,
    trading_style: TradingStyle,
    reference_quote: ReferenceQuote | None = None,
) -> AnalysisBuildResultV2:
    """Build one deterministic `DecisionSupportAnalysisV2` from a trusted,
    ordered sequence of closed `Candle` objects, an explicit authoritative
    `trading_style`, and an optional trusted `ReferenceQuote`. No network
    access occurs here — `candles` must already be authoritative, normalized,
    closed candles (the caller is responsible for fetching them)."""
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

    signal = evaluate_signal_v2(latest_features)

    market_data_as_of = latest_candle.fetched_at

    risk_decision: RiskDecisionV2 | None = None
    entry_source: str | None = None
    entry_as_of: datetime | None = None
    if reference_quote is not None:
        if reference_quote.symbol != latest_candle.symbol:
            raise MisalignedAnalysisInputError(
                f"reference quote symbol {reference_quote.symbol!r} does not "
                f"match analysis symbol {latest_candle.symbol!r}"
            )
        risk_decision = evaluate_risk_v2(
            signal, latest_features, latest_candle, reference_quote.price, trading_style
        )
        entry_source = reference_quote.source
        entry_as_of = reference_quote.as_of

    risk_scenario = _build_risk_scenario_v2(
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

    analysis = DecisionSupportAnalysisV2(
        contract_version=DECISION_SUPPORT_ANALYSIS_VERSION_V2,
        trading_style=trading_style,
        market_overview=market_overview,
        technical_analysis=technical_analysis,
        risk_scenario=risk_scenario,
        versions=_canonical_versions_v2(),
    )

    return AnalysisBuildResultV2(
        analysis=analysis,
        candle=latest_candle,
        features=latest_features,
        signal=signal,
        risk_decision=risk_decision,
        market_data_as_of=market_data_as_of,
        recent_candles=tuple(candle_list),
    )


def _build_risk_scenario_v2(
    candle: Candle,
    risk_decision: RiskDecisionV2 | None,
    reference_quote: ReferenceQuote | None,
    *,
    entry_source: str | None,
    entry_as_of: datetime | None,
) -> RiskScenarioV2:
    if reference_quote is None:
        # No silent substitution of candle.close / a next-bar open / an
        # image-extracted or user-entered price as the reference entry.
        return RiskScenarioV2(
            status=RiskScenarioStatus.UNAVAILABLE_NO_REFERENCE_ENTRY,
            analysis_price=candle.close,
            reference_entry=None,
            entry_source=None,
            entry_as_of=None,
            decision=None,
        )

    return RiskScenarioV2(
        status=RiskScenarioStatus.AVAILABLE,
        analysis_price=candle.close,
        reference_entry=reference_quote.price,
        entry_source=entry_source,
        entry_as_of=entry_as_of,
        decision=risk_decision,
    )
