"""Adaptive MVP settings: compatibility, effect of every control, and the safety floor."""

from __future__ import annotations

import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.local_gold_broker import BrokerUnavailable, SimulatedBook, SimulatedBroker
from app.local_gold_exec import (
    PRESETS,
    ExecSettings,
    ExecSignal,
    ExecStore,
    TimeframeSettings,
    close_expired_positions,
    limits_view,
    plan_entry,
    submit,
)

NOW = datetime.fromisoformat("2026-09-23T06:00:00+00:00")
OLD = {  # byte-for-byte the settings row the 24 Nov UAT build saved
    "mode": "DISABLED", "direction": "BOTH", "lot_mode": "MANUAL", "manual_lot": "0.01",
    "equity_divisor": 100000, "exit_mode": "MANUAL", "tp_distance": "6", "sl_distance": "4",
    "session_mode": "BROKER_HOURS", "session_start": "08:00", "session_end": "22:00",
    "daily_profit_target_pct": "3", "daily_loss_limit_pct": "2", "max_trades_per_day": 3,
    "max_concurrent": 2, "cooldown_minutes_after_tp": 60, "max_reentry_after_sl": 1,
    "close_after_24h": False, "max_spread": "0.30", "max_exposure_lots": "0.02",
    "auto_execute": False, "auto_timeframes": ["M15", "H1"],
}


@pytest.fixture
def connect(tmp_path):
    return lambda: sqlite3.connect(tmp_path / "exec.db", timeout=5)


@pytest.fixture
def store(connect):
    ledger = ExecStore(connect)
    ledger.set_killed(False)
    return ledger


@pytest.fixture
def broker(connect):
    book = SimulatedBook(connect)
    book.reset(Decimal("10000.00"))
    return SimulatedBroker(book, now=NOW)


def signal(direction="BUY", timeframe="M15", nonce="n1", minutes=15):
    return ExecSignal(direction, NOW - timedelta(minutes=minutes), Decimal("2700"), "VERIFIED",
                      nonce, timeframe)


def sim(**changes):
    return ExecSettings(mode="SIMULATED", **changes)


def plan(store, broker, settings, sig=None, **kw):
    return plan_entry(store=store, broker=broker, settings=settings, signal=sig or signal(),
                      now=NOW, positions=broker.positions(), **kw)


def blocked(p):
    return {g.name for g in p.gates if g.state == "BLOCK"}


def distances(p):
    return abs(p.reference_price - p.sl), abs(p.tp - p.reference_price)


def closed(store, n, *, reason="SL", net="-4.10", lot="0.01", timeframe="M15"):
    with store._connect() as db:
        for k in range(n):
            db.execute(
                "INSERT INTO exec_orders (intent_id,created,trade_day,account_mode,direction,lot,"
                "entry,sl,tp,status,signal_bar,signal_nonce,closed,exit_reason,net,timeframe)"
                " VALUES (?,?,?,'SIMULATED','BUY',?,'2700','2696','2706','CLOSED',?,?,?,?,?,?)",
                (f"old-{reason}-{timeframe}-{k}", NOW.isoformat(), "2026-09-23", lot,
                 (NOW - timedelta(hours=3 + k)).isoformat(), f"x{reason}{timeframe}{k}",
                 (NOW - timedelta(hours=2, minutes=-k)).isoformat(), reason, net, timeframe))


# --- compatibility -----------------------------------------------------------


def test_a_saved_row_from_the_previous_build_means_exactly_what_it_did(store):
    store.set_state("settings", json.dumps(OLD))
    loaded = store.settings()
    assert {k: v for k, v in loaded.as_dict().items() if k in OLD} == OLD
    assert loaded.strategy_profile == "CUSTOM" and loaded.reentry_mode == "LIMITED"
    assert loaded.rr_ratio is None
    assert loaded.daily_limit_unit == "PCT"
    for frame in ("M15", "H1"):
        assert loaded.effective(frame) == loaded
        assert loaded.timeframe_trades(frame) is None


def test_an_existing_ledger_gains_the_profile_column_without_losing_rows(connect):
    with connect() as db:
        db.execute("CREATE TABLE exec_orders (intent_id TEXT PRIMARY KEY, created TEXT NOT NULL,"
                   " trade_day TEXT NOT NULL, account_mode TEXT NOT NULL, direction TEXT NOT NULL,"
                   " lot TEXT NOT NULL, entry TEXT, sl TEXT, tp TEXT, status TEXT NOT NULL,"
                   " retcode TEXT, ticket TEXT, refusals TEXT NOT NULL DEFAULT '[]',"
                   " signal_bar TEXT, signal_nonce TEXT, closed TEXT, exit_price TEXT,"
                   " exit_reason TEXT, gross TEXT, fees TEXT, net TEXT)")
        db.execute("INSERT INTO exec_orders (intent_id,created,trade_day,account_mode,direction,"
                   "lot,status) VALUES ('a','2026','2026-01-01','SIMULATED','BUY','0.01','CLOSED')")
    rows = ExecStore(connect).orders()
    assert [(r["intent_id"], r["profile"], r["timeframe"]) for r in rows] == [
        ("a", "CUSTOM", "M15")]


def test_a_preset_keeps_the_custom_values_saved(store):
    store.save_settings(sim(sl_distance=Decimal("5"), tp_distance=Decimal("9"),
                            strategy_profile="CONSERVATIVE", m15={"sl_distance": "7"}))
    back = store.settings().model_copy(update={"strategy_profile": "CUSTOM"})
    assert back.effective("H1").sl_distance == 5 and back.effective("M15").sl_distance == 7


def test_rr_is_account_wide_but_uses_each_timeframes_effective_stop(store, broker):
    s = sim(strategy_profile="BALANCED", rr_ratio="1", max_trades_per_day=9)
    store.save_settings(s)
    assert store.settings().rr_ratio == "1"
    assert (s.effective("M15").tp_distance, s.effective("H1").tp_distance) == (8, 16)
    assert distances(plan(store, broker, s)) == (8, 8)
    assert distances(plan(store, broker, s, signal(timeframe="H1", minutes=60))) == (16, 16)
    custom = sim(rr_ratio="2", m15={"sl_distance": "3", "tp_distance": "5"},
                 h1={"sl_distance": "10", "tp_distance": "20"})
    assert distances(plan(store, broker, custom)) == (3, 6)
    assert distances(plan(store, broker, custom, signal(timeframe="H1", minutes=60))) == (10, 20)
    assert sim(tp_distance=Decimal("5"), sl_distance=Decimal("3")).effective("M15").tp_distance == 5
    with pytest.raises(ValidationError, match="target distance exceeds 500"):
        sim(rr_ratio="2", m15={"sl_distance": "300"})


# --- per-timeframe -----------------------------------------------------------


def test_m15_and_h1_parameters_are_independent(store, broker):
    s = sim(lot_mode="MANUAL",
            m15=TimeframeSettings(sl_distance=Decimal("3"), tp_distance=Decimal("5"),
                                  manual_lot=Decimal("0.02")),
            h1=TimeframeSettings(direction="SELL_ONLY", sl_distance=Decimal("10"),
                                 tp_distance=Decimal("20"), max_spread=Decimal("0.1")))
    a = plan(store, broker, s)
    assert a.allowed and distances(a) == (3, 5) and a.lot == Decimal("0.02")
    b = plan(store, broker, s, signal(timeframe="H1", minutes=60))
    assert distances(b) == (10, 20) and b.lot == Decimal("0.01")
    assert blocked(b) == {"Canonical decision", "Spread"}


def test_a_dynamic_exit_can_be_set_for_one_timeframe_only(store, broker):
    s = sim(h1=TimeframeSettings(exit_mode="DYNAMIC"))
    assert "Exit policy" not in blocked(plan(store, broker, s))
    assert "Exit policy" in blocked(plan(store, broker, s, signal(timeframe="H1", minutes=60)))


def test_a_timeframe_trade_cap_blocks_that_timeframe_only_and_under_the_lock(store, broker):
    s = sim(max_trades_per_day=5, m15=TimeframeSettings(max_trades_per_day=1))
    closed(store, 1, reason="OTHER", net="1")
    p = plan(store, broker, s)
    assert blocked(p) == {"M15 trades today"}
    assert plan(store, broker, s, signal(timeframe="H1", minutes=60)).allowed
    store.save_settings(s)
    intent, why = store.reserve_intent(
        signal=signal(), plan=p, now=NOW, account_mode="SIMULATED", spec=broker.spec(),
        risk_budget=p.risk_budget, settings=s)
    assert intent is None and "M15 entries" in why


def test_a_timeframe_cap_never_widens_the_account_cap(store, broker):
    s = sim(max_trades_per_day=1, m15=TimeframeSettings(max_trades_per_day=9))
    closed(store, 1, reason="OTHER", net="1", timeframe="H1")
    assert "Trades today" in blocked(plan(store, broker, s))


# --- sizing and daily limits -------------------------------------------------


def test_risk_sizing_counts_commission_and_rounds_down(store, broker):
    # 0.5% of 10000 = 50; one lot loses 4*100 + 7 = 407 -> 0.1228 -> 0.12
    assert plan(store, broker, sim(lot_mode="RISK_PCT")).lot == Decimal("0.12")


def test_risk_sizing_below_the_broker_minimum_is_refused_never_raised(store, broker):
    p = plan(store, broker, sim(lot_mode="RISK_PCT", risk_per_trade_pct=Decimal("0.01")))
    assert p.lot is None and "Volume rules" in blocked(p)
    assert any("never raised" in r for r in p.refusals)


def test_risk_sizing_is_reduced_to_a_separate_approval_cap(store, broker):
    class Approval:
        max_lot = Decimal("0.03")

        def current(self, *a, **k):
            return True
    p = plan(store, broker, sim(lot_mode="RISK_PCT"), broker_first_approval=Approval())
    assert p.lot == Decimal("0.03") and p.allowed


@pytest.mark.parametrize(("net", "gate"), [("-30", "Daily loss limit"),
                                           ("40", "Daily profit target")])
def test_usd_daily_limits_replace_the_percentage(store, broker, net, gate):
    s = sim(daily_limit_unit="USD", daily_loss_limit_usd=Decimal("30"),
            daily_profit_target_usd=Decimal("40"), max_trades_per_day=9)
    closed(store, 1, reason="OTHER", net=net)
    assert gate in blocked(plan(store, broker, s))
    assert gate not in blocked(plan(store, broker, s.model_copy(
        update={"daily_limit_unit": "PCT"})))


def test_a_usd_loss_limit_is_the_risk_budget_the_reservation_uses(store, broker):
    s = sim(lot_mode="MANUAL", manual_lot=Decimal("0.5"), daily_limit_unit="USD",
            daily_loss_limit_usd=Decimal("20"))
    p = plan(store, broker, s)
    assert p.risk_budget == 20 and p.lot == Decimal("0.04")  # 4*0.04*100 + 0.28 <= 20


# --- re-entry ----------------------------------------------------------------


def test_reentry_modes(store, broker):
    closed(store, 1)
    base = dict(max_trades_per_day=9, lot_mode="MANUAL")
    assert plan(store, broker, sim(**base)).allowed
    assert blocked(plan(store, broker, sim(reentry_mode="OFF", **base))) == {
        "Re-entry after stop"}
    assert plan(store, broker, sim(reentry_mode="RISK_LIMITED", **base)).allowed


def test_risk_limited_reentry_never_sizes_up_and_stops_at_half_the_budget(store, broker):
    closed(store, 1, lot="0.02", net="-8.14")
    s = sim(reentry_mode="RISK_LIMITED", max_trades_per_day=9, lot_mode="MANUAL",
            manual_lot=Decimal("0.10"), daily_limit_unit="USD",
            daily_loss_limit_usd=Decimal("100"))
    p = plan(store, broker, s)
    assert p.allowed and p.lot == Decimal("0.02")
    tight = s.model_copy(update={"daily_loss_limit_usd": Decimal("30")})
    assert "Risk-limited re-entry" in blocked(plan(store, broker, tight))


def test_risk_limited_reentry_has_a_hard_stop_count(store, broker):
    closed(store, 4, net="-0.10")
    s = sim(reentry_mode="RISK_LIMITED", max_trades_per_day=20, daily_loss_limit_pct=Decimal(50))
    assert "Re-entry after stop" in blocked(plan(store, broker, s))


# --- presets -----------------------------------------------------------------


@pytest.mark.parametrize("profile", sorted(PRESETS))
def test_a_preset_reaches_the_plan_and_the_ledger(store, broker, profile):
    s = sim(strategy_profile=profile, max_trades_per_day=9, m15={"sl_distance": "2"})
    store.save_settings(s)
    p = plan(store, broker, s)
    assert distances(p) == (8, 12)
    assert distances(plan(store, broker, s, signal(timeframe="H1", minutes=60))) == (16, 24)
    result = submit(store=store, broker=broker, settings=s, signal=signal(), now=NOW)
    assert result["status"] == "OPEN"
    assert store.orders()[0]["profile"] == profile


def test_a_preset_never_loosens_a_stricter_saved_limit():
    s = sim(strategy_profile="BALANCED", max_trades_per_day=1, max_concurrent=1,
            daily_loss_limit_pct=Decimal("0.5"), risk_per_trade_pct=Decimal("0.1"),
            reentry_mode="OFF")
    e = s.effective("M15")
    assert (e.max_trades_per_day, e.daily_loss_limit_pct, e.risk_per_trade_pct) == (
        1, Decimal("0.5"), Decimal("0.1"))
    assert e.reentry_mode == "OFF"
    usd = s.model_copy(update={"daily_limit_unit": "USD",
                               "daily_loss_limit_usd": Decimal("5")}).effective("H1")
    assert usd.daily_limits(Decimal("10000"))[0] == 5


def test_presets_hold_under_the_reservation_lock(store, broker):
    s = sim(strategy_profile="CONSERVATIVE", max_trades_per_day=9)
    store.save_settings(s)
    assert submit(store=store, broker=broker, settings=s, signal=signal(),
                  now=NOW)["status"] == "OPEN"
    p = plan(store, broker, s, signal(nonce="n2", minutes=10))
    assert {"Concurrent positions", "Trades today"} <= blocked(p)
    wide = plan(ExecStore(store._connect), broker, sim(), signal(nonce="n2", minutes=10))
    intent, why = store.reserve_intent(
        signal=signal(nonce="n2", minutes=10), plan=wide, now=NOW, account_mode="SIMULATED",
        spec=broker.spec(), risk_budget=wide.risk_budget, settings=s)
    assert intent is None and "1 concurrent" in why


def test_kill_switch_and_stale_policy_still_win_over_any_profile(store, broker):
    s = sim(strategy_profile="BALANCED")
    store.save_settings(s)
    store.set_killed(True)
    assert submit(store=store, broker=broker, settings=s, signal=signal(),
                  now=NOW)["status"] == "BLOCKED"
    store.set_killed(False)
    store.save_settings(sim(strategy_profile="CONSERVATIVE"))
    assert submit(store=store, broker=broker, settings=s, signal=signal(),
                  now=NOW)["status"] == "DUPLICATE"


@pytest.mark.parametrize("bad", [
    {"strategy_profile": "AGGRESSIVE"}, {"risk_per_trade_pct": "2.1"}, {"reentry_mode": "ALL"},
    {"daily_loss_limit_usd": "0"}, {"m15": {"sl_distance": "50", "tp_distance": "5"}},
    {"h1": {"max_concurrent": 5}}, {"m15": {"manual_lot": "-1"}}, {"lot_mode": "MARTINGALE"},
])
def test_unsupported_or_unsafe_values_are_rejected(bad):
    with pytest.raises(ValidationError):
        ExecSettings(**bad)


# --- the standing view -------------------------------------------------------


def test_the_limits_view_is_read_only_and_matches_the_plan(store, broker):
    s = sim(max_trades_per_day=2, m15=TimeframeSettings(max_trades_per_day=1),
            h1=TimeframeSettings(direction="BUY_ONLY"))
    store.save_settings(s)
    closed(store, 1, reason="OTHER", net="-10")
    with store._connect() as db:
        before = list(db.iterdump())
    v = limits_view(store=store, broker=broker, settings=s, now=NOW, candles={})
    with store._connect() as db:
        assert list(db.iterdump()) == before
    m15, h1 = v["timeframes"]["M15"], v["timeframes"]["H1"]
    assert m15["trades_remaining"] == 0 and h1["trades_remaining"] == 1
    assert m15["daily_loss_limit"] == "200.00" and m15["daily_risk_remaining"] == "190.00"
    assert [b["gate"] for b in m15["blocks"]] == ["M15 trades today"]
    assert [b["gate"] for b in h1["blocks"]] == ["Direction filter"]
    assert h1["sides"]["SELL"]["blocked"] and not h1["sides"]["BUY"]["blocked"]
    assert h1["sides"]["BUY"]["lot"] == str(
        plan(store, broker, s, signal(timeframe="H1", minutes=60)).lot)


def test_the_limits_view_reports_the_kill_switch_and_a_missing_broker(store, broker):
    store.set_killed(True)
    v = limits_view(store=store, broker=broker, settings=sim(), now=NOW, candles={})
    assert "Kill switch" in [b["gate"] for b in v["timeframes"]["M15"]["blocks"]]
    assert not limits_view(store=store, broker=None, settings=sim(), now=NOW,
                           candles={})["available"]


# --- re-entry and aggregate risk are decided under the reservation lock ------


def reserve(store, broker, s, p, sig):
    return store.reserve_intent(
        signal=sig, plan=p, now=NOW, account_mode="SIMULATED", spec=broker.spec(),
        risk_budget=p.risk_budget, settings=s)


@pytest.mark.parametrize(("mode", "stops", "why"), [
    ("OFF", 1, "re-entry OFF"), ("LIMITED", 2, "re-entry LIMITED"),
    ("RISK_LIMITED", 4, "re-entry RISK_LIMITED")])
def test_a_stop_settled_after_planning_is_refused_under_the_lock(store, broker, mode, stops, why):
    s = sim(reentry_mode=mode, max_trades_per_day=20, lot_mode="MANUAL",
            daily_loss_limit_pct=Decimal(50))
    store.save_settings(s)
    p = plan(store, broker, s)
    assert p.allowed
    closed(store, stops, net="-0.10")
    intent, reason = reserve(store, broker, s, p, signal())
    assert intent is None and why in reason


def test_a_stop_settled_after_planning_caps_the_lot_and_the_ceiling(store, broker):
    s = sim(reentry_mode="RISK_LIMITED", max_trades_per_day=20, lot_mode="MANUAL",
            manual_lot=Decimal("0.10"))
    store.save_settings(s)
    p = plan(store, broker, s)
    closed(store, 1, lot="0.02", net="-8")
    intent, reason = reserve(store, broker, s, p, signal())
    assert intent is None and "never increased" in reason

    small = sim(reentry_mode="RISK_LIMITED", max_trades_per_day=20, lot_mode="MANUAL",
                manual_lot=Decimal("0.02"), daily_limit_unit="USD",
                daily_loss_limit_usd=Decimal("30"))
    store.save_settings(small)
    q = plan(store, broker, small.model_copy(update={"reentry_mode": "LIMITED"}))
    assert q.allowed  # planned without the ceiling: only the lock can refuse it
    intent, reason = reserve(store, broker, small, q, signal())
    assert intent is None and "strictest applicable" in reason


def test_the_stopped_bar_is_refused_under_the_lock(store, broker):
    s = sim(max_trades_per_day=20, lot_mode="MANUAL")
    store.save_settings(s)
    p = plan(store, broker, s)
    closed(store, 1, net="-1")
    with store._connect() as db:
        db.execute("UPDATE exec_orders SET signal_bar=?", (signal().bar_open_utc.isoformat(),))
    intent, reason = reserve(store, broker, s, p, signal())
    assert intent is None and "already stopped out" in reason


@pytest.mark.parametrize(("budget", "stop", "wins"), [
    # one 0.02 lot order risks 8.14; half of 40 is 20 and 4 is already lost
    (Decimal("40"), True, 1), (Decimal("60"), True, 2),
    (Decimal("10"), False, 1), (Decimal("20"), False, 2)])
def test_concurrent_m15_and_h1_entries_share_one_risk_budget(
    connect, store, broker, budget, stop, wins,
):
    """Both are planned before either reserves; threads then race for the lock."""
    s = sim(reentry_mode="RISK_LIMITED", max_trades_per_day=20, max_concurrent=2,
            lot_mode="MANUAL", manual_lot=Decimal("0.02"), daily_limit_unit="USD",
            daily_loss_limit_usd=budget)
    store.save_settings(s)
    if stop:
        closed(store, 1, lot="0.02", net="-4.00")
    sigs = [signal(nonce="a"), signal(timeframe="H1", nonce="b", minutes=60)]
    plans = [plan(store, broker, s, x) for x in sigs]
    assert all(p.allowed for p in plans)
    gate = threading.Barrier(2)

    def go(k):
        gate.wait()
        return reserve(ExecStore(connect), broker, s, plans[k], sigs[k])
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(go, range(2)))
    assert sum(a[0] is not None for a in answers) == wins, answers
    used = store.exposure(broker.spec(), NOW)["used"]
    assert used <= (budget / 2 if stop else budget)


def test_the_concurrency_slot_is_not_shared_by_two_timeframes(connect, store, broker):
    s = sim(max_concurrent=1, max_trades_per_day=20, lot_mode="MANUAL")
    store.save_settings(s)
    sigs = [signal(nonce="a"), signal(timeframe="H1", nonce="b", minutes=60)]
    plans = [plan(store, broker, s, x) for x in sigs]
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(
            lambda k: reserve(ExecStore(connect), broker, s, plans[k], sigs[k]), range(2)))
    assert sum(a[0] is not None for a in answers) == 1


def test_a_broker_outage_during_the_timed_close_is_reported_not_raised(store, broker):
    s = sim(close_after_24h=True, lot_mode="MANUAL")
    store.save_settings(s)
    assert submit(store=store, broker=broker, settings=s, signal=signal(),
                  now=NOW)["status"] == "OPEN"

    def down(*_):
        raise BrokerUnavailable("terminal offline")
    broker.close_owned = down
    notes = close_expired_positions(
        store=store, broker=broker, now=NOW + timedelta(hours=25), settings=s)
    assert notes and "timed close remains unresolved: terminal offline" in notes[0]
    assert store.orders()[0]["status"] == "OPEN"
