"""Stable internal error concepts for the market-data layer.

Codes match the master specification (§25). Each carries the HTTP status the API
layer should use, so the API has one exception handler instead of a mapping
table. Raw provider exceptions are always converted to one of these.
"""

from __future__ import annotations


class MarketDataError(Exception):
    """Base class. Never raised directly."""

    code = "MARKET_DATA_ERROR"
    http_status = 500


class UnsupportedSymbol(MarketDataError):
    code = "UNSUPPORTED_SYMBOL"
    http_status = 400


class UnsupportedTimeframe(MarketDataError):
    code = "UNSUPPORTED_TIMEFRAME"
    http_status = 400


class InvalidDateRange(MarketDataError):
    """Caller asked for an impossible or unbounded range."""

    code = "MARKET_DATA_INVALID"
    http_status = 400


class MarketDataInvalid(MarketDataError):
    """Provider returned data that failed parsing or integrity checks."""

    code = "MARKET_DATA_INVALID"
    http_status = 502


class MarketDataUnavailable(MarketDataError):
    """Provider could not be reached or returned an error status."""

    code = "MARKET_DATA_UNAVAILABLE"
    http_status = 503


class MarketDataStale(MarketDataError):
    """Provider data is materially older than expected.

    Defined for spec completeness (§25). Phase 2 does not raise it: there is no
    live-freshness reference yet, and staleness enforcement belongs to the
    signal-generation path (spec §27). Kept here so later phases use the same
    error vocabulary.
    """

    code = "MARKET_DATA_STALE"
    http_status = 503


class ProviderRateLimited(MarketDataError):
    code = "PROVIDER_RATE_LIMITED"
    http_status = 503
