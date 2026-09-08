from app.signals.engine import evaluate_signal

from .conftest import full_bear_row, full_bull_row, ready_row


def test_directional_contribution_sum_equals_raw_score():
    d = evaluate_signal(full_bull_row(rsi14=50.0))  # no penalty
    directional = [c for c in d.contributions if "PENALTY" not in c.rule_id]
    assert sum(c.score for c in directional) == d.raw_score


def test_full_trend_stack_not_double_counted():
    d = evaluate_signal(full_bull_row())
    ids = [c.rule_id for c in d.contributions]
    assert "TREND_FULL_BULL" in ids
    assert "TREND_EMA20_ABOVE_EMA50" not in ids
    assert "PRICE_ABOVE_EMA100" not in ids


def test_penalty_contribution_only_present_when_applied():
    no_pen = evaluate_signal(full_bull_row(rsi14=60.0))
    assert all("PENALTY" not in c.rule_id for c in no_pen.contributions)

    pen = evaluate_signal(ready_row(
        ema20=103, ema50=102, ema100=101, close_vs_ema100=0.02,
        ema20_slope=0.001, ema50_slope=0.001, rsi14=80.0,
    ))
    assert [c.rule_id for c in pen.contributions][-1] == "RSI_LONG_EXTREME_PENALTY"


def test_sum_including_penalty_equals_technical_score():
    d = evaluate_signal(ready_row(
        ema20=103, ema50=102, ema100=101, close_vs_ema100=0.02,
        ema20_slope=0.001, ema50_slope=0.001, rsi14=80.0,
    ))
    assert sum(c.score for c in d.contributions) == d.technical_score


def test_deterministic_contribution_order_for_full_bull():
    d = evaluate_signal(full_bull_row())
    assert [c.rule_id for c in d.contributions] == [
        "TREND_FULL_BULL",
        "EMA_SLOPE_BULL",
        "RSI_BULL_ZONE",
        "ADX_BULL_CONFIRM",
        "BREAKOUT_HIGH20",
        "VOLUME_BREAKOUT_CONFIRM",
    ]


def test_deterministic_contribution_order_for_full_bear():
    d = evaluate_signal(full_bear_row())
    assert [c.rule_id for c in d.contributions] == [
        "TREND_FULL_BEAR",
        "EMA_SLOPE_BEAR",
        "RSI_BEAR_ZONE",
        "ADX_BEAR_CONFIRM",
        "BREAKDOWN_LOW20",
        "VOLUME_BREAKDOWN_CONFIRM",
    ]


def test_penalty_is_last_in_order():
    d = evaluate_signal(ready_row(
        ema20=101, ema50=102, ema100=103, close_vs_ema100=-0.02,
        ema20_slope=-0.001, ema50_slope=-0.001, rsi14=20.0,
    ))
    assert d.contributions[-1].rule_id == "RSI_SHORT_EXTREME_PENALTY"


def test_no_zero_score_contributions_and_no_duplicates():
    for row in (full_bull_row(), full_bear_row(), ready_row()):
        d = evaluate_signal(row)
        assert all(c.score != 0 for c in d.contributions)
        ids = [c.rule_id for c in d.contributions]
        assert len(ids) == len(set(ids))


def test_neutral_row_has_empty_contributions_and_score_zero():
    d = evaluate_signal(ready_row())
    assert d.contributions == ()
    assert d.raw_score == 0
    assert d.technical_score == 0
