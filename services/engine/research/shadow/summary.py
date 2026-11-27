"""Sanitized, read-only observation view for the account-bound local dashboard."""

from __future__ import annotations

import json
import math
import fcntl
from datetime import UTC, datetime, timedelta
from pathlib import Path

from research.adaptive_mvp import sim
from research.shadow import collect, engine, freeze, run


def view(root: Path = run.LEDGERS, now: datetime | None = None) -> dict:
    try:
        with (root / "collector.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return _view(root, now or datetime.now(UTC))
    except (OSError, BlockingIOError):
        return {"state": "UNAVAILABLE", "integrity": "UNAVAILABLE", "backup": "UNAVAILABLE"}


def _view(root: Path, now: datetime) -> dict:
    try:
        if not (root / "status.json").exists():
            return {"state": "UNAVAILABLE", "integrity": "UNAVAILABLE", "backup": "UNAVAILABLE"}
        status = json.loads((root / "status.json").read_text())
        if status.get("state") in ("SOURCE_MISSING", "SOURCE_MISMATCH", "SOURCE_UNSTABLE", "NOT_OPEN"):
            return {"state": "UNAVAILABLE", "integrity": "UNAVAILABLE", "backup": "UNAVAILABLE"}
        specs = [freeze.load(cid) for cid in (
            "h1-canonical-baseline-v1", "h1-mtf-breakout-fixtf-v1")]
        if status.get("class") != run.CLASS or not isinstance(status.get("heads"), dict):
            raise ValueError("invalid collector status")
        source = status.get("source")
        if (not isinstance(status.get("gaps"), list) or not isinstance(source, dict)
                or source.get("server") != collect.EXPECTED_SERVER
                or source.get("symbol") != collect.EXPECTED_SYMBOL):
            raise ValueError("collector source or gap status differs")
        if status.get("state") in ("REVISED", "ERROR"):
            raise run.Revised("collector reported an integrity failure")
        observed = {}
        loaded = {}
        backup = status.get("backup")
        backup_state = "UNAVAILABLE"
        for spec in specs:
            cid = spec["id"]
            rows = run.read(root / f"{cid}.ndjson")
            sealed = run.verdict(spec, root, rows)
            head = {"rows": len(rows), "head": rows[-1]["hash"] if rows else run.GENESIS}
            if status["heads"].get(cid) != head:
                raise run.Revised("collector status and ledger differ")
            if any(row.get("candidate") != cid or row.get("candidate_sha256") != spec["candidate_sha256"]
                   for row in rows):
                raise run.Revised("frozen candidate identity differs")
            loaded[spec["role"].lower()] = (rows, sealed)
        final = loaded["candidate"][1]
        stop = None
        if final:
            window = final.get("window_utc")
            if (final.get("candidate") != specs[1]["id"] or final.get("control") != specs[0]["id"]
                    or final.get("candidate_sha256") != specs[1]["candidate_sha256"]
                    or final.get("control_sha256") != specs[0]["candidate_sha256"]
                    or not isinstance(window, list) or len(window) != 2
                    or window[0] != sim.ts(specs[1]["forward_from"])
                    or window[0] != sim.ts(specs[0]["forward_from"])
                    or type(window[1]) is not int
                    or not window[0] <= window[1] <= run.terminal_utc(specs[1])):
                raise run.Revised("sealed comparison window differs from frozen candidates")
            stop = window[1]
        for spec in specs:
            rows, sealed = loaded[spec["role"].lower()]
            records = [row["record"] for row in rows if row["class"] == run.CLASS
                       and (stop is None or row["record"]["signal_utc"] < stop)]
            trades = [record for record in records if record["outcome"] == "TRADE"]
            closed = run.observed(trades, stop) if stop is not None else engine.trades(trades)
            stats = sim.stats(closed, ci=False)
            curve, total = [], 0.0
            for trade in closed:
                total += trade.r
                curve.append({"at_utc": datetime.fromtimestamp(trade.exit_utc, UTC).isoformat(),
                              "cumulative_r": round(total, 4)})
            metrics = {key: value for key, value in stats.items()
                       if key in ("win_rate", "exp_r", "pf", "max_dd_r", "net_r")
                       and isinstance(value, (int, float)) and math.isfinite(value)}
            observed[spec["role"].lower()] = {
                "id": spec["id"], "records": len(records),
                "closed_trades": stats["n"], "metrics": metrics, "curve": curve,
                "verdict": {"decision": sealed["decision"], "decided_at_utc": sealed["decided_at_utc"]}
                if sealed else None,
            }
        if backup:
            saved = root / "backups" / backup
            files = [root / f"{spec['id']}.ndjson" for spec in specs]
            files += [root / f"{spec['id']}.verdict.json" for spec in specs
                      if (root / f"{spec['id']}.verdict.json").exists()]
            if not all((saved / file.name).read_bytes() == file.read_bytes() for file in files):
                raise run.Revised("collector backup differs")
            backup_state = "VERIFIED"
        at = datetime.fromisoformat(status["at_utc"])
        last_ok = status.get("last_ok_utc")
        state = ("STALE" if (now - at).total_seconds() > 7 * 3600
                 or status["state"] in ("STALE_DATA", "SOURCE_MISSING", "DATA_GAP_HOLD") else
                 "OK" if status["state"] == "OK" else "UNAVAILABLE")
        start = datetime.fromisoformat(specs[0]["forward_from"]).replace(tzinfo=UTC)
        through = datetime.fromisoformat(status["data_through_utc"])
        if at.utcoffset() != timedelta(0) or through.utcoffset() != timedelta(0):
            raise ValueError("collector timestamps must be UTC")
        if collect.market_open_seconds(int(through.timestamp()), int(now.timestamp())) > collect.STALE_AFTER.total_seconds():
            state = "STALE"
        observed_days = max(0, (min(through, at - collect.HOLD) - start).total_seconds() / 86400)
        gates = specs[1]["gates"]
        validation_state = ("VERDICT_SEALED" if observed["candidate"]["verdict"] else
                            "INSUFFICIENT_DATA" if observed_days < gates["min_days"]
                            or observed["candidate"]["closed_trades"] < gates["min_trades"]
                            else "AWAITING_VERDICT")
        return {
            "state": state, "last_update_utc": status["at_utc"], "last_ok_utc": last_ok,
            "data_through_utc": status["data_through_utc"], "gaps": len(status.get("gaps", [])),
            "integrity": "VERIFIED", "backup": backup_state,
            "window_start_utc": start.isoformat(),
            "observed_days": observed_days, "validation_state": validation_state,
            "minimum_days": gates["min_days"],
            "minimum_closed_trades": gates["min_trades"],
            "deadline_utc": datetime.fromtimestamp(run.terminal_utc(specs[1]), UTC).isoformat(),
            **observed,
        }
    except (OSError, ValueError, KeyError, TypeError, run.Revised, SystemExit):
        return {"state": "INTEGRITY_ERROR", "integrity": "ERROR", "backup": "UNAVAILABLE"}
