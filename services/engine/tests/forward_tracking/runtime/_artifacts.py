"""Real accepted runtime artifacts, built offline.

Every artifact here comes out of the **accepted** builders --
`build_analysis_snapshot_v3()` and a genuine `CrossAssetAnalysis` -- so the
capture adapters are exercised against what the runtime actually publishes
rather than against a hand-written shape. No provider is contacted.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.analysis import ReferenceQuote
from app.cross_asset.capability import CapabilityEvidence, DataKind, EvidenceScope
from app.cross_asset.domain import AssetClass
from app.cross_asset.runtime import (
    CrossAssetAnalysis,
    CrossAssetExplanation,
    DataShape,
    ExplanationStatus,
    MarketState,
)
from app.multi_strategy.analysis import build_analysis_snapshot_v3
from app.multi_strategy.domain import StrategyFamily
from app.multi_strategy.models import NewsRoutingStatus
from app.multi_strategy.news import NEWS_PROVIDER_NOT_CONFIGURED, NewsFetchResult
from app.signals.models import Direction
from app.trading_modes.domain import TradingStyle
from tests.trading_modes.conftest import make_candles_v2, wavy_closes

REFERENCE_TIME = datetime(2024, 6, 1, tzinfo=UTC)

_UNCONFIGURED_NEWS = NewsFetchResult(
    status=NewsRoutingStatus.UNAVAILABLE,
    events=(),
    degradation_reason=NEWS_PROVIDER_NOT_CONFIGURED,
)


def crypto_candles(n: int = 150, *, timeframe: str = "H1", symbol: str = "BTCUSDT"):
    return make_candles_v2(wavy_closes(n), timeframe=timeframe, symbol=symbol)


def crypto_analysis(
    *,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    style: TradingStyle = TradingStyle.DAY_TRADE,
    family: StrategyFamily = StrategyFamily.TREND_FOLLOWING,
    with_quote: bool = True,
):
    """A real `decision-support-analysis-v0.3` artifact."""
    candles = crypto_candles(timeframe=timeframe, symbol=symbol)
    quote = (
        ReferenceQuote(
            symbol=symbol,
            price=candles[-1].close,
            source="TEST",
            as_of=REFERENCE_TIME,
        )
        if with_quote
        else None
    )
    result = build_analysis_snapshot_v3(
        candles,
        trading_style=style,
        requested_strategy_family=family,
        reference_time=REFERENCE_TIME,
        reference_quote=quote,
        news_fetch_result=_UNCONFIGURED_NEWS if family is StrategyFamily.NEWS else None,
    )
    return result.analysis


def _evidence(
    instrument: str, timeframe: str | None, data_shape: DataShape
) -> CapabilityEvidence:
    """Evidence whose data kind actually matches the cell.

    The accepted model refuses `INTRADAY_CANDLES` without a canonical
    intraday timeframe, so a date-keyed fixture must carry the honest kind
    rather than a reshaped intraday one.
    """
    if data_shape is DataShape.DAILY_REFERENCE:
        kind, tf = DataKind.SPOT_QUOTE, None
    elif timeframe == "D1":
        kind, tf = DataKind.D1_CANDLES, "D1"
    else:
        kind, tf = DataKind.INTRADAY_CANDLES, timeframe
    return CapabilityEvidence(
        instrument=instrument,
        provider="TWELVE_DATA",
        data_kind=kind,
        timeframe=tf,
        scope=EvidenceScope.CONTROLLED_PREFLIGHT,
        verified_in="A11D offline fixture",
    )


def cross_asset_analysis(
    *,
    instrument: str = "EURUSD",
    asset_class: AssetClass = AssetClass.FOREX,
    timeframe: str | None = "M5",
    data_shape: DataShape = DataShape.OHLC,
    direction: Direction = Direction.BUY,
    style: TradingStyle = TradingStyle.DAY_TRADE,
    latest_observation: str | None = None,
    generated_at: datetime | None = None,
    entry: str | None = "100",
    stop_loss: str | None = "95",
    take_profit: str | None = "110",
) -> CrossAssetAnalysis:
    """A real public `cross-asset-analysis-v0.1` artifact."""
    bar_open = datetime(2024, 6, 1, 11, 55, tzinfo=UTC)
    if latest_observation is None:
        latest_observation = (
            bar_open.isoformat()
            if data_shape is DataShape.OHLC and timeframe not in (None, "D1")
            else "2024-06-01"
        )
    levels: dict[str, Decimal | None]
    if direction is Direction.NO_TRADE:
        levels = dict(entry=None, stop_loss=None, take_profit=None)
    else:
        assert entry and stop_loss and take_profit
        if direction is Direction.SELL:
            levels = dict(
                entry=Decimal(entry),
                stop_loss=Decimal(take_profit),
                take_profit=Decimal(stop_loss),
            )
        else:
            levels = dict(
                entry=Decimal(entry),
                stop_loss=Decimal(stop_loss),
                take_profit=Decimal(take_profit),
            )
    return CrossAssetAnalysis(
        instrument=instrument,
        asset_class=asset_class,
        timeframe=timeframe,
        data_shape=data_shape,
        direction=direction,
        signal_strength=60,
        strategy_requested=StrategyFamily.TREND_FOLLOWING,
        strategy_used=StrategyFamily.TREND_FOLLOWING,
        style=style,
        market_state=MarketState.TRENDING_UP,
        indicators=(),
        generated_at=generated_at or (bar_open + timedelta(minutes=5)),
        latest_observation=latest_observation,
        provider="TWELVE_DATA",
        data_semantics="OHLC",
        capability_provenance=_evidence(instrument, timeframe, data_shape),
        explanation=CrossAssetExplanation(
            status=ExplanationStatus.GENERATED, summary="offline", points=()
        ),
        **levels,
    )


# =====================================================================
# An actionable crypto v3 artifact
# =====================================================================
#
# The accepted strategy scorer is conservative and returns NO_TRADE for
# synthetic series, so an actionable plan is built by running the **real**
# `evaluate_risk_v3()` over a real `StrategyDecision` and assembling the
# accepted `DecisionSupportAnalysisV3` from its own models. Nothing is
# hand-shaped: every object here is the accepted type, and the risk levels
# are whatever the accepted evaluator produces.


def actionable_crypto_analysis(
    *,
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    style: TradingStyle = TradingStyle.DAY_TRADE,
    direction: Direction = Direction.BUY,
    family: StrategyFamily = StrategyFamily.TREND_FOLLOWING,
):
    from app.analysis.models import MarketOverview
    from app.multi_strategy.analysis import (
        DECISION_SUPPORT_ANALYSIS_VERSION_V3,
        AnalysisVersionsV3,
        DecisionSupportAnalysisV3,
        RiskScenarioStatusV3,
        RiskScenarioV3,
        StrategyAnalysisStatus,
        StrategyAnalysisV3,
    )
    from app.multi_strategy.risk import evaluate_risk_v3
    from tests.multi_strategy.helpers_a9c import (
        make_candle,
        make_feature_row,
        make_strategy_decision,
    )

    candle = make_candle(symbol=symbol, timeframe=timeframe)
    features = make_feature_row()
    decision = make_strategy_decision(
        direction=direction, family=family, symbol=symbol, timeframe=timeframe
    )
    risk = evaluate_risk_v3(decision, features, candle, candle.close, style)
    overview = MarketOverview(
        symbol=symbol,
        timeframe=timeframe,
        latest_closed_candle=candle,
        features=features,
        market_data_as_of=candle.fetched_at,
        market_data_provider="BINANCE",
    )
    return DecisionSupportAnalysisV3(
        contract_version=DECISION_SUPPORT_ANALYSIS_VERSION_V3,
        trading_style=style,
        requested_strategy_family=family,
        selected_strategy_family=family,
        market_overview=overview,
        strategy_analysis=StrategyAnalysisV3(
            status=StrategyAnalysisStatus.AVAILABLE,
            decision=decision,
            unavailable_reason=None,
            routing_audit=None,
            news_evidence=None,
        ),
        risk_scenario=RiskScenarioV3(
            status=RiskScenarioStatusV3.AVAILABLE,
            analysis_price=candle.close,
            reference_entry=candle.close,
            entry_source="TEST_REFERENCE",
            entry_as_of=candle.fetched_at,
            decision=risk,
        ),
        versions=AnalysisVersionsV3(
            contract_version=DECISION_SUPPORT_ANALYSIS_VERSION_V3,
            feature_version=decision.feature_version,
            strategy_version=decision.strategy_version,
            risk_version=risk.risk_version,
            router_version=None,
        ),
    )
