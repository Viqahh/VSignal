"""A10B2B1 -- deterministic Binance page orchestration for the A10 dataset.

Acquisition is a thin, restartable driver over the **accepted** market-data
layer: it decides *which* bounded ranges to ask for and *when* to commit,
and delegates fetching, parsing and validation unchanged. It never invents
a candle, never fills a gap, and never sorts a whole series.

The public production entry point takes no universe, window or provider
parameter. Those are frozen protocol constants, so they are not arguments a
caller could weaken into acquiring something that is not the accepted
dataset.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from app.market_data.binance import BinanceSpotProvider
from app.market_data.errors import MarketDataUnavailable, ProviderRateLimited
from app.market_data.models import Candle
from app.market_data.parsing import parse_kline_row
from app.market_data.validation import validate_candle
from app.trading_modes.domain import binance_interval_v2, interval_ms_v2

from .dataset import (
    CANONICAL_SERIES_KEYS,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
    DatasetSeriesKey,
)
from .errors import HistoricalAcquisitionError
from .persistence import (
    COMPLETE,
    IN_PROGRESS,
    SeriesState,
    append_page,
    complete_series,
    init_snapshot,
    prepare_resume,
    read_series_state,
    resolve_completion_crash,
    series_paths,
    validate_complete_storage_state,
    write_series_state,
)

__all__ = ["PAGE_CANDLES", "MAX_ATTEMPTS", "RETRY_DELAYS", "acquire_production_dataset"]

#: One orchestration call spans at most one Binance page worth of expected
#: intervals, so a three-year M1 series is ~1.6k bounded requests rather
#: than one impossible one.
PAGE_CANDLES = BinanceSpotProvider.MAX_PAGE_SIZE

MAX_ATTEMPTS = 4
#: Delays before attempts 2, 3 and 4. Bounded on purpose: acquisition fails
#: loudly rather than retrying a broken provider forever.
RETRY_DELAYS = (1.0, 2.0, 4.0)

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class KlineProvider(Protocol):
    """The slice of the accepted provider acquisition depends on."""

    def fetch_klines(
        self, *, symbol: str, interval: str, start_ms: int, end_ms: int, interval_ms: int
    ) -> list[list]: ...


def _to_ms(value: datetime) -> int:
    return int((value - _EPOCH).total_seconds() * 1000)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _fetch_page(
    provider: KlineProvider,
    *,
    symbol: str,
    interval: str,
    start_ms: int,
    end_ms: int,
    interval_ms: int,
    sleeper: Callable[[float], None],
) -> list[list]:
    """Fetch one bounded page, retrying only transient provider faults.

    `MarketDataInvalid`, dataset validation failures and programming errors
    are not transient: retrying them would just re-request data that is
    wrong, so they propagate immediately.
    """
    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return provider.fetch_klines(
                symbol=symbol,
                interval=interval,
                start_ms=start_ms,
                end_ms=end_ms,
                interval_ms=interval_ms,
            )
        except (ProviderRateLimited, MarketDataUnavailable) as exc:
            last_error = exc
            if attempt == MAX_ATTEMPTS:
                break
            sleeper(RETRY_DELAYS[attempt - 1])
    raise HistoricalAcquisitionError(
        f"{symbol}/{interval}: provider still failing after {MAX_ATTEMPTS} attempts "
        f"for [{start_ms}, {end_ms})"
    ) from last_error


def _page_candles(
    rows: list[list],
    *,
    key: DatasetSeriesKey,
    fetched_at: datetime,
    window_start: datetime,
    window_end: datetime,
    previous_open_time: datetime | None,
) -> list[Candle]:
    """Parse and order one bounded page, keeping only dataset-eligible candles.

    Provider response order is not authority, so the page is sorted -- a
    bounded sort of at most `PAGE_CANDLES` rows, never a series. Rows
    outside the frozen window, rows whose close crosses the window end, and
    unclosed rows are dropped before persistence rather than clipped, and a
    duplicate or backwards open time is an error, not something to repair.
    """
    parsed = [
        parse_kline_row(row, symbol=key.symbol, timeframe=key.timeframe, fetched_at=fetched_at)
        for row in rows
    ]
    parsed.sort(key=lambda candle: candle.open_time)

    kept: list[Candle] = []
    previous = previous_open_time
    for candle in parsed:
        if previous is not None and candle.open_time <= previous:
            raise HistoricalAcquisitionError(
                f"{key.symbol}/{key.timeframe}: provider returned a non-advancing open time "
                f"{candle.open_time.isoformat()} at or before {previous.isoformat()}"
            )
        previous = candle.open_time
        if not (window_start <= candle.open_time < window_end):
            continue
        if candle.close_time >= window_end:
            continue
        if not candle.is_closed:
            continue
        # D146 P1-2: the accepted market-data validator, unmodified, before
        # this candle can be part of a durably committed page. Deliberately
        # per-candle: the whole-page `validate_sequence` would reject the
        # legitimate historical gaps that A10B2A's scanner owns and records
        # as evidence.
        validate_candle(candle)
        kept.append(candle)
    return kept


def _acquire_series(
    provider: KlineProvider,
    root: Path,
    key: DatasetSeriesKey,
    *,
    window_start: datetime,
    window_end: datetime,
    clock: Callable[[], datetime],
    sleeper: Callable[[float], None],
) -> None:
    """Acquire one series into `root`, resuming from any existing checkpoint.

    Internal on purpose: it accepts an injected range so focused offline
    tests can drive a few hours instead of three years. The production
    entry point below never exposes that.
    """
    paths = series_paths(root, key)
    interval = binance_interval_v2(key.timeframe)
    interval_ms = interval_ms_v2(key.timeframe)
    end_ms = _to_ms(window_end)

    state = read_series_state(paths, key)
    if state is None:
        state = SeriesState(
            symbol=key.symbol,
            timeframe=key.timeframe,
            status=IN_PROGRESS,
            next_request_start_ms=_to_ms(window_start),
            committed_byte_offset=0,
            committed_candle_count=0,
            last_open_time=None,
        )
        write_series_state(paths, state)
    elif state.status == COMPLETE:
        # Already finished on an earlier run. It is reused only once it
        # proves it actually reached the end of the window and that the
        # file on disk is the one the checkpoint describes; a broken
        # COMPLETE series fails loudly rather than being refetched,
        # repaired, or mistaken for a market gap.
        validate_complete_storage_state(paths, state, window_end=window_end)
        return
    elif state.next_request_start_ms == end_ms:
        # Crashed between the final rename and the COMPLETE checkpoint.
        if resolve_completion_crash(paths, state, window_end=window_end) is not None:
            return
    elif state.next_request_start_ms > end_ms:
        raise HistoricalAcquisitionError(
            f"{key.symbol}/{key.timeframe}: checkpoint cursor "
            f"{state.next_request_start_ms} is past the window end {end_ms}"
        )

    prepare_resume(paths, state)

    previous_open_time = (
        datetime.strptime(state.last_open_time, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
        if state.last_open_time
        else None
    )

    cursor = state.next_request_start_ms
    while cursor < end_ms:
        request_end = min(cursor + PAGE_CANDLES * interval_ms, end_ms)
        fetched_at = clock()
        rows = _fetch_page(
            provider,
            symbol=key.symbol,
            interval=interval,
            start_ms=cursor,
            end_ms=request_end,
            interval_ms=interval_ms,
            sleeper=sleeper,
        )
        candles = _page_candles(
            rows,
            key=key,
            fetched_at=fetched_at,
            window_start=window_start,
            window_end=window_end,
            previous_open_time=previous_open_time,
        )

        if rows:
            # Advance past the last candle the provider actually returned.
            last_open_ms = max(int(row[0]) for row in rows)
            next_cursor = last_open_ms + interval_ms
        else:
            # An empty range is evidence of a gap, not the end of history:
            # skipping to request_end lets acquisition cross a long
            # exchange outage instead of stopping permanently before it.
            next_cursor = request_end
        if next_cursor <= cursor:
            raise HistoricalAcquisitionError(
                f"{key.symbol}/{key.timeframe}: cursor did not advance past {cursor}"
            )
        next_cursor = min(next_cursor, end_ms)

        state = append_page(paths, candles, state, next_request_start_ms=next_cursor)
        if candles:
            previous_open_time = candles[-1].open_time
        cursor = next_cursor

    complete_series(paths, state)


def acquire_production_dataset(
    provider: BinanceSpotProvider,
    root: Path,
    *,
    clock: Callable[[], datetime] = _utc_now,
    sleeper: Callable[[float], None] = time.sleep,
) -> None:
    """Acquire the accepted A10 historical dataset into `root`.

    The frozen universe, window and provider identity are **not**
    parameters: this function acquires the accepted dataset or nothing.
    Series are traversed in the existing canonical order and each is
    restartable at its last durable page commit, so re-running after an
    interruption resumes rather than refetching.
    """
    init_snapshot(root)
    for key in CANONICAL_SERIES_KEYS:
        _acquire_series(
            provider,
            root,
            key,
            window_start=FROZEN_WINDOW_START,
            window_end=FROZEN_WINDOW_END,
            clock=clock,
            sleeper=sleeper,
        )
