"""The broker's own closures, and why H1 depends on honouring them.

Monex-Demo reports XAUUSD.m as trading 01:01-23:59 Monday to Friday. Those
are the terminal's own `SymbolInfoSessionTrade` values, captured with every
snapshot -- this module reads them, it does not decide them.

A 62 minute closure every night means the longest gapless H1 run is 23 bars,
so under a strict no-gap rule the 60 bar analysis minimum could never be
reached and H1 could never decide at all. Treating a closure as a gap is also
simply wrong: the broker's chart has no bars there either, and `CopyRates`
hands back exactly these bars side by side.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.local_gold import BrokerEvidence, Journal, _overlaps_session, period
from app.local_gold_broker_data import (
    MINIMUM_BROKER_CANDLES,
    BrokerCandleGateway,
    InsufficientBrokerHistory,
)
from tests.local_gold.test_local_gold import NOW, alert_policy

#: Exactly what the AM1E captures recorded, in raw broker seconds.
MONEX = {day: [(3660, 86340)] for day in
         ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY")}


def charted(timeframe: str, last: datetime, count: int) -> list[datetime]:
    """The `count` most recent bars the broker's own schedule says exist.

    Raw broker time throughout, naive, because the schedule is raw broker
    seconds and nothing here establishes a UTC offset.
    """
    step = period(timeframe)
    bars: list[datetime] = []
    moment = last
    while len(bars) < count:
        if _overlaps_session(moment, moment + step, MONEX):
            bars.append(moment)
        moment -= step
    return list(reversed(bars))


def capture(timeframe: str, bar: datetime, *, sessions=MONEX) -> BrokerEvidence:
    """One live capture of `bar`, whose approved offset is zero, so server
    time and UTC coincide and only the tzinfo differs."""
    at = bar + period(timeframe)
    tick = int(at.replace(tzinfo=UTC).timestamp() * 1000)
    price = Decimal("2500")
    return BrokerEvidence(
        nonce=f"{tick:032x}"[-32:], chart_price_basis="BID", timeframe=timeframe,
        tick_time_msc_raw=tick, snapshot_sha256=f"{tick:064x}",
        bridge_read_before_utc=(at - timedelta(seconds=2)).replace(tzinfo=UTC),
        bridge_read_after_utc=at.replace(tzinfo=UTC),
        file_modified_utc=(at - timedelta(seconds=2)).replace(tzinfo=UTC),
        terminal_capture_utc=at.replace(tzinfo=UTC),
        tick_time_server=at, closed_open_server=bar, running_open_server=at,
        sessions=sessions,
        bid=price, ask=price + 1,
        open=price, high=price + 3, low=price - 1, close=price + 2,
    )


def stocked(path: Path, timeframe: str, *, sessions=MONEX, bars: int | None = None):
    """A journal holding the newest `bars` charted bars, newest captured live."""
    count = bars if bars is not None else MINIMUM_BROKER_CANDLES
    journal = Journal(path, timeframe)
    step = period(timeframe)
    last = (NOW - step).replace(tzinfo=None)
    series = charted(timeframe, last, count)
    from app.local_gold_history import HistoryBar

    journal.ingest(capture(timeframe, series[-1], sessions=sessions))
    journal.ingest_history(
        [HistoryBar(bar, Decimal("2500"), Decimal("2503"),
                    Decimal("2499"), Decimal("2502")) for bar in series[:-1]],
        now=NOW,
    )
    return journal


def fetched(journal: Journal, timeframe: str):
    policy = alert_policy(timeframe=timeframe)
    return BrokerCandleGateway(journal, policy).fetch(limit=None)


# --- the blocker, measured on the real schedule -----------------------------


@pytest.mark.parametrize(
    "timeframe,longest_gapless", [("M15", 92), ("H1", 23)]
)
def test_the_real_schedule_bounds_a_gapless_run(timeframe: str, longest_gapless: int):
    """H1 can never reach 60 gapless bars under this broker's own hours."""
    step = period(timeframe)
    series = charted(timeframe, datetime(2026, 11, 13, 23), 400)  # noqa: DTZ001
    best = run = 1
    for earlier, later in zip(series, series[1:], strict=False):
        run = run + 1 if later - earlier == step else 1
        best = max(best, run)
    assert best == longest_gapless
    assert (best >= MINIMUM_BROKER_CANDLES) is (timeframe == "M15")


# --- honouring them, from the captured schedule and nothing else ------------


@pytest.mark.parametrize("timeframe", ["M15", "H1"])
def test_a_closure_the_broker_reported_does_not_break_the_series(
    tmp_path: Path, timeframe: str
):
    journal = stocked(tmp_path / f"{timeframe}.db", timeframe)
    assert len(fetched(journal, timeframe)) == MINIMUM_BROKER_CANDLES


def test_without_a_captured_schedule_every_gap_still_breaks_the_run(tmp_path: Path):
    """Fail-closed: no schedule captured means no gap may be assumed shut."""
    journal = stocked(tmp_path / "h1.db", "H1", sessions=None)
    with pytest.raises(InsufficientBrokerHistory, match="of 60"):
        fetched(journal, "H1")


def test_an_unscheduled_gap_still_breaks_the_run(tmp_path: Path):
    """A hole while the broker was open is missing data, not a closure."""
    journal = stocked(tmp_path / "h1.db", "H1", bars=MINIMUM_BROKER_CANDLES + 20)
    held = journal.closed_candles()
    # Drop a bar from the middle of a trading day, well inside session hours.
    midday = next(
        row["bar_open_server"] for row in reversed(held[:-5])
        if row["bar_open_server"].hour == 12
    )
    with journal.open() as db:
        db.execute("DELETE FROM candles WHERE bar_open_server=?", (midday.isoformat(),))
    # The run now starts after the hole, so it is short and refuses to decide.
    with pytest.raises(InsufficientBrokerHistory, match="of 60") as refused:
        fetched(journal, "H1")
    kept = int(str(refused.value).split(":")[1].split("of")[0])
    assert 0 < kept < MINIMUM_BROKER_CANDLES
    assert "consecutive H1 bars" in str(refused.value)
    assert "open-session gap between" in str(refused.value)
    assert (midday - timedelta(hours=1)).isoformat(" ") in str(refused.value)
    assert (midday + timedelta(hours=1)).isoformat(" ") in str(refused.value)


def test_the_series_still_ends_at_a_live_capture(tmp_path: Path):
    journal = stocked(tmp_path / "h1.db", "H1")
    series = fetched(journal, "H1")
    latest = journal.latest()
    assert series[-1].open_time.replace(tzinfo=None) == latest.closed_open_server
    assert series[-1].close == latest.close
