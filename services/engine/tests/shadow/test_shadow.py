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
    assert out["status"] == "OBSERVING" and out["stats"]["n"] > 0
    assert out["cost_restatement_approximate_exp_r"]["SLIP_SPREAD_2X"] < out["stats"]["exp_r"]


def pair(tmp_path, m1, gates=None, now=None, geometry="ATR3_2R"):
    g = {**freeze.FORWARD_GATES, "min_trades": 10, "min_days": 3, **(gates or {})}
    control = spec(id="ctl", control=None, gates=g)
    cand = spec(control="ctl", geometry=geometry, gates=g)
    for x in (control, cand):
        run.append(x, m1, now or when(m1), tmp_path)
    return cand, control


FULL = bars(20000, seed=5)


def test_the_stopping_point_is_the_first_instant_both_minimums_hold(tmp_path):
    cand, _ = pair(tmp_path, FULL)
    rec = run.records_of(run.read(tmp_path / "t.ndjson"))
    exits = [t.exit_utc for t in engine.trades(rec)]
    start = sim.ts(FROM)

    def at(n, d):
        return run.stopping_point(
            {**cand, "gates": {**cand["gates"], "min_trades": n, "min_days": d}}, rec)
    assert at(10, 0) == (exits[9], "MINIMUMS_MET")
    assert at(1, 9) == (start + 9 * 86400, "MINIMUMS_MET")
    terminal = int(datetime(2026, 7, 6, tzinfo=UTC).timestamp())
    assert at(10**6, 0) == (terminal, "TERMINAL_18_MONTHS")
    assert at(1, 10**4) == (terminal, "TERMINAL_18_MONTHS")
    assert run.terminal_utc({"forward_from": "2026-11-25"}) == int(
        datetime(2028, 5, 25, tzinfo=UTC).timestamp())


def test_nothing_is_judged_before_the_stopping_point_is_fully_observed(tmp_path):
    cand, control = pair(tmp_path, FULL, {"min_trades": 10**6})
    assert run.decide(cand, control, FULL, when(FULL), tmp_path) == {"decision": "OBSERVING"}
    out = run.report(cand, tmp_path)
    assert out["status"] == "OBSERVING" and out["verdict"] is None and "checks" not in out
    assert not run.verdict_path(cand, tmp_path).exists()


def test_the_verdict_uses_one_matched_window_and_a_full_stress_replay(tmp_path):
    cand, control = pair(tmp_path, FULL)
    v = run.decide(cand, control, FULL, when(FULL), tmp_path)
    start, stop = v["window_utc"]
    rec = {i: run.records_of(run.read(tmp_path / f"{i}.ndjson")) for i in ("t", "ctl")}
    for name, key in (("t", "candidate_stats"), ("ctl", "control_stats")):
        inside = [t for t in engine.trades(rec[name]) if t.exit_utc <= stop]
        assert v[key]["n"] == len(inside) > 0
        assert v[key]["exp_r"] == pytest.approx(np.mean([t.r for t in inside]))
    assert v["candidate_stats"]["n"] == 10 and v["stopped_by"] == "MINIMUMS_MET"
    assert len(engine.trades(rec["ctl"])) > v["control_stats"]["n"]  # later ones left out
    mk = sim.Market(FULL)
    for name, cost in sim.STRESS.items():
        want = [t for t in sim.run(mk, "M15", "NONE", "ATR3_2R", (start, stop), sim.Rules(), cost)
                if t.exit_utc <= stop]
        assert v["stress_full_replay"][name]["exp_r"] == pytest.approx(
            np.mean([t.r for t in want]))
    # The approximate restatement is a different, separately named figure.
    approx = run.report(cand, tmp_path)["cost_restatement_approximate_exp_r"]
    assert "DELAY_1M" not in approx and "DELAY_1M" in v["stress_full_replay"]
    assert (v["decision"] == "FORWARD_PASS_OWNER_REVIEW") == all(v["checks"].values())


def test_the_verdict_does_not_depend_on_when_it_is_run(tmp_path):
    cand, control = pair(tmp_path / "late", FULL)
    late = run.decide(cand, control, FULL, when(FULL), tmp_path / "late")
    cut = FULL[sim.to_utc(FULL["t"]) <= late["window_utc"][1] + 2 * engine.SETTLE_SECONDS]
    cand, control = pair(tmp_path / "early", cut)
    early = run.decide(cand, control, cut, when(cut), tmp_path / "early")
    same = ("window_utc", "candidate_stats", "control_stats", "stress_full_replay", "checks",
            "decision")
    assert {k: early[k] for k in same} == {k: late[k] for k in same}


def test_a_verdict_is_final_and_closes_the_ledger(tmp_path):
    cand, control = pair(tmp_path, FULL[:16000])
    first = run.decide(cand, control, FULL[:16000], when(FULL[:16000]), tmp_path)
    rows = run.read(tmp_path / "t.ndjson")
    assert first["final"] and rows[-1]["class"] == "SHADOW_VERDICT"
    assert run.append(cand, FULL, when(FULL), tmp_path)["closed"]
    assert run.append(control, FULL, when(FULL), tmp_path)["appended"] > 0  # others may use it
    assert run.decide(cand, control, FULL, when(FULL), tmp_path) == first
    assert run.read(tmp_path / "t.ndjson") == rows
    assert run.report(cand, tmp_path)["status"] == "CLOSED"
    assert not run.verdict_path(cand, tmp_path).stat().st_mode & 0o222


def test_an_altered_removed_or_truncated_verdict_is_refused(tmp_path):
    cand, control = pair(tmp_path, FULL)
    first = run.decide(cand, control, FULL, when(FULL), tmp_path)
    path, sealed = tmp_path / "t.ndjson", run.verdict_path(cand, tmp_path)
    text, seal = path.read_text(), sealed.read_text()
    sealed.unlink()
    for act in (run.append, None):
        with pytest.raises(run.Revised):
            (act(cand, FULL, when(FULL), tmp_path) if act else run.report(cand, tmp_path))
    sealed.write_text(seal.replace('"final":true', '"final":false'))
    with pytest.raises(run.Revised):
        run.report(cand, tmp_path)
    sealed.write_text(seal)
    lines = text.splitlines()
    path.write_text("\n".join(lines[:-3]) + "\n")
    with pytest.raises(run.Revised):
        run.append(cand, FULL, when(FULL), tmp_path)
    # A crash after sealing but before the ledger row: the same decision is completed.
    path.write_text("\n".join(lines[:-1]) + "\n")
    assert run.decide(cand, control, FULL, when(FULL), tmp_path) == first
    assert path.read_text() == text


def test_eighteen_months_without_the_minimums_is_a_terminal_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "terminal_utc", lambda s: sim.ts("2025-01-10"))
    cand, control = pair(tmp_path, FULL, {"min_trades": 10**6})
    v = run.decide(cand, control, FULL, when(FULL), tmp_path)
    assert v["stopped_by"] == "TERMINAL_18_MONTHS" and v["decision"] == "FORWARD_FAIL"
    assert v["checks"]["min_trades"] is False and v["final"]
    assert v["window_utc"][1] == sim.ts("2025-01-10")


def test_no_trades_at_all_still_ends_in_a_verdict(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "terminal_utc", lambda s: sim.ts("2025-01-10"))
    cand, control = pair(tmp_path, FULL)
    monkeypatch.setattr(run, "observed", lambda *_: [])
    v = run.decide(cand, control, FULL, when(FULL), tmp_path)
    assert v["decision"] == "FORWARD_FAIL" and v["candidate_stats"]["n"] == 0


def test_an_unmatched_or_stale_control_cannot_be_judged_against(tmp_path):
    cand, control = pair(tmp_path, FULL)
    for wrong in ({"id": "other"}, {"forward_from": "2025-01-07"}):
        with pytest.raises(run.Revised):
            run.decide(cand, {**control, **wrong}, FULL, when(FULL), tmp_path)
    path = tmp_path / "ctl.ndjson"
    path.write_text("\n".join(path.read_text().splitlines()[:5]) + "\n")
    with pytest.raises(run.Revised):
        run.decide(cand, control, FULL, when(FULL), tmp_path)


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
    stdlib = {"argparse", "calendar", "bisect", "dataclasses", "datetime", "fcntl", "hashlib",
              "json", "math", "os", "pathlib", "sys", "__future__", "resource", "shutil", "time"}
    for f in Path(run.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module] if isinstance(node, ast.ImportFrom) else [])
            assert {n.split(".")[0] for n in names} <= allowed | stdlib, f
