"""Offline acquisition/persistence test helpers. No provider, no network,
no wall clock -- every input is injected and deterministic."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.market_data.errors import MarketDataUnavailable, ProviderRateLimited
from app.trading_modes.domain import interval_ms_v2

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
FIXED_FETCHED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def to_ms(value: datetime) -> int:
    return int((value - EPOCH).total_seconds() * 1000)


def kline_row(open_ms: int, interval_ms: int, *, close: str = "100.00000000") -> list:
    """One Binance-shaped row, using the accepted inclusive close-time
    convention (`close_time = open_time + interval - 1ms`)."""
    return [
        open_ms,
        "100.00000000",
        "110.00000000",
        "90.00000000",
        close,
        "1.00000000",
        open_ms + interval_ms - 1,
        "1.00000000",
        7,
    ]


class FakeProvider:
    """A deterministic provider driven by a fixed set of open times.

    It honours the accepted half-open `[start_ms, end_ms)` contract and
    records every request, so a test can assert exactly which bounded
    ranges acquisition asked for.
    """

    MAX_PAGE_SIZE = 1000

    def __init__(self, open_times_ms, *, timeframe: str = "H1", failures=None):
        self._open_times = sorted(open_times_ms)
        self._interval_ms = interval_ms_v2(timeframe)
        # Queue of exceptions to raise before succeeding, per call.
        self._failures = list(failures or [])
        self.requests: list[tuple[int, int]] = []
        self.call_count = 0

    def fetch_klines(self, *, symbol, interval, start_ms, end_ms, interval_ms):
        self.call_count += 1
        if self._failures:
            raise self._failures.pop(0)
        self.requests.append((start_ms, end_ms))
        return [
            kline_row(open_ms, self._interval_ms)
            for open_ms in self._open_times
            if start_ms <= open_ms < end_ms
        ]


class UnorderedProvider(FakeProvider):
    """Returns its page newest-first, to prove response order is not
    dataset authority."""

    def fetch_klines(self, **kwargs):
        return list(reversed(super().fetch_klines(**kwargs)))


def fixed_clock(value: datetime = FIXED_FETCHED_AT):
    return lambda: value


class RecordingSleeper:
    def __init__(self) -> None:
        self.delays: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


def rate_limited(n: int = 1) -> list[Exception]:
    return [ProviderRateLimited("slow down") for _ in range(n)]


def unavailable(n: int = 1) -> list[Exception]:
    return [MarketDataUnavailable("upstream down") for _ in range(n)]


def hours(n: int) -> timedelta:
    return timedelta(hours=n)
