from datetime import UTC, datetime

from app.market_data.parsing import parse_kline_row
from app.market_data.validation import filter_closed

from .conftest import M15_MS, kline_row


def _candles(start_ms, count, fetched_at):
    rows = [kline_row(start_ms + i * M15_MS) for i in range(count)]
    return [
        parse_kline_row(r, symbol="BTCUSDT", timeframe="M15", fetched_at=fetched_at)
        for r in rows
    ]


def test_historical_closed_candles_are_retained():
    fetched_at = datetime(2024, 1, 1, 5, 0, tzinfo=UTC)
    candles = _candles(1704067200000, 4, fetched_at)
    kept = filter_closed(candles, fetched_at)
    assert len(kept) == 4
    assert all(c.is_closed for c in kept)


def test_currently_forming_candle_is_removed():
    # 4 candles starting 2024-01-01T00:00Z, 15m each. Reference time sits inside
    # the 4th candle (closes 00:59:59.999) -> only the first 3 are closed.
    fetched_at = datetime(2024, 1, 1, 0, 46, tzinfo=UTC)
    candles = _candles(1704067200000, 4, fetched_at)
    kept = filter_closed(candles, fetched_at)
    assert [c.open_time.minute for c in kept] == [0, 15, 30]


def test_boundary_close_time_is_deterministic():
    # candle closes at 00:14:59.999Z; reference exactly at 00:15:00Z -> closed.
    fetched_at = datetime(2024, 1, 1, 0, 15, 0, tzinfo=UTC)
    candles = _candles(1704067200000, 2, fetched_at)
    kept = filter_closed(candles, fetched_at)
    assert len(kept) == 1
    assert kept[0].open_time == datetime(2024, 1, 1, 0, 0, tzinfo=UTC)
