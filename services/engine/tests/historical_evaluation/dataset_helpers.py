"""Synthetic, offline dataset-core helpers. No provider, no network, no
wall clock, no filesystem."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal

from app.historical_evaluation.dataset import FROZEN_WINDOW_START
from app.market_data.models import Candle
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

EPSILON = timedelta(milliseconds=1)

# A small window that is an exact multiple of every accepted interval
# (one day covers M1..D1 exactly).
TEST_WINDOW_START = FROZEN_WINDOW_START
TEST_WINDOW_END = FROZEN_WINDOW_START + timedelta(days=1)


def interval(timeframe: str) -> timedelta:
    return timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe])


def candle(
    *,
    timeframe: str = "H1",
    index: int = 0,
    symbol: str = "BTCUSDT",
    open: str = "100",
    high: str = "110",
    low: str = "90",
    close: str = "105",
    volume: str = "1",
    quote_volume: str = "1",
    trade_count: int = 1,
    is_closed: bool = True,
    window_start=TEST_WINDOW_START,
) -> Candle:
    step = interval(timeframe)
    open_time = window_start + index * step
    close_time = open_time + step - EPSILON
    return Candle(
        provider="BINANCE",
        market="CRYPTO",
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=close_time,
        open=Decimal(open),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        volume=Decimal(volume),
        quote_volume=Decimal(quote_volume),
        trade_count=trade_count,
        is_closed=is_closed,
        fetched_at=close_time,
    )


def series(indices, *, timeframe: str = "H1", symbol: str = "BTCUSDT") -> list[Candle]:
    return [candle(timeframe=timeframe, index=i, symbol=symbol) for i in indices]


def full_day(timeframe: str, symbol: str = "BTCUSDT") -> list[Candle]:
    """A complete, gap-free series covering the one-day test window."""
    bars = int((TEST_WINDOW_END - TEST_WINDOW_START) / interval(timeframe))
    return series(range(bars), timeframe=timeframe, symbol=symbol)


#: A syntactically valid canonical hash for manifest-shape tests that are
#: not about hashing. Real manifests carry a hash produced by
#: `HistoricalDatasetHasher`.
SYNTHETIC_HASH = "0" * 64


class SinglePassStream:
    """An iterable that can be consumed exactly once and supports neither
    `len()` nor indexing -- proving the scanner is genuinely streaming."""

    def __init__(self, items) -> None:
        self._iter = iter(items)
        self._consumed = False

    def __iter__(self) -> Iterator[Candle]:
        if self._consumed:
            raise AssertionError("stream re-iterated: the scanner is not single-pass")
        self._consumed = True
        return self._iter
