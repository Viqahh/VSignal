"""Collector: replays the accepted pipeline and must reproduce every accepted
Phase 8 trade's identity exactly, building the full causal feature set. No
live Binance."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.ml_dataset.collector import compute_row_id
from research.ml_dataset.protocol import MODEL_FEATURE_COLUMNS_V0_1
from research.phase8.evaluate import run_symbol_segmented

from .conftest import write_v0_2_dataset


def test_collect_reproduces_accepted_trade_identities(ml_rows_btc):
    rows, runs, data_dir, _manifest = ml_rows_btc
    trades = runs[0].trades
    assert len(rows) == len(trades)
    by_key = {(r.timeframe, r.analysis_open_time): r for r in rows}
    for trade in trades:
        row = by_key[(trade.timeframe, trade.analysis_open_time)]
        assert row.audit["reference_entry"] == str(trade.reference_entry)
        assert row.audit["stop"] == str(trade.stop)
        assert row.audit["risk_distance"] == str(trade.risk_distance)
        tp1 = trade.target_outcomes[0]
        assert row.tp1_outcome == str(tp1.outcome)


def test_features_are_exactly_the_frozen_columns(ml_rows_btc):
    rows, *_ = ml_rows_btc
    for r in rows:
        assert set(r.features) == set(MODEL_FEATURE_COLUMNS_V0_1)


def test_collector_raises_on_replay_identity_mismatch(tmp_path, monkeypatch):
    from research.ml_dataset import collector as collector_mod

    data_dir, _manifest = write_v0_2_dataset(tmp_path, symbols=("BTCUSDT",))
    run = run_symbol_segmented("BTCUSDT", data_dir)

    real_evaluate_signal = collector_mod.evaluate_signal

    def _tampered(row):
        decision = real_evaluate_signal(row)
        if decision.raw_score is not None:
            return decision.model_copy(update={"raw_score": decision.raw_score + 1})
        return decision

    monkeypatch.setattr(collector_mod, "evaluate_signal", _tampered)
    with pytest.raises(collector_mod.CollectorError):
        collector_mod._enrich_symbol("BTCUSDT", run.trades, data_dir)


def test_compute_row_id_deterministic_and_prefixed():
    kwargs = dict(
        symbol="BTCUSDT", timeframe="H1", side="BUY",
        analysis_open_time=datetime(2022, 6, 1, tzinfo=UTC),
        feature_version="features-v0.1", strategy_version="trend-baseline-v0.1",
        risk_version="risk-v0.1",
    )
    a = compute_row_id(**kwargs)
    b = compute_row_id(**kwargs)
    assert a == b
    assert a.startswith("vsignal-ml-row-v1:")
    assert len(a.split(":", 1)[1]) == 64


def test_compute_row_id_changes_with_any_identity_field():
    base = dict(
        symbol="BTCUSDT", timeframe="H1", side="BUY",
        analysis_open_time=datetime(2022, 6, 1, tzinfo=UTC),
        feature_version="features-v0.1", strategy_version="trend-baseline-v0.1",
        risk_version="risk-v0.1",
    )
    a = compute_row_id(**base)
    b = compute_row_id(**{**base, "side": "SELL"})
    assert a != b
