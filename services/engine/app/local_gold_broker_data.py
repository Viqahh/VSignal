"""The broker's own candles, served in the shape the analysis service expects.

GOLD is broker-first: the monitored MT5 terminal is the primary and sufficient
market-data source, and an external provider is corroboration the owner may
switch on, not a dependency monitoring needs in order to run.

This is a gateway, not a second pipeline. It serves the canonical
`fetch(capability, instrument=, limit=, reference_time=)` contract from the
candles the canonical journal already accumulates on ingest, so the canonical
analysis service, scheduler, EA, capture path and dashboard are all reused
unchanged. Nothing here reaches a network.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.cross_asset.domain import CANONICAL_INSTRUMENTS
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.local_gold import ApprovedPolicy, Journal, aligned, period

#: Candles the analysis needs before it will decide anything. The analysis
#: layer enforces its own minimum; this is the same number, named here so the
#: refusal can say what is missing instead of raising from deep inside.
MINIMUM_BROKER_CANDLES = 60

INSUFFICIENT_HISTORY = "Not enough completed broker candles to decide"

#: Bootstrapped history may only ever sit *behind* the decision. The newest
#: bar is the one a decision is taken on, so it must be the one this engine
#: captured itself, challenge-bound and witnessed -- never one attested in an
#: exported file.
NEWEST_BAR_NOT_LIVE = "Newest broker candle is bootstrapped history, not a live capture"


class InsufficientBrokerHistory(RuntimeError):
    """The broker has not yet been observed for long enough to decide."""


class BrokerCandleGateway:
    """The monitored terminal's completed bars, as canonical candles."""

    provenance = CrossAssetProviderId.MT5_BROKER.value

    def __init__(self, journal: Journal, policy: ApprovedPolicy) -> None:
        self._journal = journal
        self._policy = policy

    def fetch(self, capability=None, *, instrument=None, limit=None, reference_time=None, **_):
        del capability, reference_time
        name = instrument or self._policy.instrument
        spec = CANONICAL_INSTRUMENTS.get(name)
        if spec is None:
            raise InsufficientBrokerHistory(f"{name} is not a canonical instrument")
        timeframe = self._policy.timeframe
        offset = timedelta(seconds=self._policy.broker_utc_offset_seconds)
        step = period(timeframe)
        rows = self._journal.closed_candles()
        candles: list[CrossAssetCandle] = []
        origins: dict[datetime, str] = {}
        for row in rows:
            server_open = row["bar_open_server"]
            if not aligned(server_open, timeframe):
                # A bar that does not sit on its own boundary is not this
                # timeframe's bar, whatever the journal holds.
                continue
            origins[(server_open - offset).replace(tzinfo=UTC)] = row.get("origin", "CAPTURE")
            candles.append(
                CrossAssetCandle(
                    provider=CrossAssetProviderId.MT5_BROKER,
                    instrument=name,
                    asset_class=spec.asset_class,
                    timeframe=timeframe,
                    open_time=(server_open - offset).replace(tzinfo=UTC),
                    open=row["open"], high=row["high"],
                    low=row["low"], close=row["close"],
                    volume=None,
                    is_closed=True,
                )
            )
        candles = _contiguous(candles, step)
        if candles and origins.get(candles[-1].open_time) != "CAPTURE":
            raise InsufficientBrokerHistory(NEWEST_BAR_NOT_LIVE)
        if len(candles) < MINIMUM_BROKER_CANDLES:
            raise InsufficientBrokerHistory(
                f"{INSUFFICIENT_HISTORY}: {len(candles)} of {MINIMUM_BROKER_CANDLES} "
                f"{timeframe} bars observed"
            )
        return tuple(candles[-limit:] if limit else candles)


def _contiguous(candles: list[CrossAssetCandle], step: timedelta) -> list[CrossAssetCandle]:
    """The longest run ending at the newest bar with no gap in it.

    A weekend, a session break or a monitoring outage leaves a hole. Indicators
    read a series as consecutive periods, so a series with a hole in it would
    be read as something the market never did. The newest unbroken run is the
    honest answer, and it is short until the gap has aged out -- which is a
    refusal to decide, not a decision.
    """
    if not candles:
        return []
    run = [candles[-1]]
    for candle in reversed(candles[:-1]):
        if run[0].open_time - candle.open_time != step:
            break
        run.insert(0, candle)
    return run


def newest_closed(candles) -> CrossAssetCandle | None:
    """The latest closed bar in a fetched series."""
    return next((bar for bar in reversed(candles) if bar.is_closed), None)


def broker_bar_utc(evidence, policy: ApprovedPolicy) -> datetime:
    """The completed bar's own UTC open, by the approved offset."""
    return (
        evidence.closed_open_server - timedelta(seconds=policy.broker_utc_offset_seconds)
    ).replace(tzinfo=UTC)
