"""Canonical normalized candle model.

Financial values are ``Decimal`` (Binance sends decimal strings; never convert
straight to float). Timestamps are timezone-aware UTC. Prices/volumes serialize
back to strings so JSON responses do not lose precision.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, PlainSerializer

PROVIDER = "BINANCE"
MARKET = "CRYPTO"

DecimalStr = Annotated[Decimal, PlainSerializer(str, return_type=str, when_used="json")]


class Candle(BaseModel):
    model_config = {"frozen": True}

    provider: Literal["BINANCE"] = PROVIDER
    market: Literal["CRYPTO"] = MARKET
    symbol: str
    timeframe: str

    open_time: datetime
    close_time: datetime

    open: DecimalStr
    high: DecimalStr
    low: DecimalStr
    close: DecimalStr
    volume: DecimalStr
    quote_volume: DecimalStr
    trade_count: int

    is_closed: bool
    fetched_at: datetime
