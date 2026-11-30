"""Cross-asset catalog + candle HTTP boundary (D156).

A sibling market-data surface. It does not touch, wrap or re-route the accepted
crypto endpoints (`/api/v1/analysis`, `/api/v2/analysis`,
`/api/v3/analysis`, `/api/v1/market-data`, scanner, explanations or chart
review). The dedicated D163B analysis route is implemented separately in
``app.api.cross_asset_analysis``; this module remains catalog/candles only.

Every failure -- unknown instrument, unresolved vendor mapping, missing
credential, provider fault -- returns the same stable
``{"detail": {"code", "message"}}`` body the rest of the API uses. No
API key, vendor base URL or vendor ticker is ever serialized.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.cross_asset import (
    CROSS_ASSET_TIMEFRAMES,
    CrossAssetError,
    CrossAssetProviderNotConfigured,
    DataKind,
    ProviderTimeframeUnsupported,
    build_catalog,
    catalog_entry,
    provider_mapping_for,
    validate_cross_asset_timeframe,
    validate_instrument,
    verified_capabilities_for,
)
from app.cross_asset.domain import interval_seconds
from app.cross_asset.fmp import FmpIndexProvider
from app.cross_asset.massive import MassiveCrossAssetProvider
from app.cross_asset.mt5_reference import (
    Mt5ReferenceProvider,
    configured_reference_symbols,
    selected_cross_asset_source,
)
from app.cross_asset.runtime import INTRADAY_ACTIVE_MAX_AGE
from app.cross_asset.twelve_data import TwelveDataCrossAssetProvider

from .cross_asset_analysis_service import (
    LiveCrossAssetMarketDataGateway,
    resolve_runtime_capability,
)

router = APIRouter(prefix="/api/v1/cross-assets", tags=["cross-assets"])


def _http_exception(exc: CrossAssetError) -> HTTPException:
    return HTTPException(
        status_code=exc.http_status,
        detail={"code": exc.code, "message": str(exc)},
    )


@router.get("")
def get_cross_asset_catalog() -> dict:
    """Server-owned canonical metadata for the whole cross-asset universe."""
    try:
        return build_catalog().model_dump(mode="json")
    except CrossAssetError as exc:
        raise _http_exception(exc) from exc


@router.get("/reference-health")
def get_reference_health() -> dict:
    """Bounded per-market diagnosis; never treats configuration as live coverage."""
    try:
        if selected_cross_asset_source() != "MT5_REFERENCE":
            return {"source": "VENDOR", "markets": {}}
        symbols = configured_reference_symbols()
    except CrossAssetError as exc:
        raise _http_exception(exc) from exc
    provider = Mt5ReferenceProvider()
    markets = {}
    for instrument in symbols:
        markets[instrument] = {}
        for timeframe in CROSS_ASSET_TIMEFRAMES:
            if timeframe == "D1":
                markets[instrument][timeframe] = "SESSION_DATE_UNVERIFIED"
                continue
            try:
                candles = provider.fetch_candles(
                    instrument=instrument, timeframe=timeframe, limit=1
                )
                latest = candles[-1].open_time
                age = datetime.now(UTC) - latest - timedelta(seconds=interval_seconds(timeframe))
                markets[instrument][timeframe] = {
                    "status": (
                        "AVAILABLE" if age <= INTRADAY_ACTIVE_MAX_AGE[timeframe]
                        else "SCHEDULED_CLOSURE"
                    ),
                    "latest_closed_open": latest.isoformat(),
                }
            except CrossAssetError as exc:
                markets[instrument][timeframe] = {"status": "UNAVAILABLE", "code": exc.code}
    return {"source": "MT5_REFERENCE", "markets": markets}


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
        gateway = LiveCrossAssetMarketDataGateway()
        if gateway.provenance == "MT5_REFERENCE":
            capability = resolve_runtime_capability(
                instrument=canonical, timeframe=canonical_timeframe, provider="MT5_REFERENCE"
            )
            candles = gateway.fetch(capability, instrument=canonical, limit=limit)
            return {
                "instrument": canonical,
                "timeframe": canonical_timeframe,
                "count": len(candles),
                "candles": [candle.model_dump(mode="json") for candle in candles],
            }
        mapping = provider_mapping_for(canonical)
        if mapping.provider is None:
            raise CrossAssetProviderNotConfigured(
                f"no market-data provider is configured for '{canonical}'"
            )
        evidence = next(
            (
                record
                for record in reversed(verified_capabilities_for(canonical))
                if record.timeframe == canonical_timeframe
                and record.data_kind
                in (DataKind.INTRADAY_CANDLES, DataKind.D1_CANDLES)
            ),
            None,
        )
        if evidence is None:
            raise ProviderTimeframeUnsupported(
                f"'{canonical}' has no verified {canonical_timeframe} OHLC capability"
            )

        if evidence.provider == "TWELVE_DATA":
            provider = TwelveDataCrossAssetProvider()
            try:
                candles = (
                    provider.fetch_daily(instrument=canonical, limit=limit)
                    if canonical_timeframe == "D1"
                    else provider.fetch_candles(
                        instrument=canonical,
                        timeframe=canonical_timeframe,
                        limit=limit,
                    )
                )
            finally:
                provider.close()
        elif evidence.provider == "FMP":
            provider = FmpIndexProvider()
            try:
                candles = provider.fetch_index_daily(
                    instrument=canonical, limit=limit
                )
            finally:
                provider.close()
        elif evidence.provider == "MASSIVE":
            provider = MassiveCrossAssetProvider()
            try:
                candles = (
                    provider.fetch_daily(instrument=canonical, limit=limit)
                    if canonical_timeframe == "D1"
                    else provider.fetch_candles(
                        instrument=canonical,
                        timeframe=canonical_timeframe,
                        limit=limit,
                    )
                )
            finally:
                provider.close()
        else:
            raise CrossAssetProviderNotConfigured(
                f"no adapter is available for provider '{evidence.provider}'"
            )
    except CrossAssetError as exc:
        raise _http_exception(exc) from exc

    return {
        "instrument": canonical,
        "timeframe": canonical_timeframe,
        "count": len(candles),
        "candles": [candle.model_dump(mode="json") for candle in candles],
    }
