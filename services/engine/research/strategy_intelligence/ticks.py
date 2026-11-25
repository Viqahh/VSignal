"""Broker tick history (bid/ask, ms), decoded read-only, and measured execution costs.

`.tkc` files hold one block per day; a block holds one or more segments, each a table of
zlib columns: 1 = ms timestamp (deltas), 2 = bid, 4 = ask, 64 = flags. All available ticks
fall in 2026, so they describe spread and latency only. No signal, strategy or return is
computed from them.
"""

from __future__ import annotations

import hashlib
import json
import zlib
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from research.adaptive_mvp import data

NAMES = ("202608.tkc", "202610.tkc")
DEFAULT = data.SOURCE.parents[1] / "ticks/XAUUSD.m"
ISOLATED = Path.home() / ("Library/Application Support/VSignal-MT5-Demo-Offline/terminal/bases/"
                          "Monex-Demo/ticks/XAUUSD.m/202611.tkc")
RESULT = Path(__file__).parent / "results/execution_costs.json"
KIND_TIME, KIND_BID, KIND_ASK = 1, 2, 4


def columns(blob: bytes, pos: int):
    """Segments in file order: seven consecutive zlib payloads each."""
    found: dict[int, bytes] = {}
    while pos < len(blob):
        pos = blob.find(b"\x78\x9c", pos)
        if pos < 0:
            return
        z = zlib.decompressobj()
        try:
            raw = z.decompress(blob[pos:])
        except zlib.error:
            pos += 1
            continue
        if not z.eof or len(raw) < 8:
            pos += 1
            continue
        found[len(found)] = raw
        pos = len(blob) - len(z.unused_data)
        # Stored order is time, zero, flags, bid, ask, volume, extra.
        if len(found) == 7:
            yield {KIND_TIME: found[0], KIND_BID: found[3], KIND_ASK: found[4]}
            found = {}


def carry(x: np.ndarray) -> np.ndarray:
    """A zero means "this side did not change in this tick": repeat its last quote."""
    last = np.maximum.accumulate(np.where(x > 0, np.arange(len(x)), 0))
    return x[last]


def decode(path: Path) -> np.ndarray:
    """Columns `ms` (server time), `bid`, `ask`; refuses anything that is not plainly a quote."""
    parts = []
    for seg in columns(path.read_bytes(), 17884):
        ms = np.cumsum(np.frombuffer(seg[KIND_TIME], "<i8"))
        bid, ask = (np.frombuffer(seg[k], "<f8") for k in (KIND_BID, KIND_ASK))
        if not len(ms) == len(bid) == len(ask):
            raise ValueError("column lengths differ")
        parts.append(np.rec.fromarrays([ms, bid, ask], names="ms,bid,ask"))
    out = np.concatenate(parts)
    out["bid"], out["ask"] = carry(out["bid"]), carry(out["ask"])
    if (np.diff(out["ms"]) < 0).any() or not ((out["bid"] > 500) & (out["ask"] > 500)).all():
        raise ValueError("decoded ticks are not ordered quotes")
    return out


def q(x, points=(.05, .25, .5, .75, .95, .99)):
    return {f"p{int(p * 100)}": round(float(np.quantile(x, p)), 4) for p in points}


def main() -> None:
    out: dict = {"class": "MEASURED broker ticks (Monex-Demo XAUUSD.m, 2026); not outcomes",
                 "files": {}}
    all_ = []
    for path in [DEFAULT / n for n in NAMES] + [ISOLATED]:
        t = decode(path)
        utc = data.to_utc(t["ms"] // 1000)
        days = sorted({datetime.fromtimestamp(int(x), UTC).strftime("%Y-%m-%d")
                       for x in np.unique(utc // 86400) * 86400})
        out["files"][path.name] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                   "ticks": len(t), "utc_days": days}
        all_.append((t, utc))
    t = np.concatenate([x for x, _ in all_])
    utc = np.concatenate([x for _, x in all_])
    spread = t["ask"] - t["bid"]
    good = spread > 0
    out["invalid_spread_ticks"] = int((~good).sum())
    hour = (utc % 86400) // 3600
    out["tick_count"] = len(t)
    out["spread_all"] = q(spread[good])
    out["spread_share_le"] = {str(x): round(float((spread[good] <= x + 1e-9).mean()), 4)
                              for x in (.2, .25, .3, .4, .5)}
    out["spread_by_utc_hour"] = {int(h): {"n": int((hour == h).sum()),
                                         **q(spread[good & (hour == h)], (.5, .95))}
                                 for h in np.unique(hour[good])}
    # Quotes at completed-bar boundaries, the moments entries would be made.
    frames = {}
    for tf, sec in (("M15", 900), ("H1", 3600)):
        rows = []
        for x, u in all_:
            b = np.arange(u[0] // sec + 1, u[-1] // sec + 1) * sec
            ms = u * 1000 + x["ms"] % 1000
            for close in b:
                i = int(np.searchsorted(ms, close * 1000))
                if i == 0 or i >= len(ms) or ms[i] - close * 1000 > 5000:
                    continue
                row = {"spread": float(x["ask"][i] - x["bid"][i]), "first_tick_ms":
                       float(ms[i] - close * 1000)}
                for s in (1, 3, 6, 11, 30, 60):
                    j = int(np.searchsorted(ms, close * 1000 + s * 1000, side="right")) - 1
                    row[f"move_{s}s"] = abs(float(x["bid"][j] - x["bid"][i]))
                rows.append(row)
        frames[tf] = {"boundaries": len(rows)} | {
            name: q([r[name] for r in rows], (.5, .75, .95)) for name in rows[0]}
    out["at_bar_close"] = frames
    # The spread stored on M1 bars (what every historical simulation used) against ticks.
    bars = np.load(data.OUT / "m1-2026.npy")[["t", "spread"]]
    minute = t["ms"] // 60000 * 60
    first = np.flatnonzero(np.append(True, minute[1:] != minute[:-1]))
    tick = {int(minute[i]): (float(spread[i]), float(np.median(spread[i:j]))) for i, j in
            zip(first, np.append(first[1:], len(t)), strict=True)}
    pair = np.array([(s * .01, *tick[int(m)]) for m, s in bars.tolist() if int(m) in tick])
    out["bar_spread_vs_ticks"] = {
        "minutes": len(pair), "bar_median": round(float(np.median(pair[:, 0])), 4),
        "first_tick_median": round(float(np.median(pair[:, 1])), 4),
        "minute_median": round(float(np.median(pair[:, 2])), 4),
        "first_tick_minus_bar": q(pair[:, 1] - pair[:, 0], (.05, .5, .95))}
    out["demo_execution"] = {
        "class": "MEASURED MT5 Demo fills recorded in docs; far too few for inference",
        "entries": 2, "entry_slippage_adverse": [0.31, 0.31], "stop_slippage_adverse": [0.19, .04],
        "decision_to_fill_s": [11, 6], "broker_match_ms": [37, 23],
        "commission_per_oz_round_trip": 0.10, "swap": "never observed"}
    RESULT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
