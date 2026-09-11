"""§14/§28 reconciliation against committed Phase 8 evidence — exercised
against a synthetic, self-consistent committed evaluation (``strict=False``)
so the test never needs the real 186158-row official dataset."""

from __future__ import annotations

import json

import pytest

from research.baseline_diagnosis.verify import reproduce_v0_2_from_runs
from research.ml_dataset.verify import ReconciliationError, reconcile_rows_with_phase8
from research.phase8 import protocol_v0_2 as V2
from research.phase8.evaluate import run_symbol_segmented
from tests.baseline_diagnosis.conftest import write_v0_2_dataset


def _write_committed(results_dir, manifest, evaluation):
    out = results_dir / "baseline-eval-v0.2"
    out.mkdir(parents=True, exist_ok=True)
    (out / "DATASET_MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
    (out / "BASELINE_EVALUATION.json").write_text(json.dumps(evaluation), encoding="utf-8")


@pytest.fixture
def synthetic_phase8(tmp_path, monkeypatch):
    symbols = ("BTCUSDT",)
    data_dir, manifest = write_v0_2_dataset(tmp_path / "data", symbols=symbols)
    monkeypatch.setattr(V2, "SYMBOLS", symbols)
    runs = [run_symbol_segmented(s, data_dir) for s in symbols]
    evaluation = reproduce_v0_2_from_runs(runs, manifest=manifest, strict=False)

    results_dir = tmp_path / "results"
    _write_committed(results_dir, manifest, evaluation)
    return data_dir, results_dir, runs


def test_reconciliation_passes_for_a_self_consistent_synthetic_dataset(
    synthetic_phase8,
):
    from research.ml_dataset.collector import collect

    data_dir, results_dir, _runs = synthetic_phase8
    rows, runs = collect(data_dir=data_dir)
    _manifest, checks = reconcile_rows_with_phase8(
        rows, runs, data_dir=data_dir, results_dir=results_dir, strict=False
    )
    assert all(c["ok"] for c in checks)


def test_reconciliation_blocks_on_a_tampered_committed_count(synthetic_phase8, tmp_path):
    from research.ml_dataset.collector import collect

    data_dir, results_dir, _runs = synthetic_phase8
    rows, runs = collect(data_dir=data_dir)

    # corrupt the committed evaluation's TP1 evaluated count
    eval_path = results_dir / "baseline-eval-v0.2" / "BASELINE_EVALUATION.json"
    evaluation = json.loads(eval_path.read_text())
    evaluation["policies"][0]["overall_base"]["evaluated_signals"] += 1
    eval_path.write_text(json.dumps(evaluation), encoding="utf-8")

    with pytest.raises(ReconciliationError):
        reconcile_rows_with_phase8(
            rows, runs, data_dir=data_dir, results_dir=results_dir, strict=False
        )
