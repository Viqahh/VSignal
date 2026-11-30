"""Server-owned cross-asset catalog.

The catalog is the single source of truth the supervisor UI reads. It
composes canonical identity (``domain``) with the frozen vendor mapping
and live credential presence (``providers`` / ``settings``) to answer one
question per instrument: *can data actually be served right now?*

Two facts are kept separate on purpose:

* **Market availability** -- every canonical instrument is part of the
  official VSignal market universe today. Nothing here is "coming soon".
* **Data status** -- whether a vendor is frozen and credentialled.

No API key, base URL or vendor ticker is exposed. The vendor *name* is
returned only where a mapping is resolved, because the supervisor needs to
know which integration is pending; the ticker stays inside the adapter.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from .capability import CapabilityEvidence, verified_capabilities_for
from .domain import (
    CANONICAL_INSTRUMENTS,
    CROSS_ASSET_TIMEFRAMES,
    AssetClass,
    VolumeSemantics,
    validate_instrument,
)
from .mt5_reference import configured_reference_symbols, selected_cross_asset_source
from .providers import CrossAssetDataStatus, provider_mapping_for
from .settings import CrossAssetSettings, cross_asset_settings


class CrossAssetCatalogEntry(BaseModel):
    model_config = {"frozen": True}

    instrument: str
    display_name: str
    asset_class: AssetClass
    quote_currency: str | None
    denominated_in: str
    supported_timeframes: tuple[str, ...]
    volume_semantics: VolumeSemantics
    data_status: CrossAssetDataStatus
    #: Vendor name where a mapping is frozen, else ``None``. Never a key,
    #: never a base URL, never the vendor's ticker.
    provider: str | None
    #: Reviewer-facing explanation when the mapping is unresolved.
    provider_note: str | None
    #: Capabilities **verified by a controlled live probe**, each keeping
    #: its provider and the exact timeframe probed (D160). Empty until a
    #: real request returned real data: a canonical instrument supporting
    #: seven product timeframes says nothing about what a free provider
    #: can actually serve for it, and a timeframe here means **that
    #: timeframe only**.
    verified_capabilities: tuple[CapabilityEvidence, ...] = ()
    #: Always true: a canonical instrument is part of the market universe
    #: whether or not its data integration is live.
    market_available: bool = True


class CrossAssetCatalog(BaseModel):
    model_config = {"frozen": True}

    count: int
    supported_timeframes: tuple[str, ...]
    instruments: tuple[CrossAssetCatalogEntry, ...]


def _credential_present(
    provider_name: str | None, settings: CrossAssetSettings
) -> bool:
    if provider_name == "TWELVE_DATA":
        return settings.has_twelve_data_credential()
    if provider_name == "FMP":
        return settings.has_fmp_credential()
    if provider_name == "MASSIVE":
        return settings.has_massive_credential()
    if provider_name == "CTRADER":
        return settings.has_ctrader_credentials()
    return False


def _evidence_for(canonical: str) -> tuple[CapabilityEvidence, ...]:
    """Evidence for this instrument, checked to actually be about it.

    The registry is keyed by instrument, so a mis-keyed record would
    otherwise be served under the wrong instrument -- attributing one
    market's verified capability to another.
    """
    records = verified_capabilities_for(canonical)
    for record in records:
        if record.instrument != canonical:
            raise ValueError(
                f"capability evidence for '{record.instrument}' is filed under "
                f"'{canonical}'"
            )
    return records


def catalog_entry(
    instrument: str, *, settings: CrossAssetSettings | None = None
) -> CrossAssetCatalogEntry:
    resolved_settings = settings or cross_asset_settings
    canonical = validate_instrument(instrument)
    spec = CANONICAL_INSTRUMENTS[canonical]
    mapping = provider_mapping_for(canonical)

    if selected_cross_asset_source() == "MT5_REFERENCE":
        symbols = configured_reference_symbols()
        configured = canonical in symbols
        return CrossAssetCatalogEntry(
            instrument=spec.instrument,
            display_name=spec.display_name,
            asset_class=spec.asset_class,
            quote_currency=spec.quote_currency,
            denominated_in=spec.denominated_in,
            supported_timeframes=CROSS_ASSET_TIMEFRAMES,
            volume_semantics=spec.volume_semantics,
            data_status=(
                CrossAssetDataStatus.PROVIDER_CONFIGURED
                if configured else CrossAssetDataStatus.PROVIDER_NOT_AVAILABLE
            ),
            provider="MT5_REFERENCE" if configured else None,
            provider_note=(
                "Dedicated MT5 reference source configured; availability is checked "
                "on each request."
                if configured else "No approved MT5 reference symbol is configured."
            ),
            verified_capabilities=(),
        )

    provider_name = mapping.provider.value if mapping.provider is not None else None
    configured = mapping.is_resolved and _credential_present(
        provider_name, resolved_settings
    )

    return CrossAssetCatalogEntry(
        instrument=spec.instrument,
        display_name=spec.display_name,
        asset_class=spec.asset_class,
        quote_currency=spec.quote_currency,
        denominated_in=spec.denominated_in,
        supported_timeframes=CROSS_ASSET_TIMEFRAMES,
        volume_semantics=spec.volume_semantics,
        data_status=(
            CrossAssetDataStatus.PROVIDER_CONFIGURED
            if configured
            else CrossAssetDataStatus.PROVIDER_NOT_AVAILABLE
        ),
        provider=provider_name,
        provider_note=mapping.note,
        verified_capabilities=_evidence_for(canonical),
    )


def build_catalog(*, settings: CrossAssetSettings | None = None) -> CrossAssetCatalog:
    entries: Sequence[CrossAssetCatalogEntry] = tuple(
        catalog_entry(instrument, settings=settings)
        for instrument in CANONICAL_INSTRUMENTS
    )
    return CrossAssetCatalog(
        count=len(entries),
        supported_timeframes=CROSS_ASSET_TIMEFRAMES,
        instruments=tuple(entries),
    )
