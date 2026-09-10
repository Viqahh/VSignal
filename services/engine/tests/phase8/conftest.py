"""Deterministic synthetic candles + a fake Binance provider for Phase 8 tests.

No live HTTP. The fake provider returns pre-generated rows in the exact Binance
kline shape so the real ``MarketDataService`` normalization path is exercised.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS

REF = datetime(2026, 1, 1, tzinfo=UTC)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def synth_kline_rows(
    *,
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    drift: float = 0.05,
    amp: float = 6.0,
    base: float = 100.0,
) -> list[list]:
    """Binance-shaped rows at exact cadence for ``[start, end)`` (open time)."""
    step = TIMEFRAME_SECONDS[timeframe]
    rows: list[list] = []
    t = start
    i = 0
    while t < end:
        px = base + drift * i + amp * math.sin(i / 9.0)
        o = px
        c = px + drift
        hi = max(o, c) + 0.8
        lo = min(o, c) - 0.8
        open_ms = _ms(t)
        close_ms = open_ms + step * 1000 - 1
        rows.append(
            [
                open_ms,
                f"{o:.8f}",
                f"{hi:.8f}",
                f"{lo:.8f}",
                f"{c:.8f}",
                f"{1000 + (i % 7) * 3:.8f}",
                close_ms,
                f"{(1000 + i) * px:.8f}",
                10 + (i % 5),
                "0",
                "0",
                "0",
            ]
        )
        t = t + timedelta(seconds=step)
        i += 1
    return rows


class FakeProvider:
    """Implements the ``fetch_klines`` shape ``MarketDataService`` needs."""

    def __init__(self, rows_by_key: dict[tuple[str, str], list[list]]) -> None:
        self._rows = rows_by_key
        self.calls = 0

    def _interval_to_tf(self, interval: str) -> str:
        return {"15m": "M15", "1h": "H1", "4h": "H4"}[interval]

    def fetch_klines(
        self, *, symbol: str, interval: str, start_ms: int, end_ms: int, interval_ms: int
    ) -> list[list]:
        self.calls += 1
        tf = self._interval_to_tf(interval)
        rows = self._rows.get((symbol, tf), [])
        return [r for r in rows if start_ms <= r[0] < end_ms]

    def __enter__(self) -> FakeProvider:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def close(self) -> None:  # pragma: no cover - parity with real provider
        return None


def make_candles(
    n: int,
    *,
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    start: datetime = datetime(2022, 1, 1, tzinfo=UTC),
    drift: float = 0.08,
    amp: float = 5.0,  # accepted for call-site compatibility; unused
) -> list[Candle]:
    """A gentle deterministic uptrend that flows through Phase 3 -> 4 -> 5 to
    accepted BUY signals — the exact shape the accepted Phase 7 tests use
    (``drift`` = per-bar slope, fixed intrabar wick, oscillating volume)."""
    slope = drift
    intrabar_range = 1.6
    step = timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
    out: list[Candle] = []
    price = 100.0
    for i in range(n):
        o = price
        price = price + slope
        c = price
        hi = max(o, c) + intrabar_range / 2
        lo = min(o, c) - intrabar_range / 2
        vol = 1000.0 + 50.0 * math.sin(i / 3.0) + (i % 7) * 20.0
        ot = start + step * i
        out.append(
            Candle(
                symbol=symbol,
                timeframe=timeframe,
                open_time=ot,
                close_time=ot + step - timedelta(milliseconds=1),
                open=Decimal(str(o)),
                high=Decimal(str(hi)),
                low=Decimal(str(lo)),
                close=Decimal(str(c)),
                volume=Decimal(str(vol)),
                quote_volume=Decimal(str(vol)),
                trade_count=10,
                is_closed=True,
                fetched_at=REF,
            )
        )
    return out
