"""Stable internal error concepts for the cross-asset boundary.

A deliberate sibling of ``app.market_data.errors``: the accepted crypto
error vocabulary is not edited, broadened or re-exported. Cross-asset
failures never degrade into fabricated data -- every provider fault,
missing credential and unresolved provider mapping fails closed into one
of these typed errors.
"""

from __future__ import annotations


class CrossAssetError(Exception):
    """Base class. Never raised directly."""

    code = "CROSS_ASSET_ERROR"
    http_status = 500


class UnsupportedInstrument(CrossAssetError):
    """Caller asked for something outside the canonical registry.

    There is no arbitrary symbol pass-through on this boundary.
    """

    code = "UNSUPPORTED_INSTRUMENT"
    http_status = 400


class UnsupportedCrossAssetTimeframe(CrossAssetError):
    code = "UNSUPPORTED_TIMEFRAME"
    http_status = 400


class CrossAssetProviderNotConfigured(CrossAssetError):
    """No provider mapping is frozen for this instrument, or the selected
    provider has no credential configured.

    Raised *instead of* returning a proxy instrument, a substitute ticker
    or a synthetic price.
    """

    code = "CROSS_ASSET_PROVIDER_NOT_AVAILABLE"
    http_status = 503


class ProviderTimeframeUnsupported(CrossAssetError):
    """The timeframe is canonical for VSignal, but this provider's time
    semantics for it have not been verified.

    A product timeframe and a provider *fetch capability* are different
    things. Serving a bar whose timestamp meaning is unverified would be
    worse than serving nothing, so this fails closed.
    """

    code = "CROSS_ASSET_PROVIDER_TIMEFRAME_UNSUPPORTED"
    http_status = 503


class CrossAssetDataUnavailable(CrossAssetError):
    """Provider could not be reached or returned an error status."""

    code = "CROSS_ASSET_DATA_UNAVAILABLE"
    http_status = 503


class CrossAssetEntitlementUnavailable(CrossAssetError):
    """The provider answered and refused: this instrument or data kind is
    not served on the current (free) plan.

    A clean, deliberate "no" -- distinct from a transport failure and
    **never** a reason to upgrade a plan. It is recorded as a limitation.
    """

    code = "CROSS_ASSET_ENTITLEMENT_UNAVAILABLE"
    http_status = 503


class CrossAssetRateLimited(CrossAssetError):
    """The provider's free-tier request budget is exhausted."""

    code = "CROSS_ASSET_RATE_LIMITED"
    http_status = 503


class CrossAssetDataInvalid(CrossAssetError):
    """Provider returned data that failed parsing or integrity checks."""

    code = "CROSS_ASSET_DATA_INVALID"
    http_status = 502
