"""A synthetic multi-user deployment, in a temporary directory, per test."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.platform import config, synthetic

LOOPBACK = ("127.0.0.1", 12345)


@pytest.fixture
def deployment(monkeypatch, tmp_path: Path):
    """The platform switched on, synthetic, open to registration, loopback only."""
    monkeypatch.setenv(config.ENABLED_ENV, "true")
    monkeypatch.setenv(config.SYNTHETIC_ENV, "true")
    monkeypatch.setenv(config.DB_ENV, str(tmp_path / "platform.db"))
    monkeypatch.setenv(config.WORKSPACES_ENV, str(tmp_path / "workspaces"))
    monkeypatch.setenv("VSIGNAL_PLATFORM_REGISTRATION", "open")
    monkeypatch.setenv("VSIGNAL_PLATFORM_MARKET_DATA", "SYNTHETIC")
    monkeypatch.setenv("VSIGNAL_PLATFORM_LOOPBACK_ONLY", "true")
    return tmp_path


@pytest.fixture
def client(deployment):
    with TestClient(app, base_url="http://127.0.0.1", client=LOOPBACK) as live:
        yield live


class Account:
    """One signed-in account, with helpers that speak the real HTTP routes."""

    def __init__(self, client: TestClient, email: str, password: str = "correct-horse-battery"):
        self.client = client
        self.email = email
        created = client.post(
            "/api/platform/auth/register", json={"email": email, "password": password}
        )
        assert created.status_code == 200, created.text
        self.session = created.json()["session_token"]
        self.agent_token: str | None = None
        self.device = f"device-{email.split('@')[0]}-0123456789"

    # --- as the browser ---------------------------------------------------

    def post(self, path: str, body: dict | None = None, **kwargs):
        return self.client.post(
            f"/api/platform{path}",
            json=body,
            headers={"Authorization": f"Bearer {self.session}"},
            **kwargs,
        )

    def get(self, path: str, **kwargs):
        return self.client.get(
            f"/api/platform{path}",
            headers={"Authorization": f"Bearer {self.session}"},
            **kwargs,
        )

    def dashboard(self) -> dict:
        answer = self.get("")
        assert answer.status_code == 200, answer.text
        return answer.json()

    def enroll_agent(self) -> str:
        issued = self.post("/agents/enroll", {"label": "test-host"})
        assert issued.status_code == 200, issued.text
        redeemed = self.client.post(
            "/api/platform/agent/enroll",
            json={
                "enrollment_code": issued.json()["enrollment_code"],
                "device_id": self.device,
            },
        )
        assert redeemed.status_code == 200, redeemed.text
        self.agent_token = redeemed.json()["agent_token"]
        return self.agent_token

    def approve(self, timeframe: str = "M15") -> None:
        answer = self.post("/approval/synthetic", {"timeframe": timeframe})
        assert answer.status_code == 200, answer.text

    def monitor(self, timeframe: str = "M15", enabled: bool = True) -> dict:
        answer = self.post("/monitoring", {"timeframe": timeframe, "enabled": enabled})
        assert answer.status_code == 200, answer.text
        return answer.json()

    def opt_in(self, *kinds: str) -> None:
        for kind in kinds:
            answer = self.post("/alerts/opt", {"kind": kind, "enabled": True})
            assert answer.status_code == 200, answer.text

    def arm_execution(self, **overrides) -> dict:
        connected = self.post("/exec/connect", {"kind": "SIMULATED"})
        assert connected.status_code == 200, connected.text
        released = self.post("/exec/kill", {"engaged": False})
        assert released.status_code == 200, released.text
        settings = {
            "mode": "SIMULATED",
            "auto_execute": True,
            "auto_timeframes": ["M15"],
            "lot_mode": "MANUAL",
            "manual_lot": "0.01",
            "max_trades_per_day": 4,
            **overrides,
        }
        answer = self.post("/exec/settings", settings)
        assert answer.status_code == 200, answer.text
        return answer.json()

    # --- as the agent -----------------------------------------------------

    def agent_headers(self) -> dict:
        assert self.agent_token, "the agent is not enrolled"
        return {
            "Authorization": f"Bearer {self.agent_token}",
            "X-VSignal-Device": self.device,
        }

    def heartbeat(self, status: str = "RUNNING", scheduler: dict | None = None):
        return self.client.post(
            "/api/platform/agent/heartbeat",
            json={"status": status, "scheduler": scheduler},
            headers=self.agent_headers(),
        )

    def challenge(self, timeframe: str = "M15"):
        return self.client.post(
            f"/api/platform/agent/challenge?timeframe={timeframe}",
            headers=self.agent_headers(),
        )

    def observe(self, timeframe: str = "M15", now: datetime | None = None, **capture):
        """One whole automatic pass, exactly as the agent performs it."""
        issued = self.challenge(timeframe)
        assert issued.status_code == 200, issued.text
        # The capture happens *after* the challenge, as a real one does: the
        # backend binds it to the moment it issued, and a read that ended
        # before issuance proves nothing about the capture's order.
        moment = now or datetime.now(UTC)
        evidence = synthetic.capture(
            moment, timeframe, issued.json()["challenge"], **capture
        )
        return self.client.post(
            f"/api/platform/agent/observation?timeframe={timeframe}",
            content=evidence.model_dump_json(exclude_none=True),
            headers={**self.agent_headers(), "Content-Type": "application/json"},
        )


@pytest.fixture
def account(client):
    return Account(client, "first@example.test")


@pytest.fixture
def second_account(client):
    return Account(client, "second@example.test")
