"""Recalculate Adaptive MVP 2022-25 figures on clean data. Same frozen code, configurations, rules.

A data correction, never a selection: the frozen selection and its verdict stay as they are. What
the frozen rule would have selected on clean data is reported beside it. 2026 is touched only to
repeat the frozen candidate's published holdout trades for the pooled interval.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from research.adaptive_mvp import data, holdout, sim
from research.adaptive_mvp.experiment import (
    BASELINE,
    DEV,
    HALVES,
    RESULTS,
    RULES,
    SPAN,
    VAL,
    ablations,
    within,
)
from research.strategy_intelligence_v2 import quality

OUT = Path(__file__).parent / "results/adaptive_correction.json"
STRESS = sim.STRESS["SLIP_SPREAD_2X"]


def run(mks, tf, entry, geometry, rules=RULES, cost=sim.BASE, caches=None):
    """Segments in order; a position still open where a segment stops has no known outcome."""
    out = []
    for k, mk in enumerate(mks):
        got = sim.run(mk, tf, entry, geometry, SPAN, rules, cost, caches[k] if caches else None)
        out += [t for t in got if t.reason != "EOD" or len(mks) == 1]
    return out


def mean_r(trades):
    return sum(t.r for t in trades) / len(trades) if trades else float("-inf")


def timeframe(mks, tf: str, frozen: tuple[str, str], hold_mk) -> dict:
    caches = [{} for _ in mks]
    runs, rows = {}, []
    for g in sim.GEOMETRIES:
        for e in sim.ENTRIES:
            tr = runs[(e, g)] = run(mks, tf, e, g, caches=caches)
            st = sim.stats(run(mks, tf, e, g, cost=STRESS), ci=False).get("exp_r")
            row = {"entry": e, "geometry": g, "all": sim.stats(tr, ci=False),
                   "dev": sim.stats(within(tr, DEV), ci=False),
                   "val": sim.stats(within(tr, VAL), ci=False), "stress2x_exp_r": st}
            row["eligible"] = bool(row["all"]["n"] >= 300 and row["dev"].get("exp_r", -1) > 0
                                   and row["val"].get("exp_r", -1) > 0 and (st or -1) > 0)
            rows.append(row)
    wf, pooled = [], []
    for name, a, b in HALVES:
        a, b = sim.ts(a), sim.ts(b)
        past = {}
        for k, t in runs.items():
            seen = [x for x in within(t, (SPAN[0], a)) if x.exit_utc < a]
            if len(seen) >= 100:
                past[k] = mean_r(seen)
        best = max(past, key=past.get)
        got = within(runs[best], (a, b))
        pooled += got
        wf.append({"half": name, "selected": best, "oos": sim.stats(got, ci=False),
                   "baseline": sim.stats(within(runs[BASELINE], (a, b)), ci=False)})
    ranked = sorted((r for r in rows if r["eligible"]), key=lambda r: -r["all"]["exp_r"])
    info = sorted((r for r in rows if r["all"]["n"] >= 300), key=lambda r: -r["all"]["exp_r"])
    would = (ranked or info)[0]
    h = [t for t in sim.run(hold_mk, tf, *frozen, holdout.HOLDOUT, RULES)]
    ps = sim.stats(pooled + h)
    q = holdout.breakdown(pooled + h)["quarter"]
    frac = sum(v["exp_r"] > 0 for v in q.values()) / len(q)
    return {"eligible": len(ranked), "rows": rows, "walk_forward": wf,
            "walk_forward_pooled": sim.stats(pooled), "baseline": sim.stats(runs[BASELINE]),
            "preset_distances": sim.stats(runs[("NONE", "FIX_TF")]),
            "frozen_selection": frozen, "frozen_selected_stats": sim.stats(runs[frozen]),
            "frozen_selection_eligible_on_clean_data": any(
                (r["entry"], r["geometry"]) == frozen for r in ranked),
            "rule_would_select": [would["entry"], would["geometry"]],
            "rule_would_select_eligible": bool(ranked),
            "holdout_repeat": sim.stats(h), "pooled_oos": ps,
            "pooled_positive_quarter_fraction": frac,
            "ablations": {n: sim.stats(run(mks, tf, *frozen, rules=r), ci=False)
                          for n, r in ablations().items()},
            "cost_sensitivity": {n: sim.stats(run(mks, tf, *frozen, cost=c), ci=False)
                                 for n, c in sim.STRESS.items()}}


def main() -> None:
    frozen = json.loads((RESULTS / "frozen_selection.json").read_text())
    if hashlib.sha256(Path(sim.__file__).read_bytes()).hexdigest() != frozen["sim_sha256"]:
        raise SystemExit("the frozen Adaptive simulator changed")
    sel = {k: (v["entry"], v["geometry"]) for k, v in frozen["selection"].items()}
    hold_mk = sim.Market(data.load((2025, 2026)))
    sets = {"original_repeat": [data.load((2022, 2023, 2024, 2025))],
            "quarantined": quality.load("quarantined-v2"),
            "recovered_sensitivity": quality.load("recovered-sensitivity-v2")}
    out: dict = {"kind": "DATA_CORRECTION, not selection",
                 "verdict_lineage": "NO_STRATEGY_PASSED (24 Nov 2026) is unchanged"}
    for name, parts in sets.items():
        mks = [sim.Market(p) for p in parts]
        out[name] = {tf: timeframe(mks, tf, sel[tf], hold_mk) for tf in sim.SECONDS}
        print(name, flush=True)
    exp = json.loads((RESULTS / "experiment.json").read_text())
    hold = json.loads((RESULTS / "holdout.json").read_text())["timeframes"]
    out["original_reproduced"] = {tf: [
        json.loads(json.dumps(out["original_repeat"][tf]["rows"], default=float)) ==
        exp[tf]["rows"], out["original_repeat"][tf]["holdout_repeat"]["exp_r"] ==
        hold[tf]["holdout_candidate"]["exp_r"]] for tf in sim.SECONDS}
    text = json.dumps(out, indent=1, default=float)
    if "--verify" in sys.argv:
        same = text == OUT.read_text()
        print("reproduced" if same else "MISMATCH")
        raise SystemExit(0 if same else 1)
    OUT.write_text(text)


if __name__ == "__main__":
    main()
