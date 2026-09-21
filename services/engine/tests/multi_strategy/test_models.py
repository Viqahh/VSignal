"""A9B model invariants: `StrategyDecision`, `NewsRoutingContext`,
`RoutingAudit`, `AutoRoutingDecision`."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.multi_strategy.domain import (
    AUTO_ROUTER_VERSION,
    BREAKOUT_VERSION,
    MEAN_REVERSION_VERSION,
    NEWS_VERSION,
    TREND_FOLLOWING_VERSION,
    StrategyFamily,
)
from app.multi_strategy.models import (
    AutoRoutingDecision,
    AutoSelectionReason,
    NewsRoutingContext,
    NewsRoutingStatus,
    RoutingAudit,
    StrategyDecision,
)
from app.signals.models import Direction

from .conftest import OPEN_TIME


def _base_kwargs(**overrides) -> dict:
    data = dict(
        strategy_family=StrategyFamily.BREAKOUT,
        strategy_version=BREAKOUT_VERSION,
        feature_version="features-v0.2",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=OPEN_TIME,
        direction=Direction.BUY,
        strategy_score=6,
        max_abs_strategy_score=6,
        signal_strength=100,
        confidence=None,
        contributions=(),
        quality_reasons=(),
    )
    data.update(overrides)
    return data


def test_strategy_decision_accepts_valid_scored_decision():
    decision = StrategyDecision(**_base_kwargs())
    assert decision.strategy_score == 6
    assert decision.signal_strength == 100


def test_strategy_decision_is_frozen():
    decision = StrategyDecision(**_base_kwargs())
    with pytest.raises(ValidationError):
        decision.strategy_score = 0  # type: ignore[misc]


def test_strategy_decision_forbids_auto_family():
    with pytest.raises(ValidationError):
        StrategyDecision(
            **_base_kwargs(
                strategy_family=StrategyFamily.AUTO,
                strategy_version=AUTO_ROUTER_VERSION,
            )
        )


def test_strategy_decision_rejects_wrong_strategy_version():
    with pytest.raises(ValidationError):
        StrategyDecision(**_base_kwargs(strategy_version="breakout-v9.9"))


def test_strategy_decision_rejects_wrong_feature_version():
    with pytest.raises(ValidationError):
        StrategyDecision(**_base_kwargs(feature_version="features-v0.1"))


def test_strategy_decision_signal_strength_out_of_range_rejected():
    with pytest.raises(ValidationError):
        StrategyDecision(
            **_base_kwargs(strategy_score=6, max_abs_strategy_score=6, signal_strength=101)
        )


def test_strategy_decision_signal_strength_must_match_formula():
    with pytest.raises(ValidationError):
        StrategyDecision(
            **_base_kwargs(strategy_score=3, max_abs_strategy_score=6, signal_strength=100)
        )


def test_strategy_decision_score_exceeding_max_rejected():
    with pytest.raises(ValidationError):
        StrategyDecision(
            **_base_kwargs(strategy_score=7, max_abs_strategy_score=6, signal_strength=100)
        )


def test_strategy_decision_news_must_be_scoreless():
    decision = StrategyDecision(
        **_base_kwargs(
            strategy_family=StrategyFamily.NEWS,
            strategy_version=NEWS_VERSION,
            strategy_score=None,
            max_abs_strategy_score=None,
            signal_strength=None,
            direction=Direction.NO_TRADE,
        )
    )
    assert decision.strategy_score is None


def test_strategy_decision_news_rejects_nonnull_score():
    with pytest.raises(ValidationError):
        StrategyDecision(
            **_base_kwargs(
                strategy_family=StrategyFamily.NEWS,
                strategy_version=NEWS_VERSION,
                strategy_score=1,
                max_abs_strategy_score=None,
                signal_strength=None,
            )
        )


def test_strategy_decision_technical_family_requires_exact_max_score():
    with pytest.raises(ValidationError):
        StrategyDecision(**_base_kwargs(max_abs_strategy_score=8))  # BREAKOUT max is 6


def test_strategy_decision_non_ready_keeps_family_max_score():
    decision = StrategyDecision(
        **_base_kwargs(
            strategy_family=StrategyFamily.TREND_FOLLOWING,
            strategy_version=TREND_FOLLOWING_VERSION,
            direction=Direction.NO_TRADE,
            strategy_score=None,
            max_abs_strategy_score=8,
            signal_strength=None,
            quality_reasons=("FEATURES_NOT_READY",),
        )
    )
    assert decision.max_abs_strategy_score == 8
    assert decision.strategy_score is None
    assert decision.signal_strength is None


def test_strategy_decision_non_ready_rejects_nonnull_strength():
    with pytest.raises(ValidationError):
        StrategyDecision(
            **_base_kwargs(
                strategy_family=StrategyFamily.MEAN_REVERSION,
                strategy_version=MEAN_REVERSION_VERSION,
                strategy_score=None,
                max_abs_strategy_score=5,
                signal_strength=0,
            )
        )


# --------------------------------------------------------------------------- #
# NewsRoutingContext
# --------------------------------------------------------------------------- #

def test_news_routing_context_available_valid():
    ctx = NewsRoutingContext(
        status=NewsRoutingStatus.AVAILABLE, eligible_for_auto=True, degradation_reason=None
    )
    assert ctx.eligible_for_auto is True


def test_news_routing_context_available_ineligible_is_valid():
    ctx = NewsRoutingContext(
        status=NewsRoutingStatus.AVAILABLE, eligible_for_auto=False, degradation_reason=None
    )
    assert ctx.status is NewsRoutingStatus.AVAILABLE
    assert ctx.eligible_for_auto is False


def test_news_routing_context_unavailable_valid():
    ctx = NewsRoutingContext(
        status=NewsRoutingStatus.UNAVAILABLE,
        eligible_for_auto=False,
        degradation_reason="provider outage",
    )
    assert ctx.degradation_reason == "provider outage"


def test_news_routing_context_unavailable_requires_ineligible():
    with pytest.raises(ValidationError):
        NewsRoutingContext(
            status=NewsRoutingStatus.UNAVAILABLE,
            eligible_for_auto=True,
            degradation_reason="provider outage",
        )


def test_news_routing_context_unavailable_requires_reason():
    with pytest.raises(ValidationError):
        NewsRoutingContext(
            status=NewsRoutingStatus.UNAVAILABLE, eligible_for_auto=False, degradation_reason=None
        )


def test_news_routing_context_available_forbids_reason():
    with pytest.raises(ValidationError):
        NewsRoutingContext(
            status=NewsRoutingStatus.AVAILABLE,
            eligible_for_auto=True,
            degradation_reason="should not be set",
        )


def test_news_routing_context_is_frozen():
    ctx = NewsRoutingContext(
        status=NewsRoutingStatus.AVAILABLE, eligible_for_auto=True, degradation_reason=None
    )
    with pytest.raises(ValidationError):
        ctx.eligible_for_auto = False  # type: ignore[misc]


# --------------------------------------------------------------------------- #
# RoutingAudit / AutoRoutingDecision
# --------------------------------------------------------------------------- #

def _audit(**overrides) -> RoutingAudit:
    data = dict(
        router_version=AUTO_ROUTER_VERSION,
        selection_reason=AutoSelectionReason.SYSTEMATIC_QUANT_FALLBACK,
        news_status=NewsRoutingStatus.AVAILABLE,
        news_degradation_reason=None,
    )
    data.update(overrides)
    return RoutingAudit(**data)


def test_routing_audit_valid():
    audit = _audit()
    assert audit.router_version == AUTO_ROUTER_VERSION


def test_routing_audit_rejects_wrong_router_version():
    with pytest.raises(ValidationError):
        _audit(router_version="auto-router-v9.9")


def test_routing_audit_available_forbids_degradation_reason():
    with pytest.raises(ValidationError):
        _audit(news_status=NewsRoutingStatus.AVAILABLE, news_degradation_reason="x")


def test_routing_audit_unavailable_allows_degradation_reason():
    audit = _audit(news_status=NewsRoutingStatus.UNAVAILABLE, news_degradation_reason="outage")
    assert audit.news_degradation_reason == "outage"


def test_routing_audit_is_frozen():
    audit = _audit()
    with pytest.raises(ValidationError):
        audit.selection_reason = AutoSelectionReason.NEWS_ELIGIBLE  # type: ignore[misc]


def test_auto_routing_decision_valid():
    decision = AutoRoutingDecision(
        requested_strategy_family=StrategyFamily.AUTO,
        selected_strategy_family=StrategyFamily.BREAKOUT,
        audit=_audit(selection_reason=AutoSelectionReason.BREAKOUT_REGIME),
    )
    assert decision.selected_strategy_family is StrategyFamily.BREAKOUT


def test_auto_routing_decision_requires_auto_requested():
    with pytest.raises(ValidationError):
        AutoRoutingDecision(
            requested_strategy_family=StrategyFamily.BREAKOUT,
            selected_strategy_family=StrategyFamily.BREAKOUT,
            audit=_audit(),
        )


def test_auto_routing_decision_selected_cannot_be_auto():
    with pytest.raises(ValidationError):
        AutoRoutingDecision(
            requested_strategy_family=StrategyFamily.AUTO,
            selected_strategy_family=StrategyFamily.AUTO,
            audit=_audit(),
        )


def test_auto_routing_decision_is_frozen():
    decision = AutoRoutingDecision(
        requested_strategy_family=StrategyFamily.AUTO,
        selected_strategy_family=StrategyFamily.BREAKOUT,
        audit=_audit(selection_reason=AutoSelectionReason.BREAKOUT_REGIME),
    )
    with pytest.raises(ValidationError):
        decision.selected_strategy_family = StrategyFamily.MEAN_REVERSION  # type: ignore[misc]
