"""The whole owner-local journey, accelerated and offline, for M15 and H1.

bootstrap history -> continuity preflight -> Start -> automatic capture ->
several candles decided and cycled -> the status view the page reads ->
Stop -> revocation. One engine, one scheduler, one journal per timeframe, and
the real routes throughout: `/challenge`, `/evidence`, `/cycle` and the status
view, reached through the scheduler's own HTTP client.

The clock is scripted so several candles pass in milliseconds. What stands in
for the reviewed EA is the capture payload itself: the challenge is the one the
engine issued, and the candle it carries is the one that has just closed. The
bridge loop that finds that file on disk is covered on its own in
`test_automatic_monitoring_loop`; what this test covers is everything after it,
end to end, across candle transitions.

Offline: in-process ASGI app, no terminal, no provider, no order, no
notification. Execution stays off and nothing here can reach it.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mt5.local_gold_bridge import Bounds
from mt5.local_gold_history import verify
from mt5.local_gold_scheduler import (
    AWAITING_CAPTURE,
    BLOCKED,
    DEGRADED,
    MODE_MT5_BROKER,
    RUNNING,
    SESSION_NOT_RUNNING,
    CycleClient,
    Limits,
    Scheduler,
    State,
)

from app import local_gold_cycle as cycle_module
from app.api import local_gold as gold_api
from app.local_gold import ApprovedPolicy, Journal, completed_bar, period
from app.local_gold_auto import candidate
from app.local_gold_broker_data import MINIMUM_BROKER_CANDLES
from app.main import app
from tests.local_gold.test_broker_only import bar_price
from tests.local_gold.test_broker_only_scheduler import BASE, loopback
from tests.local_gold.test_local_gold import NOW, alert_policy

OWNER_TOKEN = "o" * 32
OWNER = {"Authorization": f"Bearer {OWNER_TOKEN}"}
BRIDGE = {"Authorization": "Bearer " + "b" * 32}
BOUNDS = Bounds(
    max_consecutive_mismatches=3, max_missed_bars=4, max_provider_calls_per_day=1
)
#: The clock every part of this test reads. One dict, so advancing it moves the
#: engine, the scheduler and the capture together, the way real time does.
CLOCK = {"now": NOW}


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return CLOCK["now"]


def approved(timeframe: str) -> ApprovedPolicy:
    """The broker-only approval, with the separately approved host clock."""
    return alert_policy(
        timeframe=timeframe,
        host_clock_proof_id="SYNTHETIC-ONLY",
        max_host_observation_seconds=120,
        max_host_clock_drift_seconds=Decimal("2"),
        max_bar_age_seconds=600,
        max_quote_age_seconds=300,
        max_monitor_gap_seconds=int(period(timeframe).total_seconds()) * 4,
    )


def seed(journal: Journal, timeframe: str, last_bar: datetime) -> None:
    """Bootstrap history: the candles the owner's attested export carries."""
    from app.local_gold import BrokerEvidence

    step = period(timeframe)
    for index in range(MINIMUM_BROKER_CANDLES):
        bar = last_bar - step * (MINIMUM_BROKER_CANDLES - 1 - index)
        at = bar + step
        tick = int(at.timestamp() * 1000)
        price = bar_price(bar)
        assert journal.ingest(BrokerEvidence(
            timeframe=timeframe,
            nonce=f"{tick:032x}"[-32:],
            chart_price_basis="BID",
            tick_time_msc_raw=tick,
            snapshot_sha256=f"{tick:064x}",
            bridge_read_before_utc=at - timedelta(seconds=2),
            bridge_read_after_utc=at,
            file_modified_utc=at - timedelta(seconds=2),
            terminal_capture_utc=at,
            tick_time_server=at.replace(tzinfo=None),
            closed_open_server=bar.replace(tzinfo=None),
            running_open_server=at.replace(tzinfo=None),
            bid=price, ask=price + 1,
            open=price, high=price + 3, low=price - 1, close=price + 2,
        ))


def capture(client: TestClient, timeframe: str, bar: datetime) -> dict:
    """One automatic capture: this engine's challenge, this candle, witnessed."""
    query = "" if timeframe == "M15" else f"?timeframe={timeframe}"
    nonce = client.post(f"/api/local/gold/challenge{query}", headers=BRIDGE).json()
    now = CLOCK["now"]
    price = bar_price(bar)
    tick = int(now.timestamp() * 1000)
    payload = {
        "timeframe": timeframe,
        "nonce": f"{tick:032x}"[-32:],
        "chart_price_basis": "BID",
        "capture_challenge": nonce["challenge"],
        "tick_time_msc_raw": tick,
        "snapshot_sha256": f"{tick:064x}",
        "bridge_read_before_utc": (now - timedelta(seconds=2)).isoformat(),
        "bridge_read_after_utc": now.isoformat(),
        "file_modified_utc": (now - timedelta(seconds=2)).isoformat(),
        # Host-observed, exactly as the loop witnesses it: no terminal capture
        # time is claimed, and the approved host-clock proof is what makes the
        # observation admissible.
        "host_observed_before_utc": (now - timedelta(seconds=3)).isoformat(),
        "host_observed_after_utc": now.isoformat(),
        "host_monotonic_elapsed_ns": 3_000_000_000,
        "tick_time_server": now.replace(tzinfo=None).isoformat(),
        "closed_open_server": bar.replace(tzinfo=None).isoformat(),
        "running_open_server": (bar + period(timeframe)).replace(tzinfo=None).isoformat(),
        "bid": str(price), "ask": str(price + 1),
        "open": str(price), "high": str(price + 3),
        "low": str(price - 1), "close": str(price + 2),
    }
    answer = client.post(f"/api/local/gold/evidence{query}", headers=BRIDGE, json=payload)
    assert answer.status_code == 200, answer.text
    return answer.json()


@pytest.fixture
def journey(monkeypatch, tmp_path: Path, request):
    timeframe = request.param
    CLOCK["now"] = NOW
    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(cycle_module, "datetime", Clock)
    monkeypatch.setattr(gold_api, "_policy", lambda: approved("M15"))

    class NoProvider:
        def __init__(self):
            raise AssertionError("broker-only monitoring must not reach a provider")

    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", NoProvider)
    monkeypatch.setenv(gold_api.MARKET_DATA_ENV, gold_api.BROKER_FIRST)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "m15.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_H1_DB", str(tmp_path / "h1.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", OWNER_TOKEN)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    h1_policy = tmp_path / "h1-approved.json"
    h1_policy.write_text(approved("H1").model_dump_json())
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY", str(h1_policy))

    database = tmp_path / ("m15.db" if timeframe == "M15" else "h1.db")
    journal = Journal(database, timeframe)
    step = period(timeframe)
    # History stops at the candle before the first one captured live, which is
    # what an attested export taken at the window's start looks like.
    seed(journal, timeframe, NOW - step * 2)
    # One approved policy file serves both readers: the engine enforces it in
    # full, and the scheduler and the preflight read the window and the
    # broker-only approvals out of the same document.
    policy_file = tmp_path / f"policy-{timeframe}.json"
    policy_file.write_text(approved(timeframe).model_dump_json())
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    engine = CycleClient(BASE, owner_token=OWNER_TOKEN, opener=loopback(client))
    scheduler = Scheduler(
        State(tmp_path / f"scheduler-{timeframe}.json", (timeframe,)),
        (timeframe,),
        cycle=engine,
        confirm_backend=engine.confirm_broker_only,
        policies={timeframe: policy_file},
        mode=MODE_MT5_BROKER,
        bounds=BOUNDS,
        limits=Limits(grace_seconds=0),
        clock=lambda: CLOCK["now"],
        monotonic=lambda: CLOCK["now"].timestamp(),
        sleep=lambda _seconds: None,
    )
    yield timeframe, step, journal, database, policy_file, client, scheduler
    CLOCK["now"] = NOW


def view(client: TestClient, timeframe: str) -> dict:
    query = "" if timeframe == "M15" else f"?timeframe={timeframe}"
    answer = client.get(f"/api/local/gold{query}", headers=OWNER)
    assert answer.status_code == 200, answer.text
    return answer.json()


@pytest.mark.parametrize("journey", ["M15", "H1"], indirect=True)
def test_the_complete_owner_journey(journey):
    timeframe, step, journal, database, policy_file, client, scheduler = journey

    # 1. Bootstrap, then the preflight that decides whether monitoring may start.
    code, report = verify(database, policy_file, timeframe, CLOCK["now"])
    assert (code, report["ready"]) == (0, True), report
    assert report["unbroken_run"] >= MINIMUM_BROKER_CANDLES
    assert report["missing_bars_server"] == []

    # 2. The first candle closes and is captured automatically.
    CLOCK["now"] = NOW + timedelta(seconds=30)
    first = completed_bar(CLOCK["now"], timeframe)
    capture(client, timeframe, first)

    # 3. Check Now, then Start -- the page's own order, and the reason its
    # Start button stays disabled until a verified comparison exists.
    query = "" if timeframe == "M15" else f"?timeframe={timeframe}"
    checked = client.post(f"/api/local/gold/check{query}", headers=OWNER)
    assert checked.status_code == 200, checked.text
    assert checked.json()["verification"] == "BROKER_VERIFIED", checked.json()["reason"]
    assert checked.json()["trade_eligible"] is False
    started = client.post(f"/api/local/gold/start{query}", headers=OWNER)
    assert started.status_code == 200, started.text
    assert started.json()["running"] is True
    assert started.json()["verification"] == "BROKER_VERIFIED"

    # 4. Several candles, each captured and then cycled once, automatically.
    cycled: list[str] = []
    for index in range(3):
        bar = first + step * index
        if index:
            # The candle closes. Before its capture arrives the scheduler waits
            # rather than cycling a candle it has no evidence for.
            CLOCK["now"] = bar + step + timedelta(seconds=5)
            waiting = scheduler.tick()[timeframe]
            assert waiting["reason"] == AWAITING_CAPTURE, waiting
            assert scheduler.state.frame(timeframe)["health"] == DEGRADED
            capture(client, timeframe, bar)
        outcome = scheduler.tick()[timeframe]
        assert outcome["action"] == "CYCLED", outcome
        assert outcome["verification"] == "BROKER_VERIFIED"
        assert outcome["bar_utc"] == bar.isoformat()
        cycled.append(outcome["bar_utc"])
        # The same candle again is a duplicate, however often it is asked for.
        assert scheduler.tick()[timeframe]["reason"] == "BAR_ALREADY_HANDLED"

    assert len(set(cycled)) == 3
    assert scheduler.state.frame(timeframe)["cycles_recorded"] == 3
    assert scheduler.state.frame(timeframe)["health"] == RUNNING

    # 5. What the open page reads, with no action of its own.
    current = view(client, timeframe)
    assert current["running"] is True
    assert current["trade_eligible"] is False
    assert current["source_invalid"] is False
    assert current["monitor"]["last_processed_bar_utc"] == cycled[-1]
    assert [row["bar_open_utc"] for row in current["cycles"]][:3] == cycled[::-1][:3]
    assert all(row["verification"] == "BROKER_VERIFIED" for row in current["cycles"])
    # Monitoring only, proven where execution would start.
    assert candidate(journal, timeframe, CLOCK["now"], approved(timeframe))[0] is None
    assert current["delivery"] == "DISABLED"

    # 6. Expiry: no capture arrives for the next candle and the view says so.
    CLOCK["now"] = CLOCK["now"] + step * 2
    expired = view(client, timeframe)
    assert expired["verification"] in ("STALE", "UNAVAILABLE")
    assert expired["trade_eligible"] is False
    assert scheduler.tick()[timeframe]["reason"] == AWAITING_CAPTURE

    # 7. Stop ends the cycling, read from the engine and never assumed.
    stopped = client.post(f"/api/local/gold/stop{query}", headers=OWNER)
    assert stopped.status_code == 200
    assert stopped.json()["running"] is False
    CLOCK["now"] = CLOCK["now"] + step
    capture(client, timeframe, completed_bar(CLOCK["now"], timeframe))
    halted = scheduler.tick()[timeframe]
    assert halted["reason"] == SESSION_NOT_RUNNING
    assert halted["action"] == BLOCKED
    assert scheduler.state.frame(timeframe)["cycles_recorded"] == 3

    # 8. Revocation: the token this run was authorized with stops working.
    import os

    os.environ["VSIGNAL_LOCAL_GOLD_OWNER_TOKEN"] = "z" * 32
    try:
        assert client.get("/api/local/gold", headers=OWNER).status_code == 401
        revoked = scheduler.tick()[timeframe]
        assert revoked["action"] == BLOCKED
    finally:
        os.environ["VSIGNAL_LOCAL_GOLD_OWNER_TOKEN"] = OWNER_TOKEN
