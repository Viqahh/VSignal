"""Orchestrates R2A: verify source identity -> collect -> split -> leakage
audit -> write the evidence files under ``results/``. Never overwrites
Phase 8/11/12A/12R evidence. Raw rows are written under the gitignored
``data/`` directory. Never trains a model.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from research.phase8 import protocol_v0_2 as V2
from research.phase8.acquire import DATA_DIR as PHASE8_DATA_DIR
from research.phase8.acquire import seg_snapshot_path
from research.phase8.dataset_io import build_manifest_v2, read_snapshot, segment_series_identity

from . import schema as schema_mod
from .collector import CollectorError, collect
from .leakage import build_leakage_evidence
from .protocol import (
    DEVELOPMENT_END,
    DEVELOPMENT_START,
    R2_DATASET_PROTOCOL_VERSION,
    R2_DIRECTION_BARRIER_ATR,
    R2_HORIZON_BARS,
    SOURCE_PHASE8_DATASET_ID,
)
from .schema import R2DatasetRow
from .serialize import dataset_version as compute_dataset_version
from .serialize import write_rows
from .splits import build_split_manifest
from .verify import ReconciliationError, build_reconciliation_report, totals

RESULTS_DIR = Path(__file__).resolve().parent / "results"
DATA_DIR = Path(__file__).resolve().parent / "data" / "r2-full-market-dataset-v0.1"
ROWS_PATH = DATA_DIR / "rows.jsonl.gz"


class BuildError(RuntimeError):
    """A blocking source-identity/leakage failure. R2A = BLOCKED."""


def _sha256_of_json(obj: dict) -> str:
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def verify_source_dataset_id(
    data_dir: Path = PHASE8_DATA_DIR, *, symbols: tuple[str, ...] | None = None,
) -> tuple[str, dict]:
    """Re-derive the Phase 8 v0.2 dataset identity directly from the local
    segmented snapshot files, using the accepted Phase 8 hashing code
    unmodified (never a second hash implementation), and compare it to the
    frozen ``SOURCE_PHASE8_DATASET_ID``. ``symbols`` restricts which symbols
    are read — tests only; the real build always verifies the full frozen
    ``V2.SYMBOLS`` set (the default)."""
    identities = []
    for symbol in symbols or V2.SYMBOLS:
        for timeframe in V2.TIMEFRAMES:
            for seg_name, lo, hi in V2.SEGMENTS:
                path = seg_snapshot_path(symbol, timeframe, seg_name, data_dir)
                candles = read_snapshot(path)
                identities.append(
                    segment_series_identity(symbol, timeframe, seg_name, lo, hi, candles)
                )
    manifest = build_manifest_v2(
        identities, prefix=V2.PHASE8_DATASET_PREFIX, incident_id=V2.INCIDENT_ID,
        incident_start=V2.INCIDENT_START, incident_end=V2.INCIDENT_END, segments=V2.SEGMENTS,
        expected_included_total=V2.EXPECTED_INCLUDED_TOTAL,
    )
    return manifest["phase8_dataset_id"], manifest


def build_direction_distribution(rows: list[R2DatasetRow], split_manifest: dict) -> dict:
    def _counts(subset: list[R2DatasetRow]) -> dict:
        buy = sum(1 for r in subset if r.direction_class == "BUY")
        sell = sum(1 for r in subset if r.direction_class == "SELL")
        no_trade = sum(1 for r in subset if r.direction_class == "NO_TRADE")
        unavailable = sum(1 for r in subset if r.direction_class == "UNAVAILABLE")
        total = len(subset)
        directional = buy + sell
        return {
            "BUY": buy, "SELL": sell, "NO_TRADE": no_trade, "UNAVAILABLE": unavailable,
            "total": total,
            "buy_sell_ratio": (buy / sell) if sell else None,
            "directional_share": (directional / total) if total else None,
            "no_trade_share": (no_trade / total) if total else None,
            "unavailable_share": (unavailable / total) if total else None,
        }

    def _breakdown(key) -> dict:
        groups: dict[str, list[R2DatasetRow]] = {}
        for r in rows:
            groups.setdefault(key(r), []).append(r)
        return {k: _counts(v) for k, v in sorted(groups.items())}

    def year_of(r: R2DatasetRow) -> str:
        return str(r.analysis_open_time.year)

    from datetime import datetime as _dt

    by_fold: dict[str, dict] = {}
    for fold in split_manifest["walk_forward_folds"]:
        fold_id = fold["fold_id"]
        t_start = _dt.fromisoformat(fold["train_start"])
        t_end = _dt.fromisoformat(fold["train_end"])
        v_start = _dt.fromisoformat(fold["validation_start"])
        v_end = _dt.fromisoformat(fold["validation_end"])
        train = [r for r in rows if t_start <= r.analysis_open_time < t_end]
        val = [r for r in rows if v_start <= r.analysis_open_time < v_end]
        by_fold[f"{fold_id}_train"] = _counts(train)
        by_fold[f"{fold_id}_validation"] = _counts(val)

    return {
        "overall": _counts(rows),
        "by_symbol": _breakdown(lambda r: r.symbol),
        "by_timeframe": _breakdown(lambda r: r.timeframe),
        "by_calendar_year": _breakdown(year_of),
        "by_symbol_timeframe": _breakdown(lambda r: f"{r.symbol}:{r.timeframe}"),
        "by_walk_forward_fold": by_fold,
    }


def build_dataset_manifest(
    rows: list[R2DatasetRow], *, source_dataset_id: str, source_manifest: dict,
    schema_artifact: dict, split_manifest: dict,
) -> dict:
    labeled = sum(1 for r in rows if r.label_available)
    unavailable = len(rows) - labeled
    return {
        "dataset_protocol_version": R2_DATASET_PROTOCOL_VERSION,
        "dataset_version": compute_dataset_version(rows),
        "feature_schema_version": schema_artifact["feature_schema_version"],
        "label_version": schema_artifact["label_version"],
        "split_version": split_manifest["split_version"],
        "source_phase8_dataset_id": source_dataset_id,
        "source_snapshot_hashes_sha256": _sha256_of_json(source_manifest),
        "feature_version": schema_artifact["versions"]["feature_version"],
        "development_start": DEVELOPMENT_START.isoformat(),
        "development_end": DEVELOPMENT_END.isoformat(),
        "candidate_opportunity_count": len(rows),
        "label_available_count": labeled,
        "unavailable_count": unavailable,
        "BUY_count": sum(1 for r in rows if r.direction_class == "BUY"),
        "SELL_count": sum(1 for r in rows if r.direction_class == "SELL"),
        "NO_TRADE_count": sum(1 for r in rows if r.direction_class == "NO_TRADE"),
        "symbols": sorted({r.symbol for r in rows}),
        "timeframes": sorted({r.timeframe for r in rows}),
        "first_analysis_time": rows[0].analysis_open_time.isoformat() if rows else None,
        "last_analysis_time": rows[-1].analysis_open_time.isoformat() if rows else None,
        "barrier_atr_multiple": R2_DIRECTION_BARRIER_ATR,
        "horizon_mapping": dict(R2_HORIZON_BARS),
        "canonical_rows_sha256": compute_dataset_version(rows).split(":", 1)[1],
        "schema_sha256": _sha256_of_json(schema_artifact),
        "split_manifest_sha256": _sha256_of_json(split_manifest),
        "2025_model_performance_consumed": False,
        "2026_holdout_accessed": False,
    }


def run_build(
    *, symbols: tuple[str, ...] | None = None, data_dir: Path = PHASE8_DATA_DIR,
    expected_source_dataset_id: str = SOURCE_PHASE8_DATASET_ID,
) -> dict:
    source_dataset_id, source_manifest = verify_source_dataset_id(data_dir, symbols=symbols)
    if source_dataset_id != expected_source_dataset_id:
        raise BuildError(
            f"source Phase 8 dataset identity mismatch: {source_dataset_id} vs "
            f"{expected_source_dataset_id}"
        )

    try:
        rows, reconciliation_raw = collect(data_dir, symbols=symbols)
    except CollectorError as exc:
        raise BuildError(f"collector failed: {exc}") from exc

    reconciliation = build_reconciliation_report(reconciliation_raw)
    schema_artifact = schema_mod.build_dataset_schema_artifact()
    split_manifest = build_split_manifest(rows)
    class_distribution = build_direction_distribution(rows, split_manifest)

    leak = build_leakage_evidence(
        rows=rows, split_manifest=split_manifest, source_dataset_id_actual=source_dataset_id,
        expected_source_dataset_id=expected_source_dataset_id,
    )
    leak_dict = leak.as_dict()
    if leak.critical_fail:
        raise BuildError(f"R2A = BLOCKED — leakage-critical FAIL: {leak_dict}")

    manifest = build_dataset_manifest(
        rows, source_dataset_id=source_dataset_id, source_manifest=source_manifest,
        schema_artifact=schema_artifact, split_manifest=split_manifest,
    )

    return {
        "rows": rows,
        "manifest": manifest,
        "schema": schema_artifact,
        "split_manifest": split_manifest,
        "class_distribution": class_distribution,
        "reconciliation": reconciliation,
        "reconciliation_totals": totals(reconciliation),
        "leakage": leak_dict,
        "source_manifest": source_manifest,
    }


def write_reports(result: dict, results_dir: Path = RESULTS_DIR) -> list[Path]:
    results_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    digest = write_rows(ROWS_PATH, result["rows"])
    assert f"{result['manifest']['dataset_version']}".endswith(digest)

    for name, doc in (
        ("R2_DATASET_PROTOCOL.json", {
            "dataset_protocol_version": R2_DATASET_PROTOCOL_VERSION,
            "source_phase8_dataset_id": SOURCE_PHASE8_DATASET_ID,
            "barrier_atr_multiple": R2_DIRECTION_BARRIER_ATR,
            "horizon_mapping": dict(R2_HORIZON_BARS),
            "development_start": DEVELOPMENT_START.isoformat(),
            "development_end": DEVELOPMENT_END.isoformat(),
        }),
        ("R2_DATASET_SCHEMA.json", result["schema"]),
        ("R2_DATASET_MANIFEST.json", result["manifest"]),
        ("R2_SPLIT_MANIFEST.json", result["split_manifest"]),
        ("R2_CLASS_DISTRIBUTION.json", result["class_distribution"]),
        ("R2_UNAVAILABLE_REASONS.json", result["reconciliation_totals"]),
        ("R2_RECONCILIATION.json", {
            "totals": result["reconciliation_totals"],
            "by_symbol_timeframe_segment": result["reconciliation"],
        }),
    ):
        p = results_dir / name
        p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(p)

    p = results_dir / "R2_LEAKAGE_AUDIT.md"
    p.write_text(_build_leakage_audit_md(result["leakage"]), encoding="utf-8")
    written.append(p)

    p = results_dir / "R2_DATASET_BUILD_REPORT.md"
    p.write_text(_build_dataset_build_report(result), encoding="utf-8")
    written.append(p)

    return written


def _build_leakage_audit_md(evidence_dict: dict) -> str:
    lines = ["# R2A Leakage Audit (`r2-full-market-dataset-v0.1`)", ""]
    lines.append(f"has_fail: **{evidence_dict['has_fail']}**")
    lines.append(f"critical_fail: **{evidence_dict['critical_fail']}**")
    lines.append("")
    for item in evidence_dict["items"]:
        lines.append(f"## {item['index']}. {item['title']} (CRITICAL)")
        lines.append(f"**{item['status']}** — {item['evidence']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def _build_dataset_build_report(result: dict) -> str:
    m = result["manifest"]
    dist = result["class_distribution"]["overall"]
    lines = [
        "# VSignal R2A — Full-Market Direction Dataset Build Report "
        "(`r2-full-market-dataset-v0.1`)",
        "",
        "1. **What exactly is one R2A row?** Every closed, feature-ready candle in "
        "the approved 2022-2024 development window — `trend-baseline-v0.1` and "
        "`risk-v0.1` never gate row inclusion; this is the defining R2 change.",
        "2. **What timestamp is the model allowed to know?** Information known at "
        "or before the close of analysis candle `t` only. Next-bar open, barriers, "
        "the label, and its resolution are label/audit only.",
        "3. **What is the prediction target?** First ±1.0 ATR14(t) directional "
        "barrier touch (BUY/SELL) or neither within the frozen horizon (NO_TRADE), "
        "referenced from the next-bar open — a research label, not a production "
        "recommendation or a profitability claim.",
        f"4. **How many candidate opportunities exist?** {m['candidate_opportunity_count']} "
        f"(= every feature-ready closed candle in-window); label-available="
        f"{m['label_available_count']}, unavailable={m['unavailable_count']}.",
        f"5. **What is the class balance?** BUY={dist['BUY']}, SELL={dist['SELL']}, "
        f"NO_TRADE={dist['NO_TRADE']} (directional share="
        f"{dist['directional_share']}, NO_TRADE share={dist['no_trade_share']}). "
        "Not a profitability or validated-edge claim.",
        "6. **Why is unresolved same-bar ambiguity UNAVAILABLE, not a guess?** A "
        "symmetric direction label has no conservative default side (unlike "
        "Phase 7's SL-first P&L convention) — `UNAVAILABLE_AMBIGUOUS` after "
        "exhausting the frozen lower-timeframe hierarchy, never a guessed direction.",
        "7. **Was any 2025 candle used to resolve a label?** No — "
        "`label_expires_at` is checked against the frozen 2025-01-01 boundary "
        "before any horizon scan runs.",
        "8. **Was any 2026 data accessed?** No.",
        f"9. **What dataset version was produced?** `{m['dataset_version']}`.",
        "",
        f"Leakage audit: has_fail={result['leakage']['has_fail']}, "
        f"critical_fail={result['leakage']['critical_fail']}.",
    ]
    return "\n".join(lines) + "\n"


def check_determinism(
    *, symbols: tuple[str, ...] | None = None, data_dir: Path = PHASE8_DATA_DIR,
    expected_source_dataset_id: str = SOURCE_PHASE8_DATASET_ID,
) -> dict:
    """Runs the real build twice — the second time with source-symbol
    processing order reversed (§38) — and requires an identical dataset
    hash, row IDs, row order, class distribution, and split manifest."""
    from .protocol import SYMBOLS as _ALL_SYMBOLS

    symbols_a = symbols or _ALL_SYMBOLS
    symbols_b = tuple(reversed(symbols_a))

    a = run_build(
        symbols=symbols_a, data_dir=data_dir,
        expected_source_dataset_id=expected_source_dataset_id,
    )
    b = run_build(
        symbols=symbols_b, data_dir=data_dir,
        expected_source_dataset_id=expected_source_dataset_id,
    )

    checks: list[dict] = []

    def _eq(name: str, x, y) -> None:
        checks.append({"check": name, "ok": x == y, "detail": f"{x!r} vs {y!r}"[:500]})

    _eq("dataset_version", a["manifest"]["dataset_version"], b["manifest"]["dataset_version"])
    _eq("row_count", len(a["rows"]), len(b["rows"]))
    _eq("row_ids", [r.row_id for r in a["rows"]], [r.row_id for r in b["rows"]])
    _eq("class_distribution", a["class_distribution"], b["class_distribution"])
    _eq("split_manifest", a["split_manifest"], b["split_manifest"])

    all_ok = all(c["ok"] for c in checks)
    return {"all_ok": all_ok, "checks": checks, "first": a, "second": b}


def main() -> int:
    try:
        repro = check_determinism()
        if not repro["all_ok"]:
            print("R2A BLOCKED: determinism check failed", file=sys.stderr)
            for c in repro["checks"]:
                if not c["ok"]:
                    print(f"  {c['check']}: {c['detail']}", file=sys.stderr)
            return 2
        result = repro["first"]
        # re-run leakage with the confirmed second-build match recorded
        leak = build_leakage_evidence(
            rows=result["rows"], split_manifest=result["split_manifest"],
            source_dataset_id_actual=result["manifest"]["source_phase8_dataset_id"],
            expected_source_dataset_id=SOURCE_PHASE8_DATASET_ID,
            second_build_matches=True,
        )
        result["leakage"] = leak.as_dict()
        if leak.critical_fail:
            print("R2A BLOCKED: leakage-critical FAIL", file=sys.stderr)
            return 2
        written = write_reports(result)
    except (BuildError, ReconciliationError) as exc:
        print(f"R2A BLOCKED: {exc}", file=sys.stderr)
        return 2

    m = result["manifest"]
    dist = result["class_distribution"]["overall"]
    reasons = result["reconciliation_totals"]
    print(f"R2A protocol:\n{R2_DATASET_PROTOCOL_VERSION}")
    print()
    print(f"Source:\n{SOURCE_PHASE8_DATASET_ID}")
    print()
    print(f"Period:\n{DEVELOPMENT_START.isoformat()} .. {DEVELOPMENT_END.isoformat()} exclusive")
    print()
    print(f"Candidate opportunities: {m['candidate_opportunity_count']}")
    print(f"Label available: {m['label_available_count']}")
    print(f"Unavailable: {m['unavailable_count']}")
    print()
    print(f"BUY: {dist['BUY']}")
    print(f"SELL: {dist['SELL']}")
    print(f"NO_TRADE: {dist['NO_TRADE']}")
    print()
    print(f"Ambiguous unavailable: {reasons['ambiguous_count']}")
    print(f"Truncated unavailable: {reasons['truncated_count']}")
    print(f"Boundary unavailable: {reasons['boundary_unavailable_count']}")
    print()
    for fold in result["split_manifest"]["walk_forward_folds"]:
        print(
            f"{fold['fold_id']} train / validation: "
            f"{fold['eligible_train_rows']} / {fold['eligible_validation_rows']}"
        )
    print()
    print(f"Dataset:\n{m['dataset_version']}")
    print()
    print(f"Leakage audit:\n{'FAIL' if result['leakage']['has_fail'] else 'PASS'}")
    print()
    print("2025 model performance consumed:\nNO")
    print()
    print("2026 external holdout accessed:\nNO")
    print("Reports written:")
    print(f"  {ROWS_PATH}")
    for p in written:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
