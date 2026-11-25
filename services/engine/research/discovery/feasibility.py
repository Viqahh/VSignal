"""Ex-ante feasibility: would a published effect pass the frozen gates on this broker?

Uses published effect sizes, measured costs, and the SPREAD OF OUTCOMES only. The sample mean of
any window is removed and never reported, so no strategy result is looked at.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, time, timedelta
from pathlib import Path

import numpy as np

from research.adaptive_mvp import sim
from research.strategy_intelligence.signals import NEW_YORK
from research.strategy_intelligence_v2 import quality

OUT = Path(__file__).parent / "feasibility.json"
DECISIONS = 560          # clean weekdays in the frozen walk-forward halves
NEED_PF = 1.3
# name: (New York start, hours held, published gross per year, crosses 17:00 rollover)
WINDOWS = {
    "ASIA_18_02 (thesis +12.3 %/yr)": (time(18), 8, .123, False),
    "ASIA_20_02 (thesis +8.7 %/yr, Tokyo and Shanghai)": (time(20), 6, .087, False),
    "LONG_11_02 (thesis +18.6 %/yr)": (time(11), 15, .186, True),
    "SHORT_02_11 (thesis -10.0 %/yr)": (time(2), 9, .100, False),
}


def window_spread(clock: time, hours: int) -> dict:
    """Standard deviation (bp, demeaned) and entry spread (USD) of one daily window."""
    ret, spread, price = [], [], []
    for b in quality.load("quarantined-v2"):
        mk = sim.Market(b)
        day = datetime.fromtimestamp(int(mk.utc[0]), UTC).date()
        last = datetime.fromtimestamp(int(mk.utc[-1]), UTC).date()
        while day <= last:
            t = int(datetime.combine(day, clock, NEW_YORK).timestamp())
            i, j = np.searchsorted(mk.utc, (t, t + hours * 3600))
            if (j < len(mk.utc) and mk.utc[i] - t <= 600 and mk.utc[j] - t - hours * 3600 <= 600):
                ret.append(np.log(b["o"][j] / b["o"][i]))
                spread.append(b["spread"][i] * sim.POINT)
                price.append(b["o"][i])
            day += timedelta(days=1)
    r = np.array(ret)
    return {"days": len(r), "sd_bp": float((r - r.mean()).std(ddof=1) * 1e4),
            "median_spread": float(np.median(spread)),
            "refused_by_0.50_cap": float((np.array(spread) > sim.MAX_SPREAD).mean()),
            "median_price": float(np.median(price))}


def expected_pf(ratio: float) -> float:
    """Profit factor of a normal outcome with this mean / standard deviation."""
    from math import erf, exp, pi, sqrt
    up = exp(-ratio ** 2 / 2) / sqrt(2 * pi) + ratio * .5 * (1 + erf(ratio / sqrt(2)))
    return up / (up - ratio)


def main() -> None:
    out = {"class": "EX-ANTE FEASIBILITY; no strategy outcome computed",
           "break_even_ratio_for_pf_1.3": None, "windows": {}}
    grid = np.linspace(0, .5, 5001)
    out["break_even_ratio_for_pf_1.3"] = round(float(
        next(x for x in grid if expected_pf(x) >= NEED_PF)), 3)
    for name, (clock, hours, annual, rollover) in WINDOWS.items():
        w = window_spread(clock, hours)
        cost = w["median_spread"] + sim.BASE.entry_slip + sim.COMMISSION + (
            sim.BASE.swap if rollover else 0)
        gross = annual / 252 * 1e4
        row = {**{k: round(v, 3) for k, v in w.items()}, "published_gross_bp": round(gross, 2),
               "cost_bp": round(cost / w["median_price"] * 1e4, 2)}
        net = gross - cost / w["median_price"] * 1e4
        ratio = net / w["sd_bp"]
        out["windows"][name] = row | {
            "net_bp_if_fully_intact": round(net, 2), "mean_over_sd": round(ratio, 4),
            "expected_profit_factor": round(expected_pf(ratio), 2),
            "expected_t_at_560_trades": round(ratio * DECISIONS ** .5, 2),
            "trades_needed_for_95pct_ci_above_zero_with_80pct_power":
                int(np.ceil((2.8 / ratio) ** 2)) if ratio > 0 else None}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
