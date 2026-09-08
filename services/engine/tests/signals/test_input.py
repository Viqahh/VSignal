import math

import pytest
from pydantic import ValidationError

from app.signals.engine import evaluate_signal
from app.signals.errors import SignalInputError
from app.signals.models import Direction
from app.signals.strategy import STRATEGY_VERSION

from .conftest import full_bull_row, not_ready_row, ready_row


def test_accepts_features_v0_1():
    decision = evaluate_signal(ready_row())
    assert decision.feature_version == "features-v0.1"
    assert decision.strategy_version == STRATEGY_VERSION


def test_unsupported_feature_version_rejected():
    with pytest.raises(SignalInputError, match="feature_version"):
        evaluate_signal(ready_row(feature_version="features-v0.2"))


@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"])
def test_canonical_symbols_accepted(symbol):
    assert evaluate_signal(ready_row(symbol=symbol)).symbol == symbol


@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_canonical_timeframes_accepted(timeframe):
    assert evaluate_signal(ready_row(timeframe=timeframe)).timeframe == timeframe


def test_lowercase_symbol_rejected():
    with pytest.raises(SignalInputError, match="canonical"):
        evaluate_signal(ready_row(symbol="btcusdt"))


def test_lowercase_timeframe_rejected():
    with pytest.raises(SignalInputError, match="canonical"):
        evaluate_signal(ready_row(timeframe="h1"))


def test_unsupported_symbol_rejected():
    with pytest.raises(SignalInputError):
        evaluate_signal(ready_row(symbol="XRPUSDT"))


def test_unsupported_timeframe_rejected():
    with pytest.raises(SignalInputError):
        evaluate_signal(ready_row(timeframe="D1"))


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
@pytest.mark.parametrize(
    "field",
    ["ema20", "ema50", "ema100", "ema20_slope", "ema50_slope",
     "close_vs_ema100", "rsi14", "adx14", "volume_zscore20"],
)
def test_ready_row_with_non_finite_scoring_field_rejected(field, bad):
    with pytest.raises(SignalInputError, match=f"invalid {field}"):
        evaluate_signal(ready_row(**{field: bad}))


@pytest.mark.parametrize(
    "field",
    ["ema20", "rsi14", "adx14", "volume_zscore20", "close_vs_ema100"],
)
def test_ready_row_with_required_field_none_rejected(field):
    with pytest.raises(SignalInputError, match=f"invalid {field}"):
        evaluate_signal(ready_row(**{field: None}))


def test_both_breakout_and_breakdown_true_rejected():
    with pytest.raises(SignalInputError, match="both breakout"):
        evaluate_signal(ready_row(breakout_high20=True, breakdown_low20=True))


def test_non_ready_row_is_explicit_no_trade_not_an_error():
    decision = evaluate_signal(not_ready_row())
    assert decision.direction is Direction.NO_TRADE
    assert decision.raw_score is None
    assert decision.technical_score is None
    assert decision.signal_strength is None
    assert decision.confidence is None
    assert decision.quality_reasons == ("FEATURES_NOT_READY",)
    assert decision.contributions == ()


def test_decision_model_is_frozen():
    decision = evaluate_signal(full_bull_row())
    with pytest.raises(ValidationError):
        decision.direction = Direction.SELL
