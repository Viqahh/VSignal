"""Mechanical proof that every A9B policy object is immutable (A9A §12,
D115/D118-hardened discipline)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.multi_strategy.domain import STRATEGY_VERSIONS, StrategyFamily
from app.multi_strategy.models import (
    MAX_ABS_STRATEGY_SCORE,
    AutoRoutingDecision,
    AutoSelectionReason,
    NewsRoutingContext,
    NewsRoutingStatus,
    RoutingAudit,
    StrategyDecision,
)
from app.multi_strategy.router import AUTO_PRIORITY
from app.multi_strategy.strategies import (
    BREAKOUT_V0_1,
    MEAN_REVERSION_V0_1,
    SYSTEMATIC_QUANT_V0_1,
)
from app.signals.models import Direction

from .conftest import OPEN_TIME


def test_strategy_config_models_reject_mutation():
    with pytest.raises(ValidationError):
        MEAN_REVERSION_V0_1.adx_regime_threshold = 99.0  # type: ignore[misc]
    with pytest.raises(ValidationError):
        BREAKOUT_V0_1.buy_score_threshold = 1  # type: ignore[misc]
    with pytest.raises(ValidationError):
        SYSTEMATIC_QUANT_V0_1.max_abs_score = 1  # type: ignore[misc]


def test_concrete_strategy_version_registry_rejects_item_assignment():
    with pytest.raises(TypeError):
        STRATEGY_VERSIONS[StrategyFamily.BREAKOUT] = "tampered"  # type: ignore[index]


def test_max_abs_strategy_score_rejects_item_assignment():
    with pytest.raises(TypeError):
        MAX_ABS_STRATEGY_SCORE[StrategyFamily.BREAKOUT] = 99  # type: ignore[index]


def test_auto_priority_is_tuple_and_caller_cannot_mutate_in_place():
    assert isinstance(AUTO_PRIORITY, tuple)
    with pytest.raises(TypeError):
        AUTO_PRIORITY[0] = StrategyFamily.SYSTEMATIC_QUANT  # type: ignore[index]
    with pytest.raises(AttributeError):
        AUTO_PRIORITY.append(StrategyFamily.SYSTEMATIC_QUANT)  # type: ignore[attr-defined]


def test_news_routing_context_frozen():
    ctx = NewsRoutingContext(
        status=NewsRoutingStatus.AVAILABLE, eligible_for_auto=True, degradation_reason=None
    )
    with pytest.raises(ValidationError):
        ctx.status = NewsRoutingStatus.UNAVAILABLE  # type: ignore[misc]


def test_strategy_decision_frozen():
    decision = StrategyDecision(
        strategy_family=StrategyFamily.BREAKOUT,
        strategy_version="breakout-v0.1",
        feature_version="features-v0.2",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=OPEN_TIME,
        direction=Direction.NO_TRADE,
        strategy_score=0,
        max_abs_strategy_score=6,
        signal_strength=0,
        confidence=None,
        contributions=(),
        quality_reasons=(),
    )
    with pytest.raises(ValidationError):
        decision.direction = Direction.BUY  # type: ignore[misc]


def test_routing_audit_frozen():
    audit = RoutingAudit(
        router_version="auto-router-v0.1",
        selection_reason=AutoSelectionReason.SYSTEMATIC_QUANT_FALLBACK,
        news_status=NewsRoutingStatus.AVAILABLE,
        news_degradation_reason=None,
    )
    with pytest.raises(ValidationError):
        audit.router_version = "tampered"  # type: ignore[misc]


def test_auto_routing_decision_frozen():
    decision = AutoRoutingDecision(
        requested_strategy_family=StrategyFamily.AUTO,
        selected_strategy_family=StrategyFamily.SYSTEMATIC_QUANT,
        audit=RoutingAudit(
            router_version="auto-router-v0.1",
            selection_reason=AutoSelectionReason.SYSTEMATIC_QUANT_FALLBACK,
            news_status=NewsRoutingStatus.AVAILABLE,
            news_degradation_reason=None,
        ),
    )
    with pytest.raises(ValidationError):
        decision.selected_strategy_family = StrategyFamily.BREAKOUT  # type: ignore[misc]


def test_no_mutable_backing_dict_reachable_for_policy_mappings():
    assert type(STRATEGY_VERSIONS).__name__ == "mappingproxy"
    assert type(MAX_ABS_STRATEGY_SCORE).__name__ == "mappingproxy"
    assert not hasattr(STRATEGY_VERSIONS, "__setitem__")
    assert not hasattr(MAX_ABS_STRATEGY_SCORE, "__setitem__")
