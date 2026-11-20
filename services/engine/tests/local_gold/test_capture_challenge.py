"""Single-use capture challenge: proves script execution order, nothing more."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import local_gold as gold_api
from app.local_gold import (
    UNAVAILABLE_BROKER_REASONS,
    UNBOUND_CAPTURE_REASON,
    ApprovedPolicy,
    BrokerEvidence,
    Journal,
    broker_freshness,
)
from app.main import app

NOW = datetime(2026, 9, 23, 12, tzinfo=UTC)
ISSUED = NOW - timedelta(seconds=10)
CLOCK = [NOW]
RUNNING = NOW - timedelta(minutes=15)
CLOSED = NOW - timedelta(minutes=30)
OWNER = {"Authorization": "Bearer " + "o" * 32}
BRIDGE = {"Authorization": "Bearer " + "b" * 32}


def policy(**updates) -> ApprovedPolicy:
    values = dict(
        approval_id="synthetic-approval",
        chart_price_basis="BID",
        source_rights_id="synthetic-rights",
        utc_dst_proof_id="synthetic-time-proof",
        broker_utc_offset_seconds=0,
        valid_from_utc=NOW - timedelta(days=1),
        valid_until_utc=NOW + timedelta(days=1),
        host_clock_proof_id="synthetic-host-clock-proof",
        max_host_observation_seconds=10,
        max_host_clock_drift_seconds="1",
        max_bridge_lag_seconds=10,
        max_quote_age_seconds=120,
        max_bar_age_seconds=1200,
        max_reference_age_seconds=1200,
        max_price_delta="0",
        alert_expiry_seconds=60,
        cooldown_seconds=0,
        max_monitor_gap_seconds=1200,
    )
    values.update(updates)
    values.setdefault("reference_price_basis", values["chart_price_basis"])
    values.setdefault("reference_basis_proof_id", "synthetic-reference-basis-proof")
    return ApprovedPolicy(**values)


def witnessed(**updates) -> BrokerEvidence:
    """Host-witnessed evidence exactly as the bridge relays it: no capture claim."""
    row = dict(
        nonce="0123456789abcdef0123456789abcdef",
        chart_price_basis="BID",
        tick_time_msc_raw=int(NOW.timestamp() * 1000),
        snapshot_sha256=f"{int(NOW.timestamp() * 1000):064x}",
        host_observed_before_utc=NOW - timedelta(seconds=4),
        host_observed_after_utc=NOW - timedelta(seconds=1),
        host_monotonic_elapsed_ns=3_000_000_000,
        bridge_read_before_utc=NOW - timedelta(seconds=2),
        bridge_read_after_utc=NOW - timedelta(seconds=1),
        file_modified_utc=NOW - timedelta(seconds=2),
        tick_time_server=NOW.replace(tzinfo=None) - timedelta(seconds=3),
        closed_open_server=CLOSED.replace(tzinfo=None),
        running_open_server=RUNNING.replace(tzinfo=None),
        bid="2560",
        ask="2561",
        open="2559",
        high="2562",
        low="2558",
        close="2561",
    )
    row.update(updates)
    return BrokerEvidence(**row)


def environment(monkeypatch, tmp_path: Path) -> TestClient:
    """Loopback client with no approved policy and no provider budget to spend."""

    CLOCK[0] = NOW

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return CLOCK[0]

    class NoProvider:
        def __init__(self):
            raise AssertionError("unverified evidence must not reach a provider")

    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", NoProvider)
    monkeypatch.setattr(gold_api, "_policy", lambda: None)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))


def issue(client: TestClient) -> dict:
    """Ask for a challenge, as the bridge does, before the capture it will bind."""
    CLOCK[0] = ISSUED
    try:
        return client.post("/api/local/gold/challenge", headers=BRIDGE).json()
    finally:
        CLOCK[0] = NOW


def test_issued_challenge_binds_the_capture_and_is_single_use(monkeypatch, tmp_path: Path):
    client = environment(monkeypatch, tmp_path)
    journal = Journal(tmp_path / "gold.db")
    issued = issue(client)
    challenge = issued["challenge"]
    assert len(challenge) == 32
    assert datetime.fromisoformat(issued["issued_at_utc"]) == ISSUED
    first = witnessed(capture_challenge=challenge)
    accepted = client.post(
        "/api/local/gold/evidence", headers=BRIDGE, json=first.model_dump(mode="json")
    )
    assert accepted.status_code == 200
    # Only the backend states what its own challenge proves.
    stored = journal.latest()
    assert stored is not None
    assert stored.capture_challenge == challenge
    assert stored.capture_after_utc == ISSUED
    # Replaying the same challenge, with otherwise impeccable fresh evidence.
    replay = witnessed(
        capture_challenge=challenge,
        nonce="abcdef0123456789abcdef0123456789",
        tick_time_msc_raw=first.tick_time_msc_raw + 1,
        snapshot_sha256="b" * 64,
        tick_time_server=NOW.replace(tzinfo=None) - timedelta(seconds=2),
    )
    assert client.post(
        "/api/local/gold/evidence", headers=BRIDGE, json=replay.model_dump(mode="json")
    ).status_code == 409
    assert journal.source_invalid()


def test_forged_unsolicited_or_client_asserted_provenance_is_refused(
    monkeypatch, tmp_path: Path
):
    client = environment(monkeypatch, tmp_path)
    journal = Journal(tmp_path / "gold.db")
    # A challenge nobody issued.
    assert client.post(
        "/api/local/gold/evidence",
        headers=BRIDGE,
        json=witnessed(capture_challenge="f" * 32).model_dump(mode="json"),
    ).status_code == 409
    assert journal.source_invalid()
    # A wrong echo while a challenge is outstanding, which also burns it.
    issue(client)
    assert client.post(
        "/api/local/gold/evidence",
        headers=BRIDGE,
        json=witnessed(capture_challenge="a" * 32).model_dump(mode="json"),
    ).status_code == 409
    # Omitting the echo while a challenge is outstanding.
    issued = issue(client)["challenge"]
    assert client.post(
        "/api/local/gold/evidence", headers=BRIDGE, json=witnessed().model_dump(mode="json")
    ).status_code == 409
    # A client may never assert the binding or the capture instant itself.
    for forged in (
        {"capture_after_utc": ISSUED.isoformat(), "capture_challenge": issued},
        {"terminal_capture_utc": ISSUED.isoformat()},
    ):
        assert client.post(
            "/api/local/gold/evidence",
            headers=BRIDGE,
            json={**witnessed().model_dump(mode="json"), **forged},
        ).status_code == 422
    # A binding without its challenge is not even a valid shape.
    with pytest.raises(ValueError):
        witnessed(capture_after_utc=NOW)


def test_challenge_narrows_capture_without_rescuing_a_stale_tick():
    """It bounds when the script ran. It never makes an old tick look fresh."""
    bound = witnessed(capture_challenge="c" * 32, capture_after_utc=NOW - timedelta(seconds=3))
    assert broker_freshness(bound, policy(), NOW) is None
    # A genuine tick predating the proven execution bound cannot belong to that run.
    stale_tick = bound.model_copy(
        update={"tick_time_server": NOW.replace(tzinfo=None) - timedelta(seconds=30)}
    )
    assert broker_freshness(stale_tick, policy(), NOW) == "Broker tick stale or future dated"
    # Old evidence stays stale however well bound it is.
    assert broker_freshness(
        bound, policy(), NOW + timedelta(seconds=300)
    ) == "Capture observation stale or future dated"
    # Without the approved host-clock policy the binding buys nothing.
    unapproved = policy(
        host_clock_proof_id=None,
        max_host_observation_seconds=None,
        max_host_clock_drift_seconds=None,
    )
    assert broker_freshness(bound, unapproved, NOW) == (
        "Host clock or terminal observation unapproved"
    )


def test_reconnected_m15_capture_needs_a_recent_nonce_and_tick():
    approved = policy(max_quote_age_seconds=5)
    late_nonce = witnessed(
        capture_challenge="c" * 32, capture_after_utc=NOW-timedelta(seconds=6),
        host_observed_before_utc=NOW-timedelta(seconds=6),
        host_observed_after_utc=NOW-timedelta(seconds=1),
        host_monotonic_elapsed_ns=5_000_000_000,
        tick_time_server=NOW.replace(tzinfo=None)-timedelta(seconds=2),
    )
    assert broker_freshness(late_nonce, approved, NOW) == "Capture observation stale or future dated"
    fresh_nonce = late_nonce.model_copy(update={
        "capture_after_utc": NOW-timedelta(seconds=3),
        "host_observed_before_utc": NOW-timedelta(seconds=3),
        "host_monotonic_elapsed_ns": 2_000_000_000,
    })
    assert broker_freshness(fresh_nonce, approved, NOW) is None
    stale_tick = fresh_nonce.model_copy(update={
        "tick_time_server": NOW.replace(tzinfo=None)-timedelta(seconds=7),
    })
    assert broker_freshness(stale_tick, approved, NOW) == "Broker tick stale or future dated"


def test_millisecond_tick_inside_capture_is_not_rejected_by_second_truncation():
    moment = NOW + timedelta(seconds=24)
    server_tick = (moment + timedelta(hours=2, microseconds=-244_000)).replace(tzinfo=None)
    evidence = witnessed(
        host_observed_before_utc=moment - timedelta(milliseconds=600),
        host_observed_after_utc=moment - timedelta(milliseconds=100),
        host_monotonic_elapsed_ns=500_000_000,
        bridge_read_before_utc=moment - timedelta(milliseconds=200),
        bridge_read_after_utc=moment - timedelta(milliseconds=100),
        file_modified_utc=moment - timedelta(milliseconds=200),
        capture_challenge="c" * 32,
        capture_after_utc=moment - timedelta(milliseconds=610),
        tick_time_server=server_tick.replace(microsecond=0),
        tick_time_msc_raw=int(server_tick.replace(tzinfo=UTC).timestamp() * 1000),
        closed_open_server=(NOW + timedelta(hours=2, minutes=-15)).replace(tzinfo=None),
        running_open_server=(NOW + timedelta(hours=2)).replace(tzinfo=None),
    )
    approved = policy(broker_utc_offset_seconds=7200, max_quote_age_seconds=5,
                      max_bar_age_seconds=120)
    assert broker_freshness(evidence, approved, moment) is None
    assert broker_freshness(evidence.model_copy(update={
        "tick_time_msc_raw": evidence.tick_time_msc_raw - 756,
    }), approved, moment) == "Broker tick stale or future dated"


def test_invalid_source_and_missing_policy_stay_fail_closed(monkeypatch, tmp_path: Path):
    client = environment(monkeypatch, tmp_path)
    journal = Journal(tmp_path / "gold.db")
    # With no approved policy a correctly bound capture verifies nothing.
    fresh = issue(client)["challenge"]
    body = client.post(
        "/api/local/gold/evidence",
        headers=BRIDGE,
        json=witnessed(capture_challenge=fresh).model_dump(mode="json"),
    ).json()
    assert body["verification"] == "UNAVAILABLE"
    assert body["alert"] == "NONE"
    assert not journal.running(NOW)
    assert client.post("/api/local/gold/check", headers=OWNER).json()["verification"] == (
        "UNAVAILABLE"
    )


def test_challenge_requires_the_bridge_role_and_this_process(monkeypatch, tmp_path: Path):
    client = environment(monkeypatch, tmp_path)
    assert client.post("/api/local/gold/challenge", headers=OWNER).status_code == 401
    assert client.post("/api/local/gold/challenge").status_code == 401
    challenge = issue(client)["challenge"]
    journal = Journal(tmp_path / "gold.db")
    # A challenge issued by another process run is not honoured after a restart.
    with journal.open() as db:
        db.execute(
            "INSERT OR REPLACE INTO state VALUES ('capture_challenge', ?)",
            (
                json.dumps(
                    {
                        "run_id": "other-process",
                        "challenge": challenge,
                        "issued_at_utc": ISSUED.isoformat(),
                    }
                ),
            ),
        )
    assert journal.consume_challenge(challenge) == (False, None)
    # A malformed stored challenge is discarded rather than trusted.
    with journal.open() as db:
        db.execute("INSERT OR REPLACE INTO state VALUES ('capture_challenge', 'not-json')")
    assert journal.consume_challenge(challenge) == (False, None)
    # With nothing outstanding and nothing presented, captures stay unbound as before.
    assert journal.consume_challenge(None) == (True, None)


def test_unbound_evidence_stays_observable_but_can_never_verify(monkeypatch, tmp_path: Path):
    """Legacy captures with no binding are still ingested, and still never verify."""
    assert broker_freshness(witnessed(), policy(), NOW) == UNBOUND_CAPTURE_REASON
    # Reported as UNAVAILABLE evidence, not as a stale quote.
    assert UNBOUND_CAPTURE_REASON in UNAVAILABLE_BROKER_REASONS
    client = environment(monkeypatch, tmp_path)
    journal = Journal(tmp_path / "gold.db")
    # With nothing outstanding, an unbound capture is accepted and observable.
    accepted = client.post(
        "/api/local/gold/evidence", headers=BRIDGE, json=witnessed().model_dump(mode="json")
    )
    assert accepted.status_code == 200
    assert accepted.json()["verification"] == "UNAVAILABLE"
    assert not journal.source_invalid()
    stored = journal.latest()
    assert stored is not None
    assert stored.capture_after_utc is None


def test_a_binding_that_breaks_read_ordering_is_refused_fail_closed(
    monkeypatch, tmp_path: Path
):
    """Issuance after the bridge read is impossible; the server must not install it."""
    client = environment(monkeypatch, tmp_path)
    journal = Journal(tmp_path / "gold.db")
    # Issued at NOW, later than the bridge read this capture carries.
    challenge = client.post("/api/local/gold/challenge", headers=BRIDGE).json()["challenge"]
    assert client.post(
        "/api/local/gold/evidence",
        headers=BRIDGE,
        json=witnessed(capture_challenge=challenge).model_dump(mode="json"),
    ).status_code == 422
    assert journal.source_invalid()
    assert journal.latest() is None


def test_the_bridges_own_payload_cannot_be_replayed(monkeypatch, tmp_path: Path):
    """The 1B UAT replayed a stored payload, which the binding guard refused first.

    This replays exactly what the bridge sends — no server-derived fields — so
    the challenge and journal guards are the ones under test.
    """
    client = environment(monkeypatch, tmp_path)
    journal = Journal(tmp_path / "gold.db")
    challenge = issue(client)["challenge"]
    payload = witnessed(capture_challenge=challenge).model_dump(mode="json")
    assert "capture_after_utc" not in payload or payload["capture_after_utc"] is None
    assert client.post(
        "/api/local/gold/evidence", headers=BRIDGE, json=payload
    ).status_code == 200
    # Byte-for-byte the same submission: the challenge is already spent.
    replayed = client.post("/api/local/gold/evidence", headers=BRIDGE, json=payload)
    assert replayed.status_code == 409
    assert "challenge" in replayed.json()["detail"]
    assert journal.source_invalid()
    # Stripping the echo does not help: the journal refuses the duplicate capture.
    stripped = {**payload, "capture_challenge": None}
    duplicate = client.post("/api/local/gold/evidence", headers=BRIDGE, json=stripped)
    assert duplicate.status_code == 409
    assert "duplicate" in duplicate.json()["detail"]
    assert journal.latest() is None  # source stays invalid, nothing new is observable
