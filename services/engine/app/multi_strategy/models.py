"""A9B canonical models: `StrategyDecision`, the provider-neutral
`NewsRoutingContext`, and the `AUTO` routing audit/decision models,
accepted by A9A (`docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`).

Every model here is immutable (`frozen=True`); no field is settable after
construction, mirroring the accepted A8 `SignalDecision`/`RiskDecisionV2`
precedent.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType

from pydantic import BaseModel, model_validator

from app.signals.models import Contribution, Direction
from app.trading_modes.features import FEATURE_VERSION_V2

from .domain import AUTO_ROUTER_VERSION, STRATEGY_VERSIONS, StrategyFamily

__all__ = [
    "MAX_ABS_STRATEGY_SCORE",
    "StrategyDecision",
    "NewsRoutingStatus",
    "NewsRoutingContext",
    "AutoSelectionReason",
    "RoutingAudit",
    "AutoRoutingDecision",
]

#: Frozen per-family score-scale maxima (A9A §7). `NEWS` is intentionally
#: absent -- it is scoreless (see `StrategyDecision` invariants below).
#: Exposed as a `MappingProxyType` with no reachable mutable backing dict,
#: mirroring `STRATEGY_VERSIONS`'s immutability discipline.
MAX_ABS_STRATEGY_SCORE: Mapping[StrategyFamily, int] = MappingProxyType({
    StrategyFamily.TREND_FOLLOWING: 8,
    StrategyFamily.MEAN_REVERSION: 5,
    StrategyFamily.BREAKOUT: 6,
    StrategyFamily.SYSTEMATIC_QUANT: 6,
})


class StrategyDecision(BaseModel):
    """One concrete strategy family's evaluation result. Never constructed
    with `strategy_family = AUTO` -- `AUTO` is routing provenance, not an
    executed strategy identity (see `AutoRoutingDecision`)."""

    model_config = {"frozen": True}

    strategy_family: StrategyFamily
    strategy_version: str
    feature_version: str

    symbol: str
    timeframe: str
    analysis_open_time: datetime

    direction: Direction

    strategy_score: int | None
    max_abs_strategy_score: int | None
    signal_strength: int | None
    confidence: None = None

    contributions: tuple[Contribution, ...]
    quality_reasons: tuple[str, ...]

    @model_validator(mode="after")
    def _check_invariants(self) -> StrategyDecision:
        if self.strategy_family is StrategyFamily.AUTO:
            raise ValueError("strategy_family must never be AUTO")

        expected_version = STRATEGY_VERSIONS[self.strategy_family]
        if self.strategy_version != expected_version:
            raise ValueError(
                f"strategy_version {self.strategy_version!r} does not match "
                f"the frozen version {expected_version!r} for "
                f"{self.strategy_family}"
            )

        if self.feature_version != FEATURE_VERSION_V2:
            raise ValueError(
                f"unsupported feature_version {self.feature_version!r}; "
                f"expected {FEATURE_VERSION_V2!r}"
            )

        if self.signal_strength is not None and not (0 <= self.signal_strength <= 100):
            raise ValueError("signal_strength must be within 0..100")

        if self.strategy_family is StrategyFamily.NEWS:
            if self.strategy_score is not None:
                raise ValueError("NEWS strategy_score must be None")
            if self.max_abs_strategy_score is not None:
                raise ValueError("NEWS max_abs_strategy_score must be None")
            if self.signal_strength is not None:
                raise ValueError("NEWS signal_strength must be None")
            return self

        expected_max = MAX_ABS_STRATEGY_SCORE[self.strategy_family]
        if self.max_abs_strategy_score != expected_max:
            raise ValueError(
                f"max_abs_strategy_score {self.max_abs_strategy_score!r} does not "
                f"match the frozen maximum {expected_max!r} for {self.strategy_family}"
            )

        if self.strategy_score is None:
            if self.signal_strength is not None:
                raise ValueError(
                    "signal_strength must be None when strategy_score is None"
                )
            return self

        if abs(self.strategy_score) > self.max_abs_strategy_score:
            raise ValueError(
                f"|strategy_score| {abs(self.strategy_score)} exceeds "
                f"max_abs_strategy_score {self.max_abs_strategy_score}"
            )
        expected_strength = abs(self.strategy_score) * 100 // self.max_abs_strategy_score
        if self.signal_strength != expected_strength:
            raise ValueError(
                f"signal_strength {self.signal_strength!r} does not match "
                f"abs(strategy_score)*100//max_abs_strategy_score "
                f"({expected_strength!r})"
            )
        return self


class NewsRoutingStatus(StrEnum):
    """Provider-neutral NEWS availability, as observed by the (future A9C)
    news layer and handed to the A9B router. A9B never knows Alpha Vantage
    or any concrete provider."""

    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"


class NewsRoutingContext(BaseModel):
    """The minimum provider-neutral fact `route_auto()` needs about NEWS
    eligibility. Carries no Alpha Vantage payload, no article body, no
    publication timestamp, no `event_id`, no `news_reaction_return` --
    those all remain A9C scope."""

    model_config = {"frozen": True}

    status: NewsRoutingStatus
    eligible_for_auto: bool
    degradation_reason: str | None

    @model_validator(mode="after")
    def _check_invariants(self) -> NewsRoutingContext:
        if self.status is NewsRoutingStatus.UNAVAILABLE:
            if self.eligible_for_auto:
                raise ValueError("eligible_for_auto must be False when status is UNAVAILABLE")
            if not self.degradation_reason:
                raise ValueError("degradation_reason must be non-empty when status is UNAVAILABLE")
        else:
            if self.degradation_reason is not None:
                raise ValueError("degradation_reason must be None when status is AVAILABLE")
        return self


class AutoSelectionReason(StrEnum):
    NEWS_ELIGIBLE = "NEWS_ELIGIBLE"
    BREAKOUT_REGIME = "BREAKOUT_REGIME"
    TREND_FOLLOWING_REGIME = "TREND_FOLLOWING_REGIME"
    MEAN_REVERSION_REGIME = "MEAN_REVERSION_REGIME"
    SYSTEMATIC_QUANT_FALLBACK = "SYSTEMATIC_QUANT_FALLBACK"


class RoutingAudit(BaseModel):
    """Minimum accepted `AUTO` routing audit metadata (A9A §11 hardened by
    D118). Never carries performance/win-rate information."""

    model_config = {"frozen": True}

    router_version: str
    selection_reason: AutoSelectionReason
    news_status: NewsRoutingStatus
    news_degradation_reason: str | None

    @model_validator(mode="after")
    def _check_invariants(self) -> RoutingAudit:
        if self.router_version != AUTO_ROUTER_VERSION:
            raise ValueError(
                f"router_version {self.router_version!r} does not match "
                f"the frozen version {AUTO_ROUTER_VERSION!r}"
            )
        if (
            self.news_status is NewsRoutingStatus.AVAILABLE
            and self.news_degradation_reason is not None
        ):
            raise ValueError(
                "news_degradation_reason must be None when news_status is AVAILABLE"
            )
        return self


class AutoRoutingDecision(BaseModel):
    """The result of one `route_auto()` call: which concrete family was
    selected, plus the routing audit. `AUTO` routing is a family-selection
    step only -- this model never carries a `StrategyDecision`."""

    model_config = {"frozen": True}

    requested_strategy_family: StrategyFamily
    selected_strategy_family: StrategyFamily
    audit: RoutingAudit

    @model_validator(mode="after")
    def _check_invariants(self) -> AutoRoutingDecision:
        if self.requested_strategy_family is not StrategyFamily.AUTO:
            raise ValueError("requested_strategy_family must be AUTO")
        if self.selected_strategy_family is StrategyFamily.AUTO:
            raise ValueError("selected_strategy_family must never be AUTO")
        return self
