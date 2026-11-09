"""MVP2-B2 W1/W2: the runner against the engine's own handlers, not a stub.

The HTTP stub in `tests/mt5` answers `VERIFIED` because it is a transport
fixture; production does not. These tests drive the real `/challenge`,
`/evidence`, `/failure` and `/cycle` handlers through the repository's
synthetic demo app, so what the runner does with a real verdict is checked
against the real thing.

Offline throughout: the demo app's gateway is the synthetic one, so no
provider, broker, terminal or network call happens here — every request goes
through the in-process ASGI transport, and the runner's own `Backend` is never
used, because in W1 it sends nothing at all.
"""

from __future__ import annotations

import os
import sys
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.local_gold import ApprovedPolicy, completed_bar
from tests.local_gold import demo_server

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:  # the runner lives beside the bridge, outside the engine
    sys.path.insert(0, str(REPO_ROOT))

from mt5.local_gold_bridge import Bounds  # noqa: E402
from mt5.local_gold_runner import (  # noqa: E402
    ROUTE,
    TRANSPORT_DISABLED,
    Backend,
    BackendError,
    Operational,
    run,
)

BRIDGE = demo_server.BRIDGE_TOKEN
OWNER = demo_server.OWNER_TOKEN
BASE = f"http://127.0.0.1:8000{ROUTE}"


class ClientBackend:
    """The four calls, straight onto the real handlers. No socket, no transport.

    `Backend` is the production class and refuses to send anything in W1, so
    the contract is read the only honest way left: call the engine's own
    routers in process and keep the runner's refusal semantics.
    """

    def __init__(self, client: TestClient):
        self._client = client

    def _post(self, path: str, token: str, payload: dict | None) -> dict:
        response = self._client.post(
            f"{ROUTE}{path}",
            headers={"Authorization": f"Bearer {token}"},
            json=payload,
        )
        if response.status_code != 200:
            raise BackendError(f"{path} refused: {response.status_code}")
        return response.json()

    def challenge(self) -> str:
        issued = self._post("/challenge", BRIDGE, None)["challenge"]
        if not isinstance(issued, str) or len(issued) != 32:
            raise BackendError("/challenge returned no usable nonce")
        return issued

    def evidence(self, payload: dict) -> dict:
        return self._post("/evidence", BRIDGE, payload)

    def failure(self, reason: str) -> dict:
        return self._post("/failure", BRIDGE, {"reason": reason})

    def cycle(self, bar_open_utc: datetime | None = None) -> dict:
        """W2: the request names the candle, unless a caller asks for neither."""
        return self._post(
            "/cycle",
            OWNER,
            None if bar_open_utc is None else {"bar_open_utc": bar_open_utc.isoformat()},
        )


def approvals() -> Operational:
    """Synthetic approvals a fixture may inject. They authorize nothing."""
    return Operational(
        bounds=Bounds(
            max_consecutive_mismatches=3, max_missed_bars=4, max_provider_calls_per_day=96
        ),
        calendar={day: [[0, 86400]] for day in MQL_DAYS},
        offset_seconds=0,
        utc_dst_proof_id="SYNTHETIC-ONLY",
        session_calendar_id="SYNTHETIC-ONLY",
        monitoring_bounds_id="SYNTHETIC-ONLY",
        monitoring_window_id="SYNTHETIC-ONLY",
    )


MQL_DAYS = ("SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY")


def snapshot(candle, now: datetime, challenge: str) -> str:
    """What the reviewed observer would write. It is never executed here."""
    closed = candle.open_time
    day = MQL_DAYS[(closed.weekday() + 1) % 7]
    fields = {
        "account_mode": "DEMO", "server": "Monex-Demo", "symbol": "XAUUSD.m",
        "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
        "quote_freshness": "UNVERIFIED",
        "capture_challenge": challenge,
        "tick_time_server": now.strftime("%Y.%m.%d %H:%M:%S"),
        "tick_time_msc_raw": str(int(now.timestamp() * 1000)),
        "bid": str(candle.close), "ask": str(candle.close + 1),
        "digits": "2", "point": "0.01", "tick_size": "0.01", "tick_value": "1",
        "contract_size": "100", "volume_min": "0.01", "volume_step": "0.01",
        "spread_mode": "FLOATING", "spread_points": "20", "stops_level_points": "0",
        "freeze_level_points": "0", "chart_price_basis": "BID", "profit_currency": "USD",
        "session_time_basis": "raw broker session seconds; UTC offset UNVERIFIED",
        f"session.{day}.0": "0,86400",
        "M15.closed_open_server": closed.strftime("%Y.%m.%d %H:%M:%S"),
        "M15.open": str(candle.open), "M15.high": str(candle.high),
        "M15.low": str(candle.low), "M15.close": str(candle.close),
        "M15.running_open_server": (closed + timedelta(minutes=15)).strftime(
            "%Y.%m.%d %H:%M:%S"
        ),
        "H1.closed_open_server": (
            closed.replace(minute=0) - timedelta(hours=1)
        ).strftime("%Y.%m.%d %H:%M:%S"),
        "H1.open": str(candle.open), "H1.high": str(candle.high),
        "H1.low": str(candle.low), "H1.close": str(candle.close),
        "H1.running_open_server": closed.replace(minute=0).strftime("%Y.%m.%d %H:%M:%S"),
    }
    return (
        "VSignal MT5-2A local broker snapshot\n"
        + "\n".join(f"{key}={value}" for key, value in fields.items())
        + "\n"
    )


class Clock:
    """A host clock that only moves where a real run waits."""

    def __init__(self, start: datetime):
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, minutes: int = 15) -> None:
        self.now += timedelta(minutes=minutes)


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """The real routers, the repository's synthetic gateway, a temp journal."""
    calls: list[str] = []

    class CountingGateway(demo_server.SyntheticGateway):
        def fetch(self, *args, **kwargs):
            calls.append("fetch")
            return super().fetch(*args, **kwargs)

    app = demo_server.create_demo(tmp_path / "gold.db")
    from app.api import local_gold as gold_api

    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", CountingGateway)
    # Anything that reached a real provider would have to construct this.
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        yield client, calls


def backend(client: TestClient) -> ClientBackend:
    return ClientBackend(client)


def publish(folder: Path, client: TestClient, now: datetime):
    """Answer each issued nonce with the capture the observer would write."""
    link = backend(client)
    issue = link.challenge
    candle = demo_server.candles(now)[-1]

    # Later than the demo fixture's own seed capture, which the engine has
    # already ingested: evidence must move strictly forward.
    captured = now + timedelta(seconds=2)

    def challenge() -> str:
        nonce = issue()
        (folder / f"VSignal_MT5_2A_XAUUSD_m_{int(captured.timestamp() * 1000)}.txt").write_text(
            snapshot(candle, captured, nonce)
        )
        return nonce

    link.challenge = challenge  # type: ignore[method-assign]
    return link, candle


def host_policy(base):
    """The approved policy plus the separately approved host clock triple.

    Synthetic identifiers only: they name no real approval and authorize no
    monitoring. A production run needs the owner's own host clock proof (and
    G3, D4, D5, G6), none of which exists today.
    """
    return ApprovedPolicy(
        **{
            **base.model_dump(),
            "host_clock_proof_id": "SYNTHETIC-ONLY",
            "max_host_observation_seconds": 600,
            "max_host_clock_drift_seconds": Decimal("2"),
        }
    )


def witnessed(folder: Path, client: TestClient):
    """The observer's part, with the file's own mtime set to its capture time.

    The host clock here is the real one, because the engine's challenge and
    freshness rules are judged against the same wall clock: an observation
    window that did not contain the issuance could not bound the capture.
    """
    link = backend(client)
    issue = link.challenge

    def challenge() -> str:
        nonce = issue()
        # The observer's own timer: it reads the challenge, then captures. The
        # engine requires the broker tick to postdate the challenge it echoes,
        # and a broker tick has whole-second resolution, so a capture in the
        # same second as issuance could not prove it. Waiting past that second
        # is what the reviewed 5 second timer does anyway.
        time.sleep(1.2)
        now = datetime.now(UTC)
        candle = demo_server.candles(now)[-1]
        path = folder / f"VSignal_MT5_2A_XAUUSD_m_{int(now.timestamp() * 1000)}.txt"
        path.write_text(snapshot(candle, now, nonce))
        stamp = now.timestamp()
        os.utime(path, (stamp, stamp))
        return nonce

    link.challenge = challenge  # type: ignore[method-assign]
    return link


def verified_session(client: TestClient) -> None:
    """A manual Check Now and Start, exactly as MVP 1 defines them."""
    owner = {"Authorization": f"Bearer {OWNER}"}
    checked = client.post(f"{ROUTE}/check", headers=owner).json()
    assert checked["verification"] == "VERIFIED", checked["reason"]
    started = client.post(f"{ROUTE}/start", headers=owner)
    assert started.status_code == 200, started.text
    assert started.json()["running"] is True


def test_host_observed_evidence_verifies_and_cycles_the_candle_it_names(
    engine, tmp_path, monkeypatch
):
    """W2, both contracts, against the real handlers end to end.

    The monitor path's own capture now carries a host observation the engine
    accepts, and the cycle it asks for names the candle that evidence was
    about. Nothing here is synthetic but the market data and the approvals.
    """
    client, calls = engine
    from app.api import local_gold as gold_api

    approved = host_policy(gold_api._policy())  # read once: the patch replaces the reader
    monkeypatch.setattr(gold_api, "_policy", lambda: approved)
    verified_session(client)
    before = completed_bar(datetime.now(UTC))
    link = witnessed(tmp_path, client)
    acquisitions = len(calls)

    report = run(
        tmp_path,
        windows=1,
        clock=lambda: datetime.now(UTC),
        backend=link,
        operational=approvals(),
        poll_attempts=1,
        sleep=lambda _seconds: None,
    )

    if completed_bar(datetime.now(UTC)) != before:
        pytest.skip("candle boundary crossed mid-test")
    status_now = client.get(ROUTE, headers={"Authorization": f"Bearer {OWNER}"}).json()
    assert report["states"] == ["OBSERVED"], (  # the real handler answered VERIFIED
        report["details"], status_now["verification"], status_now["reason"]
    )
    assert report["cycles_run"] == 1
    cycle = report["cycles"][0]
    assert cycle["cycle"] == "RECORDED"
    assert cycle["bar_open_utc"] == before.isoformat()
    assert cycle["verification"] == "VERIFIED"
    # The cycle itself acquires nothing: only the evidence check did.
    assert len(calls) == acquisitions + 1
    status = client.get(ROUTE, headers={"Authorization": f"Bearer {OWNER}"}).json()
    assert status["verification"] == "VERIFIED"
    assert status["broker"]["host_observed_before_utc"] is not None
    assert status["broker"]["terminal_capture_utc"] is None
    # No consent and no bound device, so nothing is ever reserved or delivered.
    assert status["consent"] is False
    assert status["delivery"] == "DISABLED"
    assert status["cycles"][0]["alert"] in ("SUPPRESSED", "NONE")


def test_an_unapproved_host_clock_still_refuses_the_same_evidence(
    engine, tmp_path, monkeypatch
):
    """The witness is not self-approving: the policy must name a clock proof."""
    client, calls = engine
    from app.api import local_gold as gold_api

    stripped = gold_api._policy()
    assert stripped.host_clock_proof_id is None
    monkeypatch.setattr(gold_api, "_policy", lambda: stripped)
    link = witnessed(tmp_path, client)

    report = run(
        tmp_path,
        windows=1,
        clock=lambda: datetime.now(UTC),
        backend=link,
        operational=approvals(),
        poll_attempts=1,
        sleep=lambda _seconds: None,
    )

    assert report["states"] == ["UNUSABLE"]
    assert report["cycles"] == []
    status = client.get(ROUTE, headers={"Authorization": f"Bearer {OWNER}"}).json()
    assert status["verification"] != "VERIFIED"
    assert status["cycles"] == []


def test_the_real_cycle_refuses_a_candle_it_is_not_completing(engine, monkeypatch):
    """W2 contract two, at the handler: the request names the candle."""
    client, _calls = engine
    owner = {"Authorization": f"Bearer {OWNER}"}
    bar = completed_bar(datetime.now(UTC))

    named = client.post(f"{ROUTE}/cycle", headers=owner, json={"bar_open_utc": bar.isoformat()})

    assert named.status_code == 200
    assert named.json()["bar_open_utc"] == bar.isoformat()
    for other in (bar - timedelta(minutes=15), bar + timedelta(minutes=15), bar + timedelta(
            minutes=3)):
        refused = client.post(
            f"{ROUTE}/cycle", headers=owner, json={"bar_open_utc": other.isoformat()}
        )
        assert refused.status_code == 409, other
    # The refusals recorded nothing: still the one cycle that was asked for.
    assert len(client.get(ROUTE, headers=owner).json()["cycles"]) == 1


def test_real_handlers_refuse_to_verify_a_capture_with_no_host_observation(engine, tmp_path):
    """The stub's unconditional VERIFIED is a fixture, not the contract.

    `monitor` submits what `collect` read, which carries no host observation
    window and no terminal capture claim the engine would trust, so the real
    handler answers a non-VERIFIED status, and no cycle may follow.

    This is what W1 shipped with and W2 keeps as the floor: an unwitnessed
    capture is observable and never verifiable.
    """
    client, calls = engine
    link = witnessed(tmp_path, client)
    submit = link.evidence

    def unwitnessed(payload: dict) -> dict:
        # What W1 submitted: the same capture with no observation window.
        return submit({key: value for key, value in payload.items()
                       if not key.startswith("host_")})

    link.evidence = unwitnessed  # type: ignore[method-assign]
    report = run(
        tmp_path,
        windows=1,
        clock=lambda: datetime.now(UTC),
        backend=link,
        operational=approvals(),
        poll_attempts=1,
        sleep=lambda _seconds: None,
    )
    assert report["states"] == ["UNUSABLE"]
    # Accepted by the handler, then judged non-VERIFIED — not a refused POST.
    # Accepted by the handler, then judged non-VERIFIED — not a refused POST.
    assert report["details"] == ["UNAVAILABLE"]
    assert report["cycles"] == []
    assert report.get("cycles_run", 0) == 0
    assert calls == []  # no analysis was built, so no gateway call at all


def test_an_unverified_verdict_from_the_real_handler_runs_no_cycle(engine, tmp_path):
    client, _calls = engine
    now = datetime.now(UTC)
    link, _candle = publish(tmp_path, client, now)
    status = client.get(ROUTE, headers={"Authorization": f"Bearer {OWNER}"}).json()
    assert status["verification"] != "VERIFIED"
    assert status["consent"] is False
    assert status["delivery"] == "DISABLED"
    clock = Clock(now)
    run(
        tmp_path,
        windows=1,
        clock=clock,
        backend=link,
        operational=approvals(),
        poll_attempts=1,
        sleep=lambda _seconds: clock.advance(),
    )
    after = client.get(ROUTE, headers={"Authorization": f"Bearer {OWNER}"}).json()
    assert after["alert"] in ("NONE", "SUPPRESSED")
    assert after["delivery"] == "DISABLED"
    assert after["consent"] is False
    assert after["cycles"] == []  # nothing was cycled


def test_the_real_challenge_is_single_use(engine):
    client, _calls = engine
    link = backend(client)
    nonce = link.challenge()
    assert len(nonce) == 32
    assert nonce != link.challenge()
    # A capture that echoes a nonce the engine never issued is refused outright.
    with pytest.raises(BackendError):
        link.evidence({"capture_challenge": "f" * 32})


def test_the_real_failure_contract_matches_the_runner(engine):
    client, _calls = engine
    link = backend(client)
    assert link.failure("SOURCE_UNAVAILABLE")["verification"] == "UNAVAILABLE"
    with pytest.raises(BackendError):
        link.failure("SOMETHING_ELSE")


def test_an_unnamed_cycle_still_works_for_the_existing_caller(engine):
    """Backward compatibility: the body is optional and nothing else changed."""
    client, _calls = engine
    outcome = client.post(f"{ROUTE}/cycle", headers={"Authorization": f"Bearer {OWNER}"}).json()
    assert "bar_open_utc" in outcome
    assert outcome["cycle"] in ("DUPLICATE", "CORRUPT", "RECORDED", "INTERRUPTED")


def test_the_owner_token_cannot_write_evidence_and_the_bridge_cannot_cycle(engine):
    client, _calls = engine
    assert client.post(
        f"{ROUTE}/challenge", headers={"Authorization": f"Bearer {OWNER}"}
    ).status_code == 401
    assert client.post(
        f"{ROUTE}/cycle", headers={"Authorization": f"Bearer {BRIDGE}"}
    ).status_code == 401


def test_the_production_backend_cannot_reach_even_this_local_app(engine):
    """Pointed at a live owner-local route, `Backend` still sends nothing."""
    client, calls = engine
    link = Backend(BASE, bridge_token=BRIDGE, owner_token=OWNER)
    with pytest.raises(BackendError) as refused:
        link.challenge()
    assert str(refused.value) == TRANSPORT_DISABLED
    with pytest.raises(ValueError):
        run(Path("."), windows=1, clock=lambda: datetime.now(UTC), backend=link,
            operational=approvals())
    assert calls == []
    assert client.get(ROUTE, headers={"Authorization": f"Bearer {OWNER}"}).json()["cycles"] == []
