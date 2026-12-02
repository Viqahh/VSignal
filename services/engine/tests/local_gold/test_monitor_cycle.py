"""MVP2-A: one offline cycle per completed M15 candle, and every way it refuses.

Synthetic and offline. The clock is injected, so no assertion depends on
wall-clock timing. A cycle must acquire nothing, reserve nothing and change no
session or view state, so every test here patches the market-data gateway and
the analysis service to objects that raise if a cycle ever touches them.
"""

from __future__ import annotations

import ast
import inspect
import json
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import local_gold
from app import local_gold_cycle as cycle_module
from app.api import local_gold as gold_api
from app.api.cross_asset_analysis_service import CrossAssetAnalysisService
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.local_gold import (
    CYCLE_HISTORY_LIMIT,
    GAP_REASON,
    INTERRUPTED_REASON,
    CorruptWatermark,
    Journal,
    completed_bar,
    policy_fingerprint,
)
from app.local_gold_cycle import (
    BOUNDARY_REASON,
    CANDLE_MISMATCH_REASON,
    CORRUPT_REASON,
    DUPLICATE_REASON,
    EVALUATION_FAILED_REASON,
    FUTURE_REQUEST_REASON,
    LOST_CLAIM_REASON,
    STALE_REQUEST_REASON,
    UNALIGNED_REASON,
    UNEVALUATED_REASON,
    CandleMismatch,
    offline_verdict,
    run_cycle,
)
from app.main import app
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle
from tests.local_gold.test_local_gold import (
    NOW,
    OPEN,
    alert_policy,
    build,
    evidence,
)

BAR = completed_bar(NOW)
VERIFIED_REASON = "Approved M15 broker comparison passed"


class FlatGateway:
    """A series with no trend: the analysis service answers NO_TRADE on its own."""

    def fetch(self, *_args, **_kwargs):
        start = OPEN - timedelta(minutes=15 * 59)
        return tuple(
            CrossAssetCandle(
                provider=CrossAssetProviderId.TWELVE_DATA,
                instrument="XAUUSD",
                asset_class="METAL",
                timeframe="M15",
                open_time=start + timedelta(minutes=15 * index),
                open=Decimal("2500"),
                high=Decimal("2501"),
                low=Decimal("2499"),
                close=Decimal("2500"),
                volume=None,
                is_closed=True,
            )
            for index in range(60)
        )


class Forbidden:
    """Anything a cycle must never reach."""

    def __init__(self, *_args, **_kwargs):
        raise AssertionError("an MVP2-A cycle must not acquire market data")


@pytest.fixture(autouse=True)
def no_acquisition(monkeypatch):
    """No cycle may construct a gateway or run the analysis service."""
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", Forbidden)
    monkeypatch.setattr(gold_api, "CrossAssetAnalysisService", Forbidden)


def armed(tmp_path: Path, broker=None, *, name: str = "gold.db") -> Journal:
    """A journal in the one state where an alert would be legitimate."""
    journal = Journal(tmp_path / name)
    assert journal.ingest(broker or evidence())
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)  # synthetic attestation only
    return journal


def checked(journal: Journal, broker=None, *, bar: datetime | None = None) -> dict:
    """The view a manual Check Now leaves behind, built by the real service."""
    analysis, _ = build()
    assert analysis.direction.value == "BUY"
    broker = broker or journal.latest()
    assert broker is not None
    view = {
        "running": True,
        "consent": True,
        "device_bound": True,
        "verification": "VERIFIED",
        "reason": VERIFIED_REASON,
        "decision": {
            "direction": analysis.direction.value,
            "generated_at": analysis.generated_at.isoformat(),
            "latest_observation": (bar or BAR).isoformat().replace("+00:00", "Z"),
            "entry": str(analysis.entry) if analysis.entry else None,
        },
        "alert": "SUPPRESSED",
        "quote_eligibility": "ELIGIBLE",
        "delivery": "DISABLED",
        "checked_at_utc": NOW.isoformat(),
        "evidence_nonce": broker.nonce,
        "policy_fingerprint": policy_fingerprint(alert_policy()),
    }
    # What the real Check Now leaves behind: the view and the canonical
    # decision bound to it, written as one unit.
    journal.save_checked(view, analysis)
    return view


def cycles(journal: Journal) -> list[tuple]:
    with journal.open() as db:
        return db.execute(
            "SELECT bar_open,verification,reason,direction,alert,session "
            "FROM cycles ORDER BY id"
        ).fetchall()


def alerts(journal: Journal) -> list[tuple]:
    with journal.open() as db:
        return db.execute("SELECT bar_key,delivery FROM alerts").fetchall()


def claim(journal: Journal) -> dict | None:
    with journal.open() as db:
        row = db.execute("SELECT value FROM state WHERE key='cycle_claim'").fetchone()
    return json.loads(row[0]) if row else None


def counted(verdict=("VERIFIED", VERIFIED_REASON, "BUY")) -> tuple[list, object]:
    """An instrumented stand-in for the offline evaluation."""
    seen: list = []

    def evaluate(journal, policy, bar_open, now):
        seen.append(bar_open)
        return verdict

    return seen, evaluate


# ---------------------------------------------------------------- identity


def test_one_cycle_per_bar_and_a_second_request_is_refused(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    clock = lambda: NOW  # noqa: E731 - the injected simulated clock

    first = run_cycle(journal, alert_policy, clock=clock)

    assert first["cycle"] == "RECORDED"
    assert first["bar_open_utc"] == BAR.isoformat()
    assert first["verification"] == "VERIFIED"
    assert first["direction"] == "BUY"
    assert first["alert"] == "RESERVED_DISABLED"
    assert first["delivery"] == "DISABLED"
    assert cycles(journal) == [
        (BAR.isoformat(), "VERIFIED", VERIFIED_REASON, "BUY", "RESERVED_DISABLED", "LIVE")
    ]
    assert journal.last_processed_bar() == BAR
    assert claim(journal) is None

    second = run_cycle(journal, alert_policy, clock=clock)

    assert second["cycle"] == "DUPLICATE"
    assert second["reason"] == DUPLICATE_REASON
    assert len(cycles(journal)) == 1
    # The refused duplicate reserves nothing: still the one alert.
    assert [row[1] for row in alerts(journal)] == ["DISABLED"]


def test_the_next_bar_is_a_new_cycle_and_a_replayed_clock_is_a_duplicate(
    tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)
    assert run_cycle(journal, alert_policy, clock=lambda: NOW)["cycle"] == "RECORDED"

    later = NOW + timedelta(minutes=15)
    second = run_cycle(journal, alert_policy, clock=lambda: later)

    assert second["cycle"] == "RECORDED"
    assert second["bar_open_utc"] == completed_bar(later).isoformat()
    # The evidence and the saved comparison are for the previous candle.
    assert second["verification"] == "UNAVAILABLE"
    assert second["reason"] == CANDLE_MISMATCH_REASON
    assert second["direction"] == "NONE"

    replay = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert replay["cycle"] == "DUPLICATE"
    assert len(cycles(journal)) == 2
    assert journal.last_processed_bar() == completed_bar(later)


def test_a_verdict_for_another_candle_is_never_recorded_under_this_bar(
    tmp_path: Path
):
    journal = armed(tmp_path)
    # A comparison for the candle before the one this cycle is about.
    checked(journal, bar=BAR - timedelta(minutes=15))

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["reason"] == UNEVALUATED_REASON
    assert outcome["direction"] == "NONE"
    assert cycles(journal) == [
        (BAR.isoformat(), "UNAVAILABLE", UNEVALUATED_REASON, "NONE", "NONE", "LIVE")
    ]


def test_current_check_reason_is_recorded_without_promoting_verification(tmp_path: Path):
    journal = armed(tmp_path)
    reason = "Not enough completed broker candles to decide: 54 of 60 consecutive M15 bars observed"
    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW, unavailable_reason=reason)
    assert (outcome["verification"], outcome["reason"], outcome["direction"]) == (
        "UNAVAILABLE", reason, "NONE")
    assert cycles(journal)[-1][1:4] == ("UNAVAILABLE", reason, "NONE")


def test_a_comparison_from_other_evidence_or_another_policy_is_not_this_candles(
    tmp_path: Path
):
    journal = armed(tmp_path)
    view = checked(journal)

    journal.save_view({**view, "evidence_nonce": "f" * 32})
    assert offline_verdict(journal, alert_policy(), BAR, NOW)[1] == UNEVALUATED_REASON

    journal.save_view({**view, "policy_fingerprint": "f" * 64})
    assert offline_verdict(journal, alert_policy(), BAR, NOW)[1] == UNEVALUATED_REASON

    journal.save_view({**view, "decision": {**view["decision"], "generated_at": "nonsense"}})
    assert offline_verdict(journal, alert_policy(), BAR, NOW)[1] == UNEVALUATED_REASON


def test_a_candle_boundary_crossed_mid_cycle_fails_closed(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    readings = iter([NOW])
    rolled = NOW + timedelta(minutes=15)

    outcome = run_cycle(journal, alert_policy, clock=lambda: next(readings, rolled))

    assert outcome["cycle"] == "RECORDED"
    assert outcome["bar_open_utc"] == BAR.isoformat()
    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["reason"] == BOUNDARY_REASON
    assert outcome["direction"] == "NONE"
    assert cycles(journal)[0][3] == "NONE"


# ------------------------------------------------------- offline and silent


def test_a_cycle_acquires_nothing_even_with_a_valid_policy_and_fresh_comparison(
    tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    # The autouse fixture makes the gateway and the analysis service explode if
    # a cycle reaches them, and nothing in the cycle's import graph can.
    assert outcome["verification"] == "VERIFIED"
    assert [row[1] for row in alerts(journal)] == ["DISABLED"]
    # Structurally, not just by patching: the cycle module names no gateway or
    # analysis service at all, and imports nothing from the HTTP layer that
    # could reach one.
    tree = ast.parse(Path(str(cycle_module.__file__)).read_text())
    imported = {
        node.module or ""
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    identifiers = {
        node.id for node in ast.walk(tree) if isinstance(node, ast.Name)
    } | {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert not [name for name in imported if name.startswith("app.api")]
    assert not [
        name for name in identifiers if "Gateway" in name or "Service" in name
    ]


def test_a_no_trade_verdict_is_recorded_and_stays_silent(tmp_path: Path):
    flat = CrossAssetAnalysisService(FlatGateway(), clock=lambda: NOW).build(
        instrument="XAUUSD",
        timeframe="M15",
        style=TradingStyle.DAY_TRADE,
        strategy=StrategyFamily.TREND_FOLLOWING,
    )
    assert flat.analysis.direction.value == "NO_TRADE"
    broker = evidence(
        bid="2500", ask="2501", open="2500", high="2501", low="2499", close="2500"
    )
    journal = armed(tmp_path, broker)
    view = checked(journal, broker)
    journal.save_view(
        {
            **view,
            "decision": {
                **view["decision"],
                "direction": flat.analysis.direction.value,
                "generated_at": flat.analysis.generated_at.isoformat(),
            },
        }
    )

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["direction"] == "NO_TRADE"
    assert outcome["alert"] == "NONE"
    assert cycles(journal)[0][3:5] == ("NO_TRADE", "NONE")
    assert alerts(journal) == []


def test_a_verified_buy_reserves_one_alert_and_leaves_delivery_disabled(
    tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["direction"] == "BUY"
    assert outcome["alert"] == "RESERVED_DISABLED"
    assert outcome["delivery"] == "DISABLED"
    # Reserved, never delivered: one row, no handoff file, no export.
    assert [row[1] for row in alerts(journal)] == ["DISABLED"]
    assert sorted(path.name for path in tmp_path.iterdir()) == ["gold.db"]


def test_a_cycle_changes_no_session_consent_or_view_state(tmp_path: Path):
    journal = armed(tmp_path)
    view = checked(journal)

    run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert journal.running(NOW)
    assert journal.consent()
    assert journal.last_view() == view
    assert journal.withdrawal_failure() is None


def test_without_an_approved_policy_every_cycle_is_unavailable_and_silent(
    tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)

    outcome = run_cycle(journal, lambda: None, clock=lambda: NOW)

    assert cycles(journal) == [
        (
            BAR.isoformat(),
            "UNAVAILABLE",
            "UTC/DST, source rights, freshness and price policy unapproved",
            "NONE",
            "NONE",
            "LIVE",
        )
    ]
    assert outcome["direction"] == "NONE"
    assert alerts(journal) == []


def test_a_scheduled_session_gap_is_recorded_and_stays_silent(tmp_path: Path):
    # One missing candle at 11:30, which the broker's own schedule shuts whole.
    gapped = evidence(
        closed_open_server=(OPEN - timedelta(minutes=30)).replace(tzinfo=None),
        running_open_server=OPEN.replace(tzinfo=None),
        tick_time_server=(OPEN + timedelta(minutes=5)).replace(tzinfo=None),
        sessions={"WEDNESDAY": [(0, 41400), (42300, 86400)]},
    )
    assert gapped.session_gap
    journal = armed(tmp_path, gapped)

    # Its completed candle is not this cycle's bar, so identity refuses first.
    assert offline_verdict(journal, alert_policy(), BAR, NOW)[1] == CANDLE_MISMATCH_REASON
    # Judged on its own candle, the broker's reason stands.
    assert offline_verdict(
        journal, alert_policy(), BAR - timedelta(minutes=30), NOW
    ) == ("UNAVAILABLE", GAP_REASON, "NONE")
    assert run_cycle(journal, alert_policy, clock=lambda: NOW)["cycle"] == "RECORDED"
    assert alerts(journal) == []


def test_invalid_evidence_ends_the_cycle_unavailable(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    journal.invalidate_source()  # what the bridge reports for a bad snapshot

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["reason"] == "Broker source invalid or unavailable"
    assert cycles(journal)[0][1] == "UNAVAILABLE"
    assert alerts(journal) == []


def test_a_stale_capture_is_stale_not_verified(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    late = NOW + timedelta(seconds=alert_policy().max_quote_age_seconds + 1)

    verification, reason, direction = offline_verdict(journal, alert_policy(), BAR, late)

    assert verification == "STALE"
    assert reason == "Capture observation stale or future dated"
    assert direction == "NONE"


# ------------------------------------------------------------- concurrency


def test_two_concurrent_requests_evaluate_once_and_record_once(
    monkeypatch, tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)
    seen: list = []
    start = threading.Barrier(2)

    def evaluate(_journal, _policy, bar_open, _now):
        seen.append(bar_open)
        return "VERIFIED", VERIFIED_REASON, "BUY"

    monkeypatch.setattr("app.local_gold_cycle.offline_verdict", evaluate)
    outcomes: list = []

    def worker():
        start.wait(timeout=10)
        outcomes.append(run_cycle(journal, alert_policy, clock=lambda: NOW))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive()

    assert sorted(outcome["cycle"] for outcome in outcomes) == ["DUPLICATE", "RECORDED"]
    # One claim, so exactly one evaluation and one audit row, whatever the
    # interleaving: the watermark is taken before any evaluation runs.
    assert len(seen) == 1
    assert cycles(journal) == [
        (BAR.isoformat(), "VERIFIED", VERIFIED_REASON, "BUY", "RESERVED_DISABLED", "LIVE")
    ]
    # One evaluation, and therefore exactly one reserved alert.
    assert [row[1] for row in alerts(journal)] == ["DISABLED"]
    assert claim(journal) is None


def test_a_claim_is_taken_before_any_evaluation(monkeypatch, tmp_path: Path):
    journal = armed(tmp_path)
    watermarks: list = []

    def evaluate(_journal, _policy, bar_open, _now):
        watermarks.append(journal.last_processed_bar())
        return "UNAVAILABLE", UNEVALUATED_REASON, "NONE"

    monkeypatch.setattr("app.local_gold_cycle.offline_verdict", evaluate)

    run_cycle(journal, alert_policy, clock=lambda: NOW)

    # The bar was already claimed and watermarked while the evaluation ran, so
    # a second request could not have reached the evaluation at all.
    assert watermarks == [BAR]


# ------------------------------------------------------ crash and failpoints


def test_a_failing_evaluation_still_resolves_the_claim_fail_closed(
    monkeypatch, tmp_path: Path
):
    journal = armed(tmp_path)

    def explode(*_args, **_kwargs):
        raise RuntimeError("failpoint")

    monkeypatch.setattr("app.local_gold_cycle.offline_verdict", explode)

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["cycle"] == "RECORDED"
    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["reason"] == EVALUATION_FAILED_REASON
    assert cycles(journal) == [
        (BAR.isoformat(), "UNAVAILABLE", EVALUATION_FAILED_REASON, "NONE", "NONE", "LIVE")
    ]
    assert claim(journal) is None
    assert alerts(journal) == []


def test_a_crash_between_claim_and_verdict_leaves_no_invented_verdict(
    tmp_path: Path
):
    journal = armed(tmp_path)
    status, row_id = journal.claim_cycle(BAR, NOW)  # the process dies here
    assert (status, row_id) == ("CLAIMED", 1)

    assert cycles(journal) == [(BAR.isoformat(), "CLAIMED", "", "NONE", "NONE", "LIVE")]
    assert claim(journal) == {"run_id": local_gold.RUN_ID, "row_id": 1}
    # The candle is already watermarked, so a restarted process cannot
    # re-evaluate it, and no verdict appears for it out of nowhere.
    restarted = Journal(tmp_path / "gold.db")
    assert run_cycle(restarted, alert_policy, clock=lambda: NOW)["cycle"] == "DUPLICATE"
    assert cycles(restarted)[0][1] == "CLAIMED"
    assert alerts(restarted) == []

    # The next candle's cycle marks the abandoned claim for what it is.
    later = NOW + timedelta(minutes=15)
    assert run_cycle(restarted, alert_policy, clock=lambda: later)["cycle"] == "RECORDED"
    history = cycles(restarted)
    assert history[0] == (BAR.isoformat(), "INTERRUPTED", INTERRUPTED_REASON,
                          "NONE", "NONE", "LIVE")
    assert len(history) == 2
    assert claim(restarted) is None


def test_a_claim_taken_over_is_never_resolved_afterwards(tmp_path: Path):
    journal = armed(tmp_path)
    _, abandoned = journal.claim_cycle(BAR, NOW)
    assert abandoned is not None
    journal.claim_cycle(BAR + timedelta(minutes=15), NOW + timedelta(minutes=15))

    assert not journal.resolve_cycle(abandoned, "VERIFIED", VERIFIED_REASON, "BUY", "SUPPRESSED")
    assert cycles(journal)[0][1] == "INTERRUPTED"


def test_a_claim_from_a_previous_process_is_never_resolved(
    monkeypatch, tmp_path: Path
):
    journal = armed(tmp_path)
    _, row_id = journal.claim_cycle(BAR, NOW)
    assert row_id is not None
    monkeypatch.setattr(local_gold, "RUN_ID", "f" * 32)  # a new process

    assert not journal.resolve_cycle(row_id, "VERIFIED", VERIFIED_REASON, "BUY", "SUPPRESSED")
    assert cycles(journal)[0][1] == "CLAIMED"


def test_a_lost_claim_is_reported_not_silently_recorded(
    monkeypatch, tmp_path: Path
):
    journal = armed(tmp_path)
    # A claim that is no longer ours: the journal refuses to finalize it.
    monkeypatch.setattr(
        Journal, "finalize_cycle", lambda *_args, **_kwargs: (False, "NONE")
    )

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["cycle"] == "INTERRUPTED"
    assert outcome["reason"] == LOST_CLAIM_REASON
    assert cycles(journal)[0][1] == "CLAIMED"


# ---------------------------------------------------------------- watermark


def test_a_malformed_watermark_refuses_before_any_evaluation(
    monkeypatch, tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)
    with journal.open() as db:
        db.execute("INSERT OR REPLACE INTO state VALUES ('last_processed_bar', 'rubbish')")
    seen, evaluate = counted()
    monkeypatch.setattr("app.local_gold_cycle.offline_verdict", evaluate)

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["cycle"] == "CORRUPT"
    assert outcome["reason"] == CORRUPT_REASON
    assert outcome["verification"] == "UNAVAILABLE"
    assert seen == []  # refused before the evaluation, not after it
    assert cycles(journal) == []
    assert alerts(journal) == []
    with pytest.raises(CorruptWatermark):
        journal.last_processed_bar()


def test_a_missing_watermark_is_a_first_run_not_a_fault(tmp_path: Path):
    journal = armed(tmp_path)
    assert journal.last_processed_bar() is None

    assert run_cycle(journal, alert_policy, clock=lambda: NOW)["cycle"] == "RECORDED"
    assert journal.last_processed_bar() == BAR


def test_the_audit_history_is_capped_without_touching_the_watermark(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    for index in range(CYCLE_HISTORY_LIMIT + 5):
        bar = BAR + timedelta(minutes=15 * index)
        status, row_id = journal.claim_cycle(bar, NOW)
        assert status == "CLAIMED"
        assert row_id is not None
        assert journal.resolve_cycle(row_id, "UNAVAILABLE", UNEVALUATED_REASON, "NONE", "NONE")
    recorded = cycles(journal)
    last = BAR + timedelta(minutes=15 * (CYCLE_HISTORY_LIMIT + 4))

    assert len(recorded) == CYCLE_HISTORY_LIMIT
    assert recorded[0][0] == (BAR + timedelta(minutes=15 * 5)).isoformat()
    assert recorded[-1][0] == last.isoformat()
    assert journal.last_processed_bar() == last


def test_pruning_and_a_restart_never_let_a_pruned_bar_be_reprocessed(
    monkeypatch, tmp_path: Path
):
    journal = armed(tmp_path)
    for index in range(CYCLE_HISTORY_LIMIT + 1):
        status, row_id = journal.claim_cycle(BAR + timedelta(minutes=15 * index), NOW)
        assert row_id is not None
        assert journal.resolve_cycle(row_id, "UNAVAILABLE", UNEVALUATED_REASON, "NONE", "NONE")
    watermark = journal.last_processed_bar()
    assert len(cycles(journal)) == CYCLE_HISTORY_LIMIT
    # The first bar's audit row is gone, and so is any evidence or alert row
    # that could have stood in for it.
    assert BAR.isoformat() not in [row[0] for row in cycles(journal)]
    with journal.open() as db:
        db.execute("DELETE FROM evidence")
        db.execute("DELETE FROM alerts")
    seen, evaluate = counted()
    monkeypatch.setattr("app.local_gold_cycle.offline_verdict", evaluate)

    assert journal.claim_cycle(BAR, NOW) == ("DUPLICATE", None)
    # A new process reading the same file refuses it too, before evaluating.
    restarted = Journal(tmp_path / "gold.db")
    assert restarted.last_processed_bar() == watermark
    assert run_cycle(restarted, alert_policy, clock=lambda: NOW)["cycle"] == "DUPLICATE"
    assert seen == []
    assert len(cycles(restarted)) == CYCLE_HISTORY_LIMIT
    assert alerts(restarted) == []


def test_a_restarted_backend_cycles_stopped_and_never_resumes_the_session(
    monkeypatch, tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)
    assert journal.running(NOW)

    # A new process cannot be the process that verified the session.
    monkeypatch.setattr(local_gold, "RUN_ID", "f" * 32)
    assert not journal.running(NOW)

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["cycle"] == "RECORDED"
    assert cycles(journal) == [
        (BAR.isoformat(), "VERIFIED", VERIFIED_REASON, "BUY", "SUPPRESSED", "STOPPED")
    ]
    assert not journal.running(NOW)
    assert alerts(journal) == []


# ----------------------------------------------------------- HTTP boundary


def test_the_clock_cannot_be_reached_from_the_http_surface(monkeypatch, tmp_path: Path):
    # G3/G4 adds one validated selector, the timeframe; it names a journal and
    # can never carry a clock, a bar or a watermark.
    assert inspect.signature(gold_api.cycle).parameters.keys() == {"request", "timeframe"}
    assert (
        inspect.signature(run_cycle).parameters["clock"].kind
        is inspect.Parameter.KEYWORD_ONLY
    )
    # Check Now still carries no clock and no cycle coupling. It accepts the
    # approval, the market-data gateway and the label naming that data's
    # provenance, so the multi-user platform — where none of them comes from
    # this process's environment — reuses this exact comparison instead of a
    # second copy of it. All are keyword-only, and none can carry a clock, a
    # bar or a watermark: the comparison still reads `datetime.now(UTC)` itself.
    check_parameters = inspect.signature(gold_api.check).parameters
    optional = ("new_candle_event", "policy_source", "gateway", "market_data_provenance",
                "broker_first")
    assert set(check_parameters) == {"journal", *optional}
    assert all(
        check_parameters[name].kind is inspect.Parameter.KEYWORD_ONLY
        for name in optional
    )
    # `market_data_provenance` is a label the caller states about its own data,
    # never a value the comparison derives anything from. A plain string cannot
    # carry a clock, a bar or a watermark; anything richer could.
    # `from __future__ import annotations` keeps annotations as strings.
    assert check_parameters["market_data_provenance"].annotation in (str, "str")
    # `broker_first` only chooses which market data is read. A bool cannot
    # carry a clock, a bar or a watermark either.
    assert check_parameters["broker_first"].annotation in (bool, "bool | None")
    # The guarantee this test exists for, stated by name rather than by the
    # shape of the allow-list above: no parameter may name time or cycle state,
    # so adding one is a failure here and not a silently widened signature.
    assert not {
        name for name in check_parameters
        if any(word in name for word in ("clock", "now", "time", "bar", "watermark"))
    }

    monkeypatch.setattr(gold_api, "_policy", lambda: None)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))

    # W2 parses the body, so a caller that sends anything but the candle it
    # means is refused outright rather than having its keys ignored.
    refused = client.post(
        "/api/local/gold/cycle",
        json={"clock": "2020-01-01T00:00:00+00:00", "now": "2020-01-01T00:00:00+00:00"},
        headers={"authorization": f"Bearer {'o' * 32}"},
    )

    assert refused.status_code == 422

    response = client.post(
        "/api/local/gold/cycle",
        headers={"authorization": f"Bearer {'o' * 32}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["cycle"] == "RECORDED"
    assert body["verification"] == "UNAVAILABLE"
    # The bar came from the engine's own clock, not from anything a caller sent.
    assert datetime.fromisoformat(body["bar_open_utc"]) > datetime(2026, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({}, 401),
        ({"authorization": "Bearer wrong"}, 401),
        ({"authorization": f"Bearer {'b' * 32}"}, 401),
    ],
)
def test_the_cycle_endpoint_keeps_the_owner_loopback_gates(
    monkeypatch, tmp_path: Path, headers: dict, status: int
):
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))

    assert client.post("/api/local/gold/cycle", headers=headers).status_code == status

    # Off by default, and never for a caller that is not on loopback.
    monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_ENABLED")
    assert client.post("/api/local/gold/cycle", headers=headers).status_code == 404
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    remote = TestClient(app, base_url="http://127.0.0.1", client=("10.0.0.9", 12345))
    assert remote.post("/api/local/gold/cycle", headers=headers).status_code == 403


def test_the_web_app_cannot_reach_the_cycle_endpoint(tmp_path: Path):
    route = (
        Path(__file__).parents[4] / "apps/web/app/api/local-gold/[action]/route.ts"
    )
    text = route.read_text()
    table = text[text.index("const ROUTES") : text.index("const MAX_BODY")]

    # The BFF forwards only the actions named in its own table, and the
    # per-candle cycle is deliberately not one of them: a cycle is run by the
    # owner-local engine, never by a browser.
    assert "cycle" not in table
    assert "/cycle" not in text


# --------------------------------------------------------- journal estate


def test_a_journal_written_before_mvp2a_opens_unchanged(tmp_path: Path):
    path = tmp_path / "legacy.db"
    legacy = sqlite3.connect(path)
    with legacy:
        legacy.executescript("""
            CREATE TABLE state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE evidence (
                id INTEGER PRIMARY KEY, nonce TEXT UNIQUE NOT NULL,
                digest TEXT UNIQUE NOT NULL, captured TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE alerts (
                event_key TEXT PRIMARY KEY, bar_key TEXT UNIQUE NOT NULL,
                policy_id TEXT NOT NULL, policy_fingerprint TEXT NOT NULL,
                created TEXT NOT NULL, expires TEXT NOT NULL,
                payload TEXT NOT NULL, broker_payload TEXT NOT NULL, delivery TEXT NOT NULL);
            INSERT INTO state VALUES ('consent', '1');
        """)
    legacy.close()

    journal = Journal(path)

    assert journal.consent()
    assert journal.last_processed_bar() is None
    assert cycles(journal) == []
    assert journal.claim_cycle(BAR, NOW)[0] == "CLAIMED"


# ------------------------------------------------- W2: bar-scoped cycle


def bound_client(monkeypatch, tmp_path: Path, journal: Journal | None = None) -> TestClient:
    """The real cycle route over loopback, on this journal and policy."""
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    monkeypatch.setattr(gold_api, "_policy", lambda: None)
    assert journal is None or journal.path.name == "gold.db"
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))


def ask(client: TestClient, bar: datetime | None = None, **kwargs):
    headers = {"authorization": f"Bearer {'o' * 32}"}
    if bar is not None:
        kwargs["json"] = {"bar_open_utc": bar.isoformat()}
    return client.post("/api/local/gold/cycle", headers=headers, **kwargs)


def test_a_named_candle_that_is_the_completed_one_cycles_exactly_as_before(
    monkeypatch, tmp_path: Path
):
    client = bound_client(monkeypatch, tmp_path)

    answer = ask(client, completed_bar(datetime.now(UTC)))

    assert answer.status_code == 200
    body = answer.json()
    assert body["cycle"] == "RECORDED"
    assert body["bar_open_utc"] == completed_bar(datetime.now(UTC)).isoformat()
    # Still the engine's own verdict: naming a candle grants nothing.
    assert body["verification"] == "UNAVAILABLE"
    assert body["delivery"] == "DISABLED"


@pytest.mark.parametrize(
    ("shift", "reason"),
    [
        (timedelta(minutes=-15), STALE_REQUEST_REASON),
        (timedelta(minutes=-900), STALE_REQUEST_REASON),
        (timedelta(minutes=15), FUTURE_REQUEST_REASON),
        (timedelta(minutes=30), FUTURE_REQUEST_REASON),
        (timedelta(minutes=5), UNALIGNED_REASON),
        (timedelta(seconds=1), UNALIGNED_REASON),
    ],
)
def test_a_candle_this_engine_is_not_completing_is_refused_before_the_claim(
    monkeypatch, tmp_path: Path, shift: timedelta, reason: str
):
    client = bound_client(monkeypatch, tmp_path)
    journal = Journal(tmp_path / "gold.db")

    answer = ask(client, completed_bar(datetime.now(UTC)) + shift)

    assert answer.status_code == 409
    assert answer.json()["detail"] == reason
    # Nothing claimed, nothing recorded, and the watermark never moved.
    assert cycles(journal) == []
    assert journal.last_processed_bar() is None
    assert claim(journal) is None


@pytest.mark.parametrize(
    "body",
    [
        {"bar_open_utc": "2026-10-29T10:45:00"},  # no timezone
        {"bar_open_utc": "2026-10-29T10:45:00+02:00"},  # not UTC
        {"bar_open_utc": "not-a-time"},
        {"bar_open_utc": None},
        {"bar_open_utc": completed_bar(datetime.now(UTC)).isoformat(), "clock": "now"},
        {"bar": completed_bar(datetime.now(UTC)).isoformat()},
        {},
    ],
)
def test_a_malformed_or_padded_cycle_request_is_refused(
    monkeypatch, tmp_path: Path, body: dict
):
    client = bound_client(monkeypatch, tmp_path)

    answer = ask(client, json=body)

    assert answer.status_code == 422
    assert cycles(Journal(tmp_path / "gold.db")) == []


def test_an_oversized_cycle_request_is_refused_unread(monkeypatch, tmp_path: Path):
    client = bound_client(monkeypatch, tmp_path)

    answer = ask(client, content=b'{"bar_open_utc":"' + b"9" * 5000 + b'"}')

    assert answer.status_code == 413
    assert cycles(Journal(tmp_path / "gold.db")) == []


def test_the_named_candle_cannot_move_the_bar_the_engine_processes(
    monkeypatch, tmp_path: Path
):
    """The request names a candle; it never supplies one."""
    client = bound_client(monkeypatch, tmp_path)
    bar = completed_bar(datetime.now(UTC))

    body = ask(client, bar).json()

    assert body["bar_open_utc"] == bar.isoformat()
    # And the only candle it will accept is the engine's own.
    assert ask(client, bar - timedelta(minutes=15)).status_code == 409


def test_a_retried_request_for_the_same_candle_is_a_duplicate_not_a_second_cycle(
    tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)
    clock = lambda: NOW  # noqa: E731 - the injected simulated clock

    first = run_cycle(journal, alert_policy, clock=clock, bar_open_utc=BAR)
    second = run_cycle(journal, alert_policy, clock=clock, bar_open_utc=BAR)

    assert first["cycle"] == "RECORDED"
    assert first["verification"] == "VERIFIED"
    assert second["cycle"] == "DUPLICATE"
    assert second["reason"] == DUPLICATE_REASON
    assert len(cycles(journal)) == 1
    # The durable watermark is still the only deduplication authority.
    assert journal.last_processed_bar() == BAR
    assert [row[1] for row in alerts(journal)] == ["DISABLED"]


def test_naming_the_wrong_candle_evaluates_nothing_at_all(monkeypatch, tmp_path: Path):
    """Refused before the claim: no evaluation, no provider, no row."""
    journal = armed(tmp_path)
    checked(journal)
    seen, evaluate = counted()
    monkeypatch.setattr(cycle_module, "offline_verdict", evaluate)

    with pytest.raises(CandleMismatch) as refused:
        run_cycle(
            journal, alert_policy, clock=lambda: NOW, bar_open_utc=BAR - timedelta(minutes=15)
        )

    assert refused.value.reason == STALE_REQUEST_REASON
    assert refused.value.completed == BAR
    assert seen == []  # the evaluation was never reached
    assert cycles(journal) == []
    assert claim(journal) is None
    assert journal.last_processed_bar() is None


def test_the_binding_is_checked_before_and_after_the_evaluation(tmp_path: Path):
    """A boundary that moves mid-cycle still fails closed, as in MVP2-A."""
    journal = armed(tmp_path)
    checked(journal)
    readings = iter([NOW, NOW + timedelta(minutes=15), NOW + timedelta(minutes=15)])

    outcome = run_cycle(
        journal, alert_policy, clock=lambda: next(readings), bar_open_utc=BAR
    )

    assert outcome["cycle"] == "RECORDED"
    assert outcome["bar_open_utc"] == BAR.isoformat()
    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["reason"] == BOUNDARY_REASON
    assert outcome["alert"] == "NONE"


def test_an_unnamed_cycle_keeps_the_original_contract(tmp_path: Path):
    """Backward compatibility: no body, no change in behaviour."""
    journal = armed(tmp_path)
    checked(journal)

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["cycle"] == "RECORDED"
    assert outcome["bar_open_utc"] == BAR.isoformat()
    assert outcome["verification"] == "VERIFIED"


def test_the_named_candle_must_also_be_the_candle_of_the_verified_evidence(
    tmp_path: Path
):
    """Three-way binding: request, engine clock and evidence must agree.

    Naming the engine's own candle is not enough. The verdict still comes from
    the evidence, so a request for the completed candle while the evidence is
    about another one records the mismatch and never verifies or reserves.
    """
    earlier = evidence(
        closed_open_server=(BAR - timedelta(minutes=15)).replace(tzinfo=None),
        running_open_server=BAR.replace(tzinfo=None),
        tick_time_server=(BAR + timedelta(minutes=1)).replace(tzinfo=None),
    )
    journal = armed(tmp_path, earlier)
    checked(journal, earlier, bar=BAR)

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW, bar_open_utc=BAR)

    assert outcome["cycle"] == "RECORDED"
    assert outcome["bar_open_utc"] == BAR.isoformat()
    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["reason"] == CANDLE_MISMATCH_REASON
    assert outcome["direction"] == "NONE"
    assert outcome["alert"] == "NONE"
    assert alerts(journal) == []


def test_two_concurrent_named_requests_evaluate_once_and_record_once(
    monkeypatch, tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)
    seen, evaluate = counted()
    monkeypatch.setattr(cycle_module, "offline_verdict", evaluate)
    start = threading.Barrier(2)
    outcomes: list = []

    def worker():
        start.wait(timeout=10)
        outcomes.append(
            run_cycle(journal, alert_policy, clock=lambda: NOW, bar_open_utc=BAR)
        )

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive()

    assert sorted(outcome["cycle"] for outcome in outcomes) == ["DUPLICATE", "RECORDED"]
    assert len(seen) == 1  # naming the candle adds no second evaluation
    assert len(cycles(journal)) == 1
    assert [row[1] for row in alerts(journal)] == ["DISABLED"]


def test_the_unnamed_path_cannot_verify_a_candle_its_evidence_is_not_about(
    tmp_path: Path
):
    """The legacy call is weaker only in what the caller can prove, not in what
    the engine will verify: every binding behind it is unchanged."""
    earlier = evidence(
        closed_open_server=(BAR - timedelta(minutes=15)).replace(tzinfo=None),
        running_open_server=BAR.replace(tzinfo=None),
        tick_time_server=(BAR + timedelta(minutes=1)).replace(tzinfo=None),
    )
    journal = armed(tmp_path, earlier)
    checked(journal, earlier, bar=BAR)

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["reason"] == CANDLE_MISMATCH_REASON
    assert alerts(journal) == []
    assert journal.last_processed_bar() == BAR  # the watermark still advanced
