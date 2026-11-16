"""Bootstrapping broker candle history from an owner-exported terminal file.

Broker-first monitoring needs 60 consecutive completed bars before it will
decide anything, which is about 15 hours of M15 capture and 60 of H1. This
module removes that wait without touching the approved EA, without a new
broker permission and without any code running in the terminal: MetaTrader
exports a chart's own bars to a text file from its own UI, and the owner hands
that file to the engine.

**Bootstrapped bars are history, never evidence.** A live capture is
challenge-bound and witnessed; an exported file is attested by the owner and
nothing more. So a bootstrapped bar may only ever sit *behind* the decision
bar, and `verify_broker_only` already requires the decision candle to equal a
live capture exactly. The two provenances are kept apart in the journal and a
live capture always replaces a bootstrapped bar, never the other way round.

Nothing here reaches a network, a provider or an order.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from app.local_gold import (
    BROKER_CANDLE_HISTORY,
    ApprovedPolicy,
    Journal,
    aligned,
    period,
)

#: Most bars one import may carry. The journal keeps `BROKER_CANDLE_HISTORY`
#: anyway; this bounds the parse itself so a large or hostile file cannot be
#: read into memory in full.
MAX_IMPORT_ROWS = 5000

#: MetaTrader writes its chart export with a header row naming the columns.
#: Older exports have no header; both are accepted, and neither is trusted to
#: say which instrument or timeframe it is -- that comes from the approval.
_HEADER = re.compile(r"^\s*<?date>?\b", re.IGNORECASE)
_SPLIT = re.compile(r"[\t,;]")


class HistoryRefused(ValueError):
    """An export that was not imported. Nothing was written."""


@dataclass(frozen=True)
class HistoryBar:
    """One completed bar, in broker server time, exactly as exported."""

    bar_open_server: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True)
class HistoryImport:
    """What an accepted import did, for the record and for the view."""

    timeframe: str
    server: str
    symbol: str
    source_sha256: str
    attestation_id: str
    bars_read: int
    bars_written: int
    first_bar_server: datetime
    last_bar_server: datetime


def _decimal(raw: str, what: str) -> Decimal:
    try:
        value = Decimal(raw.strip())
    except (InvalidOperation, ValueError) as exc:
        raise HistoryRefused(f"unreadable {what}") from exc
    if not value.is_finite() or value <= 0:
        raise HistoryRefused(f"implausible {what}")
    return value


def parse(text: str, *, policy: ApprovedPolicy) -> list[HistoryBar]:
    """Read an exported chart file into bars, or refuse the whole file.

    The file says nothing about which broker, symbol or timeframe it is -- a
    MetaTrader export carries only dates and prices -- so identity is taken
    from the approval and the file is checked for being *consistent with* it:
    every bar on a boundary of the approved timeframe, strictly ordered, no
    duplicate, and spaced by exactly one period where it is contiguous.
    """
    step = period(policy.timeframe)
    bars: list[HistoryBar] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or _HEADER.match(line):
            continue
        if len(bars) >= MAX_IMPORT_ROWS:
            raise HistoryRefused(f"export exceeds {MAX_IMPORT_ROWS} rows")
        fields = [part for part in _SPLIT.split(line.strip()) if part]
        # MetaTrader writes the date and time as two columns; a plain CSV may
        # carry one combined column. Everything after is open/high/low/close.
        split_stamp = len(fields) > 1 and ":" in fields[1] and ":" not in fields[0]
        stamp = _timestamp(fields, number, split_stamp)
        prices = fields[2:6] if split_stamp else fields[1:5]
        if len(prices) < 4:
            raise HistoryRefused(f"line {number}: too few price columns")
        if stamp.tzinfo is not None:
            raise HistoryRefused(f"line {number}: broker time must remain raw")
        if not aligned(stamp, policy.timeframe):
            raise HistoryRefused(
                f"line {number}: {stamp.isoformat()} is not a {policy.timeframe} boundary"
            )
        values = [
            _decimal(prices[index], name)
            for index, name in enumerate(("open", "high", "low", "close"))
        ]
        bar = HistoryBar(stamp, *values)
        if bar.high < max(bar.open, bar.close) or bar.low > min(bar.open, bar.close):
            raise HistoryRefused(f"line {number}: high/low do not contain open/close")
        if bar.high < bar.low:
            raise HistoryRefused(f"line {number}: high below low")
        if bars:
            gap = bar.bar_open_server - bars[-1].bar_open_server
            if gap <= timedelta(0):
                raise HistoryRefused(f"line {number}: bars are not strictly increasing")
            if gap % step:
                raise HistoryRefused(
                    f"line {number}: {gap} is not a whole number of {policy.timeframe} periods"
                )
        bars.append(bar)
    if not bars:
        raise HistoryRefused("export contains no bars")
    return bars


def _timestamp(fields: list[str], number: int, split: bool) -> datetime:
    """`2026.11.16 12:45:00`, in one column or split across two."""
    date = fields[0].strip().replace(".", "-").replace("/", "-")
    raw = f"{date} {fields[1].strip()}" if split else date
    try:
        return datetime.fromisoformat(raw)
    except ValueError as exc:
        raise HistoryRefused(f"line {number}: unreadable bar timestamp") from exc


def bootstrap(
    journal: Journal,
    text: str,
    *,
    policy: ApprovedPolicy,
    attestation_id: str,
    now: datetime,
) -> HistoryImport:
    """Import one exported chart file into this journal's candle history.

    Refuses, writing nothing, when the approval does not cover this journal,
    when the file is unreadable or inconsistent, when any bar is not yet
    complete, or when any bar **contradicts** one this journal captured live.
    A contradiction is the one case that matters most: it means the file is
    not this terminal's history, and no part of it may be believed.
    """
    if not attestation_id.strip() or len(attestation_id) > 128:
        raise HistoryRefused("owner attestation id required")
    if policy.timeframe != journal.timeframe:
        raise HistoryRefused("approval names another timeframe")
    conflict = journal.scope_conflict_for(policy.server, policy.symbol, policy.timeframe)
    if conflict:
        raise HistoryRefused(conflict)
    bars = parse(text, policy=policy)
    step = period(policy.timeframe)
    offset = timedelta(seconds=policy.broker_utc_offset_seconds)
    for bar in bars:
        # A bar whose own period has not finished in broker time is not a
        # completed bar, whatever the file calls it.
        if bar.bar_open_server + step > now.replace(tzinfo=None) + offset:
            raise HistoryRefused(
                f"{bar.bar_open_server.isoformat()} is not a completed candle yet"
            )
    held = {
        row["bar_open_server"]: row
        for row in journal.closed_candles(BROKER_CANDLE_HISTORY)
        if row["origin"] == "CAPTURE"
    }
    for bar in bars:
        live = held.get(bar.bar_open_server)
        if live is None:
            continue
        if any(
            getattr(bar, name) != live[name] for name in ("open", "high", "low", "close")
        ):
            raise HistoryRefused(
                f"{bar.bar_open_server.isoformat()} contradicts the candle captured live"
            )
    written = journal.ingest_history(bars, now=now)
    return HistoryImport(
        timeframe=journal.timeframe,
        server=policy.server,
        symbol=policy.symbol,
        source_sha256=hashlib.sha256(text.encode()).hexdigest(),
        attestation_id=attestation_id,
        bars_read=len(bars),
        bars_written=written,
        first_bar_server=bars[0].bar_open_server,
        last_bar_server=bars[-1].bar_open_server,
    )
