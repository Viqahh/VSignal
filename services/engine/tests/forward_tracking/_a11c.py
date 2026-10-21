"""Shared A11C fixtures: a sealed plan plus bars on the exact UTC clock."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from app.forward_tracking import (
    ForwardEvidenceBar,
    canonical_evidence_digest,
)

from . import _factories as f

M5 = timedelta(minutes=5)

#: The plan from `_factories`: BTCUSDT M5 BUY, analysis bar 10:00-10:05,
#: sealed 10:06, entry 100, stop 95, targets 105/110/115. With a 10:06 seal
#: the first admissible open is 10:10 -- the 10:05-10:10 bar straddles T0.
SEAL = f.SEAL
FIRST_ADMISSIBLE = datetime(2026, 10, 21, 10, 10, tzinfo=UTC)


def bar(
    market_key: datetime,
    *,
    high: str = "101",
    low: str = "99",
    open: str = "100",
    close: str = "100",
    provider: str = "BINANCE",
    digest: str | None = None,
) -> ForwardEvidenceBar:
    close_time = market_key + M5
    values = dict(
        open=Decimal(open),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
    )
    return ForwardEvidenceBar(
        market_key=market_key,
        close_time=close_time,
        canonical_digest=digest
        or canonical_evidence_digest(
            market_key=market_key, close_time=close_time, **values
        ),
        provider=provider,
        data_semantics="OHLC",
        provider_as_of=close_time,
        **values,
    )


def quiet(market_key: datetime) -> ForwardEvidenceBar:
    """A bar that touches neither barrier."""
    return bar(market_key)


def tp1(market_key: datetime) -> ForwardEvidenceBar:
    """Reaches target 1 (105) only."""
    return bar(market_key, high="106", low="99", close="105")


def tp_all(market_key: datetime) -> ForwardEvidenceBar:
    """Reaches every crypto target (115) and no stop."""
    return bar(market_key, high="116", low="99", close="115")


def sl(market_key: datetime) -> ForwardEvidenceBar:
    """Hits the shared stop (95) only."""
    return bar(market_key, high="101", low="94", open="100", close="95")


def both(market_key: datetime) -> ForwardEvidenceBar:
    """Contains target 1 and the stop in one own-timeframe bar."""
    return bar(market_key, high="106", low="94", open="100", close="100")


def coverage(
    signal,
    *,
    window_start,
    watermark,
    timeframe: str | None = None,
    sequence: int = 1,
):
    """A durable, complete `ACQUISITION_COVERAGE` event (A11A §7.2b).

    Only a *successful* acquisition may emit one, so every provider stamp is
    present. A certified gap may rest on nothing weaker than this.
    """
    from app.forward_tracking import ForwardEventType, ForwardOutcomeEvent

    return ForwardOutcomeEvent(
        id=uuid4(),
        forward_signal_id=signal.forward_signal_id,
        sequence=sequence,
        event_type=ForwardEventType.ACQUISITION_COVERAGE,
        requested_timeframe=timeframe or signal.timeframe,
        requested_window_start=window_start,
        requested_window_end=watermark,
        coverage_watermark=watermark,
        provider="BINANCE",
        provider_as_of=watermark,
        data_semantics="OHLC",
        idempotency_key=f"{sequence:064d}",
    )


def grid_aligned_signal(**over):
    """A plan whose `expires_at` falls exactly on its own M5 bar grid.

    The default factory expiry is `sealed_at + 12h` = 22:06, which lands
    *inside* the 22:05-22:10 bar; under P1-30 such a plan can never be
    `EXPIRED`, so a grid-aligned horizon is needed to exercise that path.
    """
    from . import _factories as fac

    return fac.signal(expires_at=FIRST_ADMISSIBLE + 6 * M5, **over)


def ingested_at(signal, market_key):
    """A complete, durable `EVIDENCE_INGESTED` event for one bar."""
    from app.forward_tracking import ForwardEventType, ForwardOutcomeEvent

    evidence = bar(market_key)
    return ForwardOutcomeEvent(
        id=uuid4(),
        forward_signal_id=signal.forward_signal_id,
        sequence=1,
        event_type=ForwardEventType.EVIDENCE_INGESTED,
        evidence_market_key=evidence.market_key,
        evidence_close_time=evidence.close_time,
        evidence_open=evidence.open,
        evidence_high=evidence.high,
        evidence_low=evidence.low,
        evidence_close=evidence.close,
        canonical_evidence_digest=evidence.canonical_digest,
        provider=evidence.provider,
        data_semantics=evidence.data_semantics,
        provider_as_of=evidence.provider_as_of,
        idempotency_key="e" * 64,
    )
