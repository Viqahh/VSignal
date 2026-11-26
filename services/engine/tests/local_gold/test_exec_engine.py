"""Offline tests for the owner-local Gold execution core.

Nothing here opens a socket, reaches MT5 or sends an order.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.local_gold_broker import (
    BAR,
    BrokerUnavailable,
    ExecutionNotAuthorized,
    Mt5LocalReadOnlyBroker,
    SimulatedBook,
    SimulatedBroker,
    synthetic_candles,
)
from app.local_gold_exec import (
    ExecSettings,
    ExecSignal,
    ExecStore,
    auto_lot,
    in_session,
    performance,
    plan_entry,
    order_risk,
    reconcile,
    risk_cap,
    round_down_to_step,
    settle_closures,
)
from app.local_gold_exec import submit as _submit

# A Wednesday inside the default Jakarta window.
NOW = datetime(2026, 9, 23, 6, 0, tzinfo=UTC)


@pytest.fixture
def connect(tmp_path: Path):
    path = tmp_path / "exec.db"

    def _connect() -> sqlite3.Connection:
        return sqlite3.connect(path, timeout=5)

    return _connect


@pytest.fixture
def store(connect) -> ExecStore:
    ledger = ExecStore(connect)
    ledger.set_killed(False)
    return ledger


@pytest.fixture
def broker(connect) -> SimulatedBroker:
    book = SimulatedBook(connect)
    book.reset(Decimal("1000.00"))
    return SimulatedBroker(book, now=NOW)


def signal(
    direction: str = "BUY",
    *,
    bar: datetime | None = None,
    verified: bool = True,
    nonce: str | None = "nonce-1",
):
    return ExecSignal(
        direction=direction,
        bar_open_utc=bar if bar is not None else NOW - timedelta(minutes=15),
        entry=Decimal("2700"),
        verification="VERIFIED" if verified else "STALE",
        nonce=nonce,
    )


def enabled(**overrides) -> ExecSettings:
    return ExecSettings(mode="SIMULATED", **overrides)


def test_new_ledger_starts_killed_and_execution_off(connect):
    fresh = ExecStore(connect)
    assert fresh.killed() is True
    assert fresh.settings().mode == "DISABLED"
    assert fresh.settings().auto_execute is False


def submit(*, store: ExecStore, broker, settings: ExecSettings, signal, now):
    """Save the policy, then submit, exactly as the owner's HTTP flow does.

    The reservation reads the saved policy under its own lock, so a submit
    with a policy that was never saved is refused by design. Persisting it
    here keeps every test on the same path the API takes.
    """
    store.save_settings(settings)
    return _submit(store=store, broker=broker, settings=settings, signal=signal, now=now)


def reserve(store: ExecStore, broker, plan, sig, *, settings: ExecSettings | None = None):
    """Reserve one intent under a saved policy, as `submit` does."""
    policy = settings or enabled()
    store.save_settings(policy)
    return store.reserve_intent(
        signal=sig, plan=plan, now=NOW, account_mode="SIMULATED",
        spec=broker.spec(), risk_budget=plan.risk_budget, settings=policy,
    )


# --- position sizing ---------------------------------------------------------


def test_auto_lot_rounds_down_to_the_broker_step(broker: SimulatedBroker):
    lot, detail = auto_lot(Decimal("1999"), 100_000, broker.spec())
    assert lot == Decimal("0.01")
    assert "rounded down" in detail


def test_auto_lot_refuses_below_minimum_instead_of_raising_risk(broker: SimulatedBroker):
    lot, detail = auto_lot(Decimal("500"), 100_000, broker.spec())
    assert lot is None
    assert "below the broker minimum" in detail
    assert "never done automatically" in detail


def test_auto_lot_caps_at_broker_maximum(broker: SimulatedBroker):
    lot, _ = auto_lot(Decimal("900000000"), 100_000, broker.spec())
    assert lot == broker.spec().volume_max


def test_round_down_never_exceeds_the_request():
    assert round_down_to_step(Decimal("0.079"), Decimal("0.01")) == Decimal("0.07")


def test_demo_side_rounded_fee_is_reserved_and_capped(broker: SimulatedBroker):
    spec = replace(broker.spec(), commission_per_lot=Decimal("1.00"),
                   commission_round_per_side=True)
    assert spec.settled_commission(Decimal("0.01")) == Decimal("0.02")
    assert spec.settled_commission(Decimal("0.05")) == Decimal("0.06")
    assert order_risk(Decimal("0.01"), Decimal("2700"), Decimal("2696"), spec) == Decimal("4.02")
    assert risk_cap(Decimal("4.01"), Decimal("4"), spec) == Decimal("0.00")
    assert risk_cap(Decimal("4.02"), Decimal("4"), spec) == Decimal("0.01")


def test_risk_cap_is_the_budget_divided_by_the_stop_cost(broker: SimulatedBroker):
    # 4.00 price units * 100 contract size + 7.00 commission = 407 per lot.
    assert risk_cap(Decimal("814"), Decimal("4"), broker.spec()) == Decimal("2.00")
    assert risk_cap(Decimal("1"), Decimal("4"), broker.spec()) == Decimal("0.00")


# --- gates -------------------------------------------------------------------


def gate(plan, name):
    return next(item for item in plan.gates if item.name == name)


def test_disabled_mode_blocks_every_entry(store, broker):
    plan = plan_entry(store=store, broker=broker, settings=ExecSettings(), signal=signal(),
                      now=NOW, positions=())
    assert not plan.allowed
    assert gate(plan, "Execution mode").state == "BLOCK"


def test_no_trade_is_never_converted_into_an_order(store, broker):
    plan = plan_entry(store=store, broker=broker, settings=enabled(),
                      signal=signal("NO_TRADE"), now=NOW, positions=())
    assert gate(plan, "Canonical decision").state == "BLOCK"


@pytest.mark.parametrize("direction", ["BUY", "SELL"])
def test_manual_stop_target_and_risk_anchor_are_distinct(store, broker, direction):
    policy = enabled(lot_mode="MANUAL", manual_lot=Decimal("0.01"),
                     sl_distance=Decimal("4"), tp_distance=Decimal("6"))
    sig = signal(direction)
    plan = plan_entry(store=store, broker=broker, settings=policy,
                      signal=sig, now=NOW, positions=())
    assert plan.allowed
    reference = plan.reference_price
    assert reference is not None
    assert plan.sl == reference + (Decimal("4") if direction == "SELL" else Decimal("-4"))
    assert plan.tp == reference + (Decimal("-6") if direction == "SELL" else Decimal("6"))
    store.save_settings(policy)
    intent, detail = store.reserve_intent(
        signal=sig, plan=plan, now=NOW, account_mode="SIMULATED",
        spec=broker.spec(), risk_budget=plan.risk_budget, settings=policy,
        entry_buffer=Decimal("2"),
    )
    assert intent, detail
    row = store.orders()[0]
    assert Decimal(row["planned_entry"]) == reference
    assert Decimal(row["entry"]) == reference + (Decimal("2") if direction == "BUY" else Decimal("-2"))


def test_direction_filter_refuses_the_opposite_side(store, broker):
    plan = plan_entry(store=store, broker=broker, settings=enabled(direction="SELL_ONLY"),
                      signal=signal("BUY"), now=NOW, positions=())
    assert gate(plan, "Canonical decision").state == "BLOCK"
    plan = plan_entry(store=store, broker=broker, settings=enabled(direction="SELL_ONLY"),
                      signal=signal("SELL"), now=NOW, positions=())
    assert gate(plan, "Canonical decision").state == "PASS"


def test_unverified_evidence_blocks(store, broker):
    plan = plan_entry(store=store, broker=broker, settings=enabled(),
                      signal=signal(verified=False), now=NOW, positions=())
    assert gate(plan, "Execution eligibility").state == "BLOCK"


def test_stale_decision_bar_blocks(store, broker):
    stale = NOW - timedelta(hours=3)
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(bar=stale),
                      now=NOW, positions=())
    assert gate(plan, "Signal freshness").state == "BLOCK"


def test_kill_switch_blocks(store, broker):
    store.set_killed(True)
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                      now=NOW, positions=())
    assert gate(plan, "Kill switch").state == "BLOCK"


def test_small_equity_blocks_on_volume_rules(store, broker, connect):
    SimulatedBook(connect).reset(Decimal("500.00"))
    plan = plan_entry(store=store, broker=SimulatedBroker(SimulatedBook(connect), now=NOW),
                      settings=enabled(), signal=signal(), now=NOW, positions=())
    assert gate(plan, "Volume rules").state == "BLOCK"
    assert not plan.allowed


def test_a_protective_stop_is_always_planned(store, broker):
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                      now=NOW, positions=())
    assert plan.sl is not None and plan.tp is not None
    assert plan.sl < plan.reference_price < plan.tp


def test_weekend_is_outside_every_session():
    saturday = datetime(2026, 9, 26, 6, tzinfo=UTC)
    assert not in_session(saturday, ExecSettings(session_mode="BROKER_HOURS"))


def test_custom_window_is_enforced_in_jakarta_time():
    settings = ExecSettings(session_mode="CUSTOM", session_start="08:00", session_end="22:00")
    assert in_session(NOW, settings)  # 13:00 Jakarta
    assert not in_session(datetime(2026, 9, 23, 23, tzinfo=UTC), settings)  # 06:00 Jakarta


def test_settings_reject_an_implausible_stop():
    with pytest.raises(ValueError):
        ExecSettings(tp_distance=Decimal("1"), sl_distance=Decimal("100"))


# --- lifecycle ----------------------------------------------------------------


def test_submit_opens_only_after_the_broker_book_confirms(store, broker):
    outcome = submit(store=store, broker=broker, settings=enabled(), signal=signal(), now=NOW)
    assert outcome["status"] == "OPEN"
    row = store.orders()[0]
    assert row["status"] == "OPEN"
    assert row["ticket"] == broker.positions()[0].ticket
    assert row["retcode"] == "TRADE_RETCODE_DONE"
    assert row["refusals"] == []


def test_a_repeated_submit_for_the_same_bar_never_opens_a_second_order(store, broker):
    first = submit(store=store, broker=broker, settings=enabled(), signal=signal(), now=NOW)
    second = submit(store=store, broker=broker, settings=enabled(), signal=signal(), now=NOW)
    assert first["status"] == "OPEN"
    assert second["status"] in ("DUPLICATE", "BLOCKED")
    assert len(broker.positions()) == 1


def test_a_refused_entry_is_recorded_with_its_reasons(store, broker):
    submit(store=store, broker=broker, settings=enabled(direction="SELL_ONLY"),
           signal=signal("BUY"), now=NOW)
    row = store.orders()[0]
    assert row["status"] == "BLOCKED"
    assert any("not actionable" in reason for reason in row["refusals"])


def test_an_uncertain_send_is_reconciled_against_the_broker(store, broker, connect):
    class Flaky(SimulatedBroker):
        def order_send(self, **kwargs):
            SimulatedBroker.order_send(self, **kwargs)
            raise TimeoutError("connection dropped after the order reached the broker")

    flaky = Flaky(SimulatedBook(connect), now=NOW)
    outcome = submit(store=store, broker=flaky, settings=enabled(), signal=signal(), now=NOW)
    # The send's own outcome was unknown. Reconciliation then reads the
    # broker's definitive evidence, which holds the position, so the row and
    # the reported status both settle on OPEN rather than on a guess.
    assert outcome["status"] == "OPEN"
    assert store.orders()[0]["status"] == "OPEN"


def test_reconcile_marks_an_intent_the_broker_never_took(store, broker):
    store.mark  # noqa: B018 - documents the ledger surface used below
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                      now=NOW, positions=())
    intent, _ = reserve(store, broker, plan, signal())
    store.mark(intent, status="UNCERTAIN")
    assert reconcile(store=store, broker=broker)
    assert store.orders()[0]["status"] == "NOT_PLACED"


def test_stepping_the_clock_settles_a_target_and_opens_a_cooldown(store, broker, connect):
    submit(store=store, broker=broker, settings=enabled(), signal=signal(), now=NOW)
    for _ in range(40):
        SimulatedBook(connect).step(1)
        later = SimulatedBroker(SimulatedBook(connect), now=NOW)
        settle_closures(store=store, broker=later)
        if store.orders()[0]["status"] == "CLOSED":
            break
    row = store.orders()[0]
    assert row["status"] == "CLOSED"
    assert row["exit_reason"] in ("TP", "SL", "AMBIGUOUS_SL_ASSUMED")
    assert Decimal(row["net"]) == Decimal(row["gross"]) - Decimal(row["fees"])


def test_cooldown_after_a_target_blocks_the_next_entry(store, broker):
    closed = (NOW - timedelta(minutes=5)).isoformat()
    with store._connect() as db:  # noqa: SLF001 - fixture seeds a closed trade directly
        db.execute(
            "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
            " lot, status, closed, exit_reason, gross, fees, net)"
            " VALUES ('seed', ?, ?, 'SIMULATED', 'BUY', '0.01', 'CLOSED', ?, 'TP',"
            " '6.00', '0.07', '5.93')",
            (closed, NOW.date().isoformat(), closed),
        )
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                      now=NOW, positions=())
    assert gate(plan, "Cooldown after target").state == "BLOCK"


def test_target_cooldown_continues_across_jakarta_midnight(store, broker):
    now = datetime(2026, 9, 23, 17, 15, tzinfo=UTC)  # 00:15 WIB next day
    closed = now - timedelta(minutes=38)
    with store._connect() as db:  # noqa: SLF001 - seed the previous trading day
        db.execute(
            "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
            " lot, status, closed, exit_reason, net)"
            " VALUES ('midnight-tp', ?, '2026-09-23', 'SIMULATED', 'BUY', '0.01',"
            " 'CLOSED', ?, 'TP', '5.93')",
            (closed.isoformat(), closed.isoformat()),
        )
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                      now=now, positions=())
    assert gate(plan, "Cooldown after target").state == "BLOCK"


def test_re_entry_after_a_stop_needs_a_new_bar_and_a_budget(store, broker):
    bar = (NOW - timedelta(minutes=15)).isoformat()
    with store._connect() as db:  # noqa: SLF001
        db.execute(
            "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
            " lot, status, closed, exit_reason, signal_bar, gross, fees, net)"
            " VALUES ('seed-sl', ?, ?, 'SIMULATED', 'BUY', '0.01', 'CLOSED', ?, 'SL', ?,"
            " '-4.00', '0.07', '-4.07')",
            (bar, NOW.date().isoformat(), bar, bar),
        )
    same_bar = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                          now=NOW, positions=())
    assert gate(same_bar, "Re-entry after stop").state == "BLOCK"
    fresh = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(bar=NOW),
                       now=NOW, positions=())
    assert gate(fresh, "Re-entry after stop").state == "PASS"
    exhausted = plan_entry(store=store, broker=broker,
                           settings=enabled(max_reentry_after_sl=0), signal=signal(bar=NOW),
                           now=NOW, positions=())
    assert gate(exhausted, "Re-entry after stop").state == "BLOCK"


def test_daily_loss_limit_stops_new_entries(store, broker):
    with store._connect() as db:  # noqa: SLF001
        db.execute(
            "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
            " lot, status, closed, exit_reason, gross, fees, net)"
            " VALUES ('seed-loss', ?, ?, 'SIMULATED', 'BUY', '0.01', 'CLOSED', ?, 'SL',"
            " '-40.00', '0.07', '-40.07')",
            (NOW.isoformat(), NOW.date().isoformat(), NOW.isoformat()),
        )
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                      now=NOW, positions=())
    assert gate(plan, "Daily loss limit").state == "BLOCK"


def test_daily_profit_target_stops_new_entries(store, broker):
    with store._connect() as db:  # noqa: SLF001
        db.execute(
            "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
            " lot, status, closed, exit_reason, gross, fees, net)"
            " VALUES ('seed-win', ?, ?, 'SIMULATED', 'BUY', '0.01', 'CLOSED', ?, 'TP',"
            " '60.00', '0.07', '59.93')",
            (NOW.isoformat(), NOW.date().isoformat(), NOW.isoformat()),
        )
    plan = plan_entry(store=store, broker=broker, settings=enabled(),
                      signal=signal(), now=NOW, positions=())
    assert gate(plan, "Daily profit target").state == "BLOCK"


def test_max_concurrent_positions_blocks(store, broker):
    policy = enabled(max_concurrent=1)
    submit(store=store, broker=broker, settings=policy, signal=signal(), now=NOW)
    plan = plan_entry(store=store, broker=broker, settings=policy,
                      signal=signal(bar=NOW), now=NOW, positions=broker.positions())
    assert gate(plan, "Concurrent positions").state == "BLOCK"


def test_performance_separates_account_modes_and_states_the_sample(store):
    with store._connect() as db:  # noqa: SLF001
        db.execute(
            "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
            " lot, status, net) VALUES ('a', '2026-09-23T00:00:00+00:00', '2026-09-23',"
            " 'SIMULATED', 'BUY', '0.01', 'CLOSED', '5.00')"
        )
    result = performance(store)
    assert set(result) == {"SIMULATED"}
    assert result["SIMULATED"]["closed_trades"] == 1
    assert "Too small" in result["SIMULATED"]["sample_note"]


# --- broker adapters ----------------------------------------------------------


def test_synthetic_candles_are_reproducible():
    first = synthetic_candles(NOW, 20)
    assert first == synthetic_candles(NOW, 20)
    assert len(first) == 20
    assert first[-1].open_utc - first[0].open_utc == BAR * 19
    assert all(candle.low <= candle.open <= candle.high for candle in first)


def test_simulated_broker_rejects_an_invalid_volume(broker):
    ack = broker.order_send(intent_id="x", direction="BUY", lot=Decimal("0.001"),
                            sl=Decimal("2690"), tp=Decimal("2710"))
    assert not ack.accepted
    assert ack.retcode == "TRADE_RETCODE_INVALID_VOLUME"


def test_simulated_broker_requires_protective_stops(broker):
    ack = broker.order_send(intent_id="x", direction="BUY", lot=Decimal("0.01"),
                            sl=Decimal("0"), tp=Decimal("2710"))
    assert not ack.accepted
    assert ack.retcode == "TRADE_RETCODE_INVALID_STOPS"


def test_simulated_broker_order_send_is_idempotent(broker):
    first = broker.order_send(intent_id="same", direction="BUY", lot=Decimal("0.01"),
                              sl=Decimal("2600"), tp=Decimal("2800"))
    second = broker.order_send(intent_id="same", direction="BUY", lot=Decimal("0.01"),
                               sl=Decimal("2600"), tp=Decimal("2800"))
    assert first.ticket == second.ticket
    assert len(broker.positions()) == 1


def test_mt5_adapter_never_sends_an_order(tmp_path: Path):
    path = tmp_path / "account.json"
    path.write_text(json.dumps({
        "login_masked": "MT5-****1234", "server": "Monex-Demo", "currency": "USD",
        "is_demo": True, "balance": "1000", "equity": "1000", "free_margin": "900",
        "leverage": 100, "read_at_utc": NOW.isoformat(), "bid": "2700", "ask": "2700.30",
    }))
    adapter = Mt5LocalReadOnlyBroker(path)
    assert adapter.account().provenance == "MT5_LOCAL_READ_ONLY"
    assert adapter.candles(10) == ()
    with pytest.raises(ExecutionNotAuthorized):
        adapter.order_send(intent_id="x", direction="BUY", lot=Decimal("0.01"),
                           sl=Decimal("1"), tp=Decimal("2"))


def test_mt5_adapter_refuses_a_live_account(tmp_path: Path):
    path = tmp_path / "account.json"
    path.write_text(json.dumps({"is_demo": False, "read_at_utc": NOW.isoformat()}))
    with pytest.raises(BrokerUnavailable):
        Mt5LocalReadOnlyBroker(path).account()


def test_mt5_adapter_refuses_a_snapshot_carrying_a_credential(tmp_path: Path):
    path = tmp_path / "account.json"
    path.write_text(json.dumps({"is_demo": True, "password": "hunter2"}))
    with pytest.raises(BrokerUnavailable):
        Mt5LocalReadOnlyBroker(path)


def test_mt5_adapter_refuses_a_missing_file(tmp_path: Path):
    with pytest.raises(BrokerUnavailable):
        Mt5LocalReadOnlyBroker(tmp_path / "absent.json")


# --- safety of the ledger itself ---------------------------------------------


def test_mark_refuses_a_column_outside_the_mutable_set(store, broker):
    submit(store=store, broker=broker, settings=enabled(), signal=signal(), now=NOW)
    intent = store.orders()[0]["intent_id"]
    with pytest.raises(ValueError):
        store.mark(intent, **{"status='X' WHERE 1=1 --": "y"})
    assert store.orders()[0]["status"] == "OPEN"


def test_clearing_the_ledger_never_releases_the_kill_switch(store):
    store.set_killed(True)
    store.set_state("day_anchor:2026-09-23", "1000")
    store.clear()
    assert store.killed() is True
    assert store.state("day_anchor:2026-09-23") == ""


# --- signal provenance -------------------------------------------------------


def test_the_price_replay_never_moves_the_clock_or_a_decision_bar(broker, connect):
    """Stepping the synthetic price path is not a clock change.

    One clock governs freshness, cooldown and the trading day. If a replay
    moved it, an old decision would be re-dated into the fresh window.
    """
    before = broker.quote().bid
    SimulatedBook(connect).step(8)
    later = SimulatedBroker(SimulatedBook(connect), now=NOW)
    assert later.clock() == NOW
    assert later.replay_offset() == 8
    # Only the price path moved.
    assert later.quote().bid != before


def test_the_same_nonce_is_refused_however_far_its_bar_is_shifted(store, broker, connect):
    """A replayed decision keeps its nonce, so a shifted bar does not disguise it."""
    assert submit(
        store=store, broker=broker, settings=enabled(), signal=signal(), now=NOW
    )["status"] == "OPEN"
    policy = enabled(max_concurrent=2, max_trades_per_day=10)
    for step in (1, 2, 3):
        SimulatedBook(connect).step(1)
        later = SimulatedBroker(SimulatedBook(connect), now=NOW)
        clock = NOW + BAR * step
        outcome = submit(
            store=store, broker=later, settings=policy,
            # Same decision, same nonce, bar dragged into the fresh window.
            signal=signal(bar=clock - timedelta(minutes=5)), now=clock,
        )
        assert outcome["status"] == "BLOCKED"
        assert any("already been acted on" in reason for reason in store.orders()[0]["refusals"])
    assert sum(1 for row in store.orders() if row["status"] == "OPEN") == 1


def test_an_unidentifiable_decision_is_refused(store, broker):
    outcome = submit(
        store=store, broker=broker, settings=enabled(), signal=signal(nonce=None), now=NOW
    )
    assert outcome["status"] == "BLOCKED"
    assert any("no evidence nonce" in reason for reason in store.orders()[0]["refusals"])


def test_a_new_nonce_on_the_same_bar_is_a_new_decision(store, broker):
    assert submit(
        store=store, broker=broker, settings=enabled(), signal=signal(), now=NOW
    )["status"] == "OPEN"
    outcome = submit(
        store=store, broker=broker,
        settings=enabled(max_concurrent=2, max_trades_per_day=5, lot_mode="MANUAL",
                         manual_lot=Decimal("0.01")),
        signal=signal(nonce="nonce-2"), now=NOW,
    )
    # Genuinely new evidence is not blocked by identity; the duplicate-intent
    # rule still holds it to one order per bar and direction.
    assert outcome["status"] == "DUPLICATE"
    assert "decision bar already exists" in outcome["reason"]


def test_a_future_dated_decision_is_refused(store, broker):
    plan = plan_entry(
        store=store, broker=broker, settings=enabled(),
        signal=signal(bar=NOW + timedelta(minutes=30)), now=NOW, positions=(),
    )
    assert not plan.allowed
    assert any("in the future" in reason for reason in plan.refusals)


def test_a_marginal_clock_skew_is_tolerated(store, broker):
    plan = plan_entry(
        store=store, broker=broker, settings=enabled(),
        signal=signal(bar=NOW + timedelta(seconds=30)), now=NOW, positions=(),
    )
    freshness = next(gate for gate in plan.gates if gate.name == "Signal freshness")
    assert freshness.state == "PASS"


# --- aggregate risk ----------------------------------------------------------


def _risk_gate(plan):
    return next(gate for gate in plan.gates if gate.name == "Risk budget")


def test_open_stop_loss_exposure_is_charged_against_the_daily_budget(store, broker):
    """The second entry sees the first one's stop-out, not only realized losses."""
    policy = enabled(max_concurrent=2, max_trades_per_day=4, lot_mode="MANUAL",
                     manual_lot=Decimal("0.01"))
    before = _risk_gate(
        plan_entry(store=store, broker=broker, settings=policy, signal=signal(),
                   now=NOW, positions=())
    )
    assert submit(store=store, broker=broker, settings=policy, signal=signal(),
                  now=NOW)["status"] == "OPEN"
    after = _risk_gate(
        plan_entry(store=store, broker=broker, settings=policy,
                   signal=signal(nonce="nonce-2"), now=NOW, positions=broker.positions())
    )
    assert "0 is committed to 0 live intent(s)" in before.detail
    assert "4.07 is committed to 1 live intent(s)" in after.detail
    # The 4.07 stop-out of the open position has left the 20.00 daily budget.
    assert "leaving 15.93" in after.detail


def test_committed_open_risk_blocks_the_next_entry_when_the_budget_is_spent(store, broker):
    # A 0.5% daily budget on a 1,000 equity day funds one 0.01 lot stop-out
    # and no more, so the second entry must be refused outright.
    policy = enabled(
        lot_mode="MANUAL", manual_lot=Decimal("0.01"), daily_loss_limit_pct=Decimal("0.5"),
            max_concurrent=2, max_trades_per_day=4,
    )
    assert submit(store=store, broker=broker, settings=policy, signal=signal(),
                  now=NOW)["status"] == "OPEN"
    plan = plan_entry(store=store, broker=broker, settings=policy,
                      signal=signal(nonce="nonce-2"), now=NOW, positions=broker.positions())
    assert not plan.allowed
    assert any("cannot fund one" in reason for reason in plan.refusals)


def test_an_unresolved_intent_counts_against_the_concurrency_limit(store, broker, connect):
    """An order of unknown outcome is not free capacity."""
    policy = enabled(max_concurrent=1)
    plan = plan_entry(store=store, broker=broker, settings=policy, signal=signal(),
                      now=NOW, positions=())
    intent, _ = reserve(store, broker, plan, signal(), settings=policy)
    store.mark(intent, status="UNCERTAIN")
    later = plan_entry(store=store, broker=broker, settings=policy,
                       signal=signal(nonce="nonce-2"), now=NOW, positions=())
    concurrency = next(gate for gate in later.gates if gate.name == "Concurrent positions")
    assert concurrency.state == "BLOCK"
    assert "1 unresolved intent(s)" in concurrency.detail


def test_two_concurrent_reservations_cannot_both_claim_the_budget(store, broker):
    """The ceiling is re-checked under the reservation lock, not before it.

    Both callers plan against the same empty book, so only the transaction
    that commits first may reserve; the second must see it and be refused.
    """
    policy = enabled(
        lot_mode="MANUAL", manual_lot=Decimal("0.01"), daily_loss_limit_pct=Decimal("0.5"),
            max_concurrent=2, max_trades_per_day=4,
    )
    first = plan_entry(store=store, broker=broker, settings=policy, signal=signal(),
                       now=NOW, positions=())
    # Same direction on another bar: an opposite one is refused earlier, as a hedge.
    other = signal(nonce="nonce-2", bar=NOW - timedelta(minutes=30))
    second = plan_entry(store=store, broker=broker, settings=policy,
                        signal=other, now=NOW, positions=())
    assert first.allowed and second.allowed
    one, _ = reserve(store, broker, first, signal(), settings=policy)
    two, reason = reserve(store, broker, second, other, settings=policy)
    assert one is not None
    assert two is None
    assert "Aggregate risk ceiling" in reason


# --- unknown order outcome ---------------------------------------------------


class _NoHistory(SimulatedBroker):
    """A broker that holds open positions but cannot enumerate order history."""

    def order_evidence(self, intent_id: str):
        from app.local_gold_broker import OrderEvidence

        found = next((item for item in self.positions() if item.intent_id == intent_id), None)
        if found is not None:
            return OrderEvidence("OPEN", position=found)
        return OrderEvidence("UNKNOWN", detail="This adapter cannot read order history.")


def test_absence_from_the_open_book_alone_never_resolves_an_uncertain_order(store, connect):
    broker = _NoHistory(SimulatedBook(connect), now=NOW)
    broker.store.reset(Decimal("1000.00"))
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                      now=NOW, positions=())
    intent, _ = reserve(store, broker, plan, signal())
    store.mark(intent, status="UNCERTAIN")
    reconcile(store=store, broker=broker)
    row = store.orders()[0]
    assert row["status"] == "UNCERTAIN"
    assert any("cannot read order history" in reason for reason in row["refusals"])


def test_an_accepted_order_that_already_closed_is_recorded_as_closed(store, broker, connect):
    """Absence can mean "filled and already closed", so it is read as a deal."""
    assert submit(store=store, broker=broker, settings=enabled(), signal=signal(),
                  now=NOW)["status"] == "OPEN"
    intent = store.orders()[0]["intent_id"]
    store.mark(intent, status="UNCERTAIN", closed=None, exit_price=None, exit_reason=None,
               gross=None, fees=None, net=None)
    for _ in range(60):
        SimulatedBook(connect).step(1)
        later = SimulatedBroker(SimulatedBook(connect), now=NOW)
        later.settle()
        if not later.positions():
            break
    assert reconcile(store=store, broker=SimulatedBroker(SimulatedBook(connect), now=NOW))
    row = store.orders()[0]
    assert row["status"] == "CLOSED"
    assert row["exit_reason"] in ("TP", "SL", "AMBIGUOUS_SL_ASSUMED")
    assert Decimal(row["net"]) == Decimal(row["gross"]) - Decimal(row["fees"])


def test_a_delayed_confirmation_resolves_once_the_broker_can_state_it(store, connect):
    broker = _NoHistory(SimulatedBook(connect), now=NOW)
    broker.store.reset(Decimal("1000.00"))
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                      now=NOW, positions=())
    intent, _ = reserve(store, broker, plan, signal())
    store.mark(intent, status="UNCERTAIN")
    reconcile(store=store, broker=broker)
    assert store.orders()[0]["status"] == "UNCERTAIN"
    # The fill lands later. The same unresolved row now confirms open.
    SimulatedBroker.order_send(
        broker, intent_id=intent, direction="BUY", lot=plan.lot, sl=plan.sl, tp=plan.tp,
    )
    reconcile(store=store, broker=broker)
    assert store.orders()[0]["status"] == "OPEN"


# --- exit policy and session honesty ----------------------------------------


def test_dynamic_exits_fail_closed_instead_of_using_manual_distances(store, broker):
    plan = plan_entry(store=store, broker=broker, settings=enabled(exit_mode="DYNAMIC"),
                      signal=signal(), now=NOW, positions=())
    assert not plan.allowed
    assert plan.sl is None and plan.tp is None
    assert any("DYNAMIC exits require" in reason for reason in plan.refusals)


def test_a_dynamic_submit_is_blocked_and_sends_nothing(store, broker):
    outcome = submit(store=store, broker=broker, settings=enabled(exit_mode="DYNAMIC"),
                     signal=signal(), now=NOW)
    assert outcome["status"] == "BLOCKED"
    assert broker.positions() == ()


def test_broker_hours_mode_says_it_has_no_session_calendar(store, broker):
    plan = plan_entry(store=store, broker=broker, settings=enabled(), signal=signal(),
                      now=NOW, positions=())
    session = next(gate for gate in plan.gates if gate.name == "Trading session")
    assert "No verified session calendar" in session.detail
    assert "holidays and session breaks are not known" in session.detail


# --- reservation-time concurrency guards -------------------------------------
#
# `plan_entry` evaluates every rule so the owner can see it, but between that
# evaluation and the reservation another caller may have taken the slot, used
# the day's last entry, engaged the kill switch or changed the policy. These
# exercise that window directly: both callers plan against the same state,
# then race for the reservation.


def _two_plans(store, broker, policy):
    """Two distinct decisions, each planned while the book is still empty."""
    first = plan_entry(store=store, broker=broker, settings=policy, signal=signal(),
                       now=NOW, positions=())
    second = plan_entry(store=store, broker=broker, settings=policy,
                        signal=signal("SELL", nonce="nonce-2"), now=NOW, positions=())
    assert first.allowed and second.allowed
    return first, second


def test_two_decisions_cannot_both_take_the_one_position_slot(store, broker):
    policy = enabled(lot_mode="MANUAL", manual_lot=Decimal("0.01"), max_concurrent=1,
                     max_trades_per_day=5)
    first, second = _two_plans(store, broker, policy)
    one, _ = reserve(store, broker, first, signal(), settings=policy)
    two, reason = reserve(store, broker, second, signal("SELL", nonce="nonce-2"),
                          settings=policy)
    assert one is not None
    assert two is None
    assert "concurrent-position slot" in reason
    assert sum(1 for row in store.orders() if row["status"] == "RESERVED") == 1


def test_the_daily_entry_cap_is_decided_under_the_reservation_lock(store, broker):
    policy = enabled(lot_mode="MANUAL", manual_lot=Decimal("0.01"), max_concurrent=2,
                     max_trades_per_day=1)
    first, second = _two_plans(store, broker, policy)
    one, _ = reserve(store, broker, first, signal(), settings=policy)
    two, reason = reserve(store, broker, second, signal("SELL", nonce="nonce-2"),
                          settings=policy)
    assert one is not None
    assert two is None
    assert "entries for" in reason and "already claimed" in reason


def test_a_claimed_entry_counts_against_the_day_before_it_is_confirmed(store, broker):
    policy = enabled(lot_mode="MANUAL", manual_lot=Decimal("0.01"), max_concurrent=2,
                     max_trades_per_day=1)
    first, second = _two_plans(store, broker, policy)
    intent, _ = reserve(store, broker, first, signal(), settings=policy)
    # Outcome unknown, not confirmed. The allowance is still spent.
    store.mark(intent, status="UNCERTAIN")
    two, reason = reserve(store, broker, second, signal("SELL", nonce="nonce-2"),
                          settings=policy)
    assert two is None
    assert "1 of 1 entries" in reason


def test_a_kill_switch_engaged_after_planning_refuses_the_reservation(store, broker):
    policy = enabled()
    plan = plan_entry(store=store, broker=broker, settings=policy, signal=signal(),
                      now=NOW, positions=())
    assert plan.allowed
    store.set_killed(True)
    intent, reason = reserve(store, broker, plan, signal(), settings=policy)
    assert intent is None
    assert "kill switch is engaged" in reason
    assert store.orders() == []


def test_a_kill_switch_engaged_between_reservation_and_send_stops_the_send(store, broker):
    """The send is a separate step, so the switch is read again before it."""
    class Killing(SimulatedBroker):
        def order_send(self, **kwargs):  # pragma: no cover - must never run
            raise AssertionError("an order was sent after the kill switch was engaged")

    policy = enabled()
    store.save_settings(policy)

    class Watched(ExecStore):
        def reserve_intent(self, **kwargs):
            outcome = ExecStore.reserve_intent(self, **kwargs)
            # The owner hits the switch in the instant after the claim.
            self.set_killed(True)
            return outcome

    watched = Watched(store._connect)  # noqa: SLF001 - same journal, same tables
    killing = Killing(broker.store, now=NOW)
    outcome = _submit(store=watched, broker=killing, settings=policy, signal=signal(), now=NOW)
    assert outcome["status"] == "BLOCKED"
    assert killing.positions() == ()
    row = watched.orders()[0]
    assert row["retcode"] == "KILL_SWITCH"
    assert any("before this reserved entry was sent" in r for r in row["refusals"])


def test_a_policy_change_after_planning_fails_closed(store, broker):
    policy = enabled(lot_mode="MANUAL", manual_lot=Decimal("0.01"))
    plan = plan_entry(store=store, broker=broker, settings=policy, signal=signal(),
                      now=NOW, positions=())
    assert plan.allowed
    # The owner widens the stop after the plan was sized. The saved policy no
    # longer matches the one the plan was built from.
    store.save_settings(policy.model_copy(update={"sl_distance": Decimal("20")}))
    intent, reason = store.reserve_intent(
        signal=signal(), plan=plan, now=NOW, account_mode="SIMULATED",
        spec=broker.spec(), risk_budget=plan.risk_budget, settings=policy,
    )
    assert intent is None
    assert "policy changed after this entry was planned" in reason


def test_an_unsaved_or_disabled_policy_can_never_reserve(store, broker):
    policy = enabled()
    plan = plan_entry(store=store, broker=broker, settings=policy, signal=signal(),
                      now=NOW, positions=())
    # Nothing saved: the authoritative policy is the DISABLED default.
    intent, reason = store.reserve_intent(
        signal=signal(), plan=plan, now=NOW, account_mode="SIMULATED",
        spec=broker.spec(), risk_budget=plan.risk_budget, settings=policy,
    )
    assert intent is None
    assert "saved execution policy is DISABLED" in reason


def test_an_unreadable_saved_policy_refuses_rather_than_widening_risk(store, broker):
    policy = enabled()
    plan = plan_entry(store=store, broker=broker, settings=policy, signal=signal(),
                      now=NOW, positions=())
    store.set_state("settings", "{not json")
    intent, reason = store.reserve_intent(
        signal=signal(), plan=plan, now=NOW, account_mode="SIMULATED",
        spec=broker.spec(), risk_budget=plan.risk_budget, settings=policy,
    )
    assert intent is None
    assert "DISABLED" in reason
