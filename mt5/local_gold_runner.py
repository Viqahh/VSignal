"""MVP2-B2 W1: the offline wiring between the bridge monitor and the backend.

What was missing was not a new protocol but a caller: `monitor()` already
issues one challenge per window, binds one capture to it and refuses every
other file, yet nothing passed it an issuer, a submitter or a cycle trigger,
so no configuration of the CLI could ever accept a capture.

This module is that caller and nothing more. It adds no endpoint, no rule and
no threshold: `/challenge`, `/evidence`, `/failure` and `/cycle` are used
exactly as the engine defines them, and every monitoring rule stays in
`monitor()`.

It is **not a scheduler**. One run watches a bounded, caller-given number of
windows and exits; nothing here restarts it, and operational automatic
monitoring remains G6, which an accepting run must name.

Accepting mode needs `Operational`: approved bounds (D5), an approved session
calendar (D4), the approved broker UTC offset (G3) and the identifiers of
those approvals plus the authorized window (G6). Nothing is defaulted and no
broker time is inferred: without `Operational` the run observes and reports,
submits nothing and runs no cycle.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mt5.local_gold_bridge import WINDOW_SECONDS, Bounds, monitor, window_open

# The only backend this runner will speak to, matching the bridge's own rule.
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
ROUTE = "/api/local/gold"


class BackendError(RuntimeError):
    """A call the backend refused. One refusal never ends the run."""


@dataclass(frozen=True)
class Operational:
    """The approvals an accepting run must carry, all explicit.

    An absent approval is absent — never zero, never unlimited and never a
    guess. `offset_seconds` is the *approved* broker UTC offset (G3); it is
    used to name the candle a window may carry and to let the bridge tell a
    closed session from an outage, and it is never derived from observation.
    """

    bounds: Bounds
    calendar: dict
    offset_seconds: int
    utc_dst_proof_id: str
    session_calendar_id: str
    monitoring_bounds_id: str
    monitoring_window_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.bounds, Bounds):
            raise ValueError("approved monitoring bounds (D5) required")
        if not isinstance(self.calendar, dict) or not self.calendar:
            raise ValueError("approved session calendar (D4) required")
        for day, ranges in self.calendar.items():
            if not isinstance(day, str) or not isinstance(ranges, list) or not ranges:
                raise ValueError("approved session calendar (D4) required")
            for item in ranges:
                if len(item) != 2 or any(type(part) is not int for part in item):
                    raise ValueError("approved session calendar (D4) required")
        if type(self.offset_seconds) is not int:
            raise ValueError("approved broker UTC offset (G3) required")
        for name in (
            "utc_dst_proof_id",
            "session_calendar_id",
            "monitoring_bounds_id",
            "monitoring_window_id",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"approval reference required: {name}")

    @classmethod
    def from_json(cls, raw: str) -> Operational:
        """Read one approvals file. Every field must be present and valid."""
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("approvals file must be an object")
        bounds = data.pop("bounds", None)
        if not isinstance(bounds, dict):
            raise ValueError("approved monitoring bounds (D5) required")
        return cls(bounds=Bounds(**bounds), **data)


class Backend:
    """The four owner-local endpoints, used exactly as the engine defines them.

    Two tokens, because the engine checks two roles: the bridge writes evidence
    and the owner runs cycles. `opener` is injected so a test never needs a
    socket.
    """

    def __init__(
        self,
        base_url: str,
        *,
        bridge_token: str,
        owner_token: str,
        opener: Callable[[Request], object] = urlopen,
        timeout: float = 10.0,
    ) -> None:
        if not base_url.startswith("http://") or not base_url.endswith(ROUTE):
            raise ValueError("loopback owner-local backend required")
        host = base_url.removeprefix("http://").removesuffix(ROUTE).split(":")[0]
        if host not in LOOPBACK_HOSTS:
            raise ValueError("loopback owner-local backend required")
        if len(bridge_token) < 32 or len(owner_token) < 32 or bridge_token == owner_token:
            raise ValueError("two distinct local tokens required")
        self.base_url = base_url
        self._bridge = bridge_token
        self._owner = owner_token
        self._opener = opener
        self._timeout = timeout

    def _post(self, path: str, token: str, payload: dict | None) -> dict:
        request = Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload or {}).encode() if payload is not None else b"",
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with self._opener(request, timeout=self._timeout) as response:  # type: ignore[operator]
                if response.status != 200:
                    raise BackendError(f"{path} refused: {response.status}")
                return json.loads(response.read(65536) or b"{}")
        except HTTPError as refusal:
            raise BackendError(f"{path} refused: {refusal.code}") from refusal
        except BackendError:
            raise
        except Exception as cause:  # noqa: BLE001 - every transport failure is one refusal
            raise BackendError(f"{path} unavailable") from cause

    def challenge(self) -> str:
        issued = self._post("/challenge", self._bridge, None)["challenge"]
        if not isinstance(issued, str) or len(issued) != 32:
            raise BackendError("/challenge returned no usable nonce")
        return issued

    def evidence(self, payload: dict) -> dict:
        return self._post("/evidence", self._bridge, payload)

    def failure(self, reason: str) -> dict:
        return self._post("/failure", self._bridge, {"reason": reason})

    def cycle(self) -> dict:
        return self._post("/cycle", self._owner, None)


def run(
    directory: Path,
    *,
    windows: int,
    clock: Callable[[], datetime],
    backend: Backend | None = None,
    operational: Operational | None = None,
    **monitor_kwargs: object,
) -> dict:
    """Watch `windows` M15 windows, then stop. Accepting mode needs both parts.

    Observing mode (no backend, no approvals) is what the bridge already did:
    nothing is issued, so nothing can be bound and nothing is sent.

    Accepting mode, per window: issue the nonce, publish it before the observer
    could capture anything, take at most one bound capture for the candle that
    window may carry, submit it, and run exactly one cycle for a candle the
    backend both accepted and verified. A rejected, stale, duplicate, replayed
    or unbound capture never reaches `/cycle`.
    """
    if (backend is None) != (operational is None):
        raise ValueError("accepting mode needs both a backend and approved operation")
    if backend is None or operational is None:
        return monitor(directory, windows=windows, clock=clock, **monitor_kwargs)  # type: ignore[arg-type]

    cycles: list[dict] = []
    refusals: list[str] = []
    state: dict[str, object] = {"cycled": None, "now": None}

    def tick() -> datetime:
        # The reading `monitor` itself took, so the expected candle is the one
        # for the window it just opened and never a later slot.
        now = clock()
        state["now"] = now
        return now

    def expected() -> datetime:
        """The one candle this window may carry, under the approved offset."""
        opened = window_open(state["now"])  # type: ignore[arg-type]
        return (
            opened
            - timedelta(seconds=WINDOW_SECONDS)
            + timedelta(seconds=operational.offset_seconds)
        ).replace(tzinfo=None)

    def submit(evidence: dict) -> dict:
        # A refusal here raises, and `monitor` accounts the window as unusable:
        # nothing is cycled for evidence the backend did not accept.
        response = backend.evidence(evidence)
        bar = str(evidence["closed_open_server"])
        if str(response.get("verification")) == "VERIFIED" and state["cycled"] != bar:
            # One cycle per accepted candle. The backend's own watermark is
            # still the durable authority; this only stops a second request.
            state["cycled"] = bar
            try:
                cycles.append({"bar_server": bar, **backend.cycle()})
            except BackendError as refusal:
                cycles.append({"bar_server": bar, "cycle": "UNAVAILABLE", "error": str(refusal)})
        return response

    def report(reason: str) -> None:
        try:
            backend.failure(reason)
        except BackendError as refusal:  # noqa: PERF203 - a lost report never ends the run
            refusals.append(str(refusal))

    outcome = monitor(
        directory,
        windows=windows,
        clock=tick,
        issue=backend.challenge,
        submit=submit,
        report=report,
        expected=expected,
        bounds=operational.bounds,
        calendar=operational.calendar,
        offset_seconds=operational.offset_seconds,
        **monitor_kwargs,  # type: ignore[arg-type]
    )
    return {
        **outcome,
        "cycles": cycles,
        "cycles_run": len(cycles),
        "unreported_failures": refusals,
        "authorized_window_id": operational.monitoring_window_id,
    }


def main() -> int:
    import argparse
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="terminal-local MQL5/Files folder")
    parser.add_argument("--windows", type=int, required=True, help="bounded window count")
    parser.add_argument(
        "--approvals",
        type=Path,
        help="owner-approved bounds (D5), session calendar (D4), broker UTC offset (G3)"
             " and the authorized window (G6). Without it the run only observes.",
    )
    parser.add_argument("--backend", default=f"http://127.0.0.1:8000{ROUTE}")
    args = parser.parse_args()
    backend: Backend | None = None
    operational: Operational | None = None
    if args.approvals is not None:
        try:
            operational = Operational.from_json(args.approvals.read_text(encoding="utf-8"))
        except (OSError, TypeError, ValueError, json.JSONDecodeError) as cause:
            print(json.dumps({"result": "unavailable", "reason": str(cause)}))
            return 2
        bridge = os.environ.get("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "")
        owner = os.environ.get("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "")
        try:
            backend = Backend(args.backend, bridge_token=bridge, owner_token=owner)
        except ValueError as cause:
            print(json.dumps({"result": "unavailable", "reason": str(cause)}))
            return 2
    try:
        report = run(
            args.directory,
            windows=args.windows,
            clock=lambda: datetime.now(UTC),
            backend=backend,
            operational=operational,
        )
    except (OSError, ValueError) as cause:
        print(json.dumps({"result": "unavailable", "reason": str(cause)}))
        return 2
    print(json.dumps(report))
    return 0


if __name__ == "__main__":  # pragma: no cover - owner-run entry point
    raise SystemExit(main())
