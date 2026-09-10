"""Canonical snapshot serialization + content hashing + phase8 dataset id
(§9, §10)."""

from __future__ import annotations

import gzip
from decimal import Decimal

from research.phase8 import dataset_io as dio

from .conftest import make_candles


def test_canonical_line_round_trips():
    candles = make_candles(5, timeframe="H1")
    for c in candles:
        line = dio.candle_to_canonical_line(c)
        back = dio.line_to_candle(line)
        assert (back.symbol, back.timeframe) == (c.symbol, c.timeframe)
        assert back.open_time == c.open_time and back.close_time == c.close_time
        assert (back.open, back.high, back.low, back.close) == (c.open, c.high, c.low, c.close)
        assert (back.volume, back.quote_volume, back.trade_count) == (
            c.volume, c.quote_volume, c.trade_count,
        )
        assert back.is_closed == c.is_closed


def test_content_hash_is_deterministic_and_price_sensitive():
    a = make_candles(20)
    assert dio.content_sha256(a) == dio.content_sha256(make_candles(20))
    b = list(a)
    b[7] = b[7].model_copy(update={"close": b[7].close + Decimal("0.00000001")})
    assert dio.content_sha256(b) != dio.content_sha256(a)


def test_snapshot_is_deterministic_gzip_and_round_trips(tmp_path):
    candles = make_candles(30, timeframe="H4")
    p1 = tmp_path / "s1.jsonl.gz"
    p2 = tmp_path / "s2.jsonl.gz"
    h1 = dio.write_snapshot(p1, candles)
    h2 = dio.write_snapshot(p2, candles)
    assert h1 == h2 == dio.content_sha256(candles)
    assert p1.read_bytes() == p2.read_bytes()  # mtime=0 -> byte-identical
    # hash is over the *uncompressed* canonical bytes
    assert gzip.decompress(p1.read_bytes()) == dio.canonical_bytes(candles)
    reloaded = dio.read_snapshot(p1)
    assert [c.open_time for c in reloaded] == [c.open_time for c in candles]
    assert [c.close for c in reloaded] == [c.close for c in candles]


def test_phase8_dataset_id_is_order_independent_and_format_stable():
    ids = [
        dio.series_identity("BTCUSDT", "H1", make_candles(10, symbol="BTCUSDT", timeframe="H1")),
        dio.series_identity("ETHUSDT", "H4", make_candles(10, symbol="ETHUSDT", timeframe="H4")),
        dio.series_identity("BTCUSDT", "M15", make_candles(10, symbol="BTCUSDT", timeframe="M15")),
    ]
    a = dio.phase8_dataset_id(ids)
    b = dio.phase8_dataset_id(list(reversed(ids)))
    assert a == b
    prefix, digest = a.split(":")
    assert prefix == "phase8-dataset-v1"
    assert len(digest) == 64 and digest == digest.lower()
    int(digest, 16)


def test_phase8_dataset_id_changes_with_content():
    base = [dio.series_identity("BTCUSDT", "H1", make_candles(10))]
    changed = [dio.series_identity("BTCUSDT", "H1", make_candles(10, drift=0.06))]
    assert dio.phase8_dataset_id(base) != dio.phase8_dataset_id(changed)


def test_build_manifest_shape():
    ids = [
        dio.series_identity("BTCUSDT", "H1", make_candles(12, symbol="BTCUSDT", timeframe="H1")),
        dio.series_identity("ETHUSDT", "H1", make_candles(8, symbol="ETHUSDT", timeframe="H1")),
    ]
    m = dio.build_manifest(ids)
    assert m["baseline_evaluation_version"] == "baseline-eval-v0.1"
    assert m["actual_total_candles"] == 20
    assert m["phase8_dataset_id"].startswith("phase8-dataset-v1:")
    assert [s["symbol"] for s in m["series"]] == ["BTCUSDT", "ETHUSDT"]  # sorted
    for s in m["series"]:
        for field in (
            "provider", "market", "symbol", "timeframe", "requested_start", "requested_end",
            "candle_count", "first_open_time", "last_open_time", "last_close_time",
            "canonical_content_sha256",
        ):
            assert field in s
