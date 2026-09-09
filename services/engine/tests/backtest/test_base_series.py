"""Base backtest series vs auxiliary lower-timeframe resolver data (§1)."""

from decimal import Decimal

import pytest

from app.backtest import BacktestInputError, run_backtest
from app.backtest.models import Outcome, Resolution

from .conftest import covering_lower, uptrend

D = Decimal


def test_default_treats_every_series_as_base():
    r = run_backtest(
        {
            ("BTCUSDT", "H1"): uptrend(160),
            ("ETHUSDT", "H1"): uptrend(160, symbol="ETHUSDT"),
        }
    )
    assert set(r.base_series) == {("BTCUSDT", "H1"), ("ETHUSDT", "H1")}
    assert r.symbols == ("BTCUSDT", "ETHUSDT")


def test_auxiliary_series_does_not_generate_signals_or_scope():
    h4 = uptrend(200, timeframe="H4")
    m15 = uptrend(200, timeframe="M15", start_price=100.0)

    only_h4 = run_backtest({("BTCUSDT", "H4"): h4})
    with_aux = run_backtest(
        {("BTCUSDT", "H4"): h4, ("BTCUSDT", "M15"): m15},
        base_series=[("BTCUSDT", "H4")],
    )

    # M15 is auxiliary: scope, counters, trades, breakdowns are H4-only
    assert with_aux.base_series == (("BTCUSDT", "H4"),)
    assert with_aux.symbols == ("BTCUSDT",)
    assert with_aux.timeframes == ("H4",)
    assert with_aux.counters == only_h4.counters
    assert {t.timeframe for t in with_aux.trades} == {"H4"}
    for pm in (with_aux.tp1, with_aux.tp2, with_aux.tp3):
        assert [tf for tf, _ in pm.by_timeframe] == ["H4"]
    assert with_aux.start_date == only_h4.start_date
    assert with_aux.end_date == only_h4.end_date

    # but the auxiliary data still changes the dataset hash (it is validated + hashed)
    assert with_aux.dataset_version != only_h4.dataset_version


def test_auxiliary_m15_still_resolves_an_ambiguous_h4_outcome():
    base = uptrend(200, timeframe="H4")
    r0 = run_backtest({("BTCUSDT", "H4"): base})
    trade = r0.trades[0]
    idx = next(i for i, c in enumerate(base) if c.open_time == trade.analysis_open_time)

    stop = trade.stop
    tp1 = trade.target_outcomes[0].target_price
    # make one later H4 candle span BOTH stop and TP1 (open strictly between)
    amb_i = idx + 3
    amb = base[amb_i]
    open_px = amb.open
    mutated = list(base)
    mutated[amb_i] = amb.model_copy(
        update={
            "open": open_px,
            "high": tp1 + D("1"),
            "low": stop - D("1"),
            "close": open_px,
        }
    )

    no_aux = run_backtest({("BTCUSDT", "H4"): mutated}, base_series=[("BTCUSDT", "H4")])
    t_no_aux = next(t for t in no_aux.trades if t.analysis_open_time == trade.analysis_open_time)
    assert t_no_aux.target_outcomes[0].outcome is Outcome.LOSS
    assert t_no_aux.target_outcomes[0].resolution is Resolution.AMBIGUOUS_SL_FIRST

    # 16 M15 candles fully covering that H4 candle; the first shows TARGET first
    m15 = covering_lower(
        mutated[amb_i],
        "M15",
        [(float(open_px), float(tp1) + 1.0, float(open_px) - 0.5, float(tp1) + 0.5)]
        + [(float(open_px), float(open_px) + 0.5, float(open_px) - 0.5, float(open_px))] * 15,
    )
    with_aux = run_backtest(
        {("BTCUSDT", "H4"): mutated, ("BTCUSDT", "M15"): m15},
        base_series=[("BTCUSDT", "H4")],
    )
    t_aux = next(t for t in with_aux.trades if t.analysis_open_time == trade.analysis_open_time)
    assert t_aux.target_outcomes[0].outcome is Outcome.WIN
    assert t_aux.target_outcomes[0].resolution is Resolution.LOWER_TIMEFRAME_TARGET

    # auxiliary-only: base counters/scope unchanged vs the no-aux run
    assert with_aux.counters == no_aux.counters
    assert with_aux.timeframes == ("H4",)
    assert with_aux.dataset_version != no_aux.dataset_version

    # changing auxiliary M15 market data still changes dataset_version
    m15_changed = list(m15)
    m15_changed[5] = m15_changed[5].model_copy(update={"close": m15_changed[5].close + D("0.01")})
    with_aux_changed = run_backtest(
        {("BTCUSDT", "H4"): mutated, ("BTCUSDT", "M15"): m15_changed},
        base_series=[("BTCUSDT", "H4")],
    )
    assert with_aux_changed.dataset_version != with_aux.dataset_version


def test_changing_base_series_selection_changes_run_scope_deterministically():
    ds = {
        ("BTCUSDT", "H1"): uptrend(160),
        ("ETHUSDT", "H1"): uptrend(160, symbol="ETHUSDT", start_price=50.0),
    }
    both = run_backtest(ds)
    btc_only = run_backtest(ds, base_series=[("BTCUSDT", "H1")])

    assert both.base_series == (("BTCUSDT", "H1"), ("ETHUSDT", "H1"))
    assert btc_only.base_series == (("BTCUSDT", "H1"),)
    assert btc_only.symbols == ("BTCUSDT",)
    assert btc_only.dataset_version == both.dataset_version  # same data
    assert btc_only.counters != both.counters
    assert run_backtest(ds, base_series=[("BTCUSDT", "H1")]) == btc_only  # deterministic


@pytest.mark.parametrize(
    "base_series",
    [
        [],
        [("btcusdt", "H1")],
        [("BTCUSDT", "h1")],
        [("BTCUSDT", "H1"), ("BTCUSDT", "H1")],
        [("BTCUSDT", "H4")],  # not in datasets
        [("BTCUSDT",)],
        ["BTCUSDT/H1"],
    ],
)
def test_invalid_base_series_rejected(base_series):
    with pytest.raises(BacktestInputError):
        run_backtest({("BTCUSDT", "H1"): uptrend(120)}, base_series=base_series)
