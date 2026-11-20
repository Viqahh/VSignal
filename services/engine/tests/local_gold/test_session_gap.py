"""Valid broker session gaps are evidence, not tampering, and never verify."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mt5.local_gold_bridge import collect

from app.api import local_gold as gold_api
from app.api.cross_asset_analysis_service import CrossAssetAnalysisService
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.local_gold import (
    GAP_REASON,
    ApprovedPolicy,
    BrokerEvidence,
    Journal,
    broker_freshness,
    compare,
    scheduled_gap,
)
from app.main import app
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

# 2026-09-25 is a Friday and 2026-09-28 the following Monday, in raw broker time.
FRIDAY_LAST_CLOSED = datetime(2026, 9, 25, 23, 45)  # noqa: DTZ001 - raw broker time
MONDAY_RUNNING = datetime(2026, 9, 28)  # noqa: DTZ001 - raw broker time
NOW = datetime(2026, 9, 28, 0, 0, 45, tzinfo=UTC)
FILE_MTIME = NOW - timedelta(seconds=3)
WEEKDAYS_ONLY = {
    day: [(0, 86400)]
    for day in ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY")
}


REFERENCE_OPEN = datetime(2026, 9, 27, 23, 45, tzinfo=UTC)


class Gateway:
    """Synthetic closed reference candles ending at the latest completed M15 open."""

    def fetch(self, *_args, **_kwargs):
        start = REFERENCE_OPEN - timedelta(minutes=15 * 59)
        return tuple(
            CrossAssetCandle(
                provider=CrossAssetProviderId.TWELVE_DATA,
                instrument="XAUUSD",
                asset_class="METAL",
                timeframe="M15",
                open_time=start + timedelta(minutes=15 * index),
                open=Decimal("2500") + index,
                high=Decimal("2503") + index,
                low=Decimal("2499") + index,
                close=Decimal("2502") + index,
                volume=None,
                is_closed=True,
            )
            for index in range(60)
        )


def build():
    result = CrossAssetAnalysisService(Gateway(), clock=lambda: NOW).build(
        instrument="XAUUSD",
        timeframe="M15",
        style=TradingStyle.DAY_TRADE,
        strategy=StrategyFamily.TREND_FOLLOWING,
    )
    return result.analysis, result.observations[-1]


def policy(**updates) -> ApprovedPolicy:
    values = dict(
        approval_id="synthetic-approval",
        chart_price_basis="BID",
        source_rights_id="synthetic-rights",
        utc_dst_proof_id="synthetic-time-proof",
        broker_utc_offset_seconds=0,
        valid_from_utc=NOW - timedelta(days=7),
        valid_until_utc=NOW + timedelta(days=1),
        host_clock_proof_id="synthetic-host-clock-proof",
        max_host_observation_seconds=10,
        max_host_clock_drift_seconds="1",
        max_bridge_lag_seconds=10,
        max_quote_age_seconds=30,
        max_bar_age_seconds=60,
        max_reference_age_seconds=60,
        max_price_delta="0",
        alert_expiry_seconds=60,
        cooldown_seconds=0,
        max_monitor_gap_seconds=1200,
    )
    values.update(updates)
    values.setdefault("reference_price_basis", values["chart_price_basis"])
    values.setdefault("reference_basis_proof_id", "synthetic-reference-basis-proof")
    return ApprovedPolicy(**values)


def gap_evidence(**updates) -> BrokerEvidence:
    row = dict(
        nonce="0123456789abcdef0123456789abcdef",
        chart_price_basis="BID",
        tick_time_msc_raw=1790000000000,
        snapshot_sha256="a" * 64,
        bridge_read_before_utc=NOW - timedelta(seconds=2),
        bridge_read_after_utc=NOW - timedelta(seconds=1),
        file_modified_utc=NOW - timedelta(seconds=2),
        terminal_capture_utc=NOW - timedelta(seconds=1),
        tick_time_server=MONDAY_RUNNING + timedelta(seconds=30),
        closed_open_server=FRIDAY_LAST_CLOSED,
        running_open_server=MONDAY_RUNNING,
        sessions=WEEKDAYS_ONLY,
        bid="2560",
        ask="2561",
        open="2559",
        high="2562",
        low="2558",
        close="2561",
    )
    row.update(updates)
    return BrokerEvidence(**row)


def test_only_the_brokers_own_schedule_can_explain_missing_candles():
    assert scheduled_gap(FRIDAY_LAST_CLOSED, MONDAY_RUNNING, WEEKDAYS_ONLY)
    # No schedule, and a schedule that was open across the gap, both fail closed.
    assert not scheduled_gap(FRIDAY_LAST_CLOSED, MONDAY_RUNNING, None)
    assert not scheduled_gap(FRIDAY_LAST_CLOSED, MONDAY_RUNNING, {})
    assert not scheduled_gap(
        FRIDAY_LAST_CLOSED, MONDAY_RUNNING, {**WEEKDAYS_ONLY, "SATURDAY": [(0, 86400)]}
    )
    assert not scheduled_gap(
        FRIDAY_LAST_CLOSED, MONDAY_RUNNING, {**WEEKDAYS_ONLY, "SUNDAY": [(82800, 86400)]}
    )
    # A Sunday range running past midnight keeps Monday's first hour open.
    assert not scheduled_gap(
        datetime(2026, 9, 27, 23, 45),  # noqa: DTZ001 - raw broker time
        datetime(2026, 9, 28, 1),  # noqa: DTZ001 - raw broker time
        {"SUNDAY": [(79200, 90000)]},
    )
    assert scheduled_gap(
        datetime(2026, 9, 27, 23, 45),  # noqa: DTZ001 - raw broker time
        datetime(2026, 9, 28, 1),  # noqa: DTZ001 - raw broker time
        {"SUNDAY": [(79200, 85500)]},
    )
    # An unbounded gap is never explained, however closed the schedule looks.
    assert not scheduled_gap(
        FRIDAY_LAST_CLOSED, FRIDAY_LAST_CLOSED + timedelta(days=5), WEEKDAYS_ONLY
    )


def test_a_session_overlapping_part_of_a_missing_candle_leaves_it_unexplained():
    """Each missing candle must be shut whole: its start alone proves nothing."""
    closed = datetime(2026, 9, 23, 9, 45)  # noqa: DTZ001 - raw broker time
    running = datetime(2026, 9, 23, 10, 15)  # noqa: DTZ001 - raw broker time

    def gap(*ranges: tuple[int, int]) -> bool:
        return scheduled_gap(closed, running, {"WEDNESDAY": list(ranges)})

    # The missing candle is 10:00-10:15; trading from 10:01 to 10:05 is inside it.
    assert not gap((36060, 36300))
    # A single open second anywhere in the candle is enough to refuse the gap.
    assert not gap((36000, 36001))  # at the candle's open
    assert not gap((36899, 36900))  # at the candle's last second
    assert not gap((35940, 36060))  # straddling the candle's open
    assert not gap((36840, 36960))  # straddling the candle's close
    # Exclusive end and inclusive start: sessions that only touch the boundaries.
    assert gap((0, 36000))  # ends exactly as the candle opens
    assert gap((36900, 40500))  # starts exactly as the candle closes


def test_overnight_session_boundaries_are_judged_whole():
    sunday_close = datetime(2026, 9, 27, 23, 45)  # noqa: DTZ001 - raw broker time
    monday_running = datetime(2026, 9, 28, 1)  # noqa: DTZ001 - raw broker time
    # A Sunday range ending at midnight leaves Monday's missing candles shut.
    assert scheduled_gap(sunday_close, monday_running, {"SUNDAY": [(79200, 86400)]})
    # One second past midnight reopens the first Monday candle.
    assert not scheduled_gap(sunday_close, monday_running, {"SUNDAY": [(79200, 86401)]})
    # A two-second overnight session inside the last missing Monday candle.
    assert not scheduled_gap(sunday_close, monday_running, {"SUNDAY": [(89990, 89992)]})
    # The same range before the gap begins does not explain or refuse anything.
    assert scheduled_gap(sunday_close, monday_running, {"SUNDAY": [(79200, 85500)]})


def test_scheduled_gap_evidence_is_accepted_and_reported_but_never_verified(tmp_path: Path):
    analysis, reference = build()
    broker = gap_evidence()
    assert broker.session_gap
    assert broker_freshness(broker, policy(), NOW) == GAP_REASON
    state, reason, details = compare(broker, analysis, reference, policy(), NOW)
    assert (state, reason) == ("UNAVAILABLE", GAP_REASON)
    assert details["broker"]["session_gap"] is True
    assert details["broker"]["closed_open_server"] == FRIDAY_LAST_CLOSED.isoformat()
    assert details["broker"]["running_open_server"] == MONDAY_RUNNING.isoformat()
    # No price difference is published, because the same interval was never matched.
    assert "signed_price_differences" not in details
    # A gap is ordinary evidence in the journal; only verification is withheld.
    journal = Journal(tmp_path / "gap.db")
    assert journal.ingest(broker)
    assert journal.latest() == broker
    assert not journal.source_invalid()
    adjacent = broker.model_copy(
        update={"closed_open_server": MONDAY_RUNNING - timedelta(minutes=15), "sessions": None}
    )
    assert not adjacent.session_gap
    assert broker_freshness(adjacent, policy(), NOW) != GAP_REASON


def test_unscheduled_missing_candles_and_malformed_schedules_are_refused():
    for change in (
        dict(sessions=None),
        dict(sessions={}),
        dict(sessions={**WEEKDAYS_ONLY, "SATURDAY": [(0, 86400)]}),
        dict(sessions={**WEEKDAYS_ONLY, "SATURDAY": [(36060, 36300)]}),
        dict(sessions={"FUNDAY": [(0, 86400)]}),
        dict(sessions={"MONDAY": []}),
        dict(sessions={"MONDAY": [(86400, 0)]}),
        dict(sessions={"MONDAY": [(0, 172801)]}),
        dict(sessions={"MONDAY": [(0, 900)] * 33}),
        dict(running_open_server=MONDAY_RUNNING + timedelta(seconds=30)),
        dict(closed_open_server=MONDAY_RUNNING + timedelta(minutes=15)),
    ):
        with pytest.raises(ValueError):
            gap_evidence(**change)


def snapshot(*, closed: str, running: str, sessions: dict[str, str]) -> str:
    fields = {
        "account_mode": "DEMO",
        "server": "Monex-Demo",
        "symbol": "XAUUSD.m",
        "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
        "quote_freshness": "UNVERIFIED",
        "session_time_basis": "raw broker session seconds; UTC offset UNVERIFIED",
        "tick_time_server": "2026.09.28 00:00:30",
        "tick_time_msc_raw": "1790000000000",
        "bid": "2500.20",
        "ask": "2500.40",
        "digits": "2",
        "point": "0.01",
        "tick_size": "0.01",
        "tick_value": "1",
        "contract_size": "100",
        "volume_min": "0.01",
        "volume_step": "0.01",
        "spread_mode": "FLOATING",
        "spread_points": "20",
        "stops_level_points": "0",
        "freeze_level_points": "0",
        "chart_price_basis": "BID",
        "profit_currency": "USD",
        **sessions,
        "M15.closed_open_server": closed,
        "M15.running_open_server": running,
        "M15.open": "2501.00",
        "M15.high": "2502.00",
        "M15.low": "2499.00",
        "M15.close": "2500.00",
        "H1.closed_open_server": "2026.09.25 23:00:00",
        "H1.running_open_server": "2026.09.28 00:00:00",
        "H1.open": "2495.00",
        "H1.high": "2505.00",
        "H1.low": "2490.00",
        "H1.close": "2501.00",
    }
    return "VSignal MT5-2A local broker snapshot\n" + "\n".join(
        f"{key}={value}" for key, value in fields.items()
    )


WEEKDAY_LINES = {
    f"session.{day}.0": "0,86400"
    for day in ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY")
}


def test_bridge_relays_a_session_gap_capture_and_leaves_the_verdict_to_the_backend(
    tmp_path: Path,
):
    path = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1790000000000.txt"
    path.write_text(
        snapshot(
            closed="2026.09.25 23:45:00",
            running="2026.09.28 00:00:00",
            sessions=WEEKDAY_LINES,
        )
    )
    os.utime(path, (FILE_MTIME.timestamp(), FILE_MTIME.timestamp()))
    relayed = collect(path, before=NOW - timedelta(seconds=2), after=NOW - timedelta(seconds=1))
    assert relayed["closed_open_server"] == "2026-09-25T23:45:00"
    assert relayed["running_open_server"] == "2026-09-28T00:00:00"
    assert relayed["sessions"]["FRIDAY"] == [[0, 86400]]
    assert "SATURDAY" not in relayed["sessions"]
    assert relayed["terminal_capture_utc"] is None
    witnessed = BrokerEvidence.model_validate(relayed)
    assert witnessed.session_gap
    # The same shape with the market scheduled open is refused by the backend.
    open_saturday = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1790000000001.txt"
    open_saturday.write_text(
        snapshot(
            closed="2026.09.25 23:45:00",
            running="2026.09.28 00:00:00",
            sessions={**WEEKDAY_LINES, "session.SATURDAY.0": "0,86400"},
        ).replace("tick_time_msc_raw=1790000000000", "tick_time_msc_raw=1790000000001")
    )
    os.utime(open_saturday, (FILE_MTIME.timestamp(), FILE_MTIME.timestamp()))
    with pytest.raises(ValueError):
        BrokerEvidence.model_validate(
            collect(open_saturday, before=NOW - timedelta(seconds=2), after=NOW)
        )


def test_gap_evidence_stops_the_session_without_invalidating_the_broker_source(
    monkeypatch, tmp_path: Path
):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    class NoProvider:
        def __init__(self):
            raise AssertionError("a session gap must not spend provider budget")

    witnessed = gap_evidence(
        terminal_capture_utc=None,
        host_observed_before_utc=NOW - timedelta(seconds=2),
        host_observed_after_utc=NOW - timedelta(seconds=1),
        host_monotonic_elapsed_ns=1_000_000_000,
    )
    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", NoProvider)
    monkeypatch.setattr(gold_api, "_policy", policy)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    journal = Journal(tmp_path / "gold.db")
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    owner = {"Authorization": "Bearer " + "o" * 32}
    bridge = {"Authorization": "Bearer " + "b" * 32}
    posted = client.post(
        "/api/local/gold/evidence", headers=bridge, json=witnessed.model_dump(mode="json")
    )
    assert posted.status_code == 200
    body = posted.json()
    assert (body["verification"], body["reason"]) == ("UNAVAILABLE", GAP_REASON)
    assert body["broker"]["session_gap"] is True
    assert body["broker"]["running_open_server"] == MONDAY_RUNNING.isoformat()
    assert body["alert"] == "NONE"
    assert body["delivery"] == "DISABLED"
    # The capture was honest, so the source stays valid; only the session stops.
    assert not journal.source_invalid()
    assert not journal.running(NOW)
    assert journal.latest() == witnessed
    assert client.post("/api/local/gold/start", headers=owner).status_code == 409
    assert not journal.export_one(tmp_path / "blocked.txt", policy(), NOW)
