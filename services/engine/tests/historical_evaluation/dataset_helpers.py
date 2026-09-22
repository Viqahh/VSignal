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


def frozen_entries(overrides=None):
    """`(key, pass-1 scan, pass-2 candles)` for all 28 series over the real
    frozen production window.

    Deliberately sparse: one candle per series at the window start, with
    every remaining bar accounted for as a recorded trailing gap. That is a
    structurally valid production dataset a test can actually stream twice,
    which is what lets D139's production manifest be built from a genuine
    hasher run rather than from a hard-coded digest.
    """
    from app.historical_evaluation.dataset import (
        CANONICAL_SERIES_KEYS,
        FROZEN_WINDOW_END,
        FROZEN_WINDOW_START,
        scan_series,
    )

    overrides = overrides or {}
    out = []
    for key in CANONICAL_SERIES_KEYS:
        candles = overrides.get(
            key, [candle(timeframe=key.timeframe, index=0, symbol=key.symbol)]
        )
        scan = scan_series(
            candles,
            symbol=key.symbol,
            timeframe=key.timeframe,
            window_start=FROZEN_WINDOW_START,
            window_end=FROZEN_WINDOW_END,
        )
        out.append((key, scan, candles))
    return out


def run_production_hasher(entries=None, *, finalize: bool = True):
    """Drive a real two-pass run over the frozen window and return the hasher."""
    from app.historical_evaluation.dataset import (
        DATASET_PROVIDER_IDENTITY,
        FROZEN_WINDOW_END,
        FROZEN_WINDOW_START,
        HistoricalDatasetHasher,
    )

    entries = frozen_entries() if entries is None else entries
    hasher = HistoricalDatasetHasher(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=FROZEN_WINDOW_START,
        window_end=FROZEN_WINDOW_END,
        series_scans=[scan for _, scan, _ in entries],
    )
    for _, scan, candles in entries:
        hasher.begin_series(scan)
        for c in candles:
            hasher.add_candle(c)
        hasher.end_series()
    if finalize:
        hasher.finalize()
    return hasher


def production_manifest(entries=None):
    """A genuine production manifest, from a genuine successful pass-2 run."""
    return run_production_hasher(entries).finalize_manifest()
