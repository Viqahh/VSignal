"""Canonical, deterministic row serialization and dataset-identity hashing.

Raw rows are never committed. The canonical content hash is taken over the
**uncompressed canonical JSONL bytes** (sorted keys, one row per line, stable
row order) so gzip metadata never affects the dataset identity — the same
discipline Phase 8's ``dataset_io.py`` uses.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from .protocol import ML_DATASET_VERSION_PREFIX
from .schema import MLDatasetRow


def row_to_canonical_line(row: MLDatasetRow) -> str:
    obj = row.to_canonical_dict()
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, sort_keys=True)


def canonical_bytes(rows: Sequence[MLDatasetRow]) -> bytes:
    return ("".join(row_to_canonical_line(r) + "\n" for r in rows)).encode("utf-8")


def content_sha256(rows: Sequence[MLDatasetRow]) -> str:
    return hashlib.sha256(canonical_bytes(rows)).hexdigest()


def dataset_version(rows: Sequence[MLDatasetRow]) -> str:
    return f"{ML_DATASET_VERSION_PREFIX}:{content_sha256(rows)}"


def write_rows(path: Path, rows: Sequence[MLDatasetRow]) -> str:
    """Write deterministic ``*.jsonl.gz`` rows; return the uncompressed
    content sha256. ``gzip.compress(mtime=0)`` embeds no filename/timestamp,
    so the compressed bytes are byte-identical regardless of path or when
    written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical_bytes(rows)
    path.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    return hashlib.sha256(raw).hexdigest()


def _parse_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt.astimezone(UTC)


def line_to_row(line: str) -> MLDatasetRow:
    obj = json.loads(line)
    identity = obj["identity"]
    label = obj["label"]
    return MLDatasetRow(
        row_id=obj["row_id"],
        analysis_open_time=_parse_iso(identity["analysis_open_time"]),
        analysis_close_time=_parse_iso(identity["analysis_close_time"]),
        symbol=identity["symbol"],
        timeframe=identity["timeframe"],
        side=identity["side"],
        segment=identity["segment"],
        features=dict(obj["features"]),
        label_available=bool(label["label_available"]),
        label_tp1_success=label["label_tp1_success"],
        tp1_outcome=label["tp1_outcome"],
        audit=dict(obj["audit"]),
    )


def read_rows(path: Path) -> list[MLDatasetRow]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return [line_to_row(line) for line in fh if line.strip()]
