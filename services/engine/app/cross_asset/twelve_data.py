"""Twelve Data adapter for spot FX and spot metals.

Scope is exactly the six instruments whose vendor ticker is frozen in
``PROVIDER_MAPPINGS``. The adapter refuses anything else rather than
improvising a ticker.

No credential means no request: the adapter fails closed with
``CrossAssetProviderNotConfigured`` before any network call. The key is
sent as a query parameter because that is the vendor's documented scheme;
it is never logged, never echoed into an error message and never returned
to a caller.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

import httpx

from .domain import CANONICAL_INSTRUMENTS, validate_cross_asset_timeframe, validate_instrument
from .errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetProviderNotConfigured,
)
from .providers import (
    CrossAssetCandle,
    CrossAssetProviderId,
    ensure_ascending_unique,
    provider_mapping_for,
)
from .settings import CrossAssetSettings, cross_asset_settings

_TIME_SERIES_PATH = "/time_series"

#: canonical VSignal timeframe -> Twelve Data interval string.
TIMEFRAME_TO_TWELVE_DATA: dict[str, str] = {
    "M1": "1min",
    "M5": "5min",
    "M15": "15min",
    "M30": "30min",
    "H1": "1h",
    "H4": "4h",
    "D1": "1day",
}


class TwelveDataCrossAssetProvider:
    """Read-only spot FX / spot metal adapter."""

    provider_id = CrossAssetProviderId.TWELVE_DATA

    MAX_PAGE_SIZE = 5000

    def __init__(
        self,
        settings: CrossAssetSettings | None = None,
        *,
        client: httpx.Client | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._settings = settings or cross_asset_settings
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=self._settings.twelve_data_base_url, timeout=timeout
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> TwelveDataCrossAssetProvider:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # -- fetch --------------------------------------------------------------

    def fetch_candles(
        self, *, instrument: str, timeframe: str, limit: int = 100
    ) -> Sequence[CrossAssetCandle]:
        canonical = validate_instrument(instrument)
        canonical_timeframe = validate_cross_asset_timeframe(timeframe)
        mapping = provider_mapping_for(canonical)

        if mapping.provider is not self.provider_id or mapping.provider_ticker is None:
            raise CrossAssetProviderNotConfigured(
                f"no Twelve Data ticker is frozen for instrument '{canonical}'"
            )
        if not self._settings.has_twelve_data_credential():
            raise CrossAssetProviderNotConfigured(
                "Twelve Data credential is not configured"
            )

        page_size = max(1, min(int(limit), self.MAX_PAGE_SIZE))
        params = {
            "symbol": mapping.provider_ticker,
            "interval": TIMEFRAME_TO_TWELVE_DATA[canonical_timeframe],
            "outputsize": page_size,
            "timezone": "UTC",
            "order": "ASC",
            # Documented vendor auth scheme. Never logged or echoed back.
            "apikey": self._settings.twelve_data_api_key.get_secret_value(),  # type: ignore[union-attr]
        }

        try:
            response = self._client.get(_TIME_SERIES_PATH, params=params)
        except httpx.TimeoutException as exc:
            raise CrossAssetDataUnavailable("Twelve Data request timed out") from exc
        except httpx.HTTPError as exc:
            raise CrossAssetDataUnavailable(
                f"Twelve Data request failed: {type(exc).__name__}"
            ) from exc

        if response.status_code != 200:
            raise CrossAssetDataUnavailable(
                f"Twelve Data returned HTTP {response.status_code}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise CrossAssetDataInvalid("Twelve Data returned a non-JSON body") from exc

        candles = self._parse(payload, canonical, canonical_timeframe)
        ensure_ascending_unique(candles)
        return candles

    # -- parsing ------------------------------------------------------------

    def _parse(
        self, payload: object, instrument: str, timeframe: str
    ) -> tuple[CrossAssetCandle, ...]:
        if not isinstance(payload, dict):
            raise CrossAssetDataInvalid("Twelve Data returned an unexpected body")

        # The vendor signals errors in-band with a 200 status.
        status = payload.get("status")
        if status == "error":
            raise CrossAssetDataUnavailable("Twelve Data reported an error status")

        values = payload.get("values")
        if not isinstance(values, list):
            raise CrossAssetDataInvalid("Twelve Data body has no 'values' list")

        spec = CANONICAL_INSTRUMENTS[instrument]
        parsed: list[CrossAssetCandle] = []
        for row in values:
            if not isinstance(row, dict):
                raise CrossAssetDataInvalid("Twelve Data row is not an object")
            try:
                candle = CrossAssetCandle(
                    provider=self.provider_id,
                    instrument=instrument,
                    asset_class=spec.asset_class,
                    timeframe=timeframe,
                    open_time=_parse_utc(row.get("datetime")),
                    open=_parse_decimal(row.get("open")),
                    high=_parse_decimal(row.get("high")),
                    low=_parse_decimal(row.get("low")),
                    close=_parse_decimal(row.get("close")),
                    # Spot FX and spot metals have no consolidated exchange
                    # volume. Whatever the vendor puts in this field is not
                    # exchange volume, so it is dropped rather than relabelled.
                    volume=None,
                    is_closed=True,
                )
            except (TypeError, ValueError) as exc:
                raise CrossAssetDataInvalid(
                    f"Twelve Data row failed validation: {type(exc).__name__}"
                ) from exc
            parsed.append(candle)
        return tuple(parsed)


def _parse_decimal(raw: object) -> Decimal:
    """Parse a vendor decimal string without ever passing through float."""
    if not isinstance(raw, str) or not raw.strip():
        raise CrossAssetDataInvalid("Twelve Data price field is missing")
    try:
        return Decimal(raw)
    except InvalidOperation as exc:
        raise CrossAssetDataInvalid("Twelve Data price field is not a decimal") from exc


def _parse_utc(raw: object) -> datetime:
    """Parse the vendor timestamp into an aware UTC datetime.

    The request pins ``timezone=UTC``, so a naive vendor timestamp is UTC
    wall time and is attached to UTC explicitly rather than left naive.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise CrossAssetDataInvalid("Twelve Data row has no datetime")
    text = raw.strip().replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise CrossAssetDataInvalid("Twelve Data datetime is not ISO-8601") from exc
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
