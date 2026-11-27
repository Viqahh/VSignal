"""The dashboard exposes only verified, account-safe shadow observations."""

import hashlib
import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from research.adaptive_mvp import sim
from research.shadow import freeze, run, summary

NOW = datetime(2026, 11, 26, 18, 30, tzinfo=UTC)


def fixture(tmp_path):
    (tmp_path / "collector.lock").touch()
    specs = [freeze.load(cid) for cid in ("h1-canonical-baseline-v1", "h1-mtf-breakout-fixtf-v1")]
    heads = {}
    for spec in specs:
        start = sim.ts(spec["forward_from"])
        trade = sim.Trade("H1", start + 1, start + 2, 1, 10, 9, 1, start + 3, "SL", -1, 0, 1, False, False)
        record = {"signal_utc": trade.signal, "outcome": "TRADE", "r": trade.r, "trade": asdict(trade)}
        body = {"seq": 0, "class": run.CLASS, "candidate": spec["id"],
                "candidate_sha256": spec["candidate_sha256"], "record": record, "prev": run.GENESIS}
        digest = hashlib.sha256(run.canonical(body).encode()).hexdigest()
        (tmp_path / f"{spec['id']}.ndjson").write_text(run.canonical({**body, "hash": digest}) + "\n")
        heads[spec["id"]] = {"rows": 1, "head": digest}
    (tmp_path / "status.json").write_text(json.dumps({
        "class": run.CLASS, "state": "OK", "heads": heads, "backup": None, "gaps": [],
        "source": {"server": "Monex-Demo", "symbol": "XAUUSD.m"},
        "at_utc": NOW.isoformat(), "last_ok_utc": NOW.isoformat(),
        "data_through_utc": "2026-11-26T00:00:00+00:00"}))
    return specs


def test_summary_counts_closed_trades_not_ledger_rows_and_hides_raw_data(tmp_path):
    fixture(tmp_path)
    result = summary.view(tmp_path, NOW)
    assert result["state"] == "OK"
    assert result["validation_state"] == "INSUFFICIENT_DATA"
    assert result["candidate"]["closed_trades"] == 1
    assert result["candidate"]["records"] == 1
    assert result["candidate"]["metrics"]["net_r"] == -1
    assert 0 < result["observed_days"] < 1  # latest un-settled bars do not advance the clock
    assert '"trade"' not in json.dumps(result).lower()
    assert '"path"' not in json.dumps(result).lower()


def test_summary_refuses_tampering_and_reports_staleness(tmp_path):
    specs = fixture(tmp_path)
    assert summary.view(tmp_path, NOW + timedelta(hours=8))["state"] == "STALE"
    path = tmp_path / f"{specs[0]['id']}.ndjson"
    path.write_text(path.read_text().replace('"r":-1.0', '"r":1.0'))
    result = summary.view(tmp_path, NOW)
    assert result == {"state": "INTEGRITY_ERROR", "integrity": "ERROR", "backup": "UNAVAILABLE"}
    assert "candidate" not in result


def test_summary_distinguishes_missing_collector_from_bad_backup(tmp_path):
    assert summary.view(tmp_path)["state"] == "UNAVAILABLE"
    fixture(tmp_path)
    status_path = tmp_path / "status.json"
    status = json.loads(status_path.read_text())
    status["backup"] = "missing-copy"
    status_path.write_text(json.dumps(status))
    assert summary.view(tmp_path, NOW)["state"] == "INTEGRITY_ERROR"


def test_sealed_comparison_excludes_later_control_trades(tmp_path):
    control, candidate = fixture(tmp_path)
    start = sim.ts(candidate["forward_from"])
    control_path = tmp_path / f"{control['id']}.ndjson"
    control_rows = run.read(control_path)
    later = sim.Trade("H1", start + 5, start + 5, 1, 10, 9, 1, start + 7, "TP", 1, 0, 1, False, False)
    body = {"seq": 1, "class": run.CLASS, "candidate": control["id"],
            "candidate_sha256": control["candidate_sha256"],
            "record": {"signal_utc": later.signal, "outcome": "TRADE", "r": later.r, "trade": asdict(later)},
            "prev": control_rows[-1]["hash"]}
    head = hashlib.sha256(run.canonical(body).encode()).hexdigest()
    with control_path.open("a") as out:
        out.write(run.canonical({**body, "hash": head}) + "\n")

    candidate_path = tmp_path / f"{candidate['id']}.ndjson"
    candidate_rows = run.read(candidate_path)
    verdict = {"candidate": candidate["id"], "control": control["id"],
               "candidate_sha256": candidate["candidate_sha256"],
               "control_sha256": control["candidate_sha256"],
               "window_utc": [start, start + 4],
               "candidate_records": 1, "candidate_head": candidate_rows[-1]["hash"],
               "decision": "FORWARD_FAIL", "decided_at_utc": NOW.isoformat()}
    run.verdict_path(candidate, tmp_path).write_text(json.dumps(verdict))
    body = {"seq": 1, "class": run.VERDICT, "candidate": candidate["id"],
            "candidate_sha256": candidate["candidate_sha256"], "verdict": verdict,
            "prev": candidate_rows[-1]["hash"]}
    candidate_head = hashlib.sha256(run.canonical(body).encode()).hexdigest()
    with candidate_path.open("a") as out:
        out.write(run.canonical({**body, "hash": candidate_head}) + "\n")

    status_path = tmp_path / "status.json"
    status = json.loads(status_path.read_text())
    status["heads"][control["id"]] = {"rows": 2, "head": head}
    status["heads"][candidate["id"]] = {"rows": 2, "head": candidate_head}
    status_path.write_text(json.dumps(status))
    result = summary.view(tmp_path, NOW)
    assert result["state"] == "OK"
    assert result["control"]["records"] == 1
    assert result["control"]["id"] == control["id"]
    assert result["candidate"]["id"] == candidate["id"]
    assert result["control"]["closed_trades"] == 1
    assert result["control"]["metrics"]["net_r"] == -1
    assert result["candidate"]["closed_trades"] == 1
    assert result["validation_state"] == "VERDICT_SEALED"
