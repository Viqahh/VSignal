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
        trade = sim.Trade("H1", 1, 2, 1, 10, 9, 1, 3, "SL", -1, 0, 1, False, False)
        record = {"outcome": "TRADE", "r": trade.r, "trade": asdict(trade)}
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
