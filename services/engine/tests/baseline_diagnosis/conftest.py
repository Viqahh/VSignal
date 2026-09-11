"""Synthetic segmented dataset helper for R1 tests. Reuses Phase 8's own
synthetic-candle generator (``tests/phase8/conftest.make_candles``) so R1 tests
exercise the exact same deterministic uptrend shape already proven to flow
through Phase 3 -> 4 -> 5 -> 7 to accepted signals. No live Binance."""

from __future__ import annotations

from datetime import UTC, datetime

from research.phase8 import dataset_io as dio
from research.phase8 import protocol_v0_2 as V2
from tests.phase8.conftest import make_candles

_EV_A = datetime(2022, 6, 1, tzinfo=UTC)
_EV_B = datetime(2024, 1, 1, tzinfo=UTC)


def write_v0_2_dataset(tmp_path, symbols=("BTCUSDT",), n_m15=1400, n_h1=1400, n_h4=700):
    """Write a small synthetic segmented (SEGMENT_A/SEGMENT_B) dataset for
    ``symbols`` under ``tmp_path`` and return ``(tmp_path, manifest)``."""
    idents = []
    for symbol in symbols:
        for tf, n in (("M15", n_m15), ("H1", n_h1), ("H4", n_h4)):
            for seg, start in (("SEGMENT_A", _EV_A), ("SEGMENT_B", _EV_B)):
                candles = make_candles(n, symbol=symbol, timeframe=tf, start=start)
                dio.write_snapshot(tmp_path / f"{symbol}_{tf}_{seg}.jsonl.gz", candles)
                lo, hi = (
                    (V2.SEGMENTS[0][1], V2.SEGMENTS[0][2])
                    if seg == "SEGMENT_A"
                    else (V2.SEGMENTS[1][1], V2.SEGMENTS[1][2])
                )
                idents.append(dio.segment_series_identity(symbol, tf, seg, lo, hi, candles))
    manifest = dio.build_manifest_v2(
        idents,
        prefix=V2.PHASE8_DATASET_PREFIX,
        incident_id=V2.INCIDENT_ID,
        incident_start=V2.INCIDENT_START,
        incident_end=V2.INCIDENT_END,
        segments=V2.SEGMENTS,
        expected_included_total=V2.EXPECTED_INCLUDED_TOTAL,
    )
    return tmp_path, manifest
