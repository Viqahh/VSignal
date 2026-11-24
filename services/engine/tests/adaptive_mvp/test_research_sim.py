"""The research simulator: canonical parity, no lookahead, conservative fills."""

import pytest

np = pytest.importorskip("numpy")

from datetime import UTC, datetime, timedelta  # noqa: E402
from decimal import Decimal  # noqa: E402

from app.cross_asset.runtime import _direction, _features, _score  # noqa: E402
from app.multi_strategy.domain import StrategyFamily  # noqa: E402
from research.adaptive_mvp import sim  # noqa: E402
from research.adaptive_mvp.data import DTYPE, resample, server_offset, to_utc  # noqa: E402


def bars(n=6000, seed=1, start=1735779600):
    rng = np.random.default_rng(seed)
    c = np.round(2600 + np.cumsum(rng.normal(0, .4, n)), 2)
    b = np.zeros(n, DTYPE)
    b["t"] = start + 60 * np.arange(n)
    b["c"] = c
    b["o"] = np.append(c[0], c[:-1])
    b["h"] = np.maximum(b["o"], b["c"]) + .1
    b["l"] = np.minimum(b["o"], b["c"]) - .1
    b["spread"] = 20
    return b


def test_direction_matches_the_canonical_engine():
    m15 = resample(bars(), 900)
    direction, _, _ = sim.canonical(m15["c"])
    for k in range(60, len(m15), 7):
        closes = [Decimal(str(round(x, 2))) for x in m15["c"][max(0, k - 119):k + 1]]
        score, _ = _score(_features(closes), StrategyFamily.TREND_FOLLOWING)
        want = {"BUY": 1, "SELL": -1, "NO_TRADE": 0}[_direction(score).value]
        assert direction[k] == want, k


def test_signals_do_not_change_when_the_future_changes():
    full = bars()
    cut = 4500
    changed = full.copy()
    changed["c"][cut:] += 50
    changed["h"][cut:] += 60
    changed["l"][cut:] -= 10
    limit = full["t"][cut]
    for tf in ("M15", "H1"):
        a, b = sim.Frame(full, tf), sim.Frame(changed, tf)
        done = a.bars["t"] + a.sec <= limit
        assert (a.direction[done] == b.direction[done]).all()
        for name in sim.FILTERS:
            assert (a.filters[name][done] == b.filters[name][done]).all(), name
        for g in sim.GEOMETRIES:
            np.testing.assert_array_equal(a.geometry(g)[0][done], b.geometry(g)[0][done])


def flat(n=200):
    b = np.zeros(n, DTYPE)
    b["t"] = 1735779600 + 60 * np.arange(n)
    b["o"] = b["h"] = b["l"] = b["c"] = 2600
    b["spread"] = 20
    return b


@pytest.mark.parametrize("d", [1, -1])
def test_one_minute_holding_both_levels_is_a_stop_with_slippage(d):
    b = flat()
    b["h"][5], b["l"][5] = 2610, 2590
    mk = sim.Market(b)
    entry, risk, _, reason, net, *_, amb = sim.resolve(mk, 2, d, 4, 6, sim.Rules(), sim.BASE)
    assert reason == "SL" and amb
    # planned loss 4 + entry slip .20 + stop slip .12 + commission .10
    assert net == pytest.approx(-(4 + .20 + .12 + .10))


def test_gap_through_a_stop_fills_at_the_worse_open_and_rollover_is_charged():
    b = flat()
    b["o"][10:] = b["h"][10:] = b["l"][10:] = b["c"][10:] = 2590
    mk = sim.Market(b)
    _, _, _, reason, net, *_ = sim.resolve(mk, 0, 1, 4, 6, sim.Rules(), sim.BASE)
    assert reason == "SL" and net == pytest.approx(2590 - .12 - (2600 + .20 + .20) - .10)


def test_clock_is_gmt3_in_us_summer_and_gmt2_in_winter():
    def off(y, m, d):
        return server_offset(int(datetime(y, m, d, tzinfo=UTC).timestamp())) // 3600
    assert off(2024, 7, 1) == 3 and off(2024, 1, 10) == 2
    # US DST started 10 Mar 2024, three weeks before Europe
    assert off(2024, 3, 12) == 3
    t = int((datetime(2024, 7, 1, 12, tzinfo=UTC) + timedelta(hours=3)).timestamp())
    assert to_utc(np.array([t]))[0] == int(datetime(2024, 7, 1, 12, tzinfo=UTC).timestamp())


def test_daily_caps_and_reentry_bound_the_stream():
    b = bars(20000, seed=3)
    mk = sim.Market(b)
    span = (0, 2**40)
    loose = sim.run(mk, "M15", "NONE", "FIX_BASE", span, sim.Rules(max_day=50, reentry=50))
    tight = sim.run(mk, "M15", "NONE", "FIX_BASE", span, sim.Rules(reentry=0))
    assert len(tight) < len(loose)
    days: dict[int, list] = {}
    for t in tight:
        days.setdefault(sim.jakarta_day(t.entry_utc), []).append(t)
    for rows in days.values():
        assert len(rows) <= 3
        assert all(r.reason != "SL" for r in rows[:-1])
    assert all(x.exit_utc <= y.entry_utc for x, y in zip(loose, loose[1:], strict=False))
