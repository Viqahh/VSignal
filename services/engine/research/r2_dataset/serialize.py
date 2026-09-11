"""Canonical, deterministic row serialization and dataset-identity hashing.

Raw rows are never committed. The canonical content hash is taken over the
**uncompressed canonical JSONL bytes** (sorted keys, one row per line, stable
row order) so gzip metadata never affects the dataset identity — the same
discipline Phase 8/11 use.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from .protocol import R2_DATASET_PREFIX
from .schema import R2DatasetRow


def row_to_canonical_line(row: R2DatasetRow) -> str:
    obj = row.to_canonical_dict()
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, sort_keys=True)


def canonical_bytes(rows: Sequence[R2DatasetRow]) -> bytes:
    return ("".join(row_to_canonical_line(r) + "\n" for r in rows)).encode("utf-8")


def content_sha256(rows: Sequence[R2DatasetRow]) -> str:
    return hashlib.sha256(canonical_bytes(rows)).hexdigest()


def dataset_version(rows: Sequence[R2DatasetRow]) -> str:
    return f"{R2_DATASET_PREFIX}:{content_sha256(rows)}"


def write_rows(path: Path, rows: Sequence[R2DatasetRow]) -> str:
    """Write deterministic ``*.jsonl.gz`` rows; return the uncompressed
    content sha256. ``gzip.compress(mtime=0)`` embeds no filename/timestamp,
    so the compressed bytes are byte-identical regardless of path or when
    written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical_bytes(rows)
    path.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    return hashlib.sha256(raw).hexdigest()


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(UTC)


def line_to_row(line: str) -> R2DatasetRow:
    obj = json.loads(line)
    identity = obj["identity"]
    label = obj["label"]
    expires = label["label_expires_at"]
    return R2DatasetRow(
        row_id=obj["row_id"],
        analysis_open_time=_parse_iso(identity["analysis_open_time"]),
        analysis_close_time=_parse_iso(identity["analysis_close_time"]),
        symbol=identity["symbol"],
        timeframe=identity["timeframe"],
        segment=identity["segment"],
        features=dict(obj["features"]),
        label_available=bool(label["label_available"]),
        direction_class=label["direction_class"],
        resolution=label["resolution"],
        label_expires_at=None if expires is None else _parse_iso(expires),
        audit=dict(obj["audit"]),
    )


def read_rows(path: Path) -> list[R2DatasetRow]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return [line_to_row(line) for line in fh if line.strip()]
