import pytest

from app.signals.errors import SignalInputError
from app.signals.models import FEATURES_NOT_READY, Direction
from app.trading_modes.features import FEATURE_VERSION_V2, calculate_features_v2
from app.trading_modes.signal import BASELINE_STRATEGY_VERSION_V2, evaluate_signal_v2

from .conftest import make_candles_v2, wavy_closes
from .helpers_a8c import ALL_TIMEFRAMES, make_feature_row_v2


def test_strategy_version_identity():
    assert BASELINE_STRATEGY_VERSION_V2 == "trend-baseline-v0.2"


def test_not_ready_row_yields_no_trade_and_features_not_ready_reason():
    row = make_feature_row_v2(is_ready=False)
    decision = evaluate_signal_v2(row)
    assert decision.direction is Direction.NO_TRADE
    assert decision.quality_reasons == (FEATURES_NOT_READY,)
    assert decision.raw_score is None
    assert decision.technical_score is None
    assert decision.strategy_version == BASELINE_STRATEGY_VERSION_V2


def test_wrong_feature_version_rejected():
    row = make_feature_row_v2(feature_version="features-v0.1")
    with pytest.raises(SignalInputError):
        evaluate_signal_v2(row)


def test_non_canonical_timeframe_rejected():
    row = make_feature_row_v2(timeframe="5m")
    with pytest.raises(SignalInputError):
        evaluate_signal_v2(row)


def test_non_canonical_symbol_rejected():
    row = make_feature_row_v2(symbol="btcusdt")
    with pytest.raises(SignalInputError):
        evaluate_signal_v2(row)


@pytest.mark.parametrize("timeframe", list(ALL_TIMEFRAMES))
def test_strong_bull_trend_produces_buy(timeframe):
    row = make_feature_row_v2(
        timeframe=timeframe,
        atr14=4.0,
        structure_low20=99.0,
        structure_high20=101.0,
    )
    row = row.model_copy(
        update={
            "ema20": 110.0,
            "ema50": 105.0,
            "ema100": 100.0,
            "ema20_slope": 0.01,
            "ema50_slope": 0.01,
            "close_vs_ema100": 0.1,
            "rsi14": 60.0,
            "adx14": 25.0,
            "volume_zscore20": 0.0,
        }
    )
    decision = evaluate_signal_v2(row)
    assert decision.direction is Direction.BUY
    assert decision.strategy_version == BASELINE_STRATEGY_VERSION_V2
    assert any(c.rule_id == "TREND_FULL_BULL" for c in decision.contributions)


def test_no_style_input_enters_scoring():
    """`evaluate_signal_v2` takes only a FeatureRow -- no TradingStyle
    parameter exists on its signature at all."""
    import inspect

    sig = inspect.signature(evaluate_signal_v2)
    assert list(sig.parameters) == ["row"]


def test_end_to_end_via_calculate_features_v2_produces_valid_decision():
    candles = make_candles_v2(wavy_closes(150), timeframe="H1")
    rows = calculate_features_v2(candles)
    ready = [r for r in rows if r.is_ready]
    assert ready
    decision = evaluate_signal_v2(ready[-1])
    assert decision.feature_version == FEATURE_VERSION_V2
    assert decision.strategy_version == BASELINE_STRATEGY_VERSION_V2
    assert decision.direction in (Direction.BUY, Direction.SELL, Direction.NO_TRADE)
