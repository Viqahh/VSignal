"""Deterministic expiry-horizon metadata (risk-v0.1)."""

from datetime import timedelta
from decimal import Decimal

import pytest

from app.risk.config import TIMEFRAME_HORIZON_BARS, TIMEFRAME_STYLE
from app.risk.engine import evaluate_risk
from app.signals.models import Direction

from .conftest import aligned, make_candle, make_feature_row, make_signal

ENTRY = Decimal("100")


@pytest.mark.parametrize(
    "timeframe, style, bars",
    [("M15", "SCALPING", 12), ("H1", "DAY_TRADE", 12), ("H4", "SWING", 30)],
)
def test_frozen_timeframe_style_and_horizon_mapping(timeframe, style, bars):
    assert TIMEFRAME_STYLE[timeframe] == style
    assert TIMEFRAME_HORIZON_BARS[timeframe] == bars


@pytest.mark.parametrize(
    "timeframe, style, bars, delta",
    [
        ("M15", "SCALPING", 12, timedelta(hours=3)),
        ("H1", "DAY_TRADE", 12, timedelta(hours=12)),
        ("H4", "SWING", 30, timedelta(days=5)),
    ],
)
@pytest.mark.parametrize("direction", [Direction.BUY, Direction.SELL])
def test_accepted_plan_has_exact_style_horizon_and_expiry(
    direction, timeframe, style, bars, delta
):
    signal = make_signal(direction, timeframe=timeframe)
    features = make_feature_row(
        timeframe=timeframe, atr14=4.0, structure_low20=99.0, structure_high20=101.0
    )
    candle = make_candle(timeframe=timeframe)
    d = evaluate_risk(signal, features, candle, ENTRY)

    assert d.direction is direction
    assert d.style == style
    assert d.horizon_bars == bars
    # expires_at = analysis close_time + horizon_bars * timeframe_duration
    assert d.expires_at == candle.close_time + delta
    assert d.expires_at.tzinfo is not None


@pytest.mark.parametrize(
    "builder, reason",
    [
        (lambda: aligned(Direction.NO_TRADE), "SIGNAL_NOT_DIRECTIONAL"),
        (lambda: aligned(Direction.BUY, atr14=0.0), "ATR_TOO_SMALL"),
        (lambda: aligned(Direction.BUY, atr14=4.0, structure_low20=80.0), "STOP_TOO_WIDE"),
    ],
)
def test_no_trade_paths_have_no_horizon_or_expiry_but_keep_style(builder, reason):
    signal, features, candle = builder()
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.direction is Direction.NO_TRADE
    assert d.risk_reasons == (reason,)
    assert d.style == "DAY_TRADE"  # H1 fixtures
    assert d.horizon_bars is None
    assert d.expires_at is None


def test_style_horizon_expiry_are_deterministic_for_identical_inputs():
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=99.0)
    a = evaluate_risk(signal, features, candle, ENTRY)
    b = evaluate_risk(signal, features, candle, ENTRY)
    assert (a.style, a.horizon_bars, a.expires_at) == (b.style, b.horizon_bars, b.expires_at)
    assert a == b


def test_style_is_derived_from_timeframe_not_the_caller():
    # `evaluate_risk` has no style/horizon parameter; style follows the timeframe.
    import inspect

    params = list(inspect.signature(evaluate_risk).parameters)
    assert params == ["signal", "features", "analysis_candle", "entry_price"]

    m15 = evaluate_risk(
        make_signal(Direction.BUY, timeframe="M15"),
        make_feature_row(timeframe="M15", atr14=4.0, structure_low20=99.0),
        make_candle(timeframe="M15"),
        ENTRY,
    )
    assert m15.style == "SCALPING"


def test_existing_stop_r_tp_math_is_unchanged_by_the_expiry_patch():
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=99.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.stop == Decimal("95.00")
    assert d.risk_distance == Decimal("5.00")
    assert [t.price for t in d.targets] == [
        Decimal("110.00"),
        Decimal("115.00"),
        Decimal("120.00"),
    ]
