"""End-to-end deterministic replay, counters, breakdowns, reproducibility
(§§8, 16, 18, 19, 21)."""

from decimal import Decimal

from app.backtest import BACKTEST_VERSION, BacktestConfig, run_backtest
from app.backtest.dataset import DATASET_VERSION_PREFIX
from app.backtest.models import BacktestReport, Outcome
from app.features import FEATURE_VERSION
from app.risk import RISK_VERSION
from app.signals import STRATEGY_VERSION

from .conftest import tight_uptrend, uptrend

D = Decimal
KEY = ("BTCUSDT", "H1")


def _report(config=None):
    kwargs = {"config": config} if config is not None else {}
    return run_backtest({KEY: uptrend(200)}, **kwargs)


def test_report_shape_and_frozen_identifiers():
    r = _report()
    assert r.backtest_version == BACKTEST_VERSION
    assert r.dataset_version.startswith(DATASET_VERSION_PREFIX + ":")
    assert r.symbols == ("BTCUSDT",)
    assert r.timeframes == ("H1",)
    assert r.counters.accepted_signals > 0
    for trade in r.trades:
        assert len(trade.target_outcomes) == 3
        assert [o.target_level for o in trade.target_outcomes] == [1, 2, 3]
        assert [o.target_rr for o in trade.target_outcomes] == [2, 3, 4]


def test_no_wall_clock_or_random_fields_in_pure_report():
    assert "id" not in BacktestReport.model_fields
    assert "created_at" not in BacktestReport.model_fields


def test_zero_accepted_trade_report_records_authoritative_pipeline_versions():
    r = run_backtest({KEY: tight_uptrend(200)})
    assert r.counters.accepted_signals == 0
    assert r.trades == ()
    assert r.signal_coverage == Decimal(0)
    # exact versions of the pipeline that actually ran — from the authoritative
    # exported constants, not hardcoded literals
    assert r.strategy_version == STRATEGY_VERSION == "trend-baseline-v0.1"
    assert r.feature_version == FEATURE_VERSION == "features-v0.1"
    assert r.risk_version == RISK_VERSION == "risk-v0.1"


def test_report_exposes_base_series_scope():
    r = _report()
    assert r.base_series == (KEY,)


def test_counters_reconcile():
    c = _report().counters
    assert c.decision_opportunities == c.phase4_no_trade + c.phase4_directional_candidates
    assert (
        c.phase4_directional_candidates
        == c.incomplete_signal_entries + c.phase5_no_trade + c.accepted_signals
    )


def test_signal_coverage_definition():
    r = _report()
    c = r.counters
    assert r.signal_coverage == D(c.accepted_signals) / D(c.decision_opportunities)


def test_trades_sorted_deterministically():
    r = _report()
    keys = [(t.analysis_open_time, t.symbol, t.timeframe, t.side) for t in r.trades]
    assert keys == sorted(keys)


def test_policy_reconciliation_holds():
    r = _report()
    for pm in (r.tp1, r.tp2, r.tp3):
        o = pm.overall
        assert o.wins + o.losses + o.expired == o.evaluated_signals
        assert sum(g.evaluated_signals for _, g in pm.by_symbol) == o.evaluated_signals
        assert sum(g.evaluated_signals for _, g in pm.by_timeframe) == o.evaluated_signals
        assert sum(g.evaluated_signals for _, g in pm.by_side) == o.evaluated_signals


def test_deterministic_repeat():
    assert _report() == _report()


def test_input_mapping_order_does_not_change_output():
    s_btc = uptrend(160, symbol="BTCUSDT")
    s_eth = uptrend(160, symbol="ETHUSDT", start_price=50.0)
    a = run_backtest({("BTCUSDT", "H1"): s_btc, ("ETHUSDT", "H1"): s_eth})
    b = run_backtest({("ETHUSDT", "H1"): s_eth, ("BTCUSDT", "H1"): s_btc})
    assert a == b
    assert a.symbols == ("BTCUSDT", "ETHUSDT")


def test_cost_config_changes_net_metrics_but_not_dataset_hash():
    default = _report()
    zero = _report(BacktestConfig(fee_bps=D("0"), slippage_bps=D("0"), spread_bps=D("0")))

    assert default.dataset_version == zero.dataset_version
    assert default.config != zero.config

    # zero-cost: every evaluated outcome has net_r == gross_r
    zero_evaluated = [
        o
        for t in zero.trades
        for o in t.target_outcomes
        if o.outcome is not Outcome.INSUFFICIENT_DATA
    ]
    assert zero_evaluated
    assert all(o.net_r == o.gross_r for o in zero_evaluated)

    # default cost: at least one evaluated outcome differs gross vs net
    default_evaluated = [
        o
        for t in default.trades
        for o in t.target_outcomes
        if o.outcome is not Outcome.INSUFFICIENT_DATA
    ]
    assert any(o.net_r != o.gross_r for o in default_evaluated)


def test_all_trade_arithmetic_is_decimal():
    for t in _report().trades:
        assert isinstance(t.reference_entry, Decimal)
        assert isinstance(t.risk_distance, Decimal)
        for o in t.target_outcomes:
            if o.outcome is not Outcome.INSUFFICIENT_DATA:
                for v in (o.entry_fill, o.exit_fill, o.fee_cost, o.gross_r, o.net_r):
                    assert isinstance(v, Decimal)
