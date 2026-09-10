"""Deterministic chunked acquisition of the official Binance historical window.

Uses only the accepted Phase 2 ``MarketDataService`` / ``BinanceSpotProvider``.
No second provider, no ccxt/yfinance/scraping, no API key. The Phase 2
provider's retry/pagination contract is untouched — this module only issues a
sequence of bounded, non-overlapping ``get_candles`` calls with a fixed
``reference_time`` and then validates the concatenated series exactly.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

from app.config import settings
from app.market_data.binance import BinanceSpotProvider
from app.market_data.errors import MarketDataError
from app.market_data.models import Candle
from app.market_data.service import MarketDataService
from app.market_data.symbols import TIMEFRAME_SECONDS
from app.market_data.validation import validate_sequence

from .dataset_io import build_manifest, series_identity, write_snapshot
from .protocol import (
    EXPECTED_COUNTS,
    EXPECTED_TOTAL,
    MAX_CANDLES_PER_CALL,
    OFFICIAL_END,
    OFFICIAL_START,
    REFERENCE_TIME,
    SYMBOLS,
    TIMEFRAMES,
)

DATA_DIR = Path(__file__).resolve().parent / "data"
RESULTS_DIR = Path(__file__).resolve().parent / "results"


class AcquisitionError(RuntimeError):
    """Acquisition or exact-count / gap validation failed. Fail loudly; never
    substitute another source and never fill a gap."""


def chunk_ranges(
    start: datetime, end: datetime, *, interval_seconds: int, max_candles: int
) -> list[tuple[datetime, datetime]]:
    """Contiguous ``[start, end)`` sub-ranges, each spanning at most
    ``max_candles`` candles. Start inclusive, end exclusive, no overlap, no gap,
    chronological, deterministic (no wall clock)."""
    if start >= end:
        raise AcquisitionError("start must be strictly before end")
    step = timedelta(seconds=interval_seconds * max_candles)
    ranges: list[tuple[datetime, datetime]] = []
    cursor = start
    while cursor < end:
        nxt = min(end, cursor + step)
        ranges.append((cursor, nxt))
        cursor = nxt
    return ranges


def acquire_series(
    service: MarketDataService,
    *,
    symbol: str,
    timeframe: str,
    start: datetime = OFFICIAL_START,
    end: datetime = OFFICIAL_END,
    reference_time: datetime = REFERENCE_TIME,
    expected_count: int | None = None,
) -> list[Candle]:
    interval_seconds = TIMEFRAME_SECONDS[timeframe]
    candles: list[Candle] = []
    for chunk_start, chunk_end in chunk_ranges(
        start, end, interval_seconds=interval_seconds, max_candles=MAX_CANDLES_PER_CALL
    ):
        try:
            part = service.get_candles(
                symbol=symbol,
                timeframe=timeframe,
                start=chunk_start,
                end=chunk_end,
                reference_time=reference_time,
            )
        except MarketDataError as exc:
            raise AcquisitionError(
                f"{symbol} {timeframe} chunk {chunk_start.isoformat()}.."
                f"{chunk_end.isoformat()} failed: {type(exc).__name__}: {exc}"
            ) from exc
        candles.extend(part)

    _validate_full_series(
        candles,
        symbol=symbol,
        timeframe=timeframe,
        interval_seconds=interval_seconds,
        expected_count=expected_count,
        window_start=start,
        window_end=end,
    )
    return candles


def _validate_full_series(
    candles: list[Candle],
    *,
    symbol: str,
    timeframe: str,
    interval_seconds: int,
    expected_count: int | None = None,
    window_start: datetime = OFFICIAL_START,
    window_end: datetime = OFFICIAL_END,
) -> None:
    if not candles:
        raise AcquisitionError(f"{symbol} {timeframe}: empty series")
    try:
        validate_sequence(candles, interval_ms=interval_seconds * 1000)
    except MarketDataError as exc:
        raise AcquisitionError(f"{symbol} {timeframe}: sequence/gap check failed: {exc}") from exc

    expected = EXPECTED_COUNTS[timeframe] if expected_count is None else expected_count
    if len(candles) != expected:
        raise AcquisitionError(
            f"{symbol} {timeframe}: expected exactly {expected} candles, got {len(candles)}"
        )
    for c in candles:
        if not c.is_closed:
            raise AcquisitionError(
                f"{symbol} {timeframe}: unclosed candle at {c.open_time.isoformat()}"
            )
        if c.open_time < window_start or c.open_time >= window_end:
            raise AcquisitionError(f"{symbol} {timeframe}: candle outside requested window")
        for name in ("open", "high", "low", "close"):
            v = getattr(c, name)
            if not v.is_finite() or v <= 0:
                raise AcquisitionError(f"{symbol} {timeframe}: non-finite/non-positive {name}")


def snapshot_path(symbol: str, timeframe: str, data_dir: Path | None = None) -> Path:
    return (data_dir or DATA_DIR) / f"{symbol}_{timeframe}.jsonl.gz"


def seg_snapshot_path(
    symbol: str, timeframe: str, segment: str, data_dir: Path | None = None
) -> Path:
    return (data_dir or DATA_DIR) / f"{symbol}_{timeframe}_{segment}.jsonl.gz"


# --------------------------------------------------------------------------- #
# baseline-eval-v0.2 — segmented acquisition around the frozen incident interval
# --------------------------------------------------------------------------- #

def acquire_segment_series(
    service: MarketDataService,
    *,
    symbol: str,
    timeframe: str,
    segment: str,
    seg_start: datetime,
    seg_end: datetime,
    incident_start: datetime,
    incident_end: datetime,
    expected_count: int,
    reference_time: datetime = REFERENCE_TIME,
) -> list[Candle]:
    # never request a range that touches the excluded incident interval
    if not (seg_end <= incident_start or seg_start >= incident_end):
        raise AcquisitionError(
            f"{symbol} {timeframe} {segment}: requested range overlaps the excluded "
            f"incident interval [{incident_start.isoformat()}, {incident_end.isoformat()})"
        )
    interval_seconds = TIMEFRAME_SECONDS[timeframe]
    candles: list[Candle] = []
    for chunk_start, chunk_end in chunk_ranges(
        seg_start, seg_end, interval_seconds=interval_seconds, max_candles=MAX_CANDLES_PER_CALL
    ):
        try:
            candles.extend(
                service.get_candles(
                    symbol=symbol,
                    timeframe=timeframe,
                    start=chunk_start,
                    end=chunk_end,
                    reference_time=reference_time,
                )
            )
        except MarketDataError as exc:
            raise AcquisitionError(
                f"{symbol} {timeframe} {segment} chunk {chunk_start.isoformat()}.."
                f"{chunk_end.isoformat()} failed: {type(exc).__name__}: {exc}"
            ) from exc
    _validate_full_series(
        candles,
        symbol=f"{symbol} {segment}",
        timeframe=timeframe,
        interval_seconds=interval_seconds,
        expected_count=expected_count,
        window_start=seg_start,
        window_end=seg_end,
    )
    # no candle may sit inside the excluded interval
    for c in candles:
        if incident_start <= c.open_time < incident_end:
            raise AcquisitionError(
                f"{symbol} {timeframe} {segment}: candle {c.open_time.isoformat()} is inside "
                "the excluded incident interval"
            )
    return candles


def acquire_segmented(service: MarketDataService, *, resume: bool = True) -> dict:
    """Acquire (or resume) all 24 official v0.2 series (12 x 2 segments), write
    per-segment snapshots + the v0.2 manifest, and return the manifest dict."""
    from . import protocol_v0_2 as V2
    from .dataset_io import (
        build_manifest_v2,
        content_sha256,
        read_snapshot,
        segment_series_identity,
    )

    identities: list[dict] = []
    for symbol in V2.SYMBOLS:
        for timeframe in V2.TIMEFRAMES:
            for seg_name, seg_start, seg_end in V2.SEGMENTS:
                expected = V2.EXPECTED_SEGMENT_COUNTS[(seg_name, timeframe)]
                path = seg_snapshot_path(symbol, timeframe, seg_name)
                candles: list[Candle] | None = None
                if resume and path.exists():
                    try:
                        existing = read_snapshot(path)
                        _validate_full_series(
                            existing,
                            symbol=f"{symbol} {seg_name}",
                            timeframe=timeframe,
                            interval_seconds=TIMEFRAME_SECONDS[timeframe],
                            expected_count=expected,
                            window_start=seg_start,
                            window_end=seg_end,
                        )
                        candles = existing
                        print(f"resume  {symbol} {timeframe} {seg_name}: {len(candles)} candles")
                    except AcquisitionError:
                        candles = None
                if candles is None:
                    candles = acquire_segment_series(
                        service,
                        symbol=symbol,
                        timeframe=timeframe,
                        segment=seg_name,
                        seg_start=seg_start,
                        seg_end=seg_end,
                        incident_start=V2.INCIDENT_START,
                        incident_end=V2.INCIDENT_END,
                        expected_count=expected,
                    )
                    digest = write_snapshot(path, candles)
                    assert digest == content_sha256(candles)
                    print(f"fetched {symbol} {timeframe} {seg_name}: {len(candles)} candles")
                identities.append(
                    segment_series_identity(
                        symbol, timeframe, seg_name, seg_start, seg_end, candles
                    )
                )

    manifest = build_manifest_v2(
        identities,
        prefix=V2.PHASE8_DATASET_PREFIX,
        incident_id=V2.INCIDENT_ID,
        incident_start=V2.INCIDENT_START,
        incident_end=V2.INCIDENT_END,
        segments=V2.SEGMENTS,
        expected_included_total=V2.EXPECTED_INCLUDED_TOTAL,
    )
    if manifest["actual_included_candles"] != V2.EXPECTED_INCLUDED_TOTAL:
        raise AcquisitionError(
            f"included candle total {manifest['actual_included_candles']} != "
            f"{V2.EXPECTED_INCLUDED_TOTAL}"
        )
    out_dir = RESULTS_DIR / "baseline-eval-v0.2"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "DATASET_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def main_v0_2() -> int:
    provider = BinanceSpotProvider(settings.binance_base_url)
    try:
        with provider:
            manifest = acquire_segmented(MarketDataService(provider))
    except AcquisitionError as exc:
        print(f"V0.2 ACQUISITION BLOCKED: {exc}", file=sys.stderr)
        return 2
    print(f"phase8 dataset id : {manifest['phase8_dataset_id']}")
    print(
        f"included candles   : {manifest['actual_included_candles']} / "
        f"{manifest['expected_included_candles']}"
    )
    for s in manifest["series"]:
        print(
            f"  {s['symbol']:8} {s['timeframe']:3} {s['segment']:10} {s['candle_count']:>7}  "
            f"{s['canonical_content_sha256'][:12]}"
        )
    return 0


def acquire_all(
    service: MarketDataService, *, resume: bool = True
) -> dict:
    """Acquire (or resume) all 12 official series, write snapshots + manifest,
    and return the manifest dict."""
    from .dataset_io import content_sha256, read_snapshot

    identities: list[dict] = []
    for symbol in SYMBOLS:
        for timeframe in TIMEFRAMES:
            path = snapshot_path(symbol, timeframe)
            candles: list[Candle] | None = None
            if resume and path.exists():
                try:
                    existing = read_snapshot(path)
                    _validate_full_series(
                        existing,
                        symbol=symbol,
                        timeframe=timeframe,
                        interval_seconds=TIMEFRAME_SECONDS[timeframe],
                    )
                    candles = existing
                    print(f"resume  {symbol} {timeframe}: {len(candles)} candles (snapshot ok)")
                except AcquisitionError:
                    candles = None  # re-acquire a bad/partial snapshot
            if candles is None:
                candles = acquire_series(service, symbol=symbol, timeframe=timeframe)
                digest = write_snapshot(path, candles)
                assert digest == content_sha256(candles)
                print(f"fetched {symbol} {timeframe}: {len(candles)} candles")
            identities.append(series_identity(symbol, timeframe, candles))

    manifest = build_manifest(identities)
    if manifest["actual_total_candles"] != EXPECTED_TOTAL:
        raise AcquisitionError(
            f"total candle count {manifest['actual_total_candles']} != {EXPECTED_TOTAL}"
        )
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "DATASET_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def _iter_summary(manifest: dict) -> Iterator[str]:
    yield f"phase8 dataset id : {manifest['phase8_dataset_id']}"
    total = manifest["actual_total_candles"]
    expected = manifest["expected_total_candles"]
    yield f"total candles     : {total} / {expected}"
    for s in manifest["series"]:
        digest = s["canonical_content_sha256"][:12]
        yield f"  {s['symbol']:8} {s['timeframe']:3} {s['candle_count']:>7}  {digest}"


def main() -> int:
    provider = BinanceSpotProvider(settings.binance_base_url)
    try:
        with provider:
            service = MarketDataService(provider)
            manifest = acquire_all(service)
    except AcquisitionError as exc:
        print(f"ACQUISITION BLOCKED: {exc}", file=sys.stderr)
        return 2
    for line in _iter_summary(manifest):
        print(line)
    print(f"manifest written: {RESULTS_DIR / 'DATASET_MANIFEST.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
