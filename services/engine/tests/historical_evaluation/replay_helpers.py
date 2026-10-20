"""Tiny sealed cross-asset fixtures shared by the A10B4 and A10B5 tests.

One builder, two readers: the replay-core tests and the full-replay tests
must agree about what a valid sealed series looks like, and a second copy of
this would be the first thing to drift.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app.cross_asset.runtime import MINIMUM_OBSERVATIONS
from app.historical_evaluation.cross_asset_dataset import (
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    CrossAssetSeriesState,
    append_cross_asset_page,
    complete_cross_asset_series,
    is_expected_session_key,
    series_paths,
    write_cross_asset_state,
)

EURUSD_D1 = CrossAssetSeriesKey("EURUSD", "D1")
SPX_D1 = CrossAssetSeriesKey("SPX", "D1")
EURUSD_H1 = CrossAssetSeriesKey("EURUSD", "H1")

#: One decision needs a full window of history and one bar ahead of it.
TINY_COUNT = MINIMUM_OBSERVATIONS + 5


def bar(
    key: CrossAssetSeriesKey,
    observation: date | datetime,
    *,
    close: str = "101",
    open_: str | None = None,
    high: str | None = None,
    low: str | None = None,
) -> CrossAssetDatasetBar:
    """One coherent bar around ``close``, so a drifting level stays valid."""
    level = Decimal(close)
    opening = Decimal(open_) if open_ is not None else level - Decimal("1")
    top = Decimal(high) if high is not None else max(opening, level) + Decimal("1")
    bottom = Decimal(low) if low is not None else min(opening, level) - Decimal("1")
    return CrossAssetDatasetBar(
        provider=key.provider,
        instrument=key.instrument,
        asset_class=key.asset_class,
        timeframe=key.timeframe,
        key=observation,
        open=opening,
        high=top,
        low=bottom,
        close=level,
        volume=None,
    )


def persist(
    root: Path, key: CrossAssetSeriesKey, bars: list[CrossAssetDatasetBar]
) -> None:
    paths = series_paths(root, key)
    state = CrossAssetSeriesState(
        key.instrument, key.timeframe, "IN_PROGRESS", "COMPLETE", 0, 0, 0, None
    )
    write_cross_asset_state(paths, state)
    state = append_cross_asset_page(paths, bars, state, next_window_start="COMPLETE")
    complete_cross_asset_series(paths, state)


def fx_daily(
    count: int = TINY_COUNT, *, start: date = date(2022, 1, 3)
) -> list[CrossAssetDatasetBar]:
    """Consecutive calendar dates: FX D1 expects every date in the window."""
    return [
        bar(EURUSD_D1, start + timedelta(days=index), close=str(100 + index))
        for index in range(count)
    ]


def segmented_daily(*lengths: int) -> tuple[list[CrossAssetDatasetBar], list[date]]:
    """Consecutive FX D1 dates, split by genuine replay gaps.

    A genuine FX D1 replay gap is an absent **weekday**: under replay
    continuity v0.3 an absent weekend is a market closure, not missing
    evidence, so a boundary that happens to land on a Saturday would not
    split anything. The weekend dates at a boundary are therefore emitted as
    the real bars they are, and the omitted date is the next weekday -- so
    the fixture means the same thing wherever the arithmetic lands it.

    Returns the persisted bars and the missing weekday dates.
    """
    bars: list[CrossAssetDatasetBar] = []
    missing: list[date] = []
    current = date(2022, 1, 3)
    for index, length in enumerate(lengths):
        for _ in range(length):
            bars.append(bar(EURUSD_D1, current, close=str(100 + len(bars))))
            current += timedelta(days=1)
        if index + 1 < len(lengths):
            while current.weekday() >= 5:
                bars.append(bar(EURUSD_D1, current, close=str(100 + len(bars))))
                current += timedelta(days=1)
            missing.append(current)
            current += timedelta(days=1)
    return bars, missing


def fx_hourly(
    count: int = TINY_COUNT, *, start: datetime = datetime(2022, 1, 3, tzinfo=UTC)
) -> list[CrossAssetDatasetBar]:
    return [
        bar(EURUSD_H1, start + timedelta(hours=index), close=str(100 + index))
        for index in range(count)
    ]


def index_daily(count: int = TINY_COUNT) -> list[CrossAssetDatasetBar]:
    """Sessions from the dataset's own frozen calendar, not a second list."""
    current = date(2022, 1, 3)
    bars: list[CrossAssetDatasetBar] = []
    while len(bars) < count:
        if is_expected_session_key(SPX_D1, current):
            bars.append(bar(SPX_D1, current, close=str(4000 + len(bars))))
        current += timedelta(days=1)
    return bars
