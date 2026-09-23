"""Cross-asset catalog + candle HTTP boundary (D156).

A new sibling surface. It does not touch, wrap or re-route the accepted
crypto endpoints (`/api/v1/analysis`, `/api/v2/analysis`,
`/api/v3/analysis`, `/api/v1/market-data`, scanner, history,
explanations, chart review), and it adds **no signal endpoint**: there is
no cross-asset BUY/SELL, direction, strength, TP, SL or risk output
anywhere in this module, because cross-asset strategy and risk
calibration has not been validated.

Every failure -- unknown instrument, unresolved vendor mapping, missing
credential, provider fault -- returns the same stable
``{"detail": {"code", "message"}}`` body the rest of the API uses. No
API key, vendor base URL or vendor ticker is ever serialized.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.cross_asset import (
    CrossAssetError,
    CrossAssetProviderNotConfigured,
    ProviderTimeframeUnsupported,
    build_catalog,
    catalog_entry,
    provider_mapping_for,
    validate_cross_asset_timeframe,
    validate_instrument,
)
from app.cross_asset.fmp import FmpIndexProvider
from app.cross_asset.providers import CrossAssetProviderId
from app.cross_asset.twelve_data import TwelveDataCrossAssetProvider

router = APIRouter(prefix="/api/v1/cross-assets", tags=["cross-assets"])


def _http_exception(exc: CrossAssetError) -> HTTPException:
    return HTTPException(
        status_code=exc.http_status,
        detail={"code": exc.code, "message": str(exc)},
    )


@router.get("")
def get_cross_asset_catalog() -> dict:
    """Server-owned canonical metadata for the whole cross-asset universe."""
    return build_catalog().model_dump(mode="json")


@router.get("/{instrument}")
def get_cross_asset(instrument: str) -> dict:
    try:
        return catalog_entry(validate_instrument(instrument)).model_dump(mode="json")
    except CrossAssetError as exc:
        raise _http_exception(exc) from exc


@router.get("/{instrument}/candles")
def get_cross_asset_candles(
    instrument: str,
    timeframe: str,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> dict:
    """Normalized cross-asset candles, or a typed failure.

    Fails closed: an instrument with no frozen vendor ticker, or a vendor
    with no configured credential, returns
    ``CROSS_ASSET_PROVIDER_NOT_AVAILABLE`` rather than a proxy instrument,
    a substituted ticker or a synthesized price.
    """
    try:
        canonical = validate_instrument(instrument)
        canonical_timeframe = validate_cross_asset_timeframe(timeframe)
        mapping = provider_mapping_for(canonical)

        if mapping.provider is None:
            raise CrossAssetProviderNotConfigured(
                f"no market-data provider is configured for '{canonical}'"
            )
        if mapping.provider is CrossAssetProviderId.TWELVE_DATA:
            provider = TwelveDataCrossAssetProvider()
            try:
                candles = provider.fetch_candles(
                    instrument=canonical, timeframe=canonical_timeframe, limit=limit
                )
            finally:
                provider.close()
        elif mapping.provider is CrossAssetProviderId.FMP:
            if canonical_timeframe != "D1":
                raise ProviderTimeframeUnsupported(
                    "FMP cash-index capability is verified for D1 only"
                )
            provider = FmpIndexProvider()
            try:
                candles = provider.fetch_index_daily(
                    instrument=canonical, limit=limit
                )
            finally:
                provider.close()
        else:
            raise CrossAssetProviderNotConfigured(
                f"no adapter is available for provider '{mapping.provider.value}'"
            )
    except CrossAssetError as exc:
        raise _http_exception(exc) from exc

    return {
        "instrument": canonical,
        "timeframe": canonical_timeframe,
        "count": len(candles),
        "candles": [candle.model_dump(mode="json") for candle in candles],
    }
