"""Synthetic segmented dataset + collected rows for Phase 11 tests. Reuses
the same deterministic synthetic-candle generator R1 and Phase 8's own tests
use. No live Binance."""

from __future__ import annotations

import pytest

from research.ml_dataset.collector import collect
from research.phase8 import protocol_v0_2 as V2
from tests.baseline_diagnosis.conftest import write_v0_2_dataset


@pytest.fixture
def ml_rows_btc(tmp_path, monkeypatch):
    data_dir, manifest = write_v0_2_dataset(tmp_path, symbols=("BTCUSDT",))
    monkeypatch.setattr(V2, "SYMBOLS", ("BTCUSDT",))
    rows, runs = collect(data_dir=data_dir)
    return rows, runs, data_dir, manifest
