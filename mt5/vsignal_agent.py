"""The VSignal agent: the account's own host, observing its own candles.

Vercel cannot reach a user's terminal, so the host reaches the backend instead.
The agent makes **outbound** calls only, holds a device-bound revocable token,
and carries no verdict: it asks for a single-use challenge, captures the
completed candle, submits the capture, and is told what the backend decided.

It is not a second scheduler. The loop is the accepted G8A/G8B one in
`mt5.local_gold_scheduler` — durable per-bar claims, no retry of a bar, one
instance under an advisory lock, a bounded crash loop, refusal on a clock
anomaly, sleep/wake recovery, graceful stop and a launchd plist. This module
supplies that loop with one step function and a report hook, and nothing else.

Capture sources
---------------
`--synthetic-capture` builds a labelled synthetic capture and requires a
synthetic backend. `--mt5-files` prepares the existing G2 file capture for
M15/H1, but its code gate remains closed until source rights, broker time and
the evidence policy receive separate approval.

Secrets
-------
The agent token is read from the environment, never from the command line, so
it never appears in `ps`. Nothing here writes it anywhere.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import socket
import stat
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from app.platform.host_fs import open_private

from mt5.local_gold_scheduler import (
    MODE_MT5_BROKER,
    Bounds,
    CycleUnavailable,
    Limits,
    Scheduler,
    SchedulerError,
    SingleInstance,
    State,
    close_session,
    open_session,
    report,
    trim_logs,
)

TOKEN_ENV = "VSIGNAL_AGENT_TOKEN"
DEVICE_ENV = "VSIGNAL_AGENT_DEVICE"
DEFAULT_BACKEND = "http://127.0.0.1:8018"
AGENT_ROUTE = "/api/platform/agent"
SYNTHETIC_DEPLOYMENT = "SYNTHETIC_DEMO"
REAL_DEPLOYMENT = "REAL"
REAL_CAPTURE_AUTHORIZED = os.environ.get("VSIGNAL_MT5_CANDLE_UAT") == "LOCAL_READ_ONLY"
REAL_ACCOUNT_EXPORT_AUTHORIZED = os.environ.get("VSIGNAL_MT5_ACCOUNT_UAT") == "LOCAL_READ_ONLY"
# Reasons this agent gives the loop. Each one is a fact about this attempt, and
# none of them is a verdict about a candle.
BACKEND_UNAVAILABLE = "BACKEND_UNAVAILABLE"
BACKEND_NOT_SYNTHETIC = "BACKEND_NOT_SYNTHETIC"
NOT_AUTHORIZED = "NOT_AUTHORIZED"
MONITORING_OFF = "MONITORING_OFF"
CAPTURE_FAILED = "CAPTURE_FAILED"
OBSERVATION_REFUSED = "OBSERVATION_REFUSED"
SYNTHETIC_REQUIRED = (
    "This agent has no real capture mode. The real evidence transport stays "
    "disabled until its own review, together with a challenge-bound capture "
    "path, Monex source rights, the broker UTC/DST and host-clock proofs, an "
    "approved session calendar and a current scoped owner approval. Run with "
    "--synthetic-capture against a synthetic deployment."
)
# How often the agent reports its loop state to the backend. A report is not a
# decision, so it is rate limited and its failures are recorded, not raised.
REPORT_SECONDS = 30.0
REQUEST_TIMEOUT = 20.0
MAX_RESPONSE_BYTES = 262_144


class AgentError(RuntimeError):
    """A refusal the operator can act on. Never carries a secret."""


def device_fingerprint() -> str:
    """A stable identifier for this host, derived rather than stored.

    The backend binds the agent token to it, so a token presented from another
    host is refused. It is derived from host facts only: it carries no user
    name, no path and no secret, and the backend only ever echoes a prefix.
    """
    override = os.environ.get(DEVICE_ENV, "")
    if override:
        return override
    facts = "|".join(
        (
            socket.gethostname(),
            platform.system(),
            platform.machine(),
            str(os.stat(Path.home()).st_ino if Path.home().exists() else 0),
        )
    )
    return f"vsignal-{hashlib.sha256(facts.encode()).hexdigest()[:40]}"


class Backend:
    """The outbound HTTP boundary. One method per route the agent may call."""

    def __init__(self, base: str, *, token: str = "", device: str = "") -> None:
        if not base.startswith(("http://", "https://")):
            raise AgentError("the backend must be an http or https URL")
        self.base = base.rstrip("/")
        self._token = token
        self.device = device

    def _call(self, path: str, body: object, *, authenticated: bool = True) -> dict:
        payload = json.dumps(body).encode() if body is not None else b"{}"
        request = urllib.request.Request(
            f"{self.base}{path}", data=payload, method="POST"
        )
        request.add_header("Content-Type", "application/json")
        if authenticated:
            if not self._token:
                raise AgentError(f"{TOKEN_ENV} must hold this agent's token")
            request.add_header("Authorization", f"Bearer {self._token}")
            request.add_header("X-VSignal-Device", self.device)
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as answer:
                raw = answer.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as failure:
            detail = ""
            try:
                detail = str(
                    json.loads(failure.read(MAX_RESPONSE_BYTES)).get("detail") or ""
                )[:200]
            except Exception:  # noqa: BLE001 - a body that will not parse says nothing
                detail = ""
            raise _refusal(failure.code, detail) from failure
        except (urllib.error.URLError, TimeoutError, OSError) as failure:
            # Nothing was established about the backend, only that it did not
            # answer. That is not a verdict about anything.
            raise CycleUnavailable(BACKEND_UNAVAILABLE, type(failure).__name__) from failure
        if len(raw) > MAX_RESPONSE_BYTES:
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "oversized answer")
        try:
            document = json.loads(raw)
        except ValueError as failure:
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "unreadable answer") from failure
        if not isinstance(document, dict):
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "unexpected answer")
        return document

    def _send(self, path: str, raw: bytes) -> dict:
        """Submit an already-serialized capture, unchanged."""
        request = urllib.request.Request(
            f"{self.base}{path}", data=raw, method="POST"
        )
        request.add_header("Content-Type", "application/json")
        request.add_header("Authorization", f"Bearer {self._token}")
        request.add_header("X-VSignal-Device", self.device)
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as answer:
                raw = answer.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as failure:
            raise _refusal(failure.code, "") from failure
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as failure:
            raise CycleUnavailable(BACKEND_UNAVAILABLE, type(failure).__name__) from failure
        if len(raw) > MAX_RESPONSE_BYTES:
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "oversized answer")
        try:
            document = json.loads(raw)
        except ValueError as failure:
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "unreadable answer") from failure
        if not isinstance(document, dict):
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "unexpected answer")
        return document

    # --- routes ----------------------------------------------------------

    def redeem(self, code: str, label: str | None = None) -> dict:
        return self._call(
            f"{AGENT_ROUTE}/enroll",
            {"enrollment_code": code, "device_id": self.device, "label": label},
            authenticated=False,
        )

    def heartbeat(self, status: str, scheduler: dict | None = None,
                  host: dict | None = None) -> dict:
        return self._call(f"{AGENT_ROUTE}/heartbeat", {
            "status": status, "scheduler": scheduler, **({"host": host} if host else {})})

    def challenge(self, timeframe: str) -> dict:
        return self._call(f"{AGENT_ROUTE}/challenge?timeframe={timeframe}", None)

    def observe(self, timeframe: str, capture: bytes, history: str | None = None) -> dict:
        raw = (json.dumps({"evidence": json.loads(capture), "history": history}).encode()
               if history is not None else capture)
        return self._send(f"{AGENT_ROUTE}/observation?timeframe={timeframe}", raw)

    def failure(self, timeframe: str, reason: str) -> dict:
        return self._call(
            f"{AGENT_ROUTE}/failure", {"timeframe": timeframe, "reason": reason}
        )

    def account_readonly(self, snapshot: dict) -> dict:
        return self._call(f"{AGENT_ROUTE}/account-readonly", snapshot)

    def _get(self, path: str) -> dict:
        request = urllib.request.Request(f"{self.base}{AGENT_ROUTE}/{path}", method="GET")
        request.add_header("Authorization", f"Bearer {self._token}")
        request.add_header("X-VSignal-Device", self.device)
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as answer:
                raw = answer.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as failure:
            raise _refusal(failure.code, "") from failure
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as failure:
            raise CycleUnavailable(BACKEND_UNAVAILABLE, type(failure).__name__) from failure
        if len(raw) > MAX_RESPONSE_BYTES:
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "oversized answer")
        try:
            document = json.loads(raw)
        except ValueError as failure:
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "unreadable answer") from failure
        if not isinstance(document, dict):
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "unexpected answer")
        return document

    def demo_commands(self) -> dict:
        return self._get("demo/commands")

    def demo_receipt(self, document: dict) -> dict:
        return self._call(f"{AGENT_ROUTE}/demo/receipt", document)

    def demo_state(self, raw: bytes) -> dict:
        return self._send(f"{AGENT_ROUTE}/demo/state", raw)

    def mobile_status(self) -> dict:
        return self._get("mobile/status")

    def mobile_lease(self, pairing_id: str) -> dict:
        return self._call(f"{AGENT_ROUTE}/mobile/lease", {"pairing_id": pairing_id})

    def mobile_validate(self, document: dict) -> dict:
        return self._call(f"{AGENT_ROUTE}/mobile/validate", document)

    def mobile_receipt(self, document: dict) -> dict:
        return self._call(f"{AGENT_ROUTE}/mobile/receipt", document)


def _refusal(status: int, detail: str) -> CycleUnavailable:
    """What an answered status settles, and nothing more.

    A `401` or `403` is the backend refusing this agent, which is a fact about
    authorization. A `409` is monitoring being switched off. A `5xx` says only
    that the backend is broken, which settles nothing about the account, so it
    is the same unavailability as no answer at all.
    """
    if status in (401, 403):
        return CycleUnavailable(NOT_AUTHORIZED, f"status.{status}")
    if status == 409:
        return CycleUnavailable(MONITORING_OFF, detail[:47] or f"status.{status}")
    if status == 429:
        return CycleUnavailable(BACKEND_UNAVAILABLE, "budget.exhausted")
    if 500 <= status <= 599:
        return CycleUnavailable(BACKEND_UNAVAILABLE, f"status.{status}")
    return CycleUnavailable(OBSERVATION_REFUSED, f"status.{status}")


class SyntheticCapture:
    """A labelled synthetic capture of the completed candle, bound to a challenge.

    It is built by the engine's own synthetic environment, so it goes through
    the accepted evidence contract — the witnessing order, the host-clock
    bounds, the challenge binding — rather than a relaxed copy of it.
    """

    source = SYNTHETIC_DEPLOYMENT

    @staticmethod
    def refusal() -> str:
        """Why this host cannot build a synthetic capture, or "".

        The engine refuses to produce labelled synthetic data unless the
        process it runs in says it is a synthetic one, and that guard is not
        relaxed here. Asking before the loop starts turns what would be a
        silent per-candle failure into one legible refusal at startup.
        """
        try:
            from app.platform import config
        except ImportError:  # pragma: no cover - import path problem
            return "engine.unavailable"
        if not config.synthetic():
            return f"{config.SYNTHETIC_ENV}=true is required in this host's environment"
        return ""

    def __call__(self, timeframe: str, challenge: str) -> bytes:
        try:
            from app.platform.synthetic import capture
        except ImportError as failure:  # pragma: no cover - import path problem
            raise CycleUnavailable(CAPTURE_FAILED, "engine.unavailable") from failure
        evidence = capture(datetime.now(UTC), timeframe, challenge)
        return evidence.model_dump_json(exclude_none=True).encode()


class Mt5FileCapture:
    """Read the existing G2 EA's next challenge-bound M15/H1 file on this host."""

    source = REAL_DEPLOYMENT

    def __init__(self, directory: Path, *, timeout_seconds: float = 30,
                 identity: tuple[str, str] = ("Monex-Demo", "XAUUSD.m")) -> None:
        if directory.is_symlink() or not directory.is_dir() or timeout_seconds <= 0 or timeout_seconds > 60:
            raise AgentError("MT5 Files directory or capture timeout is invalid")
        if not all(value and value == value.strip() and len(value) <= 64 for value in identity):
            raise AgentError("the terminal's server and symbol must be named")
        self.identity = identity
        self.directory = directory
        self.timeout_seconds = timeout_seconds

    def __call__(self, timeframe: str, challenge: str) -> bytes:
        from mt5.local_gold_bridge import (
            CHALLENGE_FILES,
            SNAPSHOT_PREFIX,
            collect,
            write_challenge,
        )

        if timeframe not in CHALLENGE_FILES:
            raise CycleUnavailable(CAPTURE_FAILED, "timeframe.invalid")
        existing = {path.name for path in self.directory.glob(f"{SNAPSHOT_PREFIX[timeframe]}*.txt")}
        before = datetime.now(UTC)
        started = time.monotonic_ns()
        try:
            challenge_path = write_challenge(self.directory, challenge, timeframe)
        except (OSError, ValueError) as failure:
            raise CycleUnavailable(CAPTURE_FAILED, type(failure).__name__) from failure
        try:
            deadline = time.monotonic() + self.timeout_seconds
            while time.monotonic() < deadline:
                for path in sorted(self.directory.glob(f"{SNAPSHOT_PREFIX[timeframe]}*.txt")):
                    if path.name in existing:
                        continue
                    existing.add(path.name)
                    try:
                        evidence = collect(path, timeframe=timeframe, identity=self.identity)
                    except (OSError, UnicodeError, ValueError) as failure:
                        raise CycleUnavailable(CAPTURE_FAILED, type(failure).__name__) from failure
                    if evidence.get("capture_challenge") != challenge:
                        continue
                    # The terminal tick can lead the host file timestamp by a few
                    # milliseconds; witness after one existing poll interval.
                    time.sleep(0.1)
                    after = datetime.now(UTC)
                    elapsed = time.monotonic_ns() - started
                    if after <= before or elapsed <= 0:
                        raise CycleUnavailable(CAPTURE_FAILED, "host.clock_or_stale_file")
                    evidence.update(
                        host_observed_before_utc=before.isoformat(),
                        host_observed_after_utc=after.isoformat(),
                        host_monotonic_elapsed_ns=elapsed,
                    )
                    try:
                        from app.local_gold import BrokerEvidence

                        return BrokerEvidence.model_validate(evidence).model_dump_json(
                            exclude_none=True
                        ).encode()
                    except ValueError as failure:
                        raise CycleUnavailable(CAPTURE_FAILED, "evidence.invalid") from failure
                time.sleep(0.1)
            raise CycleUnavailable(CAPTURE_FAILED, "snapshot.timeout")
        finally:
            # shortcut: a crash may leave this nonce for manual cleanup; never erase a
            # challenge another writer placed. Upgrade with a durable owner marker.
            try:
                fd = open_private(challenge_path, os.O_RDONLY)
                try:
                    info = os.fstat(fd)
                    owned = stat.S_ISREG(info.st_mode) and info.st_size <= 64 and (
                        os.read(fd, 65).decode("ascii").strip() == challenge
                    )
                finally:
                    os.close(fd)
                if owned:
                    challenge_path.unlink()
            except (OSError, UnicodeError):
                pass

    def history(self, timeframe: str) -> str:
        name = "VSignal_MT5_2A_history.csv" if timeframe == "M15" else "VSignal_MT5_2A_H1_history.csv"
        try:
            fd = open_private(self.directory / name, os.O_RDONLY)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > 32768:
                    raise ValueError("history file is unsafe or oversized")
                raw = os.read(fd, 32769)
                if len(raw) > 32768:
                    raise ValueError("history file is oversized")
                return raw.decode("utf-8-sig")
            finally:
                os.close(fd)
        except (OSError, UnicodeError, ValueError) as failure:
            raise CycleUnavailable(CAPTURE_FAILED, "history.unavailable") from failure


class ApprovalMirror:
    """A local copy of the approval *window* this account's agent may run under.

    The approval itself lives in the account's workspace on the backend, with
    its bounds, proofs and rights; the loop here needs only the window, so that
    is all this holds. It is a mirror and never a source: an approval the
    backend reports as absent is deleted rather than kept, so an expired or
    withdrawn approval blocks the loop instead of being remembered.
    """

    def __init__(self, directory: Path, timeframes: tuple[str, ...]) -> None:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.directory = directory
        self.paths = {
            timeframe: directory / f"approval-{timeframe}.json"
            for timeframe in timeframes
        }

    def update(self, approvals: object) -> None:
        reported = approvals if isinstance(approvals, dict) else {}
        for timeframe, path in self.paths.items():
            window = reported.get(timeframe)
            if not isinstance(window, dict) or window.get("timeframe") != timeframe:
                path.unlink(missing_ok=True)
                continue
            temporary = path.with_suffix(".json.tmp")
            temporary.write_text(json.dumps(window, separators=(",", ":")))
            temporary.replace(path)


class Pipeline:
    """One step of the loop: challenge, capture, submit, and report the verdict.

    This is what the scheduler calls when a timeframe's candle is due. It
    returns the backend's own answer, with `verification` set to what the cycle
    recorded, so the loop's health is the backend's verdict and never this
    process's opinion of it.
    """

    def __init__(
        self, backend: Backend, capture: SyntheticCapture | Mt5FileCapture,
        approvals: ApprovalMirror | None = None,
        terminal_bridge=None,
    ) -> None:
        self.backend = backend
        self.capture = capture
        self.approvals = approvals
        self.terminal_bridge = terminal_bridge
        self._last_report = 0.0

    def sync(self, status: str = "STARTING") -> dict:
        """Heartbeat once and mirror the approval windows it reports."""
        answer = self.backend.heartbeat(status)
        if self.approvals is not None:
            self.approvals.update(answer.get("approvals"))
        return answer

    def confirm_deployment(self) -> None:
        """Ask the backend what it is, before every cycle request.

        A synthetic capture is submitted only to a deployment that says, itself,
        that it is the synthetic demo. A non-answer or a `5xx` settles nothing
        about identity and is reported as unavailability, not as a mismatch.
        """
        answer = self.sync("CONFIRMING")
        deployment = str(answer.get("deployment") or "")
        if deployment != self.capture.source:
            raise CycleUnavailable(
                BACKEND_NOT_SYNTHETIC if self.capture.source == SYNTHETIC_DEPLOYMENT
                else NOT_AUTHORIZED, f"deployment.{deployment or 'unknown'}"[:47]
            )
        if self.capture.source == REAL_DEPLOYMENT and answer.get("market_data") != "BROKER":
            raise CycleUnavailable(NOT_AUTHORIZED, "broker-only backend required")

    def __call__(self, timeframe: str, bar_open_utc: datetime) -> dict:
        issued = self.backend.challenge(timeframe)
        challenge = str(issued.get("challenge") or "")
        if len(challenge) != 32:
            raise CycleUnavailable(OBSERVATION_REFUSED, "challenge.malformed")
        capture = self.capture(timeframe, challenge)
        if isinstance(self.capture, Mt5FileCapture):
            history = self.capture.history(timeframe)
            if self.terminal_bridge is not None:
                try:
                    self.terminal_bridge.refresh_state()
                except CycleUnavailable:
                    raise
                except (AgentError, OSError, ValueError) as failure:
                    raise CycleUnavailable(CAPTURE_FAILED, "demo.state.refresh") from failure
            observed = self.backend.observe(timeframe, capture, history)
            if self.terminal_bridge is not None:
                # A command this decision queued is delivered on this very pass.
                self.terminal_bridge.hurry()
                self.terminal_bridge.draw(timeframe, observed)
        else:
            observed = self.backend.observe(timeframe, capture)
        state = str(observed.get("state") or "")
        if state == "CAPTURED_UNVERIFIED":
            return {"verification": "UNVERIFIED", "direction": None,
                    "bar_open_utc": None, "execution": None}
        if state != "OBSERVED":
            # The backend refused, and said why. The loop records the refusal
            # against this candle and does not retry it.
            raise CycleUnavailable(state[:47] or OBSERVATION_REFUSED,
                                   str(observed.get("detail") or "")[:47])
        cycle = observed.get("cycle") or {}
        _ = bar_open_utc
        return {
            "verification": cycle.get("verification") or "UNKNOWN",
            "direction": cycle.get("direction"),
            "bar_open_utc": cycle.get("bar_open_utc"),
            "execution": (observed.get("execution") or {}).get("state"),
        }

    def observer(self, document: dict) -> None:
        """Report the loop's own state to the backend, at most once a minute.

        The website reads it to show whether this host is observing. It is a
        report: it decides nothing, and a failure to send it is written to
        stderr rather than raised, because reporting must not stop monitoring.
        """
        import time

        if self.terminal_bridge is not None:
            before = (self.terminal_bridge.fault, self.terminal_bridge.mobile_pairing)
            try:
                self.terminal_bridge.tick()
                self.terminal_bridge.fault = None
            except (CycleUnavailable, AgentError, OSError, ValueError) as failure:
                self.terminal_bridge.fault = str(getattr(
                    failure, "detail", "") or failure or type(failure).__name__)[:80]
                print(json.dumps({"at_utc": datetime.now(UTC).isoformat(),
                                  "bridge": "DEGRADED", "reason":
                                  getattr(failure, "reason", type(failure).__name__),
                                  "detail": getattr(failure, "detail", str(failure))[:47]}),
                      file=sys.stderr)

            if (self.terminal_bridge.fault, self.terminal_bridge.mobile_pairing) != before:
                self._last_report = float("-inf")  # the owner is waiting on exactly this

        if time.monotonic() - self._last_report < REPORT_SECONDS:
            return
        self._last_report = time.monotonic()
        try:
            answer = self.backend.heartbeat(
                str(document.get("health") or "UNKNOWN"),
                {
                    "health": document.get("health"),
                    "reason": document.get("reason"),
                    "heartbeat_utc": document.get("heartbeat_utc"),
                    "heartbeat_expires_utc": document.get("heartbeat_expires_utc"),
                    "timeframes": document.get("timeframes"),
                    "timeframes_monitored": document.get("timeframes_monitored"),
                },
                self._host_report(),
            )
            if self.approvals is not None:
                self.approvals.update(answer.get("approvals"))
        except (CycleUnavailable, AgentError) as failure:
            print(
                json.dumps({"report": "FAILED", "reason": getattr(failure, "reason", "")}),
                file=sys.stderr,
            )


    def _host_report(self) -> dict | None:
        if self.terminal_bridge is None:
            return None
        from mt5 import demo_terminal

        return {"profile": os.environ.get("VSIGNAL_BROKER_PROFILE") or "default",
                "terminal_fault": self.terminal_bridge.fault,
                **self.terminal_bridge.observed(),
                "mobile_gate": demo_terminal.HOST_MOBILE_SEND_AUTHORIZED,
                "mobile_pairing": self.terminal_bridge.mobile_pairing,
                "command_gate": demo_terminal.HOST_DEMO_COMMAND_AUTHORIZED,
                "notifier": self.terminal_bridge.notifier(),
                "refusal": self.terminal_bridge.refusal()}


# --- command line -------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vsignal-agent",
        description="Observe this account's own completed candles and submit them.",
    )
    parser.add_argument("--backend", default=DEFAULT_BACKEND, help="backend base URL")
    commands = parser.add_subparsers(dest="command", required=True)

    enroll = commands.add_parser("enroll", help="redeem an enrollment code for this host")
    enroll.add_argument("--code", required=True, help="the single-use code from the website")
    enroll.add_argument("--label", default=None, help="a name for this host")

    run = commands.add_parser("run", help="run the observation loop")
    run.add_argument("--state", type=Path, required=True, help="durable loop state file")
    run.add_argument("--timeframe", action="append", choices=("M15", "H1"))
    run.add_argument("--synthetic-capture", action="store_true")
    run.add_argument("--mt5-files", type=Path, help="owner-approved terminal MQL5/Files directory")
    run.add_argument("--demo-bridge", action="store_true", help="separately approved Demo bridge")
    run.add_argument("--max-consecutive-mismatches", type=int)
    run.add_argument("--max-missed-bars", type=int)
    run.add_argument("--max-provider-calls-per-day", type=int)
    run.add_argument("--tick-seconds", type=float, default=5.0)
    run.add_argument("--grace-seconds", type=int)
    run.add_argument("--cycle-timeout-seconds", type=int, default=60)
    run.add_argument("--log", type=Path, default=None, help="log path prefix to bound")
    run.add_argument("--ticks", type=int, default=None, help="bounded run, for tests")

    status = commands.add_parser("status", help="print what the state file supports")
    status.add_argument("--state", type=Path, required=True)

    identity = commands.add_parser("device", help="print this host's fingerprint")
    _ = identity
    account = commands.add_parser("account-readonly", help="submit a validated read-only MT5 export")
    account.add_argument("--snapshot", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    device = device_fingerprint()
    if args.command == "device":
        print(json.dumps({"device_id": device}))
        return 0
    if args.command == "status":
        print(
            json.dumps(
                report(
                    args.state,
                    datetime.now(UTC),
                    lock_held=SingleInstance.held(args.state),
                ),
                sort_keys=True,
            )
        )
        return 0
    if args.command == "enroll":
        backend = Backend(args.backend, device=device)
        issued = backend.redeem(args.code, args.label)
        # The token is printed once, for the operator to put in their own
        # environment. It is not written to a file by this process.
        print(
            json.dumps(
                {
                    "result": "ENROLLED",
                    "agent_id": issued["agent_id"],
                    "device_id": device,
                    "agent_token": issued["agent_token"],
                    "next": f"export {TOKEN_ENV}=<the token above>",
                }
            )
        )
        return 0

    if args.command == "account-readonly":
        if not REAL_ACCOUNT_EXPORT_AUTHORIZED:
            print(json.dumps({"result": "unavailable", "reason": "REAL_CAPTURE_NOT_AUTHORIZED"}))
            return 2
        from mt5.account_export import broker_snapshot, observe

        token = os.environ.get(TOKEN_ENV, "")
        if len(token) < 32:
            raise AgentError(f"{TOKEN_ENV} must hold this agent's token")
        snapshot = broker_snapshot(observe(args.snapshot, now=datetime.now(UTC)))
        print(json.dumps(Backend(args.backend, token=token, device=device).account_readonly(snapshot)))
        return 0

    if args.synthetic_capture and args.mt5_files is not None:
        raise AgentError("choose exactly one capture source")
    if args.mt5_files is not None and not REAL_CAPTURE_AUTHORIZED:
        print(json.dumps({"result": "unavailable", "reason": "REAL_CAPTURE_NOT_AUTHORIZED"}))
        return 2
    if args.demo_bridge and (args.mt5_files is None or not REAL_ACCOUNT_EXPORT_AUTHORIZED):
        print(json.dumps({"result": "unavailable", "reason": "DEMO_BRIDGE_NOT_AUTHORIZED"}))
        return 2
    declared_bounds = (
        args.max_consecutive_mismatches, args.max_missed_bars,
        args.max_provider_calls_per_day,
    )
    if args.mt5_files is not None and any(value is None for value in declared_bounds):
        raise AgentError("approved D5 monitoring bounds are required for MT5 capture")
    if args.mt5_files is None and any(value is not None for value in declared_bounds):
        raise AgentError("D5 monitoring bounds apply to MT5 capture only")
    try:
        bounds = Bounds(*declared_bounds) if args.mt5_files is not None else None
    except ValueError as cause:
        raise AgentError(str(cause)) from cause
    if not args.synthetic_capture and args.mt5_files is None:
        print(json.dumps({"result": "unavailable", "reason": SYNTHETIC_REQUIRED}))
        return 2
    token = os.environ.get(TOKEN_ENV, "")
    if len(token) < 32:
        raise AgentError(f"{TOKEN_ENV} must hold this agent's token")
    refusal = SyntheticCapture.refusal() if args.synthetic_capture else ""
    if refusal:
        # The flag says what this run is; the engine's own guard has to agree,
        # in this process, before a single candle is attempted.
        print(
            json.dumps(
                {
                    "result": "unavailable",
                    "reason": "SYNTHETIC_CAPTURE_REFUSED",
                    "detail": refusal,
                }
            )
        )
        return 2
    timeframes = tuple(args.timeframe or (("M15", "H1") if args.mt5_files else ("M15",)))
    limits = Limits(
        tick_seconds=args.tick_seconds,
        grace_seconds=(args.grace_seconds if args.grace_seconds is not None
                       else 3 if args.mt5_files else 1),
        cycle_timeout_seconds=args.cycle_timeout_seconds,
    )
    mirror = ApprovalMirror(args.state.parent / "approvals", timeframes)
    backend = Backend(args.backend, token=token, device=device)
    terminal_bridge = None
    if args.demo_bridge:
        from mt5.demo_terminal import TerminalBridge

        binding = os.environ.get("VSIGNAL_MT5_DEMO_BINDING", "")
        login = os.environ.get("VSIGNAL_MT5_DEMO_LOGIN", "")
        terminal_bridge = TerminalBridge(
            backend, args.mt5_files, binding, login,
            mobile_state=args.state.parent,
            # The host's own copy of the native session grant, written by the launcher.
            session_path=args.state.parent / "demo-execution-session.json",
        )
    pipeline = Pipeline(
        backend, SyntheticCapture() if args.synthetic_capture else Mt5FileCapture(
            args.mt5_files,
            # This host profile's own terminal. A capture naming another is refused here.
            identity=(os.environ.get("VSIGNAL_MT5_DEMO_SERVER") or "Monex-Demo",
                      os.environ.get("VSIGNAL_MT5_DEMO_SYMBOL") or "XAUUSD.m")),
        mirror, terminal_bridge,
    )
    with SingleInstance(args.state):
        state = State(args.state, timeframes)
        dropped = trim_logs(args.log, state.document, datetime.now(UTC))
        halt = open_session(state, timeframes, datetime.now(UTC), limits)
        if halt:
            print(
                json.dumps(
                    {
                        "result": "HALTED",
                        "reason": halt,
                        "state": str(args.state),
                        "log_bytes_dropped": dropped,
                        "recover": (
                            "python -m mt5.local_gold_scheduler recover --state <path> "
                            "--confirm"
                        ),
                    }
                )
            )
            return 0
        # Seeded before the first tick, and refreshed with every report, so
        # the loop blocks on an absent approval rather than on not having asked
        # yet. An approval granted or withdrawn on the website takes effect
        # here within one report interval.
        try:
            pipeline.sync()
        except (CycleUnavailable, AgentError) as failure:
            print(
                json.dumps(
                    {"startup_report": "FAILED", "reason": getattr(failure, "reason", "")}
                ),
                file=sys.stderr,
            )
        from app.platform import market_hours

        scheduler = Scheduler(
            state,
            timeframes,
            cycle=pipeline,
            # The flag above is the operator saying what this run is; this is
            # the backend itself having to agree, before any cycle request.
            confirm_backend=lambda _timeframe: pipeline.confirm_deployment(),
            # The window the backend reported, mirrored locally. The approval
            # itself stays in the account's workspace on the backend.
            policies=dict(mirror.paths),
            mode=MODE_MT5_BROKER if args.mt5_files is not None else "SYNTHETIC",
            bounds=bounds,
            limits=limits,
            observer=pipeline.observer,
            closed=(lambda moment: market_hours.closed(args.mt5_files / "VSignalDemoState.json",
                                                       moment))
            if args.mt5_files is not None else lambda _moment: False,
        )
        scheduler.install_signals()
        outcome = scheduler.run(ticks=args.ticks)
        now = datetime.now(UTC)
        trim_logs(args.log, state.document, now)
        close_session(state, now)
    print(json.dumps({**outcome, "state": str(args.state), "device_id": device}))
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    try:
        raise SystemExit(main())
    except (AgentError, SchedulerError) as refusal:
        print(json.dumps({"result": "error", "reason": str(refusal)[:300]}), file=sys.stderr)
        raise SystemExit(2) from refusal
