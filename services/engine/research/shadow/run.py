"""Append forward records for frozen candidates: `python -m research.shadow.run [ID ...]`.

Read-only on the terminal's history; needs no engine, account, grant or network. The
ledger is append-only and hash-chained, one file per candidate, kept outside Git under
~/VSignal-data/shadow. `--report` prints results; `--verify` checks the chain only.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from research.adaptive_mvp import data, sim
from research.shadow import engine, freeze

CLASS = "SHADOW_FORWARD"  # never HISTORICAL, SIMULATED or MT5_DEMO
LEDGERS = Path.home() / "VSignal-data/shadow"
WARMUP = timedelta(days=90)
GENESIS = "0" * 64


class Revised(RuntimeError):
    """A bar already judged now reads differently. Nothing is appended."""


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=float)


def read(path: Path) -> list[dict]:
    """The ledger, refused if any line was changed, removed from the middle or reordered."""
    rows, prev = [], GENESIS
    for n, line in enumerate(path.read_text().splitlines() if path.exists() else []):
        row = json.loads(line)
        body = {k: v for k, v in row.items() if k != "hash"}
        if (row["seq"] != n or row["prev"] != prev or row["hash"] != hashlib.sha256(
                canonical(body).encode()).hexdigest()):
            raise Revised(f"{path.name}: line {n} fails its hash chain")
        rows.append(row)
        prev = row["hash"]
    return rows


def bars(forward_from: int, now: datetime) -> np.ndarray:
    first = datetime.fromtimestamp(forward_from, UTC) - WARMUP
    parts = [data.decode(data.SOURCE / f"{y}.hcc") for y in range(first.year, now.year + 1)
             if (data.SOURCE / f"{y}.hcc").exists()]
    m1 = np.concatenate(parts)
    m1 = m1[data.valid(m1) & (m1["t"] >= int(first.timestamp()))]
    return m1[data.to_utc(m1["t"]) <= int(now.timestamp())]


def append(spec: dict, m1: np.ndarray, now: datetime, root: Path = LEDGERS) -> dict:
    """Evaluate and append what is new. Earlier records must reproduce exactly."""
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{spec['id']}.ndjson"
    mk = sim.Market(m1)
    start = sim.ts(spec["forward_from"])
    span = (start, int(now.timestamp()))
    with path.open("a") as out:
        fcntl.flock(out, fcntl.LOCK_EX)
        old = read(path)
        if old and old[0]["candidate_sha256"] != spec["candidate_sha256"]:
            raise Revised(f"{spec['id']}: ledger belongs to another frozen definition")
        fresh = engine.evaluate(mk, spec, span)
        shared = min(len(old), len(fresh))
        for a, b in zip(old[:shared], fresh[:shared], strict=True):
            if canonical(a["record"]) != canonical(b):
                raise Revised(f"{spec['id']}: record {a['seq']} changed after it was written")
        if len(fresh) < len(old):
            raise Revised(f"{spec['id']}: history no longer covers the recorded period")
        prev = old[-1]["hash"] if old else GENESIS
        through = int(mk.utc[-1])
        for seq, record in enumerate(fresh[len(old):], len(old)):
            body = {"seq": seq, "class": CLASS, "candidate": spec["id"],
                    "candidate_sha256": spec["candidate_sha256"],
                    "recorded_at_utc": now.isoformat(), "data_through_utc": through,
                    # Evaluation lag of this batch run; never an execution latency.
                    "evaluation_lag_s": int(now.timestamp()) - record["signal_utc"],
                    "record": record, "prev": prev}
            prev = hashlib.sha256(canonical(body).encode()).hexdigest()
            out.write(canonical({**body, "hash": prev}) + "\n")
        out.flush()
        os.fsync(out.fileno())
    return {"candidate": spec["id"], "total": len(fresh), "appended": len(fresh) - len(old)}


def judge(gates: dict, s: dict, control: dict, stress: dict, quarters: dict) -> dict:
    """The frozen forward gates. Called only once both minimums are met."""
    return {
        "expectancy_positive": s["exp_r"] > 0,
        "expectancy_above_control": s["exp_r"] > control.get("exp_r", float("inf")),
        "expectancy_ci95_low": s["exp_r_ci95"][0] > 0,
        "win_rate_above_control": s["win_rate"] > control.get("win_rate", float("inf")),
        "profit_factor": s["pf"] >= gates["profit_factor_min"],
        "max_drawdown": s["max_dd_r"] <= gates["max_drawdown_r_max"],
        "stress_2x": (stress["SLIP_SPREAD_2X"] or 0) > 0,
        "positive_quarters": sum(v["exp_r"] > 0 for v in quarters.values()) / len(quarters)
        >= gates["positive_quarters_min_fraction"],
    }


def report(spec: dict, root: Path = LEDGERS, control: dict | None = None) -> dict:
    rows = read(root / f"{spec['id']}.ndjson")
    records = [x["record"] for x in rows]
    done = engine.trades(records)
    reasons: dict[str, int] = {}
    for x in records:
        if x["outcome"] == "REFUSED":
            reasons[x["reason"]] = reasons.get(x["reason"], 0) + 1
    stress = {}
    for name, cost in sim.STRESS.items():
        if name in ("BASE", "DELAY_1M"):  # a delay needs the bars, not a restatement
            continue
        # Cost-only restatement of the recorded trades (same entries and exits).
        extra = (cost.entry_slip - sim.BASE.entry_slip)
        nets = []
        for x in records:
            if x["outcome"] != "TRADE":
                continue
            c, t = x["costs"], x["trade"]
            net = t["net"] - extra
            net -= (cost.spread_mult - 1) * x["entry_spread"]
            net -= cost.swap * (c["swap"] / sim.BASE.swap) - c["swap"]
            if t["reason"] == "SL":
                net -= cost.stop_slip - sim.BASE.stop_slip
            nets.append(net / t["risk"])
        stress[name] = float(np.mean(nets)) if nets else None
    by: dict[str, list] = {}
    for x, t in zip([x for x in records if x["outcome"] == "TRADE"], done, strict=True):
        for k in ("BUY" if t.direction > 0 else "SELL",
                  "VOL_HIGH" if x["regime"]["vol_high"] else "VOL_LOW"):
            by.setdefault(k, []).append(t)
    quarters: dict[str, list] = {}
    for t in done:
        d = datetime.fromtimestamp(t.entry_utc, UTC)
        quarters.setdefault(f"{d.year}Q{(d.month - 1) // 3 + 1}", []).append(t)
    by_quarter = {k: sim.stats(v, ci=False) for k, v in sorted(quarters.items())}
    s = sim.stats(done)
    gates = spec["gates"]
    days = (records[-1]["signal_utc"] - sim.ts(spec["forward_from"])) / 86400 if records else 0
    enough = s["n"] >= max(1, gates["min_trades"]) and days >= gates["min_days"]
    checks = None
    if control is not None and enough:
        checks = judge(gates, s, report(control, root)["stats"], stress, by_quarter)
    status = ("INSUFFICIENT_FORWARD_DATA" if not enough else
              "CONTROL" if checks is None else
              # A pass is a request for review, never a promotion.
              "FORWARD_PASS_OWNER_REVIEW" if all(checks.values()) else "FORWARD_FAIL")
    return {"class": CLASS, "candidate": spec["id"], "forward_from": spec["forward_from"],
            "days": round(days, 1), "signals": len(records), "refusals": reasons, "stats": s,
            "breakdown": {k: sim.stats(v, ci=False) for k, v in sorted(by.items())},
            "cost_stress_exp_r": stress, "by_quarter": by_quarter, "gates": gates,
            "checks": checks, "status": status}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    now = datetime.now(UTC)
    for cid in a.ids or sorted(p.stem for p in freeze.DIR.glob("*.json")):
        spec = freeze.load(cid)
        if a.report:
            control = freeze.load(spec["control"]) if spec.get("control") else None
            print(json.dumps(report(spec, LEDGERS, control), indent=1, default=float))
        elif a.verify:
            print(cid, len(read(LEDGERS / f"{cid}.ndjson")), "records, chain intact")
        elif now < datetime.fromisoformat(spec["forward_from"]).replace(tzinfo=UTC):
            print(cid, "forward window has not opened")
        else:
            print(append(spec, bars(sim.ts(spec["forward_from"]), now), now))


if __name__ == "__main__":
    main()
