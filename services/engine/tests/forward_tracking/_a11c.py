"""Shared A11C fixtures: a sealed plan plus bars on the exact UTC clock."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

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
