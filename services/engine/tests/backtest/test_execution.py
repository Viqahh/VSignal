"""Golden cost arithmetic (§9, §22 Costs). Exact Decimal, no rounding."""

from decimal import Decimal

from app.backtest import BacktestConfig
from app.backtest.execution import execute

D = Decimal

# spec example
CFG = BacktestConfig(fee_bps=D("10"), slippage_bps=D("2"), spread_bps=D("4"))
ENTRY = D("100")
EXIT = D("110")
RD = D("5")


def _run(side, config=CFG, exit_reference=EXIT):
    return execute(
        side=side,
        reference_entry=ENTRY,
        exit_reference=exit_reference,
        risk_distance=RD,
        config=config,
    )


def test_buy_exact_fills_fees_and_net():
    r = _run("BUY")
    # adverse_rate = (4/2 + 2) / 10000 = 0.0004 ; fee_rate = 0.001
    assert r.entry_fill == D("100.04")
    assert r.exit_fill == D("109.956")
    assert r.fee_cost == D("0.209996")
    assert r.gross_pnl == D("10")
    assert r.net_pnl == D("9.706004")
    assert r.gross_r == D("2")
    assert r.net_r == D("9.706004") / D("5")
    assert r.net_r == D("1.9412008")


def test_sell_mirrors_buy():
    r = _run("SELL")
    assert r.entry_fill == D("99.96")
    assert r.exit_fill == D("110.044")
    assert r.fee_cost == D("0.210004")
    assert r.gross_pnl == D("-10")
    assert r.net_pnl == D("-10.294004")
    assert r.gross_r == D("-2")
    assert r.net_r == D("-10.294004") / D("5")


def test_zero_cost_config_net_equals_gross():
    zero = BacktestConfig(fee_bps=D("0"), slippage_bps=D("0"), spread_bps=D("0"))
    for side in ("BUY", "SELL"):
        r = execute(
            side=side,
            reference_entry=D("100"),
            exit_reference=D("103.5"),
            risk_distance=D("2"),
            config=zero,
        )
        assert r.entry_fill == D("100")
        assert r.exit_fill == D("103.5")
        assert r.fee_cost == D("0")
        assert r.net_pnl == r.gross_pnl
        assert r.net_r == r.gross_r


def test_all_cost_fields_are_decimal():
    r = _run("BUY")
    fields = (r.entry_fill, r.exit_fill, r.fee_cost, r.gross_pnl, r.net_pnl, r.gross_r, r.net_r)
    for value in fields:
        assert isinstance(value, Decimal)
