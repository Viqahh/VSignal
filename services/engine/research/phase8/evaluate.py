"""Memory-bounded baseline evaluation.

v0.1 (`run_evaluation`): one symbol at a time over the single official window.
v0.2 (`run_evaluation_v0_2`): one symbol at a time, **two** clean contiguous
segments (`SEGMENT_A` / `SEGMENT_B`) that exclude the frozen 2023-03-24
exchange-halt interval — each segment is its own Phase 7 `run_backtest`, never
concatenated.

Both paths feed the same `evaluate_from_runs` analysis (cross-symbol
aggregation, cost re-pricing via the accepted Phase 7 `execute`, calendar-year
buckets, concentration, corrected outliers, mirror benchmark, gates). The
leakage result is derived from the run and wired into the gate — never
hardcoded. Nothing here changes `backtest-v0.1` or any earlier contract.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from app.backtest import BACKTEST_VERSION, Outcome, canonical_decimal, run_backtest
from app.backtest.barriers import LOWER_TIMEFRAME_PREFERENCE
from app.backtest.execution import execute
from app.backtest.models import BacktestReport, BacktestTrade
from app.features import FEATURE_VERSION, calculate_features
from app.risk import RISK_VERSION
from app.signals import STRATEGY_VERSION

from . import protocol as _V1
from . import protocol_v0_2 as _V2
from .acquire import DATA_DIR, RESULTS_DIR, seg_snapshot_path, snapshot_path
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
from .leakage import build_leakage_evidence


def _sort_key(x):
    return (x.analysis_open_time, x.symbol, x.timeframe, x.side)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


class EvaluationError(RuntimeError):
    """A blocking reconciliation / manifest / dataset failure."""


@dataclass(frozen=True)
class SymbolRun:
    symbol: str
    counters: dict                       # summed across segments
    phase7_dataset_versions: dict        # segment/label -> Phase 7 dataset_version
    range_start: datetime
    range_end: datetime
    trades: tuple[BacktestTrade, ...]
    bench_trades: tuple[BenchTrade, ...]
    segment_counters: dict = field(default_factory=dict)  # v0.2: label -> counters
    post_incident_warmup_excluded_rows: int = 0           # v0.2


def _lower_candidates(symbol: str, timeframe: str, datasets: dict, timeframes):
    return [
        (lt, datasets[(symbol, lt)])
        for lt in LOWER_TIMEFRAME_PREFERENCE[timeframe]
        if (symbol, lt) in datasets
    ]


def _backtest_one(
    symbol: str, datasets: dict, timeframes
) -> tuple[BacktestReport, list[BenchTrade]]:
    base_series = [(symbol, tf) for tf in timeframes]
    report: BacktestReport = run_backtest(
        datasets, base_series=base_series, config=_V1.COST_SCENARIOS["BASE"]
    )
    open_index = {
        tf: {c.open_time: i for i, c in enumerate(datasets[(symbol, tf)])}
        for tf in timeframes
    }
    bench: list[BenchTrade] = []
    for trade in report.trades:
        series = datasets[(symbol, trade.timeframe)]
        bench.append(
            evaluate_benchmark_trade(
                vsignal_side=trade.side,
                symbol=symbol,
                timeframe=trade.timeframe,
                analysis_open_time=trade.analysis_open_time,
                entry=trade.reference_entry,
                r=trade.risk_distance,
                expires_at=trade.expires_at,
                series=series,
                entry_index=open_index[trade.timeframe][trade.entry_open_time],
                lower_candidates=_lower_candidates(symbol, trade.timeframe, datasets, timeframes),
                config=_V1.COST_SCENARIOS["BASE"],
            )
        )
    return report, bench


# --------------------------------------------------------------------------- #
# v0.1 — single window per symbol
# --------------------------------------------------------------------------- #

def run_symbol(symbol: str, data_dir: Path) -> SymbolRun:
    timeframes = _V1.TIMEFRAMES
    datasets = {
        (symbol, tf): read_snapshot(snapshot_path(symbol, tf, data_dir)) for tf in timeframes
    }
    report, bench = _backtest_one(symbol, datasets, timeframes)
    run = SymbolRun(
        symbol=symbol,
        counters=report.counters.model_dump(),
        phase7_dataset_versions={"FULL": report.dataset_version},
        range_start=report.start_date,
        range_end=report.end_date,
        trades=tuple(report.trades),
        bench_trades=tuple(bench),
    )
    del datasets
    return run


# --------------------------------------------------------------------------- #
# v0.2 — two segments per symbol, never concatenated
# --------------------------------------------------------------------------- #

def _first_ready_index(candles: Sequence) -> int:
    rows = calculate_features(list(candles))
    for i, r in enumerate(rows):
        if r.is_ready:
            return i
    return len(rows)


def run_symbol_segmented(symbol: str, data_dir: Path) -> SymbolRun:
    timeframes = _V2.TIMEFRAMES
    seg_counters: dict = {}
    seg_versions: dict = {}
    trades: list[BacktestTrade] = []
    bench: list[BenchTrade] = []
    warmup_excluded = 0
    starts: list[datetime] = []
    ends: list[datetime] = []

    for seg_name, _lo, _hi in _V2.SEGMENTS:
        datasets = {
            (symbol, tf): read_snapshot(seg_snapshot_path(symbol, tf, seg_name, data_dir))
            for tf in timeframes
        }
        report, seg_bench = _backtest_one(symbol, datasets, timeframes)
        seg_counters[seg_name] = report.counters.model_dump()
        seg_versions[seg_name] = report.dataset_version
        trades.extend(report.trades)
        bench.extend(seg_bench)
        starts.append(report.start_date)
        ends.append(report.end_date)
        if seg_name == "SEGMENT_B":
            # Phase 3 warm-up restarts here — those rows would have been
            # decision opportunities in a continuous series. Reported, not hidden.
            warmup_excluded = sum(_first_ready_index(datasets[(symbol, tf)]) for tf in timeframes)
        del datasets

    summed = {
        k: sum(seg_counters[s][k] for s in seg_counters)
        for k in seg_counters["SEGMENT_A"]
    }
    return SymbolRun(
        symbol=symbol,
        counters=summed,
        phase7_dataset_versions=seg_versions,
        range_start=min(starts),
        range_end=max(ends),
        trades=tuple(trades),
        bench_trades=tuple(bench),
        segment_counters=seg_counters,
        post_incident_warmup_excluded_rows=warmup_excluded,
    )


# --------------------------------------------------------------------------- #
# Aggregation + cost re-pricing (reuses Phase 7 ``execute``)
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
            continue
        lvl = b.levels[level_index]
        pairs.append(
            (
                _T(b.symbol, b.timeframe, b.side, b.analysis_open_time),
                _O(lvl.outcome, lvl.gross_r, lvl.net_r),
            )
        )
    return pairs


# --------------------------------------------------------------------------- #
# Shared analysis
# --------------------------------------------------------------------------- #

def evaluate_from_runs(
    runs: Sequence[SymbolRun],
    *,
    protocol_mod,
    manifest: dict,
    leakage_evidence,
    segment_meta: dict | None = None,
) -> dict:
    P = protocol_mod
    all_trades: list[BacktestTrade] = sorted((t for r in runs for t in r.trades), key=_sort_key)
    all_bench: list[BenchTrade] = sorted((b for r in runs for b in r.bench_trades), key=_sort_key)

    total_opportunities = sum(r.counters["decision_opportunities"] for r in runs)
    total_accepted = sum(r.counters["accepted_signals"] for r in runs)
    coverage = (
        canonical_decimal(Decimal(total_accepted) / Decimal(total_opportunities))
        if total_opportunities
        else None
    )

    leak_has_fail = leakage_evidence.has_fail
    leak_critical = leakage_evidence.critical_fail

    policies: list[dict] = []
    policy_classes: list[str] = []
    reconciliation: list[dict] = []

    for level_index, (level, rr) in enumerate(P.TP_LEVELS):
        base_pairs = _reprice_pairs(all_trades, level_index, P.COST_SCENARIOS["BASE"])
        bench_pairs = _bench_pairs(all_bench, level_index)

        cost_rows: dict[str, dict] = {}
        for name in P.COST_SCENARIO_ORDER:
            cost_rows[name] = metric_row(
                group(_reprice_pairs(all_trades, level_index, P.COST_SCENARIOS[name]))
            )
        base_overall = cost_rows["BASE"]
        base_group = group(base_pairs)

        wle = (base_overall["wins"], base_overall["losses"], base_overall["expired"])
        for name, row in cost_rows.items():
            reconciliation.append(
                {
                    "check": f"tp{level}:cost_scenario_wle_matches_base:{name}",
                    "ok": (row["wins"], row["losses"], row["expired"]) == wle,
                    "detail": f"{(row['wins'], row['losses'], row['expired'])} vs BASE {wle}",
                }
            )
        reconciliation.append(
            {
                "check": f"tp{level}:wins+losses+expired==evaluated",
                "ok": base_group.wins + base_group.losses + base_group.expired
                == base_group.evaluated_signals,
                "detail": f"{base_group.wins}+{base_group.losses}+{base_group.expired} vs "
                f"{base_group.evaluated_signals}",
            }
        )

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

        yearly: list[dict] = []
        year_eval_sum = 0
        for label, _lo, _hi in assign_year_buckets():
            yr_pairs = [(t, o) for t, o in base_pairs if assign_year(t.analysis_open_time) == label]
            g = group(yr_pairs)
            year_eval_sum += g.evaluated_signals
            yearly.append(
                {"year": label, **metric_row(g), "flags": sample_flags(g.evaluated_signals)}
            )
        reconciliation.append(
            {
                "check": f"tp{level}:calendar_years_reconcile_to_overall",
                "ok": year_eval_sum == base_group.evaluated_signals,
                "detail": f"years_sum={year_eval_sum} overall={base_group.evaluated_signals}",
            }
        )

        conc = {
            "by_symbol": concentration(base_pairs, lambda t: t.symbol),
            "by_timeframe": concentration(base_pairs, lambda t: t.timeframe),
            "by_side": concentration(base_pairs, lambda t: t.side),
        }
        conc["extremes"] = {
            d: concentration_extremes(conc[d])
            for d in ("by_symbol", "by_timeframe", "by_side")
        }

        outliers = outlier_row(base_pairs)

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
        reconciliation.append(
            {
                "check": f"tp{level}:benchmark_observation_per_vsignal_trade",
                "ok": len(all_bench) == len(all_trades),
                "detail": f"bench_obs={len(all_bench)} vsignal_trades={len(all_trades)}",
            }
        )
        reconciliation.append(
            {
                "check": f"tp{level}:benchmark_evaluated_accounted",
                "ok": bench_eval == valid_geometry - bench_insufficient,
                "detail": f"bench_eval={bench_eval} valid_geometry={valid_geometry} "
                f"bench_insufficient={bench_insufficient} vsignal_eval={vsignal_eval} "
                f"invalid_geom={invalid_geometry}",
            }
        )
        exp_diff = None
        _vs = base_overall["net_expectancy_r"]
        _bn = bench_row["net_expectancy_r"]
        if _vs is not None and _bn is not None:
            exp_diff = canonical_decimal(Decimal(_vs) - Decimal(_bn))

        # segment-boundary INSUFFICIENT_DATA (v0.2): trades in SEGMENT_A whose
        # holding horizon would cross the incident boundary.
        boundary_insufficient = None
        if segment_meta is not None:
            boundary_insufficient = sum(
                1
                for t in all_trades
                if _V2.segment_of(t.analysis_open_time) == "SEGMENT_A"
                and t.target_outcomes[level_index].outcome is Outcome.INSUFFICIENT_DATA
            )

        gate = policy_gate(
            base_row=base_overall,
            stress_medium_row=cost_rows["STRESS_MEDIUM"],
            yearly_rows=yearly,
            benchmark_base_row=bench_row,
            leakage_has_fail=leak_has_fail,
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
                "segment_boundary_insufficient_data": boundary_insufficient,
                "gate": {
                    "classification": gate.classification,
                    "criteria": gate.criteria,
                    "notes": gate.notes,
                },
                "sample_flags": sample_flags(base_group.evaluated_signals),
            }
        )

    disposition = overall_disposition(policy_classes, leakage_critical_fail=leak_critical)
    reconciliation_ok = all(r["ok"] for r in reconciliation)
    if not reconciliation_ok:
        failed = [r["check"] for r in reconciliation if not r["ok"]]
        raise EvaluationError(f"reconciliation failed: {failed}")

    result = {
        "baseline_evaluation_version": P.BASELINE_EVALUATION_VERSION,
        "benchmark_version": BENCHMARK_VERSION,
        "strategy_version": STRATEGY_VERSION,
        "feature_version": FEATURE_VERSION,
        "risk_version": RISK_VERSION,
        "backtest_version": BACKTEST_VERSION,
        "official_window": {"start": _iso(P.OFFICIAL_START), "end": _iso(P.OFFICIAL_END)},
        "phase8_dataset_id": manifest["phase8_dataset_id"],
        "per_symbol": [
            {
                "symbol": r.symbol,
                "phase7_dataset_versions": r.phase7_dataset_versions,
                "counters": r.counters,
                "segment_counters": r.segment_counters,
                "post_incident_warmup_excluded_rows": r.post_incident_warmup_excluded_rows,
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
        "leakage": leakage_evidence.as_dict(),
        "research_disposition": {
            "tp1": policy_classes[0],
            "tp2": policy_classes[1],
            "tp3": policy_classes[2],
            "overall": disposition,
        },
    }
    if segment_meta is not None:
        result["segments"] = segment_meta
    return result


def assign_year_buckets():
    return _V1.YEAR_BUCKETS  # 2022-2025 — identical for v0.1 and v0.2


# --------------------------------------------------------------------------- #
# Manifest checks
# --------------------------------------------------------------------------- #

def _check_manifest_v1(manifest: dict, *, strict: bool) -> None:
    series = manifest.get("series", [])
    if not series:
        raise EvaluationError("manifest has no series")
    if not str(manifest.get("phase8_dataset_id", "")).startswith("phase8-dataset-v1:"):
        raise EvaluationError("manifest missing phase8-dataset-v1 id")
    if not strict:
        return
    if len(series) != len(_V1.SYMBOLS) * len(_V1.TIMEFRAMES):
        raise EvaluationError(f"manifest has {len(series)} series, expected 12")
    if manifest.get("actual_total_candles") != _V1.EXPECTED_TOTAL:
        raise EvaluationError(
            f"manifest total {manifest.get('actual_total_candles')} != {_V1.EXPECTED_TOTAL}"
        )


def _check_manifest_v2(manifest: dict, *, strict: bool) -> None:
    series = manifest.get("series", [])
    if not series:
        raise EvaluationError("manifest has no series")
    if not str(manifest.get("phase8_dataset_id", "")).startswith("phase8-dataset-v2:"):
        raise EvaluationError("manifest missing phase8-dataset-v2 id")
    if manifest.get("incident_id") != _V2.INCIDENT_ID:
        raise EvaluationError("manifest missing/incorrect incident_id")
    if not strict:
        return
    expected_series = len(_V2.SYMBOLS) * len(_V2.TIMEFRAMES) * len(_V2.SEGMENTS)  # 24
    if len(series) != expected_series:
        raise EvaluationError(f"manifest has {len(series)} series, expected {expected_series}")
    if manifest.get("actual_included_candles") != _V2.EXPECTED_INCLUDED_TOTAL:
        raise EvaluationError(
            f"manifest included total {manifest.get('actual_included_candles')} != "
            f"{_V2.EXPECTED_INCLUDED_TOTAL}"
        )


# --------------------------------------------------------------------------- #
# Public entry points
# --------------------------------------------------------------------------- #

def run_evaluation(*, data_dir: Path, manifest: dict, strict: bool = True) -> dict:
    _check_manifest_v1(manifest, strict=strict)
    symbols = sorted({s["symbol"] for s in manifest["series"]})
    runs = [run_symbol(symbol, data_dir) for symbol in symbols]
    leak = build_leakage_evidence(
        manifest=manifest,
        per_symbol_phase7_versions={
            f"{r.symbol}/FULL": r.phase7_dataset_versions["FULL"] for r in runs
        },
        counts_validated=strict,
        expected_total=_V1.EXPECTED_TOTAL,
        actual_total=manifest.get("actual_total_candles", 0),
    )
    return evaluate_from_runs(
        runs, protocol_mod=_V1, manifest=manifest, leakage_evidence=leak
    )


def run_evaluation_v0_2(*, data_dir: Path, manifest: dict, strict: bool = True) -> dict:
    _check_manifest_v2(manifest, strict=strict)
    symbols = sorted({s["symbol"] for s in manifest["series"]})
    runs = [run_symbol_segmented(symbol, data_dir) for symbol in symbols]

    seg_versions = {}
    for r in runs:
        for seg, ver in r.phase7_dataset_versions.items():
            seg_versions[f"{r.symbol}/{seg}"] = ver

    leak = build_leakage_evidence(
        manifest=manifest,
        per_symbol_phase7_versions=seg_versions,
        counts_validated=strict,
        expected_total=_V2.EXPECTED_INCLUDED_TOTAL,
        actual_total=manifest.get("actual_included_candles", 0),
    )
    segment_meta = {
        "incident_id": _V2.INCIDENT_ID,
        "excluded_interval": {
            "start": _iso(_V2.INCIDENT_START),
            "end": _iso(_V2.INCIDENT_END),
        },
        "segments": [
            {"name": n, "start": _iso(lo), "end": _iso(hi)} for n, lo, hi in _V2.SEGMENTS
        ],
        "expected_included_per_symbol": dict(_V2.EXPECTED_INCLUDED_PER_SYMBOL),
        "expected_included_total": _V2.EXPECTED_INCLUDED_TOTAL,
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
    return evaluate_from_runs(
        runs,
        protocol_mod=_V2,
        manifest=manifest,
        leakage_evidence=leak,
        segment_meta=segment_meta,
    )


# --------------------------------------------------------------------------- #
# CLI (v0.1 — kept for the historical BLOCKED path)
# --------------------------------------------------------------------------- #

def _load_manifest(path: Path) -> dict:
    if not path.exists():
        raise EvaluationError(f"missing {path}; run acquisition first")
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    from .report import write_reports

    try:
        manifest = _load_manifest(RESULTS_DIR / "DATASET_MANIFEST.json")
        result = run_evaluation(data_dir=DATA_DIR, manifest=manifest)
        written = write_reports(result, manifest=manifest, results_dir=RESULTS_DIR)
    except EvaluationError as exc:
        print(f"EVALUATION BLOCKED: {exc}", file=sys.stderr)
        return 2
    _print_console_summary(result)
    print("Reports written:")
    for p in written:
        print(f"  {p}")
    return 0


def _print_console_summary(result: dict) -> None:
    print(f"Evaluation: {result['baseline_evaluation_version']}")
    print(f"Dataset: {result['phase8_dataset_id']}")
    w = result["official_window"]
    print(f"Window: {w['start']} -> {w['end']}")
    if "segments" in result:
        s = result["segments"]
        ei = s["excluded_interval"]
        print(f"Incident exclusion: {ei['start']} -> {ei['end']} ({s['incident_id']})")
        print(
            f"Included candles: {s['actual_included_total']} / {s['expected_included_total']}"
        )
    print(
        f"Opportunities: {result['overall']['decision_opportunities']}  "
        f"Accepted: {result['overall']['accepted_signals']}"
    )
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
    print(f"Leakage: {'FAIL' if result['leakage']['has_fail'] else 'no FAIL'}")
    print(f"Overall disposition: {result['research_disposition']['overall']}")


if __name__ == "__main__":
    raise SystemExit(main())
