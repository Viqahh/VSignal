"""Strategy research: parity with the frozen simulator, no lookahead, honest fills, isolation."""

import ast
import struct
import zlib
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from research.adaptive_mvp import sim  # noqa: E402
from research.strategy_intelligence import engine, signals, ticks  # noqa: E402
from tests.adaptive_mvp.test_research_sim import bars, flat  # noqa: E402

SPAN = (0, 2**40)
ROOT = Path(engine.__file__).parent


def fake_fx(mk):
    rng = np.random.default_rng(3)
    t = mk.frames["H1"].close_utc
    return {s: dict(zip((int(x) for x in t), p * np.exp(np.cumsum(rng.normal(0, .001, len(t)))),
                        strict=True)) for s, p in
            (("EURUSD", 1.1), ("GBPUSD", 1.3), ("USDJPY", 150.))}


def every_signal(mk, fx):
    return {**signals.family_a(mk), **signals.family_b(mk, fx), **signals.family_c(mk),
            **signals.family_d(mk)}


@pytest.mark.parametrize("tf,geometry,entry", [("M15", "FIX_BASE", "NONE"),
                                               ("M15", "ATR2_2R", "MTF"), ("H1", "FIX_TF", "NONE")])
@pytest.mark.parametrize("rules", [sim.Rules(), sim.Rules(reentry=0), sim.Rules(risk_limited=True)])
def test_replay_equals_the_frozen_simulator(tf, geometry, entry, rules):
    mk = sim.Market(bars(30000, seed=5))
    got = engine.replay(mk, tf, engine.canonical_signals(mk, tf, geometry, entry), SPAN, rules)
    want = sim.run(mk, tf, entry, geometry, SPAN, rules)
    assert len(want) >= 3
    # Only the regime tag may differ: it is always read from the H1 frame here.
    strip = lambda ts: [{**vars(t), "vol_high": None} for t in ts]  # noqa: E731
    assert strip(got) == strip(want)


def test_no_signal_changes_when_the_future_changes():
    full = bars(90000, seed=7)
    cut = 70000
    changed = full.copy()
    changed["c"][cut:] += 50
    changed["h"][cut:] += 60
    changed["l"][cut:] -= 10
    a, b = sim.Market(full), sim.Market(changed)
    fx = fake_fx(a)
    limit = int(a.utc[cut])
    x, y = every_signal(a, fx), every_signal(b, fx)
    seen = 0
    for key in x:
        past = [s for s in x[key][1] if s.t <= limit]
        assert past == [s for s in y[key][1] if s.t <= limit], key
        seen += len(past)
    assert seen > 1000


def test_cross_market_signals_need_a_bar_completed_at_the_decision():
    mk = sim.Market(bars(60000, seed=7))
    fx = fake_fx(mk)
    gone = int(mk.frames["H1"].close_utc[700])
    for s in fx:
        fx[s] = {t: v for t, v in fx[s].items() if t != gone}
    assert all(s.t != gone for _, v in signals.family_b(mk, fx).values() for s in v)


def test_opening_range_follows_daylight_saving():
    mk = sim.Market(bars(60000, seed=2, start=1740787200))   # spans 30 Mar 2025
    times = [s.t for k, (_, v) in signals.family_a(mk).items() if "LDN_OR30/BREAK" in k for s in v]
    zone = signals.LONDON
    from datetime import UTC, datetime
    local = [datetime.fromtimestamp(t, UTC).astimezone(zone) for t in times]
    assert {x.utcoffset().total_seconds() for x in local} == {0, 3600}
    assert all(8.5 < x.hour + x.minute / 60 <= 11.5 for x in local)


@pytest.mark.parametrize("d", [1, -1])
def test_limit_needs_trade_through_and_cannot_win_in_its_own_minute(d):
    b = flat()
    mk = sim.Market(b)
    s = signals.Signal(0, d, 4.0, 4.0, 24)
    fill = engine.limit_fill(mk, 0.25, 15)
    assert fill(2, s, sim.Rules(), sim.BASE) is None
    quote = 2600.2 if d > 0 else 2600.0
    touch = quote - d * 1.0
    side = "l" if d > 0 else "h"
    mk.m1[side][5] = touch - (0.2 if d > 0 else 0)                # exact touch: not filled
    assert fill(2, s, sim.Rules(), sim.BASE) is None
    mk.m1[side][5] -= d * 0.10
    mk.m1["h" if d > 0 else "l"][5] = 2600 + d * 50               # would be a target if allowed
    got, at = fill(2, s, sim.Rules(), sim.BASE)
    assert at == mk.utc[5] and got[0] == pytest.approx(touch) and got[3] != "TP"
    mk.m1[side][5] = 2600 - d * 50                                # runs through stop: counted
    got, _ = fill(2, s, sim.Rules(), sim.BASE)
    assert got[3] == "SL" and got[4] < -4


def test_deviation_cap_refuses_moved_price():
    mk = sim.Market(flat())
    s = signals.Signal(0, 1, 4.0, 4.0, 24)
    assert engine.deviation_fill(mk, 0.1)(5, s, sim.Rules(), sim.BASE) is not None
    mk.m1["o"][5] += 1
    assert engine.deviation_fill(mk, 0.1)(5, s, sim.Rules(), sim.BASE) is None


def test_family_wise_p_does_not_reward_luck():
    class T:
        def __init__(self, e, r):
            self.entry_utc, self.r = e, r
    week, false_alarms = 7 * 86400, 0
    for seed in range(20):
        rng = np.random.default_rng(seed)
        runs = {f"n{j}": [T(w * week, float(r)) for w, r in enumerate(rng.normal(0, 1, 150))]
                for j in range(60)}
        runs["edge"] = [T(w * week, float(r)) for w, r in enumerate(rng.normal(.8, 1, 150))]
        p = engine.max_t_pvalues(runs, (0, 150 * week), draws=300)
        assert p.pop("edge") < .01
        false_alarms += min(p.values()) <= .05
    # 60 pure-noise strategies: an unadjusted 5 % test would raise an alarm almost every time.
    assert false_alarms <= 5


def test_tick_columns_decode_and_missing_sides_carry_forward(tmp_path):
    ms = np.array([1_000_000, 250, 250], "<i8")
    bid, ask = np.array([2600., 0, 2601.]), np.array([2600.2, 2600.3, 0])
    zero = np.zeros(3, "<i8")
    cols = [ms, zero, zero, bid, ask, zero, np.zeros(3, "<f8")]
    blob = b"\0" * 17884 + b"".join(zlib.compress(c.tobytes()) for c in cols) + struct.pack("<Q", 0)
    path = tmp_path / "x.tkc"
    path.write_bytes(blob)
    t = ticks.decode(path)
    assert t["ms"].tolist() == [1_000_000, 1_000_250, 1_000_500]
    assert t["bid"].tolist() == [2600., 2600., 2601.]
    assert t["ask"].tolist() == [2600.2, 2600.3, 2600.3]


def test_research_cannot_reach_the_app_broker_or_network_and_never_loads_2026():
    banned = {"app", "socket", "requests", "httpx", "urllib", "subprocess", "http"}
    for path in ROOT.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import) else
                     [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            assert not {n.split(".")[0] for n in names} & banned, path.name
    from research.strategy_intelligence import experiment
    assert 2026 not in experiment.YEARS and experiment.SPAN[1] == sim.ts("2026-01-01")


def test_pre_registration_is_bounded_and_matches_the_code():
    from research.strategy_intelligence import experiment
    fams = experiment.PREREG["families"]
    sizes = {k: len(v["configurations"]) for k, v in fams.items()}
    assert all(n <= 24 for n in sizes.values())
    assert sum(sizes.values()) == experiment.PREREG["multiple_testing"]["total_configurations"]
    mk = sim.Market(bars(3000))
    made = every_signal(mk, fake_fx(mk))
    for fam in "ABCD":
        assert sorted(k for k in made if k[0] == fam) == sorted(fams[fam]["configurations"])


def test_hourly_rows_in_the_minute_file_are_excluded_and_refused_elsewhere(monkeypatch):
    from research.strategy_intelligence import experiment
    lo, hi = experiment.DEFECT
    clean = np.concatenate([bars(2000, start=lo - 3 * 86400), bars(2000, start=hi)])
    hourly = bars(23, start=lo)
    hourly["t"] = lo + 3600 * np.arange(23)
    hourly["spread"] = 0
    b = np.sort(np.concatenate([clean, hourly]), order="t")
    # Keep whole days of minutes only, as the real file has.
    day, n = np.unique(b["t"] // 86400, return_counts=True)
    b = b[np.isin(b["t"] // 86400, day[(n >= 100) | (day == lo // 86400)])]
    monkeypatch.setattr(experiment.data, "load", lambda years: b)
    a, c = experiment.markets()
    assert a.m1["t"].max() < lo and c.m1["t"].min() >= hi
    assert (np.concatenate([a.m1["spread"], c.m1["spread"]]) > 0).all()
    elsewhere = hourly.copy()
    elsewhere["t"] += hi + 30 * 86400 - lo
    b = np.concatenate([b, elsewhere])
    with pytest.raises(SystemExit, match="outside the known defect"):
        experiment.markets()


def test_a_trade_left_open_at_a_segment_end_is_not_counted():
    from research.strategy_intelligence import experiment
    mk = sim.Market(flat())
    s = signals.Signal(int(mk.utc[10]), 1, 50.0, 50.0, 24)
    assert engine.replay(mk, "M15", [s], SPAN)[0].reason == "EOD"
    assert experiment.replay([mk], "M15", [[s]], SPAN) == []
