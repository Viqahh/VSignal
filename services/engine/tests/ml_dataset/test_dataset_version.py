"""§29 determinism: rebuild twice from the same verified snapshots ->
identical row count/ids/order/bytes/hash; symbol processing order and source
dict order changed -> identical dataset."""

from __future__ import annotations

from research.ml_dataset.collector import collect
from research.ml_dataset.serialize import canonical_bytes, dataset_version
from research.phase8 import protocol_v0_2 as V2
from tests.baseline_diagnosis.conftest import write_v0_2_dataset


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
