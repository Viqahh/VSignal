"""Mandatory reconciliation against the accepted, immutable Phase 8
``baseline-eval-v0.2`` evidence (§9 / §26 of the R1 prompt).

R1 must prove it is studying the *exact same* accepted trades Phase 8 studied.
If any check here fails, R1 is ``BLOCKED`` and subgroup analysis must not run.

Reuses the accepted, unchanged ``evaluate_from_runs`` / ``build_leakage_evidence``
on the *same* ``SymbolRun``s the R1 collector already computed (never a second,
redundant full segmented backtest per symbol) and diffs the reproduction
against the committed JSON.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC
from pathlib import Path

from research.phase8 import protocol_v0_2 as V2
from research.phase8.acquire import DATA_DIR, RESULTS_DIR, seg_snapshot_path
from research.phase8.dataset_io import content_sha256, read_snapshot
from research.phase8.evaluate import SymbolRun, _check_manifest_v2, evaluate_from_runs
from research.phase8.leakage import build_leakage_evidence

PHASE8_V0_2_DIR = RESULTS_DIR / "baseline-eval-v0.2"


class ReconciliationError(RuntimeError):
    """A committed Phase 8 evidence check failed. R1 = BLOCKED."""


def _iso(dt) -> str:
    return dt.astimezone(UTC).isoformat()


def _load_json(path: Path) -> dict:
    if not path.exists():
        raise ReconciliationError(f"missing committed Phase 8 evidence: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_committed_manifest(results_dir: Path = RESULTS_DIR) -> dict:
    return _load_json(results_dir / "baseline-eval-v0.2" / "DATASET_MANIFEST.json")


def load_committed_evaluation(results_dir: Path = RESULTS_DIR) -> dict:
    return _load_json(results_dir / "baseline-eval-v0.2" / "BASELINE_EVALUATION.json")


def verify_snapshot_hashes(manifest: dict, data_dir: Path = DATA_DIR) -> list[dict]:
    """Verify every local raw snapshot's content hash matches the manifest
    before reusing it — never trust a stale/partial local file silently."""
    checks: list[dict] = []
    for series in manifest["series"]:
        path = seg_snapshot_path(series["symbol"], series["timeframe"], series["segment"], data_dir)
        ok = path.exists()
        if ok:
            candles = read_snapshot(path)
            actual_hash = content_sha256(candles)
            ok = actual_hash == series["canonical_content_sha256"] and len(candles) == series[
                "candle_count"
            ]
        checks.append(
            {
                "check": f"snapshot_hash:{series['symbol']}:{series['timeframe']}:"
                f"{series['segment']}",
                "ok": ok,
                "detail": f"{series['symbol']}/{series['timeframe']}/{series['segment']}: "
                f"{'matches' if ok else 'MISSING or MISMATCHES'} manifest",
            }
        )
    return checks


def _segment_meta(runs: Sequence[SymbolRun], manifest: dict) -> dict:
    return {
        "incident_id": V2.INCIDENT_ID,
        "excluded_interval": {"start": _iso(V2.INCIDENT_START), "end": _iso(V2.INCIDENT_END)},
        "segments": [
            {"name": n, "start": _iso(lo), "end": _iso(hi)} for n, lo, hi in V2.SEGMENTS
        ],
        "expected_included_per_symbol": dict(V2.EXPECTED_INCLUDED_PER_SYMBOL),
        "expected_included_total": V2.EXPECTED_INCLUDED_TOTAL,
        "actual_included_total": manifest.get("actual_included_candles"),
        "post_incident_warmup_excluded_rows_total": sum(
            r.post_incident_warmup_excluded_rows for r in runs
        ),
        "segment_boundary_incomplete_entries": {
            "SEGMENT_A": sum(
                r.segment_counters.get("SEGMENT_A", {}).get("incomplete_signal_entries", 0)
                for r in runs
            ),
            "SEGMENT_B": sum(
                r.segment_counters.get("SEGMENT_B", {}).get("incomplete_signal_entries", 0)
                for r in runs
            ),
        },
    }


def reproduce_v0_2_from_runs(
    runs: Sequence[SymbolRun], *, manifest: dict, strict: bool = True
) -> dict:
    """Exactly mirrors ``research.phase8.evaluate.run_evaluation_v0_2`` but reuses
    the already-computed ``runs`` instead of re-running the segmented backtest a
    second time. Same manifest checks, same leakage evidence, same
    ``evaluate_from_runs`` call — never a re-implementation of Phase 8's own
    aggregation."""
    _check_manifest_v2(manifest, strict=strict)
    seg_versions: dict[str, str] = {}
    for r in runs:
        for seg, ver in r.phase7_dataset_versions.items():
            seg_versions[f"{r.symbol}/{seg}"] = ver
    leak = build_leakage_evidence(
        manifest=manifest,
        per_symbol_phase7_versions=seg_versions,
        counts_validated=strict,
        expected_total=V2.EXPECTED_INCLUDED_TOTAL,
        actual_total=manifest.get("actual_included_candles", 0),
    )
    return evaluate_from_runs(
        runs,
        protocol_mod=V2,
        manifest=manifest,
        leakage_evidence=leak,
        segment_meta=_segment_meta(runs, manifest),
    )


def reconcile_runs_with_phase8(
    runs: Sequence[SymbolRun], *, results_dir: Path = RESULTS_DIR, data_dir: Path = DATA_DIR
) -> tuple[dict, dict, list[dict]]:
    """Reproduce the accepted ``baseline-eval-v0.2`` evaluation from the R1
    collector's own (hash-verified) runs and diff it against the committed,
    immutable evidence. Returns ``(committed, reproduced, checks)``."""
    manifest = load_committed_manifest(results_dir)
    committed = load_committed_evaluation(results_dir)

    checks = verify_snapshot_hashes(manifest, data_dir)
    reproduced = reproduce_v0_2_from_runs(runs, manifest=manifest, strict=True)

    def _eq(name: str, a, b) -> None:
        checks.append({"check": name, "ok": a == b, "detail": f"{a!r} vs {b!r}"})

    _eq(
        "diagnostic_accepted_signals_matches_committed",
        reproduced["overall"]["accepted_signals"],
        committed["overall"]["accepted_signals"],
    )
    _eq(
        "diagnostic_accepted_signals_equals_186158",
        reproduced["overall"]["accepted_signals"],
        186158,
    )
    _eq(
        "diagnostic_decision_opportunities_matches_committed",
        reproduced["overall"]["decision_opportunities"],
        committed["overall"]["decision_opportunities"],
    )
    for pol_r, pol_c in zip(reproduced["policies"], committed["policies"], strict=True):
        level = pol_r["target_level"]
        _eq(
            f"tp{level}_evaluated_matches_committed",
            pol_r["overall_base"]["evaluated_signals"],
            pol_c["overall_base"]["evaluated_signals"],
        )
        _eq(
            f"tp{level}_insufficient_data_matches_committed",
            pol_r["overall_base"]["insufficient_data"],
            pol_c["overall_base"]["insufficient_data"],
        )
        _eq(
            f"tp{level}_base_net_expectancy_exact_match_committed",
            pol_r["overall_base"]["net_expectancy_r"],
            pol_c["overall_base"]["net_expectancy_r"],
        )
        _eq(
            f"tp{level}_gate_classification_matches_committed",
            pol_r["gate"]["classification"],
            pol_c["gate"]["classification"],
        )
    _eq(
        "research_disposition_matches_committed",
        reproduced["research_disposition"]["overall"],
        committed["research_disposition"]["overall"],
    )
    _eq("reproduced_reconciliation_all_ok", reproduced["reconciliation"]["all_ok"], True)

    all_ok = all(c["ok"] for c in checks)
    if not all_ok:
        failed = [c["check"] for c in checks if not c["ok"]]
        raise ReconciliationError(f"R1 = BLOCKED — reconciliation failed: {failed}")

    return committed, reproduced, checks
