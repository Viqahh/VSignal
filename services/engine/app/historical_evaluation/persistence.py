"""A10B2B1 -- on-disk storage for the historical dataset.

This module owns **operational storage only**. The bytes it writes are a
storage format, not dataset identity: the authoritative identity remains
the accepted A10B2A canonical hash, recomputed from the candles on every
verification. Nothing here may shortcut that.

Two rules shape the whole module:

1. **Bounded memory.** An `M1` series is ~1.6 M candles, so a series is
   never materialized. Writes append one bounded provider page; reads are
   generators that yield one candle at a time.
2. **The checkpoint never leads the data.** Candle bytes are flushed and
   fsynced *before* the checkpoint that describes them is atomically
   replaced, so a crash can only ever leave an uncommitted tail to
   discard -- never a checkpoint pointing at bytes that were lost.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from app.market_data.models import MARKET, PROVIDER, Candle

from .dataset import (
    CANONICAL_SERIES_KEYS,
    DATASET_PROVIDER_IDENTITY,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
    DatasetSeriesKey,
    HistoricalDatasetHasher,
    HistoricalDatasetManifest,
    canonical_timestamp,
    finalize_manifest,
    scan_series,
)
from .domain import HISTORICAL_DATASET_VERSION
from .errors import PersistedDatasetError

__all__ = [
    "STORAGE_FORMAT_VERSION",
    "SeriesPaths",
    "SeriesState",
    "SeriesStatus",
    "encode_candle",
    "decode_candle",
    "init_snapshot",
    "read_snapshot",
    "series_paths",
    "read_series_state",
    "write_series_state",
    "append_page",
    "prepare_resume",
    "complete_series",
    "validate_complete_storage_state",
    "reconcile_complete_state_with_scan",
    "iter_persisted_series",
    "verify_persisted_dataset",
]

STORAGE_FORMAT_VERSION = 1

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

SNAPSHOT_FILENAME = "snapshot.json"
MANIFEST_FILENAME = "manifest.json"
CANDLES_FILENAME = "candles.ndjson"
PARTIAL_FILENAME = "candles.ndjson.partial"
STATE_FILENAME = "state.json"

IN_PROGRESS = "IN_PROGRESS"
COMPLETE = "COMPLETE"
SeriesStatus = str

#: Every field the accepted `Candle` carries. Fixed names, fixed set: a
#: record missing one, or carrying one we do not know, is rejected rather
#: than partially understood.
_RECORD_FIELDS = (
    "provider",
    "market",
    "symbol",
    "timeframe",
    "open_time",
    "close_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trade_count",
    "is_closed",
    "fetched_at",
)

_DECIMAL_FIELDS = ("open", "high", "low", "close", "volume", "quote_volume")
_TIME_FIELDS = ("open_time", "close_time", "fetched_at")


# --------------------------------------------------------------------------- #
# Candle record encoding
# --------------------------------------------------------------------------- #


def encode_candle(candle: Candle) -> str:
    """One candle as a single LF-terminated JSON line.

    Decimals are written with `str()` -- the accepted model's own JSON
    serializer -- so the exact value *and* its exponent survive the round
    trip. The hash canonicalizes decimals separately, which is why a
    trailing zero here can never change dataset identity.
    """
    record = {
        "provider": candle.provider,
        "market": candle.market,
        "symbol": candle.symbol,
        "timeframe": candle.timeframe,
        "open_time": canonical_timestamp(candle.open_time),
        "close_time": canonical_timestamp(candle.close_time),
        "open": str(candle.open),
        "high": str(candle.high),
        "low": str(candle.low),
        "close": str(candle.close),
        "volume": str(candle.volume),
        "quote_volume": str(candle.quote_volume),
        "trade_count": candle.trade_count,
        "is_closed": candle.is_closed,
        "fetched_at": canonical_timestamp(candle.fetched_at),
    }
    return json.dumps(record, separators=(",", ":"), sort_keys=True) + "\n"


def _parse_canonical_timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str):
        raise PersistedDatasetError(f"{field} is not a string: {value!r}")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise PersistedDatasetError(
            f"{field} is not a canonical A10 UTC timestamp: {value!r}"
        ) from exc
    # Round-tripping proves the stored spelling was itself canonical, so a
    # record cannot smuggle in a differently-formatted timestamp.
    if canonical_timestamp(parsed) != value:
        raise PersistedDatasetError(f"{field} is not canonically formatted: {value!r}")
    return parsed


def _parse_decimal(value: object, field: str) -> Decimal:
    if not isinstance(value, str):
        # A JSON number would have already lost precision by the time we
        # saw it, so only the string form is acceptable.
        raise PersistedDatasetError(f"{field} must be a decimal string, got {value!r}")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise PersistedDatasetError(f"{field} is not a valid decimal: {value!r}") from exc
    if not parsed.is_finite():
        raise PersistedDatasetError(f"{field} is not finite: {value!r}")
    return parsed


def decode_candle(line: str, *, symbol: str, timeframe: str) -> Candle:
    """Rebuild one candle from a persisted line, for the series it claims.

    Decoding is a storage check, not a dataset check: a record that passes
    here still goes through the accepted `validate_candle` and the A10B2A
    scanner afterwards.
    """
    try:
        record = json.loads(line)
    except ValueError as exc:
        raise PersistedDatasetError(f"persisted record is not valid JSON: {exc}") from exc
    if not isinstance(record, dict):
        raise PersistedDatasetError(
            f"persisted record is not an object: {type(record).__name__}"
        )

    keys = set(record)
    missing = sorted(set(_RECORD_FIELDS) - keys)
    unknown = sorted(keys - set(_RECORD_FIELDS))
    if missing or unknown:
        raise PersistedDatasetError(
            f"persisted record shape is wrong; missing={missing} unknown={unknown}"
        )

    if record["provider"] != PROVIDER or record["market"] != MARKET:
        raise PersistedDatasetError(
            f"persisted record has provider/market {record['provider']!r}/"
            f"{record['market']!r}, expected {PROVIDER!r}/{MARKET!r}"
        )
    if record["symbol"] != symbol or record["timeframe"] != timeframe:
        raise PersistedDatasetError(
            f"persisted record is {record['symbol']!r}/{record['timeframe']!r}, "
            f"but was read from the {symbol!r}/{timeframe!r} series"
        )

    trade_count = record["trade_count"]
    if isinstance(trade_count, bool) or not isinstance(trade_count, int):
        raise PersistedDatasetError(f"trade_count is not an integer: {trade_count!r}")
    is_closed = record["is_closed"]
    if not isinstance(is_closed, bool):
        raise PersistedDatasetError(f"is_closed is not a boolean: {is_closed!r}")

    times = {field: _parse_canonical_timestamp(record[field], field) for field in _TIME_FIELDS}
    decimals = {field: _parse_decimal(record[field], field) for field in _DECIMAL_FIELDS}

    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=times["open_time"],
        close_time=times["close_time"],
        trade_count=trade_count,
        is_closed=is_closed,
        fetched_at=times["fetched_at"],
        **decimals,
    )


# --------------------------------------------------------------------------- #
# Durable writes
# --------------------------------------------------------------------------- #


def _fsync_dir(path: Path) -> None:
    """Make a rename/create durable. Best effort: not every platform
    allows opening a directory, and a failure here must not lose data that
    is already fsynced in the file itself."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON so a reader sees either the old file or the whole new
    one -- never a half-written checkpoint."""
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"), sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    _fsync_dir(path.parent)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PersistedDatasetError(f"cannot read {path.name}: {exc}") from exc
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise PersistedDatasetError(f"{path.name} is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise PersistedDatasetError(f"{path.name} is not a JSON object")
    return payload


# --------------------------------------------------------------------------- #
# Snapshot metadata
# --------------------------------------------------------------------------- #


def _snapshot_payload() -> dict[str, Any]:
    return {
        "storage_format_version": STORAGE_FORMAT_VERSION,
        "dataset_version": HISTORICAL_DATASET_VERSION,
        "provider_identity": DATASET_PROVIDER_IDENTITY,
        "window_start": canonical_timestamp(FROZEN_WINDOW_START),
        "window_end": canonical_timestamp(FROZEN_WINDOW_END),
        "series": [[key.symbol, key.timeframe] for key in CANONICAL_SERIES_KEYS],
    }


def init_snapshot(root: Path) -> None:
    """Create the snapshot, or require an existing one to be compatible.

    A snapshot describing a different storage format, dataset version,
    provider, window or universe is not something to migrate silently --
    resuming into it would blend two incompatible datasets.
    """
    root.mkdir(parents=True, exist_ok=True)
    path = root / SNAPSHOT_FILENAME
    if path.exists():
        read_snapshot(root)
        return
    _write_json_atomic(path, _snapshot_payload())


def read_snapshot(root: Path) -> dict[str, Any]:
    path = root / SNAPSHOT_FILENAME
    if not path.exists():
        raise PersistedDatasetError("snapshot.json is missing")
    payload = _read_json(path)
    expected = _snapshot_payload()
    # `series` arrives from JSON as lists; compare like for like.
    payload_series = payload.get("series")
    if isinstance(payload_series, list):
        payload = {**payload, "series": [list(item) if isinstance(item, list) else item
                                         for item in payload_series]}
    if payload != expected:
        differing = sorted(
            field for field in expected if payload.get(field) != expected[field]
        ) or ["<unknown field>"]
        raise PersistedDatasetError(
            f"snapshot.json is incompatible with the frozen dataset contract; "
            f"differing: {differing}"
        )
    return payload


# --------------------------------------------------------------------------- #
# Per-series files and checkpoint
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class SeriesPaths:
    directory: Path
    partial: Path
    final: Path
    state: Path


def series_paths(root: Path, key: DatasetSeriesKey) -> SeriesPaths:
    directory = root / "series" / key.symbol / key.timeframe
    return SeriesPaths(
        directory=directory,
        partial=directory / PARTIAL_FILENAME,
        final=directory / CANDLES_FILENAME,
        state=directory / STATE_FILENAME,
    )


@dataclass(frozen=True)
class SeriesState:
    """Operational recovery state. Deliberately carries **no** dataset
    hash: a checkpoint can say where writing stopped, never what the data
    means."""

    symbol: str
    timeframe: str
    status: SeriesStatus
    next_request_start_ms: int
    committed_byte_offset: int
    committed_candle_count: int
    last_open_time: str | None

    def to_payload(self) -> dict[str, Any]:
        return {
            "storage_format_version": STORAGE_FORMAT_VERSION,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "status": self.status,
            "next_request_start_ms": self.next_request_start_ms,
            "committed_byte_offset": self.committed_byte_offset,
            "committed_candle_count": self.committed_candle_count,
            "last_open_time": self.last_open_time,
        }


def write_series_state(paths: SeriesPaths, state: SeriesState) -> None:
    paths.directory.mkdir(parents=True, exist_ok=True)
    _write_json_atomic(paths.state, state.to_payload())


def read_series_state(paths: SeriesPaths, key: DatasetSeriesKey) -> SeriesState | None:
    if not paths.state.exists():
        return None
    payload = _read_json(paths.state)
    if payload.get("storage_format_version") != STORAGE_FORMAT_VERSION:
        raise PersistedDatasetError(
            f"{key.symbol}/{key.timeframe}: unsupported storage_format_version "
            f"{payload.get('storage_format_version')!r}"
        )
    if payload.get("symbol") != key.symbol or payload.get("timeframe") != key.timeframe:
        raise PersistedDatasetError(
            f"checkpoint in {key.symbol}/{key.timeframe} describes "
            f"{payload.get('symbol')!r}/{payload.get('timeframe')!r}"
        )
    status = payload.get("status")
    if status not in (IN_PROGRESS, COMPLETE):
        raise PersistedDatasetError(
            f"{key.symbol}/{key.timeframe}: unknown checkpoint status {status!r}"
        )
    for field in ("next_request_start_ms", "committed_byte_offset", "committed_candle_count"):
        value = payload.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise PersistedDatasetError(
                f"{key.symbol}/{key.timeframe}: {field} is not a non-negative integer"
            )
    last_open_time = payload.get("last_open_time")
    if last_open_time is not None:
        if not isinstance(last_open_time, str):
            raise PersistedDatasetError(
                f"{key.symbol}/{key.timeframe}: last_open_time is not a string or null"
            )
        # Through the canonical parser, so a malformed or non-canonical
        # value raises PersistedDatasetError rather than a raw ValueError
        # -- and no timezone is silently normalized.
        _parse_canonical_timestamp(
            last_open_time, f"{key.symbol}/{key.timeframe} last_open_time"
        )
    return SeriesState(
        symbol=key.symbol,
        timeframe=key.timeframe,
        status=status,
        next_request_start_ms=payload["next_request_start_ms"],
        committed_byte_offset=payload["committed_byte_offset"],
        committed_candle_count=payload["committed_candle_count"],
        last_open_time=last_open_time,
    )


def append_page(
    paths: SeriesPaths,
    candles: list[Candle],
    state: SeriesState,
    *,
    next_request_start_ms: int,
) -> SeriesState:
    """Durably commit one page, then advance the checkpoint.

    Order is the whole point (§19): candle bytes are flushed and fsynced
    first, the new offset is measured from what is actually on disk, and
    only then is the checkpoint atomically replaced. A crash before that
    replacement leaves an uncommitted tail, which `prepare_resume`
    truncates -- so the page is refetched, never double-counted.
    """
    paths.directory.mkdir(parents=True, exist_ok=True)
    with paths.partial.open("a", encoding="utf-8") as handle:
        for candle in candles:
            handle.write(encode_candle(candle))
        handle.flush()
        os.fsync(handle.fileno())
        committed_byte_offset = handle.tell()

    last_open_time = (
        canonical_timestamp(candles[-1].open_time) if candles else state.last_open_time
    )
    advanced = SeriesState(
        symbol=state.symbol,
        timeframe=state.timeframe,
        status=IN_PROGRESS,
        next_request_start_ms=next_request_start_ms,
        committed_byte_offset=committed_byte_offset,
        committed_candle_count=state.committed_candle_count + len(candles),
        last_open_time=last_open_time,
    )
    write_series_state(paths, advanced)
    return advanced


def prepare_resume(paths: SeriesPaths, state: SeriesState) -> None:
    """Reconcile the candle file with its checkpoint before appending.

    Bytes beyond the committed offset were never acknowledged by a
    checkpoint, so they are an unvalidated crash tail and are discarded.
    Bytes *missing* below the offset are unrecoverable corruption, because
    the checkpoint promised durability we cannot honour.
    """
    if not paths.partial.exists():
        if state.committed_byte_offset == 0:
            return
        raise PersistedDatasetError(
            f"{state.symbol}/{state.timeframe}: checkpoint claims "
            f"{state.committed_byte_offset} committed bytes but the candle file is gone"
        )
    size = paths.partial.stat().st_size
    if size < state.committed_byte_offset:
        raise PersistedDatasetError(
            f"{state.symbol}/{state.timeframe}: candle file is {size} bytes but the "
            f"checkpoint claims {state.committed_byte_offset} committed -- data was lost"
        )
    if size > state.committed_byte_offset:
        with paths.partial.open("r+b") as handle:
            handle.truncate(state.committed_byte_offset)
            handle.flush()
            os.fsync(handle.fileno())


def complete_series(paths: SeriesPaths, state: SeriesState) -> SeriesState:
    """Publish the finished series, then mark it COMPLETE.

    The rename happens first so the durable candle file exists under its
    final name before any checkpoint claims completion; a crash in between
    is recovered by `resolve_completion_crash`.
    """
    if paths.partial.exists():
        os.replace(paths.partial, paths.final)
        _fsync_dir(paths.directory)
    completed = SeriesState(
        symbol=state.symbol,
        timeframe=state.timeframe,
        status=COMPLETE,
        next_request_start_ms=state.next_request_start_ms,
        committed_byte_offset=state.committed_byte_offset,
        committed_candle_count=state.committed_candle_count,
        last_open_time=state.last_open_time,
    )
    write_series_state(paths, completed)
    return completed


def validate_complete_storage_state(
    paths: SeriesPaths, state: SeriesState, *, window_end: datetime
) -> None:
    """The cheap half of the completion proof: storage and checkpoint.

    D146 P1-1: `status == COMPLETE` alone is not evidence of completion.
    Because the accepted dataset allows genuine leading, interior and
    trailing gaps, a series abandoned halfway looks exactly like a series
    whose market simply had no candles -- unless completion also proves
    the traversal actually reached the end of the window and that the
    file on disk is the one the checkpoint describes.

    Exact equality on the end cursor is deliberate: a cursor short of the
    end means the rest of the window was never requested, and a cursor
    past it means the checkpoint is describing a window this dataset does
    not have.
    """
    where = f"{state.symbol}/{state.timeframe}"
    if state.status != COMPLETE:
        raise PersistedDatasetError(f"{where}: expected a COMPLETE checkpoint")

    end_ms = int((window_end - _EPOCH).total_seconds() * 1000)
    if state.next_request_start_ms != end_ms:
        raise PersistedDatasetError(
            f"{where}: COMPLETE checkpoint stops at {state.next_request_start_ms} but the "
            f"window ends at {end_ms}; acquisition did not traverse the whole window"
        )
    if not paths.final.exists():
        raise PersistedDatasetError(f"{where}: COMPLETE but the candle file is missing")
    if paths.partial.exists():
        raise PersistedDatasetError(
            f"{where}: COMPLETE but a partial candle file is still present"
        )
    size = paths.final.stat().st_size
    if size != state.committed_byte_offset:
        raise PersistedDatasetError(
            f"{where}: candle file is {size} bytes but the checkpoint committed "
            f"{state.committed_byte_offset}"
        )
    if state.committed_candle_count == 0 and state.last_open_time is not None:
        raise PersistedDatasetError(
            f"{where}: an empty series must record a null last_open_time"
        )
    if state.committed_candle_count > 0 and state.last_open_time is None:
        raise PersistedDatasetError(
            f"{where}: a non-empty series must record its last_open_time"
        )


def reconcile_complete_state_with_scan(state: SeriesState, scan) -> None:
    """The other half: the checkpoint must agree with the stream itself.

    Pass 1 has now actually read the candles, so the counts and the last
    open time it derived are compared against what the checkpoint claimed.
    Neither layer excuses the other -- a plausible checkpoint over a
    truncated file and a valid file under an impossible checkpoint are
    both rejected.
    """
    where = f"{state.symbol}/{state.timeframe}"
    summary = scan.summary
    if summary.candle_count != state.committed_candle_count:
        raise PersistedDatasetError(
            f"{where}: the stream holds {summary.candle_count} candle(s) but the "
            f"checkpoint committed {state.committed_candle_count}"
        )
    expected_last = (
        canonical_timestamp(summary.last_open_time) if summary.last_open_time else None
    )
    if state.last_open_time != expected_last:
        raise PersistedDatasetError(
            f"{where}: checkpoint last_open_time {state.last_open_time!r} does not match "
            f"the stream's {expected_last!r}"
        )


def resolve_completion_crash(
    paths: SeriesPaths, state: SeriesState, *, window_end: datetime
) -> SeriesState | None:
    """Finish a COMPLETE transition that crashed after the rename.

    Deliberately narrow: only when the checkpoint has *exactly* reached
    the window end, the final file exists at exactly the committed size,
    and no partial file remains. Anything else is left to the normal
    resume path rather than guessed at.
    """
    end_ms = int((window_end - _EPOCH).total_seconds() * 1000)
    if state.next_request_start_ms != end_ms:
        return None
    if paths.partial.exists() or not paths.final.exists():
        return None
    if paths.final.stat().st_size != state.committed_byte_offset:
        return None
    return complete_series(paths, state)


# --------------------------------------------------------------------------- #
# Streaming reads
# --------------------------------------------------------------------------- #


def iter_persisted_series(root: Path, key: DatasetSeriesKey) -> Iterator[Candle]:
    """Stream one persisted series, one candle at a time.

    A generator on purpose: an `M1` series is ~1.6 M candles, and both
    verification passes read it whole without it ever existing in memory
    as a collection.
    """
    paths = series_paths(root, key)
    if not paths.final.exists():
        raise PersistedDatasetError(
            f"{key.symbol}/{key.timeframe}: no completed candle file"
        )
    with paths.final.open("r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.endswith("\n"):
                raise PersistedDatasetError(
                    f"{key.symbol}/{key.timeframe} line {number}: file ends without a newline"
                )
            stripped = line.strip()
            if not stripped:
                raise PersistedDatasetError(
                    f"{key.symbol}/{key.timeframe} line {number}: blank record"
                )
            try:
                yield decode_candle(stripped, symbol=key.symbol, timeframe=key.timeframe)
            except PersistedDatasetError as exc:
                raise PersistedDatasetError(
                    f"{key.symbol}/{key.timeframe} line {number}: {exc}"
                ) from exc


# --------------------------------------------------------------------------- #
# Two-pass verification
# --------------------------------------------------------------------------- #


def _manifest_payload(manifest: HistoricalDatasetManifest) -> dict[str, Any]:
    """The sidecar's contents. The pass-two seal is deliberately absent:
    it is the evidence that a real hasher run happened, and a file can
    never be that evidence."""
    return {
        "storage_format_version": STORAGE_FORMAT_VERSION,
        "dataset_version": manifest.dataset_version,
        "provider_identity": manifest.provider_identity,
        "window_start": canonical_timestamp(manifest.window_start),
        "window_end": canonical_timestamp(manifest.window_end),
        "dataset_hash": manifest.dataset_hash,
        "series_summaries": [
            {
                "symbol": summary.symbol,
                "timeframe": summary.timeframe,
                "candle_count": summary.candle_count,
                "first_open_time": canonical_timestamp(summary.first_open_time)
                if summary.first_open_time
                else None,
                "last_open_time": canonical_timestamp(summary.last_open_time)
                if summary.last_open_time
                else None,
                "segment_count": summary.segment_count,
            }
            for summary in manifest.series_summaries
        ],
        "gaps": [
            {
                "symbol": gap.symbol,
                "timeframe": gap.timeframe,
                "expected_open_time": canonical_timestamp(gap.expected_open_time),
                "missing_bar_count": gap.missing_bar_count,
            }
            for gap in manifest.gaps
        ],
        "segments": [
            {
                "symbol": segment.symbol,
                "timeframe": segment.timeframe,
                "segment_index": segment.segment_index,
                "first_open_time": canonical_timestamp(segment.first_open_time),
                "last_open_time": canonical_timestamp(segment.last_open_time),
                "candle_count": segment.candle_count,
            }
            for segment in manifest.segments
        ],
    }


def verify_persisted_dataset(root: Path) -> HistoricalDatasetManifest:
    """Verify the persisted dataset and return its manifest.

    The only trusted result is the in-memory
    `HistoricalDatasetManifest` produced here. Both passes stream from
    disk; the sidecar is written afterwards and, if one already exists, is
    compared against what was just verified -- it reports evidence and can
    never create it.
    """
    read_snapshot(root)

    # Pass 1: prove each series is genuinely complete, then derive its
    # topology -- retaining metadata only. Both the storage invariants and
    # the stream reconciliation must hold for all 28 before pass 2 starts,
    # so an impossible checkpoint can never reach the hasher.
    scans = []
    for key in CANONICAL_SERIES_KEYS:
        paths = series_paths(root, key)
        state = read_series_state(paths, key)
        if state is None:
            raise PersistedDatasetError(
                f"{key.symbol}/{key.timeframe} has no checkpoint; the dataset is unfinished"
            )
        validate_complete_storage_state(paths, state, window_end=FROZEN_WINDOW_END)
        scan = scan_series(
            iter_persisted_series(root, key),
            symbol=key.symbol,
            timeframe=key.timeframe,
            window_start=FROZEN_WINDOW_START,
            window_end=FROZEN_WINDOW_END,
        )
        reconcile_complete_state_with_scan(state, scan)
        scans.append(scan)

    # Pass 2: re-read every candle, re-validate it, and hash it.
    hasher = HistoricalDatasetHasher(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=FROZEN_WINDOW_START,
        window_end=FROZEN_WINDOW_END,
        series_scans=scans,
    )
    for scan in scans:
        key = scan.summary.key
        hasher.begin_series(scan)
        for candle in iter_persisted_series(root, key):
            hasher.add_candle(candle)
        hasher.end_series()
    hasher.finalize()
    manifest = finalize_manifest(hasher)

    payload = _manifest_payload(manifest)
    manifest_path = root / MANIFEST_FILENAME
    if manifest_path.exists():
        existing = _read_json(manifest_path)
        if json.dumps(existing, sort_keys=True) != json.dumps(payload, sort_keys=True):
            raise PersistedDatasetError(
                "manifest.json disagrees with the dataset just verified from the "
                "candle files; the sidecar was edited or the candles changed"
            )
    else:
        _write_json_atomic(manifest_path, payload)
    return manifest
