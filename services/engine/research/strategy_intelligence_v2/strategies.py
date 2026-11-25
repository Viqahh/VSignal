"""Pre-registered V2 families: one decision per weekday at 08:00 UTC, one 24-hour position."""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from research.adaptive_mvp import data, sim
from research.strategy_intelligence.signals import Signal
from research.strategy_intelligence_v2.macro import Series

HOUR = 8 * 3600
EXITS = {"ATR3_2R_24H": (3, 2), "ATR2_1R_24H": (2, 1)}
STALE = 10 * 86400          # an input older than this refuses the signal


class Macro(NamedTuple):
    real: Series
    usd: Series


def state(s: Series, t: int, k: int, window: int = 200, lag: int = 0) -> float:
    """Change over `k` observations in units of its own trailing spread; NaN if unknown."""
    n = s.known(t) - lag
    if n < window + k + 1 or t - s.day[n - 1] * 86400 > STALE:
        return float("nan")
    v = s.value[:n]
    change = v[k:] - v[:-k]
    sd = change[-window:].std(ddof=1)
    return float(change[-1] / sd) if sd > 0 else float("nan")


def days(mk: sim.Market):
    """(decision instant, H1 ATR, completed server-day closes) for each weekday at 08:00 UTC."""
    fr = mk.frames["H1"]
    d1 = data.resample(mk.m1, 86400)
    done = data.to_utc(d1["t"] + 86400 - 1) + 1
    for k in np.flatnonzero(fr.close_utc % 86400 == HOUR):
        t = int(fr.close_utc[k])
        n = int(np.searchsorted(done, t, side="right"))
        if np.isfinite(fr.atr[k]) and fr.atr[k] > 0:
            yield t, float(fr.atr[k]), d1["t"][:n] // 86400, d1["c"][:n]


def _emit(out, key, t, d, atr, exits=EXITS):
    for name in exits:
        mult, rr = EXITS[name]
        out.setdefault(f"{key}/{name}", ("H1", []))
        if d:
            out[f"{key}/{name}"][1].append(Signal(t, int(d), mult * atr, mult * rr * atr, 24))


def family_m(mk: sim.Market, macro: Macro, lag: int = 0) -> dict:
    """Gold follows falling real yields / a falling dollar; optionally only with the D1 trend."""
    out: dict = {}
    for t, atr, _, close in days(mk):
        trend = np.sign(close[-1] - close[-20:].mean()) if len(close) >= 20 else 0
        for k in (5, 20):
            x = {"RY": state(macro.real, t, k, lag=lag), "USD": state(macro.usd, t, k, lag=lag)}
            side = {n: 0 if not np.isfinite(v) or abs(v) < .5 else -np.sign(v)
                    for n, v in x.items()}
            side["BOTH"] = side["RY"] if side["RY"] == side["USD"] else 0
            for name, d in side.items():
                _emit(out, f"M/{name}{k}/MACRO_ONLY", t, d, atr)
                _emit(out, f"M/{name}{k}/WITH_D1_TREND", t, d if d == trend else 0, atr)
    return out


def family_f(mk: sim.Market, macro: Macro, lag: int = 0) -> dict:
    """Gold's move that real yields do not explain: does it fade or persist?"""
    out: dict = {}
    s = macro.real
    for t, atr, day, close in days(mk):
        n = s.known(t) - lag
        known = dict(zip(s.day[:n].tolist(), s.value[:n].tolist(), strict=True))
        keep = np.array([int(d) in known for d in day], bool)
        g = np.log(close[keep])
        y = np.array([known[int(d)] for d in day[keep]])
        fresh = len(g) >= 85 and t - int(day[keep][-1]) * 86400 <= STALE
        resid = sd = None
        if fresh:
            dg, dy = np.diff(g)[-60:], np.diff(y)[-60:]
            var = dy.var()
            beta = ((dg - dg.mean()) * (dy - dy.mean())).mean() / var if var > 0 else 0.0
            resid, sd = dg - beta * dy, (dg - beta * dy).std(ddof=1)
        for k in (5, 20):
            z = float(resid[-k:].sum() / (sd * np.sqrt(k))) if fresh and sd > 0 else 0.0
            for level in (1, 1.5):
                d = np.sign(z) if abs(z) >= level else 0
                _emit(out, f"F/RESID{k}_Z{level}/FADE", t, -d, atr, ("ATR3_2R_24H",))
                _emit(out, f"F/RESID{k}_Z{level}/FOLLOW", t, d, atr, ("ATR3_2R_24H",))
    return out


def controls(mk: sim.Market) -> dict:
    """Ablation and benchmarks at the same instants: technical only, and always long."""
    out: dict = {}
    for t, atr, _, close in days(mk):
        trend = np.sign(close[-1] - close[-20:].mean()) if len(close) >= 20 else 0
        _emit(out, "CTRL/D1_TREND_ONLY", t, trend, atr)
        _emit(out, "CTRL/ALWAYS_BUY", t, 1, atr)
    return out


FAMILIES = {"M": family_m, "F": family_f}
