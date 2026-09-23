"""Cross-asset supervisor MVP (D156).

A sibling boundary to the accepted crypto stack: FOREX, METAL, ENERGY and
INDEX instruments with canonical VSignal identities, a provider-neutral
market-data protocol and a server-owned catalog.

It deliberately does **not** produce signals. No cross-asset strategy,
threshold, risk level or TP/SL semantics exists, and none of the accepted
crypto calibration is reused on these instruments -- that calibration was
validated on crypto data only.
"""

from .capability import (
    PROBE_PLAN,
    VERIFIED_CAPABILITIES,
    CapabilityEvidence,
    CapabilityResult,
    CapabilityStatus,
    DataKind,
    EvidenceScope,
    verified_capabilities_for,
)
from .catalog import (
    CrossAssetCatalog,
    CrossAssetCatalogEntry,
    build_catalog,
    catalog_entry,
)
from .domain import (
    CANONICAL_INSTRUMENTS,
    CROSS_ASSET_TIMEFRAMES,
    AssetClass,
    InstrumentSpec,
    VolumeSemantics,
    instruments_by_asset_class,
    interval_seconds,
    validate_cross_asset_timeframe,
    validate_instrument,
)
from .errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetError,
    CrossAssetProviderNotConfigured,
    ProviderTimeframeUnsupported,
    UnsupportedCrossAssetTimeframe,
    UnsupportedInstrument,
)
from .providers import (
    PROVIDER_MAPPINGS,
    CrossAssetCandle,
    CrossAssetDataStatus,
    CrossAssetProvider,
    CrossAssetProviderId,
    ProviderMapping,
    provider_mapping_for,
)
from .quotes import DailyOhlcBar, ProviderQuote, QuoteKind, ReferenceSeriesPoint

__all__ = [
    "AssetClass",
    "InstrumentSpec",
    "VolumeSemantics",
    "CANONICAL_INSTRUMENTS",
    "CROSS_ASSET_TIMEFRAMES",
    "validate_instrument",
    "validate_cross_asset_timeframe",
    "instruments_by_asset_class",
    "interval_seconds",
    "CrossAssetCandle",
    "CrossAssetProvider",
    "CrossAssetProviderId",
    "CrossAssetDataStatus",
    "ProviderMapping",
    "PROVIDER_MAPPINGS",
    "provider_mapping_for",
    "CrossAssetCatalog",
    "CrossAssetCatalogEntry",
    "build_catalog",
    "catalog_entry",
    "CrossAssetError",
    "UnsupportedInstrument",
    "UnsupportedCrossAssetTimeframe",
    "DataKind",
    "CapabilityStatus",
    "CapabilityResult",
    "CapabilityEvidence",
    "EvidenceScope",
    "PROBE_PLAN",
    "VERIFIED_CAPABILITIES",
    "verified_capabilities_for",
    "ProviderQuote",
    "QuoteKind",
    "ReferenceSeriesPoint",
    "DailyOhlcBar",
    "CrossAssetProviderNotConfigured",
    "ProviderTimeframeUnsupported",
    "CrossAssetDataUnavailable",
    "CrossAssetDataInvalid",
]
