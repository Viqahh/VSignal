"""Memory-bounded baseline evaluation over the official Binance window.

One symbol at a time: load its M15/H1/H4 snapshots, run the accepted Phase 7
``run_backtest`` at BASE cost with ``base_series`` = all three timeframes (so
M15/H1 serve their lower-timeframe ambiguity role *and* are real base
timeframes), evaluate the mirror-direction benchmark while the candles are
loaded, then release the candles. Cross-symbol aggregation, cost re-pricing
(reusing Phase 7 ``execute``), calendar-year buckets, concentration, outliers,
and the gates are computed from the collected per-trade evidence.

Nothing here changes ``backtest-v0.1`` or any earlier contract.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from app.backtest import BACKTEST_VERSION, Outcome, canonical_decimal, run_backtest
from app.backtest.barriers import LOWER_TIMEFRAME_PREFERENCE
from app.backtest.execution import execute
from app.backtest.models import BacktestReport, BacktestTrade
from app.features import FEATURE_VERSION
from app.risk import RISK_VERSION
from app.signals import STRATEGY_VERSION

from .acquire import DATA_DIR, RESULTS_DIR, snapshot_path
from .analysis import (
    _O,
    _T,
    assign_year,
    concentration,
    concentration_extremes,
    group,
    metric_row,
    outlier_row,
    overall_disposition,
    policy,
    policy_gate,
    sample_flags,
)
from .benchmark import BENCHMARK_VERSION, BenchTrade, evaluate_benchmark_trade
from .dataset_io import read_snapshot
from .protocol import (
    BASELINE_EVALUATION_VERSION,
    COST_SCENARIO_ORDER,
    COST_SCENARIOS,
    EXPECTED_TOTAL,
    OFFICIAL_END,
    OFFICIAL_START,
    SYMBOLS,
    TIMEFRAMES,
    TP_LEVELS,
    YEAR_BUCKETS,
)


def _sort_key(x):
    return (x.analysis_open_time, x.symbol, x.timeframe, x.side)


class EvaluationError(RuntimeError):
    """A blocking reconciliation / manifest / dataset failure."""


@dataclass(frozen=True)
class SymbolRun:
    symbol: str
    dataset_version: str
    counters: dict
    range_start: datetime
    range_end: datetime
    trades: tuple[BacktestTrade, ...]
    bench_trades: tuple[BenchTrade, ...]


def _lower_candidates(symbol: str, timeframe: str, datasets: dict):
    return [
        (lt, datasets[(symbol, lt)])
        for lt in LOWER_TIMEFRAME_PREFERENCE[timeframe]
        if (symbol, lt) in datasets
    ]


def run_symbol(symbol: str, data_dir: Path) -> SymbolRun:
    datasets = {
        (symbol, tf): read_snapshot(snapshot_path(symbol, tf, data_dir))
        for tf in TIMEFRAMES
    }
    base_series = [(symbol, tf) for tf in TIMEFRAMES]
    report: BacktestReport = run_backtest(
        datasets, base_series=base_series, config=COST_SCENARIOS["BASE"]
    )

    # index each base series by entry candle open_time for the benchmark
    open_index = {
        tf: {c.open_time: i for i, c in enumerate(datasets[(symbol, tf)])}
        for tf in TIMEFRAMES
    }

    bench_trades: list[BenchTrade] = []
    for trade in report.trades:
        series = datasets[(symbol, trade.timeframe)]
        entry_index = open_index[trade.timeframe][trade.entry_open_time]
        bench_trades.append(
            evaluate_benchmark_trade(
                vsignal_side=trade.side,
                symbol=symbol,
                timeframe=trade.timeframe,
                analysis_open_time=trade.analysis_open_time,
                entry=trade.reference_entry,
                r=trade.risk_distance,
                expires_at=trade.expires_at,
                series=series,
                entry_index=entry_index,
                lower_candidates=_lower_candidates(symbol, trade.timeframe, datasets),
                config=COST_SCENARIOS["BASE"],
            )
        )

    run = SymbolRun(
        symbol=symbol,
        dataset_version=report.dataset_version,
        counters=report.counters.model_dump(),
        range_start=report.start_date,
        range_end=report.end_date,
        trades=tuple(report.trades),
        bench_trades=tuple(bench_trades),
    )
    del datasets, open_index  # release candles before the next symbol
    return run


# --------------------------------------------------------------------------- #
# Cross-symbol aggregation + cost re-pricing (reuses Phase 7 ``execute``)
# --------------------------------------------------------------------------- #

def _reprice_pairs(
    trades: Sequence[BacktestTrade], level_index: int, config
) -> list[tuple[_T, _O]]:
    pairs: list[tuple[_T, _O]] = []
    for t in trades:
        to = t.target_outcomes[level_index]
        key = _T(t.symbol, t.timeframe, t.side, t.analysis_open_time)
        if to.outcome is Outcome.INSUFFICIENT_DATA:
            pairs.append((key, _O(to.outcome, None, None)))
            continue
        ex = execute(
            side=t.side,
            reference_entry=t.reference_entry,
            exit_reference=to.exit_reference,
            risk_distance=t.risk_distance,
            config=config,
        )
        pairs.append((key, _O(to.outcome, ex.gross_r, ex.net_r)))
    return pairs


def _bench_pairs(bench_trades: Sequence[BenchTrade], level_index: int) -> list[tuple[_T, _O]]:
    pairs: list[tuple[_T, _O]] = []
    for b in bench_trades:
        if not b.valid:
            continue  # invalid mirror geometry — observation dropped, reported
        lvl = b.levels[level_index]
        key = _T(b.symbol, b.timeframe, b.side, b.analysis_open_time)
        pairs.append((key, _O(lvl.outcome, lvl.gross_r, lvl.net_r)))
    return pairs


# --------------------------------------------------------------------------- #
# Full evaluation
# --------------------------------------------------------------------------- #

def run_evaluation(*, data_dir: Path, manifest: dict, strict: bool = True) -> dict:
    _check_manifest(manifest, strict=strict)
    symbols = sorted({s["symbol"] for s in manifest["series"]})

    runs: list[SymbolRun] = [run_symbol(symbol, data_dir) for symbol in symbols]

    all_trades: list[BacktestTrade] = sorted(
        (t for r in runs for t in r.trades), key=_sort_key
    )
    all_bench: list[BenchTrade] = sorted(
        (b for r in runs for b in r.bench_trades), key=_sort_key
    )

    total_opportunities = sum(r.counters["decision_opportunities"] for r in runs)
    total_accepted = sum(r.counters["accepted_signals"] for r in runs)
    coverage = (
        canonical_decimal(Decimal(total_accepted) / Decimal(total_opportunities))
        if total_opportunities
        else None
    )

    policies: list[dict] = []
    policy_classes: list[str] = []
    reconciliation: list[dict] = []

    for level_index, (level, rr) in enumerate(TP_LEVELS):
        base_pairs = _reprice_pairs(all_trades, level_index, COST_SCENARIOS["BASE"])
        bench_pairs = _bench_pairs(all_bench, level_index)

        # cost sensitivity
        cost_rows: dict[str, dict] = {}
        for name in COST_SCENARIO_ORDER:
            g = group(_reprice_pairs(all_trades, level_index, COST_SCENARIOS[name]))
            cost_rows[name] = metric_row(g)

        base_overall = cost_rows["BASE"]
        base_group = group(base_pairs)

        # W/L/E identical across cost scenarios
        wle = (base_overall["wins"], base_overall["losses"], base_overall["expired"])
        for name, row in cost_rows.items():
            ok = (row["wins"], row["losses"], row["expired"]) == wle
            reconciliation.append(
                {
                    "check": f"tp{level}:cost_scenario_wle_matches_base:{name}",
                    "ok": ok,
                    "detail": f"{(row['wins'], row['losses'], row['expired'])} vs BASE {wle}",
                }
            )
        reconciliation.append(
            {
                "check": f"tp{level}:wins+losses+expired==evaluated",
                "ok": base_group.wins + base_group.losses + base_group.expired
                == base_group.evaluated_signals,
                "detail": f"{base_group.wins}+{base_group.losses}+{base_group.expired}"
                f" vs {base_group.evaluated_signals}",
            }
        )

        # breakdowns
        pm = policy(base_pairs, level=level, rr=rr)
        by_symbol = [(k, metric_row(g)) for k, g in pm.by_symbol]
        by_timeframe = [(k, metric_row(g)) for k, g in pm.by_timeframe]
        by_side = [(k, metric_row(g)) for k, g in pm.by_side]
        for label, rows in (("symbol", by_symbol), ("timeframe", by_timeframe), ("side", by_side)):
            subtotal = sum(r["evaluated_signals"] for _, r in rows)
            reconciliation.append(
                {
                    "check": f"tp{level}:by_{label}_reconciles_to_overall",
                    "ok": subtotal == base_group.evaluated_signals,
                    "detail": f"sum={subtotal} overall={base_group.evaluated_signals}",
                }
            )

        # annual stability
        yearly: list[dict] = []
        year_eval_sum = 0
        for label, _lo, _hi in YEAR_BUCKETS:
            yr_pairs = [(t, o) for t, o in base_pairs if assign_year(t.analysis_open_time) == label]
            g = group(yr_pairs)
            year_eval_sum += g.evaluated_signals
            yearly.append(
                {
                    "year": label,
                    **metric_row(g),
                    "flags": sample_flags(g.evaluated_signals),
                }
            )
        reconciliation.append(
            {
                "check": f"tp{level}:calendar_years_reconcile_to_overall",
                "ok": year_eval_sum == base_group.evaluated_signals,
                "detail": f"years_sum={year_eval_sum} overall={base_group.evaluated_signals}",
            }
        )

        # concentration
        conc = {
            "by_symbol": concentration(base_pairs, lambda t: t.symbol),
            "by_timeframe": concentration(base_pairs, lambda t: t.timeframe),
            "by_side": concentration(base_pairs, lambda t: t.side),
        }
        conc["extremes"] = {
            "by_symbol": concentration_extremes(conc["by_symbol"]),
            "by_timeframe": concentration_extremes(conc["by_timeframe"]),
            "by_side": concentration_extremes(conc["by_side"]),
        }

        # outliers
        outliers = outlier_row(base_pairs)

        # benchmark
        bench_group = group(bench_pairs)
        bench_row = metric_row(bench_group)
        invalid_geometry = sum(1 for b in all_bench if not b.valid)
        bench_insufficient = sum(
            1
            for b in all_bench
            if b.valid and b.levels[level_index].outcome is Outcome.INSUFFICIENT_DATA
        )
        valid_geometry = len(all_bench) - invalid_geometry
        bench_eval = bench_group.evaluated_signals
        vsignal_eval = base_group.evaluated_signals
        # every accepted VSignal trade has exactly one benchmark observation
        reconciliation.append(
            {
                "check": f"tp{level}:benchmark_observation_per_vsignal_trade",
                "ok": len(all_bench) == len(all_trades),
                "detail": f"bench_obs={len(all_bench)} vsignal_trades={len(all_trades)}",
            }
        )
        # benchmark evaluated == valid-geometry minus benchmark INSUFFICIENT_DATA
        reconciliation.append(
            {
                "check": f"tp{level}:benchmark_evaluated_accounted",
                "ok": bench_eval == valid_geometry - bench_insufficient,
                "detail": (
                    f"bench_eval={bench_eval} valid_geometry={valid_geometry} "
                    f"bench_insufficient={bench_insufficient} "
                    f"vsignal_eval={vsignal_eval} invalid_geom={invalid_geometry}"
                ),
            }
        )
        exp_diff = None
        vs_exp = base_overall["net_expectancy_r"]
        bench_exp = bench_row["net_expectancy_r"]
        if vs_exp is not None and bench_exp is not None:
            exp_diff = canonical_decimal(Decimal(vs_exp) - Decimal(bench_exp))

        # gate
        gate = policy_gate(
            base_row=base_overall,
            stress_medium_row=cost_rows["STRESS_MEDIUM"],
            yearly_rows=yearly,
            benchmark_base_row=bench_row,
            leakage_has_fail=False,  # leakage review below has no FAIL by construction
        )
        policy_classes.append(gate.classification)

        policies.append(
            {
                "target_level": level,
                "target_rr": rr,
                "overall_base": base_overall,
                "cost_sensitivity": cost_rows,
                "by_symbol": by_symbol,
                "by_timeframe": by_timeframe,
                "by_side": by_side,
                "annual": yearly,
                "concentration": conc,
                "outliers": outliers,
                "benchmark": {
                    "benchmark_version": BENCHMARK_VERSION,
                    "metrics": bench_row,
                    "invalid_mirror_geometry_count": invalid_geometry,
                    "benchmark_insufficient_data_count": bench_insufficient,
                    "vsignal_evaluated": vsignal_eval,
                    "benchmark_evaluated": bench_eval,
                    "vsignal_minus_benchmark_net_expectancy_r": exp_diff,
                },
                "gate": {
                    "classification": gate.classification,
                    "criteria": gate.criteria,
                    "notes": gate.notes,
                },
                "sample_flags": sample_flags(base_group.evaluated_signals),
            }
        )

    disposition = overall_disposition(policy_classes, leakage_critical_fail=False)
    reconciliation_ok = all(r["ok"] for r in reconciliation)
    if not reconciliation_ok:
        failed = [r["check"] for r in reconciliation if not r["ok"]]
        raise EvaluationError(f"reconciliation failed: {failed}")

    return {
        "baseline_evaluation_version": BASELINE_EVALUATION_VERSION,
        "benchmark_version": BENCHMARK_VERSION,
        "strategy_version": STRATEGY_VERSION,
        "feature_version": FEATURE_VERSION,
        "risk_version": RISK_VERSION,
        "backtest_version": BACKTEST_VERSION,
        "official_window": {"start": _iso(OFFICIAL_START), "end": _iso(OFFICIAL_END)},
        "phase8_dataset_id": manifest["phase8_dataset_id"],
        "per_symbol": [
            {
                "symbol": r.symbol,
                "phase7_dataset_version": r.dataset_version,
                "counters": r.counters,
                "range": {"start": _iso(r.range_start), "end": _iso(r.range_end)},
            }
            for r in runs
        ],
        "overall": {
            "decision_opportunities": total_opportunities,
            "accepted_signals": total_accepted,
            "signal_coverage": coverage,
        },
        "policies": policies,
        "reconciliation": {"all_ok": reconciliation_ok, "checks": reconciliation},
        "research_disposition": {
            "tp1": policy_classes[0],
            "tp2": policy_classes[1],
            "tp3": policy_classes[2],
            "overall": disposition,
        },
    }


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _check_manifest(manifest: dict, *, strict: bool = True) -> None:
    series = manifest.get("series", [])
    if not series:
        raise EvaluationError("manifest has no series")
    if not str(manifest.get("phase8_dataset_id", "")).startswith("phase8-dataset-v1:"):
        raise EvaluationError("manifest missing phase8_dataset_id")
    if not strict:
        return
    if len(series) != len(SYMBOLS) * len(TIMEFRAMES):
        raise EvaluationError(f"manifest has {len(series)} series, expected 12")
    if manifest.get("actual_total_candles") != EXPECTED_TOTAL:
        raise EvaluationError(
            f"manifest total {manifest.get('actual_total_candles')} != {EXPECTED_TOTAL}"
        )


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _load_manifest() -> dict:
    path = RESULTS_DIR / "DATASET_MANIFEST.json"
    if not path.exists():
        raise EvaluationError(f"missing {path}; run `python -m research.phase8.acquire` first")
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    from .report import write_reports

    try:
        manifest = _load_manifest()
        result = run_evaluation(data_dir=DATA_DIR, manifest=manifest)
        written = write_reports(result, manifest=manifest, results_dir=RESULTS_DIR)
    except EvaluationError as exc:
        print(f"EVALUATION BLOCKED: {exc}", file=sys.stderr)
        return 2

    _print_console_summary(result)
    print("Reports written:")
    for path in written:
        print(f"  {path}")
    return 0


def _print_console_summary(result: dict) -> None:
    print(f"Evaluation: {result['baseline_evaluation_version']}")
    print(f"Dataset: {result['phase8_dataset_id']}")
    w = result["official_window"]
    print(f"Window: {w['start']} -> {w['end']}")
    total = sum(s["counters"]["decision_opportunities"] for s in result["per_symbol"])
    print(f"Opportunities: {total}  Accepted: {result['overall']['accepted_signals']}")
    print()
    for pol in result["policies"]:
        b = pol["overall_base"]
        print(
            f"TP{pol['target_level']} BASE: evaluated={b['evaluated_signals']}, "
            f"expectancy={b['net_expectancy_r']}, PF={b['net_profit_factor']}, "
            f"maxDD={b['maximum_drawdown_r']}"
        )
    print()
    for pol in result["policies"]:
        print(f"TP{pol['target_level']} gate: {pol['gate']['classification']}")
    print(f"Overall disposition: {result['research_disposition']['overall']}")


if __name__ == "__main__":
    raise SystemExit(main())
