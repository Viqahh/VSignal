"""The public evaluator is locked to the frozen trend-baseline-v0.1 config.

There is no runtime strategy configuration in Phase 4, so two rule sets can
never share `strategy_version = "trend-baseline-v0.1"`.
"""

import inspect

import pytest

from app.signals import engine as signal_engine
from app.signals.engine import evaluate_signal
from app.signals.models import Direction
from app.signals.strategy import STRATEGY_VERSION, TREND_BASELINE_V0_1, StrategyConfig

from .conftest import full_bear_row, full_bull_row, ready_row


def test_public_evaluator_takes_only_a_feature_row():
    params = list(inspect.signature(evaluate_signal).parameters)
    assert params == ["row"]


def test_cannot_inject_a_config_positionally_or_by_keyword():
    row = full_bull_row()
    other = StrategyConfig(buy_score_threshold=8)
    with pytest.raises(TypeError):
        evaluate_signal(row, other)
    with pytest.raises(TypeError):
        evaluate_signal(row, config=other)


def test_production_path_uses_the_frozen_singleton():
    # the engine binds the module-level frozen config, which equals a plain
    # StrategyConfig() with the v0.1 defaults
    assert signal_engine.TREND_BASELINE_V0_1 is TREND_BASELINE_V0_1
    assert TREND_BASELINE_V0_1 == StrategyConfig()
    assert STRATEGY_VERSION == "trend-baseline-v0.1"


def test_swapping_the_frozen_config_would_change_output_proving_it_is_the_source(monkeypatch):
    # A row that normally scores technical +4 -> BUY.
    row = ready_row(
        ema20=101.0, ema50=100.0, ema100=100.0, close_vs_ema100=0.01,
        ema20_slope=0.001, ema50_slope=0.001, adx14=25.0,
    )
    assert evaluate_signal(row).direction is Direction.BUY

    monkeypatch.setattr(
        signal_engine, "TREND_BASELINE_V0_1", StrategyConfig(buy_score_threshold=8)
    )
    # same input, only the module config changed -> proves the production path
    # reads exactly that global and nothing injectable
    assert evaluate_signal(row).direction is Direction.NO_TRADE


def test_current_scoring_behaviour_is_unchanged():
    bull = evaluate_signal(full_bull_row())
    assert (bull.direction, bull.raw_score, bull.technical_score, bull.signal_strength) == (
        Direction.BUY, 8, 8, 100,
    )
    bear = evaluate_signal(full_bear_row())
    assert (bear.direction, bear.raw_score, bear.technical_score, bear.signal_strength) == (
        Direction.SELL, -8, -8, 100,
    )

    # +3 -> NO_TRADE, +4 -> BUY
    weak = evaluate_signal(ready_row(
        ema20=101.0, ema50=100.0, ema100=100.0, close_vs_ema100=0.01,
        ema20_slope=0.001, ema50_slope=0.001,
    ))
    assert weak.technical_score == 3 and weak.direction is Direction.NO_TRADE

    # RSI penalty: raw +4 -> technical +3 -> NO_TRADE
    penalised = evaluate_signal(ready_row(
        ema20=103, ema50=102, ema100=101, close_vs_ema100=0.02,
        ema20_slope=0.001, ema50_slope=0.001, rsi14=80.0,
    ))
    assert penalised.raw_score == 4 and penalised.technical_score == 3
    assert penalised.direction is Direction.NO_TRADE


def test_deterministic_equality_unchanged():
    row = full_bull_row()
    assert evaluate_signal(row) == evaluate_signal(row)
