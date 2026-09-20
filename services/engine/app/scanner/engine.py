"""A6 scanner condition evaluation -- pure and deterministic.

Every function here consumes an already-produced, trusted A3A
`DecisionSupportAnalysis` (built by the accepted
`app.analysis.build_analysis_snapshot()`, reused via
`AnalysisHttpService` in `app.api.scanner_service`) and derives scanner
presentation facts from it. No candle/feature/signal/risk computation, no
network access, and no new technical-analysis threshold is introduced
here -- this module only *reads* facts A3A already computed.
"""

from __future__ import annotations

from app.analysis.models import DecisionSupportAnalysis
from app.signals.models import Direction

from .models import (
    CANONICAL_SCANNER_UNIVERSE,
    DailyScannerResult,
    ScannerCondition,
    ScannerItem,
    ScannerItemStatus,
    ScannerUnavailableReason,
)


def evaluate_conditions(analysis: DecisionSupportAnalysis) -> tuple[ScannerCondition, ...]:
    """Frozen v0.1 condition mapping. Order is deterministic (Technical
    Bias before breakout/breakdown); a NO_TRADE bias never contributes a
    direction condition, but breakout/breakdown may still match
    independently of it -- breakout/breakdown is not itself a directional
    claim."""
    conditions: list[ScannerCondition] = []
    bias = analysis.technical_analysis.technical_bias
    if bias == Direction.BUY:
        conditions.append(ScannerCondition.TECHNICAL_BIAS_BUY)
    elif bias == Direction.SELL:
        conditions.append(ScannerCondition.TECHNICAL_BIAS_SELL)

    features = analysis.market_overview.features
    if features.breakout_high20 is True:
        conditions.append(ScannerCondition.BREAKOUT_HIGH20)
    if features.breakdown_low20 is True:
        conditions.append(ScannerCondition.BREAKDOWN_LOW20)

    return tuple(conditions)


def build_available_item(
    *, symbol: str, timeframe: str, analysis: DecisionSupportAnalysis
) -> ScannerItem:
    """Build the `AVAILABLE` scanner item for one market from its
    already-produced analysis. `qualifies` is exactly "at least one v0.1
    condition matched" -- never a ranking, score, or recommendation."""
    market_overview = analysis.market_overview
    technical_analysis = analysis.technical_analysis
    candle = market_overview.latest_closed_candle
    features = market_overview.features
    conditions = evaluate_conditions(analysis)

    return ScannerItem(
        symbol=symbol,
        timeframe=timeframe,
        status=ScannerItemStatus.AVAILABLE,
        market_data_as_of=market_overview.market_data_as_of,
        market_data_provider=market_overview.market_data_provider,
        latest_closed_candle_open_time=candle.open_time,
        latest_closed_candle_close_time=candle.close_time,
        latest_closed_candle_close=candle.close,
        technical_bias=technical_analysis.technical_bias,
        technical_score=technical_analysis.technical_score,
        signal_strength=technical_analysis.signal_strength,
        rsi14=features.rsi14,
        adx14=features.adx14,
        breakout_high20=features.breakout_high20,
        breakdown_low20=features.breakdown_low20,
        quality_notes=technical_analysis.quality_notes,
        matched_conditions=conditions,
        qualifies=len(conditions) > 0,
        feature_version=analysis.versions.feature_version,
        strategy_version=analysis.versions.strategy_version,
    )


def build_unavailable_item(
    *, symbol: str, timeframe: str, reason: ScannerUnavailableReason
) -> ScannerItem:
    """Build the `UNAVAILABLE` scanner item for one market whose analysis
    could not be produced. Never carries a raw exception message,
    provider body, URL, or stack trace -- `reason` is always one of the
    fixed `ScannerUnavailableReason` values."""
    return ScannerItem(
        symbol=symbol,
        timeframe=timeframe,
        status=ScannerItemStatus.UNAVAILABLE,
        unavailable_reason=reason,
    )


def build_scanner_result(
    *, timeframe: str, scan_reference_time, items: tuple[ScannerItem, ...]
) -> DailyScannerResult:
    """Assemble one coherent scanner snapshot. All summary counts are
    derived from exactly this `items` tuple -- never from a mix of two
    scan generations."""
    available = sum(1 for item in items if item.status == ScannerItemStatus.AVAILABLE)
    unavailable = len(items) - available
    qualifying = sum(
        1
        for item in items
        if item.status == ScannerItemStatus.AVAILABLE and item.qualifies
    )
    return DailyScannerResult(
        timeframe=timeframe,
        scan_reference_time=scan_reference_time,
        universe=CANONICAL_SCANNER_UNIVERSE,
        total_markets=len(items),
        available_markets=available,
        unavailable_markets=unavailable,
        qualifying_markets=qualifying,
        items=items,
    )
