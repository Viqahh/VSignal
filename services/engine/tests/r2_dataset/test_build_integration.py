"""End-to-end R2A build on a small synthetic (hand-built, fast) segmented
dataset — exercises collection, reconciliation, splits, leakage, and
determinism, without a real multi-year candle pipeline."""

from __future__ import annotations

from research.r2_dataset import build as build_mod
from tests.baseline_diagnosis.conftest import write_v0_2_dataset

_SMALL = dict(n_m15=200, n_h1=200, n_h4=200)


def _build_kwargs(tmp_path):
    data_dir, manifest = write_v0_2_dataset(tmp_path, symbols=("BTCUSDT",), **_SMALL)
    return dict(
        symbols=("BTCUSDT",), data_dir=data_dir,
        expected_source_dataset_id=manifest["phase8_dataset_id"],
    )


def test_run_build_end_to_end(tmp_path):
    result = build_mod.run_build(**_build_kwargs(tmp_path))
    assert len(result["rows"]) > 0
    assert result["leakage"]["critical_fail"] is False
    m = result["manifest"]
    assert m["candidate_opportunity_count"] == len(result["rows"])
    assert m["label_available_count"] + m["unavailable_count"] == len(result["rows"])
    assert m["BUY_count"] + m["SELL_count"] + m["NO_TRADE_count"] == m["label_available_count"]


def test_determinism_two_real_builds_match(tmp_path):
    kwargs = _build_kwargs(tmp_path)
    a = build_mod.run_build(**kwargs)
    b = build_mod.run_build(**kwargs)

    assert a["manifest"]["dataset_version"] == b["manifest"]["dataset_version"]
    assert [r.row_id for r in a["rows"]] == [r.row_id for r in b["rows"]]
    assert a["class_distribution"] == b["class_distribution"]
    assert a["split_manifest"] == b["split_manifest"]


def test_check_determinism_helper_passes_and_updates_leakage_item_25(tmp_path):
    repro = build_mod.check_determinism(**_build_kwargs(tmp_path))
    assert repro["all_ok"] is True, [c for c in repro["checks"] if not c["ok"]]


def test_reconciliation_matches_candidate_universe(tmp_path):
    result = build_mod.run_build(**_build_kwargs(tmp_path))
    totals = result["reconciliation_totals"]
    assert totals["candidate_opportunities"] == totals["feature_ready_count"]
    assert (
        totals["label_available_count"] + totals["unavailable_count"]
        == totals["candidate_opportunities"]
    )


def test_no_phase4_reconciliation_field_exists(tmp_path):
    result = build_mod.run_build(**_build_kwargs(tmp_path))
    for by_timeframe in result["reconciliation"].values():
        for by_segment in by_timeframe.values():
            for counts in by_segment.values():
                assert "accepted_signal_count" not in counts
                assert "trend_baseline_count" not in counts
