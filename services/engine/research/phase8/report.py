"""Committed evidence generation: BASELINE_EVALUATION.{md,json}, RUN_MANIFEST.json,
LEAKAGE_REVIEW.md.

The Markdown report is understandable without opening code; the JSON is the
machine-readable evidence (Decimals as canonical strings, never a float / NaN /
Infinity). No credentials, username, home directory, or DB password anywhere.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from .protocol import (
    COST_SCENARIO_ORDER,
    MIN_OVERALL_EVALUATED,
    MIN_SUBGROUP_EVALUATED,
    SYMBOLS,
    TIMEFRAMES,
    YEAR_BUCKETS,
)

GIT_STARTING_SHA = "faf2569c76edef7e65054cbe48fa47c362f5c619"


def _is_pos(value) -> bool:
    """Decimal-exact positivity. Empirical decisions never go through float."""
    return value is not None and Decimal(str(value)) > 0


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", *args],
            cwd=Path(__file__).resolve().parents[3],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001 - best-effort provenance only
        return None


# --------------------------------------------------------------------------- #
# JSON evidence
# --------------------------------------------------------------------------- #

def _expected_candles(manifest: dict) -> int:
    return manifest.get("expected_total_candles") or manifest.get("expected_included_candles")


def _actual_candles(manifest: dict) -> int:
    return manifest.get("actual_total_candles") or manifest.get("actual_included_candles")


def build_json(result: dict, manifest: dict) -> dict:
    header = {
        "baseline_evaluation_version": result["baseline_evaluation_version"],
        "benchmark_version": result["benchmark_version"],
        "provider": "BINANCE",
        "market": "CRYPTO",
        "symbols": list(SYMBOLS),
        "timeframes": list(TIMEFRAMES),
        "official_window": result["official_window"],
        "phase8_dataset_id": manifest["phase8_dataset_id"],
        "per_symbol_phase7_dataset_versions": {
            r["symbol"]: r["phase7_dataset_versions"] for r in result["per_symbol"]
        },
        "python_version": platform.python_version(),
        "git_starting_sha": GIT_STARTING_SHA,
        "git_experiment_head": _git("rev-parse", "HEAD"),
        "git_worktree_clean": (_git("status", "--porcelain") == ""),
        "cost_scenarios": list(COST_SCENARIO_ORDER),
    }
    if "segments" in result:
        header["incident_exclusion"] = {
            "incident_id": result["segments"]["incident_id"],
            "excluded_interval": result["segments"]["excluded_interval"],
            "segments": result["segments"]["segments"],
        }
    return {"header": header, **result}


# --------------------------------------------------------------------------- #
# Markdown report
# --------------------------------------------------------------------------- #

def _fmt(value) -> str:
    return "n/a" if value is None else str(value)


def _metric_table(rows: list[tuple[str, dict]], cols: list[str]) -> list[str]:
    head = "| key | " + " | ".join(cols) + " |"
    sep = "|" + "---|" * (len(cols) + 1)
    out = [head, sep]
    for key, row in rows:
        out.append("| " + key + " | " + " | ".join(_fmt(row.get(c)) for c in cols) + " |")
    return out


_CORE = [
    "evaluated_signals",
    "wins",
    "losses",
    "expired",
    "insufficient_data",
    "win_rate",
    "loss_rate",
    "expired_rate",
    "average_gross_r",
    "median_gross_r",
    "average_net_r",
    "median_net_r",
    "gross_expectancy_r",
    "net_expectancy_r",
    "gross_profit_factor",
    "net_profit_factor",
    "maximum_drawdown_r",
    "longest_losing_streak",
]
_COST_COLS = [
    "evaluated_signals",
    "net_expectancy_r",
    "net_profit_factor",
    "maximum_drawdown_r",
    "longest_losing_streak",
]


def build_markdown(result: dict, manifest: dict) -> str:
    L: list[str] = []
    disp = result["research_disposition"]
    L.append("# VSignal Phase 8 — Baseline Evaluation")
    L.append("")
    L.append(
        "Research/evaluation of the frozen deterministic baseline "
        "(`trend-baseline-v0.1` under `backtest-v0.1`). **Not** production readiness, "
        "financial advice, or a profitability claim. A negative result is valid."
    )
    L.append("")
    L.append("## Header")
    L.append("")
    for k in (
        "baseline_evaluation_version",
        "benchmark_version",
        "strategy_version",
        "feature_version",
        "risk_version",
        "backtest_version",
        "phase8_dataset_id",
    ):
        L.append(f"- **{k}**: `{result[k]}`")
    w = result["official_window"]
    L.append(f"- **official window**: {w['start']} .. {w['end']} (start inclusive, end exclusive)")
    L.append("- **provider / market**: BINANCE / CRYPTO")
    L.append(f"- **symbols**: {', '.join(SYMBOLS)}")
    L.append(f"- **timeframes**: {', '.join(TIMEFRAMES)}")
    L.append(
        f"- **expected / actual included candles**: {_expected_candles(manifest)} / "
        f"{_actual_candles(manifest)}"
    )
    L.append("- **per-symbol/segment Phase 7 `dataset_version`**:")
    for r in result["per_symbol"]:
        for seg, ver in r["phase7_dataset_versions"].items():
            L.append(f"  - {r['symbol']} / {seg}: `{ver}`")
    L.append("")

    if "segments" in result:
        s = result["segments"]
        ei = s["excluded_interval"]
        L.append("## Incident exclusion & segments")
        L.append("")
        L.append(f"- **incident_id**: `{s['incident_id']}`")
        L.append(
            f"- **excluded interval** (protocol rule, H4-aligned): {ei['start']} .. {ei['end']} — "
            "these bars are **protocol-excluded**, not 'missing data'."
        )
        for seg in s["segments"]:
            L.append(f"- **{seg['name']}**: {seg['start']} .. {seg['end']}")
        L.append(
            "- Binance externally documented a Spot trading interruption on 2023-03-24; the "
            "VSignal acquisition additionally observed its own concrete kline discontinuity "
            "around the incident (missing M15 opens + a truncated pre-gap M15 candle). The "
            "exclusion is deliberately broader and H4-aligned. No candle inside the interval "
            "is ever supplied to Phase 7; the two segments are never concatenated."
        )
        L.append("")
        L.append("## Segment-boundary effects (not hidden)")
        L.append("")
        L.append(
            f"- Phase 3 warm-up restarts at SEGMENT_B; rows excluded by that restart "
            f"(sum over symbols/timeframes): **{s['post_incident_warmup_excluded_rows_total']}**"
        )
        bi = s["segment_boundary_incomplete_entries"]
        L.append(
            f"- incomplete signal entries — SEGMENT_A end: {bi['SEGMENT_A']}, "
            f"SEGMENT_B end (dataset end): {bi['SEGMENT_B']}"
        )
        L.append(
            "- segment-boundary `INSUFFICIENT_DATA` (SEGMENT_A signals whose holding horizon "
            "would cross the incident): "
            + ", ".join(
                f"TP{p['target_level']}={p['segment_boundary_insufficient_data']}"
                for p in result["policies"]
            )
        )
        L.append("- indicator state is never carried across the outage; continuity is never fabricated.")
        L.append("")
        L.append("## Per-segment counters")
        L.append("")
        for r in result["per_symbol"]:
            for seg, sc in r["segment_counters"].items():
                L.append(
                    f"- {r['symbol']} / {seg}: opp={sc['decision_opportunities']} "
                    f"p4_dir={sc['phase4_directional_candidates']} p5_no_trade={sc['phase5_no_trade']} "
                    f"accepted={sc['accepted_signals']} incomplete={sc['incomplete_signal_entries']}"
                )
        L.append("")

    L.append("## Overall counters")
    L.append("")
    ov = result["overall"]
    L.append(f"- decision opportunities: {ov['decision_opportunities']}")
    L.append(f"- accepted signals: {ov['accepted_signals']}")
    L.append(f"- signal coverage: {_fmt(ov['signal_coverage'])} (coverage, **not** capital exposure)")
    for r in result["per_symbol"]:
        c = r["counters"]
        L.append(
            f"  - {r['symbol']}: opp={c['decision_opportunities']} "
            f"p4_no_trade={c['phase4_no_trade']} p4_dir={c['phase4_directional_candidates']} "
            f"p5_no_trade={c['phase5_no_trade']} accepted={c['accepted_signals']} "
            f"incomplete_entry={c['incomplete_signal_entries']}"
        )
    L.append("")
    L.append(
        f"Sample guardrails: `MIN_OVERALL_EVALUATED={MIN_OVERALL_EVALUATED}`, "
        f"`MIN_SUBGROUP_EVALUATED={MIN_SUBGROUP_EVALUATED}`."
    )
    L.append("")

    for pol in result["policies"]:
        lv = pol["target_level"]
        L.append(f"## TP{lv} ({pol['target_rr']}R)")
        L.append("")
        L.append(f"Sample flags: {pol['sample_flags'] or 'none'}")
        L.append("")
        L.append("### Baseline metrics (BASE cost)")
        L.append("")
        L += _metric_table([("overall", pol["overall_base"])], _CORE)
        L.append("")
        L.append("### By symbol / timeframe / side (BASE)")
        L.append("")
        L += _metric_table(pol["by_symbol"], _CORE)
        L.append("")
        L += _metric_table(pol["by_timeframe"], _CORE)
        L.append("")
        L += _metric_table(pol["by_side"], _CORE)
        L.append("")
        L.append("### Cost sensitivity")
        L.append("")
        L += _metric_table(
            [(name, pol["cost_sensitivity"][name]) for name in COST_SCENARIO_ORDER], _COST_COLS
        )
        L.append("")
        L.append("_W/L/E counts are identical across all four scenarios._")
        L.append("")
        L.append("### Period stability (BASE)")
        L.append("")
        L += _metric_table(
            [(y["year"], y) for y in pol["annual"]],
            ["evaluated_signals", "wins", "losses", "expired", "net_expectancy_r",
             "net_profit_factor", "maximum_drawdown_r"],
        )
        pos_years = sum(
            1 for y in pol["annual"]
            if _is_pos(y["net_expectancy_r"])
        )
        L.append("")
        L.append(f"Positive net-expectancy years: {pos_years} / 4.")
        L.append("")
        L.append("### Concentration (signal-level, not portfolio exposure)")
        L.append("")
        for dim in ("by_symbol", "by_timeframe", "by_side"):
            L.append(f"**{dim}**")
            L.append("")
            L += _metric_table(
                [(r["bucket"], r) for r in pol["concentration"][dim]],
                ["evaluated_count", "count_share", "net_expectancy_r", "total_net_r",
                 "share_of_total_positive_net_r", "share_of_total_negative_net_r"],
            )
            ex = pol["concentration"]["extremes"][dim]
            L.append("")
            L.append(f"largest positive: {ex['largest_positive']}  |  largest negative: {ex['largest_negative']}")
            L.append("")
        L.append("### Outliers")
        L.append("")
        o = pol["outliers"]
        for k in (
            "best_trade_net_r", "worst_trade_net_r", "best_trade_share_of_positive_r",
            "top_5pct_trade_count", "top_5pct_share_of_positive_r",
            "expectancy_without_best_trade", "expectancy_without_top_1pct_positive_trades",
        ):
            L.append(f"- {k}: {_fmt(o[k])}")
        L.append(f"- base net expectancy R: {_fmt(pol['overall_base']['net_expectancy_r'])}")
        L.append("")
        L.append("### Naive benchmark — `mirror-direction-v0.1` (BASE)")
        L.append("")
        b = pol["benchmark"]
        L += _metric_table(
            [("VSignal", pol["overall_base"]), ("MIRROR_DIRECTION", b["metrics"])],
            ["evaluated_signals", "win_rate", "net_expectancy_r", "net_profit_factor",
             "maximum_drawdown_r", "longest_losing_streak"],
        )
        L.append("")
        L.append(f"- VSignal net expectancy − benchmark net expectancy: {_fmt(b['vsignal_minus_benchmark_net_expectancy_r'])}")
        L.append(f"- invalid mirror geometry observations (dropped, not fabricated): {b['invalid_mirror_geometry_count']}")
        L.append(f"- benchmark INSUFFICIENT_DATA observations: {b['benchmark_insufficient_data_count']}")
        L.append(f"- VSignal evaluated: {b['vsignal_evaluated']}  |  benchmark evaluated: {b['benchmark_evaluated']}")
        L.append("")
        L.append(
            "> Limitation: this only asks whether the VSignal directional choice beats the "
            "**exact opposite** at the **same** selected opportunities. It does **not** show "
            "that opportunity selection beats random entry."
        )
        L.append("")
        L.append("### Gate")
        L.append("")
        for name, ok in pol["gate"]["criteria"].items():
            L.append(f"- {'PASS' if ok else 'FAIL'} — {name}")
        for note in pol["gate"]["notes"]:
            L.append(f"- note: {note}")
        L.append("")
        L.append(f"**TP{lv} classification: {pol['gate']['classification']}**")
        L.append("")

    L.append("## Reconciliation")
    L.append("")
    rc = result["reconciliation"]
    L.append(f"all checks pass: **{rc['all_ok']}**")
    L.append("")
    for c in rc["checks"]:
        L.append(f"- {'OK' if c['ok'] else 'FAIL'} — {c['check']} ({c['detail']})")
    L.append("")
    L.append("## Eight-question narrative")
    L.append("")
    L += _eight_questions(result)
    L.append("")
    L.append("## Research disposition")
    L.append("")
    L.append(f"- TP1: {disp['tp1']}")
    L.append(f"- TP2: {disp['tp2']}")
    L.append(f"- TP3: {disp['tp3']}")
    L.append(f"- **Overall: {disp['overall']}**")
    L.append("")
    L.append(
        "This is only whether the deterministic baseline has enough historical evidence "
        "to justify continued quantitative research without first rewriting the baseline. "
        "It is not production readiness, financial advice, a profitability guarantee, or "
        "calibrated predictive performance, and it does **not** select a TP policy as a "
        "new production default."
    )
    L.append("")
    return "\n".join(L) + "\n"


def _eight_questions(result: dict) -> list[str]:
    pols = result["policies"]
    out: list[str] = []

    def yn(cond: bool) -> str:
        return "YES" if cond else "NO"

    # 1 enough signals
    enoughs = [p["overall_base"]["evaluated_signals"] >= MIN_OVERALL_EVALUATED for p in pols]
    out.append(
        f"1. **Enough signals?** {yn(all(enoughs))} — evaluated per policy: "
        + ", ".join(f"TP{p['target_level']}={p['overall_base']['evaluated_signals']}" for p in pols)
    )
    # 2 positive expectancy after costs
    def pos(v):
        return _is_pos(v)
    out.append(
        "2. **Positive expectancy after costs (BASE)?** "
        + ", ".join(
            f"TP{p['target_level']}={'YES' if pos(p['overall_base']['net_expectancy_r']) else 'NO'} "
            f"({p['overall_base']['net_expectancy_r']})"
            for p in pols
        )
    )
    # 3 concentration
    conc_bits = []
    for p in pols:
        ex = p["concentration"]["extremes"]
        conc_bits.append(
            f"TP{p['target_level']}: +sym={ex['by_symbol']['largest_positive']} "
            f"+tf={ex['by_timeframe']['largest_positive']}"
        )
    out.append("3. **Concentrated in one symbol/timeframe?** MIXED — " + "; ".join(conc_bits))
    # 4 period stability
    for p in pols:
        yrs = sum(1 for y in p["annual"] if pos(y["net_expectancy_r"]))
        out.append(f"4. **Survives different periods (TP{p['target_level']})?** {yrs}/4 positive-expectancy years")
    # 5 drawdown
    out.append(
        "5. **Drawdown size (BASE, signal-level R)?** "
        + ", ".join(f"TP{p['target_level']}={p['overall_base']['maximum_drawdown_r']}" for p in pols)
    )
    # 6 outliers
    for p in pols:
        o = p["outliers"]
        out.append(
            f"6. **Driven by outliers (TP{p['target_level']})?** best-trade share of +R="
            f"{_fmt(o['best_trade_share_of_positive_r'])}, expectancy w/o best="
            f"{_fmt(o['expectancy_without_best_trade'])}, w/o top 1% +="
            f"{_fmt(o['expectancy_without_top_1pct_positive_trades'])}"
        )
    # 7 benchmark
    for p in pols:
        d = p["benchmark"]["vsignal_minus_benchmark_net_expectancy_r"]
        out.append(
            f"7. **Naive mirror benchmark similar (TP{p['target_level']})?** "
            f"VSignal − benchmark net expectancy = {_fmt(d)}"
        )
    # 8 leakage — derived from the shared leakage-evidence object, not a Boolean
    leak = result["leakage"]
    verdict = "YES — leakage-critical FAIL" if leak["critical_fail"] else (
        "PARTIAL — a non-critical FAIL" if leak["has_fail"] else "NO"
    )
    out.append(f"8. **Leakage evidence?** {verdict} — see `LEAKAGE_REVIEW.md`.")
    return out


# --------------------------------------------------------------------------- #
# Leakage review — rendered from the SAME evidence object the gate consumed
# --------------------------------------------------------------------------- #

def build_leakage_review(result: dict, manifest: dict) -> str:
    leak = result["leakage"]
    header = "FAIL — leakage-critical" if leak["critical_fail"] else (
        "FAIL — non-critical" if leak["has_fail"] else "NO LEAKAGE-CRITICAL FAILURE"
    )
    L: list[str] = [
        "# VSignal Phase 8 — Leakage Review",
        "",
        f"`{result['baseline_evaluation_version']}` — dataset `{manifest['phase8_dataset_id']}`",
        "",
        f"Overall: **{header}**",
        "",
        "A leakage-critical FAIL makes `SUPPORTED` and an overall positive disposition "
        "impossible. The gate and this review consume the *same* leakage-evidence object.",
        "",
        f"Critical items: {leak['critical_item_indices']}",
        "",
    ]
    for item in leak["items"]:
        crit = " (critical)" if item["critical"] else ""
        L.append(f"## {item['index']}. {item['title']}{crit}")
        L.append("")
        L.append(f"- **{item['status']}**")
        L.append(f"- Evidence: {item['evidence']}")
        L.append("")
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------- #
# Run manifest
# --------------------------------------------------------------------------- #

def build_run_manifest(result: dict, manifest: dict, report_paths: dict[str, Path]) -> dict:
    out = {
        "baseline_evaluation_version": result["baseline_evaluation_version"],
        "phase8_dataset_id": manifest["phase8_dataset_id"],
        "strategy_version": result["strategy_version"],
        "feature_version": result["feature_version"],
        "risk_version": result["risk_version"],
        "backtest_version": result["backtest_version"],
        "benchmark_version": result["benchmark_version"],
        "git_starting_sha": GIT_STARTING_SHA,
        "git_experiment_head": _git("rev-parse", "HEAD"),
        "git_worktree_clean": (_git("status", "--porcelain") == ""),
        "python_version": platform.python_version(),
        "official_window": result["official_window"],
        "symbols": list(SYMBOLS),
        "timeframes": list(TIMEFRAMES),
        "cost_scenarios": list(COST_SCENARIO_ORDER),
        "sample_guardrails": {
            "MIN_OVERALL_EVALUATED": MIN_OVERALL_EVALUATED,
            "MIN_SUBGROUP_EVALUATED": MIN_SUBGROUP_EVALUATED,
        },
        "period_buckets": [b[0] for b in YEAR_BUCKETS],
        "per_symbol_segment_phase7_dataset_versions": {
            r["symbol"]: r["phase7_dataset_versions"] for r in result["per_symbol"]
        },
        "leakage": {
            "has_fail": result["leakage"]["has_fail"],
            "critical_fail": result["leakage"]["critical_fail"],
        },
        "research_disposition": result["research_disposition"],
        "report_file_sha256": {name: _sha256_file(p) for name, p in report_paths.items()},
        "generated_at_utc": datetime.now(tz=UTC).isoformat(),
    }
    if "segments" in result:
        out["incident_exclusion"] = {
            "incident_id": result["segments"]["incident_id"],
            "excluded_interval": result["segments"]["excluded_interval"],
            "segments": result["segments"]["segments"],
            "expected_included_total": result["segments"]["expected_included_total"],
            "actual_included_total": result["segments"]["actual_included_total"],
        }
    return out


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #

def write_reports(result: dict, *, manifest: dict, results_dir: Path) -> list[Path]:
    results_dir.mkdir(parents=True, exist_ok=True)

    md_path = results_dir / "BASELINE_EVALUATION.md"
    json_path = results_dir / "BASELINE_EVALUATION.json"
    leak_path = results_dir / "LEAKAGE_REVIEW.md"
    run_path = results_dir / "RUN_MANIFEST.json"
    dataset_path = results_dir / "DATASET_MANIFEST.json"

    md_path.write_text(build_markdown(result, manifest), encoding="utf-8")
    json_path.write_text(
        json.dumps(build_json(result, manifest), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    leak_path.write_text(build_leakage_review(result, manifest), encoding="utf-8")

    run_manifest = build_run_manifest(
        result,
        manifest,
        {
            "BASELINE_EVALUATION.md": md_path,
            "BASELINE_EVALUATION.json": json_path,
            "LEAKAGE_REVIEW.md": leak_path,
            "DATASET_MANIFEST.json": dataset_path,
        },
    )
    run_path.write_text(json.dumps(run_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return [json_path, md_path, run_path, dataset_path, leak_path]
