"""Deterministic synthetic v2 candles + fake provider for trading_modes tests.

No network, no JSON blobs — mirrors ``tests/features/conftest.py`` and
``tests/market_data/conftest.py``'s patterns, parameterized over the
expanded v2 timeframe domain.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.models import Candle
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

START = datetime(2024, 1, 1, tzinfo=UTC)


def make_candles_v2(
    closes: Sequence[float],
    *,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    highs: Sequence[float] | None = None,
    lows: Sequence[float] | None = None,
    opens: Sequence[float] | None = None,
    volumes: Sequence[float] | None = None,
    start: datetime = START,
) -> list[Candle]:
    secs = TIMEFRAME_SECONDS_V2[timeframe]
    interval = timedelta(seconds=secs)
    candles: list[Candle] = []
    prev_close = closes[0]
    for i, close in enumerate(closes):
        o = opens[i] if opens is not None else prev_close
        hi = highs[i] if highs is not None else max(o, close) * 1.005
        lo = lows[i] if lows is not None else min(o, close) * 0.995
        vol = volumes[i] if volumes is not None else 1000.0 + i
        open_time = start + interval * i
        candles.append(
            Candle(
                symbol=symbol,
                timeframe=timeframe,
                open_time=open_time,
                close_time=open_time + interval - timedelta(milliseconds=1),
                open=Decimal(str(o)),
                high=Decimal(str(hi)),
                low=Decimal(str(lo)),
                close=Decimal(str(close)),
                volume=Decimal(str(vol)),
                quote_volume=Decimal(str(vol)),
                trade_count=1,
                is_closed=True,
                fetched_at=start + timedelta(days=3650),
            )
        )
        prev_close = close
    return candles


def wavy_closes(n: int) -> list[float]:
    """A deterministic, always-positive, non-trivial close series."""
    return [100.0 + 10.0 * math.sin(i / 5.0) + i * 0.05 for i in range(n)]


class FakeProvider:
    """Records every ``fetch_klines`` call; returns fixed rows."""

    def __init__(self, rows: list[list]) -> None:
        self.rows = rows
        self.calls: list[dict] = []

    def fetch_klines(self, **kwargs) -> list[list]:
        self.calls.append(kwargs)
        return self.rows


def kline_row(
    open_ms: int,
    *,
    interval_ms: int,
    open: str = "100.00",
    high: str = "110.00",
    low: str = "90.00",
    close: str = "105.00",
    volume: str = "12.5",
    quote_volume: str = "1312.5",
    trades: int = 42,
    close_ms: int | None = None,
) -> list:
    """Build one Binance Spot kline row in the real 12-field shape."""
    close_time = open_ms + interval_ms - 1 if close_ms is None else close_ms
    return [
        open_ms,
        open,
        high,
        low,
        close,
        volume,
        close_time,
        quote_volume,
        trades,
        "0",  # taker buy base
        "0",  # taker buy quote
        "0",  # ignore
    ]


def kline_series(start_ms: int, count: int, *, interval_ms: int) -> list[list]:
    return [
        kline_row(start_ms + i * interval_ms, interval_ms=interval_ms) for i in range(count)
    ]
