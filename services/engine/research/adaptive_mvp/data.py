"""Broker M1 history (Monex-Demo XAUUSD.m, bid OHLC + spread), decoded read-only.

Source: the local MT5 terminal's own yearly `.hcc` files. They are never opened for
writing. Decoded arrays live outside Git under ~/VSignal-data/adaptive-mvp. Times
are broker server time; `to_utc` applies the EET/EEST rule verified in `verify_clock`.
"""

from __future__ import annotations

import hashlib
import json
import struct
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

SOURCE = Path.home() / (
    "Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/"
    "MetaTrader 5/Bases/Monex-Demo/history/XAUUSD.m")
OUT = Path.home() / "VSignal-data/adaptive-mvp"
REFERENCE = Path.home() / (
    "VSignal-data/a10/historical-dataset-v0.2-cross-assets/series/XAUUSD/H1/bars.ndjson")
DTYPE = np.dtype([("t", "<i8"), ("o", "<f8"), ("h", "<f8"), ("l", "<f8"), ("c", "<f8"),
                  ("tv", "<i8"), ("spread", "<i4"), ("rv", "<i8")])
# MT5 "US-DST" EET servers (GMT+2 in US winter, GMT+3 in US summer), verified below.
NEW_YORK = ZoneInfo("America/New_York")
YEARS = (2022, 2023, 2024, 2025, 2026)
HOLDOUT_YEAR = 2026
# The live 2026 file keeps growing; a fixed bound keeps the decode reproducible.
END_SERVER = int(datetime(2026, 11, 21, tzinfo=UTC).timestamp())


def decode(path: Path) -> np.ndarray:
    blob = path.read_bytes()
    parts, pos = [], 0xE4
    end = len(blob)
    while pos + 18 <= end:
        _, count, _, _, size, offset = struct.unpack_from("<HHIHII", blob, pos)
        if not count or offset <= pos or offset + size > len(blob) or size != 189 + 60 * count:
            break
        end = min(end, offset)  # the index ends where the first block begins
        parts.append(np.frombuffer(blob, DTYPE, count, offset + 189))
        pos += 18
    bars = np.concatenate(parts)
    bars = bars[np.argsort(bars["t"], kind="stable")]
    # Keep the last block written for a minute, as the terminal does.
    keep = np.append(bars["t"][1:] != bars["t"][:-1], True)
    return bars[keep]


def valid(bars: np.ndarray) -> np.ndarray:
    return ((bars["l"] > 0) & (bars["h"] >= np.maximum(bars["o"], bars["c"]))
            & (bars["l"] <= np.minimum(bars["o"], bars["c"])) & (bars["spread"] >= 0)
            & (bars["t"] % 60 == 0))


def server_offset(t_server: int) -> int:
    """Seconds server is ahead of UTC: New York offset + 7 h."""
    utc = datetime.fromtimestamp(t_server, UTC) - timedelta(hours=2)
    return int(utc.astimezone(NEW_YORK).utcoffset().total_seconds()) + 7 * 3600


def to_utc(t: np.ndarray) -> np.ndarray:
    days, inverse = np.unique(t // 86400, return_inverse=True)
    offsets = np.array([server_offset(int(d) * 86400 + 43200) for d in days], dtype=np.int64)
    return t - offsets[inverse]


def resample(bars: np.ndarray, seconds: int) -> np.ndarray:
    """Closed OHLC bars; `spread` is the spread of the first minute (the fill minute)."""
    key = bars["t"] // seconds
    start = np.flatnonzero(np.append(True, key[1:] != key[:-1]))
    stop = np.append(start[1:], len(bars))
    out = np.zeros(len(start), DTYPE)
    out["t"] = key[start] * seconds
    out["o"], out["c"] = bars["o"][start], bars["c"][stop - 1]
    out["h"] = np.maximum.reduceat(bars["h"], start)
    out["l"] = np.minimum.reduceat(bars["l"], start)
    out["tv"] = np.add.reduceat(bars["tv"], start)
    out["spread"] = bars["spread"][start]
    return out


def materialize() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"symbol": "XAUUSD.m", "server": "Monex-Demo", "kind": "bid OHLC + spread points",
                "end_server_exclusive": END_SERVER, "files": {}}
    for year in YEARS:
        source = SOURCE / f"{year}.hcc"
        bars = decode(source)
        raw = len(bars)
        bars = bars[valid(bars) & (bars["t"] < END_SERVER)]
        np.save(OUT / f"m1-{year}.npy", bars)
        manifest["files"][str(year)] = {
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "decoded_sha256": hashlib.sha256(bars.tobytes()).hexdigest(),
            "bars": len(bars), "dropped": raw - len(bars),
            "first": int(bars["t"][0]), "last": int(bars["t"][-1]),
            "spread_points_quantiles": [int(x) for x in np.quantile(
                bars["spread"], (0, .05, .5, .95, 1))]}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def load(years: tuple[int, ...]) -> np.ndarray:
    """Digest-checked M1 bars. The holdout year is only readable via `holdout.py`."""
    manifest = json.loads((OUT / "manifest.json").read_text())
    parts = []
    for year in years:
        bars = np.load(OUT / f"m1-{year}.npy")
        if hashlib.sha256(bars.tobytes()).hexdigest() != (
                manifest["files"][str(year)]["decoded_sha256"]):
            raise SystemExit(f"{year}: decoded data does not match the manifest")
        parts.append(bars)
    return np.concatenate(parts)


def verify_clock(bars: np.ndarray) -> list[dict]:
    """Compare broker H1 closes with the sealed UTC reference, month by month."""
    ref = {}
    for line in REFERENCE.read_text().splitlines():
        row = json.loads(line)
        ref[int(datetime.fromisoformat(row["key"].replace("Z", "+00:00")).timestamp())] = float(
            row["close"])
    h1 = resample(bars, 3600)
    utc = to_utc(h1["t"])
    months = np.array([datetime.fromtimestamp(int(x), UTC).strftime("%Y-%m") for x in utc])
    rows = []
    for month in np.unique(months):
        m = months == month
        best = {}
        for shift in (-2, -1, 0, 1, 2):
            diff = [abs(ref[int(u) + shift * 3600] - c) for u, c in zip(
                utc[m], h1["c"][m], strict=True) if int(u) + shift * 3600 in ref]
            best[shift] = float(np.median(diff)) if len(diff) > 100 else None
        rows.append({"month": str(month), "median_abs_diff_by_shift_h": best})
    return rows


if __name__ == "__main__":
    print(json.dumps(materialize(), indent=1))
    for row in verify_clock(load((2022, 2023, 2024))):
        print(row)
