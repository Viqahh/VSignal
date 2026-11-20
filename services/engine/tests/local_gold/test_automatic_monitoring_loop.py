"""The bridge's own loop drives capture -> evidence -> decision, with no manual step.

`--monitor --post` with the three approved D5 bounds wires `monitor()` onto the
real `/challenge` and `/evidence` handlers: the loop issues each window's nonce
itself and submits the capture that echoes it. Nothing here triggers a candle by
hand -- the only stand-in for the reviewed observer is the file it would write
once a challenge exists, which is what the loop then has to find on its own.

The cycle is posted the way `mt5.local_gold_scheduler` posts it, on its own
schedule: the two loops are separate and neither is a browser.

Offline throughout: in-process ASGI client, synthetic market data, synthetic
approvals, no terminal, no provider, delivery `DISABLED`.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

import pytest
from mt5.local_gold_bridge import Bounds, monitor

from app.local_gold import completed_bar
from tests.local_gold import test_offline_end_to_end as e2e

BRIDGE, OWNER, ROUTE = e2e.BRIDGE, e2e.OWNER, e2e.ROUTE
arm, query, status, write_capture = e2e.arm, e2e.query, e2e.status, e2e.write_capture
# The same engine fixture the offline end-to-end test runs against: the real
# routers, both journals, synthetic market data, nothing live.
engine = e2e.engine

BOUNDS = Bounds(
    max_consecutive_mismatches=3, max_missed_bars=2, max_provider_calls_per_day=1
)


def looped(client, folder, timeframe: str) -> dict:
    """One window of the real loop, wired exactly as the CLI wires it."""

    def issue() -> str:
        nonce = client.post(
            f"{ROUTE}/challenge{query(timeframe)}", headers=BRIDGE
        ).json()["challenge"]
        # The observer's timer: it reads the published challenge and captures
        # afterwards. A broker tick has whole-second resolution, so wait past
        # issuance rather than racing it.
        time.sleep(1.2)
        write_capture(folder, timeframe, nonce, datetime.now(UTC))
        return nonce

    def submit(evidence: dict) -> dict:
        response = client.post(
            f"{ROUTE}/evidence{query(timeframe)}", headers=BRIDGE, json=evidence
        )
        assert response.status_code == 200, response.text
        return response.json()

    return monitor(
        folder,
        windows=1,
        clock=lambda: datetime.now(UTC),
        host_clock=lambda: datetime.now(UTC),
        issue=issue,
        submit=submit,
        bounds=BOUNDS,
        poll_attempts=1,
        sleep=lambda _seconds: None,
        timeframe=timeframe,
    )


@pytest.mark.parametrize("timeframe", ["M15", "H1"])
def test_the_loop_captures_submits_and_the_scheduler_cycles_it(engine, timeframe):
    client, tmp_path, folder = engine
    before = completed_bar(datetime.now(UTC), timeframe)
    arm(client, tmp_path, timeframe, bind=False)

    report = looped(client, folder, timeframe)

    if completed_bar(datetime.now(UTC), timeframe) != before:
        pytest.skip("candle boundary crossed mid-test")
    assert report["states"] == ["OBSERVED"], report["details"]
    assert report["bounds_enforced"] is True
    # Broker-first monitoring buys nothing: the owner's per-day provider
    # budget is untouched, and the one local evidence post is counted
    # as a submission instead.
    assert report["provider_calls"] == {}
    assert report["submissions"] == {before.date().isoformat(): 1}

    # The scheduler's own call, on its own loop: the loop above never made it.
    cycled = client.post(
        f"{ROUTE}/cycle{query(timeframe)}",
        headers=OWNER,
        json={"bar_open_utc": before.isoformat()},
    ).json()
    assert cycled["verification"] == "VERIFIED"
    # Same bar again is a duplicate, whoever asks and however often.
    again = client.post(
        f"{ROUTE}/cycle{query(timeframe)}",
        headers=OWNER,
        json={"bar_open_utc": before.isoformat()},
    ).json()
    assert again["cycle"] == "DUPLICATE"
    view = status(client, timeframe)
    assert view["running"] is True
    assert view["monitor"]["last_processed_bar_utc"] == before.isoformat()
    assert len(view["cycles"]) == 1


def test_without_bounds_the_loop_refuses_to_submit_anything(engine):
    """D5 is the gate, not a default: no bounds, no submission, no exception path."""
    client, tmp_path, folder = engine
    with pytest.raises(ValueError, match="approved monitoring bounds"):
        monitor(
            folder,
            windows=1,
            clock=lambda: datetime.now(UTC),
            submit=lambda evidence: {"verification": "VERIFIED"},
            poll_attempts=1,
            sleep=lambda _seconds: None,
        )
    assert status(client, "M15")["cycles"] == []
