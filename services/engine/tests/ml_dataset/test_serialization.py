"""Canonical serialization: deterministic, gzip metadata never affects
identity, one causal feature change changes the hash, one label change
changes the hash (§18, §29)."""

from __future__ import annotations

from research.ml_dataset.serialize import (
    canonical_bytes,
    content_sha256,
    dataset_version,
    read_rows,
    write_rows,
)


def test_canonical_bytes_deterministic(ml_rows_btc):
    rows, *_ = ml_rows_btc
    assert canonical_bytes(rows) == canonical_bytes(rows)
    assert content_sha256(rows) == content_sha256(rows)


def test_write_read_roundtrip_byte_identical(ml_rows_btc, tmp_path):
    rows, *_ = ml_rows_btc
    path = tmp_path / "rows.jsonl.gz"
    digest = write_rows(path, rows)
    assert digest == content_sha256(rows)
    reloaded = read_rows(path)
    assert len(reloaded) == len(rows)
    assert canonical_bytes(rows) == canonical_bytes(reloaded)


def test_gzip_metadata_does_not_affect_dataset_version(ml_rows_btc, tmp_path):
    rows, *_ = ml_rows_btc
    p1 = tmp_path / "a" / "rows.jsonl.gz"
    p2 = tmp_path / "a_much_longer_directory_name" / "different_file_name.jsonl.gz"
    write_rows(p1, rows)
    write_rows(p2, rows)
    assert p1.read_bytes() == p2.read_bytes()  # byte-identical regardless of path
    assert dataset_version(read_rows(p1)) == dataset_version(read_rows(p2))


def test_one_feature_change_changes_dataset_version(ml_rows_btc):
    rows, *_ = ml_rows_btc
    v_before = dataset_version(rows)
    tampered = list(rows)
    first = tampered[0]
    tampered[0] = first.__class__(
        **{**_kwargs(first), "features": {**first.features, "rsi14": first.features["rsi14"] + 1.0}}
    )
    v_after = dataset_version(tampered)
    assert v_before != v_after


def test_one_label_change_changes_dataset_version(ml_rows_btc):
    rows, *_ = ml_rows_btc
    labeled = [r for r in rows if r.label_available]
    assert labeled, "fixture must contain at least one labeled row"
    v_before = dataset_version(rows)
    tampered = list(rows)
    idx = rows.index(labeled[0])
    original = labeled[0]
    flipped_value = 0 if original.label_tp1_success == 1 else 1
    tampered[idx] = original.__class__(
        **{**_kwargs(original), "label_tp1_success": flipped_value}
    )
    v_after = dataset_version(tampered)
    assert v_before != v_after


def _kwargs(row) -> dict:
    return {
        "row_id": row.row_id,
        "analysis_open_time": row.analysis_open_time,
        "analysis_close_time": row.analysis_close_time,
        "symbol": row.symbol,
        "timeframe": row.timeframe,
        "side": row.side,
        "segment": row.segment,
        "features": dict(row.features),
        "label_available": row.label_available,
        "label_tp1_success": row.label_tp1_success,
        "tp1_outcome": row.tp1_outcome,
        "audit": dict(row.audit),
    }
