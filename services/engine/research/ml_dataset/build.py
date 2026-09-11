"""Orchestrates Phase 11: verify -> collect -> split -> leakage audit ->
write the evidence files under ``results/``. Never overwrites Phase 8 or R1
evidence. Raw rows are written under the gitignored ``data/`` directory.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from research.phase8.evaluate import SymbolRun

from . import schema as schema_mod
from .collector import collect
from .leakage import build_leakage_evidence
from .protocol import (
    DATASET_PROTOCOL_VERSION,
    HOLDOUT_START,
    SOURCE_PHASE8_DATASET_ID,
)
from .schema import MLDatasetRow
from .serialize import dataset_version as compute_dataset_version
from .serialize import write_rows
from .splits import build_split_manifest
from .verify import (
    ReconciliationError,
    reconcile_rows_with_phase8,
    verify_r1_evidence_present_and_ok,
)

RESULTS_DIR = Path(__file__).resolve().parent / "results"
DATA_DIR = Path(__file__).resolve().parent / "data" / "ml-dataset-v0.1"
ROWS_PATH = DATA_DIR / "rows.jsonl.gz"


def _sha256_of_json(obj: dict) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _class_counts(rows) -> dict:
    labeled = [r for r in rows if r.label_available]
    pos = sum(1 for r in labeled if r.label_tp1_success == 1)
    neg = sum(1 for r in labeled if r.label_tp1_success == 0)
    total = len(labeled)
    return {
        "positive_count": pos,
        "negative_count": neg,
        "positive_rate": pos / total if total else None,
        "negative_rate": neg / total if total else None,
    }


def _breakdown(rows, key) -> dict:
    groups: dict[str, list] = {}
    for r in rows:
        groups.setdefault(key(r), []).append(r)
    return {k: _class_counts(v) for k, v in sorted(groups.items())}


def build_label_distribution(rows, split_manifest: dict) -> dict:
    from research.phase8.protocol import YEAR_BUCKETS

    def year_of(r):
        for label, lo, hi in YEAR_BUCKETS:
            if lo <= r.analysis_open_time < hi:
                return label
        return "OTHER"

    by_fold = {}
    for fold in split_manifest["walk_forward_folds"]:
        by_fold[f"{fold['fold_id']}_train"] = {
            "positive_count": fold["class_counts_train"]["positive"],
            "negative_count": fold["class_counts_train"]["negative"],
            "positive_rate": (
                fold["class_counts_train"]["positive"] / fold["class_counts_train"]["total"]
                if fold["class_counts_train"]["total"]
                else None
            ),
        }
        val_counts = fold["class_counts_validation"]
        by_fold[f"{fold['fold_id']}_validation"] = {
            "positive_count": val_counts["positive"],
            "negative_count": val_counts["negative"],
            "positive_rate": (
                val_counts["positive"] / val_counts["total"] if val_counts["total"] else None
            ),
        }
    internal = split_manifest["internal_final"]
    by_fold["INTERNAL_FINAL_refit"] = {
        "positive_count": internal["class_counts_refit"]["positive"],
        "negative_count": internal["class_counts_refit"]["negative"],
    }
    by_fold["INTERNAL_FINAL_internal_test"] = {
        "positive_count": internal["class_counts_internal_test"]["positive"],
        "negative_count": internal["class_counts_internal_test"]["negative"],
    }

    return {
        "overall": _class_counts(rows),
        "by_symbol": _breakdown(rows, lambda r: r.symbol),
        "by_timeframe": _breakdown(rows, lambda r: r.timeframe),
        "by_side": _breakdown(rows, lambda r: r.side),
        "by_calendar_year": _breakdown(rows, year_of),
        "by_walk_forward_fold": by_fold,
    }


def build_dataset_manifest(
    rows: list[MLDatasetRow],
    runs: list[SymbolRun],
    *,
    phase8_manifest: dict,
    schema_artifact: dict,
    split_manifest: dict,
) -> dict:
    labeled = sum(1 for r in rows if r.label_available)
    unavailable = len(rows) - labeled
    phase7_versions: dict[str, dict[str, str]] = {
        r.symbol: dict(r.phase7_dataset_versions) for r in runs
    }
    return {
        "dataset_protocol_version": DATASET_PROTOCOL_VERSION,
        "dataset_version": compute_dataset_version(rows),
        "feature_schema_version": schema_artifact["feature_schema_version"],
        "label_version": schema_artifact["label_version"],
        "source_phase8_dataset_id": SOURCE_PHASE8_DATASET_ID,
        "source_phase8_manifest_sha256": _sha256_of_json(phase8_manifest),
        "feature_version": schema_artifact["versions"]["feature_version"],
        "strategy_version": schema_artifact["versions"]["strategy_version"],
        "risk_version": schema_artifact["versions"]["risk_version"],
        "backtest_version": "backtest-v0.1",
        "candidate_row_count": len(rows),
        "labeled_row_count": labeled,
        "unlabeled_insufficient_count": unavailable,
        "first_analysis_time": rows[0].analysis_open_time.isoformat() if rows else None,
        "last_analysis_time": rows[-1].analysis_open_time.isoformat() if rows else None,
        "symbols": sorted({r.symbol for r in rows}),
        "timeframes": sorted({r.timeframe for r in rows}),
        "sides": sorted({r.side for r in rows}),
        "phase7_dataset_versions_by_symbol_segment": phase7_versions,
        "canonical_rows_sha256": compute_dataset_version(rows).split(":", 1)[1],
        "schema_sha256": _sha256_of_json(schema_artifact),
        "split_manifest_sha256": _sha256_of_json(split_manifest),
    }


def build_leakage_audit_md(evidence_dict: dict) -> str:
    lines = ["# Phase 11 Leakage Audit (`ml-dataset-v0.1`)", ""]
    lines.append(f"has_fail: **{evidence_dict['has_fail']}**")
    lines.append(f"critical_fail: **{evidence_dict['critical_fail']}**")
    lines.append("")
    for item in evidence_dict["items"]:
        crit = " (CRITICAL)" if item["critical"] else ""
        lines.append(f"## {item['index']}. {item['title']}{crit}")
        lines.append(f"**{item['status']}** — {item['evidence']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def build_dataset_build_report(
    *, manifest: dict, split_manifest: dict, label_distribution: dict, leakage: dict
) -> str:
    tp1 = label_distribution["overall"]
    lines = [
        "# VSignal Phase 11 — Dataset Build Report (`ml-dataset-v0.1`)",
        "",
        "1. **What exactly is one ML row?** One accepted `trend-baseline-v0.1` "
        "directional candidate signal (+ its accepted `risk-v0.1` trade plan) from "
        "the Phase 8 v0.2 discovery universe, identified by "
        "`(symbol, timeframe, side, analysis_open_time)`, carrying its causal "
        "features, its TP1 barrier-success label, and future-derived audit fields, "
        "kept in three separate nested objects.",
        "2. **What timestamp is the model allowed to know?** Information known at or "
        "before the close of analysis candle `t` only — the causal `FeatureRow` and "
        "the deterministic Phase 4 score/side/strength derived from row `t`. Next-bar "
        "entry, stop, targets, `expires_at`, and every outcome field are excluded.",
        "3. **What is the prediction target?** `label_tp1_success` — whether the "
        "accepted Phase 7 TP1 outcome was `WIN` (reach TP1 before SL within the "
        "frozen `risk-v0.1` horizon).",
        "4. **Why are expired rows label 0?** An expired setup did not reach TP1 "
        "before SL within the horizon — it did not satisfy the success criterion, "
        "so it is a negative example, like an explicit `LOSS`.",
        "5. **Why are `INSUFFICIENT_DATA` rows unlabeled?** Phase 7 could not resolve "
        "a barrier outcome (series truncation at the segment boundary) — there is no "
        "ground truth to assign; a synthetic label would be fabricated evidence.",
        f"6. **Which fields are model features?** Exactly the frozen "
        f"`MODEL_FEATURE_COLUMNS_V0_1` ({len(manifest.get('_feature_columns', []))} "
        "columns) — see `ML_DATASET_SCHEMA.json`.",
        "7. **Which fields are explicitly audit-only?** `tp1_resolution`, "
        "`tp1_gross_r`, `tp1_net_r_base`, `tp2_*`, `tp3_*`, `reference_entry`, "
        "`stop`, `risk_distance`, `expires_at` — present only under `row.audit`, "
        "never under `row.features`.",
        f"8. **How many candidate/labeled rows exist?** candidate="
        f"{manifest['candidate_row_count']}, labeled={manifest['labeled_row_count']}, "
        f"unavailable={manifest['unlabeled_insufficient_count']}.",
        f"9. **What is class balance?** positive={tp1['positive_count']} "
        f"({tp1['positive_rate']:.6f}), negative={tp1['negative_count']} "
        f"({tp1['negative_rate']:.6f}) over all labeled rows. Not model accuracy.",
        "10. **What are the chronological folds?** WF1 train "
        "[2022-01-01,2023-01-01) / validation [2023-01-01,2024-01-01); WF2 train "
        "[2022-01-01,2024-01-01) / validation [2024-01-01,2025-01-01); internal "
        "refit [2022-01-01,2025-01-01) / internal test [2025-01-01,2026-01-01) — "
        "not the external 2026 holdout.",
        "11. **How many rows are purged at each fold boundary?** "
        + "; ".join(
            f"{f['fold_id']}: train={f['purged_train_rows']} "
            f"validation={f['purged_validation_rows']}"
            for f in split_manifest["walk_forward_folds"]
        )
        + f"; INTERNAL_FINAL: refit={split_manifest['internal_final']['purged_refit_rows']} "
        f"test={split_manifest['internal_final']['purged_internal_test_rows']}.",
        "12. **Was any 2026 data accessed?** No. Guarded at collection time "
        f"(`reject_holdout_timestamp`, start {HOLDOUT_START.isoformat()}) and "
        "verified by the leakage audit.",
        "13. **Do source hashes match accepted Phase 8?** Yes — every local raw "
        "snapshot's content hash was re-verified against the committed "
        "`DATASET_MANIFEST.json` before reuse.",
        "14. **Does dataset reconciliation match Phase 8/R1?** Yes — candidate, "
        "labeled, and unavailable row counts, win/loss+expired counts, and "
        "symbol/timeframe/side totals all exact-match the committed Phase 8 v0.2 "
        "evidence; R1's own `RECONCILIATION.json` is confirmed all-OK.",
        f"15. **What dataset version was produced?** `{manifest['dataset_version']}`.",
        "",
        f"Leakage audit: has_fail={leakage['has_fail']}, critical_fail={leakage['critical_fail']}.",
    ]
    return "\n".join(lines) + "\n"


def run_build() -> dict:
    verify_r1_evidence_present_and_ok()
    rows, runs = collect()

    phase8_manifest, recon_checks = reconcile_rows_with_phase8(rows, runs)

    schema_artifact = schema_mod.build_dataset_schema_artifact()
    split_manifest = build_split_manifest(rows)
    label_distribution = build_label_distribution(rows, split_manifest)

    leak = build_leakage_evidence(rows=rows, split_manifest=split_manifest)
    leak_dict = leak.as_dict()
    if leak.critical_fail:
        raise ReconciliationError(
            f"Phase 11 = BLOCKED — leakage-critical FAIL: {leak_dict}"
        )

    manifest = build_dataset_manifest(
        rows, runs, phase8_manifest=phase8_manifest, schema_artifact=schema_artifact,
        split_manifest=split_manifest,
    )
    manifest["_feature_columns"] = schema_artifact["feature_fields"]

    return {
        "rows": rows,
        "manifest": manifest,
        "schema": schema_artifact,
        "split_manifest": split_manifest,
        "label_distribution": label_distribution,
        "leakage": leak_dict,
        "reconciliation_checks": recon_checks,
    }


def write_reports(result: dict, results_dir: Path = RESULTS_DIR) -> list[Path]:
    results_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    digest = write_rows(ROWS_PATH, result["rows"])
    assert f"{result['manifest']['dataset_version']}".endswith(digest)

    manifest_out = {k: v for k, v in result["manifest"].items() if k != "_feature_columns"}
    p = results_dir / "ML_DATASET_MANIFEST.json"
    p.write_text(json.dumps(manifest_out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    written.append(p)

    p = results_dir / "ML_DATASET_SCHEMA.json"
    p.write_text(json.dumps(result["schema"], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    written.append(p)

    p = results_dir / "SPLIT_MANIFEST.json"
    p.write_text(
        json.dumps(result["split_manifest"], indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    written.append(p)

    p = results_dir / "LABEL_DISTRIBUTION.json"
    p.write_text(
        json.dumps(result["label_distribution"], indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    written.append(p)

    p = results_dir / "LEAKAGE_AUDIT.md"
    p.write_text(build_leakage_audit_md(result["leakage"]), encoding="utf-8")
    written.append(p)

    p = results_dir / "DATASET_BUILD_REPORT.md"
    p.write_text(
        build_dataset_build_report(
            manifest=result["manifest"],
            split_manifest=result["split_manifest"],
            label_distribution=result["label_distribution"],
            leakage=result["leakage"],
        ),
        encoding="utf-8",
    )
    written.append(p)

    p = results_dir / "RECONCILIATION.json"
    p.write_text(
        json.dumps(
            {"status": "OK", "checks": result["reconciliation_checks"]}, indent=2, sort_keys=True
        )
        + "\n",
        encoding="utf-8",
    )
    written.append(p)

    return written


def main() -> int:
    try:
        result = run_build()
        written = write_reports(result)
    except ReconciliationError as exc:
        print(f"PHASE 11 BLOCKED: {exc}", file=sys.stderr)
        return 2

    m = result["manifest"]
    dist = result["label_distribution"]["overall"]
    print(f"ML dataset protocol: {DATASET_PROTOCOL_VERSION}")
    print(f"Source: {SOURCE_PHASE8_DATASET_ID}")
    print(f"Target: {m['label_version']}")
    print()
    print(f"Candidate rows: {m['candidate_row_count']}")
    print(f"Labeled rows: {m['labeled_row_count']}")
    print(f"Unlabeled insufficient: {m['unlabeled_insufficient_count']}")
    print()
    print(f"Positive: {dist['positive_count']}")
    print(f"Negative: {dist['negative_count']}")
    print(f"Positive rate: {dist['positive_rate']}")
    print()
    for fold in result["split_manifest"]["walk_forward_folds"]:
        print(
            f"{fold['fold_id']} train / validation: "
            f"{fold['eligible_train_rows']} / {fold['eligible_validation_rows']} "
            f"(purged {fold['purged_train_rows']} / {fold['purged_validation_rows']})"
        )
    internal = result["split_manifest"]["internal_final"]
    print(
        f"Internal refit / test: {internal['refit_eligible_rows']} / "
        f"{internal['internal_test_eligible_rows']} "
        f"(purged {internal['purged_refit_rows']} / {internal['purged_internal_test_rows']})"
    )
    print()
    print(f"Dataset: {m['dataset_version']}")
    print()
    print(f"Leakage audit: {'FAIL' if result['leakage']['has_fail'] else 'PASS'}")
    print("2026 holdout accessed: NO")
    print("Reports written:")
    print(f"  {ROWS_PATH}")
    for path in written:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
