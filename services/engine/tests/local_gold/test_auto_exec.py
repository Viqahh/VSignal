"""G6: automatic SIMULATED execution of completed-bar monitoring decisions.

Offline throughout. Each monitoring journal is written through its own stored
contract -- a cycle row and the checked view -- so the executor is exercised
against exactly what the monitoring cycle leaves behind, without touching the
monitoring code. Nothing here opens a socket, reaches MT5 or sends an order.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

import app.local_gold_auto as auto_module
import app.local_gold_exec as exec_module
from app.local_gold import (
    ApprovedPolicy,
    BrokerEvidence,
    Journal,
    completed_bar,
    period,
    policy_fingerprint,
)
from app.local_gold_auto import auto_tick, candidate, preview
from app.local_gold_broker import (
    BrokerPosition,
    BrokerUnavailable,
    Mt5LocalReadOnlyBroker,
    Quote,
    SimulatedBook,
    SimulatedBroker,
)
from app.local_gold_exec import ExecSettings, ExecSignal, ExecStore, plan_entry, submit

# A Wednesday, two minutes past an H1 boundary, inside the default session.
NOW = datetime(2026, 9, 23, 6, 2, tzinfo=UTC)
M15_BAR = completed_bar(NOW, "M15")  # 05:45
H1_BAR = completed_bar(NOW, "H1")  # 05:00


@pytest.fixture
def journals(tmp_path: Path) -> dict[str, Journal]:
    return {"M15": Journal(tmp_path / "m15.db", "M15"), "H1": Journal(tmp_path / "h1.db", "H1")}


@pytest.fixture
def store(journals) -> ExecStore:
    # The execution ledger lives in the M15 journal, exactly as the API keeps it.
    ledger = ExecStore(journals["M15"].open)
    ledger.set_killed(False)
    return ledger


@pytest.fixture
def broker(journals) -> SimulatedBroker:
    book = SimulatedBook(journals["M15"].open)
    book.reset(Decimal("10000.00"))
    return SimulatedBroker(book, now=NOW)


def approval(timeframe: str = "M15", **overrides) -> ApprovedPolicy:
    """A synthetic approval. It names no real approval and authorizes nothing real."""
    base = {
        "approval_id": "SYNTHETIC-ONLY", "source_rights_id": "SYNTHETIC-ONLY",
        "utc_dst_proof_id": "SYNTHETIC-ONLY", "timeframe": timeframe,
        "chart_price_basis": "BID", "broker_utc_offset_seconds": 0,
        "reference_price_basis": "BID", "reference_basis_proof_id": "SYNTHETIC-ONLY",
        "valid_from_utc": NOW - timedelta(hours=1), "valid_until_utc": NOW + timedelta(hours=1),
        "max_bridge_lag_seconds": 10, "max_quote_age_seconds": 600,
        "max_bar_age_seconds": 900, "max_reference_age_seconds": 900,
        "max_price_delta": Decimal("0"), "alert_expiry_seconds": 60, "cooldown_seconds": 0,
        "max_monitor_gap_seconds": 600,
    }
    return ApprovedPolicy(**{**base, **overrides})


POLICIES = {"M15": approval("M15"), "H1": approval("H1")}


def evidence(timeframe: str, bar: datetime, *, at: datetime = NOW) -> BrokerEvidence:
    """Broker evidence for `bar`, captured shortly before `at`, terminal-timestamped."""
    tick = at - timedelta(seconds=30)
    nonce = hashlib.sha256(f"{timeframe}{bar}{at}".encode()).hexdigest()[:32]
    return BrokerEvidence(
        timeframe=timeframe, chart_price_basis="BID", nonce=nonce,
        tick_time_msc_raw=int(tick.timestamp() * 1000),
        snapshot_sha256=hashlib.sha256(nonce.encode()).hexdigest(),
        bridge_read_before_utc=at - timedelta(seconds=15),
        bridge_read_after_utc=at - timedelta(seconds=10),
        file_modified_utc=at - timedelta(seconds=12),
        terminal_capture_utc=at - timedelta(seconds=20),
        tick_time_server=tick.replace(tzinfo=None),
        closed_open_server=bar.replace(tzinfo=None),
        running_open_server=(bar + period(timeframe)).replace(tzinfo=None),
        bid=Decimal("2700.00"), ask=Decimal("2700.30"), open=Decimal("2699"),
        high=Decimal("2701"), low=Decimal("2698"), close=Decimal("2700.00"),
    )


def record(
    journal: Journal,
    *,
    bar: datetime,
    direction: str = "BUY",
    verification: str = "VERIFIED",
    nonce: str | None = None,
    view_direction: str | None = None,
    view_bar: datetime | None = None,
    policy: ApprovedPolicy | None = None,
) -> str:
    """What a check and a cycle leave: broker evidence, the checked view, the cycle row.

    The view is bound to the evidence nonce and the policy fingerprint exactly
    as a real Check Now binds it, so the executor's revalidation runs against
    the monitoring engine's own read-only rules.
    """
    policy = policy or POLICIES[journal.timeframe]
    held = journal.latest()
    if held is None:
        # Captured just after the bar closed, never later than the test clock.
        held = evidence(journal.timeframe, bar,
                        at=min(NOW, bar + period(journal.timeframe) + timedelta(minutes=2)))
        assert journal.ingest(held)
    nonce = nonce if nonce is not None else held.nonce
    with journal.open() as db:
        db.execute(
            "INSERT INTO cycles (bar_open,recorded,verification,reason,direction,alert,session)"
            " VALUES (?,?,?,?,?,?,?)",
            (bar.isoformat(), NOW.isoformat(), verification, "synthetic", direction,
             "SUPPRESSED", "STOPPED"),
        )
    journal.save_view({
        "verification": verification,
        "reason": "synthetic",
        "evidence_nonce": nonce or None,
        "policy_fingerprint": policy_fingerprint(policy),
        "decision": {
            "direction": view_direction or direction,
            "generated_at": (NOW - timedelta(seconds=5)).isoformat(),
            "latest_observation": (view_bar or bar).isoformat().replace("+00:00", "Z"),
            "entry": None,
        },
    })
    return nonce


def on(**overrides) -> ExecSettings:
    base = {"mode": "SIMULATED", "auto_execute": True, "lot_mode": "MANUAL",
            "manual_lot": Decimal("0.01")}
    return ExecSettings(**{**base, **overrides})


def tick(store, broker, journals, now=NOW, policies=None):
    return auto_tick(store=store, broker=broker, journals=journals,
                     policies=POLICIES if policies is None else policies, now=now)


def orders(store: ExecStore) -> list[dict]:
    return [row for row in store.orders() if row["status"] != "BLOCKED"]


# --- disabled by default ---------------------------------------------------------


def test_automatic_execution_is_off_by_default_and_writes_nothing(store, broker, journals):
    assert ExecSettings().auto_execute is False
    assert ExecSettings().auto_timeframes == ("M15",)
    record(journals["M15"], bar=M15_BAR)
    result = tick(store, broker, journals)
    assert result["state"] == "DISABLED"
    assert store.orders() == [] and store.auto_attempts() == []


def test_auto_on_but_execution_mode_disabled_still_does_nothing(store, broker, journals):
    store.save_settings(on(mode="DISABLED"))
    record(journals["M15"], bar=M15_BAR)
    assert tick(store, broker, journals)["state"] == "DISABLED"
    assert store.orders() == []


# --- M15 execution and provenance -------------------------------------------------


def test_a_verified_m15_cycle_opens_one_simulated_position(store, broker, journals):
    store.save_settings(on())
    nonce = record(journals["M15"], bar=M15_BAR)
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["outcome"] == "OPEN", result
    assert result["timeframes"]["H1"] == {"state": "NOT_ENABLED"}
    [row] = orders(store)
    assert row["status"] == "OPEN"
    assert row["origin"] == "AUTO" and row["timeframe"] == "M15"
    assert row["signal_bar"] == M15_BAR.isoformat() and row["signal_nonce"] == nonce
    assert row["intent_id"] == f"SIMULATED:M15:BUY:{M15_BAR.isoformat()}"
    assert row["account_mode"] == "SIMULATED"
    assert row["sl"] and row["tp"]  # a protective stop is always placed
    [attempt] = store.auto_attempts()
    assert attempt["outcome"] == "OPEN" and attempt["timeframe"] == "M15"


def test_the_same_completed_bar_is_never_executed_twice(store, broker, journals):
    store.save_settings(on(max_concurrent=2, max_trades_per_day=5))
    record(journals["M15"], bar=M15_BAR)
    tick(store, broker, journals)
    again = tick(store, broker, journals)
    assert again["timeframes"]["M15"]["state"] == "ALREADY_ATTEMPTED"
    assert preview(store, journals["M15"], "M15", NOW, POLICIES["M15"])["state"] == \
        "ALREADY_ATTEMPTED"
    assert len(orders(store)) == 1 and len(store.auto_attempts()) == 1


def test_restart_resumes_without_a_second_entry(store, broker, journals, tmp_path):
    store.save_settings(on(max_concurrent=2))
    record(journals["M15"], bar=M15_BAR)
    tick(store, broker, journals)
    # A new process: fresh objects over the same files.
    fresh = {"M15": Journal(tmp_path / "m15.db", "M15"), "H1": Journal(tmp_path / "h1.db", "H1")}
    store2 = ExecStore(fresh["M15"].open)
    broker2 = SimulatedBroker(SimulatedBook(fresh["M15"].open), now=NOW + timedelta(minutes=3))
    result = tick(store2, broker2, fresh, now=NOW + timedelta(minutes=3))
    assert result["timeframes"]["M15"]["state"] == "ALREADY_ATTEMPTED"
    assert len(orders(store2)) == 1
    assert len(broker2.positions()) == 1


def test_an_interrupted_attempt_is_not_retried_and_its_intent_is_reconciled(
    store, broker, journals
):
    """A crash between the claim and the outcome leaves a claim, never a second order."""
    store.save_settings(on())
    nonce = record(journals["M15"], bar=M15_BAR)
    assert store.claim_auto(timeframe="M15", bar_open=M15_BAR, nonce=nonce, direction="BUY",
                            now=NOW)
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["state"] == "ALREADY_ATTEMPTED"
    assert store.orders() == []
    assert store.auto_attempts()[0]["outcome"] == "INTERRUPTED"


def test_concurrent_loops_produce_exactly_one_entry(store, broker, journals, tmp_path):
    store.save_settings(on(max_concurrent=2, max_trades_per_day=10))
    record(journals["M15"], bar=M15_BAR)
    results: list[dict] = []
    errors: list[BaseException] = []

    def loop():
        try:
            own = {"M15": Journal(tmp_path / "m15.db", "M15"),
                   "H1": Journal(tmp_path / "h1.db", "H1")}
            results.append(tick(ExecStore(own["M15"].open),
                                SimulatedBroker(SimulatedBook(own["M15"].open), now=NOW), own))
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=loop) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    states = sorted(result["timeframes"]["M15"]["state"] for result in results)
    assert states.count("ATTEMPTED") == 1 and states.count("ALREADY_ATTEMPTED") == 5
    assert len(orders(store)) == 1 and len(broker.positions()) == 1


# --- freshness and completed-bar identity -----------------------------------------


def test_only_the_current_completed_bar_is_executable(store, broker, journals):
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR - timedelta(minutes=15))
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["state"] == "NOT_CURRENT"
    assert store.orders() == [] and store.auto_attempts() == []


def test_a_cycle_that_is_not_verified_or_not_directional_is_not_executed(
    store, broker, journals
):
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR, verification="STALE")
    assert tick(store, broker, journals)["timeframes"]["M15"]["state"] == "NOT_VERIFIED"
    record(journals["M15"], bar=M15_BAR, direction="NO_TRADE")
    assert tick(store, broker, journals)["timeframes"]["M15"]["state"] == "NO_DIRECTION"
    assert store.orders() == []


@pytest.mark.parametrize(
    "change",
    [{"view_direction": "SELL"}, {"nonce": ""}, {"view_bar": M15_BAR - timedelta(minutes=15)}],
)
def test_the_view_must_be_the_decision_the_cycle_verified(store, broker, journals, change):
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR, **change)
    assert tick(store, broker, journals)["timeframes"]["M15"]["state"] == "VIEW_MISMATCH"
    assert store.orders() == []


def test_a_reference_basis_refusal_reaches_no_order(store, broker, journals):
    """G3: an undeclared or unlike reference basis is UNAVAILABLE, so it is
    never executable. Monitoring being approved and running is not an
    execution authorization -- only a VERIFIED cycle is a candidate at all."""
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR, verification="UNAVAILABLE")
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["state"] == "NOT_VERIFIED"
    assert store.orders() == [] and store.auto_attempts() == []


def test_a_journal_of_another_timeframe_is_never_read_as_this_one(journals):
    record(journals["H1"], bar=H1_BAR)
    signal, state, _ = candidate(journals["H1"], "M15", NOW, POLICIES["M15"])
    assert signal is None and state == "NO_JOURNAL"


# --- H1 eligibility ---------------------------------------------------------------


def test_h1_is_not_executed_unless_the_owner_enables_it(store, broker, journals):
    store.save_settings(on())
    record(journals["H1"], bar=H1_BAR)
    result = tick(store, broker, journals)
    assert result["timeframes"]["H1"] == {"state": "NOT_ENABLED"}
    assert store.orders() == []


def test_an_enabled_verified_h1_cycle_executes_with_its_own_provenance(
    store, broker, journals
):
    store.save_settings(on(auto_timeframes=("H1",)))
    nonce = record(journals["H1"], bar=H1_BAR)
    result = tick(store, broker, journals)
    assert result["timeframes"]["H1"]["outcome"] == "OPEN", result
    [row] = orders(store)
    assert row["timeframe"] == "H1" and row["signal_bar"] == H1_BAR.isoformat()
    assert row["signal_nonce"] == nonce
    assert row["intent_id"] == f"SIMULATED:H1:BUY:{H1_BAR.isoformat()}"


def test_h1_freshness_is_two_h1_bars_and_m15_freshness_two_m15_bars(store, broker):
    store.save_settings(on(auto_timeframes=("M15", "H1")))
    bar = NOW - timedelta(minutes=90)
    gate = lambda tf: next(  # noqa: E731
        g for g in plan_entry(
            store=store, broker=broker, settings=on(),
            signal=ExecSignal("BUY", bar, None, "VERIFIED", "n", timeframe=tf),
            now=NOW, positions=(),
        ).gates if g.name == "Signal freshness"
    )
    assert gate("H1").state == "PASS"
    assert gate("M15").state == "BLOCK"
    assert next(g for g in plan_entry(
        store=store, broker=broker, settings=on(),
        signal=ExecSignal("BUY", bar, None, "VERIFIED", "n", timeframe="D1"),
        now=NOW, positions=()).gates if g.name == "Decision timeframe").state == "BLOCK"


def test_the_unapproved_h1_filter_for_m15_is_not_applied(store, broker, journals):
    """An H1 SELL never withholds an M15 BUY: the veto stays unwired."""
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR, direction="BUY")
    record(journals["H1"], bar=H1_BAR, direction="SELL")
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["outcome"] == "OPEN"
    for module in (auto_module, exec_module):
        source = inspect.getsource(module)
        assert "import local_gold_veto" not in source and "app.local_gold_veto" not in source


# --- one account, one budget, across timeframes -----------------------------------


def test_m15_and_h1_share_the_concurrency_limit(store, broker, journals):
    store.save_settings(on(auto_timeframes=("M15", "H1"), max_concurrent=1))
    record(journals["M15"], bar=M15_BAR)
    record(journals["H1"], bar=H1_BAR)
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["outcome"] == "OPEN"
    assert result["timeframes"]["H1"]["outcome"] in ("BLOCKED", "DUPLICATE")
    assert "against a limit of 1" in result["timeframes"]["H1"]["detail"]
    assert len(orders(store)) == 1 and len(broker.positions()) == 1


def test_m15_and_h1_on_the_same_timestamp_are_distinct_orders(store, broker, journals):
    """10:00 is both an M15 and an H1 bar; identity carries the timeframe."""
    now = datetime(2026, 9, 23, 6, 15, tzinfo=UTC)
    store.save_settings(on(auto_timeframes=("M15", "H1"), max_concurrent=2))
    broker = SimulatedBroker(broker.store, now=now)  # a quote read now, not 15 minutes ago
    bar = datetime(2026, 9, 23, 6, 0, tzinfo=UTC)
    m15_sig = ExecSignal("BUY", bar, None, "VERIFIED", "m15-n", timeframe="M15")
    h1_sig = ExecSignal("BUY", bar, None, "VERIFIED", "h1-n", timeframe="H1")
    first = submit(store=store, broker=broker, settings=store.settings(), signal=m15_sig, now=now)
    second = submit(store=store, broker=broker, settings=store.settings(), signal=h1_sig, now=now)
    assert first["status"] == "OPEN", first
    assert second["status"] == "OPEN", [g for g in second["plan"]["gates"] if g["state"] == "BLOCK"]
    assert {row["intent_id"] for row in orders(store)} == {
        f"SIMULATED:M15:BUY:{bar.isoformat()}", f"SIMULATED:H1:BUY:{bar.isoformat()}"}


def test_the_daily_risk_budget_is_combined_across_timeframes(store, broker, journals):
    """Each entry alone fits the budget; both together would not."""
    # 10000 * 0.1% = 10.00 budget; 0.02 lot at a 4.00 stop costs 8.14 each.
    store.save_settings(on(auto_timeframes=("M15", "H1"), max_concurrent=2,
                           manual_lot=Decimal("0.02"), daily_loss_limit_pct=Decimal("0.1")))
    record(journals["M15"], bar=M15_BAR)
    record(journals["H1"], bar=H1_BAR)
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["outcome"] == "OPEN"
    assert result["timeframes"]["H1"]["outcome"] == "BLOCKED"
    assert "cannot fund" in result["timeframes"]["H1"]["detail"]
    assert len(broker.positions()) == 1


def test_an_opposite_entry_from_another_timeframe_is_refused(store, broker, journals):
    store.save_settings(on(auto_timeframes=("M15", "H1"), max_concurrent=2))
    record(journals["M15"], bar=M15_BAR, direction="BUY")
    record(journals["H1"], bar=H1_BAR, direction="SELL")
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["outcome"] == "OPEN"
    assert result["timeframes"]["H1"]["outcome"] == "BLOCKED"
    assert "opposite" in result["timeframes"]["H1"]["detail"]
    assert [p.direction for p in broker.positions()] == ["BUY"]


def test_the_daily_entry_cap_is_shared(store, broker, journals):
    store.save_settings(on(auto_timeframes=("M15", "H1"), max_concurrent=2,
                           max_trades_per_day=1))
    record(journals["M15"], bar=M15_BAR)
    record(journals["H1"], bar=H1_BAR)
    result = tick(store, broker, journals)
    assert result["timeframes"]["H1"]["outcome"] == "BLOCKED"
    assert "entries claimed today" in result["timeframes"]["H1"]["detail"]


def test_maximum_exposure_is_shared(store, broker, journals):
    store.save_settings(on(auto_timeframes=("M15", "H1"), max_concurrent=2,
                           max_exposure_lots=Decimal("0.01")))
    record(journals["M15"], bar=M15_BAR)
    record(journals["H1"], bar=H1_BAR)
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["outcome"] == "OPEN"
    assert "lot limit" in result["timeframes"]["H1"]["detail"]


def _closed(store: ExecStore, *, reason: str, net: str, closed: datetime, timeframe="M15"):
    with store._connect() as db:
        db.execute(
            "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction, "
            "lot, entry, sl, tp, status, closed, exit_reason, net, timeframe, origin) "
            "VALUES (?, ?, ?, 'SIMULATED', 'BUY', '0.01', '2700', '2696', '2706', 'CLOSED', "
            "?, ?, ?, ?, 'AUTO')",
            (f"x-{reason}-{timeframe}", closed.isoformat(), "2026-09-23", closed.isoformat(),
             reason, net, timeframe),
        )


def test_an_m15_target_puts_h1_into_cooldown(store, broker, journals):
    store.save_settings(on(auto_timeframes=("H1",)))
    _closed(store, reason="TP", net="5.93", closed=NOW - timedelta(minutes=10))
    record(journals["H1"], bar=H1_BAR)
    result = tick(store, broker, journals)
    assert result["timeframes"]["H1"]["outcome"] == "BLOCKED"
    assert "Cooldown until" in result["timeframes"]["H1"]["detail"]


def test_an_m15_loss_counts_toward_the_h1_daily_loss_limit(store, broker, journals):
    store.save_settings(on(auto_timeframes=("H1",)))  # 2% of 10000 = 200
    _closed(store, reason="SL", net="-200.00", closed=NOW - timedelta(hours=2))
    record(journals["H1"], bar=H1_BAR)
    result = tick(store, broker, journals)
    assert result["timeframes"]["H1"]["outcome"] == "BLOCKED"
    assert "Limit reached" in result["timeframes"]["H1"]["detail"]


# --- safety switches and broker failures ------------------------------------------


def test_the_kill_switch_stops_the_loop(store, broker, journals):
    store.save_settings(on())
    store.set_killed(True)
    record(journals["M15"], bar=M15_BAR)
    assert tick(store, broker, journals)["state"] == "KILLED"
    assert store.orders() == [] and store.auto_attempts() == []


class _Blind(SimulatedBroker):
    def positions(self):
        raise BrokerUnavailable("position book unreadable")


def test_an_unreadable_position_book_stops_new_entries(store, journals, broker):
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR)
    result = tick(store, _Blind(broker.store, now=NOW), journals)
    # The attempt reads the book before it plans, reserves or sends anything.
    assert result["timeframes"]["M15"]["outcome"] == "BROKER_UNAVAILABLE"
    assert store.orders() == []
    assert store.auto_attempts()[0]["outcome"] == "BROKER_UNAVAILABLE"


class _Lost(SimulatedBroker):
    """The send reaches the book but its acknowledgement is lost."""

    def order_send(self, **kwargs):
        super().order_send(**kwargs)
        raise TimeoutError("acknowledgement lost")


def test_an_uncertain_fill_is_reconciled_and_counted_before_the_next_timeframe(
    store, broker, journals
):
    store.save_settings(on(auto_timeframes=("M15", "H1"), max_concurrent=1))
    record(journals["M15"], bar=M15_BAR)
    record(journals["H1"], bar=H1_BAR)
    result = tick(store, _Lost(broker.store, now=NOW), journals)
    # The simulator keeps a complete book, so the lost acknowledgement is
    # resolved to OPEN from the broker's own evidence, never assumed.
    assert result["timeframes"]["M15"]["outcome"] == "OPEN"
    assert result["timeframes"]["H1"]["outcome"] in ("BLOCKED", "DUPLICATE")
    assert len(broker.positions()) == 1


class _Wide(SimulatedBroker):
    def quote(self):
        base = super().quote()
        return Quote(bid=base.bid, ask=base.bid + Decimal("2.00"), at_utc=base.at_utc)


class _Old(SimulatedBroker):
    def quote(self):
        base = super().quote()
        return Quote(bid=base.bid, ask=base.ask, at_utc=base.at_utc - timedelta(minutes=5))


@pytest.mark.parametrize(("adapter", "gate"), [(_Wide, "Spread"), (_Old, "Broker quote")])
def test_spread_and_quote_freshness_are_enforced(store, broker, journals, adapter, gate):
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR)
    result = tick(store, adapter(broker.store, now=NOW), journals)
    assert result["timeframes"]["M15"]["outcome"] == "BLOCKED"
    [row] = store.orders()
    assert row["status"] == "BLOCKED" and row["origin"] == "AUTO"
    plan = plan_entry(store=store, broker=adapter(broker.store, now=NOW), settings=on(),
                      signal=ExecSignal("BUY", M15_BAR, None, "VERIFIED", "z"), now=NOW,
                      positions=())
    assert next(g for g in plan.gates if g.name == gate).state == "BLOCK"


def _position(**overrides) -> BrokerPosition:
    base = {"ticket": "EXT-1", "intent_id": "", "direction": "BUY", "lot": Decimal("0.01"),
            "entry": Decimal("2700"), "sl": Decimal("2690"), "tp": Decimal("2720"),
            "opened_utc": NOW}
    return BrokerPosition(**{**base, **overrides})


def test_a_broker_position_outside_the_ledger_takes_a_slot(store, broker):
    store.save_settings(on())
    plan = plan_entry(store=store, broker=broker, settings=on(),
                      signal=ExecSignal("BUY", M15_BAR, None, "VERIFIED", "z"), now=NOW,
                      positions=(_position(), _position(ticket="EXT-2")))
    assert next(g for g in plan.gates if g.name == "Concurrent positions").state == "BLOCK"


def test_a_broker_position_without_a_stop_makes_exposure_unknown(store, broker):
    store.save_settings(on(max_concurrent=2))
    plan = plan_entry(store=store, broker=broker, settings=on(max_concurrent=2),
                      signal=ExecSignal("BUY", M15_BAR, None, "VERIFIED", "z"), now=NOW,
                      positions=(_position(sl=Decimal("0")),))
    assert next(g for g in plan.gates if g.name == "Account exposure known").state == "BLOCK"
    assert not plan.allowed


def test_an_mt5_export_that_omits_positions_is_unknown_not_flat(tmp_path: Path):
    path = tmp_path / "mt5.json"
    path.write_text(json.dumps({
        "is_demo": True, "balance": "1000", "equity": "1000", "free_margin": "1000",
        "leverage": 100, "read_at_utc": NOW.isoformat(), "bid": "2700", "ask": "2700.3",
    }))
    with pytest.raises(BrokerUnavailable, match="never assumed to be zero"):
        Mt5LocalReadOnlyBroker(path).positions()


def test_automatic_execution_refuses_any_adapter_but_the_simulator(store, journals, tmp_path):
    path = tmp_path / "mt5.json"
    path.write_text(json.dumps({
        "is_demo": True, "balance": "1000", "equity": "1000", "free_margin": "1000",
        "leverage": 100, "read_at_utc": NOW.isoformat(), "bid": "2700", "ask": "2700.3",
        "positions": [],
    }))
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR)
    result = tick(store, Mt5LocalReadOnlyBroker(path), journals)
    assert result["state"] == "REFUSED"
    assert store.orders() == []


def test_settings_from_before_g6_load_with_automation_off(store):
    legacy = ExecSettings(mode="SIMULATED").model_dump()
    for key in ("auto_execute", "auto_timeframes", "max_spread", "max_exposure_lots"):
        legacy.pop(key)
    store.set_state("settings", json.dumps(legacy, default=str))
    loaded = store.settings()
    assert loaded.mode == "SIMULATED" and loaded.auto_execute is False


def test_invalid_automatic_timeframes_are_refused():
    with pytest.raises(ValueError):
        ExecSettings(auto_timeframes=())
    with pytest.raises(ValueError):
        ExecSettings(auto_timeframes=("M15", "M15"))
    with pytest.raises(ValueError):
        ExecSettings(auto_timeframes=("M5",))  # type: ignore[arg-type]


def test_a_ledger_from_before_g6_is_migrated_in_place(tmp_path: Path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE exec_orders (intent_id TEXT PRIMARY KEY, created TEXT NOT NULL,"
            " trade_day TEXT NOT NULL, account_mode TEXT NOT NULL, direction TEXT NOT NULL,"
            " lot TEXT NOT NULL, entry TEXT, sl TEXT, tp TEXT, status TEXT NOT NULL,"
            " retcode TEXT, ticket TEXT, refusals TEXT NOT NULL DEFAULT '[]', signal_bar TEXT,"
            " signal_nonce TEXT, closed TEXT, exit_price TEXT, exit_reason TEXT, gross TEXT,"
            " fees TEXT, net TEXT)"
        )
        db.execute("INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, "
                   "direction, lot, status) VALUES ('SIMULATED:BUY:old', 'x', '2026-09-22', "
                   "'SIMULATED', 'BUY', '0.01', 'CLOSED')")
    store = ExecStore(lambda: sqlite3.connect(path))
    [row] = store.orders()
    assert row["timeframe"] == "M15" and row["origin"] == "MANUAL"
    ExecStore(lambda: sqlite3.connect(path))  # idempotent


def test_reconciliation_leaves_an_in_flight_reservation_alone(store, broker):
    """Another loop's reconcile must not release an intent whose send is in flight."""
    from app.local_gold_exec import reconcile

    store.save_settings(on())
    sig = ExecSignal("BUY", M15_BAR, None, "VERIFIED", "flight")
    plan = plan_entry(store=store, broker=broker, settings=on(), signal=sig, now=NOW,
                      positions=())
    intent, _ = store.reserve_intent(signal=sig, plan=plan, now=NOW, account_mode="SIMULATED",
                                     spec=broker.spec(), risk_budget=plan.risk_budget,
                                     settings=on())
    assert intent is not None
    reconcile(store=store, broker=broker, now=NOW + timedelta(seconds=5))
    assert store.orders()[0]["status"] == "RESERVED"
    # Past the grace period with nothing at the broker, it was never placed.
    reconcile(store=store, broker=broker, now=NOW + timedelta(minutes=2))
    assert store.orders()[0]["status"] == "NOT_PLACED"


# --- HTTP boundary and the real monitoring path ------------------------------------


def test_the_auto_route_is_owner_only_and_disabled_by_default(monkeypatch, tmp_path: Path):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_H1_DB", raising=False)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 1))
    assert client.post("/api/local/gold/exec/auto").status_code == 401
    bridge = {"Authorization": f"Bearer {'b' * 32}"}
    assert client.post("/api/local/gold/exec/auto", headers=bridge).status_code == 401
    owner = {"Authorization": f"Bearer {'o' * 32}"}
    body = client.post("/api/local/gold/exec/auto", headers=owner).json()
    assert body["auto_result"]["state"] == "DISABLED"
    assert body["auto"]["enabled"] is False
    assert body["auto"]["h1_filter_for_m15"] == "INACTIVE"
    assert body["auto"]["candidates"]["H1"]["state"] == "NO_JOURNAL"
    assert body["orders"] == []
    assert body["execution_authorization"]["mt5_demo"] == "NOT_AUTHORIZED"
    remote = TestClient(app, base_url="http://127.0.0.1", client=("10.0.0.9", 1))
    assert remote.post("/api/local/gold/exec/auto", headers=owner).status_code == 403


def test_a_real_check_and_cycle_drive_one_automatic_simulated_entry(
    tmp_path: Path, monkeypatch
):
    """Check Now and the cycle through the real handlers, then the auto pass."""
    from fastapi.testclient import TestClient

    from app.api import local_gold as gold_api
    from tests.local_gold import demo_server

    # The demo fixture writes process-wide state; register each piece so it is
    # restored after this test rather than leaking into the next one.
    for key in ("VSIGNAL_LOCAL_GOLD_ENABLED", "VSIGNAL_LOCAL_GOLD_OWNER_TOKEN",
                "VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "VSIGNAL_LOCAL_GOLD_DB"):
        monkeypatch.setenv(key, "")
    monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_H1_DB", raising=False)
    monkeypatch.setattr(gold_api, "_policy", gold_api._policy)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway",
                        gold_api.LiveCrossAssetMarketDataGateway)
    app = demo_server.create_demo(tmp_path / "gold.db")
    owner = {"Authorization": f"Bearer {demo_server.OWNER_TOKEN}"}
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        before = completed_bar(datetime.now(UTC))
        checked = client.post("/api/local/gold/check", headers=owner).json()
        assert checked["verification"] == "VERIFIED", checked["reason"]
        cycle = client.post("/api/local/gold/cycle", headers=owner).json()
        if completed_bar(datetime.now(UTC)) != before:
            pytest.skip("candle boundary crossed mid-test")
        assert cycle["verification"] == "VERIFIED", cycle
        client.post("/api/local/gold/exec/connect", headers=owner, json={"kind": "SIMULATED"})
        client.post("/api/local/gold/exec/kill", headers=owner, json={"engaged": False})
        client.post("/api/local/gold/exec/settings", headers=owner, json={
            "mode": "SIMULATED", "auto_execute": True, "session_mode": "CUSTOM",
            "session_start": "00:00", "session_end": "23:59",
        })
        first = client.post("/api/local/gold/exec/auto", headers=owner).json()
        second = client.post("/api/local/gold/exec/auto", headers=owner).json()
    m15 = first["auto_result"]["timeframes"]["M15"]
    if cycle["direction"] in ("BUY", "SELL"):
        assert m15["state"] == "ATTEMPTED", m15
        assert second["auto_result"]["timeframes"]["M15"]["state"] == "ALREADY_ATTEMPTED"
        rows = [row for row in second["orders"] if row["origin"] == "AUTO"]
        assert len(rows) == 1 and rows[0]["signal_bar"] == before.isoformat()
        assert rows[0]["direction"] == cycle["direction"]
    else:
        assert m15["state"] == "NO_DIRECTION"
        assert second["orders"] == []


# --- revalidation against current approval and evidence (PM audit blocker) --------


@pytest.mark.parametrize(
    ("policies", "state"),
    [
        # The approval expired while the candle is still current.
        ({"M15": approval(valid_from_utc=NOW - timedelta(hours=2),
                          valid_until_utc=NOW - timedelta(minutes=1))}, "NOT_REVALIDATED"),
        # The approval was replaced: the stored view's fingerprint no longer matches.
        ({"M15": approval(approval_id="REPLACED")}, "NOT_REVALIDATED"),
        # Tightened bounds the stored comparison no longer satisfies.
        ({"M15": approval(max_quote_age_seconds=5)}, "NOT_REVALIDATED"),
        # No approval at all, or one for another timeframe.
        ({"M15": None}, "NOT_APPROVED"),
        ({}, "NOT_APPROVED"),
        ({"M15": approval("H1")}, "NOT_APPROVED"),
    ],
)
def test_a_verified_decision_is_not_executable_once_its_approval_no_longer_holds(
    store, broker, journals, policies, state
):
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR)  # VERIFIED under the original approval
    result = tick(store, broker, journals, policies=policies)
    assert result["timeframes"]["M15"]["state"] == state, result
    assert store.orders() == [] and store.auto_attempts() == []
    assert preview(store, journals["M15"], "M15", NOW, policies.get("M15"))["state"] == state


def test_invalidated_broker_evidence_cannot_qualify(store, broker, journals):
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR)
    view = journals["M15"].last_view()
    # The monitoring engine's own invalidation also withdraws the view.
    journals["M15"].invalidate_source()
    assert tick(store, broker, journals)["timeframes"]["M15"]["state"] == "VIEW_MISMATCH"
    # Even a view that survived the invalidation is refused by revalidation.
    journals["M15"].save_view(view)
    with journals["M15"].open() as db:
        db.execute("INSERT OR REPLACE INTO state VALUES ('source_invalid', '1')")
    result = tick(store, broker, journals)
    assert result["timeframes"]["M15"]["state"] == "NOT_REVALIDATED"
    assert "invalid or unavailable" in result["timeframes"]["M15"]["detail"]
    assert store.orders() == [] and store.auto_attempts() == []


def test_newer_evidence_than_the_verified_view_cannot_qualify(store, broker, journals):
    """The view was verified on older evidence; the latest evidence was never compared."""
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR)
    assert journals["M15"].ingest(evidence("M15", M15_BAR, at=NOW + timedelta(seconds=30)))
    result = tick(store, broker, journals, now=NOW + timedelta(seconds=40))
    assert result["timeframes"]["M15"]["state"] == "NOT_REVALIDATED"
    assert store.orders() == []


def test_stale_evidence_on_a_still_current_bar_cannot_qualify(store, broker, journals):
    store.save_settings(on())
    record(journals["M15"], bar=M15_BAR)
    later = NOW + timedelta(minutes=11)  # same completed bar, capture now 11 minutes old
    assert completed_bar(later, "M15") == M15_BAR
    result = tick(store, SimulatedBroker(broker.store, now=later), journals, now=later)
    assert result["timeframes"]["M15"]["state"] == "NOT_REVALIDATED"
    assert "stale" in result["timeframes"]["M15"]["detail"].lower()
    assert store.orders() == []


def test_h1_is_revalidated_against_its_own_approval_only(store, broker, journals):
    store.save_settings(on(auto_timeframes=("M15", "H1"), max_concurrent=2))
    record(journals["M15"], bar=M15_BAR)
    record(journals["H1"], bar=H1_BAR)
    result = tick(store, broker, journals,
                  policies={"M15": POLICIES["M15"], "H1": approval("H1", approval_id="X")})
    assert result["timeframes"]["M15"]["outcome"] == "OPEN"
    assert result["timeframes"]["H1"]["state"] == "NOT_REVALIDATED"


@pytest.mark.parametrize("reason", ["UNKNOWN", "OTHER"])
def test_an_exit_the_broker_did_not_name_starts_the_pause_after_a_target(
        store, broker, journals, reason):
    store.save_settings(on(auto_timeframes=("H1",)))
    _closed(store, reason=reason, net="-7.62", closed=NOW - timedelta(minutes=10))
    record(journals["H1"], bar=H1_BAR)
    detail = tick(store, broker, journals)["timeframes"]["H1"]["detail"]
    assert "Cooldown until" in detail  # never silently a free re-entry


@pytest.mark.parametrize("reason,stop", [("SL", True), ("STOP_OUT", True), ("UNKNOWN", True),
                                         ("OTHER", True), ("MANUAL", False), ("TP", False)])
def test_what_counts_as_a_stop_for_re_entry(store, reason, stop):
    from app.local_gold_exec import STOPS, _stops_today
    _closed(store, reason=reason, net="-1.00", closed=NOW - timedelta(minutes=30))
    with store._connect() as db:
        assert (_stops_today(db, "2026-09-23")[0] == 1) is stop
    assert (reason in STOPS) is stop
