"""§29 determinism: rebuild twice from the same verified snapshots ->
identical row count/ids/order/bytes/hash; symbol processing order and source
dict order changed -> identical dataset."""

from __future__ import annotations

import json
from pathlib import Path

from research.ml_dataset.collector import collect
from research.ml_dataset.serialize import canonical_bytes, dataset_version
from research.phase8 import protocol_v0_2 as V2
from tests.baseline_diagnosis.conftest import write_v0_2_dataset

_COMMITTED_DATASET_VERSION = (
    "vsignal-ml-dataset-v1:"
    "2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78"
)
_MANIFEST_PATH = (
    Path(__file__).resolve().parents[2]
    / "research" / "ml_dataset" / "results" / "ML_DATASET_MANIFEST.json"
)


def test_committed_dataset_hash_is_unchanged():
    """This is an acceptance-cleanup task: no Phase 11 artifact is rebuilt or
    regenerated, so the committed, accepted dataset hash must be exactly the
    one external review already reviewed."""
    manifest = json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["dataset_version"] == _COMMITTED_DATASET_VERSION


def test_rebuild_from_same_snapshots_is_byte_identical(tmp_path, monkeypatch):
    data_dir, _manifest = write_v0_2_dataset(tmp_path, symbols=("BTCUSDT", "ETHUSDT"))
    monkeypatch.setattr(V2, "SYMBOLS", ("BTCUSDT", "ETHUSDT"))

    rows_a, _ = collect(data_dir=data_dir)
    rows_b, _ = collect(data_dir=data_dir)

    assert [r.row_id for r in rows_a] == [r.row_id for r in rows_b]
    assert canonical_bytes(rows_a) == canonical_bytes(rows_b)
    assert dataset_version(rows_a) == dataset_version(rows_b)


def test_symbol_processing_order_does_not_change_the_dataset(tmp_path, monkeypatch):
    data_dir, _manifest = write_v0_2_dataset(tmp_path, symbols=("BTCUSDT", "ETHUSDT"))

    monkeypatch.setattr(V2, "SYMBOLS", ("BTCUSDT", "ETHUSDT"))
    rows_forward, _ = collect(data_dir=data_dir)

    monkeypatch.setattr(V2, "SYMBOLS", ("ETHUSDT", "BTCUSDT"))
    rows_reversed, _ = collect(data_dir=data_dir)

    assert [r.row_id for r in rows_forward] == [r.row_id for r in rows_reversed]
    assert dataset_version(rows_forward) == dataset_version(rows_reversed)
