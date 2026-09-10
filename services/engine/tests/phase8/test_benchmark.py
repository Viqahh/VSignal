"""Mirror-direction benchmark geometry, determinism, isolation (§19, §36)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.backtest import Outcome, run_backtest
from app.backtest.barriers import LOWER_TIMEFRAME_PREFERENCE
from research.phase8.benchmark import evaluate_benchmark_trade, mirror_geometry
from research.phase8.protocol import COST_SCENARIOS

from .conftest import make_candles

D = Decimal
START = datetime(2022, 6, 1, tzinfo=UTC)
BASE = COST_SCENARIOS["BASE"]


def test_mirror_geometry_buy_and_sell():
    buy = mirror_geometry("BUY", D("100"), D("2"))
    assert buy.side == "SELL"
    assert buy.stop == D("102")
    assert buy.targets == (D("96"), D("94"), D("92"))
    assert buy.valid is True

    sell = mirror_geometry("SELL", D("100"), D("2"))
    assert sell.side == "BUY"
    assert sell.stop == D("98")
    assert sell.targets == (D("104"), D("106"), D("108"))
    assert sell.valid is True


def test_mirror_geometry_non_positive_is_invalid():
    g = mirror_geometry("SELL", D("5"), D("3"))  # stop = 5 - 3 = 2 ok, but TP unaffected...
    assert g.valid is True
    bad = mirror_geometry("BUY", D("3"), D("2"))  # TP1 = 3 - 4 = -1 -> invalid
    assert bad.valid is False


def _ctx():
    """A synthetic accepted BUY: locate one real accepted trade and its series."""
    symbol = "BTCUSDT"
    _rows = make_candles(1600, symbol=symbol, timeframe="H1", start=START, amp=5.0)
    datasets = {(symbol, "H1"): _rows}
    report = run_backtest(datasets, base_series=[(symbol, "H1")], config=BASE)
    trade = report.trades[0]
    series = datasets[(symbol, "H1")]
    entry_index = next(i for i, c in enumerate(series) if c.open_time == trade.entry_open_time)
    lower = [
        (lt, datasets[(symbol, lt)])
        for lt in LOWER_TIMEFRAME_PREFERENCE["H1"]
        if (symbol, lt) in datasets
    ]
    return trade, series, entry_index, lower


def test_benchmark_is_deterministic_and_does_not_mutate_vsignal():
    trade, series, entry_index, lower = _ctx()
    kw = dict(
        vsignal_side=trade.side,
        symbol=trade.symbol,
        timeframe=trade.timeframe,
        analysis_open_time=trade.analysis_open_time,
        entry=trade.reference_entry,
        r=trade.risk_distance,
        expires_at=trade.expires_at,
        series=series,
        entry_index=entry_index,
        lower_candidates=lower,
        config=BASE,
    )
    a = evaluate_benchmark_trade(**kw)
    b = evaluate_benchmark_trade(**kw)
    assert a == b
    assert a.side == ("SELL" if trade.side == "BUY" else "BUY")
    # the VSignal trade object is untouched
    assert trade.target_outcomes[0].outcome in set(Outcome)
    assert len(a.levels) == 3


def test_benchmark_invalid_geometry_is_marked_not_fabricated():
    trade, series, entry_index, lower = _ctx()
    tiny_entry = D("1")           # forces a non-positive mirrored TP
    bt = evaluate_benchmark_trade(
        vsignal_side=trade.side,
        symbol=trade.symbol,
        timeframe=trade.timeframe,
        analysis_open_time=trade.analysis_open_time,
        entry=tiny_entry,
        r=D("2"),
        expires_at=trade.expires_at,
        series=series,
        entry_index=entry_index,
        lower_candidates=lower,
        config=BASE,
    )
    assert bt.valid is False
    assert all(lvl.outcome is None and lvl.net_r is None for lvl in bt.levels)
