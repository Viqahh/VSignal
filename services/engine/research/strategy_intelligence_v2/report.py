"""Write docs/STRATEGY_INTELLIGENCE_V2_REPORT.md from the result files. No new experiment."""
# ruff: noqa: E501

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
TARGET = HERE.parents[3] / "docs/STRATEGY_INTELLIGENCE_V2_REPORT.md"


def num(x, f="+.3f"):
    return "-" if x is None or x != x else format(x, f)


def fig(s):
    if not s.get("n"):
        return "0 trades"
    ci = s.get("exp_r_ci95")
    return (f"n {s['n']}, {100 * s['win_rate']:.1f}%, {num(s['exp_r'])} R"
            + (f" ({num(ci[0])}..{num(ci[1])})" if ci else "") + f", PF {s['pf']:.2f}, DD {s['max_dd_r']:.1f}")


def adaptive() -> list[str]:
    a = json.loads((HERE / "results/adaptive_correction.json").read_text())
    out = ["## Adaptive MVP: original versus corrected (2022-25)", "",
           "Same frozen simulator, 240 configurations and rules. The repeat on the original data reproduces the published "
           f"results exactly ({a['original_reproduced']}). **The verdict does not change: nothing passed, nothing is promoted.**", ""]
    names = {"original_repeat": "Original", "quarantined": "Corrected (quarantined)",
             "recovered_sensitivity": "Sensitivity (recovered, modelled spread)"}
    rows = {"baseline": "Baseline SL 4 / TP 6", "preset_distances": "Preset distances",
            "frozen_selected_stats": "Frozen selection, 2022-25", "walk_forward_pooled": "Walk-forward OOS",
            "pooled_oos": "Pooled OOS + published 2026 holdout"}
    for tf in ("M15", "H1"):
        x = {k: a[k][tf] for k in names}
        out += [f"### {tf}: frozen selection `{' + '.join(x['quarantined']['frozen_selection'])}`", "",
                "| Figure | " + " | ".join(names.values()) + " |", "|---|---|---|---|"]
        for k, label in rows.items():
            out.append(f"| {label} | " + " | ".join(fig(x[n][k]) for n in names) + " |")
        out.append("| Eligible of 120 | " + " | ".join(str(x[n]["eligible"]) for n in names) + " |")
        out.append("| Frozen selection still eligible | " + " | ".join(
            "yes" if x[n]["frozen_selection_eligible_on_clean_data"] else "no" for n in names) + " |")
        out.append("| What the rule would pick (information only) | " + " | ".join(
            " + ".join(x[n]["rule_would_select"]) + ("" if x[n]["rule_would_select_eligible"] else " (not eligible)")
            for n in names) + " |")
        out.append("| Positive quarters | " + " | ".join(
            f"{100 * x[n]['pooled_positive_quarter_fraction']:.0f}%" for n in names) + " |")
        out += ["", "Gates of the pooled out-of-sample rule on corrected data: expectancy CI low "
                f"{num(x['quarantined']['pooled_oos']['exp_r_ci95'][0])} (needs > 0: **FAIL**), published 2026 holdout unchanged.", ""]
    out += ["The quarantined H1 selection has 295 trades, below the 300 minimum, only because 83 days were removed. "
            "The M15 walk-forward pick for 2024H2 changes to `D1 + FIX_TF` on quarantined data; H1 picks do not change.", ""]
    return out


def family(name, f) -> list[str]:
    out = [f"## Family {name}: {'PASS' if f['pass'] else 'REJECTED'}", "",
           f"Eligible {f['eligible']} of {f['configurations']}. Described: `{f['selected']}` "
           f"({'eligible' if f['selected_was_eligible'] else 'information only'}); family-wise p {f['family_wise_p']:.2f}; "
           f"weekly R mean/spread, annualized {num(f['selected_risk_adjusted_annual'])}; exposure "
           f"{100 * f['selected_2022_2025']['exposure']:.0f}%.", "",
           "| Set | Figures |", "|---|---|",
           f"| Described, all years (in-sample) | {fig(f['selected_2022_2025'])} |",
           f"| Validation year 2025 | {fig(f['selected_validation_year'])} |",
           f"| Walk-forward OOS | {fig(f['pooled_oos'])} |",
           f"| Baseline, same halves | {fig(f['baseline_same_halves'])} |",
           f"| Technical only, same halves and exit (ablation) | {fig(f['technical_only_same_halves'])} |",
           f"| Always BUY, same decisions | {fig(f['always_buy_same_days'])} |",
           f"| Described, macro inputs one observation later | {fig(f['robustness_selected']['macro_one_observation_later'])} |",
           f"| Described, recovered data | {fig(f['robustness_selected']['recovered_data'])} |", "",
           "Cost cases: " + ", ".join(f"{k} {num(v)}" for k, v in f["cost_sensitivity"].items()) + ".", "",
           "| Gate | Result |", "|---|---|",
           *(f"| {k} | {'pass' if v else '**FAIL**'} |" for k, v in f["checks"].items()), "",
           "| Walk-forward half | Eligible on past | Selected | n | R |", "|---|---|---|---|---|",
           *(f"| {w['half']} | {w['eligible_on_past']} | {w['selected'] or 'no trade'} | {w['n']} | {num(w['exp_r'])} |"
             for w in f["walk_forward"]), "", "| Breakdown | n | Win rate | R | PF |", "|---|---|---|---|---|"]
    for g, rows in f["breakdown_selected"].items():
        out += [f"| {g}: {k} | {x['n']} | {100 * x['win_rate']:.1f}% | {num(x['exp_r'])} | {x['pf']:.2f} |"
                for k, x in rows.items()]
    c = f["compatibility"]
    u, m = c["usd_at_stop_per_0.01_lot"], c["share_below_min_lot"]
    out += ["", "| Constraint set | Figures |", "|---|---|",
            *(f"| {k} | {fig(c[k])} |" for k in ("unrestricted", "owner_constrained", "owner_constrained_24h_exit_only")), "",
            f"Loss at stop for 0.01 lot: median {u['median']:.0f}, p95 {u['p95']:.0f} USD. Entries larger than 0.5% risk at the "
            f"minimum lot: {100 * m['1000_usd_0.5pct']:.0f}% on 1,000 USD, {100 * m['5000_usd_0.5pct']:.0f}% on 5,000, "
            f"{100 * m['10000_usd_0.5pct']:.0f}% on 10,000. AUTO_COMPOUND risks a median {u['median'] / 10:.1f}% of equity a stop. "
            "The 24 h exit is supported; the ATR stop and target distances are not (DYNAMIC is 1.5 ATR / 2R).", "",
            f"### Family {name}: every configuration", "",
            "| Configuration | n | Win rate | R all | R dev | R 2025 | R 2x cost | PF | DD | BUY R | SELL R | R recovered | Eligible |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(f["rows"], key=lambda r: -r["all"].get("exp_r", -9)):
        a = r["all"]
        out.append(f"| {r['config']} | {a['n']} | {100 * a['win_rate']:.1f}% | {num(a['exp_r'])} | {num(r['dev'].get('exp_r'))} | "
                   f"{num(r['val'].get('exp_r'))} | {num(r['stress2x_exp_r'])} | {a['pf']:.2f} | {a['max_dd_r']:.1f} | "
                   f"{num(r['buy'].get('exp_r'))} | {num(r['sell'].get('exp_r'))} | "
                   f"{num(f['recovered_data_rows'][r['config']])} | {'yes' if r['eligible'] else 'no'} |")
    return [*out, ""]


def main() -> None:
    d = json.loads((HERE / "results/experiment.json").read_text())
    q = json.loads((HERE / "results/data_quality.json").read_text())
    out = ["# Strategy Intelligence V2 — report", "",
           "Generated by `python -m research.strategy_intelligence_v2.report`. R = net P/L after costs / stop distance. "
           "V1 evidence (negative, preserved): `STRATEGY_INTELLIGENCE_REPORT.md`.", "", (HERE / "summary.md").read_text().rstrip(), "",
           "## Dataset validation (Monex-Demo XAUUSD.m M1)", "",
           "| Year / set | Rows | Days | Pass | Wrong-timeframe days / rows | Zero spread | Other blocking | Gaps 2-5 / 6-50 / over 130 min |",
           "|---|---|---|---|---|---|---|---|"]
    items = list(q["original"].items()) + [(f"{n} #{k}", s) for n, c in q["clean"].items() for k, s in enumerate(c["segments"])]
    for name, v in items:
        b, c = v["blocking"], v["coverage"]
        other = sum(b[k] for k in ("not_increasing_or_duplicate", "off_grid_timestamp", "ohlc_inconsistent", "not_finite"))
        out.append(f"| {name} | {v['rows']:,} | {v['trading_days']} | {'yes' if v['ok'] else '**no**'} | "
                   f"{b['wrong_timeframe_days']} / {b['wrong_timeframe_rows']} | {b['zero_or_negative_spread']} | {other} | "
                   f"{c['gaps_2_to_5_min']} / {c['gaps_6_to_50_min']} / {c['gaps_over_130_min']} |")
    out += ["", "Server clock, DST and session boundaries were verified for 2022-24 in the Adaptive MVP (New York + 7 h); "
            "the aggregation check against the independent H1 feed in UTC would expose a shift: median differences are 0.09-0.14 USD.", "",
            *adaptive(), "## Controls (not selectable)", "", "| Control | All years | Same walk-forward halves | Dev R | 2025 R |", "|---|---|---|---|---|"]
    for r in d["controls"]["rows"]:
        out.append(f"| {r['config']} | {fig(r['all'])} | {fig(d['controls']['walk_forward_halves'][r['config']])} | "
                   f"{num(r['dev']['exp_r'])} | {num(r['val']['exp_r'])} |")
    out.append("")
    for name, f in d["families"].items():
        out += family(name, f)
    TARGET.write_text("\n".join(out).rstrip() + "\n")


if __name__ == "__main__":
    main()
