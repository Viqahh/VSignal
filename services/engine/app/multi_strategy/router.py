"""A9B deterministic `AUTO` family router (A9A §9-11, D118-hardened).

`route_auto()` performs family *selection* only. It never evaluates NEWS,
never returns a `StrategyDecision`, and never calls a provider. Selection
happens exactly once per call -- nothing in this module re-derives or
retries a selection after a concrete evaluator later returns `NO_TRADE`
(select-once / no post-selection fallback, A9A §14 / D118).
"""

from __future__ import annotations

from math import isfinite

from app.features.models import FeatureRow
from app.market_data.errors import MarketDataError
from app.market_data.symbols import validate_symbol
from app.trading_modes.domain import validate_timeframe_v2
from app.trading_modes.features import FEATURE_VERSION_V2

from .domain import AUTO_ROUTER_VERSION, StrategyFamily
from .errors import MultiStrategyInputError
from .models import (
    AutoRoutingDecision,
    AutoSelectionReason,
    NewsRoutingContext,
    NewsRoutingStatus,
    RoutingAudit,
)

__all__ = ["AUTO_PRIORITY", "route_auto"]

#: Immutable, documented selection order (A9A §10). No mutable list; no
#: environment-configurable priority. The actual selection logic below
#: mirrors this order rule-by-rule -- it is not driven mechanically off
#: this tuple, since each step's regime test differs by family.
AUTO_PRIORITY: tuple[StrategyFamily, ...] = (
    StrategyFamily.NEWS,
    StrategyFamily.BREAKOUT,
    StrategyFamily.TREND_FOLLOWING,
    StrategyFamily.MEAN_REVERSION,
    StrategyFamily.SYSTEMATIC_QUANT,
)

_ADX_REGIME_THRESHOLD = 20.0
_VOLUME_CONFIRM_THRESHOLD = 1.0
_BB_LOW_EXTREME = 0.10
_BB_HIGH_EXTREME = 0.90
_RSI_OVERSOLD = 35.0
_RSI_OVERBOUGHT = 65.0

_ROUTER_FIELDS = (
    "volume_zscore20",
    "adx14",
    "ema20",
    "ema50",
    "ema100",
    "bb_position20",
    "rsi14",
)


def route_auto(row: FeatureRow, news_context: NewsRoutingContext) -> AutoRoutingDecision:
    """Select exactly one concrete `StrategyFamily` for `row`, using
    `news_context` only to decide NEWS eligibility. Raises
    `MultiStrategyInputError` for any non-canonical, non-ready, or
    corrupted input -- routing never silently degrades on bad input."""
    if row.feature_version != FEATURE_VERSION_V2:
        raise MultiStrategyInputError(
            f"unsupported feature_version {row.feature_version!r}; "
            f"expected {FEATURE_VERSION_V2!r}"
        )
    try:
        canonical_symbol = validate_symbol(row.symbol)
        canonical_timeframe = validate_timeframe_v2(row.timeframe)
    except MarketDataError as exc:
        raise MultiStrategyInputError(str(exc)) from exc
    if row.symbol != canonical_symbol or row.timeframe != canonical_timeframe:
        raise MultiStrategyInputError(
            "route_auto input must use canonical v2 values "
            f"(got symbol={row.symbol!r}, timeframe={row.timeframe!r})"
        )

    if not row.is_ready:
        raise MultiStrategyInputError(
            "route_auto requires a ready FeatureRow; resolve insufficient "
            "feature history before AUTO routing"
        )

    for field in _ROUTER_FIELDS:
        value = getattr(row, field)
        if value is None or not isfinite(value):
            raise MultiStrategyInputError(
                f"ready FeatureRow has invalid {field}: {value!r}"
            )
    if not isinstance(row.breakout_high20, bool) or not isinstance(row.breakdown_low20, bool):
        raise MultiStrategyInputError("breakout/breakdown flags must be booleans")

    if news_context.status is NewsRoutingStatus.AVAILABLE and news_context.eligible_for_auto:
        selected = StrategyFamily.NEWS
        reason = AutoSelectionReason.NEWS_ELIGIBLE
    elif (
        (row.breakout_high20 or row.breakdown_low20)
        and row.volume_zscore20 >= _VOLUME_CONFIRM_THRESHOLD
    ):
        selected = StrategyFamily.BREAKOUT
        reason = AutoSelectionReason.BREAKOUT_REGIME
    elif row.adx14 >= _ADX_REGIME_THRESHOLD and (
        (row.ema20 > row.ema50 > row.ema100) or (row.ema20 < row.ema50 < row.ema100)
    ):
        selected = StrategyFamily.TREND_FOLLOWING
        reason = AutoSelectionReason.TREND_FOLLOWING_REGIME
    elif row.adx14 < _ADX_REGIME_THRESHOLD and (
        (row.bb_position20 <= _BB_LOW_EXTREME and row.rsi14 <= _RSI_OVERSOLD)
        or (row.bb_position20 >= _BB_HIGH_EXTREME and row.rsi14 >= _RSI_OVERBOUGHT)
    ):
        selected = StrategyFamily.MEAN_REVERSION
        reason = AutoSelectionReason.MEAN_REVERSION_REGIME
    else:
        selected = StrategyFamily.SYSTEMATIC_QUANT
        reason = AutoSelectionReason.SYSTEMATIC_QUANT_FALLBACK

    audit = RoutingAudit(
        router_version=AUTO_ROUTER_VERSION,
        selection_reason=reason,
        news_status=news_context.status,
        news_degradation_reason=news_context.degradation_reason,
    )
    return AutoRoutingDecision(
        requested_strategy_family=StrategyFamily.AUTO,
        selected_strategy_family=selected,
        audit=audit,
    )
