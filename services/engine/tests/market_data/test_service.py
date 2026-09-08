from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.market_data.errors import (
    InvalidDateRange,
    MarketDataInvalid,
    UnsupportedSymbol,
    UnsupportedTimeframe,
)
from app.market_data.service import MarketDataService

from .conftest import M15_MS, kline_row, kline_series

START = 1704067200000  # 2024-01-01T00:00:00Z
REF = datetime(2024, 1, 2, tzinfo=UTC)


class FakeProvider:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def fetch_klines(self, **kwargs):
        self.calls.append(kwargs)
        return self.rows


def _svc(rows):
    return MarketDataService(FakeProvider(rows))


def _get(svc, *, start=None, end=None, symbol="BTCUSDT", timeframe="M15", ref=REF):
    return svc.get_candles(
        symbol=symbol,
        timeframe=timeframe,
        start=start or datetime(2024, 1, 1, tzinfo=UTC),
        end=end or datetime(2024, 1, 1, 2, tzinfo=UTC),
        reference_time=ref,
    )


def test_happy_path_returns_normalized_closed_candles():
    svc = _svc(kline_series(START, 4))
    out = _get(svc, end=datetime(2024, 1, 1, 1, tzinfo=UTC))
    assert len(out) == 4
    assert [c.open_time for c in out] == [
        datetime(2024, 1, 1, 0, m, tzinfo=UTC) for m in (0, 15, 30, 45)
    ]
    assert all(c.provider == "BINANCE" and c.market == "CRYPTO" for c in out)
    assert all(isinstance(c.close, Decimal) for c in out)
    assert all(c.is_closed for c in out)


def test_provider_called_with_exclusive_end_and_interval():
    svc_provider = FakeProvider(kline_series(START, 1))
    svc = MarketDataService(svc_provider)
    svc.get_candles(
        symbol="ethusdt",
        timeframe="H1",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 1, 1, 1, tzinfo=UTC),
        reference_time=REF,
    )
    call = svc_provider.calls[0]
    assert call["symbol"] == "ETHUSDT"
    assert call["interval"] == "1h"
    assert call["interval_ms"] == 3_600_000
    assert call["start_ms"] == START
    assert call["end_ms"] == START + 3_600_000


def test_unsupported_symbol_rejected():
    with pytest.raises(UnsupportedSymbol):
        _get(_svc([]), symbol="XRPUSDT")


def test_unsupported_timeframe_rejected():
    with pytest.raises(UnsupportedTimeframe):
        _get(_svc([]), timeframe="M5")


def test_naive_datetime_rejected():
    with pytest.raises(InvalidDateRange, match="timezone-aware"):
        _svc([]).get_candles(
            symbol="BTCUSDT",
            timeframe="M15",
            start=datetime(2024, 1, 1),  # noqa: DTZ001 - intentionally naive
            end=datetime(2024, 1, 1, 1, tzinfo=UTC),
            reference_time=REF,
        )


def test_start_not_before_end_rejected():
    with pytest.raises(InvalidDateRange, match="strictly before"):
        _get(
            _svc([]),
            start=datetime(2024, 1, 1, 2, tzinfo=UTC),
            end=datetime(2024, 1, 1, 1, tzinfo=UTC),
        )


def test_range_too_large_rejected_not_truncated():
    huge_end = datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=800)
    with pytest.raises(InvalidDateRange, match="narrow the range"):
        _get(_svc([]), end=huge_end)


def test_gap_in_provider_data_is_an_error():
    rows = [kline_row(START), kline_row(START + 3 * M15_MS)]
    with pytest.raises(MarketDataInvalid, match="gap"):
        _get(_svc(rows))


def test_broken_ohlc_from_provider_is_rejected():
    rows = kline_series(START, 2)
    rows[1][2] = "1.00"  # high far below open/close
    with pytest.raises(MarketDataInvalid):
        _get(_svc(rows))


def test_forming_candle_excluded_by_reference_time():
    rows = kline_series(START, 4)  # opens 00:00, 00:15, 00:30, 00:45
    # ref 00:46 -> the 00:45 candle (closes 00:59:59.999) is still forming.
    out = _get(_svc(rows), ref=datetime(2024, 1, 1, 0, 46, tzinfo=UTC))
    assert [c.open_time.minute for c in out] == [0, 15, 30]
