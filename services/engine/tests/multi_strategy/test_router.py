"""A9B deterministic `AUTO` router: exact priority, NEWS degradation
semantics, invariants, and the select-once/no-post-selection-fallback
guarantee (A9A §14 / D118)."""

from __future__ import annotations

import math

import pytest

from app.multi_strategy.domain import AUTO_ROUTER_VERSION, StrategyFamily
from app.multi_strategy.errors import MultiStrategyInputError
from app.multi_strategy.models import AutoSelectionReason, NewsRoutingContext, NewsRoutingStatus
from app.multi_strategy.router import AUTO_PRIORITY, route_auto
from app.multi_strategy.strategies import evaluate_trend_following
from app.signals.models import Direction

from .conftest import make_feature_row

NEWS_ELIGIBLE = NewsRoutingContext(
    status=NewsRoutingStatus.AVAILABLE, eligible_for_auto=True, degradation_reason=None
)
NEWS_AVAILABLE_INELIGIBLE = NewsRoutingContext(
    status=NewsRoutingStatus.AVAILABLE, eligible_for_auto=False, degradation_reason=None
)
NEWS_UNAVAILABLE = NewsRoutingContext(
    status=NewsRoutingStatus.UNAVAILABLE,
    eligible_for_auto=False,
    degradation_reason="provider outage",
)


def _breakout_regime_row(**overrides) -> dict:
    data = dict(
        breakout_high20=True,
        breakdown_low20=False,
        volume_zscore20=2.0,
        adx14=25.0,
        ema20=110.0,
        ema50=105.0,
        ema100=100.0,
        bb_position20=0.5,
        rsi14=50.0,
    )
    data.update(overrides)
    return data


def _trend_regime_row(**overrides) -> dict:
    data = dict(
        breakout_high20=False,
        breakdown_low20=False,
        volume_zscore20=0.0,
        adx14=25.0,
        ema20=110.0,
        ema50=105.0,
        ema100=100.0,
        bb_position20=0.5,
        rsi14=50.0,
    )
    data.update(overrides)
    return data


def _mean_reversion_regime_row(**overrides) -> dict:
    data = dict(
        breakout_high20=False,
        breakdown_low20=False,
        volume_zscore20=0.0,
        adx14=5.0,
        ema20=100.0,
        ema50=100.0,
        ema100=100.0,
        bb_position20=0.05,
        rsi14=30.0,
    )
    data.update(overrides)
    return data


def _fallback_row(**overrides) -> dict:
    data = dict(
        breakout_high20=False,
        breakdown_low20=False,
        volume_zscore20=0.0,
        adx14=5.0,
        ema20=100.0,
        ema50=100.0,
        ema100=100.0,
        bb_position20=0.5,
        rsi14=50.0,
    )
    data.update(overrides)
    return data


def test_auto_priority_immutable_tuple():
    assert isinstance(AUTO_PRIORITY, tuple)
    assert AUTO_PRIORITY == (
        StrategyFamily.NEWS,
        StrategyFamily.BREAKOUT,
        StrategyFamily.TREND_FOLLOWING,
        StrategyFamily.MEAN_REVERSION,
        StrategyFamily.SYSTEMATIC_QUANT,
    )
    with pytest.raises(TypeError):
        AUTO_PRIORITY[0] = StrategyFamily.BREAKOUT  # type: ignore[index]


def test_news_over_everything_when_eligible():
    row = make_feature_row(**_breakout_regime_row())
    decision = route_auto(row, NEWS_ELIGIBLE)
    assert decision.selected_strategy_family is StrategyFamily.NEWS
    assert decision.audit.selection_reason is AutoSelectionReason.NEWS_ELIGIBLE


def test_breakout_over_trend_when_news_not_eligible():
    row = make_feature_row(**_breakout_regime_row())
    decision = route_auto(row, NEWS_AVAILABLE_INELIGIBLE)
    assert decision.selected_strategy_family is StrategyFamily.BREAKOUT
    assert decision.audit.selection_reason is AutoSelectionReason.BREAKOUT_REGIME


def test_trend_following_over_mean_reversion_and_fallback():
    row = make_feature_row(**_trend_regime_row())
    decision = route_auto(row, NEWS_UNAVAILABLE)
    assert decision.selected_strategy_family is StrategyFamily.TREND_FOLLOWING
    assert decision.audit.selection_reason is AutoSelectionReason.TREND_FOLLOWING_REGIME


def test_mean_reversion_over_fallback():
    row = make_feature_row(**_mean_reversion_regime_row())
    decision = route_auto(row, NEWS_UNAVAILABLE)
    assert decision.selected_strategy_family is StrategyFamily.MEAN_REVERSION
    assert decision.audit.selection_reason is AutoSelectionReason.MEAN_REVERSION_REGIME


def test_systematic_quant_final_fallback():
    row = make_feature_row(**_fallback_row())
    decision = route_auto(row, NEWS_UNAVAILABLE)
    assert decision.selected_strategy_family is StrategyFamily.SYSTEMATIC_QUANT
    assert decision.audit.selection_reason is AutoSelectionReason.SYSTEMATIC_QUANT_FALLBACK


def test_news_unavailable_skips_news_and_records_degradation():
    row = make_feature_row(**_fallback_row())
    decision = route_auto(row, NEWS_UNAVAILABLE)
    assert decision.selected_strategy_family is not StrategyFamily.NEWS
    assert decision.audit.news_status is NewsRoutingStatus.UNAVAILABLE
    assert decision.audit.news_degradation_reason == "provider outage"


def test_news_available_but_ineligible_is_not_degradation():
    row = make_feature_row(**_fallback_row())
    decision = route_auto(row, NEWS_AVAILABLE_INELIGIBLE)
    assert decision.audit.news_status is NewsRoutingStatus.AVAILABLE
    assert decision.audit.news_degradation_reason is None


def test_selected_family_never_auto():
    row = make_feature_row(**_fallback_row())
    decision = route_auto(row, NEWS_UNAVAILABLE)
    assert decision.selected_strategy_family is not StrategyFamily.AUTO
    assert decision.requested_strategy_family is StrategyFamily.AUTO


def test_router_version_exact():
    row = make_feature_row(**_fallback_row())
    decision = route_auto(row, NEWS_UNAVAILABLE)
    assert decision.audit.router_version == AUTO_ROUTER_VERSION == "auto-router-v0.1"


def test_non_ready_row_rejected():
    row = make_feature_row(is_ready=False)
    with pytest.raises(MultiStrategyInputError):
        route_auto(row, NEWS_UNAVAILABLE)


def test_invalid_nan_routing_value_rejected():
    row = make_feature_row(**_fallback_row(adx14=math.nan))
    with pytest.raises(MultiStrategyInputError):
        route_auto(row, NEWS_UNAVAILABLE)


def test_router_never_compares_strategy_scores():
    import inspect

    source = inspect.getsource(route_auto)
    forbidden_terms = (
        "strategy_score",
        "signal_strength",
        "evaluate_technical_strategy",
        "win_rate",
    )
    for forbidden in forbidden_terms:
        assert forbidden not in source


# --------------------------------------------------------------------------- #
# Select-once / no post-selection fallback (A9A §14, D118 hardening finding)
# --------------------------------------------------------------------------- #

def test_select_once_no_fallback_after_selected_strategy_returns_no_trade():
    """AUTO selects TREND_FOLLOWING once via the regime rule. The accepted
    trend-following evaluator, evaluated separately on the same row, returns
    NO_TRADE (RSI-extreme penalty reduces a threshold-edge raw_score of +4
    down to +3). The router's selection must remain TREND_FOLLOWING -- it
    must never fall through to SYSTEMATIC_QUANT because the evaluator later
    disagrees."""
    row = make_feature_row(
        ema20=110.0,
        ema50=105.0,
        ema100=100.0,
        ema20_slope=0.0,
        ema50_slope=0.0,
        close_vs_ema100=1.0,
        rsi14=80.0,
        adx14=20.0,
        volume_zscore20=0.0,
        breakout_high20=False,
        breakdown_low20=False,
        bb_position20=0.5,
    )

    trend_decision = evaluate_trend_following(row)
    assert trend_decision.direction is Direction.NO_TRADE
    assert trend_decision.strategy_score == 3
    assert "RSI_EXTREME_REDUCED_CANDIDATE" in trend_decision.quality_reasons

    routing_decision = route_auto(row, NEWS_UNAVAILABLE)
    assert routing_decision.selected_strategy_family is StrategyFamily.TREND_FOLLOWING
    assert routing_decision.audit.selection_reason is AutoSelectionReason.TREND_FOLLOWING_REGIME

    # Re-running route_auto on the identical input is deterministic and
    # never re-derives from the evaluator's NO_TRADE outcome.
    again = route_auto(row, NEWS_UNAVAILABLE)
    assert again.selected_strategy_family is StrategyFamily.TREND_FOLLOWING
