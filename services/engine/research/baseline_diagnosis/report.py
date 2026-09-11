"""Orchestrates R1: reconcile -> collect -> diagnose -> candidate hypotheses ->
write the evidence files under ``results/``. Never overwrites Phase 8 evidence.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from . import analysis as A
from .analysis import bucket_row, candidate_eligibility, rank_candidate
from .collector import TradeDiagnostic, collect
from .protocol import (
    DIAGNOSIS_VERSION,
    DISCOVERY_END,
    DISCOVERY_START,
    HOLDOUT_END,
    HOLDOUT_START,
    INCIDENT_ID,
    MAX_CANDIDATES,
    MIN_CANDIDATE_COUNT,
    MIN_DIAGNOSTIC_COUNT,
    SEGMENTS,
)
from .verify import ReconciliationError, reconcile_runs_with_phase8

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def _iso(dt) -> str:
    return dt.isoformat()


def _included_days() -> int:
    total_seconds = sum((hi - lo).total_seconds() for _n, lo, hi in SEGMENTS)
    return int(total_seconds // 86400)


def _candidate_records(records: list[TradeDiagnostic], filter_fn) -> list[TradeDiagnostic]:
    return [r for r in records if filter_fn(r)]


def _baseline_symbol_expectancy(records, level_index) -> dict:
    out = {}
    for symbol in {r.symbol for r in records}:
        subset = [r for r in records if r.symbol == symbol]
        row = bucket_row(subset, level_index, len(records))
        exp = row["net_expectancy_r"]
        out[symbol] = Decimal(exp) if exp is not None else None
    return out


def _side_isolated(records) -> bool:
    if not records:
        return True
    buy = sum(1 for r in records if r.side == "BUY")
    sell = len(records) - buy
    total = len(records)
    return buy / total < 0.10 or sell / total < 0.10


def _candidate_evidence(
    *, candidate_id: str, family: str, rule: str, rationale: str, version_impact: str,
    records: list[TradeDiagnostic], full_records: list[TradeDiagnostic],
    committed_policies: list[dict],
) -> dict:
    per_level: list[dict] = []
    for level_index, level in enumerate((1, 2, 3)):
        subset_stats = bucket_row(records, level_index, max(len(records), 1))
        baseline_stats = committed_policies[level_index]["overall_base"]
        baseline_symbol_exp = _baseline_symbol_expectancy(full_records, level_index)
        symbols_improved = A.symbols_improved(records, baseline_symbol_exp, level_index)
        years_positive = A.years_positive(records, level_index)
        subset_exp = subset_stats["net_expectancy_r"]
        baseline_exp = baseline_stats["net_expectancy_r"]
        improves = (
            subset_exp is not None
            and baseline_exp is not None
            and Decimal(subset_exp) > Decimal(baseline_exp)
        )
        side_isolated = _side_isolated(records)
        ranking = rank_candidate(
            discovery_count=len(records),
            improves_expectancy=improves,
            symbols_improved=symbols_improved,
            years_positive=years_positive,
            side_isolated=side_isolated,
        )
        per_level.append(
            {
                "target_level": level,
                "discovery_evaluated_signals": subset_stats["evaluated_signals"],
                "discovery_gross_expectancy_r": subset_stats["gross_expectancy_r"],
                "discovery_base_net_expectancy_r": subset_stats["net_expectancy_r"],
                "discovery_win_rate": subset_stats["win_rate"],
                "baseline_base_net_expectancy_r": baseline_stats["net_expectancy_r"],
                "improves_over_baseline": improves,
                "symbols_improved_ge_3": symbols_improved,
                "calendar_years_positive_ge_2": years_positive,
                "side_isolated": side_isolated,
                "ranking": ranking,
            }
        )
    return {
        "candidate_id": candidate_id,
        "family": family,
        "exact_rule": rule,
        "version_impact": version_impact,
        "why_diagnostic_evidence_motivates_it": rationale,
        "discovery_sample_size": len(records),
        "eligibility": candidate_eligibility(len(records)),
        "per_tp_policy": per_level,
        "known_selection_bias_warning": (
            "This candidate rule was designed and evaluated on the same 2022-2025 "
            "discovery data whose Phase 8 failure motivated it; its discovery metrics "
            "are optimistically biased and it is NOT validated. It may only be gated "
            "against the frozen, untouched 2026-01-01..2026-09-01 holdout, once."
        ),
    }


def build_candidates(records: list[TradeDiagnostic], committed_policies: list[dict]) -> list[dict]:
    candidates = [
        _candidate_evidence(
            candidate_id="R1-CAND-A-SCORE-6",
            family="A. strategy threshold change",
            rule="Require |technical_score| >= 6 (raise the directional threshold from "
            "the frozen 4 to 6; strictly fewer, stronger-scored signals).",
            rationale=(
                "The frozen score-monotonicity check (§12) is the direct evidence: if "
                "net expectancy at score 6/7/8 is higher than at 4/5, a stronger "
                "threshold removes the weakest-quality accepted signals."
            ),
            version_impact="strategy_version bump required (trend-baseline-v0.1 -> "
            "a new trend-baseline-vX; the acceptance rule itself changes).",
            records=_candidate_records(records, lambda r: abs(r.technical_score) >= 6),
            full_records=records,
            committed_policies=committed_policies,
        ),
        _candidate_evidence(
            candidate_id="R1-CAND-B-MIN-RISK-DISTANCE",
            family="B. risk/economic filter",
            rule="Require risk_distance_bps >= 100 (skip trades whose stop distance "
            "is small relative to BASE modeled transaction costs).",
            rationale=(
                "The cost-to-risk diagnosis (§13) is the direct evidence: BASE cost "
                "drag is largest, relative to R, for the smallest risk_distance_bps "
                "bins; a minimum-distance economic filter removes exactly those."
            ),
            version_impact="risk_version bump required (risk-v0.1 -> a new risk-vX; "
            "a new acceptance-time filter on risk geometry).",
            records=_candidate_records(records, lambda r: r.risk_distance_bps >= 100),
            full_records=records,
            committed_policies=committed_policies,
        ),
        _candidate_evidence(
            candidate_id="R1-CAND-D-H1-H4-ONLY",
            family="D. supported-timeframe scope change",
            rule="Restrict the supported product scope to H1 and H4 only (drop M15).",
            rationale=(
                "The frequency diagnosis (§14) is the direct evidence: M15 contributes "
                "the majority of accepted signals at the smallest median R in basis "
                "points and the largest absolute cost drag."
            ),
            version_impact="no strategy/risk/backtest contract changes; this is a "
            "product/deployment scope decision (which timeframes VSignal researches "
            "further), not a new strategy_version.",
            records=_candidate_records(records, lambda r: r.timeframe in ("H1", "H4")),
            full_records=records,
            committed_policies=committed_policies,
        ),
    ]
    assert len(candidates) <= MAX_CANDIDATES
    return candidates


def recommended_next_action(candidates: list[dict]) -> str:
    rankings = {c["candidate_id"]: [p["ranking"] for p in c["per_tp_policy"]] for c in candidates}
    if any("PRIMARY" in v for v in rankings.values()):
        return "FREEZE_ONE_CANDIDATE_FOR_2026_HOLDOUT"
    if any("SECONDARY" in v for v in rankings.values()):
        return "MORE_DIAGNOSIS_REQUIRED"
    return "MORE_DIAGNOSIS_REQUIRED"


def run_r1() -> dict:
    records, runs = collect()
    committed, _reproduced, recon_checks = reconcile_runs_with_phase8(runs)

    if len(records) != committed["overall"]["accepted_signals"]:
        raise ReconciliationError(
            f"R1 = BLOCKED — collector produced {len(records)} diagnostic records, "
            f"committed Phase 8 accepted_signals={committed['overall']['accepted_signals']}"
        )

    days = _included_days()
    diagnosis: dict = {
        "diagnosis_version": DIAGNOSIS_VERSION,
        "discovery_window": {"start": _iso(DISCOVERY_START), "end": _iso(DISCOVERY_END)},
        "frozen_future_holdout": {"start": _iso(HOLDOUT_START), "end": _iso(HOLDOUT_END)},
        "incident_id": INCIDENT_ID,
        "phase8_dataset_id": committed["phase8_dataset_id"],
        "phase8_baseline_evaluation_version": committed["baseline_evaluation_version"],
        "diagnostic_accepted_signals": len(records),
        "sample_thresholds": {
            "MIN_DIAGNOSTIC_COUNT": MIN_DIAGNOSTIC_COUNT,
            "MIN_CANDIDATE_COUNT": MIN_CANDIDATE_COUNT,
        },
        "policies": [],
    }

    extra_recon: list[dict] = []
    for level_index, level in enumerate((1, 2, 3)):
        overall_row = bucket_row(records, level_index, len(records))
        committed_overall = committed["policies"][level_index]["overall_base"]
        extra_recon.append(
            {
                "check": f"tp{level}_diagnostic_evaluated_matches_committed",
                "ok": overall_row["evaluated_signals"] == committed_overall["evaluated_signals"],
                "detail": f"{overall_row['evaluated_signals']} vs "
                f"{committed_overall['evaluated_signals']}",
            }
        )
        extra_recon.append(
            {
                "check": f"tp{level}_diagnostic_net_expectancy_exact_match_committed",
                "ok": overall_row["net_expectancy_r"] == committed_overall["net_expectancy_r"],
                "detail": f"{overall_row['net_expectancy_r']} vs "
                f"{committed_overall['net_expectancy_r']}",
            }
        )

        dims = A.dimension_tables(records, level_index)
        # reconcile: sums of exclusive buckets must equal the overall evaluated count
        for dim_name in ("timeframe", "symbol", "side", "abs_technical_score"):
            subtotal = sum(row["evaluated_signals"] for row in dims[dim_name].values())
            extra_recon.append(
                {
                    "check": f"tp{level}_{dim_name}_sums_to_overall",
                    "ok": subtotal == overall_row["evaluated_signals"],
                    "detail": f"sum={subtotal} overall={overall_row['evaluated_signals']}",
                }
            )

        # reconcile every accepted Phase 8 breakdown bucket's net expectancy
        # exactly (not just its count) — catches any summation-order or
        # grouping drift the overall-only check above could miss.
        dim_to_committed = (
            ("symbol", "by_symbol"),
            ("timeframe", "by_timeframe"),
            ("side", "by_side"),
        )
        for dim_name, committed_key in dim_to_committed:
            committed_rows = dict(committed["policies"][level_index][committed_key])
            for bucket, row in dims[dim_name].items():
                c_row = committed_rows.get(bucket)
                ok = c_row is not None and row["net_expectancy_r"] == c_row["net_expectancy_r"]
                check_name = f"tp{level}_{dim_name}_{bucket}_net_expectancy_exact_match"
                extra_recon.append(
                    {
                        "check": check_name,
                        "ok": ok,
                        "detail": f"{row['net_expectancy_r']} vs "
                        f"{c_row['net_expectancy_r'] if c_row else None}",
                    }
                )

        diagnosis["policies"].append(
            {
                "target_level": level,
                "overall": overall_row,
                "dimensions": dims,
                "interactions": A.interaction_tables(records, level_index),
                "score_monotonicity": A.score_monotonicity(records, level_index),
                "cost_to_risk": A.cost_to_risk(records, level_index),
                "frequency": A.frequency_diagnosis(
                    records, level_index, {"M15": days, "H1": days, "H4": days}
                ),
                "rule_contribution": A.rule_contribution_diagnosis(records, level_index),
                "expiry": A.expiry_diagnosis(records, level_index),
                "gap_ambiguity": A.gap_ambiguity_diagnosis(records, level_index),
            }
        )

    if not all(c["ok"] for c in extra_recon):
        failed = [c["check"] for c in extra_recon if not c["ok"]]
        raise ReconciliationError(f"R1 = BLOCKED — diagnostic reconciliation failed: {failed}")

    candidates = build_candidates(records, committed["policies"])
    next_action = recommended_next_action(candidates)

    reconciliation = {
        "status": "OK",
        "checks": recon_checks + extra_recon,
    }

    return {
        "diagnosis": diagnosis,
        "candidates": candidates,
        "recommended_next_action": next_action,
        "reconciliation": reconciliation,
        "committed_phase8": {
            "baseline_evaluation_version": committed["baseline_evaluation_version"],
            "phase8_dataset_id": committed["phase8_dataset_id"],
            "research_disposition": committed["research_disposition"],
        },
    }


# --------------------------------------------------------------------------- #
# Writers
# --------------------------------------------------------------------------- #

def write_reports(result: dict, results_dir: Path = RESULTS_DIR) -> list[Path]:
    results_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    protocol_doc = {
        "diagnosis_version": DIAGNOSIS_VERSION,
        "discovery_window": result["diagnosis"]["discovery_window"],
        "frozen_future_holdout": result["diagnosis"]["frozen_future_holdout"],
        "sample_thresholds": result["diagnosis"]["sample_thresholds"],
        "incident_id": INCIDENT_ID,
        "note": "Exploratory diagnosis on already-observed 2022-2025 data. No result here "
        "is out-of-sample evidence. The 2026 holdout is reserved, not accessed.",
    }
    p = results_dir / "DIAGNOSIS_PROTOCOL.json"
    p.write_text(json.dumps(protocol_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    written.append(p)

    p = results_dir / "BASELINE_DIAGNOSIS.json"
    p.write_text(json.dumps(result["diagnosis"], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    written.append(p)

    p = results_dir / "RECONCILIATION.json"
    p.write_text(
        json.dumps(result["reconciliation"], indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    written.append(p)

    p = results_dir / "CANDIDATE_HYPOTHESES.md"
    p.write_text(_render_candidates_md(result), encoding="utf-8")
    written.append(p)

    p = results_dir / "BASELINE_DIAGNOSIS.md"
    p.write_text(_render_diagnosis_md(result), encoding="utf-8")
    written.append(p)

    return written


def _fmt(v) -> str:
    return "n/a" if v is None else str(v)


def _render_candidates_md(result: dict) -> str:
    lines = ["# VSignal R1 — Candidate Hypotheses (`baseline-diagnosis-v0.1`)", ""]
    lines.append(
        "Discovery-only. All metrics below were computed on the already-observed "
        "2022-2025 `baseline-eval-v0.2` dataset and are optimistically biased. No "
        "candidate here is validated or implemented. Only the frozen, untouched "
        "2026-01-01..2026-09-01 holdout may gate one reviewed candidate next.\n"
    )
    for c in result["candidates"]:
        lines.append(f"## {c['candidate_id']} — {c['family']}")
        lines.append("")
        lines.append(f"- **exact rule**: {c['exact_rule']}")
        lines.append(f"- **version impact**: {c['version_impact']}")
        lines.append(
            "- **why the diagnostic evidence motivates it**: "
            f"{c['why_diagnostic_evidence_motivates_it']}"
        )
        lines.append(f"- **discovery sample size**: {c['discovery_sample_size']} "
                      f"({c['eligibility']})")
        lines.append("")
        lines.append(
            "| TP | evaluated | discovery gross R | discovery BASE net R | "
            "beats baseline | symbols improved | years positive | side isolated | ranking |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for p in c["per_tp_policy"]:
            lines.append(
                f"| TP{p['target_level']} | {p['discovery_evaluated_signals']} | "
                f"{_fmt(p['discovery_gross_expectancy_r'])} | "
                f"{_fmt(p['discovery_base_net_expectancy_r'])} | "
                f"{p['improves_over_baseline']} | {p['symbols_improved_ge_3']} | "
                f"{p['calendar_years_positive_ge_2']} | {p['side_isolated']} | "
                f"**{p['ranking']}** |"
            )
        lines.append("")
        lines.append(f"> {c['known_selection_bias_warning']}")
        lines.append("")
    lines.append("## Proposed future holdout gate (not run in R1)")
    lines.append("")
    lines.append("```text")
    lines.append("2026 holdout evaluated trades >= 100")
    lines.append("BASE net expectancy > 0")
    lines.append("BASE net profit factor > 1")
    lines.append("STRESS_MEDIUM net expectancy > 0")
    lines.append("candidate BASE net expectancy > trend-baseline-v0.1 BASE net expectancy")
    lines.append("  on the same holdout protocol")
    lines.append("no leakage-critical fail")
    lines.append("```")
    lines.append("")
    lines.append(f"**Recommended next action**: `{result['recommended_next_action']}`")
    return "\n".join(lines) + "\n"


def _render_diagnosis_md(result: dict) -> str:
    d = result["diagnosis"]
    lines = ["# VSignal R1 — Baseline Diagnosis (`baseline-diagnosis-v0.1`)", ""]
    lines.append(
        f"Discovery window: {d['discovery_window']['start']} .. "
        f"{d['discovery_window']['end']}"
    )
    lines.append(
        f"Frozen future holdout (NOT accessed): {d['frozen_future_holdout']['start']} .. "
        f"{d['frozen_future_holdout']['end']}"
    )
    lines.append(f"Phase 8 dataset: `{d['phase8_dataset_id']}`")
    lines.append(f"Diagnostic accepted signals: {d['diagnostic_accepted_signals']}")
    lines.append("")
    for pol in d["policies"]:
        lvl = pol["target_level"]
        o = pol["overall"]
        lines.append(f"## TP{lvl}")
        lines.append(
            f"evaluated={o['evaluated_signals']} gross_expectancy={o['gross_expectancy_r']} "
            f"net_expectancy={o['net_expectancy_r']} net_PF={o['net_profit_factor']}"
        )
        lines.append("")
        lines.append("### Timeframe")
        for tf, row in pol["dimensions"]["timeframe"].items():
            lines.append(
                f"- {tf}: n={row['evaluated_signals']} share={row['count_share']} "
                f"gross={row['gross_expectancy_r']} net={row['net_expectancy_r']} "
                f"cost_drag_mean={row['cost_drag_r_mean']}"
            )
        lines.append("")
        lines.append("### Score buckets (monotonicity)")
        lines.append(f"Verdict: **{pol['score_monotonicity']['monotonic_verdict']}**")
        for s, row in pol["score_monotonicity"]["overall"].items():
            lines.append(
                f"- score {s}: n={row['evaluated_signals']} gross={row['gross_expectancy_r']} "
                f"net={row['net_expectancy_r']} win_rate={row['win_rate']}"
            )
        lines.append("")
        lines.append("### Cost-to-risk")
        ctr = pol["cost_to_risk"]
        lines.append(
            f"median risk_distance_bps={ctr['median_risk_distance_bps']} "
            f"median cost_drag_r={ctr['median_cost_drag_r']} "
            f"verdict={ctr['small_r_dominates_cost_drag_verdict']}"
        )
        for b, row in ctr["by_risk_distance_bps_bin"].items():
            lines.append(
                f"  - {b}: n={row['evaluated_signals']} cost_drag_mean={row['cost_drag_r_mean']}"
            )
        lines.append("")
        lines.append("### Full trend stack / breakout family")
        for dim in ("full_trend_stack", "breakout_family", "volume_confirmed_breakout"):
            for k, row in pol["dimensions"][dim].items():
                lines.append(
                    f"- {dim}={k}: n={row['evaluated_signals']} net={row['net_expectancy_r']}"
                )
        lines.append("")
        lines.append("### Expiry")
        for tf, row in pol["expiry"].items():
            lines.append(
                f"- {tf}: expired={row['expired_count']} rate={row['expired_rate']} "
                f"mean_net_r={row['mean_net_r_of_expired']} pos/zero/neg="
                f"{row['expired_positive_gross_r_count']}/{row['expired_zero_gross_r_count']}/"
                f"{row['expired_negative_gross_r_count']}"
            )
        lines.append("")
        lines.append("### Gap / ambiguity resolutions")
        for res, row in pol["gap_ambiguity"].items():
            lines.append(
                f"- {res}: n={row.get('count', 0)} share={row.get('share')} "
                f"net={row.get('net_expectancy_r')}"
            )
        lines.append("")
    lines.append("## Selection-bias warning")
    lines.append(
        "All candidate hypotheses were generated from already-observed 2022-2025 data. "
        "Discovery metrics above are optimistically biased. None are validated. Only the "
        "frozen 2026 holdout may be used for the next candidate gate; if a candidate fails "
        "that holdout, it must not be re-tuned against the same holdout and rerun."
    )
    lines.append("")
    lines.append(f"Recommended next action: `{result['recommended_next_action']}`")
    return "\n".join(lines) + "\n"


def main() -> int:
    import sys

    from .verify import ReconciliationError

    try:
        result = run_r1()
        written = write_reports(result)
    except ReconciliationError as exc:
        print(f"R1 BLOCKED: {exc}", file=sys.stderr)
        return 2
    print(f"Diagnosis version : {result['diagnosis']['diagnosis_version']}")
    print(f"Accepted signals  : {result['diagnosis']['diagnostic_accepted_signals']}")
    print(f"Recommended next  : {result['recommended_next_action']}")
    print("Reports written:")
    for path in written:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
