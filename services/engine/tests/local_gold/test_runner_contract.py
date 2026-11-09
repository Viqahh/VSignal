"""MVP2-B2 W1: the runner against the engine's own handlers, not a stub.

The HTTP stub in `tests/mt5` answers `VERIFIED` because it is a transport
fixture; production does not. These tests drive the real `/challenge`,
`/evidence`, `/failure` and `/cycle` handlers through the repository's
synthetic demo app, so what the runner does with a real verdict is checked
against the real thing.

Offline throughout: the demo app's gateway is the synthetic one, so no
provider, broker, terminal or network call happens here — every request goes
through the in-process ASGI transport.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.local_gold import demo_server

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:  # the runner lives beside the bridge, outside the engine
    sys.path.insert(0, str(REPO_ROOT))

from mt5.local_gold_bridge import Bounds  # noqa: E402
from mt5.local_gold_runner import ROUTE, Backend, BackendError, Operational, run  # noqa: E402

BRIDGE = demo_server.BRIDGE_TOKEN
OWNER = demo_server.OWNER_TOKEN
BASE = f"http://127.0.0.1:8000{ROUTE}"


class Reply:
    """The little of `http.client.HTTPResponse` that `Backend` uses."""

    def __init__(self, response):
        self._response = response
        self.status = response.status_code

    def read(self, _size: int | None = None) -> bytes:
        return self._response.content

    def __enter__(self) -> Reply:
        return self

    def __exit__(self, *_exception) -> None:
        return None


def opener(client: TestClient):
    def open_request(request, timeout=None):  # noqa: ARG001 - the transport is in process
        return Reply(
            client.post(
                request.full_url,
                content=request.data or b"",
                headers=dict(request.header_items()),
            )
        )

    return open_request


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
        "tick_time_server": (now - timedelta(seconds=1)).strftime("%Y.%m.%d %H:%M:%S"),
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


def backend(client: TestClient) -> Backend:
    return Backend(BASE, bridge_token=BRIDGE, owner_token=OWNER, opener=opener(client))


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


def test_real_handlers_refuse_to_verify_a_capture_with_no_host_observation(engine, tmp_path):
    """The stub's unconditional VERIFIED is a fixture, not the contract.

    `monitor` submits what `collect` read, which carries no host observation
    window and no terminal capture claim the engine would trust, so the real
    handler answers a non-VERIFIED status. No cycle may follow, and none does
    — even with the unbound-cycle path explicitly enabled.
    """
    client, calls = engine
    now = datetime.now(UTC)
    link, _candle = publish(tmp_path, client, now)
    clock = Clock(now)
    report = run(
        tmp_path,
        windows=1,
        clock=clock,
        backend=link,
        operational=approvals(),
        allow_unbound_cycle=True,
        poll_attempts=1,
        sleep=lambda _seconds: clock.advance(),
    )
    assert report["states"] == ["UNUSABLE"]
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
        allow_unbound_cycle=True,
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


def test_the_real_cycle_is_not_bar_scoped(engine):
    """The contract gap, stated as a test: `/cycle` takes no candle."""
    client, _calls = engine
    outcome = client.post(f"{ROUTE}/cycle", headers={"Authorization": f"Bearer {OWNER}"}).json()
    assert "bar_open_utc" in outcome  # it reports the bar, after the fact
    # ...and the request carries none, so a caller cannot ask for a candle.
    refused = client.post(
        f"{ROUTE}/cycle",
        headers={"Authorization": f"Bearer {OWNER}"},
        json={"bar_open_utc": outcome["bar_open_utc"]},
    )
    assert refused.status_code == 200  # the body is ignored, never honoured
    assert refused.json()["cycle"] in ("DUPLICATE", "CORRUPT", "RECORDED", "INTERRUPTED")


def test_the_owner_token_cannot_write_evidence_and_the_bridge_cannot_cycle(engine):
    client, _calls = engine
    assert client.post(
        f"{ROUTE}/challenge", headers={"Authorization": f"Bearer {OWNER}"}
    ).status_code == 401
    assert client.post(
        f"{ROUTE}/cycle", headers={"Authorization": f"Bearer {BRIDGE}"}
    ).status_code == 401
