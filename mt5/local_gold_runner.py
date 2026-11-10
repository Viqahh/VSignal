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

**W1 is an offline integration scaffold, not an operational end-to-end run.**
The `Backend` transport is disabled outright: every call refuses before a
request exists, whatever opener it was handed, and `run` refuses a `Backend`
by type before the first challenge. No caller-settable flag and no injected
opener can turn that off, because the authorization it would need is G6. The
accepting orchestration is exercised by in-process fakes that implement the
four calls and touch no socket.

**The command line has no operational mode.** G6 is NOT GRANTED, so the CLI
observes and nothing else; an approvals file is refused there, because a file
states what was approved and never grants the authorization to act on it.
Accepting mode is a library path that offline fixtures drive.

W2 closes the two contracts W1 reported. `/cycle` now takes the candle the
caller means, so the cycle this runner asks for is refused by the engine
unless it is about the candle whose evidence was just verified, before
anything is claimed. And the monitor loop witnesses the arrival of the capture
it accepts, so the evidence it submits carries a host observation the backend
can check — the runner passes its own host clock in and invents nothing.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from mt5.local_gold_bridge import WINDOWS, Bounds, monitor, window_open

# The only backend this runner will speak to, matching the bridge's own rule.
LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
ROUTE = "/api/local/gold"
# `monitor` owns every monitoring rule, so a caller may inject the fixture
# seams (clock, sleep, poll_attempts) and never these: an observing run that
# could be handed an issuer, a submitter or a bound would not be observing.
OPERATIONAL_KWARGS = ("issue", "submit", "report", "expected", "bounds", "calendar",
                      "offset_seconds", "host_clock")


class _NoRedirect(HTTPRedirectHandler):
    """A redirect is never followed: the next hop is not the owner's backend."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102, ARG002
        return None


_OPENER = build_opener(_NoRedirect).open


class BackendError(RuntimeError):
    """A call the backend refused. One refusal never ends the run."""


# W1 is an offline scaffold, so this transport sends nothing at all. An
# injected opener is a transport, not a permission: whether it can reach a
# network is the caller's business and never this module's authorization.
# Sending is what G6 authorizes, and G6 is NOT GRANTED.
TRANSPORT_DISABLED = (
    "W1 sends no request: the backend transport is disabled until"
    " real monitoring is authorized (G6)"
)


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
    # The one timeframe these approvals cover. M15 keeps existing files valid;
    # an M15 approval never drives an H1 run (MVP2-E: no implicit reuse).
    timeframe: str = "M15"

    def __post_init__(self) -> None:
        if self.timeframe not in WINDOWS:
            raise ValueError("approved timeframe required")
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
    and the owner runs cycles.

    In W1 this class validates its target and sends nothing: `_post` refuses
    unconditionally, so no request, token or URL leaves the process through it.
    The `opener` argument is kept because the request shape below is what a
    G6-authorized run would send, and it is never consulted.
    """

    def __init__(
        self,
        base_url: str,
        *,
        bridge_token: str,
        owner_token: str,
        opener: Callable[[Request], object] = _OPENER,
        timeout: float = 10.0,
        timeframe: str = "M15",
    ) -> None:
        # Parsed, never sliced: `http://127.0.0.1:80@evil.example/api/local/gold`
        # reads as loopback to a string test and resolves to another host.
        parts = urlsplit(base_url)
        if (
            parts.scheme != "http"
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
            or parts.path != ROUTE
            or (parts.hostname or "") not in LOOPBACK_HOSTS
        ):
            raise ValueError("loopback owner-local backend required")
        try:
            parts.port  # noqa: B018 - raises on a malformed or out-of-range port
        except ValueError as cause:
            raise ValueError("loopback owner-local backend required") from cause
        if len(bridge_token) < 32 or len(owner_token) < 32 or bridge_token == owner_token:
            raise ValueError("two distinct local tokens required")
        if timeframe not in WINDOWS:
            raise ValueError("unmonitored timeframe")
        # Each timeframe is its own journal behind the same routes, selected by
        # the engine's own `?timeframe=` query. M15 keeps the bare route.
        self.timeframe = timeframe
        self._query = "" if timeframe == "M15" else f"?timeframe={timeframe}"
        self.base_url = base_url
        self._bridge = bridge_token
        self._owner = owner_token
        self._opener = opener
        self._timeout = timeout

    def _post(self, path: str, token: str, payload: dict | None) -> dict:
        # Unconditional, and first: no opener is consulted, no request is
        # built, no token or URL leaves this process. The code below is the
        # request a G6-authorized run would send, kept for review only.
        raise BackendError(TRANSPORT_DISABLED)
        request = Request(
            f"{self.base_url}{path}{self._query}",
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
        except Exception as cause:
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

    def cycle(self, bar_open_utc: datetime) -> dict:
        """Ask for one cycle, naming the candle the accepted evidence was about."""
        return self._post("/cycle", self._owner, {"bar_open_utc": bar_open_utc.isoformat()})


def run(
    directory: Path,
    *,
    windows: int,
    clock: Callable[[], datetime],
    backend: object | None = None,
    operational: Operational | None = None,
    timeframe: str = "M15",
    **monitor_kwargs: object,
) -> dict:
    """Watch `windows` windows of `timeframe`, then stop. Accepting mode needs both parts.

    Each timeframe is an independent run: its own snapshot names, challenge
    file, window, journal and approvals. A backend or approvals naming another
    timeframe are refused before anything is issued.

    Observing mode (no backend, no approvals) is what the bridge already did:
    nothing is issued, so nothing can be bound and nothing is sent.

    `backend` is anything offering `challenge`, `evidence`, `failure` and
    `cycle`. A `Backend` is refused: in W1 that class sends nothing, so an
    accepting run is driven by an in-process fake.

    Accepting mode, per window: issue the nonce, publish it before the observer
    could capture anything, take at most one bound capture for the candle that
    window may carry, submit it, and run exactly one cycle for a candle the
    backend both accepted and verified. A rejected, stale, duplicate, replayed
    or unbound capture never reaches `/cycle`.
    """
    if (backend is None) != (operational is None):
        raise ValueError("accepting mode needs both a backend and approved operation")
    forbidden = sorted(set(monitor_kwargs) & set(OPERATIONAL_KWARGS))
    if forbidden:
        # Approvals are the only way into accepting behaviour: an injected
        # issuer, submitter or bound would be one around them.
        raise ValueError(f"operational arguments are not injectable: {', '.join(forbidden)}")
    if timeframe not in WINDOWS:
        raise ValueError("unmonitored timeframe")
    if operational is not None and operational.timeframe != timeframe:
        raise ValueError("approvals cover another timeframe")
    if getattr(backend, "timeframe", timeframe) != timeframe:
        raise ValueError("backend serves another timeframe")
    if isinstance(backend, Backend):
        # Refused by type, before the first challenge: approvals in a file,
        # synthetic or not, never add up to the authorization a real run
        # needs, and no argument of this call can grant it. Accepting mode is
        # driven by in-process fakes.
        raise ValueError(TRANSPORT_DISABLED)
    if backend is None or operational is None:
        observed = monitor(  # type: ignore[arg-type]
            directory, windows=windows, clock=clock, timeframe=timeframe, **monitor_kwargs
        )
        return {**observed, "timeframe": timeframe}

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
        opened = window_open(state["now"], timeframe)  # type: ignore[arg-type]
        return (
            opened
            - timedelta(seconds=WINDOWS[timeframe])
            + timedelta(seconds=operational.offset_seconds)
        ).replace(tzinfo=None)

    def cycle_for(bar: str, window: datetime) -> dict:
        """Run the one cycle this accepted candle earns, or say why it did not.

        The request names the candle, under the approved offset, so the engine
        refuses it outright if that candle is not the one it is completing. The
        window is checked here first, so a boundary that moved while the
        evidence was in flight is reported as what it is rather than sent as a
        request that cannot succeed, and the bar the engine reports is checked
        again afterwards.
        """
        expected_utc = (
            datetime.fromisoformat(bar) - timedelta(seconds=operational.offset_seconds)
        ).replace(tzinfo=UTC)
        if window_open(clock(), timeframe) != window:
            # The candle boundary moved while the evidence was in flight, so a
            # cycle now would be about a different candle.
            return {"bar_server": bar, "cycle": "NOT_RUN", "reason": "BOUNDARY_MOVED"}
        try:
            outcome = backend.cycle(expected_utc)
        except BackendError as refusal:
            return {"bar_server": bar, "cycle": "UNAVAILABLE", "error": str(refusal)}
        processed = str(outcome.get("bar_open_utc") or "")
        if processed != expected_utc.isoformat():
            # The engine answered about another candle: it is not this cycle.
            return {
                "bar_server": bar,
                "cycle": "UNBOUND",
                "reason": "CYCLE_BAR_MISMATCH",
                "processed_utc": processed,
            }
        return {"bar_server": bar, **outcome}

    def submit(evidence: dict) -> dict:
        # A refusal here raises, and `monitor` accounts the window as unusable:
        # nothing is cycled for evidence the backend did not accept.
        window = window_open(state["now"], timeframe)  # type: ignore[arg-type]
        response = backend.evidence(evidence)
        bar = str(evidence["closed_open_server"])
        if str(response.get("verification")) == "VERIFIED" and state["cycled"] != bar:
            # One cycle per accepted candle. The backend's own watermark is
            # still the durable authority; this only stops a second request.
            state["cycled"] = bar
            cycles.append(cycle_for(bar, window))
        return response

    def report(reason: str) -> None:
        try:
            backend.failure(reason)
        except BackendError as refusal:
            refusals.append(str(refusal))

    outcome = monitor(
        directory,
        windows=windows,
        clock=tick,
        issue=backend.challenge,
        host_clock=clock,
        submit=submit,
        report=report,
        expected=expected,
        bounds=operational.bounds,
        calendar=operational.calendar,
        offset_seconds=operational.offset_seconds,
        timeframe=timeframe,
        **monitor_kwargs,  # type: ignore[arg-type]
    )
    return {
        **outcome,
        "timeframe": timeframe,
        "cycles": cycles,
        "cycles_run": sum(1 for entry in cycles if entry.get("cycle") == "RECORDED"),
        "cycles_attempted": len(cycles),
        "unreported_failures": refusals,
        "authorized_window_id": operational.monitoring_window_id,
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="terminal-local MQL5/Files folder")
    parser.add_argument("--windows", type=int, required=True, help="bounded window count")
    parser.add_argument(
        "--timeframe", choices=sorted(WINDOWS), default="M15",
        help="the one timeframe this run observes; run M15 and H1 as separate processes",
    )
    parser.add_argument(
        "--approvals",
        type=Path,
        help="refused: W1 has no operational mode. Approved bounds (D5), calendar"
             " (D4), offset (G3) and an authorized window (G6) are all outstanding.",
    )
    args = parser.parse_args()
    if args.approvals is not None:
        # An approvals file states what the owner approved; it never grants the
        # authorization to run operationally. G6 is NOT GRANTED, so W1 offers
        # no operational mode at all and an id in a file cannot invent one —
        # a synthetic one least of all. Accepting mode stays a library path
        # that fixtures drive offline.
        print(json.dumps({
            "result": "unavailable",
            "reason": "operational monitoring is not authorized (G6); W1 observes only",
        }))
        return 2
    try:
        report = run(
            args.directory,
            windows=args.windows,
            clock=lambda: datetime.now(UTC),
            timeframe=args.timeframe,
        )
    except (OSError, ValueError) as cause:
        print(json.dumps({"result": "unavailable", "reason": str(cause)}))
        return 2
    print(json.dumps(report))
    return 0


if __name__ == "__main__":  # pragma: no cover - owner-run entry point
    raise SystemExit(main())
