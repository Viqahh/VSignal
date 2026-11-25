"""Pre-registered signal families. Each returns {config_id: (timeframe, [Signal, ...])}.

A signal uses completed bars only. Nothing here sends, sizes or authorizes anything.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

import numpy as np

from research.adaptive_mvp import data, sim
from research.adaptive_mvp.sim import rolling_ext, rolling_mean, shift

LONDON, NEW_YORK = ZoneInfo("Europe/London"), ZoneInfo("America/New_York")
FX = Path.home() / "VSignal-data/a10/historical-dataset-v0.2-cross-assets/series"
FX_SHA = {"EURUSD": "9b0d3c85b91edbe3cb549e1418df9eb6167d071756e4ad1c7610fd0f5316ca01",
          "GBPUSD": "569bae40981fd6a03519d074d2c9420ae342f4dcbaeec9e03088cdbd022b8ca5",
          "USDJPY": "a063986d93ad838e4792deaa1fe9c38764102c1c64564fee514bf3d9daa7c303"}


class Signal(NamedTuple):
    t: int               # decision instant, UTC seconds
    direction: int
    stop: float          # USD/oz distances planned from the quote
    target: float
    hold_hours: float


def _local(day, clock: time, zone) -> int:
    return int(datetime.combine(day, clock, zone).timestamp())


def _days(utc_first: int, utc_last: int):
    day = datetime.fromtimestamp(utc_first, UTC).date()
    while day <= datetime.fromtimestamp(utc_last, UTC).date():
        if day.weekday() < 5:
            yield day
        day += timedelta(days=1)


def family_a(mk: sim.Market) -> dict:
    """Session structure on completed M15 bars; at most one signal per session day."""
    fr = mk.frames["M15"]
    b, close_utc, atr = fr.bars, fr.close_utc, fr.atr
    out: dict[str, list[Signal]] = {}

    def emit(key, k, d, raw_stop):
        a = float(atr[k])
        if not np.isfinite(a) or a <= 0:
            return
        s = float(np.clip(raw_stop, a, 3 * a))
        out[key + "/RANGE_1.5R_6H"].append(Signal(int(close_utc[k]), d, s, 1.5 * s, 6))
        out[key + "/ATR3_2R_24H"].append(Signal(int(close_utc[k]), d, 3 * a, 6 * a, 24))

    def structure(name, start, minutes, window_h, min_bars):
        """Breakout and failed breakout of the range [start, start + minutes)."""
        end = start + 60 * minutes
        i, j = np.searchsorted(close_utc, (start, end), side="right")
        if j - i < min_bars:
            return
        hi, lo = float(b["h"][i:j].max()), float(b["l"][i:j].min())
        last = int(np.searchsorted(close_utc, end + int(window_h * 3600), side="right"))
        top, bottom = hi, lo
        broke = failed = False
        for k in range(int(j), last):
            h, low, c = float(b["h"][k]), float(b["l"][k]), float(b["c"][k])
            top, bottom = max(top, h), min(bottom, low)
            if not broke and (c > hi or c < lo):
                d = 1 if c > hi else -1
                emit(f"A/{name}/BREAK", k, d, c - lo if d > 0 else hi - c)
                broke = True
            up, dn = h > hi and lo < c < hi, low < lo and lo < c < hi
            if not failed and up != dn:
                d = -1 if up else 1
                emit(f"A/{name}/FAIL", k, d,
                     (top - c if up else c - bottom) + 0.25 * float(atr[k]))
                failed = True
            if broke and failed:
                return

    sessions = [("LDN_OR30", LONDON, time(8), 30, 3, 2), ("LDN_OR60", LONDON, time(8), 60, 3, 4),
                ("NY_OR30", NEW_YORK, time(9, 30), 30, 3, 2),
                ("NY_OR60", NEW_YORK, time(9, 30), 60, 3, 4),
                ("ASIA", LONDON, time(0), 420, 4, 24)]
    for name, *_ in sessions:
        for kind in ("BREAK", "FAIL"):
            for ex in ("RANGE_1.5R_6H", "ATR3_2R_24H"):
                out[f"A/{name}/{kind}/{ex}"] = []
    fixes = [("FIX_AM", time(10, 30)), ("FIX_PM", time(15))]
    for name, _ in fixes:
        for kind in ("REVERSE", "CONTINUE"):
            out[f"A/{name}/{kind}/ATR3_1R_4H"] = []
    pos = {int(x): k for k, x in enumerate(close_utc)}
    for day in _days(int(close_utc[0]), int(close_utc[-1])):
        for name, zone, clock, minutes, window, need in sessions:
            structure(name, _local(day, clock, zone), minutes, window, need)
        for name, clock in fixes:
            t = _local(day, clock, LONDON)
            before, at, after = pos.get(t - 3600), pos.get(t), pos.get(t + 900)
            if None in (before, at, after) or not np.isfinite(atr[after]):
                continue
            move, a = float(b["c"][at] - b["c"][before]), float(atr[after])
            if abs(move) < 0.5 * a:
                continue
            d = 1 if move > 0 else -1
            for kind, sign in (("REVERSE", -1), ("CONTINUE", 1)):
                out[f"A/{name}/{kind}/ATR3_1R_4H"].append(
                    Signal(t + 900, sign * d, 3 * a, 3 * a, 4))
    return {k: ("M15", v) for k, v in out.items()}


def fx_close(symbol: str) -> dict[int, float]:
    """Sealed A10 H1 closes by completion instant (UTC); refused if the file changed."""
    raw = (FX / symbol / "H1/bars.ndjson").read_bytes()
    if hashlib.sha256(raw).hexdigest() != FX_SHA[symbol]:
        raise SystemExit(f"{symbol}: sealed cross-asset file changed")
    rows = (json.loads(x) for x in raw.splitlines())
    return {int(datetime.fromisoformat(r["key"]).timestamp()) + 3600: float(r["close"])
            for r in rows}


def _ffill(x):
    idx = np.maximum.accumulate(np.where(np.isfinite(x), np.arange(len(x)), 0))
    return x[idx]


def _std(x, n):
    m = rolling_mean(np.nan_to_num(x), n)
    return np.sqrt(np.maximum(rolling_mean(np.nan_to_num(x) ** 2, n) - m * m, 0))


def _from_masks(fr, d, stop, rr, hold) -> list[Signal]:
    ok = (d != 0) & np.isfinite(stop) & (stop > 0)
    return [Signal(int(fr.close_utc[k]), int(d[k]), float(stop[k]), float(rr * stop[k]), hold)
            for k in np.flatnonzero(ok)]


def family_b(mk: sim.Market, fx: dict[str, dict[int, float]] | None = None) -> dict:
    """USD-driver hypotheses on completed H1 bars, 2022-05..2024 (FX coverage)."""
    fr = mk.frames["H1"]
    fx = fx or {s: fx_close(s) for s in FX_SHA}
    raw = {s: np.array([fx[s].get(int(t), np.nan) for t in fr.close_utc]) for s in FX_SHA}
    present = np.all([np.isfinite(x) for x in raw.values()], axis=0)
    ln = {s: np.log(_ffill(x)) for s, x in raw.items()}
    # 83.1 % of the DXY weights. A USD basket proxy, not DXY.
    usd = -0.576 * ln["EURUSD"] - 0.119 * ln["GBPUSD"] + 0.136 * ln["USDJPY"]
    gold = np.log(fr.bars["c"])
    out: dict = {}

    def ret(x, k):
        return x - shift(x, k)

    def z(x, k):
        return ret(x, k) / (_std(ret(x, 1), 120) * np.sqrt(k))

    def add(key, d):
        d = np.where(present, np.nan_to_num(d), 0).astype(int)
        out[f"B/{key}/ATR2_2R_24H"] = ("H1", _from_masks(fr, d, 2 * fr.atr, 2, 24))
        out[f"B/{key}/ATR3_1R_24H"] = ("H1", _from_masks(fr, d, 3 * fr.atr, 1, 24))

    with np.errstate(invalid="ignore", divide="ignore"):
        for k in (4, 24):
            for level in (1, 2):
                for_usd = -np.sign(z(usd, k)) * (np.abs(z(usd, k)) >= level)
                add(f"LEAD{k}_Z{level}", for_usd * (z(gold, k) * for_usd < 0.5))
            jpy = -np.sign(z(ln["USDJPY"], k)) * (np.abs(z(ln["USDJPY"], k)) >= 1)
            add(f"JPYLEAD{k}_Z1", jpy * (z(gold, k) * jpy < 0.5))
            g1, u1 = np.nan_to_num(ret(gold, 1)), np.nan_to_num(ret(usd, 1))
            mg, mu = rolling_mean(g1, 240), rolling_mean(u1, 240)
            beta = (rolling_mean(g1 * u1, 240) - mg * mu) / (rolling_mean(u1 * u1, 240) - mu * mu)
            resid = ret(gold, k) - beta * ret(usd, k)
            sd = _std(g1 - np.nan_to_num(beta) * u1, 240) * np.sqrt(k)
            for level in (1.5, 2.5):
                add(f"RESID{k}_Z{level}", -np.sign(resid) * (np.abs(resid / sd) >= level))
        for n in (20, 55):
            hi, lo = (shift(rolling_ext(usd, n, fn), 1) for fn in (np.max, np.min))
            add(f"USDBREAK{n}", np.where(usd > hi, -1, np.where(usd < lo, 1, 0)))
    return out


def efficiency(close, n=120):
    path = rolling_mean(np.abs(np.append(0, np.diff(close))), n) * n
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.abs(close - shift(close, n)) / path


def trailing_median(x, n=1000):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = np.median(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def trend_state(fr) -> np.ndarray:
    er = efficiency(fr.bars["c"])
    with np.errstate(invalid="ignore"):
        return np.nan_to_num(np.sign(er - trailing_median(er)))   # 1 trend, -1 range, 0 unknown


def family_c(mk: sim.Market) -> dict:
    """Regime-dependent eligibility of breakout and fade signals."""
    out: dict = {}
    for tf, exits in (("H1", (("ATR3_2R", 3, 2), ("ATR2_1R", 2, 1))),
                      ("M15", (("ATR3_2R", 3, 2),))):
        fr = mk.frames[tf]
        b, c = fr.bars, fr.bars["c"]
        hold = 72 if tf == "H1" else 24
        with np.errstate(invalid="ignore"):
            donch = np.where(c > shift(rolling_ext(b["h"], 20, np.max), 1), 1,
                             np.where(c < shift(rolling_ext(b["l"], 20, np.min), 1), -1, 0))
            ma, sd = rolling_mean(c, 20), _std(c, 20)
            fade = np.where(c > ma + 2 * sd, -1, np.where(c < ma - 2 * sd, 1, 0))
            pc = np.append(c[0], c[:-1])
            tr = np.maximum(b["h"] - b["l"], np.maximum(np.abs(b["h"] - pc), np.abs(b["l"] - pc)))
            high_vol = fr.atr > 1.2 * rolling_mean(tr, 100)
        state = trend_state(fr)
        regimes = {"ALL": np.ones(len(c), bool), "TREND": state > 0, "RANGE": state < 0,
                   "VOLHI": high_vol}
        for sname, d in (("DONCH20", donch), ("BBFADE", fade)):
            for rname, mask in regimes.items():
                for ename, mult, rr in exits:
                    out[f"C/{tf}/{sname}/{rname}/{ename}_{hold}H"] = (tf, _from_masks(
                        fr, np.where(mask, d, 0), mult * fr.atr, rr, hold))
    return out


def family_d(mk: sim.Market) -> dict:
    """D1/W1 trend. Decided 9 h into the next server day, clear of the rollover spread."""
    b = data.resample(mk.m1, 86400)
    c = b["c"]
    pc = np.append(c[0], c[:-1])
    tr = np.maximum(b["h"] - b["l"], np.maximum(np.abs(b["h"] - pc), np.abs(b["l"] - pc)))
    atr = rolling_mean(tr, 20)
    week = (b["t"] // 86400 + 3) // 7
    last = np.flatnonzero(np.append(week[1:] != week[:-1], False))   # completed weeks only
    wsign = np.full(len(c), 0.0)
    with np.errstate(invalid="ignore"):
        s = np.nan_to_num(np.sign(c[last] - rolling_mean(c[last], 10)))
        for k, i in enumerate(last):
            # The week is known complete when its successor opens, i.e. at bar i's own decision.
            wsign[i:last[k + 1] if k + 1 < len(last) else len(c)] = s[k]
        rules = {f"TSMOM{n}": np.nan_to_num(np.sign(c - shift(c, n))) for n in (20, 60, 120)}
        for n in (20, 55):
            hi, lo = (shift(rolling_ext(b[f], n, fn), 1) for f, fn in (("h", np.max),
                                                                      ("l", np.min)))
            rules[f"DONCH{n}"] = np.where(c > hi, 1, np.where(c < lo, -1, 0))
    rules["W1MA10"] = wsign
    when = data.to_utc(b["t"][1:] + 9 * 3600)
    out = {}
    for name, d in rules.items():
        for ename, mult, rr, hold in (("ATR2_2R_10D", 2, 2, 240), ("ATR3_3R_30D", 3, 3, 720)):
            out[f"D/{name}/{ename}"] = ("D1", [
                Signal(int(when[k]), int(d[k]), float(mult * atr[k]), float(mult * rr * atr[k]),
                       hold) for k in range(len(c) - 1) if d[k] and np.isfinite(atr[k])])
    return out


FAMILIES = {"A": family_a, "B": family_b, "C": family_c, "D": family_d}
