"""§9/§26 reconciliation mechanics — synthetic dataset, no live Binance and no
dependency on the (large, gitignored) real Phase 8 snapshots."""

from __future__ import annotations

from research.baseline_diagnosis.verify import (
    reproduce_v0_2_from_runs,
    verify_snapshot_hashes,
)
from research.phase8.evaluate import run_symbol_segmented

from .conftest import write_v0_2_dataset


def test_verify_snapshot_hashes_pass_for_freshly_written_snapshots(tmp_path):
    data_dir, manifest = write_v0_2_dataset(tmp_path)
    checks = verify_snapshot_hashes(manifest, data_dir)
    assert checks
    assert all(c["ok"] for c in checks)


def test_verify_snapshot_hashes_detect_tampering(tmp_path):
    data_dir, manifest = write_v0_2_dataset(tmp_path)
    # corrupt the recorded hash for one series
    manifest["series"][0]["canonical_content_sha256"] = "0" * 64
    checks = verify_snapshot_hashes(manifest, data_dir)
    assert any(not c["ok"] for c in checks)


def test_reproduce_v0_2_from_runs_is_deterministic(tmp_path):
    data_dir, manifest = write_v0_2_dataset(tmp_path)
    runs = [run_symbol_segmented("BTCUSDT", data_dir)]
    a = reproduce_v0_2_from_runs(runs, manifest=manifest, strict=False)
    b = reproduce_v0_2_from_runs(runs, manifest=manifest, strict=False)
    assert a == b
    assert a["baseline_evaluation_version"] == "baseline-eval-v0.2"
    assert a["reconciliation"]["all_ok"] is True
