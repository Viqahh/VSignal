"""``historical-dataset-v0.1`` -- the pure, offline A10 dataset core.

Implements the accepted dataset protocol (design §6): the frozen universe
and window, streaming series validation, gap detection, contiguous
segment partitioning, the manifest, and the deterministic SHA-256 dataset
identity.

**This module performs no I/O.** It never calls a provider, never opens a
socket, never reads a file, and never reads a wall clock. Acquisition,
pagination and persistence are A10B2B.

Two properties are load-bearing:

1. **Bounded memory.** `M1` alone is ~6.3 M candles across four symbols,
   so the scanner consumes a one-pass `Iterable[Candle]` and holds only
   O(1) state plus manifest metadata. It never calls `len()`, indexes,
   sorts, or materializes the stream.
2. **Two-pass hashing.** The accepted hash format (§6.4) places each
   series' `candle_count`/`first_open_time`/`last_open_time` *before* its
   candles, and those are unknown until the series has been scanned.
   Pass 1 scans and produces immutable summaries; pass 2 re-reads the
   persisted ordered stream and feeds the incremental hasher. Buffering a
   whole series to fake one-pass hashing is deliberately not done.

Accepted market-data integrity rules are reused unmodified from
`app.market_data.validation` -- they are never re-implemented here with
subtly different semantics.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.backtest.canonical import canonical_decimal
from app.market_data.models import Candle
from app.market_data.validation import validate_candle, validate_sequence
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .domain import HISTORICAL_DATASET_VERSION
from .errors import (
    CandleNotClosedError,
    CandleOutOfWindowError,
    DatasetCandleMismatchError,
    DatasetHashStreamError,
    DuplicateCandleError,
    IncompleteDatasetError,
    InvalidDatasetUniverseError,
    NonUtcTimestampError,
    OffGridCandleError,
    OutOfOrderCandleError,
)

__all__ = [
    "DATASET_PROVIDER_IDENTITY",
    "DATASET_SYMBOLS",
    "DATASET_TIMEFRAMES",
    "FROZEN_WINDOW_START",
    "FROZEN_WINDOW_END",
    "CANONICAL_SERIES_KEYS",
    "DatasetSeriesKey",
    "DatasetGap",
    "DatasetSegment",
    "DatasetSeriesSummary",
    "DatasetSeriesScan",
    "HistoricalDatasetManifest",
    "HistoricalDatasetHasher",
    "canonical_timestamp",
    "scan_series",
    "finalize_manifest",
]

# --------------------------------------------------------------------------- #
# Frozen universe (accepted design §6.1 / §6.2)
# --------------------------------------------------------------------------- #

#: Inclusive window start / exclusive window end -- three full UTC calendar
#: years (2022, 2023, 2024), ending strictly before the protected 2025
#: material and clear of the 2026 external holdout.
FROZEN_WINDOW_START = datetime(2022, 1, 1, tzinfo=UTC)
FROZEN_WINDOW_END = datetime(2025, 1, 1, tzinfo=UTC)

DATASET_SYMBOLS: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
DATASET_TIMEFRAMES: tuple[str, ...] = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")

#: The dataset manifest's provider identity. Individual `Candle` objects
#: keep their accepted canonical `provider = "BINANCE"` / `market = "CRYPTO"`
#: values; this string identifies the *acquisition source* of the dataset.
DATASET_PROVIDER_IDENTITY = "BINANCE_SPOT_PUBLIC_KLINES"

#: Candle-level canonical values required by the accepted market-data domain.
_CANDLE_PROVIDER = "BINANCE"
_CANDLE_MARKET = "CRYPTO"


@dataclass(frozen=True, order=True)
class DatasetSeriesKey:
    """One `(symbol, timeframe)` series."""

    symbol: str
    timeframe: str

    def __post_init__(self) -> None:
        if self.symbol not in DATASET_SYMBOLS:
            raise InvalidDatasetUniverseError(
                f"symbol {self.symbol!r} is outside the accepted dataset universe"
            )
        if self.timeframe not in DATASET_TIMEFRAMES:
            raise InvalidDatasetUniverseError(
                f"timeframe {self.timeframe!r} is outside the accepted dataset universe"
            )

    @property
    def interval(self) -> timedelta:
        return timedelta(seconds=TIMEFRAME_SECONDS_V2[self.timeframe])


def _canonical_sort_key(key: DatasetSeriesKey) -> tuple[str, int]:
    """Canonical series order: symbol ascending alphabetically, then
    timeframe ascending by interval length (`M1` < `M5` < ... < `D1`).

    Alphabetical timeframe ordering would be meaningless (`D1` < `H1` <
    `M1`), so interval length is the documented canonical tiebreak.
    """
    return (key.symbol, TIMEFRAME_SECONDS_V2[key.timeframe])


#: All 28 accepted series in canonical order. Immutable.
CANONICAL_SERIES_KEYS: tuple[DatasetSeriesKey, ...] = tuple(
    sorted(
        (
            DatasetSeriesKey(symbol, timeframe)
            for symbol in DATASET_SYMBOLS
            for timeframe in DATASET_TIMEFRAMES
        ),
        key=_canonical_sort_key,
    )
)


# --------------------------------------------------------------------------- #
# Canonical serialization
# --------------------------------------------------------------------------- #


def canonical_timestamp(value: datetime) -> str:
    """The single A10 dataset timestamp serializer.

    One canonical textual representation, full microsecond precision, no
    locale, no wall clock, and no silent timezone conversion -- the input
    must already be UTC. Fields are formatted explicitly rather than via
    `strftime` so the output cannot vary by platform.
    """
    _require_utc(value, "timestamp")
    return (
        f"{value.year:04d}-{value.month:02d}-{value.day:02d}"
        f"T{value.hour:02d}:{value.minute:02d}:{value.second:02d}"
        f".{value.microsecond:06d}Z"
    )


def _require_utc(value: datetime, name: str) -> None:
    if not isinstance(value, datetime):
        raise NonUtcTimestampError(f"{name} must be a datetime, got {type(value).__name__}")
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise NonUtcTimestampError(
            f"{name} must be a timezone-aware UTC (+00:00) datetime, got {value!r}"
        )


# --------------------------------------------------------------------------- #
# Immutable dataset domain
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class DatasetGap:
    """A discontinuity, exposed as evidence and never repaired."""

    symbol: str
    timeframe: str
    expected_open_time: datetime
    missing_bar_count: int

    def __post_init__(self) -> None:
        _require_utc(self.expected_open_time, "gap.expected_open_time")
        if self.missing_bar_count < 1:
            raise InvalidDatasetUniverseError(
                f"missing_bar_count must be >= 1, got {self.missing_bar_count}"
            )


@dataclass(frozen=True)
class DatasetSegment:
    """One maximal contiguous observed run. Metadata only -- a segment never
    retains candles."""

    symbol: str
    timeframe: str
    segment_index: int
    first_open_time: datetime
    last_open_time: datetime
    candle_count: int

    def __post_init__(self) -> None:
        _require_utc(self.first_open_time, "segment.first_open_time")
        _require_utc(self.last_open_time, "segment.last_open_time")
        if self.segment_index < 0:
            raise InvalidDatasetUniverseError("segment_index must be >= 0")
        if self.candle_count < 1:
            raise InvalidDatasetUniverseError("segment candle_count must be >= 1")
        if self.first_open_time > self.last_open_time:
            raise InvalidDatasetUniverseError("segment first_open_time must precede last_open_time")


@dataclass(frozen=True)
class DatasetSeriesSummary:
    symbol: str
    timeframe: str
    candle_count: int
    first_open_time: datetime | None
    last_open_time: datetime | None
    segment_count: int

    def __post_init__(self) -> None:
        if self.candle_count < 0 or self.segment_count < 0:
            raise InvalidDatasetUniverseError("summary counts must be >= 0")
        if self.candle_count == 0:
            if self.first_open_time is not None or self.last_open_time is not None:
                raise InvalidDatasetUniverseError("an empty series has no first/last open time")
            return
        if self.first_open_time is None or self.last_open_time is None:
            raise InvalidDatasetUniverseError("a non-empty series requires first/last open time")
        _require_utc(self.first_open_time, "summary.first_open_time")
        _require_utc(self.last_open_time, "summary.last_open_time")

    @property
    def key(self) -> DatasetSeriesKey:
        return DatasetSeriesKey(self.symbol, self.timeframe)


@dataclass(frozen=True)
class DatasetSeriesScan:
    """The pass-1 result for one series."""

    summary: DatasetSeriesSummary
    gaps: tuple[DatasetGap, ...]
    segments: tuple[DatasetSegment, ...]


@dataclass(frozen=True)
class HistoricalDatasetManifest:
    dataset_version: str
    provider_identity: str
    window_start: datetime
    window_end: datetime
    series_summaries: tuple[DatasetSeriesSummary, ...]
    gaps: tuple[DatasetGap, ...]
    segments: tuple[DatasetSegment, ...]
    dataset_hash: str | None = None

    def __post_init__(self) -> None:
        if self.dataset_hash is not None and (
            len(self.dataset_hash) != 64
            or any(c not in "0123456789abcdef" for c in self.dataset_hash)
        ):
            raise InvalidDatasetUniverseError(
                "dataset_hash must be lowercase 64-character SHA-256 hex"
            )


# --------------------------------------------------------------------------- #
# Pass 1 -- streaming series scanner
# --------------------------------------------------------------------------- #


def _validate_window(key: DatasetSeriesKey, window_start: datetime, window_end: datetime) -> None:
    _require_utc(window_start, "window_start")
    _require_utc(window_end, "window_end")
    if window_start >= window_end:
        raise InvalidDatasetUniverseError("window_start must precede window_end")
    span = window_end - window_start
    if span % key.interval != timedelta(0):
        raise InvalidDatasetUniverseError(
            f"window span {span} is not an exact multiple of the {key.timeframe} interval"
        )


def _validate_candle_for_series(
    candle: Candle, key: DatasetSeriesKey, window_start: datetime, window_end: datetime
) -> None:
    """Metadata, UTC, window and closed-ness checks, then the accepted
    single-candle integrity validator."""
    _require_utc(candle.open_time, "candle.open_time")
    _require_utc(candle.close_time, "candle.close_time")
    _require_utc(candle.fetched_at, "candle.fetched_at")

    if candle.provider != _CANDLE_PROVIDER or candle.market != _CANDLE_MARKET:
        raise DatasetCandleMismatchError(
            f"candle at {candle.open_time.isoformat()} has provider/market "
            f"{candle.provider!r}/{candle.market!r}, expected "
            f"{_CANDLE_PROVIDER!r}/{_CANDLE_MARKET!r}"
        )
    if candle.symbol != key.symbol or candle.timeframe != key.timeframe:
        raise DatasetCandleMismatchError(
            f"candle {candle.symbol!r}/{candle.timeframe!r} does not belong to series "
            f"{key.symbol!r}/{key.timeframe!r}"
        )
    if not candle.is_closed:
        raise CandleNotClosedError(f"candle at {candle.open_time.isoformat()} is not closed")
    if candle.open_time < window_start or candle.open_time >= window_end:
        raise CandleOutOfWindowError(
            f"candle open_time {candle.open_time.isoformat()} is outside the frozen window"
        )
    if candle.close_time >= window_end:
        raise CandleOutOfWindowError(
            f"candle close_time {candle.close_time.isoformat()} crosses the frozen window end"
        )
    if (candle.open_time - window_start) % key.interval != timedelta(0):
        raise OffGridCandleError(
            f"candle open_time {candle.open_time.isoformat()} is not on the "
            f"{key.timeframe} grid relative to the window start"
        )

    # Accepted market-data integrity rules, reused unmodified.
    validate_candle(candle)


def scan_series(
    candles: Iterable[Candle],
    *,
    symbol: str,
    timeframe: str,
    window_start: datetime = FROZEN_WINDOW_START,
    window_end: datetime = FROZEN_WINDOW_END,
) -> DatasetSeriesScan:
    """Pass 1: validate one ordered series and derive its summary, gaps and
    contiguous segments.

    Consumes a **one-pass** iterable and holds only bounded state (the
    previous candle plus counters) alongside the returned metadata. It
    never calls `len()`, indexes, sorts, or materializes the stream, so an
    `M1` series of ~1.6 M candles is scanned without being held in memory.

    Order is **verified, never repaired**: a duplicate, backwards, or
    off-grid open time is an error. A gap is not -- it is recorded and the
    current contiguous segment is closed.
    """
    key = DatasetSeriesKey(symbol, timeframe)
    _validate_window(key, window_start, window_end)
    interval = key.interval

    gaps: list[DatasetGap] = []
    segments: list[DatasetSegment] = []

    previous: Candle | None = None
    first_open: datetime | None = None
    last_open: datetime | None = None
    count = 0
    segment_first: datetime | None = None
    segment_count = 0

    def _close_segment(end_open: datetime) -> None:
        nonlocal segment_first, segment_count
        assert segment_first is not None
        segments.append(
            DatasetSegment(
                symbol=key.symbol,
                timeframe=key.timeframe,
                segment_index=len(segments),
                first_open_time=segment_first,
                last_open_time=end_open,
                candle_count=segment_count,
            )
        )
        segment_first = None
        segment_count = 0

    for candle in candles:
        _validate_candle_for_series(candle, key, window_start, window_end)

        if previous is None:
            # Leading gap: the window start is the expected first open time.
            if candle.open_time > window_start:
                gaps.append(
                    DatasetGap(
                        symbol=key.symbol,
                        timeframe=key.timeframe,
                        expected_open_time=window_start,
                        missing_bar_count=(candle.open_time - window_start) // interval,
                    )
                )
            first_open = candle.open_time
            segment_first = candle.open_time
        else:
            delta = candle.open_time - previous.open_time
            if delta == timedelta(0):
                raise DuplicateCandleError(
                    f"duplicate candle open_time {candle.open_time.isoformat()}"
                )
            if delta < timedelta(0):
                raise OutOfOrderCandleError(
                    f"candle out of chronological order at {candle.open_time.isoformat()}"
                )
            if delta % interval != timedelta(0):
                raise OffGridCandleError(
                    f"non-integral interval step {delta} before {candle.open_time.isoformat()}"
                )
            if delta == interval:
                # Contiguous: the accepted sequence validator stays the
                # authority for spacing. Applied pairwise, which is exactly
                # its own internal pairwise rule, in O(1) memory.
                validate_sequence(
                    (previous, candle), interval_ms=TIMEFRAME_SECONDS_V2[key.timeframe] * 1000
                )
            else:
                # A gap: record it, close the segment, and never bridge
                # sequence validation across it.
                gaps.append(
                    DatasetGap(
                        symbol=key.symbol,
                        timeframe=key.timeframe,
                        expected_open_time=previous.open_time + interval,
                        missing_bar_count=(delta // interval) - 1,
                    )
                )
                _close_segment(previous.open_time)
                segment_first = candle.open_time

        previous = candle
        last_open = candle.open_time
        count += 1
        segment_count += 1

    if previous is None:
        # Wholly empty series: the entire window is missing. Representable
        # here; rejected by `finalize_manifest` (§15).
        gaps.append(
            DatasetGap(
                symbol=key.symbol,
                timeframe=key.timeframe,
                expected_open_time=window_start,
                missing_bar_count=(window_end - window_start) // interval,
            )
        )
    else:
        _close_segment(previous.open_time)
        # Trailing gap: the grid continues to the window end.
        expected_next = previous.open_time + interval
        if expected_next < window_end:
            gaps.append(
                DatasetGap(
                    symbol=key.symbol,
                    timeframe=key.timeframe,
                    expected_open_time=expected_next,
                    missing_bar_count=(window_end - expected_next) // interval,
                )
            )

    summary = DatasetSeriesSummary(
        symbol=key.symbol,
        timeframe=key.timeframe,
        candle_count=count,
        first_open_time=first_open,
        last_open_time=last_open,
        segment_count=len(segments),
    )
    return DatasetSeriesScan(summary=summary, gaps=tuple(gaps), segments=tuple(segments))


# --------------------------------------------------------------------------- #
# Pass 2 -- incremental canonical hasher
# --------------------------------------------------------------------------- #

_SEP = "\t"
_TERM = "\n"


class HistoricalDatasetHasher:
    """Incremental SHA-256 over the accepted canonical dataset byte stream.

    Canonical format -- UTF-8, one LF-terminated record per line, TAB-
    separated fields (no field's canonical alphabet contains TAB or LF):

    ```
    DATASET<TAB>historical-dataset-v0.1
    PROVIDER<TAB><provider identity>
    WINDOW_START<TAB><canonical timestamp>
    WINDOW_END<TAB><canonical timestamp>
    SERIES<TAB><symbol><TAB><timeframe><TAB><count><TAB><first open><TAB><last open>
    C<TAB><open time><TAB><open><TAB><high><TAB><low><TAB><close><TAB><volume>
    ...
    ENDSERIES<TAB><symbol><TAB><timeframe>
    ...
    END<TAB><series count>
    ```

    Per accepted §6.4 the candle content is exactly
    `open_time, open, high, low, close, volume`. `close_time`,
    `quote_volume`, `trade_count`, `fetched_at` and `is_closed` are
    validated during scanning but are deliberately **not** part of the
    hash, so re-acquiring the same market history at a different
    `fetched_at` yields the same dataset identity.

    Every `Decimal` is rendered with the accepted public
    `canonical_decimal`, making the digest independent of ambient
    `decimal` context and of trailing-zero representation. No `repr()`,
    no `pickle`, no Python object hashing, no uncontrolled JSON.

    Holds no candle collection: state is a digest plus small counters.
    """

    def __init__(
        self,
        *,
        provider_identity: str,
        window_start: datetime,
        window_end: datetime,
        series_summaries: Sequence[DatasetSeriesSummary],
    ) -> None:
        if provider_identity != DATASET_PROVIDER_IDENTITY:
            raise InvalidDatasetUniverseError(
                f"provider_identity must be {DATASET_PROVIDER_IDENTITY!r}, "
                f"got {provider_identity!r}"
            )
        _require_utc(window_start, "window_start")
        _require_utc(window_end, "window_end")

        summaries = tuple(series_summaries)
        keys = [s.key for s in summaries]
        if len(set(keys)) != len(keys):
            raise DatasetHashStreamError("duplicate series summary supplied")
        if set(keys) != set(CANONICAL_SERIES_KEYS):
            missing = sorted(set(CANONICAL_SERIES_KEYS) - set(keys), key=_canonical_sort_key)
            extra = sorted(set(keys) - set(CANONICAL_SERIES_KEYS), key=_canonical_sort_key)
            raise IncompleteDatasetError(
                f"hasher requires all {len(CANONICAL_SERIES_KEYS)} accepted series; "
                f"missing={[(k.symbol, k.timeframe) for k in missing]} "
                f"extra={[(k.symbol, k.timeframe) for k in extra]}"
            )

        # Canonical order regardless of the order supplied.
        self._summaries: tuple[DatasetSeriesSummary, ...] = tuple(
            sorted(summaries, key=lambda s: _canonical_sort_key(s.key))
        )
        self._digest = hashlib.sha256()
        self._next_series = 0
        self._open_summary: DatasetSeriesSummary | None = None
        self._series_candles = 0
        self._series_first: datetime | None = None
        self._series_last: datetime | None = None
        self._finalized: str | None = None

        self._write("DATASET", HISTORICAL_DATASET_VERSION)
        self._write("PROVIDER", provider_identity)
        self._write("WINDOW_START", canonical_timestamp(window_start))
        self._write("WINDOW_END", canonical_timestamp(window_end))

    def _write(self, *fields: str) -> None:
        self._digest.update((_SEP.join(fields) + _TERM).encode("utf-8"))

    def _require_active(self) -> None:
        if self._finalized is not None:
            raise DatasetHashStreamError("hasher already finalized")

    def begin_series(self, summary: DatasetSeriesSummary) -> None:
        self._require_active()
        if self._open_summary is not None:
            raise DatasetHashStreamError(
                f"series {self._open_summary.symbol}/{self._open_summary.timeframe} was not ended"
            )
        if self._next_series >= len(self._summaries):
            raise DatasetHashStreamError("all series already supplied")
        expected = self._summaries[self._next_series]
        if summary != expected:
            raise DatasetHashStreamError(
                f"series out of canonical order: expected "
                f"{expected.symbol}/{expected.timeframe}, got "
                f"{summary.symbol}/{summary.timeframe}"
            )

        self._open_summary = summary
        self._series_candles = 0
        self._series_first = None
        self._series_last = None
        self._write(
            "SERIES",
            summary.symbol,
            summary.timeframe,
            str(summary.candle_count),
            canonical_timestamp(summary.first_open_time) if summary.first_open_time else "",
            canonical_timestamp(summary.last_open_time) if summary.last_open_time else "",
        )

    def add_candle(self, candle: Candle) -> None:
        self._require_active()
        summary = self._open_summary
        if summary is None:
            raise DatasetHashStreamError("add_candle called outside a series")
        if candle.symbol != summary.symbol or candle.timeframe != summary.timeframe:
            raise DatasetHashStreamError(
                f"candle {candle.symbol}/{candle.timeframe} does not belong to series "
                f"{summary.symbol}/{summary.timeframe}"
            )
        _require_utc(candle.open_time, "candle.open_time")
        if self._series_last is not None and candle.open_time <= self._series_last:
            raise DatasetHashStreamError(
                f"candle open times must strictly ascend, got {candle.open_time.isoformat()}"
            )
        if self._series_candles >= summary.candle_count:
            raise DatasetHashStreamError(
                f"series {summary.symbol}/{summary.timeframe} received more than the "
                f"summarized {summary.candle_count} candles"
            )

        if self._series_first is None:
            self._series_first = candle.open_time
        self._series_last = candle.open_time
        self._series_candles += 1

        self._write(
            "C",
            canonical_timestamp(candle.open_time),
            _decimal(candle.open),
            _decimal(candle.high),
            _decimal(candle.low),
            _decimal(candle.close),
            _decimal(candle.volume),
        )

    def end_series(self) -> None:
        self._require_active()
        summary = self._open_summary
        if summary is None:
            raise DatasetHashStreamError("end_series called outside a series")
        if self._series_candles != summary.candle_count:
            raise DatasetHashStreamError(
                f"series {summary.symbol}/{summary.timeframe} expected "
                f"{summary.candle_count} candles, received {self._series_candles}"
            )
        if self._series_first != summary.first_open_time:
            raise DatasetHashStreamError(
                f"series {summary.symbol}/{summary.timeframe} first open time does not "
                "match its summary"
            )
        if self._series_last != summary.last_open_time:
            raise DatasetHashStreamError(
                f"series {summary.symbol}/{summary.timeframe} last open time does not "
                "match its summary"
            )

        self._write("ENDSERIES", summary.symbol, summary.timeframe)
        self._open_summary = None
        self._next_series += 1

    def finalize(self) -> str:
        self._require_active()
        if self._open_summary is not None:
            raise DatasetHashStreamError("cannot finalize with an open series")
        if self._next_series != len(self._summaries):
            raise DatasetHashStreamError(
                f"expected {len(self._summaries)} series, received {self._next_series}"
            )
        self._write("END", str(len(self._summaries)))
        self._finalized = self._digest.hexdigest()
        return self._finalized


def _decimal(value: Decimal) -> str:
    return canonical_decimal(value)


# --------------------------------------------------------------------------- #
# Manifest finalization
# --------------------------------------------------------------------------- #


def finalize_manifest(
    scans: Iterable[DatasetSeriesScan],
    *,
    dataset_hash: str | None = None,
    provider_identity: str = DATASET_PROVIDER_IDENTITY,
    window_start: datetime = FROZEN_WINDOW_START,
    window_end: datetime = FROZEN_WINDOW_END,
) -> HistoricalDatasetManifest:
    """Build the immutable manifest from pass-1 scans.

    Requires every accepted series to be present and non-empty (§15): a
    missing or wholly empty series is not a valid finalized historical
    dataset, and is never silently omitted. Collections are canonically
    sorted regardless of construction order.
    """
    if provider_identity != DATASET_PROVIDER_IDENTITY:
        raise InvalidDatasetUniverseError(
            f"provider_identity must be {DATASET_PROVIDER_IDENTITY!r}, got {provider_identity!r}"
        )
    _require_utc(window_start, "window_start")
    _require_utc(window_end, "window_end")

    scan_list = list(scans)  # manifest metadata only -- never candles
    keys = [s.summary.key for s in scan_list]
    if len(set(keys)) != len(keys):
        raise IncompleteDatasetError("duplicate series supplied to the manifest")
    if set(keys) != set(CANONICAL_SERIES_KEYS):
        missing = sorted(set(CANONICAL_SERIES_KEYS) - set(keys), key=_canonical_sort_key)
        raise IncompleteDatasetError(
            f"a finalized dataset requires all {len(CANONICAL_SERIES_KEYS)} accepted series; "
            f"missing={[(k.symbol, k.timeframe) for k in missing]}"
        )

    for scan in scan_list:
        if scan.summary.candle_count == 0:
            raise IncompleteDatasetError(
                f"series {scan.summary.symbol}/{scan.summary.timeframe} is empty; "
                "a wholly empty series is not a valid finalized dataset"
            )
        total = sum(segment.candle_count for segment in scan.segments)
        if total != scan.summary.candle_count:
            raise IncompleteDatasetError(
                f"series {scan.summary.symbol}/{scan.summary.timeframe} segment candle counts "
                f"({total}) do not reconcile with the summary ({scan.summary.candle_count})"
            )

    ordered = sorted(scan_list, key=lambda s: _canonical_sort_key(s.summary.key))

    def _sort_key(item) -> tuple[str, int, datetime]:
        key = DatasetSeriesKey(item.symbol, item.timeframe)
        anchor = getattr(item, "expected_open_time", None) or item.first_open_time
        return (*_canonical_sort_key(key), anchor)

    return HistoricalDatasetManifest(
        dataset_version=HISTORICAL_DATASET_VERSION,
        provider_identity=provider_identity,
        window_start=window_start,
        window_end=window_end,
        series_summaries=tuple(s.summary for s in ordered),
        gaps=tuple(sorted((g for s in scan_list for g in s.gaps), key=_sort_key)),
        segments=tuple(sorted((seg for s in scan_list for seg in s.segments), key=_sort_key)),
        dataset_hash=dataset_hash,
    )


def iter_canonical_series_keys() -> Iterator[DatasetSeriesKey]:
    """The 28 accepted series in canonical order."""
    yield from CANONICAL_SERIES_KEYS
