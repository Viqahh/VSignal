"""Synthetic, offline MT5 monitoring lifecycle. No broker or network I/O."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from math import isfinite
from typing import Callable


POLL_SECONDS = 15
MAX_SESSION_SECONDS = 7200
PERIOD_SECONDS = {"M15": 900, "H1": 3600}
ACTIVE_KEY = ("ACTIVE", "", 0)


class State(StrEnum):
    STOPPED = "STOPPED"
    OBSERVING = "OBSERVING"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class Bar:
    closed_open: int  # Raw synthetic broker seconds; never interpreted as UTC.
    running_open: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True)
class Snapshot:
    account_mode: str
    server: str
    symbol: str
    connected: bool
    tick_time: int  # Raw synthetic broker tick time.
    bid: Decimal
    ask: Decimal
    m15: Bar
    h1: Bar


@dataclass(frozen=True)
class Observation:
    server: str
    symbol: str
    tick_time: int
    bid: Decimal
    ask: Decimal
    new_bars: tuple[tuple[str, Bar], ...]


class Monitor:
    """Drive with an injected monotonic clock, synthetic snapshots and fake sink.

    The caller-owned journal models durable duplicate memory across instances;
    this module intentionally implements no real persistence.
    """

    def __init__(
        self,
        clock: Callable[[], float],
        sink: Callable[[Observation], None],
        journal: set[tuple[str, str, int]],
    ) -> None:
        self.clock = clock
        self.sink = sink
        self.journal = journal
        self.state = State.STOPPED
        self.reason: str | None = None
        self.last_good: Observation | None = None  # Historical only, never current.
        self._started = 0.0
        self._last_clock = 0.0
        self._next_poll = 0.0
        self._last_tick: int | None = None
        self._last_opens: dict[str, int] = {}

    def start(self, account_mode: str, server: str, symbol: str) -> None:
        if self.state != State.STOPPED or ACTIVE_KEY in self.journal:
            raise RuntimeError("stop before starting another session")
        if (account_mode, server, symbol) != ("DEMO", "Monex-Demo", "XAUUSD.m"):
            raise ValueError("wrong demo identity")
        now = self.clock()
        if type(now) not in (int, float) or not isfinite(now):
            raise ValueError("invalid synthetic clock")
        self._started = self._next_poll = self._last_clock = now
        self._last_tick = None
        self._last_opens.clear()
        self.reason = None
        self.journal.add(ACTIVE_KEY)
        self.state = State.OBSERVING

    def stop(self) -> None:
        if self.state != State.STOPPED:
            self.journal.discard(ACTIVE_KEY)
        self.state = State.STOPPED
        self.reason = None

    def interrupt(self, reason: str) -> None:
        if self.state == State.OBSERVING:
            self._fail(reason)

    def _fail(self, reason: str) -> None:
        self.state = State.UNAVAILABLE
        self.reason = reason

    def poll(self, snapshot: Snapshot) -> bool:
        if self.state != State.OBSERVING:
            raise RuntimeError("manual stop and restart required")
        now = self.clock()
        if type(now) not in (int, float) or not isfinite(now) or now < self._last_clock:
            self._fail("INVALID_CLOCK")
            return False
        self._last_clock = now
        if now < self._next_poll:
            return False
        if now - self._started > MAX_SESSION_SECONDS or now > self._next_poll + POLL_SECONDS:
            self._fail("MISSED_POLL_OR_SESSION_LIMIT")
            return False
        self._next_poll = now + POLL_SECONDS  # No catch-up burst.
        if not isinstance(snapshot, Snapshot) or (
            snapshot.account_mode, snapshot.server, snapshot.symbol
        ) != ("DEMO", "Monex-Demo", "XAUUSD.m"):
            self._fail("IDENTITY")
            return False
        if snapshot.connected is not True:
            self._fail("DISCONNECTED")
            return False
        if not _positive(snapshot.bid) or not _positive(snapshot.ask) or snapshot.ask < snapshot.bid:
            self._fail("INVALID_QUOTE")
            return False
        if type(snapshot.tick_time) is not int or snapshot.tick_time <= 0 or (
            self._last_tick is not None and snapshot.tick_time <= self._last_tick
        ):
            self._fail("STALE_TICK")
            return False

        bars = {"M15": snapshot.m15, "H1": snapshot.h1}
        for timeframe, bar in bars.items():
            if not _valid_bar(bar, PERIOD_SECONDS[timeframe]):
                self._fail("INVALID_BAR_OR_GAP")
                return False
        for timeframe, bar in bars.items():
            previous = self._last_opens.get(timeframe)
            if previous is not None and bar.closed_open < previous:
                self._fail("REORDERED_BAR")
                return False
            if previous is not None and bar.closed_open > previous + PERIOD_SECONDS[timeframe]:
                self._fail("GAP")
                return False
        for timeframe, bar in bars.items():
            if not bar.running_open <= snapshot.tick_time < bar.running_open + PERIOD_SECONDS[timeframe]:
                self._fail("INVALID_BAR_OR_GAP")
                return False

        self._last_tick = snapshot.tick_time
        new_bars = tuple(
            (timeframe, bar) for timeframe, bar in bars.items()
            if ("Monex-Demo", timeframe, bar.closed_open) not in self.journal
        )
        self.journal.update(("Monex-Demo", timeframe, bar.closed_open) for timeframe, bar in new_bars)
        observation = Observation(
            snapshot.server, snapshot.symbol, snapshot.tick_time,
            snapshot.bid, snapshot.ask, new_bars,
        )
        try:
            self.sink(observation)
        except Exception:
            self._fail("PARTIAL_WRITE")
            return False
        self._last_opens.update({timeframe: bar.closed_open for timeframe, bar in bars.items()})
        self.last_good = observation
        return True


def _positive(value: object) -> bool:
    return isinstance(value, Decimal) and value.is_finite() and value > 0


def _valid_bar(bar: object, period: int) -> bool:
    return (
        isinstance(bar, Bar)
        and type(bar.closed_open) is int
        and type(bar.running_open) is int
        and bar.closed_open > 0
        and bar.closed_open % period == 0
        and bar.running_open == bar.closed_open + period
        and all(_positive(value) for value in (bar.open, bar.high, bar.low, bar.close))
        and bar.low <= bar.open <= bar.high
        and bar.low <= bar.close <= bar.high
    )
