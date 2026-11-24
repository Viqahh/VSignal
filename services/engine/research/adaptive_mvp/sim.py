"""Deterministic M1-path simulator for the pre-registered matrix. Conservative by rule."""

from __future__ import annotations

import bisect
import json
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from research.adaptive_mvp.data import NEW_YORK, resample, to_utc

PREREG = json.loads((Path(__file__).parent / "preregistration.json").read_text())
SECONDS = {"M15": 900, "H1": 3600}
HIGHER = {"M15": 3600, "H1": 14400}
COMMISSION, MAX_SPREAD, POINT = 0.10, 0.50, 0.01
JAKARTA_OFFSET = 7 * 3600
ROLLOVER = 21 * 3600
GEOMETRIES = ("FIX_BASE", "FIX_TF", "ATR1.5_2R", "ATR2_2R", "ATR2_1R", "ATR3_1R", "ATR3_2R",
              "STRUCT_1.5R")
FILTERS = ("NONE", "PULLBACK", "BREAKOUT", "MTF", "D1", "VOL_HIGH", "VOL_LOW", "TREND",
           "SESSION", "NEWSCLOCK", "FRESH")
ENTRIES = (*FILTERS, "MTF+PULLBACK", "MTF+BREAKOUT", "MTF+TREND", "MTF+SESSION")


@dataclass(frozen=True)
class Cost:
    entry_slip: float = 0.20
    stop_slip: float = 0.12
    spread_mult: float = 1.0
    swap: float = 0.30
    delay_minutes: int = 0


BASE = Cost()
STRESS = {"BASE": BASE, "SLIP_SPREAD_2X": Cost(0.40, 0.24, 2.0),
          "SWAP_2X": replace(BASE, swap=0.60), "DELAY_1M": replace(BASE, delay_minutes=1),
          "ZERO_SLIP": Cost(0.0, 0.0)}


@dataclass(frozen=True)
class Rules:
    max_day: int = 3
    max_concurrent: int = 1
    cooldown: int = 3600
    reentry: int = 1                 # 0 = off, 1 = limited
    risk_limited: bool = False       # <=3 stops and <=3R lost today
    hold_hours: float = 120
    breakeven: bool = False
    trail: bool = False


@dataclass
class Market:
    m1: np.ndarray
    utc: np.ndarray = field(init=False)
    frames: dict = field(init=False)

    def __post_init__(self):
        self.utc = to_utc(self.m1["t"])
        self.frames = {tf: Frame(self.m1, tf) for tf in SECONDS}


def rolling_mean(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        c = np.cumsum(np.insert(x, 0, 0.0))
        out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def rolling_ext(x: np.ndarray, n: int, fn) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = fn(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def shift(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    out[n:] = x[:-n]
    return out


def canonical(close: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The accepted TREND_FOLLOWING rule (score of three +-2 votes, threshold 3)."""
    ma20, ma50 = rolling_mean(close, 20), rolling_mean(close, 50)
    with np.errstate(invalid="ignore"):
        # Tolerance only removes float noise on exact ties (prices are cents).
        score = sum(2 * np.where(np.abs(d) < 1e-7, 0, np.sign(d)) for d in (
            close - ma20, ma20 - ma50, ma20 - shift(ma20, 1)))
    ready = np.arange(len(close)) >= 59  # runtime minimum: 60 observations
    direction = np.where(ready & (score >= 3), 1, np.where(ready & (score <= -3), -1, 0))
    return direction, ma20, ma50


class Frame:
    def __init__(self, m1: np.ndarray, tf: str):
        sec = SECONDS[tf]
        b = self.bars = resample(m1, sec)
        self.tf, self.sec = tf, sec
        o, h, lo, c = b["o"], b["h"], b["l"], b["c"]
        self.direction, ma20, ma50 = canonical(c)
        d = self.direction
        pc = np.append(c[0], c[:-1])
        tr = np.maximum(h - lo, np.maximum(np.abs(h - pc), np.abs(lo - pc)))
        self.atr = rolling_mean(tr, 14)
        atr100 = rolling_mean(tr, 100)
        self.low10, self.high10 = rolling_ext(lo, 10, np.min), rolling_ext(h, 10, np.max)
        close_server = b["t"] + sec
        self.close_utc = to_utc(close_server - 1) + 1
        with np.errstate(invalid="ignore"):
            touch = (lo <= ma20) & (h >= ma20)
            touched = touch | np.append(False, touch[:-1]) | np.append([False] * 2, touch[:-2])
            higher = resample(m1, HIGHER[tf])
            hdir, _, _ = canonical(higher["c"])
            # last higher bar COMPLETED at this bar's close
            idx = np.searchsorted(higher["t"] + HIGHER[tf], close_server, side="right") - 1
            mtf = np.where(idx >= 0, hdir[np.maximum(idx, 0)], 0)
            day = resample(m1, 86400)
            dsign = np.sign(day["c"] - rolling_mean(day["c"], 20))
            didx = np.searchsorted(day["t"] + 86400, close_server, side="right") - 1
            d1 = np.where(didx >= 0, dsign[np.maximum(didx, 0)], 0)
            ny = np.array([_ny_minute(int(t)) for t in self.close_utc])
            hour = (self.close_utc % 86400) / 3600
            f = {
                "NONE": np.ones(len(b), bool),
                "PULLBACK": touched & ((c - o) * d > 0),
                "BREAKOUT": np.where(d > 0, c > shift(rolling_ext(h, 20, np.max), 1),
                                     c < shift(rolling_ext(lo, 20, np.min), 1)),
                "MTF": mtf == d,
                "D1": d1 == d,
                "VOL_HIGH": self.atr > atr100,
                "VOL_LOW": self.atr <= atr100,
                "TREND": np.abs(ma20 - ma50) >= 0.5 * self.atr,
                "SESSION": (hour >= 7) & (hour < 20),
                "NEWSCLOCK": ~(((ny >= 495) & (ny < 540)) | ((ny >= 825) & (ny < 885))),
                "FRESH": np.append(0, d[:-1]) != d,
            }
        self.filters = f

    def entry_mask(self, entry: str) -> np.ndarray:
        mask = self.direction != 0
        for part in entry.split("+"):
            mask = mask & self.filters[part]
        return mask

    def geometry(self, name: str) -> tuple[np.ndarray, np.ndarray]:
        n = len(self.bars)
        if name == "FIX_BASE":
            return np.full(n, 4.0), np.full(n, 6.0)
        if name == "FIX_TF":
            s = 8.0 if self.tf == "M15" else 16.0
            return np.full(n, s), np.full(n, 1.5 * s)
        if name.startswith("ATR"):
            mult, rr = name[3:].split("_")
            s = self.atr * float(mult)
            return s, s * float(rr[:-1])
        c = self.bars["c"]
        raw = np.where(self.direction > 0, c - self.low10, self.high10 - c) + 0.25 * self.atr
        s = np.clip(raw, self.atr, 3 * self.atr)
        return s, 1.5 * s


def _ny_minute(t: int) -> int:
    x = datetime.fromtimestamp(t, UTC).astimezone(NEW_YORK)
    return x.hour * 60 + x.minute


@dataclass
class Trade:
    tf: str
    signal: int
    entry_utc: int
    direction: int
    entry: float
    stop: float
    risk: float
    exit_utc: int
    reason: str
    net: float          # USD per oz after every cost
    mfe: float
    mae: float
    vol_high: bool
    ambiguous: bool

    @property
    def r(self) -> float:
        return self.net / self.risk


def resolve(mk: Market, i: int, d: int, stop_d: float, tgt_d: float, rules: Rules, cost: Cost):
    """Walk the minute path from minute index `i` (entry at its open)."""
    m = mk.m1
    spread = m["spread"][i] * POINT * cost.spread_mult
    entry = m["o"][i] + (spread if d > 0 else 0.0) + d * cost.entry_slip
    # Levels are planned from the quote before slippage, exactly as the adapter plans them.
    quote = entry - d * cost.entry_slip
    stop, target = quote - d * stop_d, quote + d * tgt_d
    end_utc = mk.utc[i] + int(rules.hold_hours * 3600)
    best = worst = 0.0
    reason, price, j = "EOD", m["c"][-1], len(m) - 1
    amb = False
    for start in range(i, len(m), 512):
        s = slice(start, min(start + 512, len(m)))
        utc = mk.utc[s]
        sp = m["spread"][s] * POINT * cost.spread_mult if d < 0 else 0.0
        o, h, lo, c = m["o"][s] + sp, m["h"][s] + sp, m["l"][s] + sp, m["c"][s] + sp
        if rules.breakeven or rules.trail:
            hit = None
            for k in range(len(o)):
                adverse = lo[k] if d > 0 else h[k]
                if utc[k] >= end_utc:
                    hit = (k, "TIME", o[k])
                    break
                if (adverse - stop) * d <= 0:
                    fill = o[k] if (o[k] - stop) * d < 0 else stop
                    hit = (k, "SL", fill - d * cost.stop_slip)
                    break
                fav = h[k] if d > 0 else lo[k]
                if (fav - target) * d >= 0:
                    hit = (k, "TP", target)
                    break
                # Stop moves only after the bar, from its close: no intrabar hindsight.
                gain = (c[k] - entry) * d
                if rules.breakeven and gain >= stop_d:
                    stop = max(stop * d, entry * d) * d
                if rules.trail:
                    stop = max(stop * d, (c[k] - d * stop_d) * d) * d
            k = hit[0] if hit else len(o) - 1
            best = max(best, float(np.max(h[:k + 1] if d > 0 else -lo[:k + 1]) - d * entry))
            worst = min(worst, float(np.min(lo[:k + 1] if d > 0 else -h[:k + 1]) - d * entry))
            if hit:
                reason, price, j = hit[1], hit[2], start + k
                break
            continue
        adverse, fav = (lo, h) if d > 0 else (h, lo)
        sl = (adverse - stop) * d <= 0
        tp = (fav - target) * d >= 0
        tm = utc >= end_utc
        any_ = sl | tp | tm
        k = int(np.argmax(any_)) if any_.any() else len(o) - 1
        best = max(best, float(np.max(h[:k + 1] if d > 0 else -lo[:k + 1]) - d * entry))
        worst = min(worst, float(np.min(lo[:k + 1] if d > 0 else -h[:k + 1]) - d * entry))
        if any_.any():
            j = start + k
            if tm[k]:
                reason, price = "TIME", o[k]
            elif sl[k]:
                amb = bool(tp[k])
                reason = "SL"
                price = (o[k] if (o[k] - stop) * d < 0 else stop) - d * cost.stop_slip
            else:
                reason, price = "TP", target
            break
    exit_utc = int(mk.utc[j])
    entry_utc = int(mk.utc[i])
    nights = (exit_utc - ROLLOVER) // 86400 - (entry_utc - ROLLOVER) // 86400
    net = (price - entry) * d - COMMISSION - cost.swap * nights
    return entry, stop_d, exit_utc, reason, net, best, worst, amb


def jakarta_day(t: int) -> int:
    return (t + JAKARTA_OFFSET) // 86400


def weekend(t: int) -> bool:
    local = t + JAKARTA_OFFSET
    weekday = (local // 86400 + 3) % 7
    return weekday == 5 or (weekday == 6 and (local % 86400) < 5 * 3600)


def candidates(mk: Market, tf: str, entry: str, geometry: str, span: tuple[int, int]):
    fr = mk.frames[tf]
    stop, tgt = fr.geometry(geometry)
    ok = fr.entry_mask(entry) & np.isfinite(stop) & (stop > 0)
    ok &= (fr.close_utc >= span[0]) & (fr.close_utc < span[1])
    return [(int(fr.close_utc[k]), tf, int(fr.direction[k]), float(stop[k]), float(tgt[k]),
             bool(fr.filters["VOL_HIGH"][k])) for k in np.flatnonzero(ok)]


def run(mk: Market, tf: str, entry: str, geometry: str, span, rules: Rules = Rules(),
        cost: Cost = BASE, cache: dict | None = None) -> list[Trade]:
    trades: list[Trade] = []
    day, count, stops, lost, last_tp, busy = -1, 0, 0, 0.0, -10**12, -1
    open_: Trade | None = None
    for t, _, d, stop_d, tgt_d, vh in candidates(mk, tf, entry, geometry, span):
        if t < busy or weekend(t):
            continue
        if open_ is not None:
            # A day's stops/targets belong to the day the trade was opened, as in the ledger.
            if jakarta_day(open_.entry_utc) == jakarta_day(t):
                stops += open_.reason == "SL"
                lost += max(0.0, -open_.r)
                if open_.reason == "TP":
                    last_tp = open_.exit_utc
            open_ = None
        if jakarta_day(t) != day:
            day, count, stops, lost, last_tp = jakarta_day(t), 0, 0, 0.0, -10**12
        if count >= rules.max_day or t - last_tp < rules.cooldown:
            continue
        if rules.risk_limited:
            if stops > 3 or lost >= 3.0:
                continue
        elif stops > rules.reentry:
            continue
        i = bisect.bisect_left(mk.utc, t + 60 * cost.delay_minutes)
        if i >= len(mk.m1) or mk.utc[i] - t > 120 + 60 * cost.delay_minutes:
            continue
        if mk.m1["spread"][i] * POINT > MAX_SPREAD:
            continue
        key = (i, d, round(stop_d, 6), round(tgt_d, 6), rules.hold_hours, rules.breakeven,
               rules.trail, cost)
        got = cache.get(key) if cache is not None else None
        if got is None:
            got = resolve(mk, i, d, stop_d, tgt_d, rules, cost)
            if cache is not None:
                cache[key] = got
        e, risk, xt, reason, net, mfe, mae, amb = got
        tr = Trade(tf, t, int(mk.utc[i]), d, e, e - d * risk, risk, xt, reason, net, mfe, mae, vh,
                   amb)
        trades.append(tr)
        open_, busy, count = tr, xt, count + 1
    return trades


def wilson(w: int, n: int) -> tuple[float, float]:
    if not n:
        return (0.0, 1.0)
    z, p = 1.959964, w / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return (c - h, c + h)


def bootstrap(trades: list[Trade], draws: int = 5000, seed: int = 20261124):
    """95% CI of mean net R, resampling whole weeks."""
    if len(trades) < 10:
        return (float("nan"), float("nan"))
    weeks: dict[int, list[float]] = {}
    for t in trades:
        weeks.setdefault((t.entry_utc + 3 * 86400) // (7 * 86400), []).append(t.r)
    s = np.array([sum(v) for v in weeks.values()])
    n = np.array([len(v) for v in weeks.values()])
    idx = np.random.default_rng(seed).integers(0, len(s), (draws, len(s)))
    means = s[idx].sum(1) / n[idx].sum(1)
    return tuple(float(x) for x in np.quantile(means, (.025, .975)))


def stats(trades: list[Trade], ci: bool = True) -> dict:
    n = len(trades)
    if not n:
        return {"n": 0}
    r = np.array([t.r for t in trades])
    wins = int((r > 0).sum())
    curve = np.cumsum(r)
    peak = np.maximum.accumulate(np.append(0, curve))[1:]
    streak = run_ = 0
    for x in r:
        run_ = run_ + 1 if x <= 0 else 0
        streak = max(streak, run_)
    loss = -r[r <= 0].sum()
    out = {
        "n": n, "win_rate": wins / n, "win_rate_ci95": wilson(wins, n),
        "exp_r": float(r.mean()), "pf": float(r[r > 0].sum() / loss) if loss else float("inf"),
        "net_r": float(r.sum()), "max_dd_r": float((peak - curve).max()),
        "losing_streak": int(streak), "net_usd_per_oz": float(sum(t.net for t in trades)),
        "mfe_r": float(np.mean([t.mfe / t.risk for t in trades])),
        "mae_r": float(np.mean([t.mae / t.risk for t in trades])),
        "median_hold_min": float(np.median([(t.exit_utc - t.entry_utc) / 60 for t in trades])),
        "ambiguous": sum(t.ambiguous for t in trades),
        "exits": {k: sum(t.reason == k for t in trades) for k in ("TP", "SL", "TIME", "EOD")},
    }
    if ci:
        out["exp_r_ci95"] = bootstrap(trades)
    return out


def ts(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp())
