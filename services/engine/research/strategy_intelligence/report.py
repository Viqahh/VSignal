"""Write docs/STRATEGY_INTELLIGENCE_REPORT.md from the result files. No new experiment."""
# ruff: noqa: E501

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from research.adaptive_mvp import data
from research.strategy_intelligence.experiment import YEARS

HERE = Path(__file__).parent
TARGET = HERE.parents[3] / "docs/STRATEGY_INTELLIGENCE_REPORT.md"


def num(x, f="+.3f"):
    return "-" if x is None or x != x else format(x, f)


def pct(x):
    return "-" if x is None else f"{100 * x:.1f}%"


def coverage() -> dict:
    out = {}
    for y in YEARS:
        b = data.load((y,))
        utc = data.to_utc(b["t"])
        gap = np.diff(utc) / 60
        wd = np.array([datetime.fromtimestamp(int(x), UTC).weekday() for x in utc[:-1]])
        odd = (gap > 180) & ~((wd == 4) & (gap > 2400)) & (gap < 4000)
        week = (gap > 5) & (gap <= 180) & (gap != 61) & ~((gap >= 55) & (gap <= 75))
        out[str(y)] = {
            "first_utc": datetime.fromtimestamp(int(utc[0]), UTC).isoformat(),
            "last_utc": datetime.fromtimestamp(int(utc[-1]), UTC).isoformat(),
            "m1_bars": len(b), "trading_days": int(len(np.unique(b["t"] // 86400))),
            "median_bars_per_day": float(np.median(np.unique(b["t"] // 86400,
                                                             return_counts=True)[1])),
            "gaps_5_to_180min_excluding_daily_break": int(week.sum()),
            "gaps_over_180min_not_weekend": int(odd.sum())}
    return out


def family_section(name, f) -> list[str]:
    s, o = f["selected_2022_2025"], f["pooled_oos"]
    out = [f"## Family {name}: {'PASS' if f['pass'] else 'REJECTED'}", "",
           f"Eligible: {f['eligible']} of {f['configurations']}. Described configuration: "
           f"`{f['selected']}` ({'eligible' if f['selected_was_eligible'] else 'information only, not eligible'}). "
           f"Family-wise p = {f['family_wise_p']:.2f}.", "",
           "| Set | Trades | Win rate | R/trade (95% CI) | PF | Avg win/loss R | Max DD R | Exposure |",
           "|---|---|---|---|---|---|---|---|"]
    for label, x in (("Described, all years (in-sample)", s), ("Walk-forward OOS (pooled)", o)):
        if not x["n"]:
            out.append(f"| {label} | 0 (nothing qualified on past data) | - | - | - | - | - | - |")
            continue
        ci = x["exp_r_ci95"]
        out.append(f"| {label} | {x['n']} | {pct(x['win_rate'])} | {num(x['exp_r'])} "
                   f"({num(ci[0])}..{num(ci[1])}) | {x['pf']:.2f} | {num(x['avg_win_r'], '+.2f')} / "
                   f"{num(x['avg_loss_r'], '+.2f')} | {x['max_dd_r']:.1f} | {pct(x['exposure'])} |")
    b, d = f["baseline_same_halves"], f["drift_control_same_halves"]
    out += ["", f"Same out-of-sample halves: baseline {num(b['exp_r'])} R (n {b['n']}, win rate "
            f"{pct(b['win_rate'])}); drift control (same entries, always BUY) "
            f"{num(d.get('exp_r'))} R (n {d['n']}).", "",
            "| Gate | Result |", "|---|---|",
            *(f"| {k} | {'pass' if v else '**FAIL**'} |" for k, v in f["checks"].items()), "",
            "| Walk-forward half | Eligible on past | Selected | n | OOS R |", "|---|---|---|---|---|"]
    for w in f["walk_forward"]:
        out.append(f"| {w['half']} | {w['eligible_on_past']} | {w['selected'] or 'none: no trade'} | "
                   f"{w['n']} | {num(w['exp_r'])} |")
    out += ["", "Cost cases (described configuration, R/trade): " + ", ".join(
        f"{k} {num(v)}" for k, v in f["cost_sensitivity"].items()) + ".", "",
        "| Breakdown | n | Win rate | R/trade | PF |", "|---|---|---|---|---|"]
    for g, rows in f["breakdown_selected"].items():
        for k, x in rows.items():
            out.append(f"| {g}: {k} | {x['n']} | {pct(x['win_rate'])} | {num(x['exp_r'])} | {x['pf']:.2f} |")
    c = f["compatibility"]
    out += ["", "| Constraint set | n | R/trade | PF | Max DD R |", "|---|---|---|---|---|"]
    for k in ("unrestricted", "owner_constrained", "owner_constrained_24h_exit_only"):
        x = c[k]
        out.append(f"| {k} | {x['n']} | {num(x['exp_r'])} | {x['pf']:.2f} | {x['max_dd_r']:.1f} |")
    u = c["usd_at_stop_per_0.01_lot"]
    m = c["share_below_min_lot"]
    out += ["", f"Loss at stop for 0.01 lot: median {u['median']:.0f}, p95 {u['p95']:.0f} USD. Entries "
            f"too large for the minimum lot at 0.5% risk: {pct(m['1000_usd_0.5pct'])} on 1,000 USD, "
            f"{pct(m['5000_usd_0.5pct'])} on 5,000, {pct(m['10000_usd_0.5pct'])} on 10,000. "
            f"AUTO_COMPOUND (equity / 100,000) would risk a median "
            f"{u['median'] / 10:.1f}% of equity per stop.", "",
            f"### Family {name}: every configuration", "",
            "| Configuration | Signals | n | Win rate | R all | R dev | R val | R 2x cost | PF | Max DD R |"
            " Eligible |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(f["rows"], key=lambda r: -r["all"].get("exp_r", -9)):
        a = r["all"]
        out.append(f"| {r['config']} | {r['signals']} | {a['n']} | {pct(a.get('win_rate'))} | "
                   f"{num(a.get('exp_r'))} | {num(r['dev'].get('exp_r'))} | {num(r['val'].get('exp_r'))} | "
                   f"{num(r['stress2x_exp_r'])} | {num(a.get('pf'), '.2f')} | "
                   f"{num(a.get('max_dd_r'), '.1f')} | {'yes' if r['eligible'] else 'no'} |")
    return [*out, ""]


def main() -> None:
    d = json.loads((HERE / "results/experiment.json").read_text())
    t = json.loads((HERE / "results/execution_costs.json").read_text())
    cov = coverage()
    (HERE / "results/coverage.json").write_text(json.dumps(cov, indent=1) + "\n")
    out = ["# Strategy Intelligence MVP — report", "",
           "Generated by `python -m research.strategy_intelligence.report`; frozen in `preregistration.json` "
           "and `frozen.json` (v1 committed as `ce6e449` before any outcome; data amendment v1.1 as `e89d2f3` before its run). R = net P/L after every cost / "
           "stop distance.", "", (HERE / "summary.md").read_text(), "",
           "## Gold M1 coverage (Monex-Demo XAUUSD.m)", "",
           "| Year | First (UTC) | Last (UTC) | Bars | Days | Median bars/day | Gaps 5-180 min* | Gaps > 180 min** |",
           "|---|---|---|---|---|---|---|---|"]
    for y, c in cov.items():
        out.append(f"| {y} | {c['first_utc'][:16]} | {c['last_utc'][:16]} | {c['m1_bars']} | "
                   f"{c['trading_days']} | {c['median_bars_per_day']:.0f} | "
                   f"{c['gaps_5_to_180min_excluding_daily_break']} | {c['gaps_over_180min_not_weekend']} |")
    out += ["", "\\* excluding the daily break of about an hour. \\** outside weekends (holidays, early closes, "
            "broker outages). No missing bar is filled.", "", "## Execution measurements", "",
            "### Measured: broker ticks", "",
            f"{t['tick_count']:,} ticks on {sum(len(f['utc_days']) for f in t['files'].values())} UTC dates "
            "(Aug, Oct, Nov 2026); a small, non-random sample.", "",
            "| UTC hour | Ticks: median / p95 spread | M1 2022-25: median / p95 |", "|---|---|---|"]
    for h in range(24):
        a, b = t["spread_by_utc_hour"].get(str(h)), d["spread_history"]["by_utc_hour"].get(str(h))
        out.append(f"| {h:02d} | {num(a and a['p50'], '.2f')} / {num(a and a['p95'], '.2f')} | "
                   f"{num(b and b['median'], '.2f')} / {num(b and b['p95'], '.2f')} |")
    out += ["", "Absolute bid move after the first quote of a bar (ticks, USD, median / p95):", "",
            "| Frame | Bars | 1 s | 3 s | 6 s | 11 s | 60 s | Spread at close p50 / p95 |",
            "|---|---|---|---|---|---|---|---|"]
    for tf, x in t["at_bar_close"].items():
        out.append(f"| {tf} | {x['boundaries']} | " + " | ".join(
            f"{x[f'move_{s}s']['p50']:.2f} / {x[f'move_{s}s']['p95']:.2f}" for s in (1, 3, 6, 11, 60))
            + f" | {x['spread']['p50']:.2f} / {x['spread']['p95']:.2f} |")
    v = t["bar_spread_vs_ticks"]
    out += ["", f"Stored M1 spread against ticks ({v['minutes']:,} minutes): first tick minus stored, median "
            f"{v['first_tick_minus_bar']['p50']:.2f}, p95 {v['first_tick_minus_bar']['p95']:.2f} USD. The stored "
            "value behaves like the minute's lowest, so M1 simulations understate spread slightly.", "",
            "### Modelled: entry methods (family X, 24 configurations)", "",
            "Vehicle: the canonical signal with ATR2_2R, already rejected. Measures execution only.", ""]
    for tf, e in d["execution"].items():
        out += [f"**{tf}.** Signed price move after the decision, in the trade's direction (USD, mean): " + ", ".join(
            f"{k} {num(x['mean_usd'])}" for k, x in e["signed_move_after_decision"].items()) + ".", "",
            "| Method | n | Win rate | R/trade (95% CI) | PF | Fill rate | R per decision: limit / market | Market R of missed / filled |",
            "|---|---|---|---|---|---|---|---|"]
        for k, x in e["methods"].items():
            p = x.get("paired")
            out.append(f"| {k} | {x['n']} | {pct(x['win_rate'])} | {num(x['exp_r'])} ({num(x['exp_r_ci95'][0])}.."
                       f"{num(x['exp_r_ci95'][1])}) | {x['pf']:.2f} | " + (
                f"{pct(p['fill_rate'])} | {num(p['limit_r_per_decision'])} / {num(p['market_r_per_decision'])} | "
                f"{num(p['market_r_of_missed'])} / {num(p['market_r_of_filled'])} |" if p else "- | - | - |"))
        out.append("")
    v1 = json.loads((HERE / "results/experiment_v1_defective_data.json").read_text())["families"]
    out += ["## v1 (with the defective rows) against v1.1 (decides)", "",
            "| Family | Eligible v1 / v1.1 | Positive cells v1 / v1.1 | Best cell with >= 100 trades, R: v1 / v1.1 |",
            "|---|---|---|---|"]
    for name, f in d["families"].items():
        def best(x):
            return max(r["all"]["exp_r"] for r in x["rows"] if r["all"]["n"] >= 100)

        def up(x):
            return sum(r["all"].get("exp_r", 0) > 0 for r in x["rows"])
        o = v1[name]
        out.append(f"| {name} | {o['eligible']} / {f['eligible']} | {up(o)} / {up(f)} | "
                   f"{num(best(o))} / {num(best(f))} |")
    out.append("")
    for name, f in d["families"].items():
        out += family_section(name, f)
    TARGET.write_text("\n".join(out).rstrip() + "\n")


if __name__ == "__main__":
    main()
