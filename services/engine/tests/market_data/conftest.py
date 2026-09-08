"""Shared helpers for market-data tests.

All tests are deterministic: fixed reference times, synthetic kline rows, and an
``httpx.MockTransport`` in place of the network. Nothing here touches Binance.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import httpx

M15_MS = 900_000
H1_MS = 3_600_000
H4_MS = 14_400_000

# A fixed "now" well after every synthetic candle used in the suite.
REFERENCE_TIME = datetime(2024, 1, 2, 0, 0, 0, tzinfo=UTC)


def dt(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


def to_ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


def kline_row(
    open_ms: int,
    *,
    interval_ms: int = M15_MS,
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


def kline_series(start_ms: int, count: int, *, interval_ms: int = M15_MS) -> list[list]:
    return [
        kline_row(start_ms + i * interval_ms, interval_ms=interval_ms)
        for i in range(count)
    ]


def make_client(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    base_url: str = "http://mock.binance",
) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), base_url=base_url)


def static_handler(rows: list[list], status_code: int = 200):
    """Handler that always returns the same rows regardless of query params."""

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=rows)

    return _handler
