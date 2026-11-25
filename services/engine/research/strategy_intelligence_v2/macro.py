"""Point-in-time macro series: every observation carries the instant it was public.

Real and nominal yields: US Treasury daily par curves (published after the close; available here
from 18:30 New York). Dollar: the Federal Reserve H.10 broad index AS PRINTED in each weekly
release, available from 17:00 New York on the release date. Later revisions are never read.
"""

from __future__ import annotations

import csv
import hashlib
import html
import json
import re
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple

import numpy as np

from research.strategy_intelligence.signals import NEW_YORK
from research.strategy_intelligence_v2.quality import OUT

RAW = OUT / "raw"
RESULT = Path(__file__).parent / "results/macro_manifest.json"
YEARS = range(2021, 2026)


class Series(NamedTuple):
    day: np.ndarray         # observation date (days since epoch)
    available: np.ndarray   # UTC seconds
    value: np.ndarray

    def known(self, t: int) -> int:
        """How many leading observations were public at `t`."""
        return int(np.searchsorted(self.available, t, side="right"))


def ny(day: date, clock: time) -> int:
    return int(datetime.combine(day, clock, NEW_YORK).timestamp())


def epoch(day: date) -> int:
    return (day - date(1970, 1, 1)).days


def make(rows: dict[date, tuple[int, float]]) -> Series:
    days = sorted(rows)
    s = Series(np.array([epoch(d) for d in days]), np.array([rows[d][0] for d in days]),
               np.array([rows[d][1] for d in days]))
    if (np.diff(s.available) < 0).any() or (s.available < s.day * 86400).any():
        raise ValueError("availability is not ordered after the observations")
    return s


def treasury(kind: str, column: str) -> Series:
    rows = {}
    for year in YEARS:
        with open(RAW / f"daily_treasury_{kind}_curve-{year}.csv") as fh:
            for r in csv.DictReader(fh):
                if r[column] in ("", "N/A"):
                    continue
                d = datetime.strptime(r["Date"], "%m/%d/%Y").date()
                rows[d] = (ny(d, time(18, 30)), float(r[column]))
    return make(rows)


def parse_h10(text: str) -> list[float | None]:
    """The five printed values of the broad index for the previous business week."""
    flat = html.unescape(re.sub(r"<[^>]*>", " ", text))
    words = flat[flat.index("1) BROAD"):].split()[2:8]
    if not words[0].startswith("JAN"):
        raise ValueError("unexpected H.10 layout")
    return [None if w == "ND" else float(w) for w in words[1:6]]


def broad_dollar() -> Series:
    rows = {}
    for path in sorted((RAW / "h10-vintages").glob("*.htm")):
        released = datetime.strptime(path.stem, "%Y%m%d").date()
        monday = released - timedelta(days=released.weekday() + 7)
        for k, v in enumerate(parse_h10(path.read_text(errors="replace"))):
            if v is not None:
                rows.setdefault(monday + timedelta(days=k), (ny(released, time(17)), v))
    return make(rows)


def broad_latest() -> dict[int, float]:
    """Today's revised history, used only to measure how much revision the vintages avoid."""
    flat = html.unescape(re.sub(r"<[^>]*>", " ", (RAW / "h10-broad.htm").read_text()))
    found = re.findall(r"(\d{1,2}-[A-Z]{3}-\d{2})\s+([\d.]+)", flat)
    return {epoch(datetime.strptime(d.title(), "%d-%b-%y").date()): float(v) for d, v in found
            if v.replace(".", "").isdigit()}


def manifest() -> dict:
    out: dict = {"files": {}, "series": {}}
    for p in sorted(RAW.rglob("*")):
        if p.is_file() and "vintages" not in str(p):
            out["files"][p.name] = {"bytes": p.stat().st_size,
                                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    vint = sorted((RAW / "h10-vintages").glob("*.htm"))
    h = hashlib.sha256()
    for p in vint:
        h.update(p.name.encode() + p.read_bytes())
    out["h10_vintages"] = {"releases": len(vint), "first": vint[0].stem, "last": vint[-1].stem,
                           "bytes": sum(p.stat().st_size for p in vint),
                           "sha256": h.hexdigest()}
    usd = broad_dollar()
    for name, s in (("real_10y", treasury("real_yield", "10 YR")),
                    ("nominal_10y", treasury("yield", "10 Yr")), ("broad_usd_as_released", usd)):
        d = datetime.fromtimestamp
        gap = np.diff(s.day)
        lag = (s.available - s.day * 86400) / 86400
        out["series"][name] = {
            "observations": len(s.day), "first": d(int(s.day[0]) * 86400, UTC).date().isoformat(),
            "last": d(int(s.day[-1]) * 86400, UTC).date().isoformat(),
            "gaps_over_4_days": int((gap > 4).sum()),
            "publication_lag_days_min_max": [round(float(lag.min()), 2),
                                             round(float(lag.max()), 2)],
            "sha256": hashlib.sha256(np.stack([s.day, s.available,
                                               s.value]).tobytes()).hexdigest()}
    latest = broad_latest()
    diff = np.array([v - latest[int(k)] for k, v in zip(usd.day, usd.value, strict=True)
                     if int(k) in latest])
    out["broad_usd_revision"] = {"matched_days": len(diff), "max_abs_index_points": round(
        float(np.abs(diff).max()), 4), "median_abs": round(float(np.median(np.abs(diff))), 4)}
    return out


if __name__ == "__main__":
    text = json.dumps(manifest(), indent=1)
    RESULT.write_text(text + "\n")
    print(text)
