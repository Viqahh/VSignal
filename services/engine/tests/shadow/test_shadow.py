"""Shadow ledger: parity, append-only, tamper-evident, and nothing that can trade."""

import ast
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from research.adaptive_mvp import sim  # noqa: E402
from research.shadow import engine, freeze, run  # noqa: E402
from tests.adaptive_mvp.test_research_sim import bars  # noqa: E402

START = 1735779600 - 2 * 3600
FROM = "2025-01-06"


def spec(**over):
    return {"id": "t", "timeframe": "M15", "entry": "NONE", "geometry": "FIX_BASE",
            "forward_from": FROM, "candidate_sha256": "c" * 64,
            "gates": freeze.FORWARD_GATES, **over}


def when(m1):
    return datetime.fromtimestamp(int(sim.to_utc(m1["t"])[-1]), UTC)


@pytest.mark.parametrize("entry", ["NONE", "MTF+BREAKOUT", "SESSION"])
@pytest.mark.parametrize("over", [{}, {"reentry": 0}, {"risk_limited": True}])
def test_shadow_trades_equal_the_historical_simulator(entry, over):
    mk = sim.Market(bars(20000, seed=5))
    s = spec(entry=entry, rules=over)
    span = (sim.ts(FROM), 2**40)
    got = engine.trades(engine.evaluate(mk, s, span))
    want = sim.run(mk, "M15", entry, "FIX_BASE", span, sim.Rules(**over))
    assert len(got) >= 3
    assert got == want[:len(got)]
    assert len(want) - len(got) <= 1  # only an unsettled last trade may be missing


def test_every_untraded_signal_carries_a_reason():
    mk = sim.Market(bars(20000, seed=5))
    rec = engine.evaluate(mk, spec(entry="MTF"), (sim.ts(FROM), 2**40))
    seen = {x["reason"].split(":")[0] for x in rec if x["outcome"] == "REFUSED"}
    assert {"FILTER", "POSITION_OPEN"} <= seen
    trade = next(x for x in rec if x["outcome"] == "TRADE")
    assert {"mfe", "mae", "net", "exit_utc"} <= set(trade["trade"])
    assert {"vol_high", "atr", "session"} <= set(trade["regime"])
    assert trade["costs"]["commission"] == sim.COMMISSION and trade["entry_delay_s"] >= 0


def test_growing_history_appends_and_never_rewrites(tmp_path):
    full = bars(20000, seed=5)
    before: list = []
    for n in (9000, 13000, 20000):
        run.append(spec(), full[:n], when(full[:n]), tmp_path)
        rows = run.read(tmp_path / "t.ndjson")
        if n > 9000:
            assert rows[:len(before)] == before and len(rows) > len(before)
        before = rows
    assert run.append(spec(), full, when(full), tmp_path)["appended"] == 0
    assert all(x["class"] == "SHADOW_FORWARD" for x in before)
    out = run.report(spec(), tmp_path)
    assert out["status"] == "INSUFFICIENT_FORWARD_DATA" and out["stats"]["n"] > 0
    assert out["cost_stress_exp_r"]["SLIP_SPREAD_2X"] < out["stats"]["exp_r"]


def test_gates_are_judged_against_the_control_and_never_early(tmp_path):
    full = bars(20000, seed=5)
    control = spec(id="ctl")
    cand = spec(control="ctl", geometry="ATR3_2R")
    for s in (control, cand):
        run.append(s, full, when(full), tmp_path)
    out = run.report(cand, tmp_path, control)
    assert out["status"] == "INSUFFICIENT_FORWARD_DATA" and out["checks"] is None
    loose = {**cand, "gates": {**freeze.FORWARD_GATES, "min_trades": 1, "min_days": 0}}
    out = run.report(loose, tmp_path, control)
    assert out["status"] in ("FORWARD_PASS_OWNER_REVIEW", "FORWARD_FAIL")
    assert (out["status"] == "FORWARD_PASS_OWNER_REVIEW") == all(out["checks"].values())
    assert out["checks"]["expectancy_above_control"] == (
        out["stats"]["exp_r"] > run.report(control, tmp_path)["stats"]["exp_r"])


def test_nothing_before_the_forward_date_is_recorded(tmp_path):
    full = bars(20000, seed=5)
    run.append(spec(), full, when(full), tmp_path)
    assert all(x["record"]["signal_utc"] >= sim.ts(FROM)
               for x in run.read(tmp_path / "t.ndjson"))


def test_revised_bars_and_edited_lines_are_refused(tmp_path):
    full = bars(16000, seed=5)
    run.append(spec(), full, when(full), tmp_path)
    changed = full.copy()
    changed["c"][8000:] += 3
    changed["h"][8000:] += 3
    with pytest.raises(run.Revised):
        run.append(spec(), changed, when(full), tmp_path)
    with pytest.raises(run.Revised):
        run.append(spec(candidate_sha256="d" * 64), full, when(full), tmp_path)
    path = tmp_path / "t.ndjson"
    lines = path.read_text().splitlines()
    row = json.loads(lines[3])
    row["record"]["direction"] *= -1
    path.write_text("\n".join([*lines[:3], json.dumps(row), *lines[4:]]) + "\n")
    with pytest.raises(run.Revised):
        run.read(path)


def test_frozen_candidates_are_current_future_dated_and_disabled_by_code_change(monkeypatch):
    files = sorted(freeze.DIR.glob("*.json"))
    assert len(files) >= 2
    for f in files:
        got = freeze.load(f.stem)
        assert got["status"] == "REJECTED_FOR_PROMOTION" and got["forward_from"] >= "2026-11-25"
    monkeypatch.setattr(freeze, "code_digest", lambda: "0" * 64)
    with pytest.raises(SystemExit):
        freeze.load(files[0].stem)
    with pytest.raises(SystemExit):
        freeze.freeze(files[0].stem, {})


def test_shadow_cannot_reach_the_application_a_broker_or_the_network():
    allowed = {"research", "numpy"}
    stdlib = {"argparse", "bisect", "dataclasses", "datetime", "fcntl", "hashlib", "json", "os",
              "pathlib", "sys", "__future__"}
    for f in Path(run.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module] if isinstance(node, ast.ImportFrom) else [])
            assert {n.split(".")[0] for n in names} <= allowed | stdlib, f
