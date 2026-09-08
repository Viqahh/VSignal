from datetime import timedelta
from decimal import Decimal

import pytest

from app.risk.engine import evaluate_risk
from app.risk.errors import RiskInputError
from app.signals.models import Direction

from .conftest import OPEN_TIME, aligned, make_candle, make_feature_row, make_signal

ENTRY = Decimal("100")


def test_fully_aligned_inputs_are_accepted():
    signal, features, candle = aligned(Direction.BUY)
    assert evaluate_risk(signal, features, candle, ENTRY).direction is Direction.BUY


def test_signal_feature_symbol_mismatch_rejected():
    signal = make_signal(Direction.BUY, symbol="BTCUSDT")
    features = make_feature_row(symbol="ETHUSDT")
    candle = make_candle(symbol="BTCUSDT")
    with pytest.raises(RiskInputError, match="symbol mismatch"):
        evaluate_risk(signal, features, candle, ENTRY)


def test_signal_candle_timeframe_mismatch_rejected():
    signal = make_signal(Direction.BUY, timeframe="H1")
    features = make_feature_row(timeframe="H1")
    candle = make_candle(timeframe="H4")
    with pytest.raises(RiskInputError, match="timeframe mismatch"):
        evaluate_risk(signal, features, candle, ENTRY)


def test_open_time_mismatch_rejected():
    signal = make_signal(Direction.BUY)
    features = make_feature_row(open_time=OPEN_TIME + timedelta(hours=1))
    candle = make_candle()
    with pytest.raises(RiskInputError, match="open_time mismatch"):
        evaluate_risk(signal, features, candle, ENTRY)


def test_unclosed_analysis_candle_rejected():
    signal, features, _ = aligned(Direction.BUY)
    candle = make_candle(is_closed=False)
    with pytest.raises(RiskInputError, match="not closed"):
        evaluate_risk(signal, features, candle, ENTRY)


def test_unsupported_feature_version_rejected():
    signal = make_signal(Direction.BUY, feature_version="features-v0.2")
    features = make_feature_row(feature_version="features-v0.2")
    candle = make_candle()
    with pytest.raises(RiskInputError, match="feature_version"):
        evaluate_risk(signal, features, candle, ENTRY)


def test_unsupported_strategy_version_rejected():
    signal = make_signal(Direction.BUY, strategy_version="trend-baseline-v0.2")
    features = make_feature_row()
    candle = make_candle()
    with pytest.raises(RiskInputError, match="strategy_version"):
        evaluate_risk(signal, features, candle, ENTRY)


@pytest.mark.parametrize(
    "symbol, timeframe",
    [("btcusdt", "H1"), ("BTCUSDT", "h1"), ("XRPUSDT", "H1"), ("BTCUSDT", "D1")],
)
def test_non_canonical_or_unsupported_symbol_timeframe_rejected(symbol, timeframe):
    signal = make_signal(Direction.BUY, symbol=symbol, timeframe=timeframe)
    features = make_feature_row(symbol=symbol, timeframe=timeframe)
    candle = make_candle(symbol=symbol, timeframe=timeframe)
    with pytest.raises(RiskInputError):
        evaluate_risk(signal, features, candle, ENTRY)
