"""A broker-only verdict runs a monitoring session: Start, cycles, Stop.

`BROKER_VERIFIED` is a monitoring verdict. It may start a session, have its
candle cycled and be counted as an observation rather than a gap. It may never
alert, reserve, become `trade_eligible` or reach the execution pass -- those
gates still admit the literal `"VERIFIED"` only, which is what keeps a
broker-only decision unexecutable.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app import local_gold_cycle as cycle_module
from app.api import local_gold as gold_api
from app.local_gold import MONITORING_VERIFIED, Journal
from app.local_gold_auto import candidate
from app.local_gold_broker_data import MINIMUM_BROKER_CANDLES
from app.main import app
from tests.local_gold.test_broker_only import LAST_BAR, STEP, seed
from tests.local_gold.test_local_gold import NOW, alert_policy

OWNER = {"Authorization": "Bearer " + "o" * 32}


def broker_only(monkeypatch, tmp_path: Path, *, at: datetime = NOW) -> Journal:
    """A journal with enough broker history to decide, and nothing else."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return at

    class NoProvider:
        def __init__(self):
            raise AssertionError("broker-only monitoring must not reach a provider")

    monkeypatch.setattr(gold_api, "datetime", Clock)
    # The cycle derives the bar from the engine's own clock, never from the
    # request, so the offline clock has to be the engine's there too.
    monkeypatch.setattr(cycle_module, "datetime", Clock)
    monkeypatch.setattr(gold_api, "_policy", alert_policy)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", NoProvider)
    monkeypatch.setenv(gold_api.MARKET_DATA_ENV, gold_api.BROKER_FIRST)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    journal = Journal(tmp_path / "gold.db")
    seed(journal, MINIMUM_BROKER_CANDLES)
    return journal


def client() -> TestClient:
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))


def decided(journal: Journal) -> dict:
    """One broker-only pass, exactly as a capture would drive it."""
    view = gold_api.check(journal, new_candle_event=True, policy_source=alert_policy)
    assert view["verification"] == "BROKER_VERIFIED"
    return view


def test_the_stored_view_keeps_the_broker_only_verdict(monkeypatch, tmp_path: Path):
    """The GET surface replays the verdict, not a weaker one."""
    journal = broker_only(monkeypatch, tmp_path)
    decided(journal)
    status = client().get("/api/local/gold", headers=OWNER)
    assert status.status_code == 200
    body = status.json()
    assert body["verification"] == "BROKER_VERIFIED"
    assert body["reference_status"] == "NOT_COMPARED"
    # Monitoring only: the same view still refuses execution outright.
    assert body["trade_eligible"] is False


def test_start_accepts_a_broker_only_verdict(monkeypatch, tmp_path: Path):
    journal = broker_only(monkeypatch, tmp_path)
    decided(journal)
    assert not journal.running(NOW)
    started = client().post("/api/local/gold/start", headers=OWNER)
    assert started.status_code == 200
    assert started.json()["verification"] in MONITORING_VERIFIED
    assert started.json()["running"] is True
    assert journal.running(NOW)


def test_start_without_a_verdict_is_still_refused(monkeypatch, tmp_path: Path):
    """Nothing verified means no session, broker-only or otherwise."""
    journal = broker_only(monkeypatch, tmp_path)
    # No check has run, so no view exists to start from.
    assert client().post("/api/local/gold/start", headers=OWNER).status_code == 409
    assert not journal.running(NOW)


def test_stop_ends_the_broker_only_session(monkeypatch, tmp_path: Path):
    journal = broker_only(monkeypatch, tmp_path)
    decided(journal)
    local = client()
    assert local.post("/api/local/gold/start", headers=OWNER).status_code == 200
    stopped = local.post("/api/local/gold/stop", headers=OWNER)
    assert stopped.status_code == 200
    assert stopped.json()["running"] is False
    assert not journal.running(NOW)


def test_a_broker_only_cycle_is_recorded_and_is_not_a_gap(monkeypatch, tmp_path: Path):
    journal = broker_only(monkeypatch, tmp_path)
    decided(journal)
    local = client()
    assert local.post("/api/local/gold/start", headers=OWNER).status_code == 200
    cycled = local.post("/api/local/gold/cycle", headers=OWNER)
    assert cycled.status_code == 200
    body = cycled.json()
    assert body["verification"] == "BROKER_VERIFIED"
    monitor = body["monitor"]
    assert monitor["cycles_recorded"] == 1
    # A broker-only cycle is an observation, not a hole in the record.
    assert monitor["gaps"] == 0
    assert monitor["missed"] == 0


def test_the_same_candle_is_cycled_once(monkeypatch, tmp_path: Path):
    """The watermark claims the bar, so a repeated cycle records nothing new."""
    journal = broker_only(monkeypatch, tmp_path)
    decided(journal)
    local = client()
    assert local.post("/api/local/gold/start", headers=OWNER).status_code == 200
    first = local.post("/api/local/gold/cycle", headers=OWNER)
    assert first.status_code == 200
    assert first.json()["verification"] == "BROKER_VERIFIED"
    second = local.post("/api/local/gold/cycle", headers=OWNER)
    assert second.status_code == 200
    assert second.json()["monitor"]["cycles_recorded"] == 1
    with journal.open() as db:
        rows = db.execute("SELECT COUNT(*) FROM cycles").fetchone()[0]
    assert rows == 1


def test_a_cycle_naming_another_candle_is_refused(monkeypatch, tmp_path: Path):
    journal = broker_only(monkeypatch, tmp_path)
    decided(journal)
    local = client()
    assert local.post("/api/local/gold/start", headers=OWNER).status_code == 200
    wrong = local.post(
        "/api/local/gold/cycle",
        headers=OWNER,
        json={"bar_open_utc": (LAST_BAR - STEP).isoformat()},
    )
    assert wrong.status_code == 409
    with journal.open() as db:
        assert db.execute("SELECT COUNT(*) FROM cycles").fetchone()[0] == 0


def test_an_expired_comparison_stops_being_startable(monkeypatch, tmp_path: Path):
    """Expiry is fail-closed: the stale view neither verifies nor starts."""
    journal = broker_only(monkeypatch, tmp_path)
    decided(journal)
    later = NOW + timedelta(hours=2)

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return later

    monkeypatch.setattr(gold_api, "datetime", Later)
    local = client()
    status = local.get("/api/local/gold", headers=OWNER).json()
    assert status["verification"] == "STALE"
    assert status["alert"] == "NONE"
    assert local.post("/api/local/gold/start", headers=OWNER).status_code == 409
    assert not journal.running(later)


def test_a_started_broker_only_session_is_still_unexecutable(monkeypatch, tmp_path: Path):
    """The whole point: monitoring runs, execution cannot."""
    journal = broker_only(monkeypatch, tmp_path)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    decided(journal)
    local = client()
    assert local.post("/api/local/gold/start", headers=OWNER).status_code == 200
    cycled = local.post("/api/local/gold/cycle", headers=OWNER).json()
    assert cycled["verification"] == "BROKER_VERIFIED"
    # No alert was reserved and no entry candidate exists for the bar.
    assert cycled["alert"] in ("SUPPRESSED", "NONE")
    assert candidate(journal, "M15", NOW, alert_policy())[0] is None
    with journal.open() as db:
        assert db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0


def test_revoking_the_owner_token_closes_the_surface(monkeypatch, tmp_path: Path):
    """Revocation is immediate: the old key reaches nothing."""
    journal = broker_only(monkeypatch, tmp_path)
    decided(journal)
    local = client()
    assert local.post("/api/local/gold/start", headers=OWNER).status_code == 200
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "z" * 32)
    assert local.get("/api/local/gold", headers=OWNER).status_code == 401
    assert local.post("/api/local/gold/stop", headers=OWNER).status_code == 401
    # The session the owner started is untouched by a refused request.
    assert journal.running(NOW)
