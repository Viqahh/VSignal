"""V2 canonical domain: the expanded seven-timeframe universe and
``TradingStyle``, frozen by the accepted A8A design.

Fresh v2 constants only — the accepted v0.1 dictionaries in
``app.market_data.symbols`` (``TIMEFRAME_TO_BINANCE`` / ``TIMEFRAME_SECONDS``,
``M15``/``H1``/``H4`` only) are never edited. The symbol universe is reused
unchanged from ``app.market_data.symbols`` — A8 does not expand it.
"""

from __future__ import annotations

from enum import StrEnum

from app.market_data.errors import UnsupportedTimeframe
from app.market_data.symbols import SUPPORTED_SYMBOLS, validate_symbol

__all__ = [
    "SUPPORTED_SYMBOLS",
    "validate_symbol",
    "TIMEFRAME_TO_BINANCE_V2",
    "TIMEFRAME_SECONDS_V2",
    "validate_timeframe_v2",
    "binance_interval_v2",
    "interval_ms_v2",
    "TradingStyle",
    "UnsupportedTradingStyle",
    "validate_trading_style",
]

#: canonical v2 timeframe -> Binance Spot interval
TIMEFRAME_TO_BINANCE_V2: dict[str, str] = {
    "M1": "1m",
    "M5": "5m",
    "M15": "15m",
    "M30": "30m",
    "H1": "1h",
    "H4": "4h",
    "D1": "1d",
}

#: canonical v2 timeframe -> interval length in seconds
TIMEFRAME_SECONDS_V2: dict[str, int] = {
    "M1": 60,
    "M5": 300,
    "M15": 900,
    "M30": 1800,
    "H1": 3600,
    "H4": 14400,
    "D1": 86400,
}


def validate_timeframe_v2(timeframe: str) -> str:
    """Return the normalized canonical v2 timeframe or raise ``UnsupportedTimeframe``.

    No arbitrary interval pass-through, same discipline as the accepted v0.1
    ``validate_timeframe``.
    """
    normalized = timeframe.strip().upper()
    if normalized not in TIMEFRAME_TO_BINANCE_V2:
        raise UnsupportedTimeframe(
            f"timeframe '{timeframe}' is not supported; "
            f"allowed: {', '.join(TIMEFRAME_TO_BINANCE_V2)}"
        )
    return normalized


def binance_interval_v2(timeframe: str) -> str:
    return TIMEFRAME_TO_BINANCE_V2[validate_timeframe_v2(timeframe)]


def interval_ms_v2(timeframe: str) -> int:
    return TIMEFRAME_SECONDS_V2[validate_timeframe_v2(timeframe)] * 1000


class TradingStyle(StrEnum):
    """The four VSignal trading styles, fully independent of ``Timeframe``.

    No compatibility matrix, no timeframe-derived style, no style-to-
    timeframe normalization. All 28 Style x Timeframe combinations are
    valid product inputs.
    """

    SCALPING = "SCALPING"
    DAY_TRADE = "DAY_TRADE"
    SWING = "SWING"
    POSITION = "POSITION"


class UnsupportedTradingStyle(Exception):
    """A stable, sanitized domain error for an invalid ``trading_style``
    request input — mirrors ``UnsupportedTimeframe``'s shape so a v2 HTTP
    boundary can map it the same way."""

    code = "UNSUPPORTED_TRADING_STYLE"
    http_status = 400


def validate_trading_style(value: TradingStyle | str) -> TradingStyle:
    """Return the canonical ``TradingStyle`` or raise ``UnsupportedTradingStyle``.

    Accepts a ``TradingStyle`` directly, or a string normalized for
    whitespace/case (mirroring ``validate_timeframe_v2``'s discipline). No
    compatibility matrix, no recommended-timeframe rejection, no
    style-to-timeframe normalization, no timeframe-to-style derivation — all
    28 Style x Timeframe combinations remain valid regardless of this
    validation.
    """
    if isinstance(value, TradingStyle):
        return value
    if isinstance(value, str):
        normalized = value.strip().upper()
        try:
            return TradingStyle(normalized)
        except ValueError as exc:
            raise UnsupportedTradingStyle(
                f"trading_style '{value}' is not supported; "
                f"allowed: {', '.join(s.value for s in TradingStyle)}"
            ) from exc
    raise UnsupportedTradingStyle(
        f"trading_style must be a string or TradingStyle, got {type(value).__name__}"
    )
