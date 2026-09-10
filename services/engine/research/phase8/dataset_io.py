"""Canonical snapshot serialization, content hashing, and the dataset manifest.

Raw candles are never committed. Snapshots live under a gitignored ``data/``
directory as deterministic gzipped JSONL. Content hashes are taken over the
**uncompressed canonical bytes**, so gzip metadata, local paths, and machine
info never affect an identity.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from app.market_data.models import MARKET, PROVIDER, Candle

from .protocol import (
    BASELINE_EVALUATION_VERSION,
    OFFICIAL_END,
    OFFICIAL_START,
    PHASE8_DATASET_PREFIX,
    REFERENCE_TIME,
)

#: exact field order for one canonical JSONL line (fetched_at excluded).
_LINE_FIELDS: tuple[str, ...] = (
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
)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def candle_to_canonical_line(candle: Candle) -> str:
    obj = {
        "provider": candle.provider,
        "market": candle.market,
        "symbol": candle.symbol,
        "timeframe": candle.timeframe,
        "open_time": _iso(candle.open_time),
        "close_time": _iso(candle.close_time),
        "open": str(candle.open),
        "high": str(candle.high),
        "low": str(candle.low),
        "close": str(candle.close),
        "volume": str(candle.volume),
        "quote_volume": str(candle.quote_volume),
        "trade_count": candle.trade_count,
        "is_closed": candle.is_closed,
    }
    assert tuple(obj) == _LINE_FIELDS  # guard the frozen order
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def line_to_candle(line: str) -> Candle:
    obj = json.loads(line)
    return Candle(
        symbol=obj["symbol"],
        timeframe=obj["timeframe"],
        open_time=datetime.fromisoformat(obj["open_time"]),
        close_time=datetime.fromisoformat(obj["close_time"]),
        open=Decimal(obj["open"]),
        high=Decimal(obj["high"]),
        low=Decimal(obj["low"]),
        close=Decimal(obj["close"]),
        volume=Decimal(obj["volume"]),
        quote_volume=Decimal(obj["quote_volume"]),
        trade_count=int(obj["trade_count"]),
        is_closed=bool(obj["is_closed"]),
        fetched_at=REFERENCE_TIME,
    )


def canonical_bytes(candles: Sequence[Candle]) -> bytes:
    """The exact bytes a snapshot hashes over: one canonical line per candle,
    ``\\n``-joined, trailing newline."""
    return ("".join(candle_to_canonical_line(c) + "\n" for c in candles)).encode("utf-8")


def content_sha256(candles: Sequence[Candle]) -> str:
    return hashlib.sha256(canonical_bytes(candles)).hexdigest()


def write_snapshot(path: Path, candles: Sequence[Candle]) -> str:
    """Write a deterministic ``*.jsonl.gz`` snapshot; return its content hash.

    ``gzip.compress(mtime=0)`` embeds no filename and no timestamp, so the
    compressed bytes are byte-identical for identical candles regardless of the
    output path or when it was written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical_bytes(candles)
    path.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    return hashlib.sha256(raw).hexdigest()


def read_snapshot(path: Path) -> list[Candle]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return [line_to_candle(line) for line in fh if line.strip()]


def series_identity(
    symbol: str, timeframe: str, candles: Sequence[Candle]
) -> dict:
    if not candles:
        raise ValueError(f"empty series {symbol} {timeframe}")
    return {
        "provider": PROVIDER,
        "market": MARKET,
        "symbol": symbol,
        "timeframe": timeframe,
        "requested_start": _iso(OFFICIAL_START),
        "requested_end": _iso(OFFICIAL_END),
        "candle_count": len(candles),
        "first_open_time": _iso(candles[0].open_time),
        "last_open_time": _iso(candles[-1].open_time),
        "last_close_time": _iso(candles[-1].close_time),
        "canonical_content_sha256": content_sha256(candles),
    }


def phase8_dataset_id(identities: Sequence[dict]) -> str:
    """Deterministic ``phase8-dataset-v1:<64 hex>`` from sorted per-series
    identities. Excludes fetched_at, local paths, gzip timestamps, machine info.
    """
    hasher = hashlib.sha256()
    hasher.update(f"{PHASE8_DATASET_PREFIX}\n".encode())
    for ident in sorted(identities, key=lambda d: (d["symbol"], d["timeframe"])):
        line = "\x1f".join(
            (
                ident["provider"],
                ident["market"],
                ident["symbol"],
                ident["timeframe"],
                str(ident["candle_count"]),
                ident["first_open_time"],
                ident["last_open_time"],
                ident["last_close_time"],
                ident["canonical_content_sha256"],
            )
        )
        hasher.update((line + "\n").encode("utf-8"))
    return f"{PHASE8_DATASET_PREFIX}:{hasher.hexdigest()}"


def build_manifest(identities: Sequence[dict]) -> dict:
    ordered = sorted(identities, key=lambda d: (d["symbol"], d["timeframe"]))
    actual_total = sum(d["candle_count"] for d in ordered)
    return {
        "baseline_evaluation_version": BASELINE_EVALUATION_VERSION,
        "official_window": {"start": _iso(OFFICIAL_START), "end": _iso(OFFICIAL_END)},
        "expected_total_candles": 736344,
        "actual_total_candles": actual_total,
        "phase8_dataset_id": phase8_dataset_id(ordered),
        "series": ordered,
    }


# --------------------------------------------------------------------------- #
# baseline-eval-v0.2 — segmented, exchange-halt exclusion
# --------------------------------------------------------------------------- #

def segment_series_identity(
    symbol: str,
    timeframe: str,
    segment: str,
    seg_start: datetime,
    seg_end: datetime,
    candles: Sequence[Candle],
) -> dict:
    if not candles:
        raise ValueError(f"empty series {symbol} {timeframe} {segment}")
    return {
        "provider": PROVIDER,
        "market": MARKET,
        "symbol": symbol,
        "timeframe": timeframe,
        "segment": segment,
        "requested_start": _iso(seg_start),
        "requested_end": _iso(seg_end),
        "candle_count": len(candles),
        "first_open_time": _iso(candles[0].open_time),
        "last_open_time": _iso(candles[-1].open_time),
        "last_close_time": _iso(candles[-1].close_time),
        "canonical_content_sha256": content_sha256(candles),
    }


def phase8_dataset_id_v2(
    identities: Sequence[dict],
    *,
    prefix: str,
    incident_id: str,
    segments: Sequence[tuple[str, datetime, datetime]],
) -> str:
    hasher = hashlib.sha256()
    hasher.update(f"{prefix}\n".encode())
    hasher.update(f"INCIDENT\x1f{incident_id}\n".encode())
    for name, lo, hi in segments:
        hasher.update(f"SEGMENT\x1f{name}\x1f{_iso(lo)}\x1f{_iso(hi)}\n".encode())
    for ident in sorted(identities, key=lambda d: (d["symbol"], d["timeframe"], d["segment"])):
        line = "\x1f".join(
            (
                ident["provider"],
                ident["market"],
                ident["symbol"],
                ident["timeframe"],
                ident["segment"],
                str(ident["candle_count"]),
                ident["first_open_time"],
                ident["last_open_time"],
                ident["last_close_time"],
                ident["canonical_content_sha256"],
            )
        )
        hasher.update((line + "\n").encode("utf-8"))
    return f"{prefix}:{hasher.hexdigest()}"


def build_manifest_v2(
    identities: Sequence[dict],
    *,
    prefix: str,
    incident_id: str,
    incident_start: datetime,
    incident_end: datetime,
    segments: Sequence[tuple[str, datetime, datetime]],
    expected_included_total: int,
) -> dict:
    ordered = sorted(identities, key=lambda d: (d["symbol"], d["timeframe"], d["segment"]))
    actual = sum(d["candle_count"] for d in ordered)
    return {
        "baseline_evaluation_version": "baseline-eval-v0.2",
        "official_window": {"start": _iso(OFFICIAL_START), "end": _iso(OFFICIAL_END)},
        "incident_id": incident_id,
        "excluded_interval": {"start": _iso(incident_start), "end": _iso(incident_end)},
        "segments": [{"name": n, "start": _iso(lo), "end": _iso(hi)} for n, lo, hi in segments],
        "expected_included_candles": expected_included_total,
        "actual_included_candles": actual,
        "phase8_dataset_id": phase8_dataset_id_v2(
            ordered, prefix=prefix, incident_id=incident_id, segments=segments
        ),
        "series": ordered,
    }
