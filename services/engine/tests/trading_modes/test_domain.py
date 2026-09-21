import pytest

from app.market_data.errors import UnsupportedTimeframe
from app.market_data.symbols import SUPPORTED_SYMBOLS
from app.trading_modes.domain import (
    TIMEFRAME_SECONDS_V2,
    TIMEFRAME_TO_BINANCE_V2,
    TradingStyle,
    binance_interval_v2,
    interval_ms_v2,
    validate_symbol,
    validate_timeframe_v2,
)

EXPECTED_MAPPING = {
    "M1": ("1m", 60),
    "M5": ("5m", 300),
    "M15": ("15m", 900),
    "M30": ("30m", 1800),
    "H1": ("1h", 3600),
    "H4": ("4h", 14400),
    "D1": ("1d", 86400),
}


def test_exact_seven_timeframe_domain():
    assert set(TIMEFRAME_TO_BINANCE_V2) == set(EXPECTED_MAPPING)
    assert set(TIMEFRAME_SECONDS_V2) == set(EXPECTED_MAPPING)


@pytest.mark.parametrize("timeframe", list(EXPECTED_MAPPING))
def test_exact_binance_interval_and_seconds_per_timeframe(timeframe):
    interval, seconds = EXPECTED_MAPPING[timeframe]
    assert TIMEFRAME_TO_BINANCE_V2[timeframe] == interval
    assert TIMEFRAME_SECONDS_V2[timeframe] == seconds
    assert binance_interval_v2(timeframe) == interval
    assert interval_ms_v2(timeframe) == seconds * 1000


def test_m1_maps_to_1m_and_60000ms():
    assert binance_interval_v2("M1") == "1m"
    assert interval_ms_v2("M1") == 60_000


def test_m5_maps_to_5m_and_300000ms():
    assert binance_interval_v2("M5") == "5m"
    assert interval_ms_v2("M5") == 300_000


def test_m30_maps_to_30m():
    assert binance_interval_v2("M30") == "30m"


def test_d1_maps_to_1d():
    assert binance_interval_v2("D1") == "1d"


def test_validate_timeframe_v2_normalizes_case_and_whitespace():
    assert validate_timeframe_v2(" h1 ") == "H1"


def test_invalid_timeframe_rejected():
    with pytest.raises(UnsupportedTimeframe):
        validate_timeframe_v2("M2")


def test_no_arbitrary_interval_pass_through():
    with pytest.raises(UnsupportedTimeframe):
        binance_interval_v2("1m")  # a raw Binance interval string is not a canonical v2 timeframe


def test_trading_style_exact_enum_values():
    assert {s.value for s in TradingStyle} == {"SCALPING", "DAY_TRADE", "SWING", "POSITION"}


def test_all_28_style_timeframe_combinations_are_independently_valid():
    combos = {
        (style, validate_timeframe_v2(timeframe))
        for style in TradingStyle
        for timeframe in EXPECTED_MAPPING
    }
    assert len(combos) == 28


def test_symbol_universe_reused_from_accepted_legacy_module():
    assert SUPPORTED_SYMBOLS == {"BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"}
    assert validate_symbol("btcusdt") == "BTCUSDT"
