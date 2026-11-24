"""Score the frozen selection on 2026 exactly once, plus portfolio and breakdowns.

The result file is the lock: an existing `holdout.json` is never recomputed silently.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from research.adaptive_mvp import sim
from research.adaptive_mvp.data import load
from research.adaptive_mvp.experiment import BASELINE, HALVES, RESULTS, RULES, SPAN, within

HOLDOUT = (sim.ts("2026-01-01"), sim.ts("2026-11-21"))
ACCEPT = sim.PREREG["acceptance"]


def breakdown(trades) -> dict:
    def by(fn):
        groups: dict[str, list] = {}
        for t in trades:
            groups.setdefault(fn(t), []).append(t)
        return {k: {x: s[x] for x in ("n", "win_rate", "exp_r", "pf")}
                for k, v in sorted(groups.items()) for s in [sim.stats(v, ci=False)]}

    def quarter(t):
        d = datetime.fromtimestamp(t.entry_utc, UTC)
        return f"{d.year}Q{(d.month - 1) // 3 + 1}"
    return {"direction": by(lambda t: "BUY" if t.direction > 0 else "SELL"),
            "regime": by(lambda t: "VOL_HIGH" if t.vol_high else "VOL_LOW"),
            "quarter": by(quarter)}


def portfolio(mk, configs: dict, span, start=10_000.0, risk_pct=0.5) -> dict:
    """Account-wide gates on both timeframes; sized on the day-open equity."""
    events = sorted((c for tf, (e, g) in configs.items()
                     for c in sim.candidates(mk, tf, e, g, span)),
                    key=lambda c: (c[0], c[1] != "M15"))
    equity = start
    open_: list[tuple] = []   # (exit_utc, pnl, direction, reason, day, risk_usd, trade)
    curve, done, blocked = [(span[0], start)], [], {}
    day, anchor, count, realized, stops, last_tp = -1, start, 0, 0.0, 0, -10**12

    def settle(now):
        nonlocal equity, realized, stops, last_tp
        for p in sorted([p for p in open_ if p[0] <= now], key=lambda p: p[0]):
            open_.remove(p)
            equity += p[1]
            curve.append((p[0], equity))
            done.append(p)
            if p[4] == day:
                realized += p[1]
                stops += p[3] == "SL"
                if p[3] == "TP":
                    last_tp = p[0]

    def block(name):
        blocked[name] = blocked.get(name, 0) + 1

    for t, tf, d, stop_d, tgt_d, _vh in events:
        settle(t)
        if sim.weekend(t):
            continue
        if sim.jakarta_day(t) != day:
            day, anchor, count, realized, stops, last_tp = (
                sim.jakarta_day(t), equity, 0, 0.0, 0, -10**12)
        if len(open_) >= 2:
            block("CONCURRENCY")
            continue
        if any(p[2] == -d for p in open_):
            block("OPPOSING")
            continue
        if count >= 3:
            block("TRADES_PER_DAY")
            continue
        if t - last_tp < RULES.cooldown:
            block("COOLDOWN")
            continue
        if stops > RULES.reentry:
            block("REENTRY")
            continue
        if realized <= -0.02 * anchor or realized >= 0.03 * anchor:
            block("DAILY_LIMIT")
            continue
        budget = anchor * risk_pct / 100
        lot = np.floor(budget / (stop_d + sim.COMMISSION) / 100 / 0.01 + 1e-9) / 100
        if lot < 0.01:
            block("MIN_LOT")
            continue
        risk = stop_d * lot * 100
        if sum(p[5] for p in open_) + max(0.0, -realized) + risk > 0.02 * anchor:
            block("RISK_BUDGET")
            continue
        i = bisect.bisect_left(mk.utc, t)
        if i >= len(mk.m1) or mk.utc[i] - t > 120 or (
                mk.m1["spread"][i] * sim.POINT > sim.MAX_SPREAD):
            block("QUOTE")
            continue
        _, r_d, xt, reason, net, *_ = sim.resolve(mk, i, d, stop_d, tgt_d, RULES, sim.BASE)
        open_.append((xt, net * lot * 100, d, reason, day, risk, tf))
        count += 1
    settle(10**15)
    eq = np.array([e for _, e in curve])
    peak = np.maximum.accumulate(eq)
    pnl = np.array([p[1] for p in done])
    return {"trades": len(done), "win_rate": float((pnl > 0).mean()) if len(pnl) else None,
            "pf": float(pnl[pnl > 0].sum() / -pnl[pnl <= 0].sum()) if (pnl <= 0).any() else None,
            "net_usd": float(equity - start), "return_pct": float((equity / start - 1) * 100),
            "max_dd_pct": float(((peak - eq) / peak).max() * 100),
            "expectancy_usd": float(pnl.mean()) if len(pnl) else None,
            "by_timeframe": {tf: sum(p[6] == tf for p in done) for tf in configs},
            "blocked": blocked}


def main() -> None:
    target = RESULTS / "holdout.json"
    if target.exists() and "--verify" not in sys.argv:
        raise SystemExit("holdout already opened; use --verify to reproduce it")
    frozen = json.loads((RESULTS / "frozen_selection.json").read_text())
    prereg = (Path(__file__).parent / "preregistration.json").read_bytes()
    if (hashlib.sha256(prereg).hexdigest() != frozen["prereg_sha256"]
            or hashlib.sha256(Path(sim.__file__).read_bytes()).hexdigest() != frozen["sim_sha256"]):
        raise SystemExit("pre-registration or simulator changed after freezing; run is void")
    exp = json.loads((RESULTS / "experiment.json").read_text())
    past = sim.Market(load((2022, 2023, 2024, 2025)))
    mk = sim.Market(load((2025, 2026)))
    sel = {tf: (s["entry"], s["geometry"]) for tf, s in frozen["selection"].items()}
    out: dict = {"frozen": frozen, "timeframes": {}}
    for tf in sim.SECONDS:
        base = sim.run(mk, tf, *BASELINE, HOLDOUT, RULES)
        cand = sim.run(mk, tf, *sel[tf], HOLDOUT, RULES)
        stress = {n: sim.stats(sim.run(mk, tf, *sel[tf], HOLDOUT, RULES, c), ci=False)
                  for n, c in sim.STRESS.items()}
        pooled = []
        for step, (_, a, b) in zip(exp[tf]["walk_forward"], HALVES, strict=True):
            pooled += within(sim.run(past, tf, *step["selected"], SPAN, RULES),
                             (sim.ts(a), sim.ts(b)))
        pooled += cand
        ps, bs, cs = sim.stats(pooled), sim.stats(base), sim.stats(cand)
        q = breakdown(pooled)["quarter"]
        frac = sum(v["exp_r"] > 0 for v in q.values()) / len(q)
        checks = {
            "selected_was_eligible_candidate": frozen["selection"][tf]["candidate"],
            "holdout_trades": cs["n"] >= ACCEPT["holdout_trades_min"],
            "pooled_oos_trades": ps["n"] >= ACCEPT["pooled_oos_trades_min"],
            "holdout_expectancy": cs["exp_r"] > 0 and cs["exp_r"] > bs["exp_r"],
            "holdout_win_rate": cs["win_rate"] > bs["win_rate"],
            "holdout_profit_factor": cs["pf"] >= ACCEPT["holdout_profit_factor_min"],
            "holdout_max_drawdown": cs["max_dd_r"] <= ACCEPT["holdout_max_drawdown_r_max"],
            "pooled_ci_low": ps["exp_r_ci95"][0] > 0,
            "stress_2x": stress["SLIP_SPREAD_2X"]["exp_r"] > 0,
            "positive_quarters": frac >= ACCEPT["pooled_positive_quarters_min_fraction"],
        }
        out["timeframes"][tf] = {
            "selected": sel[tf], "holdout_baseline": bs, "holdout_candidate": cs,
            "pooled_oos": ps, "pooled_positive_quarter_fraction": frac,
            "holdout_breakdown": breakdown(cand), "baseline_breakdown": breakdown(base),
            "pooled_breakdown": breakdown(pooled),
            "holdout_cost_sensitivity": stress, "checks": checks, "pass": all(checks.values())}
    both = {tf: BASELINE for tf in sim.SECONDS}
    out["portfolio"] = {
        "baseline_2022_2025": portfolio(past, both, SPAN),
        "selected_2022_2025": portfolio(past, sel, SPAN),
        "baseline_2026": portfolio(mk, both, HOLDOUT),
        "selected_2026": portfolio(mk, sel, HOLDOUT),
        "selected_H1_only_2026": portfolio(mk, {"H1": sel["H1"]}, HOLDOUT),
    }
    text = json.dumps(out, indent=1, default=float)
    if target.exists():
        same = json.loads(text) == json.loads(target.read_text())
        print("reproduced" if same else "MISMATCH")
        raise SystemExit(0 if same else 1)
    target.write_text(text)
    for tf, d in out["timeframes"].items():
        print(tf, "PASS" if d["pass"] else "FAIL", d["selected"], d["checks"])
        for k in ("holdout_baseline", "holdout_candidate", "pooled_oos"):
            print("  ", k, d[k])
        print("  ", d["holdout_breakdown"], d["pooled_positive_quarter_fraction"])
    print(json.dumps(out["portfolio"], indent=1))


if __name__ == "__main__":
    main()
