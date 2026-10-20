"""Tiny sealed crypto fixtures for the A10B5 crypto replay tests.

Reuses the accepted persistence writers and the existing candle builder, so
a fixture series is written exactly the way the production dataset is.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from app.historical_evaluation.dataset import DatasetSeriesKey
from app.historical_evaluation.persistence import (
    SeriesState,
    append_page,
    complete_series,
    init_snapshot,
    series_paths,
    write_series_state,
)
from app.market_data.models import Candle

from .dataset_helpers import candle, interval

#: The frozen window's start, which the accepted candle builder defaults to.
START = datetime.fromisoformat("2022-01-01T00:00:00+00:00")


def drifting(
    count: int,
    *,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    first_index: int = 0,
    base: int = 100,
) -> list[Candle]:
    """A gently trending series, so features and strategies stay valid.

    Volume varies deliberately: ``volume_zscore20`` is a readiness field and
    is undefined when volume never moves, which would make every row
    not-ready and nothing would be replayable.
    """
    out: list[Candle] = []
    for offset in range(count):
        level = base + offset
        out.append(
            candle(
                timeframe=timeframe,
                symbol=symbol,
                index=first_index + offset,
                open=str(level),
                high=str(level + 2),
                low=str(level - 2),
                close=str(level + 1),
                volume=str(10 + offset % 7),
                quote_volume=str((10 + offset % 7) * level),
            )
        )
    return out


def volatile(
    count: int,
    *,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    first_index: int = 0,
    base: int = 1000,
    span: int = 10,
    drift: float = 0.5,
) -> list[Candle]:
    """A trending series with wide bars, so `risk-v0.3` accepts the geometry.

    A narrow monotonic ramp is rejected as ``STOP_TOO_WIDE``: the 20-bar
    structure low sits far below price relative to ATR. Wide intrabar range
    with a slow drift keeps the structure stop inside the accepted multiple,
    which is what makes eligible candidates -- and therefore Stage C and the
    TP1/TP2/TP3 populations -- reachable from a fixture at all.
    """
    out: list[Candle] = []
    for offset in range(count):
        level = base + drift * (first_index + offset)
        out.append(
            candle(
                timeframe=timeframe,
                symbol=symbol,
                index=first_index + offset,
                open=f"{level:.2f}",
                high=f"{level + span:.2f}",
                low=f"{level - span:.2f}",
                close=f"{level + drift:.2f}",
                volume=str(10 + offset % 7),
                quote_volume=str((10 + offset % 7) * int(level)),
            )
        )
    return out


def segmented(
    *lengths: int, timeframe: str = "H1", symbol: str = "BTCUSDT", base: int = 1000
) -> tuple[list[Candle], list[datetime]]:
    """Contiguous segments separated by one absent on-grid candle each."""
    out: list[Candle] = []
    missing: list[datetime] = []
    index = 0
    for position, length in enumerate(lengths):
        out.extend(
            volatile(
                length,
                timeframe=timeframe,
                symbol=symbol,
                first_index=index,
                base=base,
            )
        )
        index += length
        if position + 1 < len(lengths):
            missing.append(START + index * interval(timeframe))
            index += 1
    return out, missing


def persist(root: Path, key: DatasetSeriesKey, candles: list[Candle]) -> None:
    init_snapshot(root)
    paths = series_paths(root, key)
    state = SeriesState(key.symbol, key.timeframe, "IN_PROGRESS", 0, 0, 0, None)
    write_series_state(paths, state)
    state = append_page(paths, candles, state, next_request_start_ms=0)
    complete_series(paths, state)


def summary_for(key: DatasetSeriesKey, candles: list[Candle], segments: int = 1):
    from app.historical_evaluation.dataset import DatasetSeriesSummary

    return DatasetSeriesSummary(
        symbol=key.symbol,
        timeframe=key.timeframe,
        candle_count=len(candles),
        first_open_time=candles[0].open_time if candles else None,
        last_open_time=candles[-1].open_time if candles else None,
        segment_count=segments,
    )


def step(timeframe: str = "H1") -> timedelta:
    return interval(timeframe)
