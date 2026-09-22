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
    "build_synthetic_manifest",
    "iter_canonical_series_keys",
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
        DatasetSeriesKey(self.symbol, self.timeframe)  # universe membership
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
        DatasetSeriesKey(self.symbol, self.timeframe)  # universe membership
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
        DatasetSeriesKey(self.symbol, self.timeframe)  # universe membership
        if self.candle_count < 0 or self.segment_count < 0:
            raise InvalidDatasetUniverseError("summary counts must be >= 0")
        if self.candle_count == 0:
            if self.first_open_time is not None or self.last_open_time is not None:
                raise InvalidDatasetUniverseError("an empty series has no first/last open time")
            if self.segment_count != 0:
                raise InvalidDatasetUniverseError("an empty series has no segments")
            return
        if self.first_open_time is None or self.last_open_time is None:
            raise InvalidDatasetUniverseError("a non-empty series requires first/last open time")
        _require_utc(self.first_open_time, "summary.first_open_time")
        _require_utc(self.last_open_time, "summary.last_open_time")
        if self.first_open_time > self.last_open_time:
            raise InvalidDatasetUniverseError(
                "summary first_open_time must not follow last_open_time"
            )
        if self.segment_count < 1:
            raise InvalidDatasetUniverseError("a non-empty series requires at least one segment")

    @property
    def key(self) -> DatasetSeriesKey:
        return DatasetSeriesKey(self.symbol, self.timeframe)


@dataclass(frozen=True)
class DatasetSeriesScan:
    """The pass-1 result for one series.

    Mechanically reconciles its own metadata (D138 P1-1), so
    hand-constructed or corrupted metadata cannot bypass the guarantees the
    scanner provides. Window-relative gap consistency additionally lives in
    the manifest finalizer, where the window is known.
    """

    summary: DatasetSeriesSummary
    gaps: tuple[DatasetGap, ...]
    segments: tuple[DatasetSegment, ...]

    def __post_init__(self) -> None:
        summary = self.summary
        key = (summary.symbol, summary.timeframe)

        for segment in self.segments:
            if (segment.symbol, segment.timeframe) != key:
                raise InvalidDatasetUniverseError(
                    f"segment {segment.symbol}/{segment.timeframe} does not belong to series "
                    f"{summary.symbol}/{summary.timeframe}"
                )
        for gap in self.gaps:
            if (gap.symbol, gap.timeframe) != key:
                raise InvalidDatasetUniverseError(
                    f"gap {gap.symbol}/{gap.timeframe} does not belong to series "
                    f"{summary.symbol}/{summary.timeframe}"
                )

        if len(self.segments) != summary.segment_count:
            raise InvalidDatasetUniverseError(
                f"segment count {len(self.segments)} does not match summary "
                f"{summary.segment_count}"
            )
        if [s.segment_index for s in self.segments] != list(range(len(self.segments))):
            raise InvalidDatasetUniverseError(
                "segment indices must be exactly 0..N-1 in chronological order"
            )
        total = sum(s.candle_count for s in self.segments)
        if total != summary.candle_count:
            raise InvalidDatasetUniverseError(
                f"segment candle total {total} does not match summary {summary.candle_count}"
            )

        if not self.segments:
            if summary.candle_count != 0:
                raise InvalidDatasetUniverseError("a non-empty series requires segments")
            return

        for previous, current in zip(self.segments, self.segments[1:], strict=False):
            if previous.last_open_time >= current.first_open_time:
                raise InvalidDatasetUniverseError(
                    "segment ranges must be chronological and must not overlap"
                )

        if self.segments[0].first_open_time != summary.first_open_time:
            raise InvalidDatasetUniverseError(
                "summary first_open_time must equal the first segment's first_open_time"
            )
        if self.segments[-1].last_open_time != summary.last_open_time:
            raise InvalidDatasetUniverseError(
                "summary last_open_time must equal the last segment's last_open_time"
            )

        # Gap topology: exactly one gap strictly between each pair of adjacent
        # segments, and at most one leading / one trailing boundary gap.
        interior = 0
        leading = 0
        trailing = 0
        for gap in self.gaps:
            when = gap.expected_open_time
            if when <= self.segments[0].first_open_time:
                if when >= self.segments[0].first_open_time:
                    raise InvalidDatasetUniverseError(
                        "a leading gap must precede the first observed candle"
                    )
                leading += 1
            elif when > self.segments[-1].last_open_time:
                trailing += 1
            else:
                matched = False
                for previous, current in zip(self.segments, self.segments[1:], strict=False):
                    if previous.last_open_time < when < current.first_open_time:
                        matched = True
                        break
                if not matched:
                    raise InvalidDatasetUniverseError(
                        f"gap at {when.isoformat()} falls inside an observed segment"
                    )
                interior += 1

        if interior != len(self.segments) - 1:
            raise InvalidDatasetUniverseError(
                f"expected {len(self.segments) - 1} interior gap(s) between "
                f"{len(self.segments)} segment(s), found {interior}"
            )
        if leading > 1 or trailing > 1:
            raise InvalidDatasetUniverseError("at most one leading and one trailing gap")


@dataclass(frozen=True)
class HistoricalDatasetManifest:
    dataset_version: str
    provider_identity: str
    window_start: datetime
    window_end: datetime
    series_summaries: tuple[DatasetSeriesSummary, ...]
    gaps: tuple[DatasetGap, ...]
    segments: tuple[DatasetSegment, ...]
    dataset_hash: str

    def __post_init__(self) -> None:
        # D138 P1-1: a finalized manifest must actually be final. There is no
        # hashless "finalized" manifest and no `None` default -- a pre-hash
        # metadata artifact is a `DatasetSeriesScan` collection, not this type.
        if not isinstance(self.dataset_hash, str) or len(self.dataset_hash) != 64:
            raise InvalidDatasetUniverseError(
                "dataset_hash must be lowercase 64-character SHA-256 hex"
            )
        if any(c not in "0123456789abcdef" for c in self.dataset_hash):
            raise InvalidDatasetUniverseError(
                "dataset_hash must be lowercase 64-character SHA-256 hex"
            )
        if self.dataset_version != HISTORICAL_DATASET_VERSION:
            raise InvalidDatasetUniverseError(
                f"dataset_version must be {HISTORICAL_DATASET_VERSION!r}, "
                f"got {self.dataset_version!r}"
            )
        if self.provider_identity != DATASET_PROVIDER_IDENTITY:
            raise InvalidDatasetUniverseError(
                f"provider_identity must be {DATASET_PROVIDER_IDENTITY!r}, "
                f"got {self.provider_identity!r}"
            )
        _require_utc(self.window_start, "manifest.window_start")
        _require_utc(self.window_end, "manifest.window_end")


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


class _SeriesTopologyTracker:
    """The single owner of A10's series-topology algorithm.

    Both pass 1 (`scan_series`) and pass 2 (`HistoricalDatasetHasher`) drive
    this tracker, so there is exactly **one** gap/segment implementation and
    the two passes cannot drift into subtly different semantics (D138 §9).

    Bounded memory: it retains the previous candle, a few counters, and the
    small gap/segment metadata lists -- never the candle stream.
    """

    def __init__(self, key: DatasetSeriesKey, window_start: datetime, window_end: datetime) -> None:
        _validate_window(key, window_start, window_end)
        self._key = key
        self._window_start = window_start
        self._window_end = window_end
        self._interval = key.interval
        self._gaps: list[DatasetGap] = []
        self._segments: list[DatasetSegment] = []
        self._previous: Candle | None = None
        self._first: datetime | None = None
        self._last: datetime | None = None
        self._count = 0
        self._segment_first: datetime | None = None
        self._segment_count = 0

    def add(self, candle: Candle) -> None:
        """Validate one candle against the accepted dataset boundary and
        advance the topology."""
        _validate_candle_for_series(candle, self._key, self._window_start, self._window_end)
        previous = self._previous

        if previous is None:
            if candle.open_time > self._window_start:
                self._gaps.append(
                    DatasetGap(
                        symbol=self._key.symbol,
                        timeframe=self._key.timeframe,
                        expected_open_time=self._window_start,
                        missing_bar_count=(candle.open_time - self._window_start)
                        // self._interval,
                    )
                )
            self._first = candle.open_time
            self._segment_first = candle.open_time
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
            if delta % self._interval != timedelta(0):
                raise OffGridCandleError(
                    f"non-integral interval step {delta} before {candle.open_time.isoformat()}"
                )
            if delta == self._interval:
                # Contiguous: the accepted sequence validator stays the
                # authority for spacing. Applied pairwise, which is exactly
                # its own internal pairwise rule, in O(1) memory.
                validate_sequence(
                    (previous, candle),
                    interval_ms=TIMEFRAME_SECONDS_V2[self._key.timeframe] * 1000,
                )
            else:
                self._gaps.append(
                    DatasetGap(
                        symbol=self._key.symbol,
                        timeframe=self._key.timeframe,
                        expected_open_time=previous.open_time + self._interval,
                        missing_bar_count=(delta // self._interval) - 1,
                    )
                )
                self._close_segment(previous.open_time)
                self._segment_first = candle.open_time

        self._previous = candle
        self._last = candle.open_time
        self._count += 1
        self._segment_count += 1

    def _close_segment(self, end_open: datetime) -> None:
        assert self._segment_first is not None
        self._segments.append(
            DatasetSegment(
                symbol=self._key.symbol,
                timeframe=self._key.timeframe,
                segment_index=len(self._segments),
                first_open_time=self._segment_first,
                last_open_time=end_open,
                candle_count=self._segment_count,
            )
        )
        self._segment_first = None
        self._segment_count = 0

    def finish(self) -> DatasetSeriesScan:
        if self._previous is None:
            # Wholly empty series: the entire window is missing. Representable
            # here; rejected by `finalize_manifest` (design §15).
            self._gaps.append(
                DatasetGap(
                    symbol=self._key.symbol,
                    timeframe=self._key.timeframe,
                    expected_open_time=self._window_start,
                    missing_bar_count=(self._window_end - self._window_start) // self._interval,
                )
            )
        else:
            self._close_segment(self._previous.open_time)
            expected_next = self._previous.open_time + self._interval
            if expected_next < self._window_end:
                self._gaps.append(
                    DatasetGap(
                        symbol=self._key.symbol,
                        timeframe=self._key.timeframe,
                        expected_open_time=expected_next,
                        missing_bar_count=(self._window_end - expected_next) // self._interval,
                    )
                )

        summary = DatasetSeriesSummary(
            symbol=self._key.symbol,
            timeframe=self._key.timeframe,
            candle_count=self._count,
            first_open_time=self._first,
            last_open_time=self._last,
            segment_count=len(self._segments),
        )
        return DatasetSeriesScan(
            summary=summary, gaps=tuple(self._gaps), segments=tuple(self._segments)
        )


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
    tracker's previous candle plus counters) alongside the returned
    metadata. It never calls `len()`, indexes, sorts, or materializes the
    stream, so an `M1` series of ~1.6 M candles is scanned without being
    held in memory.

    Order is **verified, never repaired**: a duplicate, backwards, or
    off-grid open time is an error. A gap is not -- it is recorded and the
    current contiguous segment is closed.
    """
    tracker = _SeriesTopologyTracker(
        DatasetSeriesKey(symbol, timeframe), window_start, window_end
    )
    for candle in candles:
        tracker.add(candle)
    return tracker.finish()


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
        series_scans: Sequence[DatasetSeriesScan],
    ) -> None:
        if provider_identity != DATASET_PROVIDER_IDENTITY:
            raise InvalidDatasetUniverseError(
                f"provider_identity must be {DATASET_PROVIDER_IDENTITY!r}, "
                f"got {provider_identity!r}"
            )
        _require_utc(window_start, "window_start")
        _require_utc(window_end, "window_end")

        scans = tuple(series_scans)
        keys = [scan.summary.key for scan in scans]
        if len(set(keys)) != len(keys):
            raise DatasetHashStreamError("duplicate series supplied")
        if set(keys) != set(CANONICAL_SERIES_KEYS):
            missing = sorted(set(CANONICAL_SERIES_KEYS) - set(keys), key=_canonical_sort_key)
            extra = sorted(set(keys) - set(CANONICAL_SERIES_KEYS), key=_canonical_sort_key)
            raise IncompleteDatasetError(
                f"hasher requires all {len(CANONICAL_SERIES_KEYS)} accepted series; "
                f"missing={[(k.symbol, k.timeframe) for k in missing]} "
                f"extra={[(k.symbol, k.timeframe) for k in extra]}"
            )

        # Canonical order regardless of the order supplied.
        self._scans: tuple[DatasetSeriesScan, ...] = tuple(
            sorted(scans, key=lambda scan: _canonical_sort_key(scan.summary.key))
        )
        self._window_start = window_start
        self._window_end = window_end
        self._digest = hashlib.sha256()
        self._next_series = 0
        self._open_scan: DatasetSeriesScan | None = None
        self._tracker: _SeriesTopologyTracker | None = None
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

    def begin_series(self, scan: DatasetSeriesScan) -> None:
        self._require_active()
        if self._open_scan is not None:
            raise DatasetHashStreamError(
                f"series {self._open_scan.summary.symbol}/"
                f"{self._open_scan.summary.timeframe} was not ended"
            )
        if self._next_series >= len(self._scans):
            raise DatasetHashStreamError("all series already supplied")
        expected = self._scans[self._next_series]
        if scan != expected:
            raise DatasetHashStreamError(
                f"series out of canonical order: expected "
                f"{expected.summary.symbol}/{expected.summary.timeframe}, got "
                f"{scan.summary.symbol}/{scan.summary.timeframe}"
            )

        summary = scan.summary
        self._open_scan = scan
        self._tracker = _SeriesTopologyTracker(
            summary.key, self._window_start, self._window_end
        )
        self._write(
            "SERIES",
            summary.symbol,
            summary.timeframe,
            str(summary.candle_count),
            canonical_timestamp(summary.first_open_time) if summary.first_open_time else "",
            canonical_timestamp(summary.last_open_time) if summary.last_open_time else "",
        )

    def add_candle(self, candle: Candle) -> None:
        """Hash one pass-2 candle, after re-validating it fully.

        D138 P1-2: the second pass is part of the dataset trust boundary. A
        persisted stream is **not** assumed to have stayed structurally
        valid merely because pass 1 was valid, so every candle goes through
        the same accepted dataset validation (UTC on all three timestamps,
        provider/market/symbol/timeframe, closed-ness, window membership,
        on-grid placement, and the accepted `validate_candle`) via the
        shared topology tracker.
        """
        self._require_active()
        tracker = self._tracker
        scan = self._open_scan
        if tracker is None or scan is None:
            raise DatasetHashStreamError("add_candle called outside a series")

        if self._tracker_count() >= scan.summary.candle_count:
            raise DatasetHashStreamError(
                f"series {scan.summary.symbol}/{scan.summary.timeframe} received more than "
                f"the summarized {scan.summary.candle_count} candles"
            )

        # Candle-level violations keep their precise accepted error type
        # (`DuplicateCandleError`, `OffGridCandleError`, ...); only
        # stream-shape and topology mismatches are `DatasetHashStreamError`.
        # Both derive from `HistoricalDatasetError`, so a caller that only
        # cares that pass 2 was rejected can catch the base class.
        tracker.add(candle)

        self._write(
            "C",
            canonical_timestamp(candle.open_time),
            _decimal(candle.open),
            _decimal(candle.high),
            _decimal(candle.low),
            _decimal(candle.close),
            _decimal(candle.volume),
        )

    def _tracker_count(self) -> int:
        assert self._tracker is not None
        return self._tracker._count  # noqa: SLF001 -- same-module collaborator

    def end_series(self) -> None:
        """Close the series and require the pass-2 stream to reproduce the
        pass-1 topology exactly.

        Count, first and last alone are insufficient: a stream such as
        `00:00, 00:30, 02:30, 03:00` shares all three with
        `00:00..03:00` yet is a different dataset. Re-deriving the full
        topology with the shared tracker and comparing segments and gaps
        rejects it.
        """
        self._require_active()
        scan = self._open_scan
        tracker = self._tracker
        if scan is None or tracker is None:
            raise DatasetHashStreamError("end_series called outside a series")

        observed = tracker.finish()
        summary = scan.summary
        if observed.summary != summary:
            raise DatasetHashStreamError(
                f"series {summary.symbol}/{summary.timeframe}: pass-2 summary "
                f"{observed.summary} does not match the pass-1 summary {summary}"
            )
        if observed.segments != scan.segments:
            raise DatasetHashStreamError(
                f"series {summary.symbol}/{summary.timeframe}: pass-2 segment topology "
                "does not match the pass-1 segments"
            )
        if observed.gaps != scan.gaps:
            raise DatasetHashStreamError(
                f"series {summary.symbol}/{summary.timeframe}: pass-2 gap topology "
                "does not match the pass-1 gaps"
            )

        self._write("ENDSERIES", summary.symbol, summary.timeframe)
        self._open_scan = None
        self._tracker = None
        self._next_series += 1

    def finalize(self) -> str:
        self._require_active()
        if self._open_scan is not None:
            raise DatasetHashStreamError("cannot finalize with an open series")
        if self._next_series != len(self._scans):
            raise DatasetHashStreamError(
                f"expected {len(self._scans)} series, received {self._next_series}"
            )
        self._write("END", str(len(self._scans)))
        self._finalized = self._digest.hexdigest()
        return self._finalized


def _decimal(value: Decimal) -> str:
    return canonical_decimal(value)


# --------------------------------------------------------------------------- #
# Manifest finalization
# --------------------------------------------------------------------------- #


def _build_manifest(
    scans: Iterable[DatasetSeriesScan],
    *,
    dataset_hash: str,
    provider_identity: str,
    window_start: datetime,
    window_end: datetime,
    allow_empty_series: bool,
) -> HistoricalDatasetManifest:
    """Shared manifest assembly. Not part of the public surface.

    Both the production finalizer and the synthetic builder funnel through
    here so there is exactly one reconciliation implementation; they differ
    only in how strictly the window, provider and series contents are
    constrained.
    """
    if provider_identity != DATASET_PROVIDER_IDENTITY:
        raise InvalidDatasetUniverseError(
            f"provider_identity must be {DATASET_PROVIDER_IDENTITY!r}, got {provider_identity!r}"
        )
    _require_utc(window_start, "window_start")
    _require_utc(window_end, "window_end")
    if window_start >= window_end:
        raise InvalidDatasetUniverseError(
            f"window_start ({window_start}) must precede window_end ({window_end})"
        )

    scan_list = list(scans)  # manifest metadata only -- never candles
    keys = [s.summary.key for s in scan_list]
    if len(set(keys)) != len(keys):
        raise IncompleteDatasetError("duplicate series supplied to the manifest")
    if set(keys) != set(CANONICAL_SERIES_KEYS):
        missing = sorted(set(CANONICAL_SERIES_KEYS) - set(keys), key=_canonical_sort_key)
        extra = sorted(set(keys) - set(CANONICAL_SERIES_KEYS), key=_canonical_sort_key)
        raise IncompleteDatasetError(
            f"a finalized dataset requires all {len(CANONICAL_SERIES_KEYS)} accepted series; "
            f"missing={[(k.symbol, k.timeframe) for k in missing]} "
            f"extra={[(k.symbol, k.timeframe) for k in extra]}"
        )

    for scan in scan_list:
        summary = scan.summary
        if summary.candle_count == 0 and not allow_empty_series:
            raise IncompleteDatasetError(
                f"series {summary.symbol}/{summary.timeframe} is empty; "
                "a wholly empty series is not a valid finalized dataset"
            )
        for boundary, label in (
            (summary.first_open_time, "first_open_time"),
            (summary.last_open_time, "last_open_time"),
        ):
            if boundary is not None and not (window_start <= boundary < window_end):
                raise CandleOutOfWindowError(
                    f"series {summary.symbol}/{summary.timeframe} {label} {boundary} "
                    f"lies outside the manifest window [{window_start}, {window_end})"
                )
        total = sum(segment.candle_count for segment in scan.segments)
        if total != summary.candle_count:
            raise IncompleteDatasetError(
                f"series {summary.symbol}/{summary.timeframe} segment candle counts "
                f"({total}) do not reconcile with the summary ({summary.candle_count})"
            )

        # Window-relative coverage. The scan alone cannot check this (it does
        # not carry its window), so the finalizer -- which does -- requires
        # every bar of the declared window to be either observed or recorded
        # as missing. This is what stops scans taken over some other, shorter
        # window from being finalized as a manifest for this one.
        key = summary.key
        expected_bars = (window_end - window_start) // key.interval
        accounted = summary.candle_count + sum(gap.missing_bar_count for gap in scan.gaps)
        if accounted != expected_bars:
            raise IncompleteDatasetError(
                f"series {summary.symbol}/{summary.timeframe} accounts for {accounted} of the "
                f"{expected_bars} bar(s) in [{window_start}, {window_end}); observed candles "
                "plus recorded gaps must cover the window exactly"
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


def finalize_manifest(
    scans: Iterable[DatasetSeriesScan],
    *,
    dataset_hash: str,
) -> HistoricalDatasetManifest:
    """Finalize the production A10 historical dataset manifest.

    D138 P1-1: this is the **only** production entry point, and it is
    deliberately unparameterized. The evaluation window, the provider
    identity and the 28-series universe are frozen protocol constants, so
    they are not arguments a caller can weaken; a manifest built over a
    convenient short window is not the accepted dataset. `dataset_hash` is
    required -- an unhashed manifest is not a finalized manifest.

    Requires every accepted series to be present and non-empty (§15).
    Tests that need a short synthetic window use
    `build_synthetic_manifest` instead, which can never be mistaken for
    this function at a call site.
    """
    return _build_manifest(
        scans,
        dataset_hash=dataset_hash,
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=FROZEN_WINDOW_START,
        window_end=FROZEN_WINDOW_END,
        allow_empty_series=False,
    )


def build_synthetic_manifest(
    scans: Iterable[DatasetSeriesScan],
    *,
    dataset_hash: str,
    window_start: datetime,
    window_end: datetime,
    provider_identity: str = DATASET_PROVIDER_IDENTITY,
    allow_empty_series: bool = True,
) -> HistoricalDatasetManifest:
    """Build a manifest over an arbitrary window, for tests and tooling only.

    This exists so offline tests can exercise manifest structure over a few
    hours of synthetic candles instead of three years. It is **not** a
    production path: a manifest produced here is not the accepted A10
    historical dataset, regardless of its contents. Production code calls
    `finalize_manifest`.
    """
    return _build_manifest(
        scans,
        dataset_hash=dataset_hash,
        provider_identity=provider_identity,
        window_start=window_start,
        window_end=window_end,
        allow_empty_series=allow_empty_series,
    )


def iter_canonical_series_keys() -> Iterator[DatasetSeriesKey]:
    """The 28 accepted series in canonical order."""
    yield from CANONICAL_SERIES_KEYS
