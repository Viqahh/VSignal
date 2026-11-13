"""Offline G2 file capture checks. No terminal, provider, or broker calls."""

import json
import importlib
import threading
import time
from pathlib import Path

import pytest
from mt5.local_gold_bridge import CHALLENGE_FILES, SNAPSHOT_PREFIX
from mt5.vsignal_agent import Mt5FileCapture, Pipeline, main

FIXTURE = Path(__file__).resolve().parents[4] / "tests/mt5/fixtures/monex_2026-10-29_redacted.txt"


@pytest.mark.parametrize("timeframe", ("M15", "H1"))
def test_g2_capture_is_bound_to_its_own_timeframe_and_challenge(tmp_path: Path, timeframe: str):
    challenge = "a" * 32

    def publish() -> None:
        path = tmp_path / CHALLENGE_FILES[timeframe]
        until = time.monotonic() + 2
        while not path.exists() and time.monotonic() < until:
            time.sleep(0.01)
        assert path.read_text() == challenge
        text = FIXTURE.read_text().rstrip() + f"\ncapture_challenge={challenge}\n"
        if timeframe == "H1":
            text += "observed_timeframe=H1\n"
        (tmp_path / f"{SNAPSHOT_PREFIX[timeframe]}1793271029990.txt").write_text(text)

    worker = threading.Thread(target=publish)
    worker.start()
    try:
        result = json.loads(Mt5FileCapture(tmp_path, timeout_seconds=2)(timeframe, challenge))
    finally:
        worker.join(timeout=2)
    assert result["timeframe"] == timeframe
    assert result["capture_challenge"] == challenge
    assert result["host_monotonic_elapsed_ns"] > 0
    assert "terminal_capture_utc" not in result
    assert not (tmp_path / CHALLENGE_FILES[timeframe]).exists()
    assert not (tmp_path / CHALLENGE_FILES["H1" if timeframe == "M15" else "M15"]).exists()


def test_real_capture_cli_stays_disabled_before_approval(tmp_path: Path, capsys):
    state = tmp_path / "state.json"
    assert main(["run", "--state", str(state), "--mt5-files", str(tmp_path)]) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "REAL_CAPTURE_NOT_AUTHORIZED"
    assert not state.exists()


def test_demo_bridge_requires_separate_readonly_account_gate(tmp_path: Path, capsys, monkeypatch):
    import mt5.vsignal_agent as agent

    monkeypatch.setattr(agent, "REAL_CAPTURE_AUTHORIZED", True)
    monkeypatch.setattr(agent, "REAL_ACCOUNT_EXPORT_AUTHORIZED", False)
    assert main(["run", "--state", str(tmp_path / "state.json"),
                 "--mt5-files", str(tmp_path), "--demo-bridge"]) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "DEMO_BRIDGE_NOT_AUTHORIZED"

    monkeypatch.setenv("VSIGNAL_MT5_ACCOUNT_UAT", "LOCAL_READ_ONLY")
    assert importlib.reload(agent).REAL_ACCOUNT_EXPORT_AUTHORIZED
    monkeypatch.setenv("VSIGNAL_MT5_ACCOUNT_UAT", "")
    assert not importlib.reload(agent).REAL_ACCOUNT_EXPORT_AUTHORIZED


def test_agent_records_readonly_capture_without_a_decision():
    class Backend:
        def challenge(self, timeframe):
            return {"challenge": "a" * 32}

        def observe(self, timeframe, capture):
            assert timeframe == "M15" and capture == b"broker-candle"
            return {"state": "CAPTURED_UNVERIFIED", "closed_open_server": "2026-11-12T12:00:00"}

    result = Pipeline(Backend(), lambda timeframe, challenge: b"broker-candle")(
        "M15", None,
    )
    assert result == {
        "verification": "UNVERIFIED", "direction": None,
        "bar_open_utc": None, "execution": None,
    }
