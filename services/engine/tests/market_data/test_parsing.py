import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from app.market_data.errors import MarketDataInvalid
from app.market_data.models import MARKET, PROVIDER
from app.market_data.parsing import parse_kline_row

from .conftest import REFERENCE_TIME, kline_row

FIXTURE = Path(__file__).parent / "fixtures" / "binance_klines_15m.json"


def _parse(row, fetched_at=REFERENCE_TIME):
    return parse_kline_row(row, symbol="BTCUSDT", timeframe="M15", fetched_at=fetched_at)


def test_parses_real_shape_fixture_rows():
    rows = json.loads(FIXTURE.read_text())
    candles = [_parse(row) for row in rows]
    assert len(candles) == 3
    first = candles[0]
    assert first.provider == PROVIDER == "BINANCE"
    assert first.market == MARKET == "CRYPTO"
    assert first.symbol == "BTCUSDT"
    assert first.timeframe == "M15"


def test_normalized_values_use_decimal_and_utc():
    candle = _parse(kline_row(1704067200000, open="42000.00000000", volume="125.4321"))
    assert isinstance(candle.open, Decimal)
    assert candle.open == Decimal("42000.00000000")
    assert candle.volume == Decimal("125.4321")
    assert candle.trade_count == 42
    assert candle.open_time == datetime(2024, 1, 1, 0, 0, tzinfo=UTC)
    assert candle.open_time.tzinfo is not None
    assert candle.close_time.tzinfo is not None
    assert candle.close_time > candle.open_time


def test_decimal_precision_is_not_lost_to_float():
    candle = _parse(kline_row(1704067200000, close="0.12345678901234567890"))
    assert candle.close == Decimal("0.12345678901234567890")


def test_is_closed_flag_follows_reference_time():
    row = kline_row(1704067200000)  # close_time 1704068099999 -> 2024-01-01T00:14:59.999Z
    closed = _parse(row, fetched_at=datetime(2024, 1, 1, 1, 0, tzinfo=UTC))
    forming = _parse(row, fetched_at=datetime(2024, 1, 1, 0, 5, tzinfo=UTC))
    assert closed.is_closed is True
    assert forming.is_closed is False


def test_row_with_too_few_fields_rejected():
    with pytest.raises(MarketDataInvalid, match="fields"):
        _parse([1704067200000, "1", "2", "3"])


def test_non_array_row_rejected():
    with pytest.raises(MarketDataInvalid, match="not an array"):
        _parse({"open": 1})


def test_invalid_decimal_rejected():
    row = kline_row(1704067200000)
    row[1] = "not-a-number"
    with pytest.raises(MarketDataInvalid, match="open is not a valid decimal"):
        _parse(row)


@pytest.mark.parametrize("value", ["NaN", "nan", "Infinity", "-Infinity", "inf", "-inf"])
def test_non_finite_decimal_rejected(value):
    row = kline_row(1704067200000)
    row[1] = value
    with pytest.raises(MarketDataInvalid, match="open is not a finite decimal"):
        _parse(row)


@pytest.mark.parametrize("value", [10**20, -(10**20), 253402300800001, -62135596800001])
def test_out_of_range_timestamp_rejected(value):
    row = kline_row(1704067200000)
    row[0] = value
    with pytest.raises(MarketDataInvalid, match="timestamp is out of range"):
        _parse(row)


def test_invalid_timestamp_rejected():
    row = kline_row(1704067200000)
    row[0] = "2024-01-01"
    with pytest.raises(MarketDataInvalid, match="timestamp is not an integer"):
        _parse(row)


def test_float_timestamp_rejected():
    row = kline_row(1704067200000)
    row[0] = 1704067200000.5
    with pytest.raises(MarketDataInvalid):
        _parse(row)


def test_boolean_values_rejected():
    row = kline_row(1704067200000)
    row[5] = True
    with pytest.raises(MarketDataInvalid):
        _parse(row)


def test_trade_count_must_be_integer():
    row = kline_row(1704067200000)
    row[8] = "42"
    with pytest.raises(MarketDataInvalid, match="trade_count is not an integer"):
        _parse(row)
