"""Dataset validation, quarantine and cross-feed recovery for gold M1. Originals are read-only."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from research.adaptive_mvp import data

OUT = Path.home() / "VSignal-data/strategy-intelligence-v2"
A10 = Path.home() / "VSignal-data/a10/historical-dataset-v0.2-cross-assets"
RESULT = Path(__file__).parent / "results/data_quality.json"
DAY = 86400
MIN_BARS_PER_DAY = 100          # an M1 trading day has ~1380; holidays in this feed still > 500
YEARS = (2022, 2023, 2024, 2025, 2026)


def day_of(t) -> str:
    return datetime.fromtimestamp(int(t), UTC).strftime("%Y-%m-%d")


def sha(x) -> str:
    return hashlib.sha256(x if isinstance(x, bytes) else np.ascontiguousarray(x).tobytes()
                          ).hexdigest()


def validate(b: np.ndarray, step: int = 60) -> dict:
    """Findings by rule. `blocking` rules make the rows unusable; the rest are coverage facts."""
    t = b["t"]
    diff = np.diff(t)
    day, n = np.unique(t // DAY, return_counts=True)
    sparse = day[n < MIN_BARS_PER_DAY] if step == 60 else day[:0]
    hi, lo = np.maximum(b["o"], b["c"]), np.minimum(b["o"], b["c"])
    ret = np.abs(np.diff(b["c"])) / b["c"][:-1]
    weekday = (t // DAY + 3) % 7
    blocking = {
        "not_increasing_or_duplicate": int((diff <= 0).sum()),
        "off_grid_timestamp": int((t % step != 0).sum()),
        "ohlc_inconsistent": int(((b["h"] < hi) | (b["l"] > lo) | (b["l"] <= 0)).sum()),
        "not_finite": int((~np.isfinite(np.stack([b[k] for k in "ohlc"])).all(0)).sum()),
        "zero_or_negative_spread": int((b["spread"] <= 0).sum()),
        "wrong_timeframe_days": int(len(sparse)),
        "wrong_timeframe_rows": int(np.isin(t // DAY, sparse).sum()),
    }
    gaps = diff[diff > step]
    return {"rows": len(b), "first": day_of(t[0]), "last": day_of(t[-1]),
            "blocking": blocking, "ok": not any(blocking.values()),
            "trading_days": int(len(day)),
            "coverage": {"median_bars_per_day": float(np.median(n)),
                         "gaps_2_to_5_min": int((gaps <= 300).sum()),
                         "gaps_6_to_50_min": int(((gaps > 300) & (gaps < 3000)).sum()),
                         "gaps_50_to_130_min_daily_break": int(
                             ((gaps >= 3000) & (gaps < 7800)).sum()),
                         "gaps_over_130_min": int((gaps >= 7800).sum()),
                         "weekend_server_rows": int((weekday >= 5).sum()),
                         "one_bar_moves_over_2pct": int((ret > .02).sum())},
            "wrong_timeframe_interval": [day_of(sparse[0] * DAY), day_of(sparse[-1] * DAY)]
            if len(sparse) else None}


def aggregation_mismatch(m1: np.ndarray, h1: dict[int, tuple]) -> dict:
    """M1 resampled to H1 against an independent H1 reference (key = UTC open)."""
    r = data.resample(m1, 3600)
    u = data.to_utc(r["t"])
    d = np.array([[x["h"] - h1[int(k)][0], x["l"] - h1[int(k)][1], x["c"] - h1[int(k)][2]]
                  for x, k in zip(r, u, strict=True) if int(k) in h1])
    return {"hours": len(d), "median_abs_hlc": np.median(np.abs(d), 0).round(3).tolist(),
            "p99_abs_hlc": np.quantile(np.abs(d), .99, axis=0).round(3).tolist()}


def bad_days(b: np.ndarray) -> np.ndarray:
    day, n = np.unique(b["t"] // DAY, return_counts=True)
    return np.isin(b["t"] // DAY, day[n < MIN_BARS_PER_DAY])


def segments(b: np.ndarray) -> list[np.ndarray]:
    """Clean runs; a quarantined interval always ends one segment and starts another."""
    b = b[(b["spread"] > 0) | bad_days(b)]      # isolated rows without a spread are dropped
    bad = bad_days(b)
    cuts = np.flatnonzero(np.diff(bad.astype(int)) != 0) + 1
    return [p for p in np.split(b, cuts) if not bad_days(p).any()]


def a10_xau(tf: str, first: str = "", last: str = "9") -> np.ndarray:
    """Sealed vendor bars in UTC; refuses rows outside the sealed format."""
    path = A10 / f"series/XAUUSD/{tf}/bars.ndjson"
    rows = []
    with open(path) as fh:
        for line in fh:
            r = json.loads(line)
            if first <= r["key"][:10] <= last:
                rows.append((int(datetime.fromisoformat(r["key"]).timestamp()),
                             *(float(r[k]) for k in ("open", "high", "low", "close")), 0, 0, 0))
    return np.array(rows, data.DTYPE)


def recover(b: np.ndarray) -> tuple[np.ndarray, dict]:
    """Replace quarantined rows by the sealed A10 vendor's own M1 observations.

    Prices are real minutes of another feed, shifted by the constant feed offset measured on
    the clean days around the interval. Spread has NO observation there: it is MODELLED as the
    broker's p95 for that server hour in the surrounding clean days. Sensitivity use only.
    """
    bad = bad_days(b)
    lo, hi = b["t"][bad].min() // DAY * DAY, b["t"][bad].max() // DAY * DAY + DAY
    near = ~bad & (b["t"] >= lo - 60 * DAY) & (b["t"] < hi + 60 * DAY)
    v = a10_xau("M1", day_of(lo - 61 * DAY), day_of(hi + 61 * DAY))
    # UTC -> server through the same verified clock rule (server = New York + 7 h).
    guess = v["t"] + 2 * 3600
    v["t"] = v["t"] + np.array([data.server_offset(int(x) // DAY * DAY + 43200)
                                for x in np.unique(guess // DAY) * DAY])[
        np.unique(guess // DAY, return_inverse=True)[1]]
    _, i, j = np.intersect1d(b["t"][near], v["t"], return_indices=True)
    x, y = b[near][i], v[j]
    offset = float(np.median(x["c"] - y["c"]))
    resid = np.abs(x["c"] - y["c"] - offset)
    step = np.diff(x["t"]) == 60
    use = v[(v["t"] >= lo) & (v["t"] < hi)].copy()
    for k in "ohlc":
        use[k] = np.round(use[k] + offset, 2)
    use["h"] = np.maximum(use["h"], np.maximum(use["o"], use["c"]))
    use["l"] = np.minimum(use["l"], np.minimum(use["o"], use["c"]))
    hour = b["t"][near] % DAY // 3600
    table = {h: int(np.ceil(np.quantile(b["spread"][near][hour == h], .95)))
             for h in np.unique(hour)}
    use = use[np.isin(use["t"] % DAY // 3600, list(table))]
    use["spread"] = [table[h] for h in use["t"] % DAY // 3600]
    day, n = np.unique(use["t"] // DAY, return_counts=True)
    use = use[np.isin(use["t"] // DAY, day[n >= MIN_BARS_PER_DAY])]
    broker_days = set((b["t"][bad] // DAY).tolist())
    use = use[np.isin(use["t"] // DAY, list(broker_days))]
    # The defective rows are genuine broker H1 bars: an independent check of the recovery.
    h = data.resample(use, 3600)
    ref = {int(r["t"]): r for r in b[bad]}
    d = np.array([[r[k] - ref[int(r["t"])][k] for k in "hlc"] for r in h if int(r["t"]) in ref])
    info = {"class": "CROSS_FEED_RECOVERED prices, MODELLED spread; sensitivity only",
            "source": "A10 sealed XAUUSD M1 (Twelve Data)", "rows": len(use),
            "days": int(len(np.unique(use["t"] // DAY))), "broker_days": len(broker_days),
            "offset_usd": round(offset, 4), "overlap_minutes": len(i),
            "overlap_close_abs_residual_p50_p95_p99": np.quantile(
                resid, (.5, .95, .99)).round(3).tolist(),
            "overlap_minute_return_correlation": round(float(np.corrcoef(
                np.diff(x["c"])[step], np.diff(y["c"])[step])[0, 1]), 4),
            "against_broker_h1_hlc": {"hours": len(d), "median_abs": np.median(
                np.abs(d), 0).round(3).tolist(), "p95_abs": np.quantile(
                    np.abs(d), .95, axis=0).round(3).tolist()},
            "modelled_spread_points_by_server_hour": {int(k): x for k, x in table.items()}}
    out = np.concatenate([b[~bad & (b["spread"] > 0)], use])
    return out[np.argsort(out["t"], kind="stable")], info


def build() -> dict:
    report: dict = {"rule": {"min_bars_per_day": MIN_BARS_PER_DAY}, "original": {}}
    for y in YEARS:
        report["original"][str(y)] = validate(data.load((y,)))
    b = data.load((2022, 2023, 2024, 2025))
    h1 = {int(r["t"]): (r["h"], r["l"], r["c"]) for r in a10_xau("H1")}
    segs = segments(b)
    rec, info = recover(b)
    sets = {"quarantined-v2": segs, "recovered-sensitivity-v2": [rec]}
    report["clean"] = {}
    for name, parts in sets.items():
        (OUT / name).mkdir(parents=True, exist_ok=True)
        entry = {"segments": []}
        for k, p in enumerate(parts):
            np.save(OUT / name / f"segment-{k}.npy", p)
            entry["segments"].append({"sha256": sha(p), **validate(p)})
        report["clean"][name] = entry
    report["recovery"] = info
    report["aggregation_vs_a10_h1"] = {
        "original_clean_rows": [aggregation_mismatch(s, h1) for s in segs if s["t"][0] <
                                int(datetime(2024, 12, 1, tzinfo=UTC).timestamp())]}
    report["a10_xau_m1"] = {k: v for k, v in validate(a10_xau("M1")).items()}
    report["a10_note"] = ("vendor rows carry no spread, so zero_or_negative_spread is expected "
                          "there; days are UTC, so Sunday evenings are short trading days")
    report["source_digests"] = {str(y): json.loads((data.OUT / "manifest.json").read_text())[
        "files"][str(y)]["decoded_sha256"] for y in YEARS}
    return report


def load(name: str) -> list[np.ndarray]:
    """Digest-checked segments of a cleaned dataset."""
    meta = json.loads(RESULT.read_text())["clean"][name]["segments"]
    parts = [np.load(OUT / name / f"segment-{k}.npy") for k in range(len(meta))]
    if [sha(p) for p in parts] != [m["sha256"] for m in meta]:
        raise SystemExit(f"{name}: data does not match its manifest")
    return parts


if __name__ == "__main__":
    text = json.dumps(build(), indent=1)
    RESULT.write_text(text + "\n")
    print(text)
