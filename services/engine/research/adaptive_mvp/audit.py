"""Reconcile the executed walk-forward with the frozen rule. 2022-2025 only, report only.

The frozen text says "best eligible net expectancy (R) on the window alone ... (>= 100
trades)". The run applied only the trade-count floor and took the least bad configuration
when every window expectancy was negative. This audit scores the stricter readings beside
it, proves the window selection by recomputing it on truncated data, and adds Demo-like
execution constraints. It changes no criterion, selection, verdict or holdout result.
"""

from __future__ import annotations

import json

from research.adaptive_mvp import sim
from research.adaptive_mvp.data import load
from research.adaptive_mvp.experiment import HALVES, RESULTS, RULES, SPAN, within

STRESS = sim.STRESS["SLIP_SPREAD_2X"]


def window(trades, end):
    return [t for t in trades if t.entry_utc < end and t.exit_utc < end]


def mean_r(trades):
    return sum(t.r for t in trades) / len(trades) if trades else float("-inf")


def choose(runs, stressed, end, reading):
    score = {}
    for key, trades in runs.items():
        seen = window(trades, end)
        if len(seen) < (300 if reading == "FULL_ELIGIBILITY" else 100):
            continue
        r = mean_r(seen)
        if reading != "AS_RUN" and r <= 0:
            continue
        if reading == "FULL_ELIGIBILITY" and mean_r(window(stressed[key], end)) <= 0:
            continue
        score[key] = r
    return max(score, key=score.get) if score else None


def main() -> None:
    mk = sim.Market(load((2022, 2023, 2024, 2025)))
    exp = json.loads((RESULTS / "experiment.json").read_text())
    out: dict = {"readings": {
        "AS_RUN": "best window expectancy with >= 100 window trades, even if negative",
        "POSITIVE_WINDOW": "also requires positive window expectancy; otherwise no trade",
        "FULL_ELIGIBILITY": "also >= 300 window trades and positive at 2x slippage + spread "
                            "(the selection rule's tests that a past-only window can apply)"}}
    for tf in sim.SECONDS:
        keys = [(e, g) for g in sim.GEOMETRIES for e in sim.ENTRIES]
        cache: dict = {}
        runs = {k: sim.run(mk, tf, *k, SPAN, RULES, sim.BASE, cache) for k in keys}
        stressed = {k: sim.run(mk, tf, *k, SPAN, RULES, STRESS) for k in keys}
        res: dict = {}
        for reading in out["readings"]:
            pooled, steps = [], []
            for name, a, b in HALVES:
                best = choose(runs, stressed, sim.ts(a), reading)
                got = within(runs[best], (sim.ts(a), sim.ts(b))) if best else []
                pooled += got
                steps.append({"half": name, "selected": best, "n": len(got),
                              "exp_r": mean_r(got) if got else None})
            res[reading] = {"steps": steps, "pooled": sim.stats(pooled)}
        assert [s["selected"] for s in res["AS_RUN"]["steps"]] == [
            tuple(w["selected"]) for w in exp[tf]["walk_forward"]], "as-run selection differs"
        # Leakage proof: the first step chosen from data that ends at the window.
        name, a, _ = HALVES[0]
        past = sim.Market(mk.m1[mk.utc < sim.ts(a)])
        cut = {k: sim.run(past, tf, *k, SPAN, RULES) for k in keys}
        res["truncated_first_step_matches"] = (
            choose(cut, None, sim.ts(a), "AS_RUN") == choose(runs, None, sim.ts(a), "AS_RUN"))
        key = tuple(exp[tf]["selected"])
        demo_cost = sim.Cost(entry_slip=0.31, stop_slip=0.19)
        original = sim.MAX_SPREAD
        sim.MAX_SPREAD = 0.30
        try:
            res["demo_like_2022_2025"] = {
                "baseline": sim.stats(sim.run(mk, tf, "NONE", "FIX_BASE", SPAN, RULES, demo_cost)),
                "selected": sim.stats(sim.run(mk, tf, *key, SPAN, RULES, demo_cost))}
        finally:
            sim.MAX_SPREAD = original
        out[tf] = res
    (RESULTS / "walk_forward_audit.json").write_text(json.dumps(out, indent=1, default=float))
    for tf in sim.SECONDS:
        print(tf, "truncated match", out[tf]["truncated_first_step_matches"])
        for r in out["readings"]:
            p = out[tf][r]["pooled"]
            print(" ", r, p.get("n"), p.get("exp_r"), p.get("exp_r_ci95"), p.get("pf"),
                  [s["selected"] for s in out[tf][r]["steps"]])
        for k, v in out[tf]["demo_like_2022_2025"].items():
            print("  demo", k, v["n"], v["exp_r"], v["pf"], v["exp_r_ci95"])


if __name__ == "__main__":
    main()
