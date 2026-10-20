"""A10B3C cross-asset component for ``historical-dataset-v0.2``.

This is deliberately a sibling of the accepted crypto-v0.1 dataset core.
The crypto files and hash protocol remain untouched; the composite binds that
immutable evidence by version and hash instead of copying it.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import MappingProxyType
from typing import Any

from app.backtest.canonical import canonical_decimal
from app.cross_asset.providers import CrossAssetProviderId
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .dataset import FROZEN_WINDOW_END, FROZEN_WINDOW_START
from .errors import PersistedDatasetError
from .multimarket import (
    ACCEPTED_CRYPTO_DATASET_HASH,
    PROPOSED_MULTI_MARKET_DATASET_VERSION,
    REPLAY_ELIGIBLE_CROSS_ASSET_CELLS,
    SEALED_CROSS_ASSET_CELLS,
    HistoricalAssetClass,
)
from .sessions import (
    HISTORICAL_SESSION_POLICY_VERSION,
    SessionExpectation,
    SessionFamily,
    historical_session_expectation,
)

__all__ = [
    "A10B3B_EVIDENCE_VERSION",
    "CROSS_ASSET_COMPONENT_VERSION",
    "CROSS_ASSET_REPLAY_KEYS",
    "CROSS_ASSET_SERIES_KEYS",
    "SESSION_POLICY_VERSION",
    "CrossAssetDatasetBar",
    "CrossAssetGap",
    "CrossAssetSeriesKey",
    "CrossAssetSeriesSummary",
    "CrossAssetSeriesState",
    "append_cross_asset_page",
    "complete_cross_asset_series",
    "decode_cross_asset_bar",
    "encode_cross_asset_bar",
    "historical_replay_cells",
    "init_cross_asset_snapshot",
    "is_expected_session_key",
    "iter_cross_asset_series",
    "prepare_cross_asset_resume",
    "read_cross_asset_state",
    "seal_composite_manifest",
    "series_paths",
    "twelve_data_exchange_timezone",
    "verify_composite_manifest",
    "verify_cross_asset_series",
    "write_json_atomic",
    "write_cross_asset_state",
]

CROSS_ASSET_COMPONENT_VERSION = "historical-cross-asset-component-v0.1"
SESSION_POLICY_VERSION = HISTORICAL_SESSION_POLICY_VERSION
A10B3B_EVIDENCE_VERSION = "A10B3B"
STORAGE_FORMAT_VERSION = 1
_PREVIOUS_SESSION_POLICY_VERSION = "a10-cross-asset-session-policy-v0.1"

_FX = ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD")
#: The sealed subset, owned by `multimarket` so eligibility has one source.
_INCLUDED = SEALED_CROSS_ASSET_CELLS
_PROVIDER = {
    **{instrument: CrossAssetProviderId.TWELVE_DATA for instrument in (*_FX, "XAUUSD")},
    "SPX": CrossAssetProviderId.FMP,
    "DJI": CrossAssetProviderId.FMP,
}
_ASSET_CLASS = {
    **{instrument: HistoricalAssetClass.FOREX for instrument in _FX},
    "XAUUSD": HistoricalAssetClass.METAL,
    "SPX": HistoricalAssetClass.INDEX,
    "DJI": HistoricalAssetClass.INDEX,
}


@dataclass(frozen=True, order=True)
class CrossAssetSeriesKey:
    instrument: str
    timeframe: str

    def __post_init__(self) -> None:
        if self.instrument not in _INCLUDED or self.timeframe not in _INCLUDED[self.instrument]:
            raise ValueError(
                f"{self.instrument}/{self.timeframe} is outside the sealed A10B3C subset"
            )

    @property
    def provider(self) -> CrossAssetProviderId:
        return _PROVIDER[self.instrument]

    @property
    def asset_class(self) -> HistoricalAssetClass:
        return _ASSET_CLASS[self.instrument]

    @property
    def interval(self) -> timedelta:
        return timedelta(seconds=TIMEFRAME_SECONDS_V2[self.timeframe])


CROSS_ASSET_SERIES_KEYS = tuple(
    sorted(
        (
            CrossAssetSeriesKey(instrument, timeframe)
            for instrument, timeframes in _INCLUDED.items()
            for timeframe in timeframes
        ),
        key=lambda item: (item.instrument, TIMEFRAME_SECONDS_V2[item.timeframe]),
    )
)
assert len(CROSS_ASSET_SERIES_KEYS) == 31

#: The production historical-**replay** base cells: 29. Same keys, same
#: order, a narrower set. ``CROSS_ASSET_SERIES_KEYS`` stays the storage and
#: verification authority over all 31 sealed series -- a replay downgrade
#: must never make a sealed series unreadable or unverifiable. Derived from
#: the one eligibility registry in ``multimarket``; B5 never slices this
#: tuple by hand.
CROSS_ASSET_REPLAY_KEYS = tuple(
    key
    for key in CROSS_ASSET_SERIES_KEYS
    if key.timeframe in REPLAY_ELIGIBLE_CROSS_ASSET_CELLS[key.instrument]
)
assert len(CROSS_ASSET_REPLAY_KEYS) == 29
_EXCLUDED_H4_SERIES = tuple((instrument, "H4") for instrument in (*_FX, "XAUUSD"))
_TWELVE_DATA_EXCHANGE_TIMEZONES: Mapping[str, str] = MappingProxyType(
    {instrument: "Australia/Sydney" for instrument in (*_FX, "XAUUSD")}
)


def twelve_data_exchange_timezone(key: CrossAssetSeriesKey) -> str:
    """Return the independently evidenced exchange timezone for one TD series."""
    if key.provider is not CrossAssetProviderId.TWELVE_DATA:
        raise ValueError("series is not provided by Twelve Data")
    return _TWELVE_DATA_EXCHANGE_TIMEZONES[key.instrument]


def _is_intraday_grid_key(series: CrossAssetSeriesKey, key: datetime) -> bool:
    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[series.timeframe])
    return not (key - FROZEN_WINDOW_START) % interval


def _canonical_key(value: date | datetime) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() != timedelta(0):
            raise ValueError("intraday keys must be timezone-aware UTC")
        return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError("observation key must be a date or datetime")


def _parse_key(raw: object, timeframe: str) -> date | datetime:
    if not isinstance(raw, str):
        raise PersistedDatasetError("observation key must be a string")
    try:
        if timeframe == "D1":
            if "T" in raw:
                raise ValueError
            value: date | datetime = date.fromisoformat(raw)
        else:
            value = datetime.strptime(raw, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise PersistedDatasetError("observation key is not canonical") from exc
    if _canonical_key(value) != raw:
        raise PersistedDatasetError("observation key is not canonical")
    return value


@dataclass(frozen=True)
class CrossAssetDatasetBar:
    provider: CrossAssetProviderId
    instrument: str
    asset_class: HistoricalAssetClass
    timeframe: str
    key: date | datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: None = None

    def __post_init__(self) -> None:
        series = CrossAssetSeriesKey(self.instrument, self.timeframe)
        if self.provider is not series.provider or self.asset_class is not series.asset_class:
            raise ValueError("bar provider/asset class contradicts its canonical series")
        if self.timeframe == "D1":
            if isinstance(self.key, datetime) or not isinstance(self.key, date):
                raise TypeError("D1 bars must retain genuine date keys")
            if not (FROZEN_WINDOW_START.date() <= self.key < FROZEN_WINDOW_END.date()):
                raise ValueError("D1 key is outside the evaluation window")
        else:
            if not isinstance(self.key, datetime):
                raise TypeError("intraday bars require UTC datetime keys")
            _canonical_key(self.key)
            if not (FROZEN_WINDOW_START <= self.key < FROZEN_WINDOW_END):
                raise ValueError("intraday key is outside the evaluation window")
            if not _is_intraday_grid_key(series, self.key):
                raise ValueError(f"key is off the {self.timeframe} provider grid")
        for name in ("open", "high", "low", "close"):
            value = getattr(self, name)
            if not isinstance(value, Decimal) or not value.is_finite():
                raise ValueError(f"{name} must be a finite Decimal")
        if self.high < self.low or not self.low <= self.open <= self.high:
            raise ValueError("invalid OHLC relation")
        if not self.low <= self.close <= self.high:
            raise ValueError("invalid OHLC relation")
        if self.volume is not None:
            raise ValueError("cross-asset historical volume must remain absent")


def _record(bar: CrossAssetDatasetBar) -> dict[str, object]:
    return {
        "asset_class": bar.asset_class.value,
        "close": str(bar.close),
        "high": str(bar.high),
        "instrument": bar.instrument,
        "key": _canonical_key(bar.key),
        "low": str(bar.low),
        "open": str(bar.open),
        "provider": bar.provider.value,
        "timeframe": bar.timeframe,
        "volume": None,
    }


def encode_cross_asset_bar(bar: CrossAssetDatasetBar) -> str:
    return json.dumps(_record(bar), separators=(",", ":"), sort_keys=True) + "\n"


def decode_cross_asset_bar(line: str, key: CrossAssetSeriesKey) -> CrossAssetDatasetBar:
    try:
        record = json.loads(line)
    except ValueError as exc:
        raise PersistedDatasetError("cross-asset record is not valid JSON") from exc
    expected = {"provider", "instrument", "asset_class", "timeframe", "key",
                "open", "high", "low", "close", "volume"}
    if not isinstance(record, dict) or set(record) != expected:
        raise PersistedDatasetError("cross-asset record shape is not canonical")
    if record["volume"] is not None:
        raise PersistedDatasetError("cross-asset record fabricated volume")
    try:
        prices = {
            name: Decimal(record[name])
            for name in ("open", "high", "low", "close")
            if isinstance(record[name], str)
        }
        if len(prices) != 4:
            raise InvalidOperation
        bar = CrossAssetDatasetBar(
            provider=CrossAssetProviderId(record["provider"]),
            instrument=record["instrument"],
            asset_class=HistoricalAssetClass(record["asset_class"]),
            timeframe=record["timeframe"],
            key=_parse_key(record["key"], key.timeframe),
            **prices,
        )
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PersistedDatasetError("cross-asset record failed canonical validation") from exc
    if (bar.instrument, bar.timeframe) != (key.instrument, key.timeframe):
        raise PersistedDatasetError("cross-asset record belongs to a different series")
    return bar


@dataclass(frozen=True)
class CrossAssetGap:
    first_key: str
    last_key: str
    missing_count: int


@dataclass(frozen=True)
class CrossAssetSeriesSummary:
    provider: str
    instrument: str
    asset_class: str
    timeframe: str
    session_policy: str
    candle_count: int
    expected_session_count: int
    first_key: str
    last_key: str
    gap_count: int
    gaps: tuple[CrossAssetGap, ...]
    series_hash: str


def is_expected_session_key(
    series: CrossAssetSeriesKey, candidate: date | datetime
) -> bool:
    """Dataset **completeness**: could this provider have labelled a bar here?

    The single source for the B3C evidence question, and the predicate the
    sealed gap metadata was recorded with. It is deliberately *not* the
    replay-continuity question -- "does absence here break causal feature
    continuity and withhold NEXT_BAR_OPEN?" -- which A10B4 owns in
    ``replay.is_replay_expected_key``. The two answers differ for Twelve
    Data FX D1 and must not be conflated; this function and its results are
    unchanged by that distinction.

    OTC intraday is deliberately conservative: Saturday is the only asserted
    weekly closure. Sunday rollover and weekday provider closures are not
    guessed; absent keys there become gaps. Twelve Data FX D1 uses genuine
    exchange-local date labels and genuine Saturday labels do occur, so it
    expects every calendar date and absent dates become completeness gaps.
    Index D1 uses the frozen NYSE calendar; early-close dates remain
    expected sessions because a D1 bar still exists.
    """
    if series.timeframe == "D1":
        if not isinstance(candidate, date) or isinstance(candidate, datetime):
            raise TypeError("D1 session keys must be dates")
        if series.asset_class is not HistoricalAssetClass.INDEX:
            return True
        return (
            historical_session_expectation(
                family=SessionFamily.CASH_INDEX_EXCHANGE, timeframe="D1", key=candidate
            )
            is SessionExpectation.EXPECTED_BAR
        )
    if not isinstance(candidate, datetime):
        raise TypeError("intraday session keys must be UTC datetimes")
    return _is_intraday_grid_key(series, candidate) and (
        historical_session_expectation(
            family=SessionFamily.OTC_WEEKDAY,
            timeframe=series.timeframe,
            key=candidate,
        )
        is SessionExpectation.EXPECTED_BAR
    )


def _expected_keys(key: CrossAssetSeriesKey) -> Iterator[date | datetime]:
    """Yield every expected key in the frozen window, in order."""
    if key.timeframe == "D1":
        current = FROZEN_WINDOW_START.date()
        end = FROZEN_WINDOW_END.date()
        while current < end:
            if is_expected_session_key(key, current):
                yield current
            current += timedelta(days=1)
        return

    current_dt = FROZEN_WINDOW_START
    step = timedelta(hours=1) if key.timeframe == "H4" else key.interval
    while current_dt < FROZEN_WINDOW_END:
        if is_expected_session_key(key, current_dt):
            yield current_dt
        current_dt += step


def _series_hash(key: CrossAssetSeriesKey, bars: Iterator[CrossAssetDatasetBar]) -> str:
    digest = hashlib.sha256()
    digest.update(f"{CROSS_ASSET_COMPONENT_VERSION}\n".encode())
    digest.update(
        f"SERIES\t{key.provider.value}\t{key.instrument}\t{key.asset_class.value}\t"
        f"{key.timeframe}\t{SESSION_POLICY_VERSION}\n".encode()
    )
    for bar in bars:
        digest.update(
            (
                f"BAR\t{_canonical_key(bar.key)}\t{canonical_decimal(bar.open)}\t"
                f"{canonical_decimal(bar.high)}\t{canonical_decimal(bar.low)}\t"
                f"{canonical_decimal(bar.close)}\tNULL\n"
            ).encode()
        )
    return digest.hexdigest()


@dataclass(frozen=True)
class CrossAssetSeriesPaths:
    directory: Path
    partial: Path
    final: Path
    state: Path


def series_paths(root: Path, key: CrossAssetSeriesKey) -> CrossAssetSeriesPaths:
    directory = root / "series" / key.instrument / key.timeframe
    return CrossAssetSeriesPaths(
        directory=directory,
        partial=directory / "bars.ndjson.partial",
        final=directory / "bars.ndjson",
        state=directory / "state.json",
    )


@dataclass(frozen=True)
class CrossAssetSeriesState:
    instrument: str
    timeframe: str
    status: str
    next_window_start: str
    committed_byte_offset: int
    committed_candle_count: int
    request_count: int
    last_record: dict[str, object] | None


def _fsync_dir(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"), sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    _fsync_dir(path.parent)


def _state_payload(state: CrossAssetSeriesState) -> dict[str, object]:
    return asdict(state)


def write_cross_asset_state(paths: CrossAssetSeriesPaths, state: CrossAssetSeriesState) -> None:
    write_json_atomic(paths.state, _state_payload(state))


def read_cross_asset_state(
    paths: CrossAssetSeriesPaths, key: CrossAssetSeriesKey
) -> CrossAssetSeriesState | None:
    if not paths.state.exists():
        return None
    try:
        payload = json.loads(paths.state.read_text(encoding="utf-8"))
        state = CrossAssetSeriesState(**payload)
    except (OSError, TypeError, ValueError) as exc:
        raise PersistedDatasetError("cross-asset checkpoint is invalid") from exc
    if (state.instrument, state.timeframe) != (key.instrument, key.timeframe):
        raise PersistedDatasetError("cross-asset checkpoint belongs to another series")
    if state.status not in {"IN_PROGRESS", "COMPLETE"}:
        raise PersistedDatasetError("cross-asset checkpoint status is invalid")
    if min(state.committed_byte_offset, state.committed_candle_count, state.request_count) < 0:
        raise PersistedDatasetError("cross-asset checkpoint has negative counters")
    return state


def prepare_cross_asset_resume(paths: CrossAssetSeriesPaths, state: CrossAssetSeriesState) -> None:
    paths.directory.mkdir(parents=True, exist_ok=True)
    if paths.final.exists():
        if state.status == "COMPLETE" and paths.final.stat().st_size == state.committed_byte_offset:
            return
        raise PersistedDatasetError("final series exists before a valid COMPLETE checkpoint")
    if not paths.partial.exists():
        if state.committed_byte_offset:
            raise PersistedDatasetError("committed cross-asset bytes are missing")
        paths.partial.touch()
    size = paths.partial.stat().st_size
    if size < state.committed_byte_offset:
        raise PersistedDatasetError("cross-asset committed data was lost")
    if size > state.committed_byte_offset:
        with paths.partial.open("r+b") as handle:
            handle.truncate(state.committed_byte_offset)
            handle.flush()
            os.fsync(handle.fileno())


def append_cross_asset_page(
    paths: CrossAssetSeriesPaths,
    bars: list[CrossAssetDatasetBar],
    state: CrossAssetSeriesState,
    *,
    next_window_start: str,
) -> CrossAssetSeriesState:
    if state.status != "IN_PROGRESS":
        raise PersistedDatasetError("cannot append to a complete series")
    prepare_cross_asset_resume(paths, state)
    previous = state.last_record
    kept: list[CrossAssetDatasetBar] = []
    for index, bar in enumerate(bars):
        record = _record(bar)
        if previous is not None:
            prior_key = str(previous["key"])
            current_key = str(record["key"])
            if current_key < prior_key:
                raise PersistedDatasetError("provider page moved backwards")
            if current_key == prior_key:
                if index != 0 or state.last_record is None:
                    raise PersistedDatasetError("provider page contains duplicate observations")
                if record != previous:
                    raise PersistedDatasetError("shared boundary contains conflicting OHLC")
                continue
        kept.append(bar)
        previous = record
    with paths.partial.open("a", encoding="utf-8", newline="") as handle:
        for bar in kept:
            handle.write(encode_cross_asset_bar(bar))
        handle.flush()
        os.fsync(handle.fileno())
    updated = CrossAssetSeriesState(
        instrument=state.instrument,
        timeframe=state.timeframe,
        status="IN_PROGRESS",
        next_window_start=next_window_start,
        committed_byte_offset=paths.partial.stat().st_size,
        committed_candle_count=state.committed_candle_count + len(kept),
        request_count=state.request_count + 1,
        last_record=previous,
    )
    write_cross_asset_state(paths, updated)
    return updated


def complete_cross_asset_series(
    paths: CrossAssetSeriesPaths, state: CrossAssetSeriesState
) -> CrossAssetSeriesState:
    prepare_cross_asset_resume(paths, state)
    os.replace(paths.partial, paths.final)
    _fsync_dir(paths.directory)
    complete = CrossAssetSeriesState(**{**asdict(state), "status": "COMPLETE"})
    write_cross_asset_state(paths, complete)
    return complete


def init_cross_asset_snapshot(root: Path) -> None:
    payload = {
        "component_version": CROSS_ASSET_COMPONENT_VERSION,
        "storage_format_version": STORAGE_FORMAT_VERSION,
        "window_start": FROZEN_WINDOW_START.isoformat(),
        "window_end": FROZEN_WINDOW_END.isoformat(),
        "session_policy": SESSION_POLICY_VERSION,
        "preflight_evidence": A10B3B_EVIDENCE_VERSION,
        "series": [[key.instrument, key.timeframe] for key in CROSS_ASSET_SERIES_KEYS],
    }
    path = root / "snapshot.json"
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PersistedDatasetError("cross-asset snapshot is invalid") from exc
        legacy = {
            **payload,
            "series": sorted(
                [*payload["series"], *[list(cell) for cell in _EXCLUDED_H4_SERIES]],
                key=lambda cell: (cell[0], TIMEFRAME_SECONDS_V2[cell[1]]),
            ),
        }
        if existing == legacy:
            write_json_atomic(path, payload)
            return
        previous_policy = {
            **payload,
            "session_policy": _PREVIOUS_SESSION_POLICY_VERSION,
        }
        if existing == previous_policy:
            write_json_atomic(path, payload)
            return
        if existing != payload:
            raise PersistedDatasetError("cross-asset snapshot contradicts the frozen contract")
        return
    root.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, payload)


def iter_cross_asset_series(
    root: Path, key: CrossAssetSeriesKey
) -> Iterator[CrossAssetDatasetBar]:
    paths = series_paths(root, key)
    state = read_cross_asset_state(paths, key)
    if state is None or state.status != "COMPLETE" or not paths.final.exists():
        raise PersistedDatasetError(f"{key.instrument}/{key.timeframe} is not complete")
    if paths.final.stat().st_size != state.committed_byte_offset:
        raise PersistedDatasetError("complete cross-asset file size contradicts checkpoint")
    with paths.final.open(encoding="utf-8") as handle:
        for line in handle:
            yield decode_cross_asset_bar(line, key)


def verify_cross_asset_series(root: Path, key: CrossAssetSeriesKey) -> CrossAssetSeriesSummary:
    """Provider-free O(1)-memory verification and canonical hashing."""
    observed = iter_cross_asset_series(root, key)
    expected = _expected_keys(key)
    current_expected = next(expected, None)
    previous: date | datetime | None = None
    first: date | datetime | None = None
    last: date | datetime | None = None
    count = 0
    expected_count = 0
    gaps: list[CrossAssetGap] = []
    gap_first: date | datetime | None = None
    gap_last: date | datetime | None = None
    gap_count = 0

    def add_gap(missing: date | datetime) -> None:
        nonlocal gap_first, gap_last, gap_count
        if gap_first is None:
            gap_first = missing
        gap_last = missing
        gap_count += 1

    def close_gap() -> None:
        nonlocal gap_first, gap_last, gap_count
        if gap_first is not None and gap_last is not None:
            gaps.append(
                CrossAssetGap(
                    _canonical_key(gap_first), _canonical_key(gap_last), gap_count
                )
            )
        gap_first = gap_last = None
        gap_count = 0

    for bar in observed:
        if previous is not None and bar.key <= previous:
            raise PersistedDatasetError("cross-asset observations are not ascending and unique")
        previous = bar.key
        while current_expected is not None and current_expected < bar.key:
            expected_count += 1
            add_gap(current_expected)
            current_expected = next(expected, None)
        if current_expected != bar.key:
            raise PersistedDatasetError("observation lies in a frozen market closure")
        expected_count += 1
        close_gap()
        current_expected = next(expected, None)
        first = first or bar.key
        last = bar.key
        count += 1
    while current_expected is not None:
        expected_count += 1
        add_gap(current_expected)
        current_expected = next(expected, None)
    close_gap()
    if count == 0 or first is None or last is None:
        raise PersistedDatasetError(f"{key.instrument}/{key.timeframe} is empty")
    if count + sum(gap.missing_count for gap in gaps) != expected_count:
        raise PersistedDatasetError("cross-asset gap accounting is incomplete")
    state = read_cross_asset_state(series_paths(root, key), key)
    if state is None or state.committed_candle_count != count:
        raise PersistedDatasetError("verified count contradicts checkpoint")
    return CrossAssetSeriesSummary(
        provider=key.provider.value,
        instrument=key.instrument,
        asset_class=key.asset_class.value,
        timeframe=key.timeframe,
        session_policy=SESSION_POLICY_VERSION,
        candle_count=count,
        expected_session_count=expected_count,
        first_key=_canonical_key(first),
        last_key=_canonical_key(last),
        gap_count=sum(gap.missing_count for gap in gaps),
        gaps=tuple(gaps),
        series_hash=_series_hash(key, iter_cross_asset_series(root, key)),
    )


def _summary_payload(summary: CrossAssetSeriesSummary) -> dict[str, object]:
    payload = asdict(summary)
    payload["gaps"] = [asdict(gap) for gap in summary.gaps]
    return payload


def _composite_payload(summaries: tuple[CrossAssetSeriesSummary, ...]) -> dict[str, object]:
    return {
        "dataset_version": PROPOSED_MULTI_MARKET_DATASET_VERSION,
        "window_start": FROZEN_WINDOW_START.isoformat(),
        "window_end": FROZEN_WINDOW_END.isoformat(),
        "crypto_reference": {
            "dataset_version": "historical-dataset-v0.1",
            "dataset_hash": ACCEPTED_CRYPTO_DATASET_HASH,
        },
        "cross_asset_component_version": CROSS_ASSET_COMPONENT_VERSION,
        "session_policy": SESSION_POLICY_VERSION,
        "preflight_evidence": A10B3B_EVIDENCE_VERSION,
        "acquisition_provenance": "provider APIs; deterministic bounded windows",
        "series": [_summary_payload(summary) for summary in summaries],
    }


def _composite_hash(payload: dict[str, object]) -> str:
    canonical = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def seal_composite_manifest(root: Path, *, crypto_dataset_hash: str) -> dict[str, object]:
    if crypto_dataset_hash != ACCEPTED_CRYPTO_DATASET_HASH:
        raise PersistedDatasetError("accepted crypto v0.1 hash reference mismatch")
    summaries = tuple(verify_cross_asset_series(root, key) for key in CROSS_ASSET_SERIES_KEYS)
    payload = _composite_payload(summaries)
    manifest = {**payload, "composite_hash": _composite_hash(payload)}
    write_json_atomic(root / "manifest.json", manifest)
    return manifest


def verify_composite_manifest(root: Path, *, crypto_dataset_hash: str) -> dict[str, object]:
    if crypto_dataset_hash != ACCEPTED_CRYPTO_DATASET_HASH:
        raise PersistedDatasetError("accepted crypto v0.1 hash reference mismatch")
    path = root / "manifest.json"
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PersistedDatasetError("composite manifest is missing or invalid") from exc
    summaries = tuple(verify_cross_asset_series(root, key) for key in CROSS_ASSET_SERIES_KEYS)
    payload = _composite_payload(summaries)
    expected = {**payload, "composite_hash": _composite_hash(payload)}
    if stored != expected:
        raise PersistedDatasetError("composite manifest does not match provider-free verification")
    return expected


def historical_replay_cells(
    root: Path, *, crypto_dataset_hash: str
) -> frozenset[tuple[str, str]]:
    """Return only cells from a provider-free verified v0.2 manifest.

    This function has no dependency on the live capability catalog. Historical
    exclusion can therefore never remove a runtime capability.
    """
    manifest = verify_composite_manifest(
        root, crypto_dataset_hash=crypto_dataset_hash
    )
    series = manifest["series"]
    assert isinstance(series, list)
    cells = frozenset(
        (item["instrument"], item["timeframe"])
        for item in series
        if isinstance(item, dict)
        and isinstance(item.get("instrument"), str)
        and isinstance(item.get("timeframe"), str)
    )
    expected = frozenset((key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS)
    if cells != expected:
        raise PersistedDatasetError(
            "v0.2 manifest series do not match the sealed A10B3C subset"
        )
    return cells
