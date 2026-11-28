"""One-shot, read-only local snapshot relay. No terminal or provider calls.

The existing MT5-2A file has raw broker time only. This relay records local
UTC file-read provenance, not terminal capture UTC. The backend cannot verify
this snapshot or produce an alert without a separate trusted capture path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import stat
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

from app.platform.host_fs import open_private

from mt5.offline_compare import IDENTITY, parse_snapshot


def collect(
    path: Path,
    *,
    timeframe: str = "M15",
    before: datetime | None = None,
    after: datetime | None = None,
    clock: Callable[[], datetime] | None = None,
    identity: tuple[str, str] = IDENTITY,
) -> dict:
    """Read one snapshot and stamp the read with host UTC readings.

    `clock` replaces the wall clock for both stamps, so a caller that is
    witnessing the same read uses one clock throughout. It is read twice, once
    on each side of the file I/O: a reading taken before the read cannot
    describe when the read finished.
    """
    now = clock or (lambda: datetime.now(UTC))
    before = before or now()
    fd = open_private(path, os.O_RDONLY)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 32768:
            raise ValueError("unsafe snapshot")
        raw_bytes = os.read(fd, 32769)
        if len(raw_bytes) > 32768:
            raise ValueError("oversized snapshot")
        raw = raw_bytes.decode("utf-8-sig")
        modified = datetime.fromtimestamp(info.st_mtime, UTC)
    finally:
        os.close(fd)
    after = after or now()
    # The chart series skips non-trading periods, so a capture straddling a broker
    # session gap is valid evidence. The backend decides whether the snapshot's own
    # raw session schedule accounts for the missing candles, and never verifies a gap.
    parsed = parse_snapshot(raw, require_adjacent=False, identity=identity)
    fields = dict(line.split("=", 1) for line in raw.splitlines()[1:])
    if path.name != f"{SNAPSHOT_PREFIX[timeframe]}{fields['tick_time_msc_raw']}.txt":
        raise ValueError("snapshot filename does not match tick identity")
    # The observer names the timeframe it observed. A file without the field is
    # a legacy M15 capture; H1 is never inferred from a missing field.
    if fields.get("observed_timeframe", "M15") != timeframe:
        raise ValueError("snapshot observed another timeframe")
    sessions: dict[str, list[list[int]]] = {}
    for key, value in fields.items():
        if key.startswith("session."):
            start, end = (int(part) for part in value.split(","))
            sessions.setdefault(key.split(".")[1], []).append([start, end])
    candle = parsed[timeframe]
    return {
        "source": "VSigMonexSnapshot",
        "account_mode": "DEMO",
        "server": fields["server"],
        "symbol": fields["symbol"],
        "timeframe": timeframe,
        "chart_price_basis": fields["chart_price_basis"],
        "nonce": secrets.token_hex(16),
        "tick_time_msc_raw": int(fields["tick_time_msc_raw"]),
        "snapshot_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "bridge_read_before_utc": before.isoformat(),
        "bridge_read_after_utc": after.isoformat(),
        "file_modified_utc": modified.isoformat(),
        "terminal_capture_utc": None,
        "tick_time_server": datetime.strptime(  # noqa: DTZ007 - raw broker time
            fields["tick_time_server"], "%Y.%m.%d %H:%M:%S"
        ).isoformat(),
        "closed_open_server": candle["closed"].isoformat(),
        "running_open_server": candle["running"].isoformat(),
        "sessions": sessions,
        **({"capture_challenge": fields["capture_challenge"]}
           if "capture_challenge" in fields else {}),
        "bid": fields["bid"],
        "ask": fields["ask"],
        **{key: str(candle["ohlc"][key]) for key in ("open", "high", "low", "close")},
    }


def observe(directory: Path, timeout_seconds: int = 120, *, timeframe: str = "M15") -> dict:
    """Watch one new terminal-local file during a manual run; never infer tick UTC.

    Each timeframe watches only its own snapshot names, so a capture of one can
    never be witnessed, parsed or submitted as the other. The M15 prefix does
    not match an H1 file and vice versa, which is what keeps two observers
    running side by side independent of each other.
    """
    if timeframe not in SNAPSHOT_PREFIX:
        raise ValueError("unmonitored timeframe")
    pattern = f"{SNAPSHOT_PREFIX[timeframe]}*.txt"
    started_mono = time.monotonic_ns()
    started_utc = datetime.now(UTC)
    existing = {path.name for path in directory.glob(pattern)}
    deadline = started_mono + timeout_seconds * 1_000_000_000
    saw_new = False
    while time.monotonic_ns() < deadline:
        new = [path for path in directory.glob(pattern)
               if path.name not in existing]
        if len(new) > 1:
            raise ValueError("ambiguous new snapshots")
        if new:
            saw_new = True
            try:
                evidence = collect(new[0], timeframe=timeframe)
            except (OSError, UnicodeError, ValueError):
                time.sleep(0.1)  # The terminal may still be writing the new file.
                continue
            finished_utc = datetime.now(UTC)
            elapsed = time.monotonic_ns() - started_mono
            if finished_utc <= started_utc:
                raise ValueError("host clock moved backwards")
            return {
                **evidence,
                "host_observed_before_utc": started_utc.isoformat(),
                "host_observed_after_utc": finished_utc.isoformat(),
                "host_monotonic_elapsed_ns": elapsed,
            }
        time.sleep(0.1)
    if saw_new:
        # A file did appear and never parsed: that is a malformed snapshot.
        raise ValueError("new snapshot never became readable")
    # Nothing was written at all. The terminal, not the snapshot, is the problem.
    raise TimeoutError("no new snapshot observed")


CHALLENGE_FILE = "VSignal_MT5_2A_challenge.txt"
SNAPSHOT_GLOB = "VSignal_MT5_2A_XAUUSD_m_*.txt"
WINDOW_SECONDS = 900
# Per timeframe (G3/G4): its own observer instance, challenge file, snapshot
# names and window, so neither timeframe can consume, rotate or bind the
# other's capture. M15 keeps the accepted MT5-2A names unchanged.
CHALLENGE_FILES = {"M15": CHALLENGE_FILE, "H1": "VSignal_MT5_2A_H1_challenge.txt"}
SNAPSHOT_PREFIX = {"M15": "VSignal_MT5_2A_XAUUSD_m_", "H1": "VSignal_MT5_2A_H1_XAUUSD_m_"}
WINDOWS = {"M15": WINDOW_SECONDS, "H1": 3600}
# D2's approved design baseline is a 5 second observer timer, so the bridge
# looks again on the same cadence, bounded to one window's worth of attempts.
DEFAULT_BACKEND = "http://127.0.0.1:8018/api/local/gold/evidence"
POLL_SECONDS = 5.0
ARM_MARGIN_SECONDS = 60
MAX_OBSERVATION_SECONDS = 120
POLL_ATTEMPTS = 180
MAX_POLL_ATTEMPTS = 1000
MAX_WINDOWS = 192  # Two days of M15 slots: a fixture bound, never a schedule.
SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
INVALID_SNAPSHOT = "INVALID_SNAPSHOT"
SESSION_CLOSED = "SESSION_CLOSED"
# The two states the backend accepts as a source failure. A closed session is
# silence, not a failure, and is never reported as one.
UNBOUND = ("UNCHALLENGED", "CHALLENGE_MISMATCH")
REPORTABLE = (SOURCE_UNAVAILABLE, INVALID_SNAPSHOT)
MQL_DAYS = ("SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY")


def write_challenge(directory: Path, challenge: str, timeframe: str = "M15") -> Path:
    """Place one single-use nonce for the next manual script run.

    This is the only write this tool makes into the terminal-local folder, and
    it needs separate owner approval. It refuses to replace an existing
    challenge, so a stale one must be removed deliberately.
    """
    if len(challenge) != 32 or any(c not in "0123456789abcdef" for c in challenge):
        raise ValueError("invalid challenge")
    path = directory / CHALLENGE_FILES[timeframe]
    fd = open_private(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, challenge.encode("ascii"))
        os.fsync(fd)
    finally:
        os.close(fd)
    return path


def window_open(now: datetime, timeframe: str = "M15") -> datetime:
    """The host-UTC slot of this timeframe `now` falls in. Never a broker time."""
    if now.tzinfo is None or now.utcoffset() != timedelta(0):
        raise ValueError("UTC timestamp required")
    step = timedelta(seconds=WINDOWS[timeframe])
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight + (now - midnight) // step * step


def _session_overlap(start: datetime, end: datetime, calendar: dict) -> bool:
    """Any overlap of the half-open window with a raw broker session range.

    Mirrors the engine's own rule, including the lookback for a range that runs
    past midnight. Raw broker seconds only: this establishes no UTC offset.
    """
    for days_back in range(3):
        day = (start - timedelta(days=days_back)).date()
        midnight = datetime(day.year, day.month, day.day)  # noqa: DTZ001 - raw broker time
        for item in calendar.get(MQL_DAYS[(day.weekday() + 1) % 7], ()):
            from_seconds, to_seconds = (int(part) for part in item)
            if (
                midnight + timedelta(seconds=from_seconds) < end
                and start < midnight + timedelta(seconds=to_seconds)
            ):
                return True
    return False


def silent_state(
    opened: datetime,
    calendar: dict | None,
    offset_seconds: int | None,
    timeframe: str = "M15",
) -> str:
    """Why no snapshot arrived for this window.

    `SESSION_CLOSED` is only ever returned when an **approved** session
    calendar and an **approved** broker UTC offset together say this candle
    could not exist. Neither is approved today (D4 and G3), so a silent window
    stays `SOURCE_UNAVAILABLE`: nothing infers a closure from silence, and an
    outage is never reported as a quiet market.
    """
    if not calendar or offset_seconds is None:
        return SOURCE_UNAVAILABLE
    broker_open = (opened + timedelta(seconds=offset_seconds)).replace(tzinfo=None)
    closed = not _session_overlap(
        broker_open, broker_open + timedelta(seconds=WINDOWS[timeframe]), calendar
    )
    return SESSION_CLOSED if closed else SOURCE_UNAVAILABLE


def foreign_identity(path: Path) -> bool:
    """Whether the snapshot says outright that it is another broker or symbol.

    `collect` fills the identity in from constants, so the only place a foreign
    file declares itself is its own text. Read defensively: a file this cannot
    read stays an `INVALID_SNAPSHOT`, which is recoverable, rather than being
    reported as a different broker.
    """
    try:
        with open(path, encoding="utf-8-sig") as handle:
            text = handle.read(32769)
    except (OSError, UnicodeError):
        return False
    if len(text) > 32768:
        return False
    fields = dict(
        line.split("=", 1) for line in text.splitlines()[1:] if "=" in line
    )
    declared = tuple(
        fields.get(key) for key in ("account_mode", "server", "symbol")
    )
    return any(value is not None for value in declared) and declared != (
        "DEMO",
        "Monex-Demo",
        "XAUUSD.m",
    )


@dataclass(frozen=True)
class Bounds:
    """Owner monitoring bounds. D5 is PENDING, so these have no defaults.

    Every field must be given explicitly and be a positive integer. An absent
    bound is absent, never zero and never unlimited, and a value injected by a
    fixture authorizes nothing.
    """

    max_consecutive_mismatches: int
    max_missed_bars: int
    max_provider_calls_per_day: int

    def __post_init__(self) -> None:
        for name in (
            "max_consecutive_mismatches",
            "max_missed_bars",
            "max_provider_calls_per_day",
        ):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise ValueError(f"unapproved monitoring bound: {name}")


def rotate_challenge(
    directory: Path, challenge: str, previous: str | None, timeframe: str = "M15"
) -> Path:
    """Replace the challenge this monitor itself wrote, and nothing else.

    The previous nonce has to match byte for byte before the file is removed, so
    a challenge the owner placed by hand, or one left by another process, is
    never silently deleted.
    """
    path = directory / CHALLENGE_FILES[timeframe]
    if previous is not None and path.exists():
        try:
            held = path.read_text(encoding="ascii").strip()
        except (OSError, UnicodeError) as failure:
            raise ValueError("challenge file unreadable") from failure
        if held != previous:
            raise ValueError("challenge file was replaced by another writer")
        path.unlink()
    return write_challenge(directory, challenge, timeframe)


def monitor(
    directory: Path,
    *,
    windows: int,
    clock: Callable[[], datetime],
    sleep: Callable[[float], None] = time.sleep,
    poll_attempts: int = POLL_ATTEMPTS,
    poll_interval: float = POLL_SECONDS,
    submit: Callable[[dict], dict] | None = None,
    issue: Callable[[], str] | None = None,
    host_clock: Callable[[], datetime] | None = None,
    monotonic: Callable[[], int] = time.monotonic_ns,
    expected: Callable[[], datetime | None] | None = None,
    report: Callable[[str], None] | None = None,
    bounds: Bounds | None = None,
    calendar: dict | None = None,
    offset_seconds: int | None = None,
    timeframe: str = "M15",
    arm_margin_seconds: int = 0,
) -> dict:
    """Watch the terminal-local folder for one bound snapshot per completed candle.

    Fixture-driven and offline: the clock, the sleeper, the challenge issuer,
    the submission and the failure report are all injected, so a run that
    supplies none of them sends nothing anywhere.

    Per window, in this order: issue the nonce and publish it **before** the
    observer could capture anything, poll for a snapshot within a bounded
    number of attempts, then judge what arrived. A snapshot is accepted only if
    it echoes this window's nonce, so an unchallenged file — a manual capture,
    another process's, or an automatic one written without a request — is never
    taken for an automatic observation. With no `issue`, nothing can be bound
    and nothing is accepted; the run only reports what it saw.

    One cycle and one challenge per distinct host window of `timeframe`: if the clock has
    not left the slot already served, the loop waits a bounded number of
    attempts for it to and otherwise stops, so an early capture never buys a
    second cycle in the same window and the wait is never a busy loop.

    Snapshots already in the folder when the run starts are baselined and
    ignored: they belong to a manual capture or an earlier run, never to a
    challenge this run issued. Within a window, a file that does not echo this
    window's nonce is recorded and the bounded wait continues, so a leftover
    file cannot pass for a capture or cut the wait for the real one short.

    Candle identity is the snapshot's own raw `closed_open_server`. With an
    injected `expected` candle it must equal that candle exactly, which is the
    only way an offline fixture can refuse a future or cross-window bar;
    without one, identity is a bar at or before the last accepted one is refused,
    which covers a replay, a stale file, a second tick file for the same bar
    and a bar from an earlier window. Raw broker times are only ever compared
    with each other, so no UTC offset is inferred here or anywhere else.

    Backpressure: the newest unconsumed snapshot wins and the older unconsumed
    ones are accounted as skipped gaps, never back-filled.

    Host observation: with a `host_clock` the loop witnesses the arrival of the
    capture it accepts, the way MVP 1's `observe` witnesses a manual one. The
    lower bound is read **before this window's nonce exists**, so a file that
    echoes that nonce demonstrably arrived after it; the upper bound is read
    after the file has been parsed, and the elapsed time is measured on the
    monotonic source so the backend can check the wall clock against it. No
    timestamp is invented: without a `host_clock` nothing is witnessed and the
    evidence carries no observation, exactly as before. A host clock that did
    not move forward across the window makes the capture unusable rather than
    producing a claim it cannot support.

    Recovery: an unreadable snapshot, a failed submission and a verdict that is
    not `VERIFIED` all end that window only; the run continues. A file that
    declares another broker ends it. Self-stop applies only with `bounds`.

    Bounds: `max_consecutive_mismatches` and `max_missed_bars` are counted here
    because this loop is where those things happen. `max_provider_calls_per_day`
    is not: broker-first monitoring calls no provider, so that counter stays at
    zero and submitting evidence to the owner's own engine never spends it.
    Evidence submissions are reported separately, as `submissions`.
    """
    if type(windows) is not int or not 0 < windows <= MAX_WINDOWS:
        raise ValueError("fixture-bounded window count required")
    if type(poll_attempts) is not int or not 0 < poll_attempts <= MAX_POLL_ATTEMPTS:
        raise ValueError("bounded publication poll required")
    if submit is not None and bounds is None:
        raise ValueError("approved monitoring bounds required before submitting")
    if timeframe not in WINDOWS:
        raise ValueError("unmonitored timeframe")
    if type(arm_margin_seconds) is not int or not 0 <= arm_margin_seconds < MAX_OBSERVATION_SECONDS:
        raise ValueError("invalid observation arming margin")
    if arm_margin_seconds and host_clock is None:
        raise ValueError("host clock required for timed observation")
    glob = f"{SNAPSHOT_PREFIX[timeframe]}*.txt"
    # Pre-existing files are another capture's, so this run never reads them.
    consumed: set[str] = {path.name for path in directory.glob(glob)}
    served: datetime | None = None
    last_bar: datetime | None = None
    nonce: str | None = None
    log: list[dict] = []
    gaps: list[dict] = []
    # Two different things, counted apart. `calls` is external provider calls:
    # in broker-first monitoring there are none, so this loop never increments
    # it and the owner's per-day provider bound is never spent by monitoring.
    # `submissions` is evidence posted to the owner's own loopback engine,
    # which is not a provider call and is bounded by this run's own window
    # count, by its timeframe, and by the one-cycle-per-candle rule below.
    calls: dict[str, int] = {}
    submissions: dict[str, int] = {}
    mismatches = 0
    waits: list[str] = []
    stopped: str | None = None

    def record(opened: datetime, state: str, detail: str | None = None) -> None:
        entry = {"window_utc": opened.isoformat(), "state": state, "detail": detail}
        log.append(entry)
        if state != "OBSERVED" and state != SESSION_CLOSED:
            gaps.append(entry)
        if report is not None and state in REPORTABLE:
            report(state)

    def exhausted(opened: datetime) -> str | None:
        """Which owner bound, if any, this window has just reached."""
        if bounds is None:
            return None  # Inert without D5: no implicit limit of any kind.
        if mismatches >= bounds.max_consecutive_mismatches:
            return "MAX_CONSECUTIVE_MISMATCHES"
        if len(gaps) >= bounds.max_missed_bars:
            return "MAX_MISSED_BARS"
        if calls.get(opened.date().isoformat(), 0) >= bounds.max_provider_calls_per_day:
            # Reachable only if this loop ever calls a provider. It does not,
            # which is the point: the bound is enforced where the calls would
            # be made and is not spent by submitting evidence.
            return "MAX_PROVIDER_CALLS_PER_DAY"
        return None

    for _ in range(windows):
        opened = window_open(clock(), timeframe)
        while opened == served:
            # One cycle per distinct window: wait for the clock to leave this
            # slot, bounded and sleeping, rather than spinning on it.
            if len(waits) >= poll_attempts:
                stopped = "WINDOW_NOT_ADVANCED"
                break
            waits.append(opened.isoformat())
            sleep(poll_interval)
            opened = window_open(clock(), timeframe)
        if stopped:
            break
        waits.clear()
        served = opened
        if arm_margin_seconds:
            boundary = opened + timedelta(seconds=WINDOWS[timeframe])
            arm_at = boundary - timedelta(seconds=arm_margin_seconds)
            delay = (arm_at - clock()).total_seconds()
            if delay > 0:
                sleep(delay)  # Candle waiting is outside the witnessed interval.
            armed_at = clock()
            if armed_at < arm_at or armed_at >= boundary:
                record(opened, SOURCE_UNAVAILABLE, "PUBLICATION_WINDOW_MISSED")
                stopped = exhausted(opened)
                if stopped:
                    break
                continue
        # Read before the nonce exists: a capture echoing it cannot predate this.
        witnessed_from = host_clock() if host_clock is not None else None
        witnessed_ns = monotonic() if host_clock is not None else 0
        if issue is not None:
            fresh = issue()
            rotate_challenge(directory, fresh, nonce, timeframe)
            nonce = fresh
        wanted = expected() if expected is not None else None
        evidence: dict | None = None
        seen = False
        for attempt in range(poll_attempts):
            if witnessed_from is not None and arm_margin_seconds and (
                monotonic() - witnessed_ns >= MAX_OBSERVATION_SECONDS * 1_000_000_000
            ):
                break
            candidates = sorted(
                path for path in directory.glob(glob) if path.name not in consumed
            )
            if candidates:
                newest = candidates[-1]
                for skipped in candidates[:-1]:
                    consumed.add(skipped.name)
                    record(opened, "BACKPRESSURE_SKIP", "NOT_BACK_FILLED")
                consumed.add(newest.name)
                detail, evidence = _assess(
                    newest, nonce, last_bar, wanted, host_clock=host_clock,
                    timeframe=timeframe,
                )
                if detail is None:
                    break
                seen = True
                evidence = None
                record(opened, INVALID_SNAPSHOT, detail)
                if detail == "FOREIGN_IDENTITY":
                    # Identity never downgrades to a warning: the source is not
                    # this broker, so the loop ends here.
                    stopped = "IDENTITY"
                    break
                if detail not in UNBOUND:
                    break
                # Someone else's file: keep waiting for this window's capture.
            if attempt + 1 < poll_attempts:
                sleep(poll_interval)  # The observer may not have published yet.
        if stopped:
            break
        if evidence is not None and witnessed_from is not None:
            witness = _witness(evidence, witnessed_from, host_clock, monotonic, witnessed_ns)
            if witness is None:
                evidence, seen = None, True
                record(opened, INVALID_SNAPSHOT, "HOST_CLOCK_UNUSABLE")
            else:
                evidence = witness
        if evidence is None:
            if not seen:
                state = silent_state(opened, calendar, offset_seconds, timeframe)
                record(opened, state, None if state == SESSION_CLOSED else "NO_SNAPSHOT")
            stopped = exhausted(opened)
            if stopped:
                break
            continue
        last_bar = datetime.fromisoformat(evidence["closed_open_server"])
        if submit is None:
            record(opened, "OBSERVED")
            stopped = exhausted(opened)
            if stopped:
                break
            continue
        day = opened.date().isoformat()
        # One submission per accepted candle: `last_bar` above has already
        # refused a replay, a stale file and a second file for the same bar,
        # so this counts candles observed, not attempts.
        submissions[day] = submissions.get(day, 0) + 1
        try:
            response = submit(evidence) or {}
        except Exception:  # noqa: BLE001 - one failed submission never ends the run
            record(opened, "UNUSABLE", "SUBMIT_FAILED")
            stopped = exhausted(opened)
            if stopped:
                break
            continue
        verification = str(response.get("verification") or "UNKNOWN")
        if verification == "VERIFIED":
            # Only a verified comparison clears the mismatch streak: a stale or
            # unavailable verdict is no evidence that the source is healthy.
            mismatches = 0
            record(opened, "OBSERVED")
        elif verification == "MISMATCH":
            mismatches += 1
            record(opened, "UNUSABLE", "MISMATCH")
        else:
            record(opened, "UNUSABLE", verification)
        stopped = exhausted(opened)
        if stopped:
            break
    return {
        "result": "stopped" if stopped else "completed",
        "stop_reason": stopped,
        "observed": sum(1 for entry in log if entry["state"] == "OBSERVED"),
        "states": [entry["state"] for entry in log],
        "details": [entry["detail"] for entry in log],
        "windows": log,
        "gaps": gaps,
        "last_bar_server": last_bar.isoformat() if last_bar else None,
        "provider_calls": calls,
        "submissions": submissions,
        "consecutive_mismatches": mismatches,
        "bounds_enforced": bounds is not None,
    }


def _send(url: str, token: str, payload: bytes) -> dict:
    """POST to the fixed loopback backend and return the decoded body.

    Used by the automatic monitoring loop, which needs the backend's answer and
    not only its status: the challenge it must publish, and the verdict that
    decides whether a window counts as observed.
    """
    request = Request(
        url,
        data=payload,
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urlopen(request, timeout=5) as response:
        body = response.read(4096)
    return json.loads(body) if body else {}


def _witness(
    evidence: dict,
    started: datetime,
    host_clock: Callable[[], datetime] | None,
    monotonic: Callable[[], int],
    started_ns: int,
) -> dict | None:
    """Bound the arrival of this capture between two host readings.

    `started` was read before the nonce this capture echoes existed, so it is a
    genuine lower bound on the file's arrival. The upper bound is read now,
    after the file has been read and parsed. Both must enclose the bridge read
    the snapshot carries and the host clock must have moved forward, or the
    observation is refused: an unusable clock yields no claim at all.
    """
    assert host_clock is not None
    finished = host_clock()
    elapsed = monotonic() - started_ns
    if finished <= started or elapsed <= 0:
        return None
    if not (
        started
        <= datetime.fromisoformat(evidence["bridge_read_before_utc"])
        <= datetime.fromisoformat(evidence["bridge_read_after_utc"])
        <= finished
    ):
        return None
    return {
        **evidence,
        "host_observed_before_utc": started.isoformat(),
        "host_observed_after_utc": finished.isoformat(),
        "host_monotonic_elapsed_ns": elapsed,
    }


def _assess(
    path: Path,
    nonce: str | None,
    last_bar: datetime | None,
    wanted: datetime | None = None,
    host_clock: Callable[[], datetime] | None = None,
    timeframe: str = "M15",
) -> tuple[str | None, dict | None]:
    """Why this snapshot cannot be an automatic observation, and the evidence.

    `wanted` is the expected raw broker candle when a fixture injects one.

    `host_clock` is the same host UTC clock the witnessing uses, so the read
    this function stamps falls inside the observation window the caller is
    about to record. Without one the read is stamped from the wall clock, as
    the one-shot relay has always done.

    The reason is None when it may be accepted, and the snapshot is parsed once
    so the caller never re-reads it. The checks are ordered so that a file
    which simply will not parse is never reported as another broker.
    """
    try:
        # The clock itself is passed, never two readings taken here: a reading
        # evaluated before the read would stamp the read as finishing before
        # it began.
        evidence = collect(path, timeframe=timeframe, clock=host_clock)
    except (OSError, UnicodeError, ValueError):
        return ("FOREIGN_IDENTITY" if foreign_identity(path) else "UNPARSEABLE", None)
    echoed = evidence.get("capture_challenge")
    if echoed is None:
        # Manual captures carry no nonce, and the observer never writes one
        # without it: either way this is not an automatic observation.
        return ("UNCHALLENGED", None)
    if nonce is None or echoed != nonce:
        return ("CHALLENGE_MISMATCH", None)
    bar = datetime.fromisoformat(evidence["closed_open_server"])
    if wanted is not None and bar != wanted:
        # The only candle this capture may carry, injected by the fixture: a
        # future or cross-window bar is refused without mapping a host window
        # onto broker time, which needs the approved offset (G3).
        return ("CANDLE_MISMATCH", None)
    if last_bar is not None and bar <= last_bar:
        # Raw broker times compared only with each other: a replay, a stale
        # file, a second tick file for the same bar, or an earlier window's.
        return ("REPLAYED_BAR", None)
    return (None, evidence)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, nargs="?")
    parser.add_argument("--watch", type=Path, help="watch terminal-local MQL5/Files for one new file")
    parser.add_argument(
        "--monitor",
        type=Path,
        help="watch the folder for one snapshot per candle and report what"
             " arrived. Without --post this is an offline dry run: it sends"
             " nothing, submits nothing and accepts nothing, since with no"
             " challenge source no capture can be bound. With --post and the"
             " three approved D5 bounds it is the one automatic monitoring"
             " loop: it issues each window's challenge and submits the capture"
             " that echoes it.",
    )
    parser.add_argument("--windows", type=int, help="how many 15-minute windows to watch")
    # D5: the owner's monitoring bounds. There is no default and no implicit
    # value; each is given explicitly for the run it bounds, and all three are
    # required together before any automatic submission.
    parser.add_argument("--max-consecutive-mismatches", type=int)
    parser.add_argument("--max-missed-bars", type=int)
    parser.add_argument("--max-provider-calls-per-day", type=int)
    parser.add_argument("--post", action="store_true", help="submit witnessed evidence to loopback")
    parser.add_argument(
        "--challenge",
        action="store_true",
        help="owner-approved only: request a single-use nonce and write it into the"
             " terminal-local folder so the next run proves it ran afterwards",
    )
    parser.add_argument(
        "--timeframe",
        choices=("M15", "H1"),
        default="M15",
        help="which candle chain to witness; each has its own challenge file,"
             " snapshot names and journal. Default M15, unchanged.",
    )
    parser.add_argument("--backend", default=DEFAULT_BACKEND)
    args = parser.parse_args()
    if args.monitor is not None:
        if args.snapshot is not None or args.watch is not None or args.challenge:
            parser.error("--monitor runs on its own")
        if args.windows is None:
            parser.error("--windows is required with --monitor")
        # Resolved at call time, so an offline test can replace the sleeper
        # instead of waiting out a real window.
        extra: dict = {"sleep": lambda seconds: time.sleep(seconds)}
        if args.post:
            # Submitting needs the three owner bounds. Absent ones are absent,
            # never zero and never unlimited, so the run is refused rather than
            # bounded by something this process chose for itself.
            declared = (
                args.max_consecutive_mismatches,
                args.max_missed_bars,
                args.max_provider_calls_per_day,
            )
            if any(value is None for value in declared):
                parser.error(
                    "approved monitoring bounds (D5) required before submitting:"
                    " --max-consecutive-mismatches, --max-missed-bars and"
                    " --max-provider-calls-per-day"
                )
            try:
                bounds = Bounds(*declared)
            except ValueError as cause:
                parser.error(str(cause))
            if args.backend != DEFAULT_BACKEND:
                parser.error("only the fixed loopback backend is supported")
            token = os.environ.get("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "")
            if len(token) < 32:
                parser.error("bridge token missing")
            query = "" if args.timeframe == "M15" else f"?timeframe={args.timeframe}"
            base = args.backend.removesuffix("/evidence")
            extra = {
                "bounds": bounds,
                # The loop publishes the nonce itself through rotate_challenge,
                # which only ever replaces the one this run wrote.
                "issue": lambda: str(
                    _send(base + "/challenge" + query, token, b"")["challenge"]
                ),
                "submit": lambda evidence: _send(
                    args.backend + query, token, json.dumps(evidence).encode()
                ),
                # Witnessing the arrival of each capture, exactly as the
                # single-shot path does; the backend still decides whether the
                # observation is inside the approved host-clock policy.
                "host_clock": lambda: datetime.now(UTC),
                # One window's worth of 5-second polls, so an H1 window is
                # waited out rather than abandoned as not advanced.
                "poll_attempts": int(WINDOWS[args.timeframe] // POLL_SECONDS),
                "arm_margin_seconds": ARM_MARGIN_SECONDS,
            }
        elif any(
            value is not None
            for value in (
                args.max_consecutive_mismatches,
                args.max_missed_bars,
                args.max_provider_calls_per_day,
            )
        ):
            parser.error("monitoring bounds only apply to --monitor --post")
        try:
            report = monitor(
                args.monitor,
                windows=args.windows,
                clock=lambda: datetime.now(UTC),
                timeframe=args.timeframe,
                **extra,
            )
        except (OSError, ValueError) as cause:
            print(json.dumps({"result": "unavailable", "reason": str(cause)}))
            return 2
        print(json.dumps(report))
        return 0
    if args.windows is not None:
        parser.error("--windows only applies to --monitor")
    if any(
        value is not None
        for value in (
            args.max_consecutive_mismatches,
            args.max_missed_bars,
            args.max_provider_calls_per_day,
        )
    ):
        parser.error("monitoring bounds only apply to --monitor --post")
    if (args.snapshot is None) == (args.watch is None) or (args.post and args.watch is None):
        parser.error("choose one snapshot or --watch; only witnessed evidence may be posted")
    if args.challenge and not args.post:
        parser.error("a challenge is only meaningful for evidence this backend will receive")
    if args.backend != DEFAULT_BACKEND:
        parser.error("only the fixed loopback backend is supported")
    # M15 keeps the accepted URLs unchanged; H1 names itself, and the backend
    # refuses evidence whose own timeframe differs from the route it arrived on.
    query = "" if args.timeframe == "M15" else f"?timeframe={args.timeframe}"
    token = os.environ.get("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "")
    if args.post and len(token) < 32:
        parser.error("bridge token missing")

    def post(url: str, payload: bytes) -> int:
        request = Request(
            url,
            data=payload,
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=5) as response:
            return response.status

    if args.challenge:
        request = Request(
            args.backend.removesuffix("/evidence") + "/challenge" + query,
            data=b"",
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=5) as response:
                issued = json.loads(response.read(4096))
            written = write_challenge(args.watch, issued["challenge"], args.timeframe)
        except Exception:  # noqa: BLE001 - no challenge means no witnessed run
            print(json.dumps({"result": "unavailable", "stage": "challenge"}))
            return 2
        print(json.dumps({"result": "challenge_written", "path": written.name}))

    try:
        payload = json.dumps(
            observe(args.watch, timeframe=args.timeframe) if args.watch
            else collect(args.snapshot, timeframe=args.timeframe)
        ).encode()
    except Exception as cause:  # noqa: BLE001 - reject any malformed snapshot
        # No snapshot at all is a source outage; anything else is a bad snapshot.
        reason = "SOURCE_UNAVAILABLE" if isinstance(cause, TimeoutError) else "INVALID_SNAPSHOT"
        if args.post:
            try:
                post(args.backend.removesuffix("/evidence") + "/failure" + query,
                     json.dumps({"reason": reason}).encode())
            except Exception:  # noqa: BLE001, S110 - failure report is best effort
                pass
        print(json.dumps({"result": "unavailable", "reason": reason}))
        return 2
    if not args.post:
        print(payload.decode())
        return 0
    try:
        status = post(args.backend + query, payload)
        print(json.dumps({"http_status": status, "result": "submitted"}))
        return 0
    except Exception:  # noqa: BLE001 - bridge failure must fail closed
        print(json.dumps({"result": "unavailable"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
