"""Replay loop for explicit signals: `sim.run` semantics, parity-tested, sim code untouched."""

from __future__ import annotations

import bisect
from dataclasses import replace

import numpy as np

from research.adaptive_mvp import sim
from research.strategy_intelligence.signals import Signal

DEMO_LIKE = sim.Cost(entry_slip=0.31, stop_slip=0.19)
RULES = sim.Rules()
UNRESTRICTED = replace(RULES, max_day=10**6, cooldown=0, reentry=10**6)


def replay(mk: sim.Market, tf: str, signals: list[Signal], span, rules: sim.Rules = RULES,
           cost: sim.Cost = sim.BASE, max_spread: float | None = None, fill=None):
    """Trades in order. `fill(i, signal)` may replace the market entry (None = not filled)."""
    limit = sim.MAX_SPREAD if max_spread is None else max_spread
    h1 = mk.frames["H1"]
    trades: list[sim.Trade] = []
    day, count, stops, lost, last_tp, busy = -1, 0, 0, 0.0, -10**12, -1
    open_: sim.Trade | None = None
    for s in signals:
        t = s.t
        if not span[0] <= t < span[1] or t < busy or sim.weekend(t):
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
        if count >= rules.max_day or t - last_tp < rules.cooldown:
            continue
        if (stops > 3 or lost >= 3.0) if rules.risk_limited else stops > rules.reentry:
            continue
        i = bisect.bisect_left(mk.utc, t + 60 * cost.delay_minutes)
        if i >= len(mk.m1) or mk.utc[i] - t > 120 + 60 * cost.delay_minutes:
            continue
        if mk.m1["spread"][i] * sim.POINT > limit:
            continue
        r = replace(rules, hold_hours=s.hold_hours)
        if fill is None:
            got, entry_utc = sim.resolve(mk, i, s.direction, s.stop, s.target, r, cost), mk.utc[i]
        else:
            filled = fill(i, s, r, cost)
            if filled is None:
                continue
            got, entry_utc = filled
        e, risk, xt, reason, net, mfe, mae, amb = got
        k = bisect.bisect_right(h1.close_utc, t) - 1
        vh = bool(h1.filters["VOL_HIGH"][k]) if k >= 0 else False
        tr = sim.Trade(tf, t, int(entry_utc), s.direction, e, e - s.direction * risk, risk, xt,
                       reason, net, mfe, mae, vh, amb)
        trades.append(tr)
        open_, busy, count = tr, xt, count + 1
    return trades


class _Path:
    def __init__(self, m1, utc):
        self.m1, self.utc = m1, utc


def limit_fill(mk: sim.Market, offset: float, valid_minutes: int):
    """Limit at `offset` x stop better than the quote; needs a 0.05 trade-through to fill.

    The fill minute keeps its adverse extreme and loses its favorable one, so a limit can be
    stopped in its own minute but never win there.
    """
    def fill(i, s: Signal, rules, cost):
        m, d = mk.m1, s.direction
        spread0 = m["spread"][i] * sim.POINT * cost.spread_mult
        price = m["o"][i] + (spread0 if d > 0 else 0.0) - d * offset * s.stop
        for j in range(i, min(i + valid_minutes, len(m))):
            if mk.utc[j] >= mk.utc[i] + 60 * valid_minutes:
                break
            sp = m["spread"][j] * sim.POINT * cost.spread_mult
            touch = m["l"][j] + sp if d > 0 else m["h"][j]
            if (price - touch) * d < 0.05 - 1e-9:
                continue
            stop = j + int(rules.hold_hours * 60) + 2
            path = m[j:stop].copy()
            bid = price - sp if d > 0 else price
            path["o"][0] = bid
            path["h" if d > 0 else "l"][0] = bid
            got = sim.resolve(_Path(path, mk.utc[j:stop]), 0, d, s.stop, s.target, rules,
                              replace(cost, entry_slip=0.0))
            return got, mk.utc[j]
        return None
    return fill


def deviation_fill(mk: sim.Market, cap: float):
    """Market entry refused when price has already moved more than `cap` x stop since decision."""
    def fill(i, s: Signal, rules, cost):
        if i == 0:
            return None
        if abs(float(mk.m1["o"][i]) - float(mk.m1["c"][i - 1])) > cap * s.stop:
            return None
        return sim.resolve(mk, i, s.direction, s.stop, s.target, rules, cost), mk.utc[i]
    return fill


def exposure(trades, span) -> float:
    return sum(t.exit_utc - t.entry_utc for t in trades) / (span[1] - span[0])


def canonical_signals(mk: sim.Market, tf: str, geometry: str, entry: str = "NONE",
                      hold: float = 120) -> list[Signal]:
    span = (0, 2**40)
    return [Signal(t, d, s, g, hold) for t, _, d, s, g, _ in
            sim.candidates(mk, tf, entry, geometry, span)]


def max_t_pvalues(runs: dict[str, list], span, draws=2000, seed=20261125) -> dict[str, float]:
    """Family-wise p-values: weekly R per config, centred bootstrap of the maximum t."""
    keys = list(runs)
    weeks = (span[1] - span[0]) // (7 * 86400) + 1
    x = np.zeros((weeks, len(keys)))
    for j, k in enumerate(keys):
        for t in runs[k]:
            x[(t.entry_utc - span[0]) // (7 * 86400), j] += t.r
    mean, sd = x.mean(0), x.std(0, ddof=1)
    sd = np.where(sd > 0, sd, np.inf)
    t_obs = mean / sd * np.sqrt(weeks)
    rng = np.random.default_rng(seed)
    top = np.empty(draws)
    centred = x - mean
    for n in range(draws):
        y = centred[rng.integers(0, weeks, weeks)]
        s = y.std(0, ddof=1)
        top[n] = (y.mean(0) / np.where(s > 0, s, np.inf) * np.sqrt(weeks)).max()
    return {k: float((1 + (top >= t_obs[j]).sum()) / (draws + 1)) for j, k in enumerate(keys)}
