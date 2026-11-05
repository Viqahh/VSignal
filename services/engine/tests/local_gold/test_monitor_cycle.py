"""MVP2-A: one cycle per completed M15 candle, and every way a cycle must refuse.

Synthetic and offline. The clock is injected, so no assertion here depends on
wall-clock timing. Nothing sends, exports, pairs a handset or touches MT5, and
no cycle may start a session or widen decision authority.
"""

from __future__ import annotations

import inspect
import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import local_gold
from app.api import local_gold as gold_api
from app.api.cross_asset_analysis_service import CrossAssetAnalysisService
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.local_gold import (
    CYCLE_HISTORY_LIMIT,
    GAP_REASON,
    Journal,
    completed_bar,
)
from app.local_gold_cycle import run_cycle
from app.main import app
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle
from tests.local_gold.test_local_gold import (
    NOW,
    OPEN,
    Gateway,
    alert_policy,
    build,
    evidence,
)

BAR = completed_bar(NOW)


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
    def __init__(self):
        raise AssertionError("a fail-closed cycle must not reach a provider")


def armed(tmp_path: Path, broker=None, *, name: str = "gold.db") -> Journal:
    """A journal in the one state where an alert is legitimate."""
    journal = Journal(tmp_path / name)
    assert journal.ingest(broker or evidence())
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)  # synthetic attestation only
    return journal


def cycles(journal: Journal) -> list[tuple]:
    with journal.open() as db:
        return db.execute(
            "SELECT bar_open,verification,reason,direction,alert,session "
            "FROM cycles ORDER BY id"
        ).fetchall()


def alerts(journal: Journal) -> list[tuple]:
    with journal.open() as db:
        return db.execute("SELECT bar_key,delivery FROM alerts").fetchall()


@pytest.fixture
def wire(monkeypatch):
    """Point the module at a synthetic policy and gateway, counting the gateway."""

    def apply(policy=alert_policy, gateway=Gateway) -> list:
        built: list = []

        def counted():
            built.append(True)
            return gateway()

        monkeypatch.setattr(gold_api, "_policy", policy)
        monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", counted)
        return built

    return apply


def test_one_cycle_per_bar_and_a_second_capture_is_refused(tmp_path: Path, wire):
    built = wire()
    journal = armed(tmp_path)
    clock = lambda: NOW  # noqa: E731 - the injected simulated clock

    first = run_cycle(journal, gold_api.check, clock=clock)

    assert first["cycle"] == "RECORDED"
    assert first["bar_open_utc"] == BAR.isoformat()
    assert first["view"]["verification"] == "VERIFIED"
    assert first["view"]["alert"] == "RESERVED_DISABLED"
    assert cycles(journal) == [
        (
            BAR.isoformat(),
            "VERIFIED",
            "Approved M15 broker comparison passed",
            "BUY",
            "RESERVED_DISABLED",
            "LIVE",
        )
    ]
    assert journal.last_processed_bar() == BAR
    assert len(alerts(journal)) == 1
    assert len(built) == 1

    # A second capture for a recorded bar is refused outright, not merged: no
    # audit row, no second alert and no further provider call.
    second = run_cycle(journal, gold_api.check, clock=clock)

    assert second["cycle"] == "DUPLICATE"
    assert second["view"] is None
    assert len(cycles(journal)) == 1
    assert len(alerts(journal)) == 1
    assert len(built) == 1


def test_the_next_bar_is_a_new_cycle_driven_only_by_the_clock(tmp_path: Path, wire):
    wire()
    journal = armed(tmp_path)
    assert run_cycle(journal, gold_api.check, clock=lambda: NOW)["cycle"] == "RECORDED"

    later = NOW + timedelta(minutes=15)
    second = run_cycle(journal, gold_api.check, clock=lambda: later)

    assert second["cycle"] == "RECORDED"
    assert second["bar_open_utc"] == completed_bar(later).isoformat()
    assert journal.last_processed_bar() == completed_bar(later)
    assert len(cycles(journal)) == 2
    # The simulated clock moved the bar; the evidence never changed, so this
    # second cycle can only fail closed.
    assert second["view"]["verification"] != "VERIFIED"

    # A clock replayed backwards is a duplicate, not a fresh bar.
    replay = run_cycle(journal, gold_api.check, clock=lambda: NOW)
    assert replay["cycle"] == "DUPLICATE"
    assert len(cycles(journal)) == 2
    assert journal.last_processed_bar() == completed_bar(later)


def test_invalid_evidence_ends_the_cycle_unavailable_and_calls_nothing(
    tmp_path: Path, wire
):
    built = wire(gateway=Forbidden)
    journal = armed(tmp_path)
    journal.invalidate_source()  # what the bridge reports for a bad snapshot

    outcome = run_cycle(journal, gold_api.check, clock=lambda: NOW)

    assert outcome["cycle"] == "RECORDED"
    assert cycles(journal) == [
        (
            BAR.isoformat(),
            "UNAVAILABLE",
            "Broker source invalid or unavailable",
            "NONE",
            "NONE",
            "STOPPED",
        )
    ]
    assert built == []
    assert alerts(journal) == [] or [row[1] for row in alerts(journal)] == ["CANCELLED"]


def test_the_clock_cannot_be_reached_from_the_http_surface(monkeypatch, tmp_path: Path):
    assert inspect.signature(gold_api.cycle).parameters.keys() == {"request"}
    for function in (run_cycle, gold_api.check):
        parameter = inspect.signature(function).parameters["clock"]
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY

    monkeypatch.setattr(gold_api, "_policy", lambda: None)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", Forbidden)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)

    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    response = client.post(
        "/api/local/gold/cycle",
        json={"clock": "2020-01-01T00:00:00+00:00", "now": "2020-01-01T00:00:00+00:00"},
        headers={"authorization": f"Bearer {'o' * 32}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["cycle"] == "RECORDED"
    # The bar came from the engine's own clock, not from anything a caller sent.
    assert datetime.fromisoformat(body["bar_open_utc"]) > datetime(2026, 1, 1, tzinfo=UTC)


def test_without_an_approved_policy_every_cycle_is_unavailable_and_calls_nothing(
    tmp_path: Path, wire
):
    built = wire(policy=lambda: None, gateway=Forbidden)
    journal = armed(tmp_path)

    outcome = run_cycle(journal, gold_api.check, clock=lambda: NOW)

    assert outcome["cycle"] == "RECORDED"
    assert cycles(journal) == [
        (
            BAR.isoformat(),
            "UNAVAILABLE",
            "UTC/DST and comparison unverified",
            "NONE",
            "NONE",
            "STOPPED",
        )
    ]
    assert built == []
    assert alerts(journal) == []
    assert not journal.running(NOW)


def test_a_scheduled_session_gap_is_recorded_and_can_never_alert(tmp_path: Path, wire):
    built = wire(gateway=Forbidden)
    # One missing candle at 11:30, which the broker's own schedule shuts whole.
    gapped = evidence(
        closed_open_server=(OPEN - timedelta(minutes=30)).replace(tzinfo=None),
        running_open_server=OPEN.replace(tzinfo=None),
        tick_time_server=(OPEN + timedelta(minutes=5)).replace(tzinfo=None),
        sessions={"WEDNESDAY": [(0, 41400), (42300, 86400)]},
    )
    assert gapped.session_gap
    journal = armed(tmp_path, gapped)

    outcome = run_cycle(journal, gold_api.check, clock=lambda: NOW)

    assert outcome["cycle"] == "RECORDED"
    assert cycles(journal) == [
        (BAR.isoformat(), "UNAVAILABLE", GAP_REASON, "NONE", "NONE", "STOPPED")
    ]
    assert built == []
    assert alerts(journal) == []


def test_a_capture_from_before_the_session_can_never_reserve(tmp_path: Path, wire):
    wire()
    journal = Journal(tmp_path / "gold.db")
    assert journal.ingest(evidence())
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    # The session begins after the capture, so the capture is not evidence of
    # anything this session observed.
    journal.set_running(True, NOW + timedelta(seconds=1), 1200)

    outcome = run_cycle(journal, gold_api.check, clock=lambda: NOW + timedelta(seconds=1))

    assert outcome["cycle"] == "RECORDED"
    assert outcome["view"]["verification"] == "VERIFIED"
    assert alerts(journal) == []
    assert cycles(journal)[0][4] != "RESERVED_DISABLED"


def test_a_restarted_backend_cycles_stopped_and_never_resumes_the_session(
    monkeypatch, tmp_path: Path, wire
):
    wire()
    journal = armed(tmp_path)
    assert journal.running(NOW)

    # A new process cannot be the process that verified the session.
    monkeypatch.setattr(local_gold, "RUN_ID", "f" * 32)
    assert not journal.running(NOW)

    outcome = run_cycle(journal, gold_api.check, clock=lambda: NOW)

    assert cycles(journal) == [
        (
            BAR.isoformat(),
            "VERIFIED",
            "Approved M15 broker comparison passed",
            "BUY",
            "SUPPRESSED",
            "STOPPED",
        )
    ]
    assert outcome["view"]["running"] is False
    assert not journal.running(NOW)
    assert alerts(journal) == []


def test_the_direction_is_the_analysis_service_verdict_and_no_trade_stays_silent(
    tmp_path: Path, wire
):
    wire(gateway=FlatGateway)
    flat = CrossAssetAnalysisService(FlatGateway(), clock=lambda: NOW).build(
        instrument="XAUUSD",
        timeframe="M15",
        style=TradingStyle.DAY_TRADE,
        strategy=StrategyFamily.TREND_FOLLOWING,
    )
    assert flat.analysis.direction.value == "NO_TRADE"
    journal = armed(
        tmp_path,
        evidence(bid="2500", ask="2501", open="2500", high="2501", low="2499", close="2500"),
    )

    outcome = run_cycle(journal, gold_api.check, clock=lambda: NOW)

    assert outcome["view"]["verification"] == "VERIFIED"
    assert cycles(journal) == [
        (
            BAR.isoformat(),
            "VERIFIED",
            "Approved M15 broker comparison passed",
            "NO_TRADE",
            "SUPPRESSED",
            "LIVE",
        )
    ]
    assert alerts(journal) == []
    # And the trending fixture's direction is equally the service's own.
    assert build()[0].direction.value == "BUY"


def test_a_reserved_alert_stays_disabled_and_nothing_leaves_the_journal(
    tmp_path: Path, wire
):
    wire()
    journal = armed(tmp_path)

    outcome = run_cycle(journal, gold_api.check, clock=lambda: NOW)

    assert outcome["view"]["delivery"] == "DISABLED"
    assert [row[1] for row in alerts(journal)] == ["DISABLED"]
    assert sorted(path.name for path in tmp_path.iterdir()) == ["gold.db"]


def test_the_audit_history_is_capped_without_touching_the_watermark(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    first = BAR
    for index in range(CYCLE_HISTORY_LIMIT + 5):
        assert journal.record_cycle(
            first + timedelta(minutes=15 * index),
            NOW,
            verification="UNAVAILABLE",
            reason="No broker evidence",
            direction="NONE",
            alert="NONE",
            session="STOPPED",
        )
    recorded = cycles(journal)
    last = first + timedelta(minutes=15 * (CYCLE_HISTORY_LIMIT + 4))

    assert len(recorded) == CYCLE_HISTORY_LIMIT
    assert recorded[0][0] == (first + timedelta(minutes=15 * 5)).isoformat()
    assert recorded[-1][0] == last.isoformat()
    assert journal.last_processed_bar() == last


def test_pruning_and_a_restart_never_let_a_pruned_bar_be_reprocessed(
    tmp_path: Path, wire
):
    built = wire(gateway=Forbidden)
    journal = armed(tmp_path)
    for index in range(CYCLE_HISTORY_LIMIT + 1):
        assert journal.record_cycle(
            BAR + timedelta(minutes=15 * index),
            NOW,
            verification="UNAVAILABLE",
            reason="No broker evidence",
            direction="NONE",
            alert="NONE",
            session="STOPPED",
        )
    watermark = journal.last_processed_bar()
    assert len(cycles(journal)) == CYCLE_HISTORY_LIMIT
    # The first bar's audit row is gone, and so is any evidence or alert row
    # that could have stood in for it.
    assert BAR.isoformat() not in [row[0] for row in cycles(journal)]
    with journal.open() as db:
        db.execute("DELETE FROM evidence")
        db.execute("DELETE FROM alerts")

    assert not journal.record_cycle(
        BAR, NOW, verification="VERIFIED", reason="r", direction="BUY",
        alert="RESERVED_DISABLED", session="LIVE",
    )
    # A new process reading the same file refuses it too, and the cycle refuses
    # before it can reach a provider or reserve an alert.
    restarted = Journal(tmp_path / "gold.db")
    assert restarted.last_processed_bar() == watermark
    assert run_cycle(restarted, gold_api.check, clock=lambda: NOW)["cycle"] == "DUPLICATE"
    assert len(cycles(restarted)) == CYCLE_HISTORY_LIMIT
    assert alerts(restarted) == []
    assert built == []


def test_an_unreadable_watermark_refuses_the_bar(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    with journal.open() as db:
        db.execute("INSERT OR REPLACE INTO state VALUES ('last_processed_bar', 'rubbish')")

    assert not journal.record_cycle(
        BAR, NOW, verification="VERIFIED", reason="r", direction="BUY",
        alert="RESERVED_DISABLED", session="LIVE",
    )
    assert cycles(journal) == []
    assert journal.last_processed_bar() is None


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
    assert journal.record_cycle(
        BAR, NOW, verification="UNAVAILABLE", reason="No broker evidence",
        direction="NONE", alert="NONE", session="STOPPED",
    )
