"""The agent, driven against a real backend over real HTTP, with no browser open.

Acceptance criteria 1, 2, 3 and 5's precondition: monitoring that does not
depend on a browser. A loopback HTTP server runs the engine in this process;
the agent speaks to it exactly as it would to a deployment, and the loop it
uses is the accepted G8A/G8B scheduler, not a copy of one.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient
from mt5.local_gold_scheduler import RUNNING, CycleUnavailable, State
from mt5.vsignal_agent import (
    AgentError,
    Backend,
    Pipeline,
    SyntheticCapture,
    device_fingerprint,
    main,
)

from app.main import app
from app.platform import config

LOOPBACK = ("127.0.0.1", 12345)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@pytest.fixture
def served(deployment, monkeypatch):
    """The engine on a loopback port, in this process, for the agent to call."""
    monkeypatch.setenv("VSIGNAL_AGENT_DEVICE", "device-agent-test-0123456789")
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:  # pragma: no cover - the server failed to come up
        server.should_exit = True
        raise RuntimeError("the test backend did not start")
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=15)


@pytest.fixture
def enrolled(served):
    """An account with monitoring on, execution armed, and this host enrolled."""
    with TestClient(app, base_url="http://127.0.0.1", client=LOOPBACK) as browser:
        from conftest import Account

        account = Account(browser, "agent@example.test")
        account.approve("M15")
        account.monitor("M15")
        account.opt_in("SIGNAL_ELIGIBLE", "EXECUTION_FILLED")
        account.arm_execution()
        issued = account.post("/agents/enroll", {"label": "test-host"}).json()
        token = Backend(served, device=device_fingerprint()).redeem(
            issued["enrollment_code"]
        )
        yield served, account, token["agent_token"]


def test_this_host_has_a_stable_derived_fingerprint(monkeypatch):
    monkeypatch.delenv("VSIGNAL_AGENT_DEVICE", raising=False)
    first = device_fingerprint()
    assert first == device_fingerprint()
    assert first.startswith("vsignal-") and 16 <= len(first) <= 128
    # And an operator may name one instead.
    monkeypatch.setenv("VSIGNAL_AGENT_DEVICE", "device-named-0123456789")
    assert device_fingerprint() == "device-named-0123456789"


def test_the_backend_must_be_an_http_url():
    with pytest.raises(AgentError):
        Backend("file:///etc/passwd")
    with pytest.raises(AgentError):
        Backend("127.0.0.1:8000")


def test_the_agent_observes_a_candle_end_to_end_over_real_http(enrolled):
    base, account, token = enrolled
    pipeline = Pipeline(
        Backend(base, token=token, device=device_fingerprint()), SyntheticCapture()
    )
    # The deployment has to say, itself, that it is the synthetic demo.
    pipeline.confirm_deployment()
    answer = pipeline("M15", datetime.now(UTC))
    assert answer["verification"] == "VERIFIED"
    assert answer["direction"] in ("BUY", "SELL")
    assert answer["execution"] == "RAN"

    dashboard = account.dashboard()
    assert dashboard["monitoring"]["M15"]["state"] == "RUNNING"
    assert dashboard["monitoring"]["M15"]["counts"]["verified"] == 1
    assert [row for row in dashboard["execution"]["orders"] if row["status"] == "OPEN"]
    assert {alert["kind"] for alert in dashboard["alerts"]["recent"]} == {
        "SIGNAL_ELIGIBLE", "EXECUTION_FILLED",
    }


def test_the_agent_reports_its_loop_state_and_the_website_can_read_it(enrolled):
    base, account, token = enrolled
    pipeline = Pipeline(
        Backend(base, token=token, device=device_fingerprint()), SyntheticCapture()
    )
    pipeline.observer(
        {"health": RUNNING, "reason": "", "heartbeat_utc": datetime.now(UTC).isoformat(),
         "timeframes": {"M15": {"health": RUNNING}}, "timeframes_monitored": ["M15"]}
    )
    agents = account.get("/agents").json()["agents"]
    assert len(agents) == 1
    assert agents[0]["state"] == "LIVE"
    assert agents[0]["last_status"] == RUNNING
    # The report landed in this account's own workspace, and nowhere else.
    from app.platform.identity import Store
    from app.platform.workspace import Workspace

    store = Store(config.database())
    principal = store.session_principal(account.session, datetime.now(UTC))
    assert principal is not None
    written = Workspace.of(principal).scheduler_state_path()
    assert written.exists()
    assert RUNNING in written.read_text()


def test_a_revoked_agent_is_refused_by_the_loop_rather_than_retried(enrolled):
    base, account, token = enrolled
    pipeline = Pipeline(
        Backend(base, token=token, device=device_fingerprint()), SyntheticCapture()
    )
    agent_id = account.get("/agents").json()["agents"][0]["agent_id"]
    assert account.post("/agents/revoke", {"agent_id": agent_id}).status_code == 200
    with pytest.raises(CycleUnavailable) as refused:
        pipeline.confirm_deployment()
    assert refused.value.reason == "NOT_AUTHORIZED"


def test_monitoring_switched_off_refuses_the_cycle_without_a_capture(enrolled):
    base, account, token = enrolled
    pipeline = Pipeline(
        Backend(base, token=token, device=device_fingerprint()), SyntheticCapture()
    )
    account.monitor("M15", enabled=False)
    with pytest.raises(CycleUnavailable) as refused:
        pipeline("M15", datetime.now(UTC))
    assert refused.value.reason == "MONITORING_OFF"


def test_an_unreachable_backend_settles_nothing_and_is_unavailability(monkeypatch):
    monkeypatch.setenv("VSIGNAL_AGENT_DEVICE", "device-agent-test-0123456789")
    pipeline = Pipeline(
        Backend(f"http://127.0.0.1:{_free_port()}", token="t" * 40,
                device=device_fingerprint()),
        SyntheticCapture(),
    )
    with pytest.raises(CycleUnavailable) as refused:
        pipeline.confirm_deployment()
    assert refused.value.reason == "BACKEND_UNAVAILABLE"


def test_a_real_deployment_is_refused_by_an_agent_with_a_synthetic_capture(
    enrolled, monkeypatch
):
    base, _account, token = enrolled
    monkeypatch.delenv(config.SYNTHETIC_ENV, raising=False)
    pipeline = Pipeline(
        Backend(base, token=token, device=device_fingerprint()), SyntheticCapture()
    )
    with pytest.raises(CycleUnavailable) as refused:
        pipeline.confirm_deployment()
    assert refused.value.reason == "BACKEND_NOT_SYNTHETIC"


def test_the_loop_runs_bounded_ticks_and_records_a_verified_cycle(
    enrolled, monkeypatch, tmp_path: Path
):
    base, account, token = enrolled
    monkeypatch.setenv("VSIGNAL_AGENT_TOKEN", token)
    state = tmp_path / "agent.json"
    code = main(
        [
            "--backend", base, "run", "--state", str(state),
            "--timeframe", "M15", "--synthetic-capture",
            "--grace-seconds", "0", "--tick-seconds", "1", "--ticks", "1",
        ]
    )
    assert code == 0
    document = State(state, ("M15",)).document
    frame = document["timeframes"]["M15"]
    assert frame["last_outcome"] == "VERIFIED"
    assert frame["cycles_recorded"] == 1
    # A bounded run ends by stopping, and the last thing it writes says so.
    assert document["health"] == "STOPPED"
    assert account.dashboard()["monitoring"]["M15"]["counts"]["verified"] == 1
    assert [
        row for row in account.dashboard()["execution"]["orders"]
        if row["status"] == "OPEN"
    ]


def test_a_second_bounded_run_over_the_same_candle_adds_no_second_entry(
    enrolled, monkeypatch, tmp_path: Path
):
    base, account, token = enrolled
    monkeypatch.setenv("VSIGNAL_AGENT_TOKEN", token)
    state = tmp_path / "agent.json"
    arguments = [
        "--backend", base, "run", "--state", str(state),
        "--timeframe", "M15", "--synthetic-capture",
        "--grace-seconds", "0", "--tick-seconds", "1", "--ticks", "1",
    ]
    assert main(arguments) == 0
    # The same candle, a restarted process: the durable claim is what remembers.
    assert main(arguments) == 0
    opened = [
        row for row in account.dashboard()["execution"]["orders"]
        if row["status"] == "OPEN"
    ]
    assert len(opened) == 1


def test_the_agent_has_no_real_capture_mode(tmp_path: Path, capsys):
    code = main(["run", "--state", str(tmp_path / "agent.json"), "--timeframe", "M15"])
    assert code == 2
    printed = capsys.readouterr().out
    assert "unavailable" in printed
    assert "real evidence transport stays" in printed


def test_the_run_refuses_without_a_token_in_the_environment(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("VSIGNAL_AGENT_TOKEN", raising=False)
    with pytest.raises(AgentError, match="VSIGNAL_AGENT_TOKEN"):
        main(
            [
                "run", "--state", str(tmp_path / "agent.json"),
                "--timeframe", "M15", "--synthetic-capture",
            ]
        )


def test_the_loop_refuses_at_startup_when_this_host_cannot_build_a_capture(
    monkeypatch, tmp_path: Path, capsys
):
    """The flag says what the run is; the engine's guard has to agree here."""
    monkeypatch.delenv(config.SYNTHETIC_ENV, raising=False)
    monkeypatch.setenv("VSIGNAL_AGENT_TOKEN", "t" * 48)
    code = main(
        [
            "--backend", "http://127.0.0.1:1", "run",
            "--state", str(tmp_path / "agent.json"),
            "--timeframe", "M15", "--synthetic-capture", "--ticks", "1",
        ]
    )
    assert code == 2
    printed = json.loads(capsys.readouterr().out.strip())
    assert printed["reason"] == "SYNTHETIC_CAPTURE_REFUSED"
    assert config.SYNTHETIC_ENV in printed["detail"]
    # Nothing was written: no state file, no request, no capture.
    assert not (tmp_path / "agent.json").exists()
