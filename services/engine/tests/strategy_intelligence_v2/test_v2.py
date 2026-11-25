"""V2: data validation, recovery honesty, point-in-time macro, no lookahead, isolation."""

import ast
import json
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from research.adaptive_mvp import sim  # noqa: E402
from research.strategy_intelligence_v2 import macro, quality, strategies  # noqa: E402
from tests.adaptive_mvp.test_research_sim import bars  # noqa: E402

HERE = Path(quality.__file__).parent
START = 1704067200            # 1 Jan 2024, a server midnight


def clean(n_days=3):
    return bars(1440 * n_days, start=START)


@pytest.mark.parametrize("rule,change", [
    ("not_increasing_or_duplicate", lambda b: b["t"].__setitem__(5, b["t"][4])),
    ("off_grid_timestamp", lambda b: b["t"].__setitem__(5, b["t"][5] + 7)),
    ("ohlc_inconsistent", lambda b: b["h"].__setitem__(5, b["l"][5] - 1)),
    ("not_finite", lambda b: b["c"].__setitem__(5, np.nan)),
    ("zero_or_negative_spread", lambda b: b["spread"].__setitem__(5, 0))])
def test_each_defect_is_reported_by_its_rule(rule, change):
    b = clean()
    assert quality.validate(b)["ok"]
    change(b)
    got = quality.validate(b)
    assert not got["ok"] and got["blocking"][rule] >= 1


def test_hourly_rows_split_the_data_and_never_join_the_clean_parts():
    b = clean(5)
    day = b["t"] // 86400
    keep = (day != START // 86400 + 2) | (b["t"] % 3600 == 0)
    b = b[keep]
    assert quality.validate(b)["wrong_timeframe_interval"] == ["2024-01-03", "2024-01-03"]
    a, c = quality.segments(b)
    assert a["t"].max() < START + 2 * 86400 and c["t"].min() >= START + 3 * 86400
    assert quality.validate(a)["ok"] and quality.validate(c)["ok"]


def test_a_single_row_without_spread_is_dropped_not_filled():
    b = clean()
    b["spread"][100] = 0
    (a,) = quality.segments(b)
    assert len(a) == len(b) - 1 and quality.validate(a)["ok"]


def test_cleaned_manifest_is_clean_and_originals_are_pinned():
    d = json.loads(quality.RESULT.read_text())
    assert all(s["ok"] for c in d["clean"].values() for s in c["segments"])
    assert d["original"]["2023"]["blocking"]["wrong_timeframe_rows"] + d["original"]["2024"][
        "blocking"]["wrong_timeframe_rows"] == 1902
    assert "MODELLED spread" in d["recovery"]["class"]


def series(values, lag_days=1, start=date(2021, 1, 1)):
    rows = {start + timedelta(days=k): (macro.ny(start + timedelta(days=k + lag_days), time(17)),
                                        float(v)) for k, v in enumerate(values)}
    return macro.make(rows)


def test_an_observation_is_unknown_until_it_was_published():
    s = series(range(10), lag_days=7)
    t = int(s.available[3])
    assert s.known(t - 1) == 3 and s.known(t) == 4


def test_macro_state_ignores_everything_published_later_and_refuses_stale_data():
    rng = np.random.default_rng(1)
    v = np.cumsum(rng.normal(0, 1, 400))
    a, w = series(v), v.copy()
    t = int(a.available[300])
    w[301:] += 100
    assert strategies.state(a, t, 5) == strategies.state(series(w), t, 5)
    assert np.isnan(strategies.state(a, int(a.available[-1]) + 20 * 86400, 5))
    assert np.isnan(strategies.state(a, int(a.available[50]), 5))


def test_h10_page_is_read_as_printed():
    page = "<th>1) BROAD  </th><td>JAN06=100</td><td>ND</td><td>119.6165</td><td>120.0407</td>" \
           "<td>119.9775</td><td>119.7474</td><th>2) AFE</th>"
    assert macro.parse_h10(page) == [None, 119.6165, 120.0407, 119.9775, 119.7474]
    with pytest.raises(ValueError):
        macro.parse_h10("<th>1) BROAD</th><td>119.6</td><td>ND</td>")


def fake_macro():
    rng = np.random.default_rng(4)
    return strategies.Macro(series(np.cumsum(rng.normal(0, .05, 2000))),
                            series(np.cumsum(rng.normal(0, .3, 2000)), lag_days=7))


def every(mk, m):
    return {**strategies.family_m(mk, m), **strategies.family_f(mk, m), **strategies.controls(mk)}


def test_no_signal_changes_when_the_future_changes():
    full = bars(1440 * 200, seed=7, start=START)
    cut = 1440 * 150
    changed = full.copy()
    changed["c"][cut:] += 50
    changed["h"][cut:] += 60
    changed["l"][cut:] -= 10
    a, b, m = sim.Market(full), sim.Market(changed), fake_macro()
    limit = int(a.utc[cut])
    later = strategies.Macro(*(s._replace(value=np.where(s.available > limit, s.value + 9,
                                                         s.value)) for s in m))
    x, y = every(a, m), every(b, later)
    seen = 0
    for k in x:
        past = [s for s in x[k][1] if s.t <= limit]
        assert past == [s for s in y[k][1] if s.t <= limit], k
        seen += len(past)
    assert seen > 500


def test_one_decision_a_day_at_eight_utc_with_a_fixed_hold():
    out = every(sim.Market(bars(1440 * 120, seed=3, start=START)), fake_macro())
    for k, (_, v) in out.items():
        t = [s.t for s in v]
        assert len(t) == len(set(t)) and all(x % 86400 == 8 * 3600 for x in t), k
        assert all(s.hold_hours == 24 and s.stop > 0 for s in v)


def test_preregistration_is_bounded_and_matches_the_code():
    from research.strategy_intelligence_v2 import experiment
    fams = experiment.PREREG["families"]
    made = every(sim.Market(bars(1440 * 120, start=START)), fake_macro())
    for f in "MF":
        assert len(fams[f]["configurations"]) <= 24
        assert sorted(k for k in made if k[0] == f) == sorted(fams[f]["configurations"])
    assert sum(len(v["configurations"]) for v in fams.values()) == experiment.PREREG[
        "multiple_testing"]["selection_configurations"]
    assert experiment.SPAN[1] == sim.ts("2026-01-01")


def test_research_cannot_reach_the_app_broker_or_network():
    banned = {"app", "socket", "requests", "httpx", "urllib", "subprocess", "http"}
    for path in HERE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import) else
                     [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            assert not {n.split(".")[0] for n in names} & banned, path.name


def test_installed_shadow_candidates_keep_their_frozen_digest():
    from research.shadow import freeze
    assert len([freeze.load(p.stem) for p in freeze.DIR.glob("*.json")]) == 2
    assert datetime.fromtimestamp(START, UTC).hour == 0
