"""A local real-deployment capture stops before comparison and execution."""

from datetime import UTC, datetime, timedelta

from app.platform import config, synthetic
from conftest import Account


def test_readonly_capture_is_unverified_and_private(account, client, monkeypatch):
    another_account = Account(client, "other@example.com")
    monkeypatch.delenv(config.SYNTHETIC_ENV)
    monkeypatch.delenv("VSIGNAL_PLATFORM_MARKET_DATA")
    monkeypatch.setenv("VSIGNAL_PLATFORM_CANDLE_UAT", "LOCAL_READ_ONLY")
    monkeypatch.setenv("VSIGNAL_PLATFORM_CANDLE_UAT_UNTIL", (datetime.now(UTC) + timedelta(hours=2)).isoformat())
    account.monitor("M15")
    account.enroll_agent()

    heartbeat = account.heartbeat().json()
    assert heartbeat["approvals"]["M15"]["approval_id"] == "LOCAL_READ_ONLY_UAT"
    assert heartbeat["approvals"]["H1"] is None
    challenge = account.challenge().json()["challenge"]
    with monkeypatch.context() as synthetic_fixture:
        synthetic_fixture.setenv(config.SYNTHETIC_ENV, "true")
        evidence = synthetic.capture(datetime.now(UTC), "M15", challenge)
    observed = client.post(
        "/api/platform/agent/observation?timeframe=M15",
        content=evidence.model_dump_json(exclude_none=True),
        headers=account.agent_headers(),
    ).json()
    assert observed["state"] == "CAPTURED_UNVERIFIED"
    assert observed["verification"] == "UNVERIFIED"
    assert "decision" not in observed and "execution" not in observed

    monitoring = account.dashboard()["monitoring"]["M15"]
    assert monitoring["state"] == "BLOCKED"  # no authorization: never DEGRADED-as-observing
    assert monitoring["capture"]["verification"] == "UNVERIFIED"
    assert account.dashboard()["execution"]["orders"] == []
    assert another_account.dashboard()["monitoring"]["M15"]["capture"] is None

    monkeypatch.setenv("VSIGNAL_PLATFORM_CANDLE_UAT_UNTIL", datetime.now(UTC).isoformat())
    assert account.challenge().status_code == 409
    assert account.dashboard()["monitoring"]["M15"]["state"] == "BLOCKED"
