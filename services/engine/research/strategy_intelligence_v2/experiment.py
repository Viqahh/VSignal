"""`--freeze` pins everything; a plain run scores V2 once on quarantined 2022-25 gold and stops."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from research.adaptive_mvp import data, sim
from research.strategy_intelligence import engine
from research.strategy_intelligence import experiment as v1
from research.strategy_intelligence import signals as v1signals
from research.strategy_intelligence_v2 import macro, quality, strategies

HERE = Path(__file__).parent
PREREG = json.loads((HERE / "preregistration.json").read_text())
FROZEN, RESULT = HERE / "frozen.json", HERE / "results/experiment.json"
SPAN, GATES, RULES = v1.SPAN, PREREG["acceptance"], sim.Rules()
DEV_END, VAL = sim.ts("2025-01-01"), (sim.ts("2025-01-01"), sim.ts("2026-01-01"))


def digests() -> dict:
    files = [HERE / n for n in ("preregistration.json", "experiment.py", "strategies.py",
                                "macro.py", "quality.py", "results/data_quality.json",
                                "results/macro_manifest.json")]
    files += [Path(m.__file__) for m in (sim, data, engine, v1, v1signals)]
    return {f"{p.parent.name}/{p.name}": hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files}


def configs(mks, build, *args) -> dict:
    return v1.family(lambda mk: build(mk, *args), mks)


def score(mks, plans: dict) -> tuple[dict, dict, list]:
    runs, stressed, rows = {}, {}, []
    for key, (tf, sigs) in plans.items():
        tr = runs[key] = v1.replay(mks, tf, sigs, SPAN)
        hard = stressed[key] = v1.replay(mks, tf, sigs, SPAN, RULES, v1.STRESS)
        dev = [t for t in tr if t.exit_utc < DEV_END - v1.EMBARGO]
        va = v1.within(tr, *VAL)
        row = {"config": key, "signals": sum(map(len, sigs)), "all": sim.stats(tr, ci=False),
               "buy": sim.stats([t for t in tr if t.direction > 0], ci=False),
               "sell": sim.stats([t for t in tr if t.direction < 0], ci=False),
               "dev": sim.stats(dev, ci=False), "val": sim.stats(va, ci=False),
               "stress2x_exp_r": sim.stats(hard, ci=False).get("exp_r")}
        row["eligible"] = bool(len(tr) >= 300 and dev and va and v1.mean_r(dev) > 0
                               and v1.mean_r(va) > 0 and v1.mean_r(hard) > 0)
        rows.append(row)
    return runs, stressed, rows


def in_halves(trades):
    return [t for _, a, b in v1.HALVES for t in v1.within(trades, sim.ts(a), sim.ts(b))]


def risk_adjusted(trades) -> float | None:
    """Mean over spread of weekly R, annualized. Descriptive."""
    if len(trades) < 10:
        return None
    x = np.zeros((SPAN[1] - SPAN[0]) // (7 * 86400) + 1)
    for t in trades:
        x[(t.entry_utc - SPAN[0]) // (7 * 86400)] += t.r
    return float(x.mean() / x.std(ddof=1) * 52 ** .5)


def main() -> None:
    if "--freeze" in sys.argv:
        if FROZEN.exists():
            raise SystemExit("already frozen")
        FROZEN.write_text(json.dumps(digests(), indent=1) + "\n")
        return
    if json.loads(FROZEN.read_text()) != digests():
        raise SystemExit("something frozen changed; run is void")
    if json.loads(macro.RESULT.read_text()) != json.loads(json.dumps(macro.manifest())):
        raise SystemExit("macro files do not match their manifest")
    if RESULT.exists() and "--verify" not in sys.argv:
        raise SystemExit("already scored; use --verify to reproduce it")
    m = strategies.Macro(macro.treasury("real_yield", "10 YR"), macro.broad_dollar())
    mks = [sim.Market(p) for p in quality.load("quarantined-v2")]
    rec = [sim.Market(p) for p in quality.load("recovered-sensitivity-v2")]
    out: dict = {"frozen": digests(), "families": {}}
    cplans = configs(mks, strategies.controls)
    cruns, _, crows = score(mks, cplans)
    out["controls"] = {"rows": crows, "walk_forward_halves": {
        k: sim.stats(in_halves(t)) for k, t in cruns.items()}}
    base = v1.replay(mks, "H1", [engine.canonical_signals(mk, "H1", "FIX_BASE") for mk in mks],
                     SPAN)
    everything, kept = {}, {}
    for fam, build in strategies.FAMILIES.items():
        plans = configs(mks, build, m)
        if sorted(plans) != sorted(PREREG["families"][fam]["configurations"]):
            raise SystemExit(f"{fam}: configurations differ from the pre-registration")
        kept[fam] = (plans, *score(mks, plans))
        everything |= kept[fam][1]
    p = engine.max_t_pvalues(everything, SPAN)
    for fam, (plans, runs, stressed, rows) in kept.items():
        steps, pooled, hard, picks = v1.walk_forward(runs, stressed, SPAN[1])
        info = sorted((r for r in rows if r["all"]["n"] >= 300),
                      key=lambda r: -r["all"]["exp_r"]) or sorted(
                          rows, key=lambda r: -r["all"]["n"])
        ranked = [r for r in info if r["eligible"]]
        best = (ranked or info)[0]["config"]
        exit_name = best.rsplit("/", 1)[1]
        traded = [(a, b, k.rsplit("/", 1)[1]) for k, a, b in picks if k]
        # Ablation and drift use exactly the halves, exits and days in which the family traded.
        tech = [t for a, b, e in traded for t in v1.within(
            cruns[f"CTRL/D1_TREND_ONLY/{e}"], a, b)]
        drift = []
        for k, a, b in picks:
            if k:
                tf, sigs = plans[k]
                drift += v1.within(v1.replay(mks, tf, [[s._replace(direction=1) for s in x]
                                                       for x in sigs], SPAN), a, b)
        bs, ts, ds, ps = (sim.stats(x) for x in (in_halves(base), tech, drift, pooled))
        vs = sim.stats(v1.within(runs[best], *VAL), ci=False)
        qs = v1.quarters(pooled)
        frac = sum(v["exp_r"] > 0 for v in qs.values()) / len(qs) if qs else 0.0
        n = ps["n"]
        checks = {
            "selected_was_eligible_candidate": bool(ranked),
            "validation_year_trades": vs["n"] >= GATES["validation_year_trades_min"],
            "pooled_oos_trades": n >= GATES["pooled_oos_trades_min"],
            "pooled_expectancy_positive_and_above_baseline":
                n > 0 and ps["exp_r"] > 0 and ps["exp_r"] > bs["exp_r"],
            "pooled_above_always_buy_same_days": n > 0 and ps["exp_r"] > ds["exp_r"],
            "pooled_above_technical_only": n > 0 and ts["n"] > 0 and ps["exp_r"] > ts["exp_r"],
            "pooled_win_rate_above_baseline": n > 0 and ps["win_rate"] > bs["win_rate"],
            "pooled_profit_factor": n > 0 and ps["pf"] >= GATES["pooled_profit_factor_min"],
            "pooled_max_drawdown": n > 0 and ps["max_dd_r"] <= GATES["pooled_max_drawdown_r_max"],
            "pooled_ci_low": n >= 10 and ps["exp_r_ci95"][0] > 0,
            "pooled_stress_2x": bool(hard) and v1.mean_r(hard) > 0,
            "positive_quarters": frac >= GATES["pooled_positive_quarters_min_fraction"],
            "family_wise_p": p[best] <= GATES["family_wise_p_max"],
            "profit_factor_selected_validation_year":
                vs["n"] > 0 and vs["pf"] >= GATES["pooled_profit_factor_min"]}
        tf, sigs = plans[best]
        rec_plans = configs(rec, strategies.FAMILIES[fam], m)
        late = configs(mks, strategies.FAMILIES[fam], m, 1)
        out["families"][fam] = {
            "configurations": len(rows), "eligible": len(ranked), "rows": rows,
            "walk_forward": steps, "selected": best, "selected_exit": exit_name,
            "selected_was_eligible": bool(ranked), "family_wise_p": p[best],
            "selected_2022_2025": v1.extended(runs[best], SPAN),
            "selected_risk_adjusted_annual": risk_adjusted(runs[best]),
            "selected_validation_year": vs, "pooled_oos": v1.extended(pooled, SPAN),
            "pooled_quarters": qs, "pooled_positive_quarter_fraction": frac,
            "pooled_stress2x_exp_r": v1.mean_r(hard) if hard else None,
            "baseline_same_halves": bs, "technical_only_same_halves": ts,
            "always_buy_same_days": ds, "breakdown_selected": v1.breakdown(mks, runs[best]),
            "cost_sensitivity": {k: sim.stats(v1.replay(mks, tf, sigs, SPAN, RULES, c),
                                              ci=False).get("exp_r") for k, c in
                                 {**sim.STRESS, "DEMO_LIKE": engine.DEMO_LIKE}.items()}
            | {"SWAP_RATE_7PCT_LONG_1PCT_SHORT": v1.swap_restated(runs[best])},
            "robustness_selected": {
                "macro_one_observation_later": sim.stats(
                    v1.replay(mks, *late[best], SPAN), ci=False),
                "recovered_data": sim.stats(v1.replay(rec, *rec_plans[best], SPAN), ci=False)},
            "recovered_data_rows": {k: sim.stats(v1.replay(rec, *x, SPAN), ci=False).get("exp_r")
                                    for k, x in rec_plans.items()},
            "compatibility": v1.portfolio(mks, tf, sigs, SPAN, runs[best]),
            "checks": checks, "pass": all(checks.values())}
    out["family_wise_p_all"] = {k: p[k] for k in sorted(p, key=p.get)}
    out["verdict"] = ("RESEARCH_LEAD_READY_FOR_FORWARD_VALIDATION" if any(
        f["pass"] for f in out["families"].values()) else "NO_CANDIDATE_PASSED")
    text = json.dumps(out, indent=1, default=float)
    if RESULT.exists():
        same = text == RESULT.read_text()
        print("reproduced" if same else "MISMATCH")
        raise SystemExit(0 if same else 1)
    RESULT.write_text(text)
    print(out["verdict"])


if __name__ == "__main__":
    main()
