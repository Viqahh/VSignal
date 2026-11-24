"""Append forward records for frozen candidates: `python -m research.shadow.run [ID ...]`.

Read-only on the terminal's history; needs no engine, account, grant or network. The
ledger is append-only and hash-chained, one file per candidate, kept outside Git under
~/VSignal-data/shadow. A candidate is judged once, at its frozen stopping point, and its
ledger then closes. `--report` prints observations; `--verify` checks the chain only.
"""

from __future__ import annotations

import argparse
import calendar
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
VERDICT = "SHADOW_VERDICT"
TERMINAL_MONTHS = 18  # the frozen gates' note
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
        verdict(spec, root, old)  # a missing or altered verdict row is refused
        if old and old[-1]["class"] == VERDICT:
            return {"candidate": spec["id"], "total": len(old) - 1, "appended": 0,
                    "closed": True}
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


def records_of(rows: list[dict]) -> list[dict]:
    return [x["record"] for x in rows if x["class"] == CLASS]


def terminal_utc(spec: dict) -> int:
    """`forward_from` plus 18 calendar months."""
    start = datetime.fromisoformat(spec["forward_from"])
    months = start.month - 1 + TERMINAL_MONTHS
    year, month = start.year + months // 12, months % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return int(start.replace(year=year, month=month, day=day, tzinfo=UTC).timestamp())


def stopping_point(spec: dict, records: list[dict]) -> tuple[int, str]:
    """When the frozen rule stops observation: the first instant both minimums are met, or
    18 months, whichever is first. Decided by trade exits and the calendar alone."""
    gates, start = spec["gates"], sim.ts(spec["forward_from"])
    exits = [t.exit_utc for t in engine.trades(records)]
    terminal = terminal_utc(spec)
    need = max(1, gates["min_trades"])
    if len(exits) >= need:
        met = max(exits[need - 1], start + gates["min_days"] * 86400)
        if met < terminal:
            return met, "MINIMUMS_MET"
    return terminal, "TERMINAL_18_MONTHS"


def observed(records: list[dict], stop: int) -> list[sim.Trade]:
    """Trades closed by the stopping point; one open across it is in nobody's sample."""
    return [t for t in engine.trades(records) if t.exit_utc <= stop]


def by_quarter(trades: list[sim.Trade]) -> dict:
    groups: dict[str, list] = {}
    for t in trades:
        d = datetime.fromtimestamp(t.entry_utc, UTC)
        groups.setdefault(f"{d.year}Q{(d.month - 1) // 3 + 1}", []).append(t)
    return {k: sim.stats(v, ci=False) for k, v in sorted(groups.items())}


def judge(gates: dict, s: dict, control: dict, stress2x: dict, quarters: dict,
          days: float) -> dict:
    """Every frozen forward gate. A missing figure fails."""
    none, low = float("inf"), float("-inf")
    exp, ci = s.get("exp_r", low), s.get("exp_r_ci95", (low, low))
    return {
        "min_trades": s["n"] >= gates["min_trades"],
        "min_days": days >= gates["min_days"],
        "expectancy_positive": exp > 0,
        "expectancy_above_control": exp > control.get("exp_r", none),
        "expectancy_ci95_low": ci[0] > 0,
        "win_rate_above_control": s.get("win_rate", low) > control.get("win_rate", none),
        "profit_factor": s.get("pf", low) >= gates["profit_factor_min"],
        "max_drawdown": s.get("max_dd_r", none) <= gates["max_drawdown_r_max"],
        "stress_2x": stress2x.get("exp_r", low) > 0,
        "positive_quarters": bool(quarters) and sum(
            v["exp_r"] > 0 for v in quarters.values()) / len(quarters)
        >= gates["positive_quarters_min_fraction"],
    }


def verdict_path(spec: dict, root: Path) -> Path:
    return root / f"{spec['id']}.verdict.json"


def verdict(spec: dict, root: Path, rows: list[dict]) -> dict | None:
    """The recorded verdict, or None. Row and sealed copy must agree."""
    sealed = verdict_path(spec, root)
    row = rows[-1] if rows and rows[-1]["class"] == VERDICT else None
    if any(x["class"] == VERDICT for x in rows[:-1]):
        raise Revised(f"{spec['id']}: records follow a verdict")
    if row is not None and (
            not sealed.exists() or json.loads(sealed.read_text()) != row["verdict"]):
        raise Revised(f"{spec['id']}: sealed verdict is missing or differs from the ledger")
    if row is None and sealed.exists():
        doc = json.loads(sealed.read_text())
        n = doc["candidate_records"]
        if len(rows) < n or (n and rows[n - 1]["hash"] != doc["candidate_head"]):
            raise Revised(f"{spec['id']}: ledger no longer holds the judged records")
    return row["verdict"] if row else None


def decide(spec: dict, control: dict, m1: np.ndarray, now: datetime,
           root: Path = LEDGERS) -> dict:
    """Judge once at the frozen stopping point and close the ledger; otherwise observe on.

    Candidate and control are read over the same window, forward_from to the stopping
    point, and both must be fully observed through it. Stress is a full replay of the bars
    under each cost case, not a restatement.
    """
    if spec["control"] != control["id"] or spec["forward_from"] != control["forward_from"]:
        raise Revised(f"{spec['id']}: control is not the frozen matched control")
    path = root / f"{spec['id']}.ndjson"
    mk = sim.Market(m1)
    with path.open("a") as out:
        fcntl.flock(out, fcntl.LOCK_EX)
        rows = read(path)
        done = verdict(spec, root, rows)
        if done is not None:
            return done
        records = records_of(rows)
        stop, why = stopping_point(spec, records)
        if int(mk.utc[-1]) - engine.SETTLE_SECONDS < stop:
            return {"decision": "OBSERVING"}
        start = sim.ts(spec["forward_from"])
        crows = read(root / f"{control['id']}.ndjson")
        control_records = records_of(crows)
        span = (start, stop)
        # The ledgers must hold exactly what these bars give over the window.
        for name, sp, have in (("candidate", spec, records), ("control", control, control_records)):
            want = engine.evaluate(mk, sp, span)
            if [canonical(x) for x in have[:len(want)]] != [canonical(x) for x in want]:
                raise Revised(f"{spec['id']}: {name} ledger does not match the bars; "
                              "run an append first")
        ours, theirs = observed(records, stop), observed(control_records, stop)
        s, c = sim.stats(ours), sim.stats(theirs)
        stress = {n: sim.stats(observed(engine.evaluate(mk, spec, span, cost), stop), ci=False)
                  for n, cost in sim.STRESS.items()}
        days = (stop - start) / 86400
        checks = judge(spec["gates"], s, c, stress["SLIP_SPREAD_2X"], by_quarter(ours), days)
        doc = json.loads(canonical({
            "class": VERDICT, "candidate": spec["id"],
            "candidate_sha256": spec["candidate_sha256"],
            "control": control["id"], "control_sha256": control["candidate_sha256"],
            "window_utc": [start, stop], "stopped_by": why, "days": days,
            "candidate_records": len(rows),
            "candidate_head": rows[-1]["hash"] if rows else GENESIS,
            # The control keeps observing for other candidates, so its position is pinned.
            "control_records": len(crows), "control_head": crows[-1]["hash"] if crows else GENESIS,
            "candidate_stats": s, "control_stats": c, "by_quarter": by_quarter(ours),
            "stress_full_replay": stress, "gates": spec["gates"], "checks": checks,
            # A pass asks the owner to review; nothing promotes itself.
            "decision": "FORWARD_PASS_OWNER_REVIEW" if all(checks.values()) else "FORWARD_FAIL",
            "final": True, "decided_at_utc": now.isoformat()}))
        sealed = verdict_path(spec, root)
        try:
            fd = os.open(sealed, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
        except FileExistsError:
            # A crash between the sealed copy and the ledger row: finish that decision.
            earlier = json.loads(sealed.read_text())
            if {**earlier, "decided_at_utc": 0} != {**doc, "decided_at_utc": 0}:
                raise Revised(f"{spec['id']}: sealed verdict differs from this evidence") from None
            doc = earlier
        else:
            with os.fdopen(fd, "w") as f:
                f.write(canonical(doc))
                f.flush()
                os.fsync(f.fileno())
        body = {"seq": len(rows), "class": VERDICT, "candidate": spec["id"],
                "candidate_sha256": spec["candidate_sha256"], "verdict": doc,
                "prev": rows[-1]["hash"] if rows else GENESIS}
        out.write(canonical({**body, "hash": hashlib.sha256(
            canonical(body).encode()).hexdigest()}) + "\n")
        out.flush()
        os.fsync(out.fileno())
    return doc


def restated(records: list[dict]) -> dict:
    """APPROXIMATE: recorded trades re-priced, same entries and exits. Cannot show a stop
    hit earlier, a target missed or a different later trade; never used for a verdict."""
    out = {}
    for name, cost in sim.STRESS.items():
        if name in ("BASE", "DELAY_1M"):  # a delay needs the bars
            continue
        nets = []
        for x in records:
            if x["outcome"] != "TRADE":
                continue
            c, t = x["costs"], x["trade"]
            net = t["net"] - (cost.entry_slip - sim.BASE.entry_slip)
            net -= (cost.spread_mult - 1) * x["entry_spread"]
            net -= cost.swap * (c["swap"] / sim.BASE.swap) - c["swap"]
            if t["reason"] == "SL":
                net -= cost.stop_slip - sim.BASE.stop_slip
            nets.append(net / t["risk"])
        out[name] = float(np.mean(nets)) if nets else None
    return out


def report(spec: dict, root: Path = LEDGERS) -> dict:
    """Observations so far. Judges no gate: only `decide` does, once."""
    rows = read(root / f"{spec['id']}.ndjson")
    final = verdict(spec, root, rows)
    records = records_of(rows)
    done = engine.trades(records)
    reasons: dict[str, int] = {}
    for x in records:
        if x["outcome"] == "REFUSED":
            reasons[x["reason"]] = reasons.get(x["reason"], 0) + 1
    by: dict[str, list] = {}
    for x, t in zip([x for x in records if x["outcome"] == "TRADE"], done, strict=True):
        for k in ("BUY" if t.direction > 0 else "SELL",
                  "VOL_HIGH" if x["regime"]["vol_high"] else "VOL_LOW"):
            by.setdefault(k, []).append(t)
    return {"class": CLASS, "candidate": spec["id"], "forward_from": spec["forward_from"],
            "terminal_utc": terminal_utc(spec), "signals": len(records), "refusals": reasons,
            "stats": sim.stats(done),
            "breakdown": {k: sim.stats(v, ci=False) for k, v in sorted(by.items())},
            "by_quarter": by_quarter(done),
            "cost_restatement_approximate_exp_r": restated(records), "gates": spec["gates"],
            "status": "CLOSED" if final else "OBSERVING", "verdict": final}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    now = datetime.now(UTC)
    specs = [freeze.load(c) for c in a.ids or sorted(p.stem for p in freeze.DIR.glob("*.json"))]
    if a.report:
        for spec in specs:
            print(json.dumps(report(spec), indent=1, default=float))
        return
    if a.verify:
        for spec in specs:
            rows = read(LEDGERS / f"{spec['id']}.ndjson")
            verdict(spec, LEDGERS, rows)
            print(spec["id"], len(rows), "rows, chain intact")
        return
    # A candidate is never recorded without its control.
    for spec in list(specs):
        if spec.get("control") and all(x["id"] != spec["control"] for x in specs):
            specs.append(freeze.load(spec["control"]))
    ready = [x for x in specs
             if now >= datetime.fromisoformat(x["forward_from"]).replace(tzinfo=UTC)]
    for spec in specs:
        if spec not in ready:
            print(spec["id"], "forward window has not opened")
    for spec in ready:
        print(append(spec, bars(sim.ts(spec["forward_from"]), now), now))
    for spec in ready:
        if spec.get("control"):
            m1 = bars(sim.ts(spec["forward_from"]), now)
            print(spec["id"], decide(spec, freeze.load(spec["control"]), m1, now)["decision"])


if __name__ == "__main__":
    main()
