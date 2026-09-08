import pytest
from pydantic import ValidationError

from app.signals.strategy import STRATEGY_VERSION, TREND_BASELINE_V0_1, StrategyConfig


def test_frozen_v0_1_defaults_match_the_prompt():
    c = TREND_BASELINE_V0_1
    assert STRATEGY_VERSION == "trend-baseline-v0.1"
    assert (c.buy_score_threshold, c.sell_score_threshold) == (4, -4)
    assert c.ema_slope_noise_threshold == 0.0001
    assert c.adx_trend_threshold == 20.0
    assert c.volume_z_confirm_threshold == 1.0
    assert (c.rsi_bull_min, c.rsi_bull_max) == (55.0, 70.0)
    assert (c.rsi_bear_min, c.rsi_bear_max) == (30.0, 45.0)
    assert (c.rsi_long_extreme, c.rsi_short_extreme) == (75.0, 25.0)
    assert c.rsi_extreme_penalty == 1
    assert c.max_abs_directional_score == 8


def test_config_is_frozen():
    with pytest.raises(ValidationError):
        TREND_BASELINE_V0_1.buy_score_threshold = 5


@pytest.mark.parametrize(
    "overrides",
    [
        dict(buy_score_threshold=-1),                 # not > 0
        dict(sell_score_threshold=1),                 # not < 0
        dict(buy_score_threshold=9),                  # > max_abs_directional_score
        dict(sell_score_threshold=-9),                # abs > max
        dict(ema_slope_noise_threshold=-0.1),
        dict(adx_trend_threshold=-1.0),
        dict(volume_z_confirm_threshold=-1.0),
        dict(rsi_bear_min=80.0),                      # bear zone above bull zone
        dict(rsi_long_extreme=50.0),                  # extreme inside bull zone
        dict(rsi_short_extreme=40.0),                 # extreme above bear zone
    ],
)
def test_invariants_reject_bad_configs(overrides):
    with pytest.raises(ValidationError):
        StrategyConfig(**overrides)
