"""Shared helpers for A3B1 analysis-endpoint tests.

Two levels, mirroring `tests/market_data/test_api.py`'s own pattern:

- `StubMarketDataService` records the exact kwargs `AnalysisHttpService`
  passes to `get_candles()` and returns a pre-built `Candle` list — for
  testing `AnalysisHttpService`'s own acquisition-window/clock logic in
  isolation.
- `WavyKlineProvider` is a fake Binance provider (`.fetch_klines(...)`)
  returning real raw kline rows spanning the exact requested range, so a
  real `MarketDataService` + the real `app.analysis` pipeline can be
  exercised end-to-end through the actual HTTP route — proving real
  composition, not a hand-built shortcut.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS

REFERENCE_TIME = datetime(2024, 6, 1, tzinfo=UTC)


class StubMarketDataService:
    def __init__(self, *, result: list[Candle] | None = None, error: Exception | None = None):
        self.result = result if result is not None else []
        self.error = error
        self.calls: list[dict] = []

    def get_candles(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


def make_candles(
    closes: Sequence[float],
    *,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    start: datetime = REFERENCE_TIME - timedelta(hours=200),
    fetched_at: datetime = REFERENCE_TIME,
) -> list[Candle]:
    secs = TIMEFRAME_SECONDS.get(timeframe, 3600)
    interval = timedelta(seconds=secs)
    candles: list[Candle] = []
    prev_close = closes[0]
    for i, close in enumerate(closes):
        o = prev_close
        hi = max(o, close) * 1.005
        lo = min(o, close) * 0.995
        vol = 1000.0 + i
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
                fetched_at=fetched_at,
            )
        )
        prev_close = close
    return candles


def wavy_closes(n: int) -> list[float]:
    return [100.0 + 10.0 * math.sin(i / 5.0) + i * 0.05 for i in range(n)]


def kline_row(
    open_ms: int,
    *,
    interval_ms: int,
    open: str,
    high: str,
    low: str,
    close: str,
    volume: str = "1000.0",
    quote_volume: str = "1000.0",
    trades: int = 1,
) -> list:
    """One Binance Spot kline row in the real 12-field shape."""
    close_ms = open_ms + interval_ms - 1
    return [
        open_ms,
        open,
        high,
        low,
        close,
        volume,
        close_ms,
        quote_volume,
        trades,
        "0",
        "0",
        "0",
    ]


class WavyKlineProvider:
    """A fake Binance provider returning deterministic, real-shaped
    kline rows covering exactly the `[start_ms, end_ms)` window it is
    asked for, at the requested `interval_ms` — including, when
    `extra_forming_bar=True`, one additional row starting exactly at
    `end_ms` to simulate a currently-forming (not yet closed) candle
    that a live exchange could still include in that range."""

    def __init__(self, *, extra_forming_bar: bool = False) -> None:
        self.calls: list[dict] = []
        self.extra_forming_bar = extra_forming_bar

    def fetch_klines(
        self, *, symbol: str, interval: str, start_ms: int, end_ms: int, interval_ms: int
    ) -> list[list]:
        self.calls.append(
            dict(symbol=symbol, interval=interval, start_ms=start_ms, end_ms=end_ms)
        )
        rows = []
        i = 0
        open_ms = start_ms
        stop_ms = end_ms + interval_ms if self.extra_forming_bar else end_ms
        prev_close = 100.0
        while open_ms < stop_ms:
            close = 100.0 + 10.0 * math.sin(i / 5.0) + i * 0.05
            o = prev_close
            hi = max(o, close) * 1.005
            lo = min(o, close) * 0.995
            vol = 1000.0 + i
            rows.append(
                kline_row(
                    open_ms,
                    interval_ms=interval_ms,
                    open=f"{o:.8f}",
                    high=f"{hi:.8f}",
                    low=f"{lo:.8f}",
                    close=f"{close:.8f}",
                    volume=f"{vol:.8f}",
                    quote_volume=f"{vol:.8f}",
                )
            )
            prev_close = close
            open_ms += interval_ms
            i += 1
        return rows
