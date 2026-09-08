"""Supported VSignal symbols and timeframes, and Binance interval mapping.

Phase 2 allows no arbitrary symbol or interval pass-through. Callers use the
canonical timeframe values (``M15`` / ``H1`` / ``H4``); the Binance interval
string is an implementation detail resolved here.
"""

from __future__ import annotations

from .errors import UnsupportedSymbol, UnsupportedTimeframe

SUPPORTED_SYMBOLS: frozenset[str] = frozenset(
    {"BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"}
)

# canonical timeframe -> Binance Spot interval
TIMEFRAME_TO_BINANCE: dict[str, str] = {"M15": "15m", "H1": "1h", "H4": "4h"}

# canonical timeframe -> interval length in seconds
TIMEFRAME_SECONDS: dict[str, int] = {"M15": 900, "H1": 3600, "H4": 14400}


def validate_symbol(symbol: str) -> str:
    """Return the normalized symbol or raise ``UnsupportedSymbol``."""
    normalized = symbol.strip().upper()
    if normalized not in SUPPORTED_SYMBOLS:
        raise UnsupportedSymbol(
            f"symbol '{symbol}' is not supported; "
            f"allowed: {', '.join(sorted(SUPPORTED_SYMBOLS))}"
        )
    return normalized


def validate_timeframe(timeframe: str) -> str:
    """Return the normalized canonical timeframe or raise ``UnsupportedTimeframe``."""
    normalized = timeframe.strip().upper()
    if normalized not in TIMEFRAME_TO_BINANCE:
        raise UnsupportedTimeframe(
            f"timeframe '{timeframe}' is not supported; "
            f"allowed: {', '.join(TIMEFRAME_TO_BINANCE)}"
        )
    return normalized


def binance_interval(timeframe: str) -> str:
    return TIMEFRAME_TO_BINANCE[validate_timeframe(timeframe)]


def interval_ms(timeframe: str) -> int:
    return TIMEFRAME_SECONDS[validate_timeframe(timeframe)] * 1000
