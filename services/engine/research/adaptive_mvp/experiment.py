"""Run the pre-registered matrix on 2022-2025 and freeze one selection per timeframe."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

from research.adaptive_mvp import sim
from research.adaptive_mvp.data import load

RESULTS = Path(__file__).parent / "results"
SPAN = (sim.ts("2022-05-04"), sim.ts("2026-01-01"))
DEV = (SPAN[0], sim.ts("2025-01-01"))
VAL = (DEV[1], SPAN[1])
HALVES = [("2023H2", "2023-07-01", "2024-01-01"), ("2024H1", "2024-01-01", "2024-07-01"),
          ("2024H2", "2024-07-01", "2025-01-01"), ("2025H1", "2025-01-01", "2025-07-01"),
          ("2025H2", "2025-07-01", "2026-01-01")]
RULES = sim.Rules()
BASELINE = ("NONE", "FIX_BASE")


def within(trades, span):
    return [t for t in trades if span[0] <= t.entry_utc < span[1]]


def ablations() -> dict:
    return {
        "REENTRY_OFF": replace(RULES, reentry=0), "REENTRY_LIMITED_1": RULES,
        "REENTRY_RISK_LIMITED": replace(RULES, risk_limited=True),
        "TIME_4H": replace(RULES, hold_hours=4), "TIME_8H": replace(RULES, hold_hours=8),
        "TIME_24H": replace(RULES, hold_hours=24),
        "BREAKEVEN_1R": replace(RULES, breakeven=True), "TRAIL_1X": replace(RULES, trail=True),
    }


def experiment() -> dict:
    mk = sim.Market(load((2022, 2023, 2024, 2025)))
    out: dict = {"prereg_sha256": hashlib.sha256(
        (Path(__file__).parent / "preregistration.json").read_bytes()).hexdigest()}
    for tf in sim.SECONDS:
        runs, rows = {}, []
        cache: dict = {}
        for geometry in sim.GEOMETRIES:
            for entry in sim.ENTRIES:
                tr = runs[(entry, geometry)] = sim.run(
                    mk, tf, entry, geometry, SPAN, RULES, sim.BASE, cache)
                st = sim.run(mk, tf, entry, geometry, SPAN, RULES, sim.STRESS["SLIP_SPREAD_2X"])
                row = {"entry": entry, "geometry": geometry, "all": sim.stats(tr, ci=False),
                       "dev": sim.stats(within(tr, DEV), ci=False),
                       "val": sim.stats(within(tr, VAL), ci=False),
                       "stress2x_exp_r": sim.stats(st, ci=False).get("exp_r")}
                row["eligible"] = bool(
                    row["all"]["n"] >= 300 and row["dev"].get("exp_r", -1) > 0
                    and row["val"].get("exp_r", -1) > 0 and (row["stress2x_exp_r"] or -1) > 0)
                rows.append(row)
        wf, pooled = [], []
        for name, a, b in HALVES:
            past = {}
            for k, t in runs.items():
                seen = [x for x in within(t, (SPAN[0], sim.ts(a))) if x.exit_utc < sim.ts(a)]
                if len(seen) >= 100:
                    past[k] = sum(x.r for x in seen) / len(seen)
            best = max(past, key=past.get)
            got = within(runs[best], (sim.ts(a), sim.ts(b)))
            base = within(runs[BASELINE], (sim.ts(a), sim.ts(b)))
            pooled += got
            wf.append({"half": name, "selected": best, "window_exp_r": past[best],
                       "oos": sim.stats(got, ci=False), "baseline": sim.stats(base, ci=False)})
        ranked = sorted((r for r in rows if r["eligible"]), key=lambda r: -r["all"]["exp_r"])
        info = sorted((r for r in rows if r["all"]["n"] >= 300), key=lambda r: -r["all"]["exp_r"])
        chosen = (ranked or info)[0]
        key = (chosen["entry"], chosen["geometry"])
        out[tf] = {
            "configs": len(rows), "eligible": len(ranked), "rows": rows,
            "walk_forward": wf, "walk_forward_pooled": sim.stats(pooled),
            "baseline": sim.stats(runs[BASELINE]), "selected": key,
            "selected_is_candidate": bool(ranked), "selected_stats": sim.stats(runs[key]),
            "ablations": {n: sim.stats(sim.run(mk, tf, *key, SPAN, r)) for n, r in
                          ablations().items()},
            "cost_sensitivity": {n: sim.stats(sim.run(mk, tf, *key, SPAN, RULES, c), ci=False)
                                 for n, c in sim.STRESS.items()},
        }
    return out


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    out = experiment()
    text = json.dumps(out, indent=1, default=float, allow_nan=True)
    (RESULTS / "experiment.json").write_text(text)
    frozen = {"prereg_sha256": out["prereg_sha256"],
              "experiment_sha256": hashlib.sha256(text.encode()).hexdigest(),
              "sim_sha256": hashlib.sha256(Path(sim.__file__).read_bytes()).hexdigest(),
              "selection": {tf: {"entry": out[tf]["selected"][0],
                                 "geometry": out[tf]["selected"][1],
                                 "candidate": out[tf]["selected_is_candidate"]}
                            for tf in sim.SECONDS}}
    (RESULTS / "frozen_selection.json").write_text(json.dumps(frozen, indent=1))
    for tf in sim.SECONDS:
        d = out[tf]
        print(tf, "eligible", d["eligible"], "of", d["configs"], "selected", d["selected"])
        for label in ("baseline", "selected_stats", "walk_forward_pooled"):
            print(" ", label, {k: v for k, v in d[label].items() if k not in ("exits",)})
        for w in d["walk_forward"]:
            print("  WF", w["half"], w["selected"], round(w["window_exp_r"], 3),
                  w["oos"].get("n"), round(w["oos"].get("exp_r", 0), 3),
                  "base", round(w["baseline"].get("exp_r", 0), 3))
        for r in sorted(d["rows"], key=lambda r: -r["all"].get("exp_r", -9))[:12]:
            print("   ", r["entry"], r["geometry"], r["all"]["n"], round(r["all"]["win_rate"], 3),
                  round(r["all"]["exp_r"], 4), "dev", round(r["dev"]["exp_r"], 3), "val",
                  round(r["val"]["exp_r"], 3), "2x", round(r["stress2x_exp_r"], 3), r["eligible"])
        for k, v in d["ablations"].items():
            print("   abl", k, v["n"], round(v["exp_r"], 4), round(v["win_rate"], 3),
                  round(v["pf"], 2))
        for k, v in d["cost_sensitivity"].items():
            print("   cost", k, round(v["exp_r"], 4))


if __name__ == "__main__":
    main()
