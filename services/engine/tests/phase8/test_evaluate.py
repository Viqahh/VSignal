"""Baseline evaluation: aggregation determinism, TP preservation, annual
filtering, cost re-pricing equivalence, reconciliation (§11, §14, §15, §36, §38)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.backtest import Outcome, run_backtest
from app.backtest.metrics import group_metrics
from research.phase8 import dataset_io as dio
from research.phase8.analysis import _O, _T, assign_year
from research.phase8.evaluate import _reprice_pairs, run_evaluation
from research.phase8.protocol import COST_SCENARIOS, TP_LEVELS

from .conftest import make_candles

START = datetime(2022, 6, 1, tzinfo=UTC)


def _write_symbol(data_dir, symbol):
    series = {
        "M15": make_candles(2400, symbol=symbol, timeframe="M15", start=START),
        "H1": make_candles(2400, symbol=symbol, timeframe="H1", start=START),
        "H4": make_candles(1200, symbol=symbol, timeframe="H4", start=START),
    }
    idents = []
    for tf, candles in series.items():
        dio.write_snapshot(data_dir / f"{symbol}_{tf}.jsonl.gz", candles)
        idents.append(dio.series_identity(symbol, tf, candles))
    return idents


@pytest.fixture
def synthetic_manifest(tmp_path):
    idents: list[dict] = []
    for symbol in ("BTCUSDT", "ETHUSDT"):
        idents += _write_symbol(tmp_path, symbol)
    return tmp_path, dio.build_manifest(idents)


def test_evaluation_is_deterministic_and_preserves_all_tp_policies(synthetic_manifest):
    data_dir, manifest = synthetic_manifest
    a = run_evaluation(data_dir=data_dir, manifest=manifest, strict=False)
    b = run_evaluation(data_dir=data_dir, manifest=manifest, strict=False)
    assert a == b

    assert [p["target_level"] for p in a["policies"]] == [1, 2, 3]
    for p in a["policies"]:
        assert set(p["cost_sensitivity"]) == {
            "ZERO_COST_DIAGNOSTIC", "BASE", "STRESS_MEDIUM", "STRESS_HIGH",
        }
        assert p["gate"]["classification"] in {"SUPPORTED", "NOT_SUPPORTED", "INCONCLUSIVE"}
    assert a["research_disposition"]["overall"] in {
        "SUPPORTED_FOR_FURTHER_RESEARCH", "NOT_SUPPORTED", "INCONCLUSIVE",
    }


def test_reconciliation_all_ok(synthetic_manifest):
    data_dir, manifest = synthetic_manifest
    result = run_evaluation(data_dir=data_dir, manifest=manifest, strict=False)
    assert result["reconciliation"]["all_ok"] is True
    for p in result["policies"]:
        o = p["overall_base"]
        assert o["wins"] + o["losses"] + o["expired"] == o["evaluated_signals"]
        for dim in ("by_symbol", "by_timeframe", "by_side"):
            assert sum(r["evaluated_signals"] for _, r in p[dim]) == o["evaluated_signals"]
        assert sum(y["evaluated_signals"] for y in p["annual"]) == o["evaluated_signals"]


def test_cost_scenarios_do_not_change_wle_counts(synthetic_manifest):
    data_dir, manifest = synthetic_manifest
    result = run_evaluation(data_dir=data_dir, manifest=manifest, strict=False)
    for p in result["policies"]:
        base = p["cost_sensitivity"]["BASE"]
        for name, row in p["cost_sensitivity"].items():
            assert (row["wins"], row["losses"], row["expired"]) == (
                base["wins"], base["losses"], base["expired"]
            ), name


def test_annual_buckets_filter_by_analysis_timestamp_without_resetting_warmup(synthetic_manifest):
    data_dir, manifest = synthetic_manifest
    result = run_evaluation(data_dir=data_dir, manifest=manifest, strict=False)
    # the run is a single pass (warm-up not reset); years only *partition* it
    for p in result["policies"]:
        years = {y["year"] for y in p["annual"] if y["evaluated_signals"] > 0}
        assert years <= {"2022", "2023", "2024", "2025"}


def test_assign_year_boundaries():
    assert assign_year(datetime(2022, 1, 1, tzinfo=UTC)) == "2022"
    assert assign_year(datetime(2022, 12, 31, 23, 59, tzinfo=UTC)) == "2022"
    assert assign_year(datetime(2023, 1, 1, tzinfo=UTC)) == "2023"
    assert assign_year(datetime(2026, 1, 1, tzinfo=UTC)) is None
    assert assign_year(datetime(2021, 12, 31, tzinfo=UTC)) is None


# --------------------------------------------------------------------------- #
# §14 mandatory: Phase 8 re-pricing == a full run_backtest at that config
# --------------------------------------------------------------------------- #

def test_cost_repricing_matches_full_backtest_rerun():
    symbol = "BTCUSDT"
    datasets = {
        (symbol, "H1"): make_candles(1600, symbol=symbol, timeframe="H1", start=START, amp=5.0),
    }
    base_series = [(symbol, "H1")]

    base_report = run_backtest(datasets, base_series=base_series, config=COST_SCENARIOS["BASE"])
    for scenario in ("ZERO_COST_DIAGNOSTIC", "BASE", "STRESS_MEDIUM", "STRESS_HIGH"):
        cfg = COST_SCENARIOS[scenario]
        full = run_backtest(datasets, base_series=base_series, config=cfg)
        for level_index, (level, _rr) in enumerate(TP_LEVELS):
            repriced = _reprice_pairs(base_report.trades, level_index, cfg)
            full_pairs = [
                (
                    _T(t.symbol, t.timeframe, t.side, t.analysis_open_time),
                    _O(to.outcome, to.gross_r, to.net_r),
                )
                for t in full.trades
                for to in (t.target_outcomes[level_index],)
            ]
            # per-trade net R identical
            assert [o.net_r for _, o in repriced] == [o.net_r for _, o in full_pairs], scenario
            assert [o.gross_r for _, o in repriced] == [o.gross_r for _, o in full_pairs], scenario
            # aggregate metrics identical
            g_re = group_metrics(repriced)
            g_full = group_metrics(full_pairs)
            assert g_re == g_full, (scenario, level)


def test_higher_adverse_cost_cannot_improve_a_trade_net_r():
    symbol = "BTCUSDT"
    rows = make_candles(1400, symbol=symbol, timeframe="H1", start=START, amp=5.0)
    datasets = {(symbol, "H1"): rows}
    report = run_backtest(datasets, base_series=[(symbol, "H1")], config=COST_SCENARIOS["BASE"])
    for level_index in range(3):
        base = _reprice_pairs(report.trades, level_index, COST_SCENARIOS["BASE"])
        high = _reprice_pairs(report.trades, level_index, COST_SCENARIOS["STRESS_HIGH"])
        for (_, b), (_, h) in zip(base, high, strict=True):
            if b.outcome is Outcome.INSUFFICIENT_DATA:
                continue
            assert h.net_r <= b.net_r
