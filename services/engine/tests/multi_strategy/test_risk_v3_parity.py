"""Mandatory A9C acceptance gate: mechanical risk-v0.3 parity against
risk-v0.2 for TREND_FOLLOWING, for both BUY and SELL, plus rejection-
semantics parity for SIGNAL_NOT_DIRECTIONAL/ATR_TOO_SMALL/STOP_TOO_WIDE.

Uses the real evaluators on both sides (`evaluate_signal_v2` +
`evaluate_risk_v2` vs. `evaluate_trend_following` + `evaluate_risk_v3`) --
not hand-built decisions -- to prove the whole A8->A9 compatibility chain,
not just the risk geometry in isolation.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.multi_strategy.risk import RISK_VERSION_V3, evaluate_risk_v3
from app.multi_strategy.strategies import evaluate_trend_following
from app.risk.models import ATR_TOO_SMALL, SIGNAL_NOT_DIRECTIONAL, STOP_TOO_WIDE
from app.signals.models import Direction
from app.trading_modes.domain import TradingStyle
from app.trading_modes.risk import RISK_VERSION_V2, evaluate_risk_v2
from app.trading_modes.signal import evaluate_signal_v2

from .conftest import make_feature_row

ENTRY = Decimal("100")

#: Trend-following contribution recipe reused from `test_trend_parity.py`,
#: guaranteed directional (BUY) / mirrored (SELL) under `evaluate_signal_v2`.
_BULL_KWARGS = dict(
    ema20=110.0,
    ema50=105.0,
    ema100=100.0,
    ema20_slope=0.0,
    ema50_slope=0.0,
    close_vs_ema100=1.0,
    rsi14=60.0,
    adx14=25.0,
    volume_zscore20=0.0,
)
_BEAR_KWARGS = dict(
    ema20=90.0,
    ema50=95.0,
    ema100=100.0,
    ema20_slope=0.0,
    ema50_slope=0.0,
    close_vs_ema100=-1.0,
    rsi14=40.0,
    adx14=25.0,
    volume_zscore20=0.0,
)
_NEUTRAL_KWARGS = dict(
    ema20=100.0,
    ema50=100.0,
    ema100=100.0,
    ema20_slope=0.0,
    ema50_slope=0.0,
    close_vs_ema100=0.0,
    rsi14=50.0,
    adx14=5.0,
    volume_zscore20=0.0,
)


def _shared_fields(decision) -> dict:
    return {
        "candidate_direction": decision.candidate_direction,
        "direction": decision.direction,
        "entry": decision.entry,
        "atr14": decision.atr14,
        "structure_reference": decision.structure_reference,
        "structure_stop": decision.structure_stop,
        "minimum_stop": decision.minimum_stop,
        "risk_distance": decision.risk_distance,
        "max_allowed_risk_distance": decision.max_allowed_risk_distance,
        "stop": decision.stop,
        "targets": tuple((t.level, t.price, t.rr) for t in decision.targets),
        "signal_strength": decision.signal_strength,
        "confidence": decision.confidence,
        "risk_reasons": decision.risk_reasons,
    }


@pytest.mark.parametrize(
    "kwargs,expected_direction", [(_BULL_KWARGS, Direction.BUY), (_BEAR_KWARGS, Direction.SELL)]
)
def test_accepted_plan_parity(kwargs, expected_direction):
    features = make_feature_row(**kwargs)

    signal = evaluate_signal_v2(features)
    strategy_decision = evaluate_trend_following(features)

    assert signal.direction is expected_direction
    assert strategy_decision.direction is expected_direction

    v2_decision = evaluate_risk_v2(
        signal, features, _candle(features), ENTRY, TradingStyle.DAY_TRADE
    )
    v3_decision = evaluate_risk_v3(
        strategy_decision, features, _candle(features), ENTRY, TradingStyle.DAY_TRADE
    )

    assert _shared_fields(v2_decision) == _shared_fields(v3_decision)
    assert v2_decision.risk_version == RISK_VERSION_V2
    assert v3_decision.risk_version == RISK_VERSION_V3
    assert v2_decision.strategy_version == "trend-baseline-v0.2"
    assert v3_decision.strategy_version == "trend-following-v0.1"
    assert v2_decision.expires_at == v3_decision.expires_at
    assert v2_decision.trading_style is v3_decision.trading_style is TradingStyle.DAY_TRADE


@pytest.mark.parametrize(
    "reason,kwargs",
    [
        (SIGNAL_NOT_DIRECTIONAL, _NEUTRAL_KWARGS),
        (ATR_TOO_SMALL, {**_BULL_KWARGS, "atr14": 0.0}),
        (
            STOP_TOO_WIDE,
            {**_BULL_KWARGS, "atr14": 1.0, "structure_low20": 50.0, "structure_high20": 150.0},
        ),
    ],
)
def test_rejection_semantics_parity(reason, kwargs):
    features = make_feature_row(**kwargs)

    signal = evaluate_signal_v2(features)
    strategy_decision = evaluate_trend_following(features)

    v2_decision = evaluate_risk_v2(
        signal, features, _candle(features), ENTRY, TradingStyle.DAY_TRADE
    )
    v3_decision = evaluate_risk_v3(
        strategy_decision, features, _candle(features), ENTRY, TradingStyle.DAY_TRADE
    )

    assert v2_decision.direction is Direction.NO_TRADE
    assert v3_decision.direction is Direction.NO_TRADE
    assert v2_decision.risk_reasons == v3_decision.risk_reasons == (reason,)
    assert v2_decision.entry == v3_decision.entry
    assert v2_decision.holding_horizon_seconds is None
    assert v3_decision.holding_horizon_seconds is None
    assert v2_decision.expires_at is None
    assert v3_decision.expires_at is None


def _candle(features):
    from .helpers_a9c import make_candle

    return make_candle(open_time=features.open_time, timeframe=features.timeframe)
