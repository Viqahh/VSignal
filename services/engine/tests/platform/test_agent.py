"""The agent, driven against a real backend over real HTTP, with no browser open.

Acceptance criteria 1, 2, 3 and 5's precondition: monitoring that does not
depend on a browser. A loopback HTTP server runs the engine in this process;
the agent speaks to it exactly as it would to a deployment, and the loop it
uses is the accepted G8A/G8B scheduler, not a copy of one.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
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


def test_broker_history_multiwindow_account_journey_over_http(served, monkeypatch, tmp_path):
    """Broker history and separately approved paper entries cross real HTTP."""
    from app import local_gold_cycle as cycle_module
    from app import local_gold_broker as broker_module
    from app.api import local_gold as gold_api
    from app.api import platform as platform_api
    from app.platform import pipeline as pipeline_module
    from app.local_gold import period
    from app.platform.identity import Store
    from app.platform.demo_bridge import BrokerFirstExecutionApproval, DemoApproval
    from app.platform.workspace import Workspace
    from mt5 import local_gold_bridge as bridge_module
    from mt5 import vsignal_agent as agent_module
    from mt5.local_gold_bridge import CHALLENGE_FILES, SNAPSHOT_PREFIX, window_open
    from mt5.vsignal_agent import Mt5FileCapture
    from mt5.account_export import broker_snapshot, observe as observe_account
    from tests.local_gold.test_broker_only import bar_price
    from tests.local_gold.test_complete_journey import approved
    from tests.platform.test_demo_bridge import state as demo_state
    from decimal import Decimal

    clock = {"now": datetime(2026, 11, 19, 12, 0, 5, tzinfo=UTC)}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"]

    monkeypatch.setattr(platform_api, "_now", lambda: clock["now"])
    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(cycle_module, "datetime", Clock)
    monkeypatch.setattr(bridge_module, "datetime", Clock)
    monkeypatch.setattr(broker_module, "datetime", Clock)
    monkeypatch.setattr(agent_module, "datetime", Clock)
    monkeypatch.setattr(pipeline_module, "datetime", Clock)
    monkeypatch.delenv(config.SYNTHETIC_ENV)
    monkeypatch.setenv("VSIGNAL_PLATFORM_MARKET_DATA", "BROKER")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")

    with TestClient(app, base_url="http://127.0.0.1", client=LOOPBACK) as browser:
        from conftest import Account

        account = Account(browser, "broker@example.test")
        other = Account(browser, "other-broker@example.test")
        principal = Store(config.database()).session_principal(account.session, clock["now"])
        assert principal is not None
        workspace = Workspace.of(principal)
        for timeframe in ("M15", "H1"):
            policy = approved(timeframe).model_copy(update={
                "valid_from_utc": clock["now"] - timedelta(hours=1),
                "valid_until_utc": clock["now"] + timedelta(hours=4),
            })
            workspace.policy_path(timeframe).write_text(policy.model_dump_json())
            account.monitor(timeframe)
        account.post("/exec/connect", {"kind": "MT5_LOCAL"})
        account.post("/exec/kill", {"engaged": True})
        account.enroll_agent()
        backend = Backend(served, token=account.agent_token or "", device=account.device)
        assert backend.heartbeat("RUNNING")["market_data"] == "BROKER"
        account_file = tmp_path / "account.txt"
        account_file.write_bytes((Path(__file__).resolve().parents[4]
            / "tests/mt5/fixtures/monex_account_2026-11-10_redacted.txt").read_bytes())
        os.utime(account_file, (clock["now"].timestamp(), clock["now"].timestamp()))
        snapshot = broker_snapshot(observe_account(account_file, now=clock["now"]))
        assert backend.account_readonly(snapshot)["state"] == "READ_ONLY_OBSERVED"
        assert account.dashboard()["execution"]["account"]["balance"] == snapshot["balance"]
        assert other.dashboard()["execution"]["account"] is None
        terminal = tmp_path / "terminal"
        terminal.mkdir()
        file_capture = Mt5FileCapture(terminal, timeout_seconds=2)
        fixture = (Path(__file__).resolve().parents[4]
                   / "tests/mt5/fixtures/monex_2026-10-29_redacted.txt").read_text()
        header, *fixture_lines = fixture.splitlines()
        base_fields = dict(line.split("=", 1) for line in fixture_lines)

        def capture(timeframe: str, boundary: datetime, fault: str = "") -> dict:
            bar = boundary - period(timeframe)
            step = period(timeframe)
            rows = []
            for index in range(200, 0, -1):
                opened = bar - step * (index - 1)
                if opened.weekday() < 5 and opened.hour >= 1:
                    price = bar_price(opened)
                    rows.append((opened, price))
            rows = rows[-70:]
            if fault == "gap":
                rows.pop(-4)
            elif fault == "mismatch":
                opened, price = rows[-1]
                rows[-1] = (opened, price + 1)
            elif fault == "unfinished":
                rows.append((boundary, bar_price(boundary)))
            history = "".join(
                f"{opened:%Y.%m.%d %H:%M:%S}\t{price}\t{price + 3}\t"
                f"{price - 1}\t{price + 2}\n" for opened, price in rows
            )
            challenge = backend.challenge(timeframe)["challenge"]
            issued = clock["now"]
            tick = int((issued + timedelta(milliseconds=100)).timestamp() * 1000)
            price = bar_price(bar)
            sessions = {day: [[3660, 86340]] for day in (
                "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"
            )}
            fields = {f"session.{day}.0": "3660,86340" for day in sessions}
            for frame in ("M15", "H1"):
                frame_boundary = window_open(boundary, frame)
                frame_bar = frame_boundary - period(frame)
                frame_price = bar_price(frame_bar)
                fields.update({
                    f"{frame}.closed_open_server": frame_bar.strftime("%Y.%m.%d %H:%M:%S"),
                    f"{frame}.running_open_server": frame_boundary.strftime("%Y.%m.%d %H:%M:%S"),
                    f"{frame}.open": str(frame_price),
                    f"{frame}.high": str(frame_price + 3),
                    f"{frame}.low": str(frame_price - 1),
                    f"{frame}.close": str(frame_price + 2),
                })
            fields.update({
                "observed_timeframe": timeframe,
                "tick_time_server": (issued + timedelta(milliseconds=100)).strftime("%Y.%m.%d %H:%M:%S"),
                "bid": str(price), "ask": str(price + 1),
            })

            def publish():
                challenge_path = terminal / CHALLENGE_FILES[timeframe]
                deadline = time.monotonic() + 2
                while not challenge_path.exists() and time.monotonic() < deadline:
                    time.sleep(0.001)
                assert challenge_path.read_text() == challenge
                part = terminal / f"{timeframe}.history.part"
                part.write_text(history)
                part.replace(terminal / (
                    "VSignal_MT5_2A_history.csv" if timeframe == "M15"
                    else "VSignal_MT5_2A_H1_history.csv"
                ))
                snapshot = terminal / f"{SNAPSHOT_PREFIX[timeframe]}{tick}.txt"
                part = terminal / f"{timeframe}.snapshot.part"
                document = {**base_fields, **fields,
                            "tick_time_msc_raw": str(tick), "capture_challenge": challenge}
                part.write_text(header + "\n" + "\n".join(
                    f"{key}={value}" for key, value in document.items()
                ) + "\n")
                part.replace(snapshot)
                os.utime(snapshot, (issued.timestamp(), issued.timestamp()))
                clock["now"] = issued + timedelta(milliseconds=300)

            worker = threading.Thread(target=publish)
            worker.start()
            try:
                capture_bytes = file_capture(timeframe, challenge)
            finally:
                worker.join(timeout=2)
            witnessed = json.loads(capture_bytes)
            before = datetime.fromisoformat(witnessed["host_observed_before_utc"])
            after = datetime.fromisoformat(witnessed["host_observed_after_utc"])
            assert 0 < (after - before).total_seconds() <= 120
            assert (boundary - bar).total_seconds() == (900 if timeframe == "M15" else 3600)
            return backend.observe(timeframe, capture_bytes, file_capture.history(timeframe))

        for index in range(9):
            boundary = datetime(2026, 11, 19, 12, tzinfo=UTC) + timedelta(minutes=15 * index)
            clock["now"] = boundary + timedelta(seconds=5)
            m15 = capture("M15", boundary, "mismatch" if index == 0 else "gap" if index == 1 else "")
            if index == 0:
                assert m15["state"] == "HISTORY_REFUSED"
                assert workspace.journal("M15").source_invalid()
                assert account.post("/check-now?timeframe=M15", {}).status_code == 409
            else:
                assert m15["state"] == "OBSERVED", m15
                assert m15["history"]["bars_read"] >= 60
                assert not workspace.journal("M15").source_invalid()
                if index == 1:
                    assert m15["decision"]["verification"] == "UNAVAILABLE"
                else:
                    assert m15["decision"]["verification"] == "BROKER_VERIFIED", m15["decision"]
                    assert m15["cycle"]["verification"] == "BROKER_VERIFIED"
                    assert m15["execution"]["state"] == "MONITORING_ONLY"
            if index % 4 == 0:
                h1 = capture("H1", boundary, "unfinished" if index == 0 else "")
                if index == 0:
                    assert h1["state"] == "HISTORY_REFUSED"
                else:
                    assert h1["state"] == "OBSERVED", h1
                    assert h1["cycle"]["verification"] == "BROKER_VERIFIED"
                    assert h1["execution"]["state"] == "MONITORING_ONLY"
            if index == 2:
                checked = account.post("/check-now?timeframe=M15", {})
                assert checked.status_code == 200, checked.text
                assert checked.json()["monitoring"]["M15"]["decision"]["verification"] == "BROKER_VERIFIED"
                # A restarted host cannot claim a second cycle for the same bar.
                file_capture = Mt5FileCapture(terminal, timeout_seconds=2)
                assert account.dashboard()["monitoring"]["M15"]["counts"]["verified"] == 1

        own = account.dashboard()
        assert own["monitoring"]["M15"]["counts"]["verified"] == 7
        assert own["monitoring"]["H1"]["counts"]["verified"] == 2
        assert own["execution"]["kill_switch"] is True
        assert own["execution"]["orders"] == []
        assert other.dashboard()["monitoring"]["M15"]["cycles"] == []
        assert other.post("/check-now?timeframe=M15", {}).status_code == 409
        assert browser.get("/api/local/gold").status_code == 404

        base = DemoApproval(
            user_id=workspace.user_id, device_id=account.device,
            account_binding="a" * 32, server="Monex-Demo", symbol="XAUUSD.m",
            broker_utc_offset_seconds=7200, review_id="phase3-offline-demo",
            valid_until_utc=clock["now"] + timedelta(hours=2),
            max_lot=Decimal("0.10"),
            max_deviation_points=20, max_spread=Decimal("0.30"),
        )
        workspace.demo_approval_path().write_text(base.model_dump_json())
        execution_approval = BrokerFirstExecutionApproval(
            user_id=workspace.user_id, device_id=account.device,
            account_masked="****123", server="Monex-Demo", symbol="XAUUSD.m",
            timeframes=("M15", "H1"), target="SIMULATED",
            review_id="phase3-offline-execution",
            valid_from_utc=clock["now"] - timedelta(minutes=1),
            valid_until_utc=clock["now"] + timedelta(hours=2),
            max_lot=Decimal("0.10"), max_concurrent=2,
        )
        workspace.broker_first_execution_path().write_text(
            execution_approval.model_dump_json()
        )
        for index in range(9, 13):
            boundary = datetime(2026, 11, 19, 12, tzinfo=UTC) + timedelta(minutes=15 * index)
            clock["now"] = boundary + timedelta(seconds=5)
            backend.heartbeat("RUNNING")
            published = browser.post(
                "/api/platform/agent/demo/state", json=demo_state(clock["now"]),
                headers=account.agent_headers(),
            )
            assert published.status_code == 200, published.text
            if index == 11:
                account.post("/exec/kill", {"engaged": False})
                configured = account.post("/exec/settings", {
                    "mode": "SIMULATED", "auto_execute": False,
                    "auto_timeframes": ["M15", "H1"], "lot_mode": "MANUAL",
                    "manual_lot": "0.01", "max_trades_per_day": 4,
                    "max_concurrent": 2,
                })
                assert configured.status_code == 200, configured.text
                assert account.post("/exec/control", {"action": "START"}).status_code == 200
            if index == 12:
                h1 = capture("H1", boundary)
                assert h1["cycle"]["verification"] == "BROKER_VERIFIED"
                assert h1["execution"]["timeframes"]["H1"]["outcome"] == "OPEN", h1
            m15 = capture("M15", boundary)
            assert m15["cycle"]["verification"] == "BROKER_VERIFIED"
            if index == 11:
                assert m15["execution"]["timeframes"]["M15"]["outcome"] == "OPEN", m15
        opened = [row for row in account.dashboard()["execution"]["orders"]
                  if row["status"] == "OPEN"]
        assert {row["timeframe"] for row in opened} == {"M15", "H1"}
        assert len(opened) == 2
        assert all(row["sl"] and row["tp"] for row in opened)
        assert other.dashboard()["execution"]["orders"] == []
        assert account.post("/exec/control", {"action": "PAUSE"}).status_code == 200
        assert account.post("/exec/control", {"action": "STOP"}).status_code == 200
        if os.environ.get("VSIGNAL_FULL_BROWSER_UAT") == "1":
            web = Path(__file__).resolve().parents[4] / "apps/web"
            assert (web / ".next/BUILD_ID").is_file(), "build Next.js before browser UAT"
            port = _free_port()
            server = subprocess.Popen(
                [str(web / "node_modules/.bin/next"), "start", "-p", str(port)],
                cwd=web, env={**os.environ, "VSIGNAL_PLATFORM_ENABLED": "true",
                              "VSIGNAL_ENGINE_BASE_URL": served},
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            try:
                from urllib.request import urlopen

                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    try:
                        with urlopen(f"http://127.0.0.1:{port}/gold", timeout=1):
                            break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise AssertionError("Next.js did not start")
                script = """
const { chromium, expect } = require('@playwright/test');
(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    await page.goto(`http://127.0.0.1:${process.env.BROWSER_PORT}/account`);
    await page.locator('input[type=email]').fill('broker@example.test');
    await page.locator('input[type=password]').fill('correct-horse-battery');
    await page.getByRole('button', {name: 'Masuk', exact: true}).click();
    await expect(page.getByRole('heading', {name: 'Akun VSignal'})).toBeVisible();
    await page.goto(`http://127.0.0.1:${process.env.BROWSER_PORT}/gold`);
    await expect(page.getByRole('heading', {name: 'Ruang Kerja Emas'})).toBeVisible();
    await expect(page.getByText('BROKER_VERIFIED').first()).toBeVisible();
    await expect(page.getByRole('table', {name: 'Siklus pemantauan tercatat'})).toBeVisible();
    await page.getByRole('button', {name: 'Periksa sekarang'}).click();
    await expect(page.getByText('M15 diperiksa ulang.')).toBeVisible();
    await page.getByRole('button', {name: 'H1', exact: true}).first().click();
    await expect(page.getByText('BROKER_VERIFIED').first()).toBeVisible();
    await page.goto(`http://127.0.0.1:${process.env.BROWSER_PORT}/gold/local`);
    await expect(page.getByText('404')).toBeVisible();
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
"""
                subprocess.run(["node", "-e", script], cwd=web, check=True,
                               env={**os.environ, "BROWSER_PORT": str(port)}, timeout=40)
            finally:
                server.terminate()
                server.wait(timeout=10)
        clock["now"] += timedelta(hours=4)
        assert account.dashboard()["monitoring"]["M15"]["state"] == "BLOCKED"
        account.monitor("M15", enabled=False)
        account.monitor("H1", enabled=False)
        # An expired authorization outranks the switch (8acf51d): still BLOCKED.
        stopped = account.dashboard()["monitoring"]["M15"]
        assert stopped["state"] == "BLOCKED" and stopped["enabled"] is False
        agent_id = account.get("/agents").json()["agents"][0]["agent_id"]
        assert account.post("/agents/revoke", {"agent_id": agent_id}).status_code == 200
        with pytest.raises(CycleUnavailable):
            backend.challenge("M15")
