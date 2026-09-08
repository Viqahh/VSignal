"""Frozen research configuration for the one Phase 4 strategy.

``trend-baseline-v0.1`` is a trend-following deterministic benchmark. These are
initial benchmark parameters, **not** claims of optimality — they must be
evaluated out-of-sample in Phase 7/8, and any change to a rule, threshold, or
penalty requires a new ``strategy_version``. Values are code-level immutable and
are deliberately **not** configurable via environment variables.
"""

from __future__ import annotations

from pydantic import BaseModel, model_validator

STRATEGY_VERSION = "trend-baseline-v0.1"
EXPECTED_FEATURE_VERSION = "features-v0.1"


class StrategyConfig(BaseModel):
    model_config = {"frozen": True}

    buy_score_threshold: int = 4
    sell_score_threshold: int = -4

    ema_slope_noise_threshold: float = 0.0001
    adx_trend_threshold: float = 20.0
    volume_z_confirm_threshold: float = 1.0

    rsi_bull_min: float = 55.0
    rsi_bull_max: float = 70.0
    rsi_bear_min: float = 30.0
    rsi_bear_max: float = 45.0

    rsi_long_extreme: float = 75.0
    rsi_short_extreme: float = 25.0
    rsi_extreme_penalty: int = 1

    max_abs_directional_score: int = 8

    @model_validator(mode="after")
    def _check_invariants(self) -> StrategyConfig:
        if not (self.sell_score_threshold < 0 < self.buy_score_threshold):
            raise ValueError("need sell_score_threshold < 0 < buy_score_threshold")
        if self.buy_score_threshold > self.max_abs_directional_score:
            raise ValueError("buy_score_threshold exceeds max_abs_directional_score")
        if abs(self.sell_score_threshold) > self.max_abs_directional_score:
            raise ValueError("sell_score_threshold exceeds max_abs_directional_score")
        if self.ema_slope_noise_threshold < 0:
            raise ValueError("ema_slope_noise_threshold must be >= 0")
        if self.adx_trend_threshold < 0:
            raise ValueError("adx_trend_threshold must be >= 0")
        if self.volume_z_confirm_threshold < 0:
            raise ValueError("volume_z_confirm_threshold must be >= 0")
        if not (
            self.rsi_short_extreme
            < self.rsi_bear_min
            <= self.rsi_bear_max
            < self.rsi_bull_min
            <= self.rsi_bull_max
            < self.rsi_long_extreme
        ):
            raise ValueError("RSI zone / extreme thresholds are not ordered correctly")
        if self.rsi_extreme_penalty < 1:
            raise ValueError("rsi_extreme_penalty must be >= 1")
        return self


#: The single production configuration. Do not build a registry of strategies.
TREND_BASELINE_V0_1 = StrategyConfig()
