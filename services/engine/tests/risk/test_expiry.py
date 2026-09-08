"""Deterministic expiry-horizon metadata (risk-v0.1)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import MappingProxyType

import pytest

from app.risk.config import TIMEFRAME_HORIZON_BARS, TIMEFRAME_STYLE
from app.risk.engine import evaluate_risk
from app.risk.errors import RiskInputError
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


# --- immutable frozen contract --------------------------------------------

def test_frozen_timeframe_mappings_are_read_only():
    assert isinstance(TIMEFRAME_STYLE, MappingProxyType)
    assert isinstance(TIMEFRAME_HORIZON_BARS, MappingProxyType)
    with pytest.raises(TypeError):
        TIMEFRAME_HORIZON_BARS["H1"] = 1
    with pytest.raises(TypeError):
        TIMEFRAME_STYLE["M15"] = "OTHER"
    with pytest.raises(TypeError):
        del TIMEFRAME_HORIZON_BARS["H4"]


def test_no_reachable_backing_dict_can_alter_production_output():
    # a mutation attempt raises and the frozen contract is unchanged
    with pytest.raises(TypeError):
        TIMEFRAME_HORIZON_BARS["H1"] = 1
    assert dict(TIMEFRAME_HORIZON_BARS) == {"M15": 12, "H1": 12, "H4": 30}
    assert dict(TIMEFRAME_STYLE) == {"M15": "SCALPING", "H1": "DAY_TRADE", "H4": "SWING"}

    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=99.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.horizon_bars == 12
    assert d.style == "DAY_TRADE"
    assert d.expires_at == candle.close_time + timedelta(hours=12)


# --- timezone-aware UTC input boundary -----------------------------------

_NAIVE = datetime(2024, 6, 1)  # no tzinfo
_PLUS_8 = timezone(timedelta(hours=8))


def test_naive_analysis_candle_close_time_rejected():
    signal, features, candle = aligned(Direction.BUY)
    bad = candle.model_copy(update={"close_time": datetime(2024, 6, 1, 3)})
    with pytest.raises(RiskInputError, match="close_time must be a timezone-aware UTC"):
        evaluate_risk(signal, features, bad, ENTRY)


def test_naive_analysis_candle_open_time_rejected():
    signal, features, candle = aligned(Direction.BUY)
    bad = candle.model_copy(update={"open_time": _NAIVE})
    with pytest.raises(RiskInputError, match="open_time must be a timezone-aware UTC"):
        evaluate_risk(signal, features, bad, ENTRY)


def test_non_utc_offset_analysis_candle_rejected():
    signal, features, candle = aligned(Direction.BUY)
    bad = candle.model_copy(
        update={
            "open_time": datetime(2024, 6, 1, tzinfo=_PLUS_8),
            "close_time": datetime(2024, 6, 1, 1, tzinfo=_PLUS_8),
        }
    )
    with pytest.raises(RiskInputError, match="timezone-aware UTC"):
        evaluate_risk(signal, features, bad, ENTRY)


def test_naive_signal_analysis_open_time_rejected():
    signal, features, candle = aligned(Direction.BUY)
    bad_signal = signal.model_copy(update={"analysis_open_time": _NAIVE})
    with pytest.raises(RiskInputError, match="signal.analysis_open_time must be a tim"):
        evaluate_risk(bad_signal, features, candle, ENTRY)


def test_naive_features_open_time_rejected():
    signal, features, candle = aligned(Direction.BUY)
    bad_features = features.model_copy(update={"open_time": _NAIVE})
    with pytest.raises(RiskInputError, match="features.open_time must be a tim"):
        evaluate_risk(signal, bad_features, candle, ENTRY)


def test_canonical_utc_timestamps_are_accepted_and_expiry_is_utc():
    signal, features, candle = aligned(Direction.BUY, atr14=4.0, structure_low20=99.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.direction is Direction.BUY
    assert d.expires_at is not None
    assert d.expires_at.tzinfo is not None
    assert d.expires_at.utcoffset() == timedelta(0)
    assert d.analysis_open_time.utcoffset() == timedelta(0)
