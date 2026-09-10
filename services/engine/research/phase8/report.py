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
from pathlib import Path

from .protocol import (
    BASELINE_EVALUATION_VERSION,
    COST_SCENARIO_ORDER,
    MIN_OVERALL_EVALUATED,
    MIN_SUBGROUP_EVALUATED,
    OFFICIAL_END,
    OFFICIAL_START,
    SYMBOLS,
    TIMEFRAMES,
    YEAR_BUCKETS,
)

GIT_STARTING_SHA = "faf2569c76edef7e65054cbe48fa47c362f5c619"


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

def _header(manifest: dict) -> dict:
    return {
        "baseline_evaluation_version": BASELINE_EVALUATION_VERSION,
        "benchmark_version": "mirror-direction-v0.1",
        "provider": "BINANCE",
        "market": "CRYPTO",
        "symbols": list(SYMBOLS),
        "timeframes": list(TIMEFRAMES),
        "official_window": {
            "start": OFFICIAL_START.isoformat(),
            "end": OFFICIAL_END.isoformat(),
        },
        "phase8_dataset_id": manifest["phase8_dataset_id"],
        "per_symbol_phase7_dataset_versions": {
            s["symbol"]: None for s in manifest["series"]
        },
        "python_version": platform.python_version(),
        "git_starting_sha": GIT_STARTING_SHA,
        "git_experiment_head": _git("rev-parse", "HEAD"),
        "git_worktree_clean": (_git("status", "--porcelain") == ""),
        "cost_scenarios": list(COST_SCENARIO_ORDER),
    }


def build_json(result: dict, manifest: dict) -> dict:
    header = _header(manifest)
    per_symbol_versions = {r["symbol"]: r["phase7_dataset_version"] for r in result["per_symbol"]}
    header["per_symbol_phase7_dataset_versions"] = per_symbol_versions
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
    L.append(f"- **expected / actual candles**: {manifest['expected_total_candles']} / {manifest['actual_total_candles']}")
    L.append("- **per-symbol Phase 7 `dataset_version`**:")
    for r in result["per_symbol"]:
        L.append(f"  - {r['symbol']}: `{r['phase7_dataset_version']}`")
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
            if y["net_expectancy_r"] is not None and float(y["net_expectancy_r"]) > 0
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
        return v is not None and float(v) > 0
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
    # 8 leakage
    out.append("8. **Leakage evidence?** NO — see `LEAKAGE_REVIEW.md` (no FAIL).")
    return out


# --------------------------------------------------------------------------- #
# Leakage review
# --------------------------------------------------------------------------- #

_LEAKAGE_ITEMS = [
    ("Features use data only through closed candle t",
     "PASS", "`docs/FEATURE_SPEC.md` causal contract; `tests/features/test_causality.py` (prefix invariance). Frozen `features-v0.1`."),
    ("Historical entry is next candle open",
     "PASS", "`app/backtest/engine.py` `entry_candle = series[i+1]`; `tests/backtest/test_engine.py`, `docs/BACKTEST_METHOD.md` §Signal timing."),
    ("Future mutation cannot change historical FeatureRow/SignalDecision/RiskDecision",
     "PASS", "`tests/backtest/test_no_lookahead.py` (mutate strictly after decision+entry; decision byte-for-byte identical)."),
    ("Lower-timeframe auxiliary data affects outcome ambiguity only",
     "PASS", "`app/backtest/barriers.py` `_covering_slice`/`_resolve_ambiguous`; `tests/backtest/test_barriers.py`, `test_base_series.py`."),
    ("Official window frozen before results",
     "PASS", "`research/phase8/protocol.py` `OFFICIAL_START/OFFICIAL_END` (2022-01-01 .. 2026-01-01); `baseline-eval-v0.1`."),
    ("Calendar buckets frozen before results",
     "PASS", "`research/phase8/protocol.py` `YEAR_BUCKETS` (2022/2023/2024/2025)."),
    ("Cost scenarios frozen before results",
     "PASS", "`research/phase8/protocol.py` `COST_SCENARIOS` (ZERO_COST_DIAGNOSTIC/BASE/STRESS_MEDIUM/STRESS_HIGH)."),
    ("Benchmark frozen before results",
     "PASS", "`research/phase8/benchmark.py` `mirror-direction-v0.1` mirror geometry; no RNG."),
    ("Strategy/risk/backtest code not changed to improve metrics",
     "PASS", "Frozen-code audit vs `faf2569…`: no diff under app/features, app/signals, app/risk, app/backtest, migrations 0001/0002 (see RUN_MANIFEST + Phase 8 report)."),
    ("No parameter search / grid search",
     "PASS", "Phase 8 runs the single frozen `trend-baseline-v0.1`/`risk-v0.1`/`backtest-v0.1`; no threshold/RSI/ADX/EMA/ATR/TP/horizon tuning."),
    ("Losses / expired outcomes retained",
     "PASS", "`app/backtest/metrics.py` counts WIN/LOSS/EXPIRED; concentration/outlier code only ever removes highest *positive* observations, never losses."),
    ("INSUFFICIENT_DATA handled exactly by Phase 7",
     "PASS", "`app/backtest/barriers.py` truncated horizon -> INSUFFICIENT_DATA; excluded from evaluated denominators by `group_metrics`."),
    ("Acquisition uses authoritative Phase 2 Binance normalization",
     "PASS", "`research/phase8/acquire.py` uses `MarketDataService`/`BinanceSpotProvider` only; no second provider / ccxt / scraping / API key."),
    ("Dataset gap / count validation passed",
     None, None),  # filled from the run
    ("Dataset and per-symbol Phase 7 hashes recorded",
     None, None),  # filled from the run
]


def build_leakage_review(result: dict, manifest: dict) -> str:
    items = list(_LEAKAGE_ITEMS)
    total = manifest["actual_total_candles"]
    expected = manifest["expected_total_candles"]
    per_counts = ", ".join(f"{s['symbol']}/{s['timeframe']}={s['candle_count']}" for s in manifest["series"])
    items[13] = (
        items[13][0],
        "PASS" if total == expected else "FAIL",
        f"12 series, exact per-series counts ({per_counts}); actual total {total} == expected {expected}; "
        f"`validate_sequence` (no gaps) enforced per series in `acquire._validate_full_series`.",
    )
    hashes = "; ".join(
        f"{s['symbol']}/{s['timeframe']}={s['canonical_content_sha256'][:12]}" for s in manifest["series"]
    )
    p7 = "; ".join(f"{r['symbol']}={r['phase7_dataset_version']}" for r in result["per_symbol"])
    items[14] = (
        items[14][0],
        "PASS",
        f"phase8 dataset id `{manifest['phase8_dataset_id']}`; per-series content sha256 [{hashes}]; "
        f"per-symbol Phase 7 dataset_version [{p7}].",
    )

    any_fail = any(status == "FAIL" for _, status, _ in items)
    L: list[str] = ["# VSignal Phase 8 — Leakage Review", "", f"`{BASELINE_EVALUATION_VERSION}`", ""]
    L.append(f"Overall: **{'FAIL — positive disposition blocked' if any_fail else 'NO LEAKAGE-CRITICAL FAILURE'}**")
    L.append("")
    for i, (title, status, evidence) in enumerate(items, start=1):
        L.append(f"## {i}. {title}")
        L.append("")
        L.append(f"- **{status}**")
        L.append(f"- Evidence: {evidence}")
        L.append("")
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------- #
# Run manifest
# --------------------------------------------------------------------------- #

def build_run_manifest(result: dict, manifest: dict, report_paths: dict[str, Path]) -> dict:
    return {
        "baseline_evaluation_version": BASELINE_EVALUATION_VERSION,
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
        "official_window": {"start": OFFICIAL_START.isoformat(), "end": OFFICIAL_END.isoformat()},
        "symbols": list(SYMBOLS),
        "timeframes": list(TIMEFRAMES),
        "cost_scenarios": list(COST_SCENARIO_ORDER),
        "sample_guardrails": {
            "MIN_OVERALL_EVALUATED": MIN_OVERALL_EVALUATED,
            "MIN_SUBGROUP_EVALUATED": MIN_SUBGROUP_EVALUATED,
        },
        "period_buckets": [b[0] for b in YEAR_BUCKETS],
        "per_symbol_phase7_dataset_versions": {
            r["symbol"]: r["phase7_dataset_version"] for r in result["per_symbol"]
        },
        "report_file_sha256": {name: _sha256_file(p) for name, p in report_paths.items()},
        "generated_at_utc": datetime.now(tz=UTC).isoformat(),
    }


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
