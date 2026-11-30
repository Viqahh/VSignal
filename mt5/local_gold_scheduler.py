"""G8A: the owner-local monitoring scheduler. Independent M15 and H1 boundaries.

What was missing was not another protocol but the *caller that keeps calling*.
`local_gold_runner.run` watches a bounded number of windows and exits; the
engine runs a cycle only when something asks for one; and the Gold Monitor page
asks only while a browser tab is open. So nothing in the system crossed a
candle boundary on its own, and the status view said so honestly
(`scheduler: NONE`).

This module is that caller. It adds no monitoring rule, no comparison, no
threshold and no decision: every verdict still comes from the engine's own
`/cycle`, and every bound it enforces is either the candle boundary itself or a
bound stated here as an engineering limit (how often to wake, how long to grace
a boundary, how long one attempt may take).

Scope, deliberately narrow:

* **It never produces or carries evidence.** `local_gold_runner.Backend` — the
  transport that would carry a real terminal capture — stays disabled exactly
  as it is; nothing here imports, re-enables or replaces it. The scheduler's
  own client speaks one route, `/cycle`, which acquires nothing and decides
  nothing: it records the verdict the engine already established for a candle.
* **It never sends an order, a notification or a provider request.** Simulated
  auto execution stays off by default and is not wired to this loop.
* **It invents no candle.** A bar nobody cycled stays missed: it is counted and
  reported, never back-filled, because a trading decision about a candle that
  has passed is a stale decision and replaying it would be a lie about when it
  was made.
* **One attempt per (timeframe, completed bar).** The claim is written durably
  *before* the attempt, so a crash mid-cycle is reported `INTERRUPTED` and is
  never retried. A missed cycle is safe; a duplicated one is not.

Health is one of `RUNNING`, `STOPPED`, `DEGRADED` or `BLOCKED`, and it is the
scheduler's own state — never the owner's manual session. An open manual
session is not monitoring, and a scheduler that has not ticked is not running,
whatever its last written state said.

Fail-closed, in every case without a cycle and without a guess: an absent,
unreadable, expired, not-yet-valid or wrong-timeframe policy is `BLOCKED`; a
clock that moved backwards or drifted away from the monotonic source is
`BLOCKED` for that tick, because the candle it would name cannot be trusted; an
unavailable backend, an unavailable source, a stale quote, a failed attempt and
a timed-out attempt are `DEGRADED` — the loop keeps its boundaries and the bar
is not retried.
"""

from __future__ import annotations

import errno
import json
import os
import re
import signal
import stat
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from mt5.host_files import lock as file_lock
from mt5.host_files import open_private, read_at, unlock, write_at
from mt5.local_gold_bridge import WINDOWS, Bounds, window_open

# Health, exactly as the owner's dashboard reports it.
RUNNING = "RUNNING"
STOPPED = "STOPPED"
DEGRADED = "DEGRADED"
BLOCKED = "BLOCKED"

# Why. Each is reported verbatim, so a reader never has to infer the cause.
POLICY_ABSENT = "POLICY_ABSENT"
POLICY_UNREADABLE = "POLICY_UNREADABLE"
POLICY_EXPIRED = "POLICY_EXPIRED"
POLICY_NOT_YET_VALID = "POLICY_NOT_YET_VALID"
POLICY_TIMEFRAME = "POLICY_TIMEFRAME"
CLOCK_WENT_BACKWARDS = "CLOCK_WENT_BACKWARDS"
CLOCK_DRIFT = "CLOCK_DRIFT"
# The clock gate refuses one tick; it is not a verdict about a candle. Once a
# reading agrees with the monotonic source again the refusal is spent, so these
# two reasons are the only ones a later trustworthy tick may clear.
CLOCK_ANOMALIES = (CLOCK_WENT_BACKWARDS, CLOCK_DRIFT)
BACKEND_UNAVAILABLE = "BACKEND_UNAVAILABLE"
BACKEND_NOT_SYNTHETIC = "BACKEND_NOT_SYNTHETIC"
# MT5_BROKER mode. Each is a separate proof the backend itself has to supply
# before a cycle is requested, so a target that is merely loopback and
# owner-authorized is still refused.
BACKEND_NOT_BROKER_ONLY = "BACKEND_NOT_BROKER_ONLY"
BROKER_SOURCE_INVALID = "BROKER_SOURCE_INVALID"
# The capture for the candle about to be cycled has not arrived yet. Ordinary
# between a candle closing and its capture being submitted, so it is a wait and
# not a fault: the bar is left unclaimed and the next tick asks again.
AWAITING_CAPTURE = "AWAITING_CAPTURE"
SESSION_NOT_RUNNING = "SESSION_NOT_RUNNING"
BACKEND_TRADE_ELIGIBLE = "BACKEND_TRADE_ELIGIBLE"
POLICY_NOT_BROKER_ONLY = "POLICY_NOT_BROKER_ONLY"
BOUNDS_EXHAUSTED = "BOUNDS_EXHAUSTED"
SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
CYCLE_TIMEOUT = "CYCLE_TIMEOUT"
CYCLE_FAILED = "CYCLE_FAILED"
CYCLE_REFUSED = "CYCLE_REFUSED"
MISSED_BARS = "MISSED_BARS"
INTERRUPTED = "INTERRUPTED"
WAITING_FOR_BOUNDARY = "WAITING_FOR_BOUNDARY"
BAR_ALREADY_HANDLED = "BAR_ALREADY_HANDLED"
# A session that starts this long after its first completed candle closed
# skips that candle: it can no longer be captured fresh, and it was never
# due inside the session.
SESSION_START_FRESH_SECONDS = 60
NO_BAR_YET = "NO_BAR_YET"
MARKET_CLOSED = "MARKET_CLOSED"
SHUTDOWN_SIGNAL = "SHUTDOWN_SIGNAL"
STOP_REQUESTED = "STOP_REQUESTED"
HEARTBEAT_STALE = "HEARTBEAT_STALE"
STATE_UNREADABLE = "STATE_UNREADABLE"
# G8B2A. A process that died without writing its own exit crashed, and a start
# that finds the previous session unclosed is the only evidence of it there can
# be. `CRASH_RECOVERED` is the gap that crash left in monitoring, carried on the
# timeframes exactly like an interrupted claim; `CRASH_LOOP_HALTED` is the
# restart budget spent, after which this scheduler refuses to run until an
# operator recovers it by hand.
CRASH_RECOVERED = "CRASH_RECOVERED"
CRASH_LOOP_HALTED = "CRASH_LOOP_HALTED"

# A verdict that is not VERIFIED is no evidence that monitoring is healthy, so
# it degrades rather than passing for a good cycle. `MISSED` is the engine's own
# word for a candle no cycle ran for, and it is not this scheduler claiming one.
HEALTHY_VERIFICATIONS = ("VERIFIED",)
# MT5_BROKER mode adds the broker-first verdict, and adds it **here only**.
# `BROKER_VERIFIED` means the engine decided from the monitored terminal's own
# candles with no external provider: enough to record a monitoring cycle, and
# never enough to execute. This tuple is read in one place, where a recorded
# cycle is counted, and nowhere near an alert, a reservation or an order -- the
# engine's own execution gates keep comparing against the literal "VERIFIED",
# so a backend that answers `BROKER_VERIFIED` monitors and cannot trade.
BROKER_MONITORING_VERIFICATIONS = ("VERIFIED", "BROKER_VERIFIED")

MODE_SYNTHETIC = "SYNTHETIC"
MODE_MT5_BROKER = "MT5_BROKER"

STATE_VERSION = 1
MAX_STATE_BYTES = 65536
# Crash timestamps are kept, never pruned away by a recovery, so the history
# stays readable; the bound is what keeps the state document small.
MAX_CRASH_HISTORY = 32

# G8B2B. The transition ring. 64 entries, because a transition is written only
# when a health or reason actually changes — not once per tick — so ordinary
# operation produces a handful a day and 64 covers several days, while the
# whole document (both timeframes, 32 crash stamps and a full ring of
# worst-case entries) stays an order of magnitude inside MAX_STATE_BYTES. A
# bigger ring would buy history this file is not the right place for; that is
# what the launchd logs are for.
MAX_HISTORY = 64
MAX_REASON_CHARS = 64
# A reason is a code by construction, but `read_policy_window` puts `str(OSError)`
# into one, and that carries a filesystem path — an account name with it. So a
# detail is kept only when it looks like a code or a chain of exception type
# names, and is dropped otherwise. An allowlist, so an unforeseen detail fails
# closed and is simply absent rather than durably recorded.
SAFE_DETAIL = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,47}\Z")

# What a transition entry can be. `STATE` is one timeframe's health changing;
# the rest are the process's own lifecycle and carry no timeframe.
EVENT_STARTED = "STARTED"
EVENT_STATE = "STATE"
EVENT_CRASH = "CRASH_RECOVERED"
EVENT_HALTED = "CRASH_LOOP_HALTED"
EVENT_RECOVERED = "RECOVERED"
EVENT_STOPPED = "STOPPED"
EVENT_LOG_TRIMMED = "LOG_TRIMMED"
EVENT_SESSION = "SESSION_STARTED"

# Reasons that mean "nothing is due", which is the steady state of a healthy
# scheduler and not a transition. Without this the ring would fill with the
# churn between them — three entries a candle, the whole ring spent in an
# afternoon — and the faults worth keeping would be pushed out by it.
IDLE_REASONS = (WAITING_FOR_BOUNDARY, BAR_ALREADY_HANDLED, NO_BAR_YET, MARKET_CLOSED)
MAX_POLICY_BYTES = 4096
# A policy file states a window; these are the only fields this module reads,
# and it reads them to decide whether to run at all, never to compare prices.
POLICY_FIELDS = ("approval_id", "timeframe", "valid_from_utc", "valid_until_utc")
# MT5_BROKER mode reads four more, and still only to decide whether to run at
# all. Each anchors an approval the broker-only path cannot proceed without:
# the broker's UTC/DST proof, the right to read that source, and the host-clock
# proof that makes a host-observed capture admissible. A policy that names none
# of them is a policy for something else.
BROKER_POLICY_FIELDS = (
    "utc_dst_proof_id",
    "source_rights_id",
    "host_clock_proof_id",
    "max_host_clock_drift_seconds",
)

# An identity answer is a small object. The broker-only one is a status view,
# which carries a few cycles, so it is read with the same bound the engine's
# own policy reader uses rather than a four-kilobyte one.
MAX_IDENTITY_BYTES = 65536
BROKER_EVIDENCE_VALID = "BROKER_EVIDENCE_VALID"

LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
CYCLE_ROUTE = "/api/local/gold"
# The backend must say what it is, and the engine's own router cannot say it.
# This path exists only on the synthetic demo fixture
# (`tests/local_gold/demo_server.py`), so a normal owner-local engine answers
# 404 and is refused. A command-line flag is the operator's intent; this is the
# target's own answer, which is the only thing that can settle the question.
SYNTHETIC_PATH = "/synthetic-demo"
SYNTHETIC_ROUTE = f"{CYCLE_ROUTE}{SYNTHETIC_PATH}"
SYNTHETIC_MARKER = "SYNTHETIC_DEMO"


class SchedulerError(RuntimeError):
    """A condition the owner must resolve. Never retried in a loop."""


class CycleUnavailable(RuntimeError):
    """One attempt did not produce a verdict. Carries the reason code."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class Limits:
    """Engineering bounds. Not approvals, and every one of them is finite.

    `tick_seconds` is how often the loop looks at the clock; `grace_seconds` is
    how long after a boundary a cycle waits, so the engine has settled on the
    same completed candle; `cycle_timeout_seconds` bounds one attempt;
    `max_clock_drift_seconds` is how far the wall clock may disagree with the
    monotonic source across one tick before the tick is refused.

    `restart_budget` and `crash_window_seconds` are the G8B2A crash-loop bound:
    how many crashes may be observed inside one window before this scheduler
    stops letting itself be relaunched. launchd's own `ThrottleInterval` is 30s,
    so a budget of 3 inside 15 minutes is reached by a process that dies on
    start and by nothing a working scheduler does.
    """

    tick_seconds: float = 5.0
    grace_seconds: int = 20
    cycle_timeout_seconds: int = 60
    max_clock_drift_seconds: int = 60
    shutdown_seconds: float = 10.0
    restart_budget: int = 3
    crash_window_seconds: int = 900

    def __post_init__(self) -> None:
        if not 0 < self.tick_seconds <= 300:
            raise ValueError("bounded tick interval required")
        if not 0 <= self.grace_seconds <= 300:
            raise ValueError("bounded boundary grace required")
        if not 0 < self.cycle_timeout_seconds <= 600:
            raise ValueError("bounded cycle timeout required")
        if not 0 < self.max_clock_drift_seconds <= 3600:
            raise ValueError("bounded clock drift tolerance required")
        if not 0 < self.shutdown_seconds <= 120:
            raise ValueError("bounded shutdown wait required")
        if not 0 < self.restart_budget <= 100:
            # Finite, and never zero: one crash must still be recoverable.
            raise ValueError("finite restart budget required")
        if not 0 < self.crash_window_seconds <= 86400:
            raise ValueError("bounded crash observation window required")


@dataclass(frozen=True)
class PolicyWindow:
    """The part of an approved policy that decides whether to run at all."""

    approval_id: str
    timeframe: str
    valid_from_utc: datetime
    valid_until_utc: datetime


def _policy_cause(cause: BaseException) -> str:
    """Name a policy failure by its type, and never by its message.

    `str(OSError)` carries the path it failed on — and an owner-local path
    carries the account name — while a `ValueError` from a date parse carries
    the file's own contents. Both of those reach `frame["reason"]`, which is
    durable and is read by the engine's status API, so only the type is
    reported: the same rule `_transport` already applies to transport
    failures, applied at the one place that was still exempt from it.

    `errno` is kept where there is one, because which refusal the OS gave is
    the diagnosis — `ELOOP` for a symlinked policy, `ENOTDIR` for a path whose
    parent is a file — and the subclass alone does not always say. Both are
    fixed constants, so neither can carry a path.
    """
    code = getattr(cause, "errno", None)
    if isinstance(code, int):
        return f"{type(cause).__name__}:{errno.errorcode.get(code, code)}"
    return type(cause).__name__


def read_policy_window(
    path: Path | None, timeframe: str, *, broker_only: bool = False
) -> PolicyWindow:
    """Read one approved-policy file, or say exactly why it is unusable.

    Defensive on purpose and identical in spirit to the engine's own reader: a
    symlink, a non-regular file, an oversized file, malformed JSON, a missing
    field, an inverted window or an approval for another timeframe are all
    refusals, never defaults. Nothing here is inferred from a file's absence.
    """
    if path is None:
        raise CycleUnavailable(POLICY_ABSENT, f"no approved policy configured for {timeframe}")
    try:
        fd = open_private(path, os.O_RDONLY)
    except OSError as cause:
        raise CycleUnavailable(POLICY_ABSENT, _policy_cause(cause)) from cause
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_POLICY_BYTES:
            raise CycleUnavailable(POLICY_UNREADABLE, "policy file is not a small regular file")
        raw = os.read(fd, MAX_POLICY_BYTES + 1)
    except OSError as cause:
        raise CycleUnavailable(POLICY_UNREADABLE, _policy_cause(cause)) from cause
    finally:
        os.close(fd)
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("policy file must be an object")
        fields = {name: data[name] for name in POLICY_FIELDS}
        window = PolicyWindow(
            approval_id=str(fields["approval_id"]),
            timeframe=str(fields["timeframe"]),
            valid_from_utc=_utc(datetime.fromisoformat(str(fields["valid_from_utc"]))),
            valid_until_utc=_utc(datetime.fromisoformat(str(fields["valid_until_utc"]))),
        )
    except (KeyError, TypeError, ValueError, UnicodeError) as cause:
        # The message would quote the file's own contents back; the type says
        # what kind of malformed it was, which is what a reader can act on.
        raise CycleUnavailable(POLICY_UNREADABLE, _policy_cause(cause)) from cause
    if not window.approval_id.strip():
        raise CycleUnavailable(POLICY_UNREADABLE, "policy names no approval")
    if window.valid_from_utc >= window.valid_until_utc:
        raise CycleUnavailable(POLICY_UNREADABLE, "policy window is inverted or empty")
    if broker_only:
        # MT5_BROKER mode: the policy has to name the broker-only approvals, or
        # this scheduler has no business cycling against a real terminal. The
        # engine validates every field in full; this reads only whether the
        # approval exists, because that is what decides running at all.
        missing = [
            name for name in BROKER_POLICY_FIELDS
            if not str(data.get(name) or "").strip()
        ]
        if missing:
            raise CycleUnavailable(POLICY_NOT_BROKER_ONLY, f"policy names no {missing[0]}")
    if window.timeframe != timeframe:
        # An approval for one timeframe authorizes nothing for another.
        # Named only when it is a timeframe this module knows. The field is
        # the file's own content, and an unbounded echo of it would reach the
        # status API and the 64 KB state cap alike.
        covers = window.timeframe if window.timeframe in WINDOWS else "another timeframe"
        raise CycleUnavailable(POLICY_TIMEFRAME, f"policy covers {covers}")
    return window


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("UTC timestamp required")
    return value


def period(timeframe: str) -> timedelta:
    if timeframe not in WINDOWS:
        raise ValueError("unmonitored timeframe")
    return timedelta(seconds=WINDOWS[timeframe])


def completed_bar(now: datetime, timeframe: str) -> datetime:
    """The latest candle of `timeframe` this host clock says is finished.

    The engine's own rule, reached through the bridge's `window_open`, so the
    bar this scheduler names is the bar the engine is completing. Host UTC
    only: no broker offset is read, inferred or needed here.
    """
    return window_open(_utc(now), timeframe) - period(timeframe)


# --------------------------------------------------------------------------- #
# Durable state
# --------------------------------------------------------------------------- #


def _blank(timeframe: str) -> dict:
    return {
        "timeframe": timeframe,
        "health": STOPPED,
        "reason": "",
        "last_bar_utc": None,
        "last_cycle_utc": None,
        "last_outcome": None,
        "in_flight_bar_utc": None,
        "missed_bars": 0,
        # MT5_BROKER: the mismatch streak an owner bound is measured against.
        # Zero in synthetic mode, where no bound reads it.
        "consecutive_unhealthy": 0,
        "cycles_attempted": 0,
        "cycles_recorded": 0,
    }


class State:
    """One small JSON file, replaced atomically, holding everything to recover.

    SQLite would buy transactions this has no use for: there is one writer, the
    document is a few hundred bytes and every transition is a whole-document
    replacement. What recovery actually needs is that a reader never sees a
    torn document and that a claim is on disk before the attempt it claims —
    `os.replace` after `fsync` gives both, and the engine's status reader needs
    nothing but `json.load`.
    """

    def __init__(self, path: Path, timeframes: Iterable[str] = ()):
        self.path = Path(path)
        if not self.path.is_absolute():
            raise SchedulerError("absolute scheduler state path required")
        self.document = self._load()
        for timeframe in timeframes:
            if timeframe not in WINDOWS:
                raise SchedulerError(f"unmonitored timeframe: {timeframe}")
            self.document["timeframes"].setdefault(timeframe, _blank(timeframe))

    def _load(self) -> dict:
        try:
            raw = self.path.read_bytes()
        except OSError:
            return {"version": STATE_VERSION, "timeframes": {}}
        if len(raw) > MAX_STATE_BYTES:
            raise SchedulerError("scheduler state file is oversized")
        try:
            document = json.loads(raw)
        except (ValueError, UnicodeError) as cause:
            raise SchedulerError("scheduler state file is unreadable") from cause
        if not isinstance(document, dict) or document.get("version") != STATE_VERSION:
            raise SchedulerError("scheduler state file is not this version")
        frames = document.get("timeframes")
        if not isinstance(frames, dict):
            raise SchedulerError("scheduler state file is malformed")
        return document

    def frame(self, timeframe: str) -> dict:
        return self.document["timeframes"][timeframe]

    def save(self) -> None:
        """Replace the document atomically. A reader sees one version or the other."""
        payload = json.dumps(self.document, sort_keys=True).encode()
        if len(payload) > MAX_STATE_BYTES:
            raise SchedulerError("scheduler state grew past its bound")
        temporary = self.path.with_name(f".{self.path.name}.{os.getpid()}.tmp")
        fd = open_private(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, payload)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporary, self.path)
        if os.name == "nt":
            return  # A directory is not an fsync-able file handle on Windows.
        directory = os.open(self.path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)  # The rename itself must survive a power loss.
        finally:
            os.close(directory)


class SingleInstance:
    """An advisory lock so two schedulers never drive the same state.

    `flock` is the native POSIX answer and releases itself when the process
    dies, however it dies — which is exactly what a crashed scheduler needs,
    since a pid file alone cannot tell a dead pid from a recycled one.

    The holder also writes its own pid into the lock file, immediately after
    acquiring the lock and therefore under it. That makes the lock the one
    authority on *who* is running: the state document is written a moment later
    by the first tick, so between a restart and that tick the document still
    names the process that was replaced. `Stop` cross-checks the two and
    refuses when they disagree, which is the only way to be sure a signal goes
    to this scheduler and not to whatever now holds a recycled pid.
    """

    def __init__(self, path: Path):
        self.path = Path(f"{path}.lock")
        self.pid: int | None = None
        self._fd: int | None = None

    def __enter__(self) -> SingleInstance:
        fd = open_private(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            file_lock(fd, nonblocking=True)
        except OSError as cause:
            os.close(fd)
            raise SchedulerError("another scheduler already holds this state file") from cause
        self.pid = os.getpid()
        # Under the lock, so a reader that finds the lock held is reading the
        # pid of the process that holds it and of no other.
        os.ftruncate(fd, 0)
        write_at(fd, f"{self.pid}\n".encode("ascii"), 0)
        os.fsync(fd)
        self._fd = fd
        return self

    def __exit__(self, *_exc: object) -> None:
        if self._fd is not None:
            # The pid is cleared before the lock is released: a free lock file
            # must never name anybody.
            try:
                os.ftruncate(self._fd, 0)
                os.fsync(self._fd)
            except OSError:
                pass  # Releasing the lock matters more than tidying the file.
            unlock(self._fd)
            os.close(self._fd)
            self._fd = None
        self.pid = None

    @staticmethod
    def inspect(path: Path) -> tuple[bool, int | None]:
        """Whether some process holds the lock, and which pid it recorded.

        Probed without taking the lock for keeps. `(True, None)` means a
        scheduler is running but has not recorded a usable pid — an ambiguous
        identity, which callers must refuse rather than guess at.
        """
        lock = Path(f"{path}.lock")
        try:
            fd = open_private(lock, os.O_RDWR)
        except OSError:
            return False, None
        try:
            try:
                file_lock(fd, nonblocking=True)
            except OSError:
                recorded = read_at(fd, 32, 0).decode("ascii", "replace").strip()
                return True, int(recorded) if recorded.isdigit() else None
            unlock(fd)
            return False, None
        finally:
            os.close(fd)

    @classmethod
    def held(cls, path: Path) -> bool:
        """Whether some process holds the lock."""
        return cls.inspect(path)[0]
    # The probe takes and releases the lock, so it must not run inside the
    # scheduler process that already holds it.


# --------------------------------------------------------------------------- #
# The scheduler
# --------------------------------------------------------------------------- #


Cycle = Callable[[str, datetime], dict]


class Scheduler:
    """Independent completed-bar scheduling for each timeframe it is given.

    `cycle(timeframe, bar_open_utc)` is the only outward call: it must ask the
    owner-local engine for one cycle of exactly that candle and return the
    engine's own answer. It may raise `CycleUnavailable` with a reason code.
    Nothing else about it is this class's business, which is what keeps the
    disabled evidence transport out of the loop entirely.
    """

    def __init__(
        self,
        state: State,
        timeframes: Iterable[str],
        *,
        cycle: Cycle,
        confirm_backend: Callable[[str], None],
        policies: dict[str, Path | None],
        mode: str = MODE_SYNTHETIC,
        bounds: Bounds | None = None,
        limits: Limits | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        observer: Callable[[dict], None] | None = None,
        closed: Callable[[datetime], bool] = lambda _moment: False,
    ):
        self.timeframes = tuple(timeframes)
        if not self.timeframes or any(frame not in WINDOWS for frame in self.timeframes):
            raise SchedulerError("one or more monitored timeframes required")
        if len(set(self.timeframes)) != len(self.timeframes):
            raise SchedulerError("a timeframe is scheduled twice")
        self.state = state
        self.limits = limits or Limits()
        self._cycle = cycle
        # Required, with no default: what the target is may not be assumed by
        # this class and may not be left out by a caller. It is asked again
        # before every cycle request, for the timeframe that cycle is for.
        self._confirm = confirm_backend
        if mode not in (MODE_SYNTHETIC, MODE_MT5_BROKER):
            raise SchedulerError("an authorized monitoring mode is required")
        # MT5_BROKER is the owner-authorized broker-only monitoring mode. It
        # changes three things and nothing else: the policy must name the
        # broker-only approvals, the backend must prove it is a running
        # monitoring-only broker target, and `BROKER_VERIFIED` counts as a
        # recorded monitoring cycle. It grants nothing about execution.
        self._mode = mode
        self._broker = mode == MODE_MT5_BROKER
        self._healthy = (
            BROKER_MONITORING_VERIFICATIONS if self._broker else HEALTHY_VERIFICATIONS
        )
        if self._broker and bounds is None:
            # D5 is a gate, not a default: no approved bounds, no broker mode.
            raise SchedulerError("approved monitoring bounds (D5) required for MT5_BROKER")
        if not self._broker and bounds is not None:
            raise SchedulerError("monitoring bounds apply to MT5_BROKER only")
        self._bounds = bounds
        self._policies = {frame: policies.get(frame) for frame in self.timeframes}
        self._clock = clock
        self._monotonic = monotonic
        self._sleep = sleep
        self._previous: tuple[datetime, float] | None = None
        # A reporting hook, called with this process's own state document after
        # each tick's heartbeat. It cannot influence scheduling: it is called
        # after every decision of the tick is made and written, and anything it
        # raises is discarded here, because a reporting failure must not be able
        # to stop monitoring. Recording its own failures is its business.
        self._observer = observer
        # Whether the broker's own published sessions say the market is closed at
        # an instant. Unknown is open: an unexplained gap stays a missed candle.
        self._closed = closed
        self.stopping = ""
        for frame in self.timeframes:
            self.state.document["timeframes"].setdefault(frame, _blank(frame))

    # -- health ----------------------------------------------------------- #

    def _set(self, frame: dict, health: str, reason: str) -> None:
        """Set one timeframe's health, and record it if it actually changed.

        Every health write in this class goes through here, which is what makes
        the G8B2B history complete without a second bookkeeping path — and the
        comparison is what keeps a heartbeat every five seconds from writing a
        thousand identical entries.

        Two things are recorded: the health changing, and a *fault* reason
        changing under an unchanged health — `DEGRADED/CYCLE_TIMEOUT` and
        `DEGRADED/MISSED_BARS:2` are different facts about different candles.
        The idle reasons are not, however often they churn: "waiting for the
        boundary" and "that bar is handled" are what a healthy scheduler says
        all day, and recording them would spend the ring on nothing.
        """
        before, before_reason = frame.get("health", ""), frame.get("reason", "")
        frame["health"], frame["reason"] = health, reason
        explained = reason != before_reason and reason and reason not in IDLE_REASONS
        if health == before and not explained:
            return
        record(
            self.state.document, self._clock(), EVENT_STATE,
            timeframe=str(frame.get("timeframe") or ""),
            before=str(before), after=health, reason=reason,
        )

    def _idle(self, frame: dict, reason: str) -> tuple[str, str]:
        """Health while nothing is due. Liveness never upgrades a verdict.

        A process that came back is running; the candle it last cycled is still
        whatever it was. So a `last_outcome` that is not a verified comparison
        keeps the timeframe `DEGRADED` with that outcome as the reason -- in
        MT5_BROKER mode a broker-only verdict is one of the verified ones, and
        in synthetic mode it is not -- however
        many times the process restarts and however long its last bar has been
        handled — otherwise a failed cycle would hide behind a restart and the
        status view would call a stale monitor healthy.

        A fault already latched on this timeframe (missed candles, say) is kept
        too. `RUNNING` is reached only when the last thing that actually
        happened was a good cycle, or nothing has happened yet.
        """
        outcome = frame.get("last_outcome")
        if isinstance(outcome, str) and outcome and outcome not in self._healthy:
            return DEGRADED, outcome
        if frame["health"] in (DEGRADED, BLOCKED):
            return str(frame["health"]), str(frame["reason"])
        return RUNNING, reason

    def _process_health(self) -> str:
        """The worst of what the timeframes report. Never better than any of them."""
        states = [self.state.frame(frame)["health"] for frame in self.timeframes]
        for health in (BLOCKED, DEGRADED, STOPPED):
            if health in states:
                return health
        return RUNNING

    def _heartbeat(self, now: datetime, health: str, reason: str = "") -> None:
        document = self.state.document
        document["pid"] = os.getpid()
        document["health"] = health
        document["reason"] = reason
        document["heartbeat_utc"] = now.isoformat()
        # A reader must be able to tell a running scheduler from a stale file
        # without guessing an interval, so the expiry is written down.
        document["heartbeat_expires_utc"] = (
            now + timedelta(seconds=max(3 * self.limits.tick_seconds, 30.0))
        ).isoformat()
        document.setdefault("started_utc", now.isoformat())
        document["timeframes_monitored"] = list(self.timeframes)
        self.state.save()

    # -- clock ------------------------------------------------------------ #

    def _clock_anomaly(self, now: datetime) -> str:
        """Whether this tick's clock reading can be trusted to name a candle."""
        mono = self._monotonic()
        previous = self._previous
        self._previous = (now, mono)
        if previous is None:
            return ""
        wall = (now - previous[0]).total_seconds()
        if wall < 0:
            return CLOCK_WENT_BACKWARDS
        if abs(wall - (mono - previous[1])) > self.limits.max_clock_drift_seconds:
            return CLOCK_DRIFT
        return ""

    # -- one pass --------------------------------------------------------- #

    def tick(self) -> dict[str, dict]:
        """Look at the clock once and act on every timeframe that is due.

        Each timeframe is judged, gated and recorded on its own: one blocked or
        degraded timeframe neither stops nor speeds up the other, and the two
        share nothing but this host clock.
        """
        now = self._clock()
        anomaly = self._clock_anomaly(now)
        outcomes: dict[str, dict] = {}
        for timeframe in self.timeframes:
            frame = self.state.frame(timeframe)
            if anomaly:
                # Fail closed for this tick: a clock that jumped cannot name the
                # candle, so no cycle is asked for and no bar is marked handled.
                self._set(frame, BLOCKED, anomaly)
                outcomes[timeframe] = {"action": "BLOCKED", "reason": anomaly}
                continue
            if frame["health"] == BLOCKED and frame["reason"] in CLOCK_ANOMALIES:
                # G8B1: after a sleep/wake this reading agrees with the
                # monotonic source again, so the candle it names can be trusted
                # and the spent refusal must not keep reading as a live block.
                # Only the clock's own reasons are cleared: a latched
                # verification outcome, a missed candle or a recovered
                # interruption is a fact about a candle and survives, because
                # `_idle` re-derives health from them a moment later.
                self._set(frame, RUNNING, "")
            outcomes[timeframe] = self._advance(timeframe, frame, now)
        self._heartbeat(now, self._process_health(), anomaly)
        self._report()
        return outcomes

    def _report(self) -> None:
        """Hand this tick's state to the reporting hook, if there is one."""
        if self._observer is None:
            return
        try:
            self._observer(self.state.document)
        except Exception:  # noqa: BLE001 - reporting never stops monitoring
            return

    def _advance(self, timeframe: str, frame: dict, now: datetime) -> dict:
        bar = completed_bar(now, timeframe)
        interrupted = self._settle_interrupted(frame, bar)
        if interrupted:
            # Reported the moment it is discovered, whether or not a bar is due
            # now: an interrupted cycle is a gap in monitoring on its own.
            self._set(frame, DEGRADED, INTERRUPTED)
        try:
            policy = read_policy_window(
                self._policies[timeframe], timeframe, broker_only=self._broker
            )
        except CycleUnavailable as refusal:
            # No approval window (monitoring switched off withdraws it too):
            # the active session, if any, has ended here.
            frame["session_anchor_utc"] = None
            self._set(frame, BLOCKED, f"{refusal.reason}: {refusal.detail}".strip(": "))
            return {"action": "BLOCKED", "reason": refusal.reason}
        if now < policy.valid_from_utc:
            frame["session_anchor_utc"] = None
            self._set(frame, BLOCKED, POLICY_NOT_YET_VALID)
            return {"action": "BLOCKED", "reason": POLICY_NOT_YET_VALID}
        if now > policy.valid_until_utc:
            # The G2 diagnostic policy expired; an expired approval is no
            # approval, and nothing here extends, renews or reuses one.
            frame["session_anchor_utc"] = None
            self._set(frame, BLOCKED, POLICY_EXPIRED)
            return {"action": "BLOCKED", "reason": POLICY_EXPIRED}
        if frame["health"] == BLOCKED and str(frame["reason"]).split(":")[0] in (
            POLICY_ABSENT, POLICY_UNREADABLE, POLICY_NOT_YET_VALID, POLICY_EXPIRED
        ):
            # The approval is here now, so its absence must not keep reading as a live block
            # (the approvals arrive one pass after a start). Outcomes are re-derived by `_idle`.
            self._set(frame, RUNNING, "")
        anchor = self._session(timeframe, frame, policy.approval_id, bar, now)
        spent = self._exhausted(frame)
        if spent:
            # Checked before anything is claimed, so a bound once reached stays
            # reached: this timeframe asks for no further cycle until an
            # operator intervenes, exactly as the capture loop stops itself.
            self._set(frame, BLOCKED, f"{BOUNDS_EXHAUSTED}:{spent}")
            return {"action": "BLOCKED", "reason": BOUNDS_EXHAUSTED}
        handled = _parse(frame.get("last_bar_utc"))
        if handled is not None and bar <= handled:
            # One cycle per completed bar, durably: a restart, a second tick or
            # an early wake never asks twice for the same candle.
            self._set(frame, *self._idle(frame, BAR_ALREADY_HANDLED))
            return {"action": "SKIPPED", "reason": BAR_ALREADY_HANDLED}
        if bar <= anchor:
            # Closed before this session could capture it fresh: never due here.
            self._set(frame, *self._idle(frame, WAITING_FOR_BOUNDARY))
            return {"action": "WAITING", "reason": WAITING_FOR_BOUNDARY}
        due_at = bar + period(timeframe) + timedelta(seconds=self.limits.grace_seconds)
        if self._closed(due_at):
            # The broker is closed when this candle would be read, so there is no
            # current price to verify it against. It was never due.
            self._set(frame, *self._idle(frame, MARKET_CLOSED))
            return {"action": "SKIPPED", "reason": MARKET_CLOSED}
        if now < due_at:
            self._set(frame, *self._idle(frame, WAITING_FOR_BOUNDARY))
            return {
                "action": "WAITING", "reason": WAITING_FOR_BOUNDARY,
                "due_utc": due_at.isoformat(),
            }
        try:
            # Asked for every cycle, not cached for the run: the process that
            # owns that port can change between one bar and the next, and a
            # cycle request is the thing being authorized here. Nothing is
            # claimed, counted or recorded if the answer is not the demo's.
            self._confirm(timeframe)
        except CycleUnavailable as refusal:
            # G8B1: a backend that never answered proved nothing, and a
            # capture that has not arrived yet is a wait. Both are recoverable
            # gaps in monitoring -- `DEGRADED`,
            # the bar simply missed, no cycle requested and no real engine
            # called. A backend that *did* answer and is not the synthetic demo
            # is proven, and stays `BLOCKED` however long it stays up.
            health = (
                DEGRADED
                if refusal.reason in (BACKEND_UNAVAILABLE, AWAITING_CAPTURE)
                else BLOCKED
            )
            self._set(frame, health, f"{refusal.reason}: {refusal.detail}".strip(": "))
            return {"action": health, "reason": refusal.reason}
        # Nothing handled yet counts nothing, as before; an old handled candle
        # from an earlier session counts only from this session's anchor.
        missed = self._account_missed(
            frame, timeframe, bar, None if handled is None else max(handled, anchor)
        )
        outcome = self._attempt(timeframe, frame, bar)
        if interrupted or missed:
            # A recovered interruption or a missed candle is still a gap in
            # monitoring, so a good cycle after one does not erase it.
            detail = INTERRUPTED if interrupted else f"{MISSED_BARS}:{missed}"
            self._set(frame, DEGRADED, detail)
            outcome["degraded"] = detail
        return outcome

    def _settle_interrupted(self, frame: dict, bar: datetime) -> bool:
        """Close out a claim whose attempt never reported. Never retried."""
        claimed = _parse(frame.get("in_flight_bar_utc"))
        if claimed is None:
            return False
        frame["in_flight_bar_utc"] = None
        frame["last_outcome"] = INTERRUPTED
        # The bar stays handled: a trading decision for a candle that has since
        # passed is stale, and a second attempt could duplicate the first.
        handled = _parse(frame.get("last_bar_utc")) or claimed
        frame["last_bar_utc"] = max(claimed, handled).isoformat()
        return True

    def _account_missed(
        self, frame: dict, timeframe: str, bar: datetime, handled: datetime | None
    ) -> int:
        """Count the candles nobody cycled. They are never back-filled."""
        if handled is None:
            return 0
        step = period(timeframe)
        gap = int((bar - handled) / step) - 1
        grace = timedelta(seconds=self.limits.grace_seconds)
        # A market week is at most 672 M15 candles; a longer gap is counted whole.
        if 0 < gap <= 2000:
            gap = sum(not self._closed(handled + (n + 1) * step + grace)
                      for n in range(1, gap + 1))
        if gap <= 0:
            return 0
        frame["missed_bars"] = int(frame.get("missed_bars", 0)) + gap
        return gap

    def _attempt(self, timeframe: str, frame: dict, bar: datetime) -> dict:
        """Claim the bar, ask for its cycle under a bound, record what came back."""
        frame["in_flight_bar_utc"] = bar.isoformat()
        frame["cycles_attempted"] = int(frame.get("cycles_attempted", 0)) + 1
        self.state.save()  # The claim is on disk before the attempt it claims.
        try:
            response = self._bounded(timeframe, bar)
        except CycleUnavailable as refusal:
            frame["in_flight_bar_utc"] = None
            frame["last_bar_utc"] = bar.isoformat()
            frame["last_outcome"] = refusal.reason
            frame["last_cycle_utc"] = self._clock().isoformat()
            self._set(frame, DEGRADED, f"{refusal.reason}: {refusal.detail}".strip(": "))
            return {
                "action": "ATTEMPTED", "bar_utc": bar.isoformat(), "reason": refusal.reason,
            }
        verification = str(response.get("verification") or "UNKNOWN")
        frame["in_flight_bar_utc"] = None
        frame["last_bar_utc"] = bar.isoformat()
        frame["last_outcome"] = verification
        frame["last_cycle_utc"] = self._clock().isoformat()
        if verification in self._healthy:
            frame["cycles_recorded"] = int(frame.get("cycles_recorded", 0)) + 1
            frame["consecutive_unhealthy"] = 0
            self._set(frame, RUNNING, "")
        else:
            frame["consecutive_unhealthy"] = int(frame.get("consecutive_unhealthy", 0)) + 1
            self._set(frame, DEGRADED, verification)
        outcome = {
            "action": "CYCLED", "bar_utc": bar.isoformat(), "verification": verification,
        }
        spent = self._exhausted(frame)
        if spent:
            # An owner bound reached stops this timeframe for good rather than
            # degrading it: the run has used up what it was approved for, and
            # nothing here renews an approval.
            self._set(frame, BLOCKED, f"{BOUNDS_EXHAUSTED}:{spent}")
            outcome["blocked"] = spent
        return outcome

    def _session(
        self, timeframe: str, frame: dict, approval_id: str, bar: datetime, now: datetime
    ) -> datetime:
        """The candle this active session counts missed bars from.

        Candles that closed while there was no active session -- monitoring
        off, approval absent, not yet valid or expired -- were never due, so
        they are not missed. A new owner approval is a new session and starts
        its bounds from zero; the old counts stay in the history. Re-entering
        the same approval only re-anchors, so a genuine gap inside an active
        session (agent down, backend unreachable) is still counted.
        """
        anchor = _parse(frame.get("session_anchor_utc"))
        if frame.get("session_approval_id") != approval_id:
            frame["session_approval_id"] = approval_id
            frame["missed_bars"] = 0
            frame["consecutive_unhealthy"] = 0
            anchor = None
        if anchor is None:
            # Broker evidence must be captured fresh; synthetic captures need not.
            fresh = not self._broker or now <= (
                bar + period(timeframe)
                + timedelta(seconds=self.limits.grace_seconds + SESSION_START_FRESH_SECONDS)
            )
            anchor = bar - period(timeframe) if fresh else bar
            frame["session_anchor_utc"] = anchor.isoformat()
            record(
                self.state.document, now, EVENT_SESSION, timeframe=timeframe,
                reason=f"FROM:{anchor.isoformat()}",
            )
        return anchor

    def _exhausted(self, frame: dict) -> str:
        """Which owner bound, if any, this timeframe has just reached.

        Inert outside MT5_BROKER mode, where there are no approved bounds to
        reach. `max_provider_calls_per_day` is deliberately not counted here:
        this scheduler calls no provider, so the only honest number it could
        report is zero, and a bound on it is enforced where the calls would be
        made rather than pretended at here.
        """
        if self._bounds is None:
            return ""
        if int(frame.get("consecutive_unhealthy", 0)) >= self._bounds.max_consecutive_mismatches:
            return "MAX_CONSECUTIVE_MISMATCHES"
        if int(frame.get("missed_bars", 0)) >= self._bounds.max_missed_bars:
            return "MAX_MISSED_BARS"
        return ""

    def _bounded(self, timeframe: str, bar: datetime) -> dict:
        """One attempt, with a finite wait and no retry of any kind.

        The call runs on its own thread so a backend that never answers cannot
        hold the loop past its bound. A thread that is still running when the
        bound expires is left to finish and its answer is discarded: the bar is
        already recorded as attempted, so a late answer can neither be counted
        twice nor turn a timed-out attempt into a verdict.
        """
        box: dict[str, object] = {}

        def call() -> None:
            try:
                box["response"] = self._cycle(timeframe, bar)
            except BaseException as cause:  # noqa: BLE001 - reported, never raised here
                box["error"] = cause

        worker = threading.Thread(target=call, name=f"cycle-{timeframe}", daemon=True)
        worker.start()
        worker.join(self.limits.cycle_timeout_seconds)
        if worker.is_alive():
            raise CycleUnavailable(
                CYCLE_TIMEOUT, f"no answer within {self.limits.cycle_timeout_seconds}s",
            )
        error = box.get("error")
        if isinstance(error, CycleUnavailable):
            raise error
        if error is not None:
            raise CycleUnavailable(CYCLE_FAILED, type(error).__name__)
        response = box.get("response")
        if not isinstance(response, dict):
            raise CycleUnavailable(CYCLE_FAILED, "cycle returned no verdict")
        return response

    # -- lifecycle -------------------------------------------------------- #

    def run(self, *, ticks: int | None = None) -> dict:
        """Tick until asked to stop, or for a bounded number of ticks in a test.

        Shutdown is graceful by construction: the stop flag is read between
        ticks, so a tick either happens whole or not at all, and the last thing
        written is `STOPPED` with the reason it stopped.
        """
        remaining = ticks
        while not self.stopping and (remaining is None or remaining > 0):
            if os.name == "nt" and _stop_requested(self.state.path):
                self.stopping = STOP_REQUESTED
                break
            self.tick()
            if remaining is not None:
                remaining -= 1
            if self.stopping or remaining == 0:
                break
            self._sleep(self._until_next())
        now = self._clock()
        for timeframe in self.timeframes:
            frame = self.state.frame(timeframe)
            if frame["health"] != BLOCKED:
                self._set(frame, STOPPED, self.stopping or "")
        record(self.state.document, now, EVENT_STOPPED, reason=self.stopping or "")
        self._heartbeat(now, STOPPED, self.stopping or "")
        return {"result": STOPPED, "reason": self.stopping, "ticks": ticks}

    def _until_next(self) -> float:
        """Sleep to the next boundary of any monitored timeframe, capped by the tick.

        Capped, not replaced: the tick interval is what makes a clock jump, a
        policy expiry and a shutdown signal visible within a bounded time even
        when the next boundary is an hour away.
        """
        now = self._clock()
        # The candle that just closed counts until its own grace is over: a pass that ends
        # inside the grace must not sleep past the moment the candle becomes due.
        soonest = min(
            wait
            for timeframe in self.timeframes
            for steps in (1, 2)
            if (wait := (
                completed_bar(now, timeframe)
                + steps * period(timeframe)
                + timedelta(seconds=self.limits.grace_seconds)
                - now
            ).total_seconds()) > 0
        )
        return max(0.0, min(self.limits.tick_seconds, soonest))

    def install_signals(self) -> None:
        """SIGTERM and SIGINT ask for a graceful stop; neither kills a tick."""

        def handler(number: int, _frame: object) -> None:
            self.stopping = f"{SHUTDOWN_SIGNAL}:{signal.Signals(number).name}"

        signal.signal(signal.SIGTERM, handler)
        signal.signal(signal.SIGINT, handler)


def _parse(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return _utc(datetime.fromisoformat(value))
    except ValueError:
        return None


# --------------------------------------------------------------------------- #
# G8B2B: bounding the launchd logs
# --------------------------------------------------------------------------- #
#
# `StandardOutPath` and `StandardErrorPath` grow for ever. They are the only
# place a hard crash leaves a traceback, so they cannot simply be pointed at
# /dev/null, and they are not this process's to reopen: **launchd** opens them,
# with `O_APPEND`, and holds those descriptors for the life of the job.
#
# That is why the usual rotation is wrong here, and wrong in a way that lies.
# Rename the file and launchd's descriptor follows the inode, so the job keeps
# writing to the renamed file and the "current" log stays empty for ever.
# Unlink it and the inode survives, unreachable, until the descriptor closes —
# the bytes are still on the disk, invisible to `du` and to the operator, and
# the "rotation" has bounded nothing at all. Neither can be fixed without
# making launchd reopen the file, which needs the job restarted.
#
# `O_APPEND` is also what makes the correct answer small: every write goes to
# the *current* end of the file, whatever that is, so truncating the file in
# place genuinely reclaims the space and launchd simply carries on at the new
# end. No descriptor is invalidated, no inode is orphaned, nothing is renamed,
# no helper process and no dependency. The tail is written back first, so the
# most recent diagnostics — the part worth having — survive the trim.
#
# The bound is applied at the session boundary, which is where the log actually
# grows: `run` prints once, at exit, and a crash writes one traceback, so the
# growth that matters is across restarts, and a crash loop is now itself
# bounded by G8B2A. The limitation that follows is stated in
# `docs/GOLD_MONITOR_LOCAL_EXECUTION.md` rather than papered over.

MAX_LOG_BYTES = 1_048_576
LOG_KEEP_BYTES = 131_072


def trim_log(
    path: Path, *, max_bytes: int = MAX_LOG_BYTES, keep_bytes: int = LOG_KEEP_BYTES
) -> int:
    """Bound one launchd log in place, keeping its tail. Returns the bytes dropped.

    In place, and deliberately: see the note above on why a rename or an unlink
    would bound nothing while launchd holds the descriptor. `O_NOFOLLOW` because
    a log path that has become a symlink is not a log this process will write
    through, and a non-regular file is left alone entirely.
    """
    if keep_bytes >= max_bytes:
        raise SchedulerError("a trimmed log must be smaller than its bound")
    try:
        fd = open_private(path, os.O_RDWR)
    except OSError:
        return 0  # No log, or not one this process may touch. Not an error.
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size <= max_bytes:
            return 0
        tail = read_at(fd, keep_bytes, info.st_size - keep_bytes)
        # Truncate first, then write the tail back at the front. launchd's
        # descriptor is O_APPEND, so its next write lands after the tail
        # rather than at the offset the file used to have.
        os.ftruncate(fd, 0)
        write_at(fd, tail, 0)
        os.fsync(fd)
        return info.st_size - len(tail)
    except OSError as cause:
        raise SchedulerError(f"could not bound the log at {path.name}: {cause}") from cause
    finally:
        os.close(fd)


def trim_logs(prefix: Path | None, document: dict, now: datetime) -> dict[str, int]:
    """Bound both of a job's streams, and record it when anything was dropped."""
    if prefix is None:
        return {}
    dropped = {
        suffix: trim_log(Path(f"{prefix}{suffix}")) for suffix in (".out", ".err")
    }
    total = sum(dropped.values())
    if total:
        record(document, now, EVENT_LOG_TRIMMED, reason=f"BYTES:{total}")
    return {suffix: count for suffix, count in dropped.items() if count}


# --------------------------------------------------------------------------- #
# G8B2B: the bounded transition history
# --------------------------------------------------------------------------- #
#
# `frame["health"]` says what a timeframe is now; it has never said how it got
# there. A scheduler that is `DEGRADED` this morning and was `DEGRADED` last
# night may have been steady throughout or may have flapped forty times, and
# the state document could not tell the two apart — which is exactly the
# question an operator asks first.
#
# So each change is appended to a bounded ring in the same document, under the
# same atomic replace, written only when a health or a reason actually changes.
# That last part is what keeps a tick from spamming it: the scheduler's health
# is written every tick, but `_set` compares before it records, so a thousand
# identical heartbeats add nothing.
#
# It is a history of *transitions*, not of cycles, prices or verdicts. No quote,
# no price, no account, no token and no path goes into it: the reason is reduced
# to its code, and a detail survives only if it looks like one.


def sanitize_reason(reason: object) -> str:
    """A reason fit for a durable record: its code, and a detail only if it is safe.

    The code is the part before the first `": "`, which is how every compound
    reason in this module is built. The detail after it is kept only when it
    matches `SAFE_DETAIL` — a chain of exception type names does, an `OSError`
    string carrying a path does not, and anything unforeseen does not either.
    """
    if not isinstance(reason, str) or not reason:
        return ""
    code, separator, detail = reason.partition(": ")
    code = code.strip()[:MAX_REASON_CHARS]
    if separator and SAFE_DETAIL.fullmatch(detail.strip()):
        return f"{code}: {detail.strip()}"[:MAX_REASON_CHARS]
    return code


def _ring(document: dict) -> list:
    """The ring, defensive about a document written by an older or broken build."""
    history = document.get("history")
    if not isinstance(history, list):
        history = []
        document["history"] = history
    return history


def history(document: dict) -> list[dict]:
    """The transition entries, oldest first. Only well-formed ones are returned."""
    return [entry for entry in _ring(document) if isinstance(entry, dict)]


def record(
    document: dict,
    now: datetime,
    event: str,
    *,
    timeframe: str = "",
    before: str = "",
    after: str = "",
    reason: object = "",
) -> dict:
    """Append one entry to the ring. Returns what was added.

    Deliberately unconditional. Whether something is a repeat worth dropping is
    a question only the caller can answer: two `STARTED` entries are two real
    starts and must both be kept, while a health written again unchanged is not
    a transition at all — and that one call site, `Scheduler._set`, compares
    before it records. A dedup here could not tell those apart.

    The ring is trimmed here rather than at save time, so the document can
    never grow past `MAX_STATE_BYTES` on the strength of its own history and
    `State.save` can never be the thing that fails because of it.
    """
    entry = {"at": now.isoformat(), "event": event}
    if timeframe:
        entry["timeframe"] = timeframe
    if before:
        entry["from"] = before
    if after:
        entry["to"] = after
    cleaned = sanitize_reason(reason)
    if cleaned:
        entry["reason"] = cleaned
    ring = _ring(document)
    ring.append(entry)
    del ring[:-MAX_HISTORY]
    return entry


# --------------------------------------------------------------------------- #
# G8B2A: crash-loop protection
# --------------------------------------------------------------------------- #
#
# launchd is still the supervisor, and nothing here re-implements one. What it
# cannot do is tell a scheduler that keeps dying from one that is working: with
# `KeepAlive {SuccessfulExit: false}` it relaunches every unsuccessful exit for
# ever, `ThrottleInterval` only spacing the attempts 30s apart. A crash loop was
# therefore silent, unbounded, and invisible in the state file.
#
# The bound is in this process, because it is the only party that knows what
# happened. A session opens by writing `clean_exit: false` and closes by writing
# `clean_exit: true`; a start that finds the previous session still open is the
# evidence — the only evidence there can be — that the process before it died
# without an exit path. Those crashes are timestamped and kept, the budget
# counts the ones inside the observation window, and once it is spent the
# scheduler halts: it records why, durably, and **exits 0**.
#
# Exit 0 is the whole launchd mechanism and not a claim of success: under
# `SuccessfulExit: false` a successful exit is precisely the one launchd does
# not relaunch. So the loop stops without a new plist key, without
# `launchctl unload`, and without this module retrying anything. `RunAtLoad` may
# start the process again at the next login; it reads the halt, says so and
# exits 0 again, which is one start and not a loop.


def _supervision(document: dict) -> dict:
    """The session block, defensive about a document written by an older build."""
    block = document.get("supervision")
    if not isinstance(block, dict):
        block = {}
        document["supervision"] = block
    if not isinstance(block.get("crashes"), list):
        block["crashes"] = []
    return block


def _crashes(block: dict) -> list[datetime]:
    """Every crash the history can vouch for, in order. Unparseable entries drop."""
    moments = [_parse(entry) for entry in block["crashes"]]
    return sorted(moment for moment in moments if moment is not None)


def halted_reason(state: State) -> str:
    """The durable halt a previous session recorded, or `""`."""
    halt = _supervision(state.document).get("halted")
    return halt if isinstance(halt, str) else ""


def open_session(
    state: State, timeframes: Iterable[str], now: datetime, limits: Limits
) -> str:
    """Record this start and say whether it may run. Returns the halt reason, or `""`.

    Called once per process, under the single-instance lock, before any tick.
    Three outcomes:

    * **Already halted.** A previous session spent the budget. Nothing is
      counted (so a relaunch cannot inflate the history), nothing is cleared,
      and the reason it recorded is returned unchanged until an operator
      recovers it by hand.
    * **Budget spent now.** The crashes inside the window reach the budget. The
      halt is written durably, every monitored timeframe is `BLOCKED` with it,
      and the caller must not tick.
    * **May run.** The start is recorded. If the previous session crashed, the
      timeframes carry `CRASH_RECOVERED` — a gap in monitoring, latched exactly
      like an interrupted claim, so liveness alone never reads as healthy and
      only a later good cycle clears it.
    """
    timeframes = tuple(timeframes)
    document = state.document
    block = _supervision(document)
    halted = halted_reason(state)
    if halted:
        return halted
    history = _crashes(block)
    crashed = block.get("clean_exit") is False
    if crashed:
        history.append(now)
    # The window bounds the budget; recovery moves the floor forward. Neither
    # drops an entry, so `crashes` stays a truthful record of every crash the
    # file has seen, bounded only by its own size limit.
    floor = now - timedelta(seconds=limits.crash_window_seconds)
    since = _parse(block.get("budget_from_utc"))
    if since is not None and since > floor:
        floor = since
    counted = [moment for moment in history if moment >= floor]
    block["crashes"] = [moment.isoformat() for moment in history[-MAX_CRASH_HISTORY:]]
    block["clean_exit"] = False
    block["last_start_utc"] = now.isoformat()
    # This process started now, whatever the one it replaced wrote.
    document["started_utc"] = now.isoformat()
    if len(counted) >= limits.restart_budget:
        return _halt(state, timeframes, now, f"{CRASH_LOOP_HALTED}:{len(counted)}")
    record(document, now, EVENT_STARTED)
    if crashed:
        reason = f"{CRASH_RECOVERED}:{len(counted)}"
        # Recorded per timeframe, because the gap is per timeframe: each one
        # lost whatever it was in the middle of, and the ring must say which.
        for timeframe in timeframes:
            frame = document["timeframes"].setdefault(timeframe, _blank(timeframe))
            before = str(frame.get("health") or "")
            frame["health"], frame["reason"] = DEGRADED, reason
            record(
                document, now, EVENT_CRASH, timeframe=timeframe,
                before=before, after=DEGRADED, reason=reason,
            )
    state.save()
    return ""


def close_session(state: State, now: datetime) -> None:
    """Close the session cleanly. The next start then knows this was no crash."""
    block = _supervision(state.document)
    block["clean_exit"] = True
    block["last_exit_utc"] = now.isoformat()
    state.save()


def _halt(state: State, timeframes: tuple[str, ...], now: datetime, reason: str) -> str:
    """Write the halt so every reader sees it, and so no reader sees a live process."""
    document = state.document
    block = _supervision(document)
    block["halted"] = reason
    block["halted_utc"] = now.isoformat()
    # This process does exit cleanly; it is the scheduler that is halted, and
    # the halt itself is what the next start reads, not an unclosed session.
    block["clean_exit"] = True
    record(document, now, EVENT_HALTED, reason=reason)
    for timeframe in timeframes:
        frame = document["timeframes"].setdefault(timeframe, _blank(timeframe))
        before = str(frame.get("health") or "")
        frame["health"], frame["reason"] = BLOCKED, reason
        record(
            document, now, EVENT_HALTED, timeframe=timeframe,
            before=before, after=BLOCKED, reason=reason,
        )
    document["pid"] = os.getpid()
    document["health"] = STOPPED
    document["reason"] = reason
    document["heartbeat_utc"] = now.isoformat()
    # Expired as it is written: nothing is ticking, so no reader may read this
    # document as a live scheduler, and the reason it reads is the halt.
    document["heartbeat_expires_utc"] = now.isoformat()
    document["timeframes_monitored"] = list(timeframes)
    state.save()
    return reason


def recover(state: State, now: datetime) -> dict:
    """Clear a halt so the scheduler may run again. Explicit, and no history is lost.

    The crash timestamps are kept; what moves is `budget_from_utc`, the floor
    the budget counts from. So a recovery is visible in the file forever, it
    cannot be mistaken for a scheduler that never crashed, and a scheduler that
    starts crashing again spends a fresh budget rather than inheriting a spent
    one. The halted frames are returned to `STOPPED` so the next tick derives
    health from what actually happened on each timeframe — a failed verification
    or a missed candle is a fact about a candle and survives this.
    """
    block = _supervision(state.document)
    halted = halted_reason(state)
    if not halted:
        return {"result": "NOT_HALTED", "reason": ""}
    block["halted"] = ""
    block["budget_from_utc"] = now.isoformat()
    block["recovered_utc"] = now.isoformat()
    block["recoveries"] = int(block.get("recoveries") or 0) + 1
    block["last_halt"] = halted
    block["clean_exit"] = True
    for name, frame in state.document["timeframes"].items():
        if isinstance(frame, dict) and frame.get("reason") == halted:
            frame["health"], frame["reason"] = STOPPED, ""
            record(
                state.document, now, EVENT_RECOVERED, timeframe=name,
                before=BLOCKED, after=STOPPED, reason=halted,
            )
    # The recovery itself, so the ring says an operator did this and when.
    record(state.document, now, EVENT_RECOVERED, reason=halted)
    state.document["health"] = STOPPED
    state.document["reason"] = ""
    state.save()
    return {
        "result": "RECOVERED",
        "cleared": halted,
        "crashes_on_record": len(block["crashes"]),
        "recoveries": block["recoveries"],
    }


# --------------------------------------------------------------------------- #
# Reporting
# --------------------------------------------------------------------------- #


def report(path: Path, now: datetime, *, lock_held: bool | None = None) -> dict:
    """What a reader may truthfully say about the scheduler from its state file.

    Written state is a claim about the past, so it is never taken as proof of a
    running process: a `RUNNING` document whose heartbeat has expired reports
    `STOPPED`, and a document nobody can read reports `STOPPED` too. Nothing
    here reports `RUNNING` because a manual session is open — that is the
    owner's own session and lives in its own field.
    """
    try:
        document = State(path).document
    except (SchedulerError, OSError):
        return {"state": STOPPED, "reason": STATE_UNREADABLE, "timeframes": {}}
    health = str(document.get("health") or STOPPED)
    reason = str(document.get("reason") or "")
    expires = _parse(document.get("heartbeat_expires_utc"))
    stale = expires is None or now > expires
    if health != STOPPED and (lock_held is False or stale):
        # A scheduler that stopped on purpose already wrote why, so its own
        # reason is kept; this only covers a document nobody is maintaining.
        health, reason = STOPPED, HEARTBEAT_STALE if stale else "NOT_RUNNING"
    frames = {
        name: {
            "health": STOPPED if health == STOPPED else str(frame.get("health") or STOPPED),
            "reason": str(frame.get("reason") or "") if health != STOPPED else reason,
            "last_bar_utc": frame.get("last_bar_utc"),
            "last_cycle_utc": frame.get("last_cycle_utc"),
            "last_outcome": frame.get("last_outcome"),
            "in_flight_bar_utc": frame.get("in_flight_bar_utc"),
            "missed_bars": int(frame.get("missed_bars", 0) or 0),
            "cycles_attempted": int(frame.get("cycles_attempted", 0) or 0),
            "cycles_recorded": int(frame.get("cycles_recorded", 0) or 0),
        }
        for name, frame in document["timeframes"].items()
        if isinstance(frame, dict)
    }
    supervision = document.get("supervision")
    supervision = supervision if isinstance(supervision, dict) else {}
    crashes = supervision.get("crashes")
    return {
        "state": health,
        "reason": reason,
        "pid": document.get("pid"),
        "started_utc": document.get("started_utc"),
        "heartbeat_utc": document.get("heartbeat_utc"),
        "heartbeat_expires_utc": document.get("heartbeat_expires_utc"),
        # G8B2A. Reported whatever the health is: a crash loop that halted is
        # not running, and the reader must be able to see why without being
        # told to go and read a log.
        "halted": supervision.get("halted") if isinstance(supervision.get("halted"), str) else "",
        "crashes": len(crashes) if isinstance(crashes, list) else 0,
        "recoveries": int(supervision.get("recoveries") or 0),
        # G8B2B. How the scheduler got here, oldest first and already bounded.
        "history": history(document),
        "timeframes": frames,
    }


# --------------------------------------------------------------------------- #
# The one outward call: `/cycle`, and nothing else
# --------------------------------------------------------------------------- #


def _identity_reason(status: int, unsuitable: str = BACKEND_NOT_SYNTHETIC) -> str:
    """Which refusal an answered identity status is.

    A `5xx` is the service failing, not an identity: a loopback target that
    answers 503 has told us its dependency is down, and nothing at all about
    whether it is the demo fixture. So it joins the transport failures as
    recoverable. Every other answered status — 404 from an engine with no such
    route, 401, 403, a redirect — is the target answering about *itself*, which
    settles the question against it -- `unsuitable` names what this run
    required and the target is not. The whole 5xx class is treated alike
    rather than a list of codes, because a proxy in front of the engine may
    pick any of them.
    """
    return BACKEND_UNAVAILABLE if 500 <= status <= 599 else unsuitable


def _transport(cause: BaseException) -> str:
    """Name a transport failure by its type, and by nothing else.

    `URLError` wraps the real failure, and the distinction the owner needs is
    which one it was: refused, unreachable, reset or timed out. Only type names
    are reported — a URL or a message could carry the host or the token, and a
    reason code is read by a dashboard, not debugged from.
    """
    inner = getattr(cause, "reason", None)
    if isinstance(inner, BaseException):
        return f"{type(cause).__name__}:{type(inner).__name__}"
    return type(cause).__name__


class _NoRedirect(HTTPRedirectHandler):
    """A redirect is never followed: the next hop is not the owner's backend."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102, ARG002
        return None


class CycleClient:
    """Asks the owner-local engine for one cycle of one named candle.

    This is **not** the evidence transport. It never issues a challenge, never
    carries a capture and never reports a source failure, so
    `local_gold_runner.Backend` — which does all three and is disabled until
    real monitoring is authorized — is untouched and unreachable from here. The
    engine's `/cycle` acquires no market data and decides nothing: it records,
    for the candle it is completing, the verdict already established for that
    candle. With no approved policy it records `UNAVAILABLE`, which is why this
    scheduler is safe to point at a synthetic backend and at nothing else.

    The owner token is read from the environment, never from a command line,
    so it does not appear in `ps` output.
    """

    def __init__(
        self,
        base_url: str,
        *,
        owner_token: str,
        opener: Callable[..., object] | None = None,
        timeout: float = 10.0,
    ):
        parts = urlsplit(base_url)
        if (
            parts.scheme != "http"
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
            or parts.path != CYCLE_ROUTE
            or (parts.hostname or "") not in LOOPBACK_HOSTS
        ):
            raise SchedulerError("loopback owner-local backend required")
        try:
            parts.port  # noqa: B018 - raises on a malformed or out-of-range port
        except ValueError as cause:
            raise SchedulerError("loopback owner-local backend required") from cause
        if len(owner_token) < 32:
            raise SchedulerError("local owner token required")
        self.base_url = base_url
        self._token = owner_token
        self._opener = opener or build_opener(_NoRedirect).open
        self._timeout = timeout

    def _identify(self, path: str, unsuitable: str) -> dict:
        """Read one loopback GET the backend answers about itself.

        Fail-closed in every direction: an unreachable target, a non-200, a
        body that is not an object and an unreadable body are all refusals, and
        no cycle is requested in any case.

        What the refusal is called depends on whether the target answered about
        itself. A 404, a wrong answer or an unreadable body is proof it is not
        what this run requires (`unsuitable`, blocked). A `5xx`, or no answer at
        all, proves nothing either way and is a recoverable outage
        (`BACKEND_UNAVAILABLE`, degraded).
        """
        request = Request(
            f"{self.base_url}{path}",
            method="GET",
            headers={"Authorization": f"Bearer {self._token}"},
        )
        try:
            with self._opener(request, timeout=self._timeout) as response:  # type: ignore[operator]
                if response.status != 200:
                    raise CycleUnavailable(
                        _identity_reason(response.status, unsuitable),
                        f"identity status {response.status}",
                    )
                answer = json.loads(response.read(MAX_IDENTITY_BYTES) or b"{}")
        except HTTPError as refusal:
            # An answer. A `5xx` says the service is failing and settles
            # nothing about identity, so it is recoverable; any other status is
            # the target answering about itself, which refuses it for good. A
            # 401 is one of those: a revoked owner token is the backend saying
            # this run is not authorized, not a transport fault.
            raise CycleUnavailable(
                _identity_reason(refusal.code, unsuitable), f"identity status {refusal.code}"
            ) from refusal
        except CycleUnavailable:
            raise
        except (URLError, OSError) as cause:
            # G8B1: no answer at all -- refused, unreachable, reset mid-read or
            # too late. Nothing identified itself either way, so this is the
            # transport being down and not evidence of a real engine. Still
            # fail-closed: no cycle is requested. `URLError` is listed first
            # for the reader; `HTTPError` is a subclass and is caught above.
            raise CycleUnavailable(BACKEND_UNAVAILABLE, _transport(cause)) from cause
        except Exception as cause:  # noqa: BLE001 - unproven is refused, whatever went wrong
            # An answer this module could not make sense of: proven unsuitable.
            raise CycleUnavailable(unsuitable, type(cause).__name__) from cause
        if not isinstance(answer, dict):
            raise CycleUnavailable(unsuitable, "backend did not describe itself")
        return answer

    def confirm_synthetic(self) -> None:
        """Make the backend state that it is the synthetic demo, or refuse it.

        `SYNTHETIC_PATH` is served by the demo fixture and is in no engine
        router, so a normal owner-local engine answers 404 here however valid,
        loopback and owner-authorized it is.

        The scheduler calls this before every cycle request, so this is what
        decides whether a request is built at all.
        """
        answer = self._identify(SYNTHETIC_PATH, BACKEND_NOT_SYNTHETIC)
        if answer.get("environment") != SYNTHETIC_MARKER:
            raise CycleUnavailable(
                BACKEND_NOT_SYNTHETIC, "backend does not identify as the synthetic demo"
            )

    def confirm_broker_only(self, timeframe: str) -> None:
        """Make the backend prove it is an authorized broker-only monitor.

        MT5_BROKER mode, and the counterpart of `confirm_synthetic`: the demo
        fixture is not accepted here and a real engine is not accepted either
        unless its own status view, for this timeframe, says all four things at
        once.

        * The broker evidence it holds is valid. A source this engine has
          invalidated -- a refused capture, a replay, an outage -- reports
          something else, and no cycle is requested for it.
        * A monitoring session is running. This is Start/Stop, read from the
          engine rather than assumed, so a Stop ends the cycling and a revoked
          owner token answers 401, which is a refusal and not an outage.
        * The capture for the candle now being completed has arrived. Until it
          does the evidence is for an earlier candle, which is an ordinary wait
          between a close and its capture, not a fault: `AWAITING_CAPTURE`
          leaves the bar unclaimed for the next tick instead of cycling it.
        * It is **not** trade eligible. A backend that claims execution
          eligibility is not the monitoring-only target this mode authorizes,
          so it is refused outright rather than cycled: nothing in this mode
          may be the thing that lets a real order be reached.

        Asked for every cycle, for the timeframe that cycle is for, so one
        timeframe's stopped or stale session never carries another.
        """
        query = "" if timeframe == "M15" else f"?timeframe={timeframe}"
        answer = self._identify(query, BACKEND_NOT_BROKER_ONLY)
        if answer.get("environment") == SYNTHETIC_MARKER:
            # The demo fixture is a synthetic-mode target. Pointing broker mode
            # at it would call its answers broker evidence.
            raise CycleUnavailable(
                BACKEND_NOT_BROKER_ONLY, "backend identifies as the synthetic demo"
            )
        if answer.get("source_invalid") is True:
            # Latched by the engine on a refused capture, a replay or an
            # outage, and cleared only by a valid one. Nothing is cycled
            # against a source the engine itself has disowned.
            raise CycleUnavailable(BROKER_SOURCE_INVALID, "broker source invalidated")
        if answer.get("running") is not True:
            raise CycleUnavailable(SESSION_NOT_RUNNING, "no monitoring session is running")
        if answer.get("trade_eligible") is not False:
            raise CycleUnavailable(
                BACKEND_TRADE_ELIGIBLE, "monitoring-only backend required"
            )
        if answer.get("broker_evidence_status") != BROKER_EVIDENCE_VALID:
            # Checked last, because it is the one condition that is expected to
            # be false for a moment every candle. The verdict is deliberately
            # not read here: the stored view still describes the previous
            # candle, and the verdict for this one is what the cycle produces.
            raise CycleUnavailable(AWAITING_CAPTURE, "no capture for this candle yet")

    def __call__(self, timeframe: str, bar_open_utc: datetime) -> dict:
        query = "" if timeframe == "M15" else f"?timeframe={timeframe}"
        request = Request(
            f"{self.base_url}/cycle{query}",
            data=json.dumps({"bar_open_utc": bar_open_utc.isoformat()}).encode(),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with self._opener(request, timeout=self._timeout) as response:  # type: ignore[operator]
                if response.status != 200:
                    raise CycleUnavailable(BACKEND_UNAVAILABLE, f"status {response.status}")
                answer = json.loads(response.read(262144) or b"{}")
        except HTTPError as refusal:
            # 409 is the engine refusing this candle (a boundary that moved, a
            # duplicate): a refusal, not an outage, and never retried.
            raise CycleUnavailable(
                CYCLE_REFUSED if refusal.code == 409 else BACKEND_UNAVAILABLE,
                f"status {refusal.code}",
            ) from refusal
        except CycleUnavailable:
            raise
        except Exception as cause:  # noqa: BLE001 - every transport failure is one reason
            raise CycleUnavailable(BACKEND_UNAVAILABLE, type(cause).__name__) from cause
        if not isinstance(answer, dict):
            raise CycleUnavailable(SOURCE_UNAVAILABLE, "engine returned no verdict")
        processed = str(answer.get("bar_open_utc") or "")
        if processed != bar_open_utc.isoformat():
            # The engine answered about another candle, so this is not the cycle
            # that was asked for and it is not recorded as one.
            # Bounded: this is the engine's own answer, read up to 256 KB,
            # and a reason is written into a document capped at 64 KB. An
            # unbounded echo would make `State.save` the thing that fails.
            raise CycleUnavailable(
                CYCLE_REFUSED, f"engine cycled {processed[:32] or 'nothing'}",
            )
        return answer


# --------------------------------------------------------------------------- #
# Command line
# --------------------------------------------------------------------------- #

# Which mode a run is, stated by the operator in the command. Neither flag is
# the check: in either mode the backend must itself answer as the target that
# mode authorizes, before any cycle is requested.
MODE_REQUIRED = (
    "a monitoring mode is required: pass --synthetic-backend or, for"
    " owner-authorized broker-only monitoring, --mt5-broker. The flag states"
    " intent and is not the check: in either mode the backend must itself"
    " answer as the target that mode authorizes before any cycle is requested."
)
BOUNDS_REQUIRED = (
    "approved monitoring bounds (D5) required for --mt5-broker:"
    " --max-consecutive-mismatches, --max-missed-bars and"
    " --max-provider-calls-per-day"
)
TOKEN_ENV = "VSIGNAL_LOCAL_GOLD_OWNER_TOKEN"

# The plist deliberately carries no owner token: a secret in a file launchd
# reads is a secret on disk in plain text. The owner adds
# VSIGNAL_LOCAL_GOLD_OWNER_TOKEN to EnvironmentVariables in a plist only they
# can read; without it the run refuses rather than cycling unauthenticated.
LAUNCHD_PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<!-- Add VSIGNAL_LOCAL_GOLD_OWNER_TOKEN to EnvironmentVariables below, in a
     plist only you can read (chmod 600). It is not printed here on purpose. -->
<dict>
  <key>Label</key><string>{label}</string>
  <key>ProgramArguments</key>
  <array>
{arguments}  </array>
  <key>WorkingDirectory</key><string>{directory}</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PYTHONPATH</key><string>{directory}</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <!-- Relaunch only an unsuccessful exit, no sooner than 30s apart. The
       crash-loop bound lives in the scheduler, which halts by exiting 0: under
       SuccessfulExit=false that is the one exit launchd does not relaunch, so
       no extra key is needed and `launchctl unload` is not required to stop a
       crash loop. Recover with `scheduler recover --state ... --confirm`. -->
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>{log}.out</string>
  <key>StandardErrorPath</key><string>{log}.err</string>
</dict>
</plist>
"""


def _pairs(values: list[str]) -> dict[str, Path | None]:
    """`M15=/abs/path` arguments. An absolute path, or the run is refused."""
    policies: dict[str, Path | None] = {}
    for item in values:
        timeframe, _, raw = item.partition("=")
        if timeframe not in WINDOWS or not raw:
            raise SchedulerError(f"--policy expects TIMEFRAME=PATH, got {item!r}")
        path = Path(raw)
        if not path.is_absolute():
            raise SchedulerError("--policy needs an absolute path")
        policies[timeframe] = path
    return policies


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Owner-local Gold monitoring scheduler (G8A)")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="tick until stopped; launchd supervises it")
    run_parser.add_argument("--state", type=Path, required=True, help="absolute state file path")
    run_parser.add_argument(
        "--timeframe", action="append", choices=sorted(WINDOWS), default=None,
        help="repeatable; each timeframe is scheduled independently (default M15)",
    )
    run_parser.add_argument(
        "--policy", action="append", default=[], metavar="TIMEFRAME=PATH",
        help="the approved policy file for one timeframe; absent means BLOCKED",
    )
    run_parser.add_argument(
        "--engine", default=f"http://127.0.0.1:8018{CYCLE_ROUTE}",
        help="loopback owner-local engine base route",
    )
    mode_group = run_parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--synthetic-backend", action="store_true",
        help="states intent. The backend must also identify itself as"
             " the synthetic demo, or every cycle is refused BACKEND_NOT_SYNTHETIC.",
    )
    mode_group.add_argument(
        "--mt5-broker", action="store_true",
        help="owner-authorized broker-only monitoring. States intent; the policy"
             " must name the broker-only approvals, the three D5 bounds must be"
             " given, and the backend must itself answer as a running,"
             " monitoring-only broker target before any cycle is requested."
             " Records monitoring cycles for BROKER_VERIFIED and authorizes"
             " nothing about execution.",
    )
    # D5, exactly as the capture loop takes them: explicit, positive, and for
    # the run they bound. Required by --mt5-broker and refused without it.
    run_parser.add_argument("--max-consecutive-mismatches", type=int)
    run_parser.add_argument("--max-missed-bars", type=int)
    run_parser.add_argument("--max-provider-calls-per-day", type=int)
    run_parser.add_argument(
        "--log", type=Path, default=None, metavar="PREFIX",
        help="the launchd log prefix, so PREFIX.out and PREFIX.err are bounded at"
             " every start; `launchd` passes this through for you",
    )
    run_parser.add_argument("--ticks", type=int, default=None, help="bounded tick count")
    run_parser.add_argument("--tick-seconds", type=float, default=Limits.tick_seconds)
    run_parser.add_argument("--grace-seconds", type=int, default=Limits.grace_seconds)
    run_parser.add_argument(
        "--cycle-timeout-seconds", type=int, default=Limits.cycle_timeout_seconds,
    )

    status_parser = sub.add_parser("status", help="what the state file truthfully supports")
    status_parser.add_argument("--state", type=Path, required=True)

    stop_parser = sub.add_parser("stop", help="ask a running scheduler to stop gracefully")
    stop_parser.add_argument("--state", type=Path, required=True)

    recover_parser = sub.add_parser(
        "recover", help="clear a crash-loop halt so the scheduler may run again",
    )
    recover_parser.add_argument("--state", type=Path, required=True)
    recover_parser.add_argument(
        "--confirm", action="store_true",
        help="required: recovery is an operator decision, never automatic",
    )

    plist_parser = sub.add_parser("launchd", help="print a launchd plist for this Mac")
    plist_parser.add_argument("--state", type=Path, required=True)
    plist_parser.add_argument("--label", default="com.vsignal.gold.scheduler")
    plist_parser.add_argument("--python", type=Path, required=True, help="interpreter to run")
    plist_parser.add_argument("--directory", type=Path, required=True, help="repository root")
    plist_parser.add_argument("--log", type=Path, required=True, help="log path prefix")
    plist_parser.add_argument(
        "--argument", action="append", default=[], help="extra `run` argument",
    )

    args = parser.parse_args(argv)
    try:
        return _dispatch(args)
    except SchedulerError as refusal:
        print(json.dumps({"result": "unavailable", "reason": str(refusal)}))
        return 2


def _dispatch(args) -> int:  # noqa: ANN001 - argparse namespace
    if args.command == "status":
        print(json.dumps(
            report(args.state, datetime.now(UTC), lock_held=SingleInstance.held(args.state)),
            sort_keys=True,
        ))
        return 0
    if args.command == "stop":
        return _stop(args.state)
    if args.command == "recover":
        return _recover(args.state, confirm=args.confirm)
    if args.command == "launchd":
        arguments = [
            str(args.python), "-m", "mt5.local_gold_scheduler", "run",
            "--state", str(args.state),
            # The job bounds its own streams, so the printed plist wires the
            # prefix it names into the command it supervises. An operator who
            # installs this plist gets the bound with no extra step.
            "--log", str(args.log),
            *args.argument,
        ]
        print(LAUNCHD_PLIST.format(
            label=args.label,
            arguments="".join(f"    <string>{item}</string>\n" for item in arguments),
            directory=args.directory,
            log=args.log,
        ), end="")
        return 0
    declared = (
        args.max_consecutive_mismatches,
        args.max_missed_bars,
        args.max_provider_calls_per_day,
    )
    if not args.synthetic_backend and not args.mt5_broker:
        print(json.dumps({"result": "unavailable", "reason": MODE_REQUIRED}))
        return 2
    bounds = None
    if args.mt5_broker:
        if any(value is None for value in declared):
            raise SchedulerError(BOUNDS_REQUIRED)
        try:
            bounds = Bounds(*declared)
        except ValueError as cause:
            raise SchedulerError(str(cause)) from cause
    elif any(value is not None for value in declared):
        raise SchedulerError("monitoring bounds only apply to --mt5-broker")
    mode = MODE_MT5_BROKER if args.mt5_broker else MODE_SYNTHETIC
    token = os.environ.get(TOKEN_ENV, "")
    if len(token) < 32:
        raise SchedulerError(f"{TOKEN_ENV} must hold the local owner token")
    timeframes = tuple(args.timeframe or ("M15",))
    limits = Limits(
        tick_seconds=args.tick_seconds,
        grace_seconds=args.grace_seconds,
        cycle_timeout_seconds=args.cycle_timeout_seconds,
    )
    client = CycleClient(args.engine, owner_token=token)
    with SingleInstance(args.state):
        state = State(args.state, timeframes)
        # G8B2B, under the lock and before this process writes a line of its
        # own: bound what the last sessions left behind. Done here because
        # across restarts is where these files actually grow.
        dropped = trim_logs(args.log, state.document, datetime.now(UTC))
        # G8B2A, before anything ticks and under the lock: record this start,
        # and refuse to run at all if a crash loop has spent the budget.
        halt = open_session(state, timeframes, datetime.now(UTC), limits)
        if halt:
            # A halted start writes nothing to the document — the halt is
            # already there and must not be edited by a process that will not
            # run — so what the trim dropped is reported here instead.
            print(json.dumps({
                "result": "HALTED", "reason": halt, "state": str(args.state),
                "log_bytes_dropped": dropped,
                "recover": "scheduler recover --state <path> --confirm",
            }))
            # 0 on purpose: `KeepAlive {SuccessfulExit: false}` relaunches only
            # an unsuccessful exit, so this is what ends the loop. It is not a
            # claim that the scheduler is healthy — the state file says
            # STOPPED with the halt reason, and the status view reads that.
            return 0
        scheduler = Scheduler(
            state,
            timeframes,
            cycle=client,
            # The flag above is the operator saying what this run is; this is
            # the backend itself having to agree, before any cycle request.
            confirm_backend=(
                client.confirm_broker_only if args.mt5_broker
                else lambda _timeframe: client.confirm_synthetic()
            ),
            policies=_pairs(args.policy),
            mode=mode,
            bounds=bounds,
            limits=limits,
        )
        scheduler.install_signals()
        outcome = scheduler.run(ticks=args.ticks)
        # Reached only by a graceful stop or a bounded run, so the next start
        # knows this process did not crash.
        now = datetime.now(UTC)
        trim_logs(args.log, state.document, now)
        close_session(state, now)
    print(json.dumps({**outcome, "state": str(args.state)}))
    return 0


def _recover(path: Path, *, confirm: bool) -> int:
    """Clear a halt by hand. Refused while a scheduler holds the state file.

    No process is signalled and no pid is read: a halt is cleared in a file, so
    the only thing that must be true is that nobody is ticking against it. The
    lock is that proof, and it is the same lock a scheduler takes — never a pid
    comparison, so this command can never reach an unrelated process.
    """
    if SingleInstance.held(path):
        raise SchedulerError("a scheduler holds this state file; stop it before recovering")
    state = State(path)
    if not halted_reason(state):
        print(json.dumps({"result": "NOT_HALTED", "reason": "no crash-loop halt to clear"}))
        return 0
    if not confirm:
        raise SchedulerError(
            "a crash-loop halt is recorded; re-run with --confirm to clear it."
            " Read `scheduler status` first: the crash history is kept and the"
            " scheduler will halt again if the cause is still there"
        )
    outcome = recover(state, datetime.now(UTC))
    print(json.dumps(outcome, sort_keys=True))
    return 0


def _stop_requested(path: Path) -> bool:
    request = Path(f"{path}.stop")
    try:
        fd = open_private(request, os.O_RDONLY)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    try:
        info = os.fstat(fd)
        raw = os.read(fd, 33)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 32:
            return True
    finally:
        os.close(fd)
    if raw != f"{os.getpid()}\n".encode("ascii"):
        return False  # a stop addressed to a prior holder cannot stop this one
    request.unlink(missing_ok=True)
    return True


def _stop(path: Path) -> int:
    """SIGTERM this scheduler, once its identity is established twice over.

    Three things must agree before a signal is sent, because a signal sent to
    the wrong pid is sent to an unrelated process:

    1. the lock must be held, which is the only proof that anything is running
       — a pid alone cannot tell a live scheduler from a recycled number;
    2. the lock file must name its holder, written by that holder under the
       lock;
    3. the state document must name the same pid.

    (2) and (3) disagree exactly when the document is stale — a scheduler was
    restarted and has not written its first heartbeat yet — so that case is
    refused as ambiguous rather than resolved by guessing. A free lock means
    nothing is running and nobody is signalled.
    """
    held, holder = SingleInstance.inspect(path)
    if not held:
        print(json.dumps({"result": STOPPED, "reason": "no scheduler holds this state file"}))
        return 0
    if holder is None or holder <= 0:
        raise SchedulerError("a scheduler holds the lock but recorded no usable pid")
    recorded = report(path, datetime.now(UTC)).get("pid")
    if not isinstance(recorded, int) or recorded <= 0:
        raise SchedulerError("state file names no scheduler process")
    if recorded != holder:
        # The lock holder is not the process the state names, so neither can be
        # signalled safely: the recorded pid may now belong to anything.
        raise SchedulerError(
            f"ambiguous scheduler identity: the lock is held by {holder}"
            f" but the state names {recorded}; retry once it has ticked"
        )
    if os.name == "nt":
        request = Path(f"{path}.stop")
        temporary = Path(f"{path}.stop.{os.getpid()}.part")
        fd = open_private(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, f"{holder}\n".encode("ascii"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporary, request)
        print(json.dumps({"result": STOP_REQUESTED, "pid": holder}))
        return 0
    try:
        # The lock is the liveness proof, so no separate signal-0 probe.
        os.kill(holder, signal.SIGTERM)
    except OSError as cause:
        raise SchedulerError(f"could not signal {holder}: {cause}") from cause
    print(json.dumps({"result": "SIGTERM", "pid": holder}))
    return 0


if __name__ == "__main__":  # pragma: no cover - owner-run entry point
    raise SystemExit(main())
