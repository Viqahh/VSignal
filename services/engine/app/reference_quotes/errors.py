"""Stable, sanitized error codes for the A3B2 reference-quote provider
boundary.

Every failure raised by `app.reference_quotes` is one of these named
subclasses, carrying a stable machine-readable `code` and a plain, safe
message — never a raw Binance response body, a bare `repr()` of internal
state, or a secret/filesystem path. These errors are internal to this
package: `ReferenceQuoteService` (see `service.py`) catches every one of
them and degrades to `None` rather than letting any of them reach the
analysis HTTP boundary — A3B2's whole purpose is that a missing/stale/
invalid reference quote must never destroy deterministic Technical
Analysis.
"""

from __future__ import annotations


class ReferenceQuoteError(Exception):
    """Base class. Never raised directly."""

    code = "REFERENCE_QUOTE_ERROR"


class ReferenceQuoteUnavailable(ReferenceQuoteError):
    """The provider could not be reached, or the exchange returned a
    transport-level or server-side failure (timeout, connection error,
    non-200 status other than a rate limit)."""

    code = "REFERENCE_QUOTE_UNAVAILABLE"


class ReferenceQuoteRateLimited(ReferenceQuoteError):
    """The exchange responded with a rate-limit status (HTTP 429 or
    418)."""

    code = "REFERENCE_QUOTE_RATE_LIMITED"


class ReferenceQuoteInvalid(ReferenceQuoteError):
    """The exchange responded with HTTP 200, but the payload failed
    strict parsing (not JSON, not an array, empty, a non-object item, a
    missing/non-finite/non-positive price, or a missing/malformed trade
    timestamp)."""

    code = "REFERENCE_QUOTE_INVALID"


class ReferenceQuoteStale(ReferenceQuoteError):
    """A structurally valid observation was obtained, but it fails the
    frozen A3B2 freshness/clock-skew contract (too old, or too far in the
    future relative to the server's own reference clock)."""

    code = "REFERENCE_QUOTE_STALE"
