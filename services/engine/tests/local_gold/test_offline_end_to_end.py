"""G3–G5: the whole offline flow for M15 and H1, against the engine's own handlers.

synthetic candle file → bridge monitor (runner) → real `/challenge`,
`/evidence`, `/cycle` → the status view the Gold Monitor page reads → an
eligible (`RESERVED_DISABLED`) or suppressed alert, per timeframe.

Offline throughout: the market data is the demo app's synthetic gateway, every
request goes through the in-process ASGI client, the runner's real `Backend`
is never used (it sends nothing), no MT5 terminal runs and delivery stays
`DISABLED`. The approvals are synthetic fixtures and authorize nothing.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.local_gold import ApprovedPolicy, Journal, completed_bar, period
from tests.local_gold import demo_server

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mt5.local_gold_bridge import SNAPSHOT_PREFIX, Bounds  # noqa: E402
from mt5.local_gold_runner import ROUTE, BackendError, Operational, run  # noqa: E402

OWNER = {"Authorization": f"Bearer {demo_server.OWNER_TOKEN}"}
BRIDGE = {"Authorization": f"Bearer {demo_server.BRIDGE_TOKEN}"}
MQL_DAYS = ("SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY")
STAMP = "%Y.%m.%d %H:%M:%S"


def query(timeframe: str) -> str:
    return "" if timeframe == "M15" else f"?timeframe={timeframe}"


class ClientBackend:
    """The runner's four calls onto the real handlers for one timeframe."""

    def __init__(self, client: TestClient, timeframe: str, folder: Path):
        self.client = client
        self.timeframe = timeframe
        self.folder = folder

    def _post(self, path: str, headers: dict, payload: dict | None) -> dict:
        response = self.client.post(f"{ROUTE}{path}{query(self.timeframe)}",
                                    headers=headers, json=payload)
        if response.status_code != 200:
            raise BackendError(f"{path} refused: {response.status_code}")
        return response.json()

    def challenge(self) -> str:
        nonce = self._post("/challenge", BRIDGE, None)["challenge"]
        # The observer's timer: read the challenge, then capture. A
        # broker tick has whole-second resolution, so wait past issuance.
        time.sleep(1.2)
        write_capture(self.folder, self.timeframe, nonce, datetime.now(UTC))
        return nonce

    def evidence(self, payload: dict) -> dict:
        return self._post("/evidence", BRIDGE, payload)

    def failure(self, reason: str) -> dict:
        return self._post("/failure", BRIDGE, {"reason": reason})

    def cycle(self, bar_open_utc: datetime) -> dict:
        return self._post("/cycle", OWNER, {"bar_open_utc": bar_open_utc.isoformat()})


def write_capture(folder: Path, timeframe: str, nonce: str, now: datetime) -> Path:
    """What the reviewed observer writes for one timeframe. Never executed here."""
    m15 = demo_server.candles(now, "M15")[-1]
    h1 = demo_server.candles(now, "H1")[-1]
    candle = h1 if timeframe == "H1" else m15
    day = MQL_DAYS[(now.weekday() + 1) % 7]
    fields = {
        "account_mode": "DEMO", "server": "Monex-Demo", "symbol": "XAUUSD.m",
        "observed_timeframe": timeframe,
        "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
        "quote_freshness": "UNVERIFIED",
        "capture_challenge": nonce,
        "tick_time_server": now.strftime(STAMP),
        "tick_time_msc_raw": str(int(now.timestamp() * 1000)),
        "bid": str(candle.close), "ask": str(candle.close + 1),
        "digits": "2", "point": "0.01", "tick_size": "0.01", "tick_value": "1",
        "contract_size": "100", "volume_min": "0.01", "volume_step": "0.01",
        "spread_mode": "FLOATING", "spread_points": "100", "stops_level_points": "0",
        "freeze_level_points": "0", "chart_price_basis": "BID", "profit_currency": "USD",
        "session_time_basis": "raw broker session seconds; UTC offset UNVERIFIED",
        f"session.{day}.0": "0,86400",
    }
    for name, bar in (("M15", m15), ("H1", h1)):
        fields.update({
            f"{name}.closed_open_server": bar.open_time.strftime(STAMP),
            f"{name}.open": str(bar.open), f"{name}.high": str(bar.high),
            f"{name}.low": str(bar.low), f"{name}.close": str(bar.close),
            f"{name}.running_open_server": (bar.open_time + period(name)).strftime(STAMP),
        })
    path = folder / f"{SNAPSHOT_PREFIX[timeframe]}{fields['tick_time_msc_raw']}.txt"
    path.write_text("VSignal MT5-2A local broker snapshot\n"
                    + "\n".join(f"{k}={v}" for k, v in fields.items()) + "\n")
    os.utime(path, (now.timestamp(), now.timestamp()))
    return path


def alert_ready(base: ApprovedPolicy) -> ApprovedPolicy:
    """The synthetic policy plus the separately approved host clock and quote parts.

    The alert window spans the whole candle so a wall-clock test is not racing
    a 60 second expiry. Synthetic identifiers only.
    """
    return ApprovedPolicy(**{
        **base.model_dump(),
        "host_clock_proof_id": "SYNTHETIC-ONLY",
        "max_host_observation_seconds": 600,
        "max_host_clock_drift_seconds": Decimal("2"),
        "quote_policy_id": "SYNTHETIC-ONLY",
        "max_quote_entry_delta": Decimal("5"),
        "max_spread": Decimal("2"),
        "alert_expiry_seconds": int(period(base.timeframe).total_seconds()),
    })


def approvals(timeframe: str) -> Operational:
    return Operational(
        bounds=Bounds(max_consecutive_mismatches=3, max_missed_bars=4,
                      max_provider_calls_per_day=96),
        calendar={day: [[0, 86400]] for day in MQL_DAYS},
        offset_seconds=0,
        utc_dst_proof_id="SYNTHETIC-ONLY",
        session_calendar_id="SYNTHETIC-ONLY",
        monitoring_bounds_id="SYNTHETIC-ONLY",
        monitoring_window_id="SYNTHETIC-ONLY",
        timeframe=timeframe,
    )


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """The real routers with both journals; each timeframe its own approval."""
    from app.api import local_gold as gold_api

    # `create_demo` writes the feature flag process-wide. Register it first,
    # with whatever it holds now, so pytest restores it afterwards instead of
    # leaving the local API enabled for a test that asserts it is off.
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED",
                       os.environ.get("VSIGNAL_LOCAL_GOLD_ENABLED", ""))
    app = demo_server.create_demo(tmp_path / "gold.db", tmp_path / "gold-h1.db")
    m15 = alert_ready(gold_api._policy())
    monkeypatch.setattr(gold_api, "_policy", lambda: m15)
    h1_file = Path(os.environ["VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY"])
    h1_file.write_text(alert_ready(ApprovedPolicy.model_validate_json(
        h1_file.read_text())).model_dump_json())
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_H1_DB", os.environ["VSIGNAL_LOCAL_GOLD_H1_DB"])
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY", str(h1_file))
    folder = tmp_path / "Files"
    folder.mkdir()
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        yield client, tmp_path, folder


def status(client: TestClient, timeframe: str) -> dict:
    response = client.get(f"{ROUTE}{query(timeframe)}", headers=OWNER)
    assert response.status_code == 200, response.text
    return response.json()


def arm(client: TestClient, tmp_path: Path, timeframe: str, *, bind: bool) -> None:
    """The owner's manual steps for one timeframe: Check Now, Start, consent, binding."""
    checked = client.post(f"{ROUTE}/check{query(timeframe)}", headers=OWNER).json()
    assert checked["verification"] == "VERIFIED", checked["reason"]
    assert client.post(f"{ROUTE}/start{query(timeframe)}", headers=OWNER).status_code == 200
    assert client.post(f"{ROUTE}/consent{query(timeframe)}", headers=OWNER,
                       json={"enabled": True}).json()["consent"] is True
    if bind:
        journal = Journal(tmp_path / ("gold.db" if timeframe == "M15" else "gold-h1.db"),
                          timeframe)
        journal.record_owner_attested_binding("a" * 64, datetime.now(UTC))


def monitor_once(client: TestClient, folder: Path, timeframe: str) -> dict:
    return run(folder, windows=1, clock=lambda: datetime.now(UTC),
               backend=ClientBackend(client, timeframe, folder),
               operational=approvals(timeframe), timeframe=timeframe,
               poll_attempts=1, sleep=lambda _s: None)


def same_candle(timeframe: str, before: datetime) -> None:
    if completed_bar(datetime.now(UTC), timeframe) != before:
        pytest.skip("candle boundary crossed mid-test")


@pytest.mark.parametrize("timeframe", ["M15", "H1"])
def test_a_bound_device_gets_an_eligible_alert_for_its_timeframe_only(engine, timeframe):
    client, tmp_path, folder = engine
    other = "H1" if timeframe == "M15" else "M15"
    before = completed_bar(datetime.now(UTC), timeframe)
    arm(client, tmp_path, timeframe, bind=True)

    report = monitor_once(client, folder, timeframe)

    same_candle(timeframe, before)
    assert report["timeframe"] == timeframe
    assert report["states"] == ["OBSERVED"], report["details"]
    assert report["cycles_run"] == 1
    cycle = report["cycles"][0]
    assert cycle["bar_open_utc"] == before.isoformat()
    assert (cycle["verification"], cycle["direction"]) == ("VERIFIED", "BUY")
    assert cycle["alert"] == "RESERVED_DISABLED"
    assert cycle["delivery"] == "DISABLED"
    # What the page reads for this timeframe: the cycle, its candle, its alert.
    view = status(client, timeframe)
    assert view["timeframe"] == timeframe
    assert view["running"] is True
    assert view["monitor"]["last_processed_bar_utc"] == before.isoformat()
    assert view["monitor"]["missed"] == 0
    assert view["cycles"][0]["alert"] == "RESERVED_DISABLED"
    assert view["delivery"] == "DISABLED"
    # The other timeframe saw nothing: its own journal, session and ledger.
    untouched = status(client, other)
    assert untouched["cycles"] == []
    assert untouched["running"] is False
    assert untouched["consent"] is False
    # A second cycle for the same candle is a duplicate and reserves nothing.
    again = client.post(f"{ROUTE}/cycle{query(timeframe)}", headers=OWNER,
                        json={"bar_open_utc": before.isoformat()}).json()
    same_candle(timeframe, before)
    assert again["cycle"] == "DUPLICATE"
    assert again["alert"] == "NONE"


@pytest.mark.parametrize("timeframe", ["M15", "H1"])
def test_without_a_bound_device_the_same_flow_is_suppressed(engine, timeframe):
    client, tmp_path, folder = engine
    before = completed_bar(datetime.now(UTC), timeframe)
    arm(client, tmp_path, timeframe, bind=False)

    report = monitor_once(client, folder, timeframe)

    same_candle(timeframe, before)
    assert report["cycles"][0]["verification"] == "VERIFIED"
    assert report["cycles"][0]["alert"] == "SUPPRESSED"
    assert status(client, timeframe)["cycles"][0]["alert"] == "SUPPRESSED"


def test_an_h1_capture_on_the_m15_route_fails_closed(engine):
    """Wrong timeframe: H1 evidence never lands in, or verifies, the M15 journal."""
    client, tmp_path, folder = engine
    arm(client, tmp_path, "M15", bind=True)
    nonce = client.post(f"{ROUTE}/challenge", headers=BRIDGE).json()["challenge"]
    time.sleep(1.2)
    path = write_capture(folder, "H1", nonce, datetime.now(UTC))
    from mt5.local_gold_bridge import collect

    payload = collect(path, timeframe="H1")
    refused = client.post(ROUTE + "/evidence", headers=BRIDGE, json=payload)
    assert refused.status_code == 422
    m15 = status(client, "M15")
    assert m15["running"] is False  # the source was invalidated, so the session stopped
    assert m15["cycles"] == []
    assert status(client, "H1")["cycles"] == []


def test_a_missing_h1_policy_refuses_start_and_reserves_nothing(engine, monkeypatch):
    client, _tmp_path, _folder = engine
    monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY")
    checked = client.post(f"{ROUTE}/check?timeframe=H1", headers=OWNER).json()
    assert checked["verification"] != "VERIFIED"
    assert client.post(f"{ROUTE}/start?timeframe=H1", headers=OWNER).status_code == 409
    cycle = client.post(f"{ROUTE}/cycle?timeframe=H1", headers=OWNER).json()
    assert cycle["verification"] == "UNAVAILABLE"
    assert cycle["alert"] in ("NONE", "SUPPRESSED")
    # M15 keeps its own approval and is unaffected.
    assert client.post(f"{ROUTE}/check", headers=OWNER).json()["verification"] == "VERIFIED"


def test_an_m15_policy_file_never_authorizes_h1(engine, monkeypatch):
    client, tmp_path, _folder = engine
    from app.api import local_gold as gold_api

    m15_file = tmp_path / "m15.policy.json"
    m15_file.write_text(gold_api._policy().model_dump_json())
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY", str(m15_file))
    assert client.post(f"{ROUTE}/check?timeframe=H1",
                       headers=OWNER).json()["verification"] != "VERIFIED"
    assert client.post(f"{ROUTE}/start?timeframe=H1", headers=OWNER).status_code == 409


def test_expired_evidence_reserves_nothing(engine):
    """Evidence older than the approved alert window is EXPIRED or refused, never sent."""
    client, tmp_path, folder = engine
    h1_file = Path(os.environ["VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY"])
    short = json.loads(h1_file.read_text())
    short["alert_expiry_seconds"] = 1
    before = completed_bar(datetime.now(UTC), "H1")
    if datetime.now(UTC) < before + period("H1") + timedelta(seconds=2):
        pytest.skip("within the first seconds of an H1 candle")
    h1_file.write_text(json.dumps(short))
    arm(client, tmp_path, "H1", bind=True)

    report = monitor_once(client, folder, "H1")

    same_candle("H1", before)
    assert report["cycles"][0]["verification"] == "VERIFIED"
    # Past the approved window the reservation gate refuses: silence, not a send.
    assert report["cycles"][0]["alert"] == "SUPPRESSED"
    assert status(client, "H1")["cycles"][0]["alert"] == "SUPPRESSED"


def test_a_restart_never_reserves_the_same_candle_twice(engine):
    """Crash/restart: a fresh engine over the same journal keeps the watermark."""
    client, tmp_path, folder = engine
    before = completed_bar(datetime.now(UTC), "H1")
    arm(client, tmp_path, "H1", bind=True)
    first = monitor_once(client, folder, "H1")
    same_candle("H1", before)
    assert first["cycles"][0]["alert"] == "RESERVED_DISABLED"

    # The restarted runner and engine see the challenge it left and stop.
    from mt5.local_gold_bridge import CHALLENGE_FILES

    assert (folder / CHALLENGE_FILES["H1"]).exists()
    with pytest.raises(FileExistsError):
        monitor_once(client, folder, "H1")
    # After the owner's documented step (remove the stale challenge) the same
    # candle is a duplicate on the durable watermark: nothing new is reserved.
    (folder / CHALLENGE_FILES["H1"]).unlink()
    second = monitor_once(client, folder, "H1")
    same_candle("H1", before)
    assert second["cycles"][0]["cycle"] == "DUPLICATE"
    assert second["cycles"][0]["alert"] == "NONE"
    alerts = [row["alert"] for row in status(client, "H1")["cycles"]]
    assert alerts.count("RESERVED_DISABLED") == 1


def test_an_uncertain_source_stops_only_its_own_timeframe(engine):
    client, tmp_path, _folder = engine
    arm(client, tmp_path, "M15", bind=True)
    arm(client, tmp_path, "H1", bind=True)
    reported = client.post(f"{ROUTE}/failure?timeframe=H1", headers=BRIDGE,
                           json={"reason": "SOURCE_UNAVAILABLE"}).json()
    assert reported["running"] is False
    assert reported["verification"] != "VERIFIED"
    cycle = client.post(f"{ROUTE}/cycle?timeframe=H1", headers=OWNER).json()
    assert cycle["verification"] == "UNAVAILABLE"
    assert cycle["alert"] in ("NONE", "SUPPRESSED")
    assert status(client, "M15")["running"] is True
