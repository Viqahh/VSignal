"""Evaluate one frozen candidate bar by bar, recording trades and every refusal.

Same rules as the historical simulator (`sim.run`, parity-tested), plus the reason each
canonical signal was not traded. A trade is emitted only once its exit is known, so a
later run repeats every earlier record exactly.
"""

from __future__ import annotations

import bisect
from dataclasses import asdict

from research.adaptive_mvp import sim

# Bars closer than this to the newest one may still be rewritten by the terminal.
SETTLE_SECONDS = 3600


def rules(spec: dict) -> sim.Rules:
    return sim.Rules(**spec.get("rules", {}))


def evaluate(mk: sim.Market, spec: dict, span: tuple[int, int], cost: sim.Cost = sim.BASE,
             ) -> list[dict]:
    """Records in decision order for canonical signals inside `span`."""
    tf, r = spec["timeframe"], rules(spec)
    fr = mk.frames[tf]
    stops_, targets = fr.geometry(spec["geometry"])
    parts = {p: fr.filters[p] for p in spec["entry"].split("+") if p != "NONE"}
    horizon = int(mk.utc[-1]) - SETTLE_SECONDS
    records: list[dict] = []
    day, count, stops, lost, last_tp, busy = -1, 0, 0, 0.0, -10**12, -1
    open_: sim.Trade | None = None

    for k in range(len(fr.bars)):
        t, d = int(fr.close_utc[k]), int(fr.direction[k])
        if d == 0 or not span[0] <= t < span[1]:
            continue
        if t + 120 + 60 * cost.delay_minutes > horizon:
            break
        stop_d, tgt_d = float(stops_[k]), float(targets[k])
        base = {"signal_utc": t, "direction": d, "stop": stop_d, "target": tgt_d,
                "regime": {"vol_high": bool(fr.filters["VOL_HIGH"][k]),
                           "trend": bool(fr.filters["TREND"][k]),
                           "mtf": bool(fr.filters["MTF"][k]), "d1": bool(fr.filters["D1"][k]),
                           "session": bool(fr.filters["SESSION"][k]),
                           "atr": float(fr.atr[k])}}

        def refuse(reason, base=base):
            records.append({**base, "outcome": "REFUSED", "reason": reason})

        failed = [p for p, mask in parts.items() if not mask[k]]
        if failed:
            refuse("FILTER:" + "+".join(failed))
            continue
        if not stop_d > 0:
            refuse("NO_GEOMETRY")
            continue
        if t < busy:
            refuse("POSITION_OPEN")
            continue
        if sim.weekend(t):
            refuse("WEEKEND")
            continue
        if open_ is not None:
            if sim.jakarta_day(open_.entry_utc) == sim.jakarta_day(t):
                stops += open_.reason == "SL"
                lost += max(0.0, -open_.r)
                if open_.reason == "TP":
                    last_tp = open_.exit_utc
            open_ = None
        if sim.jakarta_day(t) != day:
            day, count, stops, lost, last_tp = sim.jakarta_day(t), 0, 0, 0.0, -10**12
        if count >= r.max_day:
            refuse("TRADES_PER_DAY")
            continue
        if t - last_tp < r.cooldown:
            refuse("COOLDOWN")
            continue
        if (stops > 3 or lost >= 3.0) if r.risk_limited else stops > r.reentry:
            refuse("REENTRY")
            continue
        i = bisect.bisect_left(mk.utc, t + 60 * cost.delay_minutes)
        if i >= len(mk.m1) or mk.utc[i] - t > 120 + 60 * cost.delay_minutes:
            refuse("NO_QUOTE")
            continue
        spread = float(mk.m1["spread"][i]) * sim.POINT
        if spread > sim.MAX_SPREAD:
            refuse("SPREAD")
            continue
        e, risk, xt, reason, net, mfe, mae, amb = sim.resolve(mk, i, d, stop_d, tgt_d, r, cost)
        if reason == "EOD" or xt > horizon:
            break  # still open: nothing after it is knowable yet
        tr = sim.Trade(tf, t, int(mk.utc[i]), d, e, e - d * risk, risk, xt, reason, net, mfe, mae,
                       base["regime"]["vol_high"], amb)
        nights = (xt - sim.ROLLOVER) // 86400 - (tr.entry_utc - sim.ROLLOVER) // 86400
        records.append({
            **base, "outcome": "TRADE", "reason": reason, "r": tr.r, "entry_spread": spread,
            "entry_delay_s": tr.entry_utc - t,
            "costs": {"commission": sim.COMMISSION, "swap": cost.swap * nights,
                      "entry_slip": cost.entry_slip,
                      "stop_slip": cost.stop_slip if reason == "SL" else 0.0},
            "trade": asdict(tr)})
        open_, busy, count = tr, xt, count + 1
    return records


def trades(records: list[dict]) -> list[sim.Trade]:
    return [sim.Trade(**x["trade"]) for x in records if x["outcome"] == "TRADE"]
