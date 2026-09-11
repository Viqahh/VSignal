"""Collector: replays the accepted pipeline and must reproduce every accepted
Phase 8 trade's identity exactly. No live Binance."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from research.baseline_diagnosis import collector as collector_mod
from research.baseline_diagnosis.collector import _enrich_symbol, collect
from research.baseline_diagnosis.protocol import HoldoutAccessError, reject_holdout_timestamp
from research.phase8.evaluate import run_symbol_segmented

from .conftest import write_v0_2_dataset

D = Decimal


def test_collector_reproduces_accepted_trade_identities(tmp_path):
    data_dir, _manifest = write_v0_2_dataset(tmp_path)
    run = run_symbol_segmented("BTCUSDT", data_dir)
    assert len(run.trades) > 0

    records = _enrich_symbol("BTCUSDT", run.trades, data_dir)

    assert len(records) == len(run.trades)
    by_key = {(r.timeframe, r.analysis_open_time): r for r in records}
    for trade in run.trades:
        rec = by_key[(trade.timeframe, trade.analysis_open_time)]
        assert rec.raw_score == trade.raw_score
        assert rec.technical_score == trade.technical_score
        assert rec.signal_strength == trade.signal_strength
        assert rec.reference_entry == trade.reference_entry
        assert rec.risk_distance == trade.risk_distance
        for level_index, to in enumerate(trade.target_outcomes):
            assert rec.targets[level_index].outcome is to.outcome
            assert rec.targets[level_index].gross_r == to.gross_r
            assert rec.targets[level_index].net_r == to.net_r


def test_contribution_extraction_deterministic(tmp_path):
    data_dir, _manifest = write_v0_2_dataset(tmp_path)
    run = run_symbol_segmented("BTCUSDT", data_dir)
    a = _enrich_symbol("BTCUSDT", run.trades, data_dir)
    b = _enrich_symbol("BTCUSDT", run.trades, data_dir)
    assert [r.contribution_ids for r in a] == [r.contribution_ids for r in b]
    assert [r.quality_reasons for r in a] == [r.quality_reasons for r in b]


def test_risk_distance_bps_exact_decimal_formula(tmp_path):
    data_dir, _manifest = write_v0_2_dataset(tmp_path)
    run = run_symbol_segmented("BTCUSDT", data_dir)
    records = _enrich_symbol("BTCUSDT", run.trades, data_dir)
    for r in records:
        expected = (r.risk_distance / r.reference_entry) * D(10000)
        assert r.risk_distance_bps == expected


def test_atr_bps_exact_decimal_formula(tmp_path):
    data_dir, _manifest = write_v0_2_dataset(tmp_path)
    run = run_symbol_segmented("BTCUSDT", data_dir)
    records = _enrich_symbol("BTCUSDT", run.trades, data_dir)
    for r in records:
        expected = (D(str(r.atr14)) / r.reference_entry) * D(10000)
        assert r.atr_bps == expected


def test_cost_drag_r_equals_gross_minus_net(tmp_path):
    data_dir, _manifest = write_v0_2_dataset(tmp_path)
    run = run_symbol_segmented("BTCUSDT", data_dir)
    records = _enrich_symbol("BTCUSDT", run.trades, data_dir)
    saw_evaluated = False
    for r in records:
        for t in r.targets:
            if t.gross_r is None or t.net_r is None:
                assert t.cost_drag_r is None
            else:
                saw_evaluated = True
                assert t.cost_drag_r == t.gross_r - t.net_r
    assert saw_evaluated


def test_collect_returns_records_in_phase8_canonical_chronological_order(tmp_path, monkeypatch):
    # Decimal addition rounds to the ambient context precision on every step,
    # so a sequential mean over many trades is summation-order-dependent.
    # collect() must return records in Phase 8's own
    # (analysis_open_time, symbol, timeframe, side) order — not symbol-major
    # insertion order — or its aggregates would silently diverge from the
    # accepted baseline-eval-v0.2 evidence at the Decimal-precision boundary.
    symbols = ("BTCUSDT", "ETHUSDT")
    data_dir, _manifest = write_v0_2_dataset(tmp_path, symbols=symbols)
    monkeypatch.setattr(collector_mod.V2, "SYMBOLS", symbols)

    records, runs = collect(data_dir=data_dir)
    assert {r.symbol for r in records} == set(symbols)
    assert len(runs) == len(symbols)

    keys = [(r.analysis_open_time, r.symbol, r.timeframe, r.side) for r in records]
    assert keys == sorted(keys)


def test_r1_refuses_2026_plus_diagnostic_timestamps():
    with pytest.raises(HoldoutAccessError):
        reject_holdout_timestamp(datetime(2026, 1, 1, tzinfo=UTC))
    with pytest.raises(HoldoutAccessError):
        reject_holdout_timestamp(datetime(2026, 6, 1, tzinfo=UTC))
    reject_holdout_timestamp(datetime(2025, 12, 31, 23, 59, 59, tzinfo=UTC))  # ok, no raise
