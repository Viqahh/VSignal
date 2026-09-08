import pytest

from app.market_data.errors import UnsupportedSymbol, UnsupportedTimeframe
from app.market_data.symbols import (
    SUPPORTED_SYMBOLS,
    binance_interval,
    interval_ms,
    validate_symbol,
    validate_timeframe,
)


@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"])
def test_all_four_supported_symbols_accepted(symbol):
    assert validate_symbol(symbol) == symbol


def test_supported_symbol_set_is_exactly_the_mvp_four():
    assert SUPPORTED_SYMBOLS == {"BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"}


def test_symbol_is_normalized_case_and_whitespace():
    assert validate_symbol(" btcusdt ") == "BTCUSDT"


@pytest.mark.parametrize("symbol", ["XRPUSDT", "BTCUSD", "BTC", "", "DOGEUSDT"])
def test_unsupported_symbol_rejected(symbol):
    with pytest.raises(UnsupportedSymbol):
        validate_symbol(symbol)


@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_all_three_timeframes_accepted(timeframe):
    assert validate_timeframe(timeframe) == timeframe


def test_timeframe_is_normalized():
    assert validate_timeframe(" h1 ") == "H1"


@pytest.mark.parametrize("timeframe", ["15m", "1h", "M1", "H2", "D1", "", "M15 "])
def test_unsupported_timeframe_rejected(timeframe):
    if timeframe == "M15 ":
        # trailing space still normalizes to a supported value
        assert validate_timeframe(timeframe) == "M15"
        return
    with pytest.raises(UnsupportedTimeframe):
        validate_timeframe(timeframe)


def test_interval_mapping_is_exact():
    assert binance_interval("M15") == "15m"
    assert binance_interval("H1") == "1h"
    assert binance_interval("H4") == "4h"


def test_interval_ms_matches_timeframe():
    assert interval_ms("M15") == 900_000
    assert interval_ms("H1") == 3_600_000
    assert interval_ms("H4") == 14_400_000
