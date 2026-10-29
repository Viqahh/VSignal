"""All prices and timestamps here are invented synthetic fixtures."""

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from research.perf_wr1.evaluator import Case, Plan, Quote, Range, evaluate


D = Decimal
T = datetime(2030, 1, 1, tzinfo=timezone.utc)


def plan(decision_id="a", direction="BUY", **changes):
    values = dict(
        decision_id=decision_id, decision_at=T, direction=direction,
        entry_limit=D("101") if direction == "BUY" else D("99"),
        stop=D("95") if direction == "BUY" else D("105"),
        target=D("103") if direction == "BUY" else D("97"),
        expires_at=T + timedelta(minutes=5), units=D("1"),
        entry_slippage=D("0"), exit_slippage=D("0"),
        commission_per_side=D("0"), other_fees=D("0"),
    )
    values.update(changes)
    return Plan(**values)


def quote(minute, bid, ask):
    bid, ask = D(bid), D(ask)
    return Quote(T + timedelta(minutes=minute), bid, ask, ask - bid)


def safe(start, end, direction="BUY"):
    values = ("99", "102", "100", "103") if direction == "BUY" else (
        "98", "100", "99", "102"
    )
    return Range(T + timedelta(minutes=start), T + timedelta(minutes=end), *(D(v) for v in values))


def case(decision_id="a", direction="BUY", events=None, **changes):
    if events is None:
        events = (
            (quote(1, "100", "101"), safe(1, 2), quote(2, "103", "104"))
            if direction == "BUY" else
            (quote(1, "99", "100"), safe(1, 2, direction), quote(2, "96", "97"))
        )
    return Case(plan(decision_id, direction, **changes), tuple(events))


def test_buy_sell_executable_sides_and_no_spread_double_count():
    result = evaluate((case(), case("b", "SELL")))
    assert [row["net"] for row in result["ledger"]] == ["2", "2"]
    assert result["counts"]["wins"] == 2
    assert result["win_rate"] == "1"
    assert result["label"] == "SYNTHETIC_TEST_ONLY"


@pytest.mark.parametrize("fee,outcome,net", [
    ("0", "WIN", "2"), ("1", "FLAT", "0"), ("2", "LOSS", "-2"),
])
def test_fee_sensitive_net_classification(fee, outcome, net):
    result = evaluate((case(commission_per_side=D(fee)),))
    assert result["ledger"][0]["outcome"] == outcome
    assert result["ledger"][0]["net"] == net


def test_slippage_and_other_fees_are_explicit():
    row = evaluate((case(
        events=(quote(1, "99", "100"), Range(
            T + timedelta(minutes=1), T + timedelta(minutes=2),
            D("98"), D("102"), D("99"), D("103")
        ), quote(2, "103", "104")),
        entry_slippage=D("0.5"), exit_slippage=D("0.5"), other_fees=D("3")
    ),))["ledger"][0]
    assert (row["outcome"], row["net"]) == ("LOSS", "-1")


def test_stop_and_expiry_need_executable_side():
    stopped = case(events=(quote(1, "100", "101"), safe(1, 2), quote(2, "94", "95")))
    expired = case("b", events=(quote(1, "100", "101"), safe(1, 5), quote(5, "101", "102")))
    result = evaluate((stopped, expired))
    assert {row["state"] for row in result["ledger"]} == {"SL", "EXPIRY"}
    assert result["counts"]["closed_adjudicable"] == 2
    assert result["counts"]["losses"] == 1
    assert result["counts"]["flats"] == 1


def test_no_retrospective_or_expiry_time_fill():
    unfilled = case(events=(quote(1, "102", "103"), quote(5, "100", "101")))
    result = evaluate((unfilled,))
    assert result["counts"]["unfilled"] == 1
    assert result["denominator"] == 0
    assert result["win_rate"] is None
    assert result["rate_status"] == "N/A"


@pytest.mark.parametrize("direction,entry", [
    ("BUY", quote(1, "94", "101")),
    ("SELL", quote(1, "99", "106")),
])
def test_stop_already_crossed_on_fill_quote_is_non_adjudicable(direction, entry):
    later_tp = quote(2, "103", "104") if direction == "BUY" else quote(2, "96", "97")
    result = evaluate((case(direction=direction, events=(entry, later_tp)),))
    assert result["ledger"][0]["state"] == "AMBIGUOUS"
    assert result["counts"]["filled"] == 1
    assert result["counts"]["closed_adjudicable"] == 0
    assert result["win_rate"] is None


@pytest.mark.parametrize("direction,slippage", [("BUY", "3"), ("SELL", "3")])
def test_slippage_adjusted_entry_must_respect_limit_and_target(direction, slippage):
    with pytest.raises(ValueError, match="slippage-adjusted fill"):
        evaluate((case(direction=direction, entry_slippage=D(slippage)),))


@pytest.mark.parametrize("direction,events", [
    ("BUY", (quote(1, "100", "101"), quote(2, "103", "104"))),
    ("SELL", (quote(1, "99", "100"), quote(5, "99", "100"))),
])
def test_missing_intratrade_coverage_is_unresolved(direction, events):
    row = evaluate((case(direction=direction, events=events),))["ledger"][0]
    assert row["state"] == "UNRESOLVED"
    assert row["net"] is None


def test_contiguous_safe_coverage_allows_adjudication():
    row = evaluate((case(events=(
        quote(1, "100", "101"), safe(1, 2), safe(2, 5), quote(5, "101", "102")
    )),))["ledger"][0]
    assert (row["state"], row["outcome"], row["net"]) == ("EXPIRY", "FLAT", "0")


def test_gap_between_safe_envelopes_is_unresolved():
    row = evaluate((case(events=(
        quote(1, "100", "101"), safe(1, 2), safe(3, 5), quote(5, "103", "104")
    )),))["ledger"][0]
    assert row["state"] == "UNRESOLVED"
    assert row["net"] is None


def test_overlapping_and_contradictory_coverage_fail_closed():
    with pytest.raises(ValueError, match="chronological"):
        evaluate((case(events=(
            quote(1, "100", "101"), safe(1, 3), safe(2, 4), quote(4, "103", "104")
        )),))
    with pytest.raises(ValueError, match="contradicts"):
        evaluate((case(events=(
            quote(1, "100", "101"), Range(
                T + timedelta(minutes=1), T + timedelta(minutes=2),
                D("96"), D("99"), D("97"), D("100")
            ), quote(2, "103", "104")
        )),))


def test_ambiguous_same_range_and_missing_expiry_quote_are_reported():
    ambiguous = case(events=(quote(1, "100", "101"), Range(
        T + timedelta(minutes=1), T + timedelta(minutes=3),
        D("94"), D("104"), D("95"), D("105")
    )))
    missing = case("b", events=(quote(1, "100", "101"),))
    result = evaluate((ambiguous, missing))
    assert result["counts"] == dict(decisions=2, eligible=2, filled=2,
        closed_adjudicable=0, wins=0, losses=0, flats=0, unfilled=0,
        ambiguous=1, unresolved=1, excluded=0)
    assert result["win_rate"] is None


def test_single_range_touch_cannot_invent_an_executable_exit():
    row = evaluate((case(events=(quote(1, "100", "101"), Range(
        T + timedelta(minutes=1), T + timedelta(minutes=3),
        D("99"), D("104"), D("100"), D("105")
    ))),))["ledger"][0]
    assert row["state"] == "UNRESOLVED"
    assert row["net"] is None


def test_explicit_exclusion_and_coverage():
    excluded = case("x", events=(), excluded_reason="SYNTHETIC_NO_PLAN")
    result = evaluate((case(), excluded, case("u", events=())))
    assert result["counts"]["decisions"] == 3
    assert result["counts"]["eligible"] == 2
    assert result["counts"]["filled"] == 1
    assert result["counts"]["excluded"] == 1
    assert result["counts"]["unfilled"] == 1
    assert (result["numerator"], result["denominator"], result["sample_size"]) == (1, 1, 1)


def test_duplicate_identity_and_byte_stability():
    first, second = case(), case("b", "SELL")
    a = evaluate((first, second, first))
    b = evaluate((second, first))
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert len(a["ledger"]) == 2
    assert a["ledger_hash"] == b["ledger_hash"]
    with pytest.raises(ValueError, match="conflicting duplicate"):
        evaluate((first, case(events=(quote(1, "100", "101"), quote(2, "94", "95")))))


@pytest.mark.parametrize("events", [
    (quote(2, "103", "104"), quote(1, "100", "101")),
    (quote(1, "100", "101"), quote(1, "100", "101")),
    (quote(1, "100", "101"), Range(
        T, T + timedelta(minutes=2), D("94"), D("104"), D("95"), D("105")
    )),
])
def test_out_of_order_or_overlapping_events_fail_closed(events):
    with pytest.raises(ValueError, match="chronological"):
        evaluate((case(events=events),))


@pytest.mark.parametrize("bad", [
    Quote(T + timedelta(minutes=1), D("101"), D("100"), D("-1")),
    Quote(T + timedelta(minutes=1), D("NaN"), D("101"), D("0")),
    Quote(T + timedelta(minutes=1), D("100"), D("101"), D("0")),
])
def test_invalid_quotes_fail_closed(bad):
    with pytest.raises(ValueError):
        evaluate((case(events=(bad,)),))


@pytest.mark.parametrize("changes", [
    {"stop": D("102")}, {"units": D("0")}, {"commission_per_side": D("NaN")},
    {"decision_at": datetime(2030, 1, 1)}, {"entry_limit": None},
])
def test_invalid_plan_or_missing_input_fails_closed(changes):
    with pytest.raises(ValueError):
        evaluate((case(**changes),))


def test_same_bar_without_order_is_never_forced_to_stop_or_target():
    row = evaluate((case(events=(quote(1, "100", "101"), Range(
        T + timedelta(minutes=1), T + timedelta(minutes=3),
        D("94"), D("104"), D("95"), D("105")
    ))),))["ledger"][0]
    assert row["state"] == "AMBIGUOUS"
    assert row["net"] is None
    assert "outcome" not in row


def test_excluded_case_cannot_hide_events():
    with pytest.raises(ValueError, match="excluded"):
        evaluate((replace(case(), plan=plan(excluded_reason="SYNTHETIC_NO_PLAN")),))
