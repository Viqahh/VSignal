"""A3A trusted candle-input validation: empty/mixed/non-closed/non-canonical
sequences are rejected through the existing `app.features`/`app.market_data`
engine contracts, and the latest candle is chosen deterministically."""

from __future__ import annotations

import pytest

from app.analysis import (
    EmptyMarketDataError,
    InvalidMarketDataError,
    build_analysis_snapshot,
)

from .conftest import make_candles, wavy_closes


def test_empty_candle_sequence_rejected():
    with pytest.raises(EmptyMarketDataError) as excinfo:
        build_analysis_snapshot([])
    assert excinfo.value.code == "EMPTY_MARKET_DATA"


def test_mixed_symbols_rejected():
    btc = make_candles(wavy_closes(140), symbol="BTCUSDT")
    eth = make_candles([1.0], symbol="ETHUSDT")
    with pytest.raises(InvalidMarketDataError) as excinfo:
        build_analysis_snapshot(btc + eth)
    assert excinfo.value.code == "INVALID_MARKET_DATA"


def test_mixed_timeframes_rejected():
    h1 = make_candles(wavy_closes(140), timeframe="H1")
    m15 = make_candles([1.0], timeframe="M15")
    with pytest.raises(InvalidMarketDataError):
        build_analysis_snapshot(h1 + m15)


def test_non_closed_candle_rejected():
    candles = make_candles(wavy_closes(140))
    unclosed = candles[-1].model_copy(update={"is_closed": False})
    with pytest.raises(InvalidMarketDataError):
        build_analysis_snapshot(candles[:-1] + [unclosed])


def test_noncanonical_symbol_rejected():
    candles = make_candles(wavy_closes(140), symbol="btcusdt")
    with pytest.raises(InvalidMarketDataError):
        build_analysis_snapshot(candles)


def test_noncanonical_timeframe_rejected():
    candles = make_candles(wavy_closes(140), timeframe="1h")
    with pytest.raises(InvalidMarketDataError):
        build_analysis_snapshot(candles)


def test_gapped_sequence_rejected():
    candles = make_candles(wavy_closes(140))
    gapped = candles[:50] + candles[52:]  # drop two consecutive candles
    with pytest.raises(InvalidMarketDataError):
        build_analysis_snapshot(gapped)


def test_latest_candle_chosen_deterministically():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    assert result.candle == candles[-1]
    assert result.analysis.market_overview.latest_closed_candle == candles[-1]


def test_latest_candle_choice_independent_of_reordering_within_same_list():
    """Calling twice with the identical input yields the identical latest
    candle — the selection is deterministic, not order-of-evaluation
    dependent."""
    candles = make_candles(wavy_closes(140))
    first = build_analysis_snapshot(candles)
    second = build_analysis_snapshot(list(candles))
    assert first.candle == second.candle == candles[-1]
