"""Mandatory A8C acceptance gate: mechanical risk-v0.2 parity against
risk-v0.1 for the three original canonical pairs (M15+SCALPING,
H1+DAY_TRADE, H4+SWING), for both BUY and SELL, plus rejection-semantics
parity for SIGNAL_NOT_DIRECTIONAL/ATR_TOO_SMALL/STOP_TOO_WIDE on one
canonical pair. `expires_at` must match exactly for equivalent inputs.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.risk.engine import evaluate_risk
from app.risk.models import ATR_TOO_SMALL, SIGNAL_NOT_DIRECTIONAL, STOP_TOO_WIDE
from app.signals.models import Direction
from app.trading_modes.domain import TradingStyle
from app.trading_modes.risk import evaluate_risk_v2

from ..risk.conftest import make_candle, make_feature_row, make_signal
from .helpers_a8c import make_candle_v2, make_feature_row_v2, make_signal_v2

# The three original canonical pairs whose effective v0.1 horizon duration
# is preserved exactly by the v0.2 style-horizon policy.
CANONICAL_PAIRS = (
    ("M15", TradingStyle.SCALPING),
    ("H1", TradingStyle.DAY_TRADE),
    ("H4", TradingStyle.SWING),
)

ENTRY = Decimal("100")


def _build_v1(direction, timeframe, *, atr14=4.0, structure_low20=99.0, structure_high20=101.0):
    signal = make_signal(direction, timeframe=timeframe)
    features = make_feature_row(
        atr14=atr14,
        structure_low20=structure_low20,
        structure_high20=structure_high20,
        timeframe=timeframe,
    )
    candle = make_candle("100", timeframe=timeframe)
    return signal, features, candle


def _build_v2(direction, timeframe, *, atr14=4.0, structure_low20=99.0, structure_high20=101.0):
    signal = make_signal_v2(direction, timeframe=timeframe)
    features = make_feature_row_v2(
        atr14=atr14,
        structure_low20=structure_low20,
        structure_high20=structure_high20,
        timeframe=timeframe,
    )
    candle = make_candle_v2("100", timeframe=timeframe)
    return signal, features, candle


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
        "risk_reasons": decision.risk_reasons,
    }


@pytest.mark.parametrize("timeframe,style", CANONICAL_PAIRS)
@pytest.mark.parametrize("direction", [Direction.BUY, Direction.SELL])
def test_accepted_plan_parity(timeframe, style, direction):
    v1_signal, v1_features, v1_candle = _build_v1(direction, timeframe)
    v2_signal, v2_features, v2_candle = _build_v2(direction, timeframe)

    v1_decision = evaluate_risk(v1_signal, v1_features, v1_candle, ENTRY)
    v2_decision = evaluate_risk_v2(v2_signal, v2_features, v2_candle, ENTRY, style)

    assert v1_decision.direction is not Direction.NO_TRADE, "expected an accepted plan"
    assert _shared_fields(v1_decision) == _shared_fields(v2_decision)

    # expires_at must match exactly for equivalent inputs on these
    # canonical pairs (v0.1's horizon_bars*timeframe_duration equals
    # v0.2's holding_horizon_seconds by construction).
    assert v1_decision.expires_at == v2_decision.expires_at
    assert v2_decision.trading_style is style
    assert v2_decision.holding_horizon_seconds is not None


@pytest.mark.parametrize("reason,kwargs", [
    (SIGNAL_NOT_DIRECTIONAL, {}),
    (ATR_TOO_SMALL, {"atr14": 0.0}),
    (STOP_TOO_WIDE, {"atr14": 1.0, "structure_low20": 50.0, "structure_high20": 150.0}),
])
def test_rejection_semantics_parity_on_h1_day_trade(reason, kwargs):
    direction = Direction.NO_TRADE if reason == SIGNAL_NOT_DIRECTIONAL else Direction.BUY

    v1_signal, v1_features, v1_candle = _build_v1(direction, "H1", **kwargs)
    v2_signal, v2_features, v2_candle = _build_v2(direction, "H1", **kwargs)

    v1_decision = evaluate_risk(v1_signal, v1_features, v1_candle, ENTRY)
    v2_decision = evaluate_risk_v2(
        v2_signal, v2_features, v2_candle, ENTRY, TradingStyle.DAY_TRADE
    )

    assert v1_decision.direction is Direction.NO_TRADE
    assert v2_decision.direction is Direction.NO_TRADE
    assert v1_decision.risk_reasons == v2_decision.risk_reasons == (reason,)
    # Only SIGNAL_NOT_DIRECTIONAL's fast path carries entry=None; the
    # ATR_TOO_SMALL/STOP_TOO_WIDE rejection paths still record the
    # considered entry_price -- identical behavior in v1 and v2.
    assert v1_decision.entry == v2_decision.entry
    assert v2_decision.trading_style is TradingStyle.DAY_TRADE
    assert v2_decision.holding_horizon_seconds is None
    assert v2_decision.expires_at is None
