"""One unattended, idempotent shadow collection pass: `python -m research.shadow.collect`.

Reads the terminal's history files, appends what is settled, judges only through the frozen
rule, backs the ledgers up and writes a status file. Never fabricates: late, missing or
unstable data means nothing is appended and the status says why. It can open no socket and
start no process (the installed job also runs under a sandbox that denies both).
"""

from __future__ import annotations

import fcntl
import json
import os
import resource
import shutil
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from research.adaptive_mvp import data, sim
from research.shadow import freeze, run

# The terminal rewrites a day until it is complete, so younger bars are not judged.
HOLD = timedelta(hours=24)
# An unexplained hole may still be filled; until this age nothing after it is judged.
GAP_HOLD = timedelta(days=7)
STALE_AFTER = timedelta(hours=36)  # market-open hours, weekends excluded
KEEP_BACKUPS = 30
EXPECTED_SERVER, EXPECTED_SYMBOL = "Monex-Demo", "XAUUSD.m"
ATTENTION = {"STALE_DATA", "SOURCE_MISSING", "SOURCE_MISMATCH", "SOURCE_UNSTABLE",
             "DATA_GAP_HOLD", "REVISED", "ERROR"}


# Closures of Monex-Demo XAUUSD.m only, [start, end) UTC, never overlapping the weekend. Each is a
# dated entry with its evidence; nothing guesses holidays, so any other hole still holds.
# US Thanksgiving 2026 early closes: the broker's own server history (re-synced after the
# terminal's reconnect) has no bars 19:30-23:00 Thu and none after 19:45 Fri, the same shape
# as its 2024 and 2025 history; the terminal was connected at 19:29 Thu (lost 21:44).
KNOWN_CLOSURES = (
    ("2026-11-26T19:30:00+00:00", "2026-11-26T23:00:00+00:00"),
    ("2026-11-27T19:45:00+00:00", "2026-11-27T22:00:00+00:00"),
)
CLOSED = [(int(datetime.fromisoformat(a).timestamp()), int(datetime.fromisoformat(b).timestamp()))
          for a, b in KNOWN_CLOSURES]


def market_open_seconds(a: int, b: int) -> int:
    """Seconds from `a` to `b` outside the weekend closure (Fri 22:00 - Sun 23:00 UTC) and the
    dated broker closures above."""
    total, t = 0, a
    while t < b:
        step = min(b, (t // 3600 + 1) * 3600)
        when = datetime.fromtimestamp(t, UTC)
        closed = (when.weekday() == 5 or (when.weekday() == 4 and when.hour >= 22)
                  or (when.weekday() == 6 and when.hour < 23))
        total += 0 if closed else step - t
        t = step
    return total - sum(max(0, min(b, z) - max(a, s)) for s, z in CLOSED)


def gaps(utc: np.ndarray, since: int) -> list[tuple[int, int]]:
    """Holes over 30 market-open minutes that the daily one-hour break does not explain."""
    out = []
    for k in np.flatnonzero(np.diff(utc) > 1800):
        a, b = int(utc[k]), int(utc[k + 1])
        hour = datetime.fromtimestamp(a + 60, UTC).hour
        daily = b - a <= 75 * 60 and hour in (21, 22)
        # A weekend hole still has to open and close within the usual hour.
        if a >= since and not daily and market_open_seconds(a, b) > 75 * 60:
            out.append((a, b))
    return out


def identity(path: Path) -> tuple[str, str, str]:
    """(server folder, symbol, kind) of one terminal history file, from its own header."""
    with path.open("rb") as f:
        head = f.read(0xE4)
    if len(head) < 0xE4:
        raise ValueError("history file has no header")

    def text(a, b):
        return head[a:b].decode("utf-16-le").split("\0")[0]
    return path.parents[2].name, text(0xA4, 0xE4), text(0x84, 0xA4)


def stable_bars(forward_from: int, now: datetime):
    """(bars, None) or (None, reason). A file that changes while read is not used."""
    def signature():
        return [(p.name, p.stat().st_mtime_ns, p.stat().st_size)
                for p in sorted(data.SOURCE.glob("*.hcc"))]
    try:
        before = signature()
        if not any(name == f"{now.year}.hcc" for name, _, _ in before) and now.timetuple(
                ).tm_yday > 5:
            return None, "SOURCE_MISSING"
        if any(identity(p) != (EXPECTED_SERVER, EXPECTED_SYMBOL, "History")
               for p in data.SOURCE.glob("*.hcc")):
            return None, "SOURCE_MISMATCH"
        m1 = run.bars(forward_from, now)
        if signature() != before:
            return None, "SOURCE_UNSTABLE"
    except (OSError, ValueError):  # unreadable or undecodable: nothing is used
        return None, "SOURCE_MISSING"
    return (m1, None) if len(m1) else (None, "SOURCE_MISSING")


def write_private(path: Path, text: str) -> None:
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def heads(specs: list[dict], root: Path) -> dict:
    out = {}
    for spec in specs:
        rows = run.read(root / f"{spec['id']}.ndjson")
        run.verdict(spec, root, rows)
        out[spec["id"]] = {"rows": len(rows), "head": rows[-1]["hash"] if rows else run.GENESIS}
    return out


def check_pins(specs: list[dict], root: Path, previous: dict) -> None:
    """Every row seen by an earlier pass is still there, in place."""
    for cid, pin in previous.items():
        rows = run.read(root / f"{cid}.ndjson")
        n = pin["rows"]
        if len(rows) < n or (n and rows[n - 1]["hash"] != pin["head"]):
            raise run.Revised(f"{cid}: rows recorded by an earlier pass are missing or changed")


def drop_torn_tail(root: Path) -> list[str]:
    """Remove an unterminated last line left by a crash mid-write. It was never a record;
    the pins still refuse the loss of any line an earlier pass completed."""
    repaired = []
    for path in root.glob("*.ndjson"):
        blob = path.read_bytes()
        if blob and not blob.endswith(b"\n"):
            with path.open("r+b") as f:
                f.truncate(blob.rfind(b"\n") + 1)
                f.flush()
                os.fsync(f.fileno())
            repaired.append(path.name)
    return repaired


def backup(root: Path, now: datetime) -> str | None:
    """A private dated copy of every ledger and verdict, only when something changed."""
    base = root / "backups"
    base.mkdir(mode=0o700, exist_ok=True)
    files = sorted([*root.glob("*.ndjson"), *root.glob("*.verdict.json")])
    if not files:
        return None
    kept = sorted(p for p in base.iterdir() if p.is_dir())
    if kept and all((kept[-1] / f.name).exists() and
                    (kept[-1] / f.name).read_bytes() == f.read_bytes() for f in files):
        return kept[-1].name
    target = base / now.strftime("%Y%m%dT%H%M%SZ")
    target.mkdir(mode=0o700)
    for f in files:
        shutil.copyfile(f, target / f.name)
        (target / f.name).chmod(0o400)
        if (target / f.name).read_bytes() != f.read_bytes():
            raise OSError(f"backup of {f.name} differs")
    for old in kept[:max(0, len(kept) + 1 - KEEP_BACKUPS)]:
        shutil.rmtree(old)
    return target.name


def collect(now: datetime | None = None, root: Path | None = None,
            specs: list[dict] | None = None) -> dict:
    os.umask(0o077)
    now, root = now or datetime.now(UTC), root or run.LEDGERS
    started = time.monotonic()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    root.chmod(0o700)
    status_path = root / "status.json"
    with (root / "collector.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"state": "ALREADY_RUNNING"}
        old = json.loads(status_path.read_text()) if status_path.exists() else {}
        status = {"class": run.CLASS, "at_utc": now.isoformat(), "state": "OK", "detail": "",
                  "last_ok_utc": old.get("last_ok_utc"), "heads": old.get("heads", {}),
                  "gaps": [], "results": {}, "backup": old.get("backup")}
        try:
            specs = specs if specs is not None else [
                freeze.load(p.stem) for p in sorted(freeze.DIR.glob("*.json"))]
            status["torn_tail_removed"] = drop_torn_tail(root)
            check_pins(specs, root, status["heads"])
            opens = min(sim.ts(s["forward_from"]) for s in specs)
            m1, problem = stable_bars(opens, now)
            if problem:
                status["state"] = problem
            else:
                utc = data.to_utc(m1["t"])
                newest = int(utc[-1])
                status["source"] = {"server": EXPECTED_SERVER, "symbol": EXPECTED_SYMBOL,
                                    "path": str(data.SOURCE)}
                status["data_through_utc"] = datetime.fromtimestamp(newest, UTC).isoformat()
                stale = market_open_seconds(newest, int(now.timestamp()))
                status["market_hours_behind"] = round(stale / 3600, 1)
                holes = gaps(utc, opens)
                status["gaps"] = [[datetime.fromtimestamp(x, UTC).isoformat() for x in g]
                                  for g in holes]
                cutoff = int((now - HOLD).timestamp())
                recent = [a for a, b in holes if b > (now - GAP_HOLD).timestamp()]
                if recent:
                    cutoff = min(cutoff, min(recent))
                m1 = m1[utc <= cutoff]
                if now.timestamp() < opens:
                    status["state"] = "NOT_OPEN"
                else:
                    # A holding or stale pass still appends what is already settled.
                    if len(m1) and int(data.to_utc(m1["t"])[-1]) >= opens:
                        for spec in specs:
                            status["results"][spec["id"]] = run.append(spec, m1, now, root)
                        for spec in specs:
                            if spec.get("control"):
                                control = next(s for s in specs if s["id"] == spec["control"])
                                status["results"][spec["id"]]["decision"] = run.decide(
                                    spec, control, m1, now, root)["decision"]
                    if recent:
                        status["state"] = "DATA_GAP_HOLD"
                    if stale > STALE_AFTER.total_seconds():
                        status["state"] = "STALE_DATA"
            status["heads"] = heads(specs, root)
            status["backup"] = backup(root, now)
        except run.Revised as exc:
            status.update(state="REVISED", detail=str(exc))
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - recorded for the owner
            status.update(state="ERROR", detail=f"{type(exc).__name__}: {exc}"[:300])
        if status["state"] in ("OK", "NOT_OPEN"):
            status["last_ok_utc"] = now.isoformat()
        status["needs_attention"] = status["state"] in ATTENTION
        status["resources"] = {
            "seconds": round(time.monotonic() - started, 2),
            "cpu_seconds": round(sum(resource.getrusage(resource.RUSAGE_SELF)[:2]), 2),
            "peak_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 1),
            "ledger_bytes": sum(f.stat().st_size for f in root.glob("*.ndjson"))}
        write_private(status_path, json.dumps(status, indent=1, default=float) + "\n")
        return status


def main() -> int:
    status = collect()
    print(json.dumps(status, default=float))
    return 2 if status.get("needs_attention") else 0


if __name__ == "__main__":
    sys.exit(main())
