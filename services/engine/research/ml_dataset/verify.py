"""Mandatory reconciliation against the accepted, immutable Phase 8
``baseline-eval-v0.2`` (and Research Interlude R1) evidence (§14, §28).

If any check here fails, Phase 11 is ``BLOCKED`` and the dataset must not be
produced as official evidence.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from research.baseline_diagnosis.verify import load_committed_evaluation as _load_p8_evaluation
from research.baseline_diagnosis.verify import load_committed_manifest as _load_p8_manifest
from research.baseline_diagnosis.verify import reproduce_v0_2_from_runs, verify_snapshot_hashes
from research.phase8.acquire import DATA_DIR
from research.phase8.acquire import RESULTS_DIR as PHASE8_RESULTS_DIR
from research.phase8.evaluate import SymbolRun

from .protocol import (
    EXPECTED_CANDIDATE_ROWS,
    EXPECTED_TP1_LABELED_ROWS,
    EXPECTED_TP1_UNAVAILABLE_ROWS,
    SOURCE_PHASE8_DATASET_ID,
)
from .schema import MLDatasetRow

R1_RESULTS_DIR = (
    Path(__file__).resolve().parents[2] / "research" / "baseline_diagnosis" / "results"
)


class ReconciliationError(RuntimeError):
    """A committed Phase 8 / R1 evidence check failed. Phase 11 = BLOCKED."""


def _load_json(path: Path) -> dict:
    if not path.exists():
        raise ReconciliationError(f"missing committed evidence: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def verify_r1_evidence_present_and_ok() -> dict:
    recon = _load_json(R1_RESULTS_DIR / "RECONCILIATION.json")
    if recon.get("status") != "OK" or not all(c["ok"] for c in recon.get("checks", [])):
        raise ReconciliationError("R1 evidence RECONCILIATION.json is not all-OK")
    return recon


def reconcile_rows_with_phase8(
    rows: Sequence[MLDatasetRow],
    runs: Sequence[SymbolRun],
    *,
    data_dir: Path = DATA_DIR,
    results_dir: Path = PHASE8_RESULTS_DIR,
    strict: bool = True,
) -> tuple[dict, list[dict]]:
    """``strict=True`` (the official build) additionally requires the frozen
    ``186158`` / ``186075`` / ``83`` universe constants and the frozen source
    dataset id — ``strict=False`` is for tests against small synthetic
    fixtures, which still get every self-consistency check below."""
    manifest = _load_p8_manifest(results_dir)
    if strict and manifest["phase8_dataset_id"] != SOURCE_PHASE8_DATASET_ID:
        raise ReconciliationError(
            f"manifest phase8_dataset_id {manifest['phase8_dataset_id']!r} != frozen "
            f"SOURCE_PHASE8_DATASET_ID {SOURCE_PHASE8_DATASET_ID!r}"
        )

    checks: list[dict] = verify_snapshot_hashes(manifest, data_dir)
    reproduced = reproduce_v0_2_from_runs(runs, manifest=manifest, strict=strict)
    committed_evaluation = _load_p8_evaluation(results_dir)

    def _eq(name: str, a, b) -> None:
        checks.append({"check": name, "ok": a == b, "detail": f"{a!r} vs {b!r}"})

    # The reproduction from `runs` must itself exact-match the committed
    # evidence (not merely be internally self-consistent) — the same lesson
    # R1 learned the hard way from Decimal summation-order sensitivity.
    _eq(
        "reproduced_accepted_signals_matches_committed",
        reproduced["overall"]["accepted_signals"],
        committed_evaluation["overall"]["accepted_signals"],
    )
    for pol_r, pol_c in zip(reproduced["policies"], committed_evaluation["policies"], strict=True):
        level = pol_r["target_level"]
        _eq(
            f"reproduced_tp{level}_evaluated_matches_committed",
            pol_r["overall_base"]["evaluated_signals"],
            pol_c["overall_base"]["evaluated_signals"],
        )
        _eq(
            f"reproduced_tp{level}_net_expectancy_exact_match_committed",
            pol_r["overall_base"]["net_expectancy_r"],
            pol_c["overall_base"]["net_expectancy_r"],
        )

    tp1 = reproduced["policies"][0]["overall_base"]
    if strict:
        _eq("candidate_rows_equals_186158", len(rows), EXPECTED_CANDIDATE_ROWS)
    _eq(
        "candidate_rows_equals_phase8_accepted_signals",
        len(rows),
        reproduced["overall"]["accepted_signals"],
    )
    labeled = sum(1 for r in rows if r.label_available)
    unavailable = sum(1 for r in rows if not r.label_available)
    if strict:
        _eq("tp1_labeled_rows_equals_186075", labeled, EXPECTED_TP1_LABELED_ROWS)
    _eq("tp1_labeled_rows_equals_phase8_tp1_evaluated", labeled, tp1["evaluated_signals"])
    if strict:
        _eq("tp1_unavailable_rows_equals_83", unavailable, EXPECTED_TP1_UNAVAILABLE_ROWS)
    _eq(
        "tp1_unavailable_rows_equals_phase8_tp1_insufficient_data",
        unavailable,
        tp1["insufficient_data"],
    )

    wins = sum(1 for r in rows if r.label_tp1_success == 1)
    losses_or_expired = sum(1 for r in rows if r.label_tp1_success == 0)
    _eq("win_count_equals_phase8_tp1_wins", wins, tp1["wins"])
    _eq(
        "loss_plus_expired_count_equals_phase8_tp1_losses_plus_expired",
        losses_or_expired,
        tp1["losses"] + tp1["expired"],
    )

    for dim_name, key in (("symbol", lambda r: r.symbol), ("timeframe", lambda r: r.timeframe),
                          ("side", lambda r: r.side)):
        counts: dict[str, int] = {}
        for r in rows:
            counts[key(r)] = counts.get(key(r), 0) + 1
        checks.append(
            {
                "check": f"{dim_name}_counts_sum_to_candidate_total",
                "ok": sum(counts.values()) == len(rows),
                "detail": f"{counts}",
            }
        )

    all_ok = all(c["ok"] for c in checks)
    if not all_ok:
        failed = [c["check"] for c in checks if not c["ok"]]
        raise ReconciliationError(f"Phase 11 = BLOCKED — reconciliation failed: {failed}")

    return manifest, checks
