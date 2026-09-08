import pytest

from app.market_data.errors import MarketDataInvalid
from app.market_data.parsing import parse_kline_row
from app.market_data.validation import validate_candle, validate_sequence

from .conftest import M15_MS, REFERENCE_TIME, kline_row


def _candle(row):
    return parse_kline_row(row, symbol="BTCUSDT", timeframe="M15", fetched_at=REFERENCE_TIME)


def test_valid_ohlc_passes():
    validate_candle(_candle(kline_row(1704067200000)))


@pytest.mark.parametrize(
    "field, value, match",
    [
        ("high", "104.00", "high"),   # high below close (105)
        ("high", "99.00", "high"),    # high below open (100)
        ("low", "101.00", "low"),     # low above open (100)
        ("low", "106.00", "low"),     # low above close (105)
        ("volume", "-1", "negative volume"),
        ("quote_volume", "-0.01", "negative quote_volume"),
    ],
)
def test_broken_ohlc_rejected(field, value, match):
    row = kline_row(1704067200000)
    index = {"high": 2, "low": 3, "volume": 5, "quote_volume": 7}[field]
    row[index] = value
    with pytest.raises(MarketDataInvalid, match=match):
        validate_candle(_candle(row))


def test_high_below_low_rejected():
    row = kline_row(1704067200000, open="100", high="100", low="100", close="100")
    row[2] = "95.00"  # high
    row[3] = "97.00"  # low  -> high < low, but also high < open/close first
    with pytest.raises(MarketDataInvalid):
        validate_candle(_candle(row))


def test_negative_trade_count_rejected():
    row = kline_row(1704067200000)
    row[8] = -5
    with pytest.raises(MarketDataInvalid, match="negative trade_count"):
        validate_candle(_candle(row))


def test_open_time_not_before_close_time_rejected():
    row = kline_row(1704067200000, close_ms=1704067200000)  # equal to open
    with pytest.raises(MarketDataInvalid, match="not before"):
        validate_candle(_candle(row))


def test_contiguous_sequence_passes():
    rows = [kline_row(1704067200000 + i * M15_MS) for i in range(4)]
    validate_sequence([_candle(r) for r in rows], interval_ms=M15_MS)


def test_duplicate_open_time_detected():
    rows = [kline_row(1704067200000), kline_row(1704067200000)]
    with pytest.raises(MarketDataInvalid, match="duplicate"):
        validate_sequence([_candle(r) for r in rows], interval_ms=M15_MS)


def test_out_of_order_detected():
    rows = [kline_row(1704067200000 + M15_MS), kline_row(1704067200000)]
    with pytest.raises(MarketDataInvalid, match="out of chronological order"):
        validate_sequence([_candle(r) for r in rows], interval_ms=M15_MS)


def test_gap_detected():
    rows = [kline_row(1704067200000), kline_row(1704067200000 + 3 * M15_MS)]
    with pytest.raises(MarketDataInvalid, match="gap of 2 missing"):
        validate_sequence([_candle(r) for r in rows], interval_ms=M15_MS)
