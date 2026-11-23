"""MT5_BROKER: the scheduler cycles real broker-only evidence, and only that.

The journal here holds genuine broker captures -- the same `BrokerEvidence`
rows a capture writes, one per completed candle -- and the engine decides from
them alone, with no provider reachable. The verdict is `BROKER_VERIFIED`, which
in this mode is a recorded monitoring cycle and in no mode is execution.

The scheduler's own HTTP code is what runs: `CycleClient` builds the identity
read and the cycle request, and an opener routes them into the in-process ASGI
app instead of a socket. Nothing is faked above that line, so what is tested is
the real refusal order, the real per-bar claim and the real status view.

Offline: in-process app, no terminal, no provider, no order, no notification.
"""

from __future__ import annotations

import io
import json
from datetime import timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request

import pytest
from fastapi.testclient import TestClient
from mt5.local_gold_bridge import Bounds
from mt5.local_gold_scheduler import (
    BACKEND_NOT_BROKER_ONLY,
    BLOCKED,
    BOUNDS_EXHAUSTED,
    BROKER_SOURCE_INVALID,
    MODE_MT5_BROKER,
    MODE_SYNTHETIC,
    RUNNING,
    SESSION_NOT_RUNNING,
    CycleClient,
    Limits,
    Scheduler,
    SchedulerError,
    State,
)

from app.local_gold import Journal, completed_bar
from app.local_gold_auto import candidate
from tests.local_gold.test_broker_monitoring_session import (
    OWNER,
    broker_only,
    client,
    decided,
)
from tests.local_gold.test_local_gold import NOW, alert_policy

BASE = "http://127.0.0.1:8000/api/local/gold"
BOUNDS = Bounds(
    max_consecutive_mismatches=3, max_missed_bars=2, max_provider_calls_per_day=1
)


class Answer:
    """What `urlopen` returns, over an ASGI response."""

    def __init__(self, status: int, body: bytes):
        self.status = status
        self._body = body

    def read(self, _limit: int = 0) -> bytes:
        return self._body

    def __enter__(self) -> Answer:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


def loopback(local: TestClient):
    """Route the scheduler's own urllib requests into the in-process app."""

    def opener(request: Request, timeout: float | None = None) -> Answer:
        path = request.full_url[len("http://127.0.0.1:8000"):]
        headers = dict(request.headers)
        if request.method == "GET":
            response = local.get(path, headers=headers)
        else:
            response = local.post(path, content=request.data, headers=headers)
        if response.status_code >= 400:
            raise HTTPError(
                request.full_url, response.status_code, "", {},  # type: ignore[arg-type]
                io.BytesIO(response.content),
            )
        return Answer(response.status_code, response.content)

    return opener


def policy_file(tmp_path: Path, *, broker: bool = True) -> Path:
    """An approved-policy file as the scheduler reads it: window and approvals.

    Synthetic identifiers. The engine validates the policy it enforces; this
    file is what decides whether the scheduler runs at all.
    """
    document = {
        "approval_id": "SYNTHETIC-ONLY",
        "timeframe": "M15",
        "valid_from_utc": (NOW - timedelta(hours=1)).isoformat(),
        "valid_until_utc": (NOW + timedelta(hours=1)).isoformat(),
    }
    if broker:
        document.update({
            "utc_dst_proof_id": "SYNTHETIC-ONLY",
            "source_rights_id": "SYNTHETIC-ONLY",
            "host_clock_proof_id": "SYNTHETIC-ONLY",
            "max_host_clock_drift_seconds": "2",
        })
    path = tmp_path / f"policy-{'broker' if broker else 'bare'}.json"
    path.write_text(json.dumps(document))
    return path


def scheduler(
    local: TestClient, tmp_path: Path, *, bounds: Bounds | None = BOUNDS, broker: bool = True
) -> Scheduler:
    engine = CycleClient(BASE, owner_token="o" * 32, opener=loopback(local))
    return Scheduler(
        State(tmp_path / "scheduler.json", ("M15",)),
        ("M15",),
        cycle=engine,
        confirm_backend=engine.confirm_broker_only,
        policies={"M15": policy_file(tmp_path, broker=broker)},
        mode=MODE_MT5_BROKER,
        bounds=bounds,
        # The boundary grace would otherwise put the candle's cycle after the
        # frozen clock; nothing here depends on wall-clock timing.
        limits=Limits(grace_seconds=0),
        clock=lambda: NOW,
        # Mirrors the clock, so the drift gate sees no drift of its own making.
        monotonic=lambda: NOW.timestamp(),
        sleep=lambda _seconds: None,
    )


def monitoring(monkeypatch, tmp_path: Path) -> tuple[Journal, TestClient]:
    """A running broker-only monitoring session: real evidence, real Start."""
    journal = broker_only(monkeypatch, tmp_path)
    decided(journal)
    local = client()
    assert local.post("/api/local/gold/start", headers=OWNER).status_code == 200
    return journal, local


def test_a_broker_only_candle_is_cycled_and_reaches_the_status_view(monkeypatch, tmp_path):
    journal, local = monitoring(monkeypatch, tmp_path)
    bar = completed_bar(NOW, "M15")

    outcome = scheduler(local, tmp_path).tick()

    frame = outcome["M15"]
    assert frame["action"] == "CYCLED", frame
    assert frame["verification"] == "BROKER_VERIFIED"
    assert frame["bar_utc"] == bar.isoformat()
    # What the page reads: the cycle is there, and it is still not executable.
    view = local.get("/api/local/gold", headers=OWNER).json()
    assert view["running"] is True
    assert view["trade_eligible"] is False
    assert view["monitor"]["last_processed_bar_utc"] == bar.isoformat()
    assert len(view["cycles"]) == 1
    assert view["cycles"][0]["verification"] == "BROKER_VERIFIED"
    # Monitoring only, proven where execution would start: no candidate bar.
    assert candidate(journal, "M15", NOW, alert_policy())[0] is None
    # The alert stage is reached and refuses: suppressed, never reserved, and
    # delivery disabled. `RESERVED_DISABLED` is what an eligible alert looks
    # like, and a broker-only verdict never gets there.
    assert view["cycles"][0]["alert"] == "SUPPRESSED"
    assert view["delivery"] == "DISABLED"


def test_the_same_candle_is_never_cycled_twice(monkeypatch, tmp_path):
    _journal, local = monitoring(monkeypatch, tmp_path)
    loop = scheduler(local, tmp_path)

    first = loop.tick()["M15"]
    second = loop.tick()["M15"]

    assert first["action"] == "CYCLED"
    assert second["action"] == "SKIPPED"
    assert second["reason"] == "BAR_ALREADY_HANDLED"
    assert len(local.get("/api/local/gold", headers=OWNER).json()["cycles"]) == 1
    assert loop.state.document["timeframes"]["M15"]["cycles_recorded"] == 1
    assert loop.state.document["timeframes"]["M15"]["health"] == RUNNING


def test_a_stopped_session_is_refused_before_any_cycle(monkeypatch, tmp_path):
    """Stop ends the cycling: the scheduler reads the session, never assumes it."""
    _journal, local = monitoring(monkeypatch, tmp_path)
    assert local.post("/api/local/gold/stop", headers=OWNER).status_code == 200

    frame = scheduler(local, tmp_path).tick()["M15"]

    assert frame["reason"] == SESSION_NOT_RUNNING
    assert frame["action"] == BLOCKED
    assert local.get("/api/local/gold", headers=OWNER).json()["cycles"] == []


def test_a_revoked_owner_token_is_a_refusal_and_not_an_outage(monkeypatch, tmp_path):
    _journal, local = monitoring(monkeypatch, tmp_path)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "z" * 32)

    frame = scheduler(local, tmp_path).tick()["M15"]

    # 401 is the backend answering about this run, so it stays blocked.
    assert frame["reason"] == BACKEND_NOT_BROKER_ONLY
    assert frame["action"] == BLOCKED


def test_an_invalidated_broker_source_stops_the_cycling(monkeypatch, tmp_path):
    journal, local = monitoring(monkeypatch, tmp_path)
    journal.invalidate_source()

    frame = scheduler(local, tmp_path).tick()["M15"]

    assert frame["reason"] == BROKER_SOURCE_INVALID
    assert local.get("/api/local/gold", headers=OWNER).json()["cycles"] == []


def test_an_owner_bound_reached_blocks_the_timeframe(monkeypatch, tmp_path):
    """D5 is enforced, not recorded: a spent bound asks for no further cycle."""
    _journal, local = monitoring(monkeypatch, tmp_path)
    loop = scheduler(local, tmp_path)
    spent = loop.state.document["timeframes"]["M15"]
    spent["missed_bars"] = BOUNDS.max_missed_bars
    # Spent inside the session this approval opened, not carried from another.
    spent["session_approval_id"] = "SYNTHETIC-ONLY"

    frame = loop.tick()["M15"]

    assert frame["action"] == BLOCKED
    assert frame["reason"] == BOUNDS_EXHAUSTED
    assert local.get("/api/local/gold", headers=OWNER).json()["cycles"] == []


def test_broker_mode_refuses_a_policy_that_names_no_broker_approvals(monkeypatch, tmp_path):
    _journal, local = monitoring(monkeypatch, tmp_path)

    frame = scheduler(local, tmp_path, broker=False).tick()["M15"]

    assert frame["reason"] == "POLICY_NOT_BROKER_ONLY"
    assert local.get("/api/local/gold", headers=OWNER).json()["cycles"] == []


def test_broker_mode_without_approved_bounds_does_not_exist(monkeypatch, tmp_path):
    _journal, local = monitoring(monkeypatch, tmp_path)
    with pytest.raises(SchedulerError, match="monitoring bounds"):
        scheduler(local, tmp_path, bounds=None)


def test_synthetic_mode_never_records_a_broker_only_verdict(monkeypatch, tmp_path):
    """The widened tuple belongs to MT5_BROKER and to nothing else."""
    _journal, local = monitoring(monkeypatch, tmp_path)
    engine = CycleClient(BASE, owner_token="o" * 32, opener=loopback(local))
    loop = Scheduler(
        State(tmp_path / "synthetic.json", ("M15",)),
        ("M15",),
        cycle=engine,
        # The backend is not interrogated here: what is under test is what a
        # synthetic-mode run does with a `BROKER_VERIFIED` answer.
        confirm_backend=lambda _timeframe: None,
        policies={"M15": policy_file(tmp_path, broker=False)},
        mode=MODE_SYNTHETIC,
        limits=Limits(grace_seconds=0),
        clock=lambda: NOW,
        monotonic=lambda: NOW.timestamp(),
        sleep=lambda _seconds: None,
    )

    frame = loop.tick()["M15"]

    assert frame["verification"] == "BROKER_VERIFIED"
    # Cycled, because the engine was asked -- but never counted as healthy.
    assert loop.state.document["timeframes"]["M15"]["cycles_recorded"] == 0
    assert loop.state.document["timeframes"]["M15"]["health"] != RUNNING
