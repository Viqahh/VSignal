"""`--freeze` pins the pre-registration; a plain run scores it once on 2022-2025 and stops.

2026 bars are never loaded here. Every configuration is recorded, good or bad.
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from research.adaptive_mvp import data, sim
from research.strategy_intelligence import engine, signals

HERE = Path(__file__).parent
PREREG = json.loads((HERE / "preregistration.json").read_text())
FROZEN, RESULT = HERE / "frozen.json", HERE / "results/experiment.json"
YEARS = (2022, 2023, 2024, 2025)
SPAN = (sim.ts("2022-05-04"), sim.ts("2026-01-01"))
HALVES = [("2023H2", "2023-07-01", "2024-01-01"), ("2024H1", "2024-01-01", "2024-07-01"),
          ("2024H2", "2024-07-01", "2025-01-01"), ("2025H1", "2025-01-01", "2025-07-01"),
          ("2025H2", "2025-07-01", "2026-01-01")]
VALIDATION = {"A": 2025, "B": 2024, "C": 2025, "D": 2025}
END = {"B": sim.ts("2025-01-01")}           # FX coverage
EMBARGO = 86400
RULES, STRESS = sim.Rules(), sim.STRESS["SLIP_SPREAD_2X"]
GATES = PREREG["acceptance"]


def digests() -> dict:
    files = [HERE / "preregistration.json", HERE / "signals.py", HERE / "engine.py",
             Path(__file__), Path(sim.__file__), Path(data.__file__)]
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files} | {
        f"m1-{y}": json.loads((data.OUT / "manifest.json").read_text())["files"][str(y)][
            "decoded_sha256"] for y in YEARS} | {f"fx-{k}": v for k, v in signals.FX_SHA.items()}


def within(trades, a, b):
    return [t for t in trades if a <= t.entry_utc < b]


def mean_r(trades):
    return sum(t.r for t in trades) / len(trades) if trades else float("-inf")


def quarters(trades):
    g: dict[str, list] = {}
    for t in trades:
        d = datetime.fromtimestamp(t.entry_utc, UTC)
        g.setdefault(f"{d.year}Q{(d.month - 1) // 3 + 1}", []).append(t.r)
    return {k: {"n": len(v), "exp_r": float(np.mean(v))} for k, v in sorted(g.items())}


def extended(trades, span) -> dict:
    out = sim.stats(trades)
    if not trades:
        return out
    r = np.array([t.r for t in trades])
    return out | {"avg_win_r": float(r[r > 0].mean()) if (r > 0).any() else None,
                  "avg_loss_r": float(r[r <= 0].mean()) if (r <= 0).any() else None,
                  "exposure": engine.exposure(trades, span)}


def breakdown(mk, trades) -> dict:
    h1 = mk.frames["H1"]
    state = signals.trend_state(h1)

    def session(t):
        h = t.entry_utc % 86400 / 3600
        return ("LONDON_07_13" if 7 <= h < 13 else "NY_13_20" if 13 <= h < 20
                else "ROLLOVER_20_23" if 20 <= h < 23 else "ASIA_23_07")

    def regime(t):
        k = int(np.searchsorted(h1.close_utc, t.signal, side="right")) - 1
        return {1: "TREND", -1: "RANGE"}.get(int(state[k]), "UNKNOWN") if k >= 0 else "UNKNOWN"
    by = {"session": session, "trend_regime": regime,
          "vol_regime": lambda t: "VOL_HIGH" if t.vol_high else "VOL_LOW",
          "direction": lambda t: "BUY" if t.direction > 0 else "SELL",
          "year": lambda t: str(datetime.fromtimestamp(t.entry_utc, UTC).year)}
    out = {}
    for name, fn in by.items():
        g: dict[str, list] = {}
        for t in trades:
            g.setdefault(fn(t), []).append(t)
        out[name] = {k: {x: s[x] for x in ("n", "win_rate", "exp_r", "pf")}
                     for k, v in sorted(g.items()) for s in [sim.stats(v, ci=False)]}
    return out


def walk_forward(runs, stressed, end):
    """Past-only selection with the full eligibility a past window allows; else no trade."""
    steps, pooled, pooled_stress, picks = [], [], [], []
    for name, a, b in HALVES:
        a, b = sim.ts(a), sim.ts(b)
        if b > end:
            continue
        score = {}
        for k, trades in runs.items():
            seen = [t for t in trades if t.exit_utc < a - EMBARGO]
            hard = [t for t in stressed[k] if t.exit_utc < a - EMBARGO]
            if len(seen) >= 100 and mean_r(seen) > 0 and mean_r(hard) > 0:
                score[k] = mean_r(seen)
        best = max(sorted(score), key=score.get) if score else None
        got = within(runs[best], a, b) if best else []
        pooled += got
        pooled_stress += within(stressed[best], a, b) if best else []
        picks.append((best, a, b))
        steps.append({"half": name, "selected": best, "eligible_on_past": len(score),
                      "n": len(got), "exp_r": mean_r(got) if got else None})
    return steps, pooled, pooled_stress, picks


def swap_restated(trades, long_rate=0.07, short_rate=0.01) -> float | None:
    """Expectancy if overnight financing were a rate on notional instead of 0.30 USD/oz."""
    if not trades:
        return None
    r = []
    for t in trades:
        nights = (t.exit_utc - sim.ROLLOVER) // 86400 - (t.entry_utc - sim.ROLLOVER) // 86400
        rate = long_rate if t.direction > 0 else short_rate
        r.append((t.net + nights * (sim.BASE.swap - rate * t.entry / 365)) / t.risk)
    return float(np.mean(r))


def portfolio(mk, tf, sigs, span, trades) -> dict:
    """The same signals under account-wide Demo constraints, and the lots they would get."""
    out = {"unrestricted": sim.stats(engine.replay(mk, tf, sigs, span, engine.UNRESTRICTED),
                                     ci=False),
           "owner_constrained": sim.stats(engine.replay(
               mk, tf, sigs, span, replace(RULES, max_day=2), engine.DEMO_LIKE, 0.30), ci=False),
           "owner_constrained_24h_exit_only": sim.stats(engine.replay(
               mk, tf, [s._replace(hold_hours=24) for s in sigs], span,
               replace(RULES, max_day=2), engine.DEMO_LIKE, 0.30), ci=False)}
    if trades:
        risk = np.array([t.risk for t in trades])     # USD at stop for 0.01 lot = 1 oz
        out["usd_at_stop_per_0.01_lot"] = {"median": float(np.median(risk)),
                                           "p95": float(np.quantile(risk, .95))}
        out["share_below_min_lot"] = {f"{eq}_usd_{pct}pct": float((risk > eq * pct / 100).mean())
                                      for eq in (1000, 5000, 10000) for pct in (.25, .5, 1)}
        out["manual_0.01_lot_breaches_daily_2pct"] = {
            str(eq): float((risk > eq * .02).mean()) for eq in (1000, 5000, 10000)}
    return out


def execution_family(mk) -> dict:
    """X: entry methods on one fixed vehicle. Measures execution; cannot promote anything."""
    out = {}
    for tf in ("M15", "H1"):
        sigs = engine.canonical_signals(mk, tf, "ATR2_2R")
        methods = {"MARKET": {}, "SPREAD_LE_0.20": {"max_spread": .20},
                   "SPREAD_LE_0.30": {"max_spread": .30}}
        for m in (1, 3, 5, 15):
            methods[f"DELAY_{m}M"] = {"cost": replace(sim.BASE, delay_minutes=m)}
        for cap in (.05, .10):
            methods[f"DEVIATION_LE_{cap}"] = {"fill": engine.deviation_fill(mk, cap)}
        for off in (.05, .125, .25):
            methods[f"LIMIT_{off}_15M"] = {"fill": engine.limit_fill(mk, off, 15)}
        market = {t.signal: t for t in engine.replay(mk, tf, sigs, SPAN, engine.UNRESTRICTED)}
        rows = {}
        for name, kw in methods.items():
            tr = engine.replay(mk, tf, sigs, SPAN, RULES, **kw)
            rows[name] = sim.stats(tr)
            if name.startswith("LIMIT"):
                # Same decisions, one at a time, so a miss is compared with its own market entry.
                solo = {"filled": [], "missed": []}
                fn = kw["fill"]
                for t, mt in market.items():
                    i = int(np.searchsorted(mk.utc, t))
                    s = next_signal(sigs, t)
                    got = fn(i, s, replace(RULES, hold_hours=s.hold_hours), sim.BASE)
                    solo["filled" if got else "missed"].append(
                        (got[0][4] / got[0][1] if got else 0.0, mt.r))
                n = len(market)
                rows[name]["paired"] = {
                    "decisions": n, "fill_rate": len(solo["filled"]) / n,
                    "limit_r_per_decision": sum(x for x, _ in solo["filled"]) / n,
                    "market_r_per_decision": sum(y for v in solo.values() for _, y in v) / n,
                    "market_r_of_missed": float(np.mean([y for _, y in solo["missed"]]))
                    if solo["missed"] else None,
                    "market_r_of_filled": float(np.mean([y for _, y in solo["filled"]]))
                    if solo["filled"] else None}
        # Signed movement after the decision, in the trade's favor, before any cost.
        drift = {}
        closes = np.array([s.t for s in sigs if SPAN[0] <= s.t < SPAN[1]])
        d = np.array([s.direction for s in sigs if SPAN[0] <= s.t < SPAN[1]])
        i = np.searchsorted(mk.utc, closes)
        ok = (i > 0) & (i + 15 < len(mk.m1))
        ok[ok] &= mk.utc[i[ok]] - closes[ok] <= 120
        ref = mk.m1["c"][i[ok] - 1]
        for m in (0, 1, 3, 5, 15):
            x = (mk.m1["o"][i[ok] + m] - ref) * d[ok]
            drift[f"{m}m"] = {"mean_usd": float(x.mean()), "median_usd": float(np.median(x)),
                              "abs_p95_usd": float(np.quantile(np.abs(x), .95))}
        out[tf] = {"vehicle": f"{tf} canonical NONE, ATR2_2R (rejected; vehicle only)",
                   "methods": rows, "signed_move_after_decision": drift}
    return out


def next_signal(sigs, t):
    lo, hi = 0, len(sigs)
    while lo < hi:
        mid = (lo + hi) // 2
        lo, hi = (mid + 1, hi) if sigs[mid].t < t else (lo, mid)
    return sigs[lo]


def spread_history(mk) -> dict:
    hour = (mk.utc % 86400) // 3600
    s = mk.m1["spread"] * sim.POINT
    years = np.array(mk.m1["t"] // 1, "datetime64[s]").astype("datetime64[Y]").astype(int) + 1970
    return {"class": "MEASURED broker M1 stored spread (the minute's lowest, see ticks)",
            "by_utc_hour": {int(h): {"median": float(np.median(s[hour == h])),
                                     "p95": float(np.quantile(s[hour == h], .95))}
                            for h in range(24) if (hour == h).any()},
            "by_year": {int(y): float(np.median(s[years == y])) for y in np.unique(years)}}


def main() -> None:
    if "--freeze" in sys.argv:
        if FROZEN.exists():
            raise SystemExit("already frozen")
        FROZEN.write_text(json.dumps(digests(), indent=1) + "\n")
        return
    if json.loads(FROZEN.read_text()) != digests():
        raise SystemExit("pre-registration, code or data changed after freezing; run is void")
    if RESULT.exists() and "--verify" not in sys.argv:
        raise SystemExit("already scored; use --verify to reproduce it")
    mk = sim.Market(data.load(YEARS))
    out: dict = {"frozen": digests(), "spread_history": spread_history(mk), "families": {}}
    everything, plans = {}, {}
    for fam, build in signals.FAMILIES.items():
        span = (SPAN[0], END.get(fam, SPAN[1]))
        val = (sim.ts(f"{VALIDATION[fam]}-01-01"), sim.ts(f"{VALIDATION[fam] + 1}-01-01"))
        configs = build(mk)
        if sorted(configs) != sorted(PREREG["families"][fam]["configurations"]):
            raise SystemExit(f"{fam}: configurations differ from the pre-registration")
        runs, stressed, rows = {}, {}, []
        for key, (tf, sigs) in configs.items():
            tr = runs[key] = engine.replay(mk, tf, sigs, span)
            hard = stressed[key] = engine.replay(mk, tf, sigs, span, RULES, STRESS)
            dev = [t for t in tr if t.exit_utc < val[0] - EMBARGO]
            va = within(tr, *val)
            row = {"config": key, "timeframe": tf, "signals": len(sigs),
                   "all": sim.stats(tr, ci=False), "dev": sim.stats(dev, ci=False),
                   "val": sim.stats(va, ci=False),
                   "stress2x_exp_r": sim.stats(hard, ci=False).get("exp_r")}
            row["eligible"] = bool(len(tr) >= 300 and dev and mean_r(dev) > 0 and va
                                   and mean_r(va) > 0 and mean_r(hard) > 0)
            rows.append(row)
        steps, pooled, pooled_hard, picks = walk_forward(runs, stressed, span[1])
        everything.update(runs)
        info = sorted((r for r in rows if r["all"]["n"] >= 300),
                      key=lambda r: -r["all"]["exp_r"]) or sorted(
                          (r for r in rows if r["all"]["n"]), key=lambda r: -r["all"]["n"])
        ranked = [r for r in info if r["eligible"]]
        plans[fam] = (configs, runs, pooled, pooled_hard, picks, span, val,
                      (ranked or info)[0]["config"], bool(ranked))
        out["families"][fam] = {"configurations": len(rows), "eligible": len(ranked),
                                "rows": rows, "walk_forward": steps}
        print(fam, len(rows), "eligible", len(ranked), flush=True)
    p = engine.max_t_pvalues(everything, SPAN)
    base = {tf: engine.replay(mk, tf, engine.canonical_signals(mk, tf, "FIX_BASE"), SPAN)
            for tf in ("M15", "H1")}
    for fam, plan in plans.items():
        configs, runs, pooled, pooled_hard, picks, span, val, best, eligible = plan
        tf, sigs = configs[best]
        oos = [(a, b) for _, a, b in picks]
        baseline = [t for a, b in oos for t in within(base["M15" if tf == "M15" else "H1"], a, b)]
        # Drift control: the walk-forward picks' own decisions and geometry, always BUY.
        drift = []
        for pick, a, b in picks:
            if pick:
                ptf, psigs = configs[pick]
                drift += within(engine.replay(mk, ptf, [s._replace(direction=1) for s in psigs],
                                              span), a, b)
        ps, bs, ds = extended(pooled, span), sim.stats(baseline), sim.stats(drift)
        vs = sim.stats(within(runs[best], *val), ci=False)
        qs = quarters(pooled)
        frac = sum(v["exp_r"] > 0 for v in qs.values()) / len(qs) if qs else 0.0
        n = ps["n"]
        checks = {
            "selected_was_eligible_candidate": eligible,
            "validation_year_trades": vs["n"] >= GATES["validation_year_trades_min"],
            "pooled_oos_trades": n >= GATES["pooled_oos_trades_min"],
            "pooled_expectancy_positive_and_above_baseline":
                n > 0 and ps["exp_r"] > 0 and ps["exp_r"] > bs["exp_r"],
            "pooled_expectancy_above_drift_control":
                n > 0 and ds["n"] > 0 and ps["exp_r"] > ds["exp_r"],
            "pooled_win_rate_above_baseline": n > 0 and ps["win_rate"] > bs["win_rate"],
            "pooled_profit_factor": n > 0 and ps["pf"] >= GATES["pooled_profit_factor_min"],
            "pooled_max_drawdown": n > 0 and ps["max_dd_r"] <= GATES["pooled_max_drawdown_r_max"],
            "pooled_ci_low": n >= 10 and ps["exp_r_ci95"][0] > 0,
            "pooled_stress_2x": bool(pooled_hard) and mean_r(pooled_hard) > 0,
            "positive_quarters": frac >= GATES["pooled_positive_quarters_min_fraction"],
            "family_wise_p": p[best] <= GATES["family_wise_p_max"],
            "profit_factor_selected_validation_year":
                vs["n"] > 0 and vs["pf"] >= GATES["pooled_profit_factor_min"],
        }
        out["families"][fam] |= {
            "selected": best, "selected_was_eligible": eligible, "family_wise_p": p[best],
            "selected_2022_2025": extended(runs[best], span),
            "selected_validation_year": vs, "pooled_oos": ps, "pooled_quarters": qs,
            "pooled_stress2x_exp_r": mean_r(pooled_hard) if pooled_hard else None,
            "baseline_same_halves": bs, "drift_control_same_halves": ds,
            "breakdown_selected": breakdown(mk, runs[best]),
            "cost_sensitivity": {k: sim.stats(engine.replay(mk, tf, sigs, span, RULES, c),
                                              ci=False).get("exp_r")
                                 for k, c in {**sim.STRESS, "DEMO_LIKE": engine.DEMO_LIKE}.items()}
            | {"SWAP_RATE_7PCT_LONG_1PCT_SHORT": swap_restated(runs[best])},
            "compatibility": portfolio(mk, tf, sigs, span, runs[best]),
            "checks": checks, "pass": all(checks.values())}
    out["family_wise_p_all"] = {k: p[k] for k in sorted(p, key=p.get)}
    out["execution"] = execution_family(mk)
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
