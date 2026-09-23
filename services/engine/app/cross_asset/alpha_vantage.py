"""Minimal read-only Alpha Vantage cross-asset adapter (D159, free tier).

Scope is four capabilities and nothing else:

* ``GOLD_SILVER_SPOT`` -- the current gold/silver reference price.
* ``GOLD_SILVER_HISTORY`` -- the daily gold/silver reference series.
* ``WTI`` / ``BRENT`` -- the published daily crude benchmarks.

**The dedicated commodity functions are used, not the FX ones (D160).**
Gold and silver are commodities with their own documented endpoints;
routing them through ``CURRENCY_EXCHANGE_RATE``/``FX_DAILY`` treats a
metal as a currency pair and reads a different product's contract. Tests
assert those two FX functions are never requested for a metal.

**Honest typing is the whole point.** Every one of these four endpoints
returns one value per date or per moment, so they produce
``ProviderQuote`` and ``ReferenceSeriesPoint`` -- **never** a
``CrossAssetCandle``. ``GOLD_SILVER_HISTORY`` is a daily close/reference
series, not a verified OHLC feed, so no candle is constructed from it at
all: turning a single value into ``open == high == low == close`` would
manufacture a bar that never existed.

This adapter reads ``ALPHA_VANTAGE_API_KEY`` through this package's own
settings. It does not touch, import, or change the accepted A9 NEWS
provider, its settings or its semantics.

No credential means no request. The key is never logged, never echoed
into an error, and never returned. Alpha Vantage reports auth, rate-limit
and entitlement problems **in-band under HTTP 200**, so every response is
inspected for those markers before it is parsed.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import httpx

from .capability import ALPHA_VANTAGE_CANDIDATES
from .domain import CANONICAL_INSTRUMENTS, AssetClass, validate_instrument
from .errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetEntitlementUnavailable,
    CrossAssetProviderNotConfigured,
    CrossAssetRateLimited,
)
from .providers import CrossAssetProviderId
from .quotes import ProviderQuote, QuoteKind, ReferenceSeriesPoint
from .settings import CrossAssetSettings, cross_asset_settings

_QUERY_PATH = "/query"

#: Canonical instrument -> the Alpha Vantage crude benchmark function.
_CRUDE_FUNCTION = {"WTIUSD": "WTI", "BRENTUSD": "BRENT"}

#: Substrings Alpha Vantage uses in its in-band refusal bodies. Matched
#: case-insensitively against the *keys and short messages only*; the raw
#: body is never surfaced.
_RATE_LIMIT_MARKERS = ("rate limit", "call frequency", "higher api call volume")
_ENTITLEMENT_MARKERS = ("premium", "subscribe", "not available")


class AlphaVantageCrossAssetProvider:
    """Read-only metals/crude adapter. Four capabilities, no more."""

    provider_id = CrossAssetProviderId.ALPHA_VANTAGE

    def __init__(
        self,
        settings: CrossAssetSettings | None = None,
        *,
        client: httpx.Client | None = None,
        timeout: float = 15.0,
    ) -> None:
        self._settings = settings or cross_asset_settings
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=self._settings.alpha_vantage_base_url, timeout=timeout
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> AlphaVantageCrossAssetProvider:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # -- request ------------------------------------------------------------

    def _get(self, params: dict[str, str]) -> dict:
        if not self._settings.has_alpha_vantage_credential():
            raise CrossAssetProviderNotConfigured(
                "Alpha Vantage credential is not configured"
            )
        query = {
            **params,
            # Documented vendor auth scheme. Never logged or echoed back.
            "apikey": self._settings.alpha_vantage_api_key.get_secret_value(),  # type: ignore[union-attr]
        }
        try:
            response = self._client.get(_QUERY_PATH, params=query)
        except httpx.TimeoutException as exc:
            raise CrossAssetDataUnavailable("Alpha Vantage request timed out") from exc
        except httpx.HTTPError as exc:
            raise CrossAssetDataUnavailable(
                f"Alpha Vantage request failed: {type(exc).__name__}"
            ) from exc

        if response.status_code != 200:
            raise CrossAssetDataUnavailable(
                f"Alpha Vantage returned HTTP {response.status_code}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise CrossAssetDataInvalid("Alpha Vantage returned a non-JSON body") from exc
        if not isinstance(payload, dict):
            raise CrossAssetDataInvalid("Alpha Vantage returned an unexpected body")

        _raise_for_inband_refusal(payload)
        return payload

    # -- capabilities -------------------------------------------------------

    def fetch_metal_spot(self, *, instrument: str) -> ProviderQuote:
        """``GOLD_SILVER_SPOT`` -- one reference price, explicitly not a bar.

        The dedicated commodity function, not ``CURRENCY_EXCHANGE_RATE``:
        gold is not a currency pair.

        The vendor documents the endpoint and its parameters but does not
        freeze a response envelope, so **both** the flat top-level record
        and a nested ``data`` form are accepted -- through one strict
        parser, so neither shape can relax the other's rules. An
        unrecognized envelope is a typed parse error, never a guess.
        """
        canonical = _validate_metal(instrument)
        symbol = ALPHA_VANTAGE_CANDIDATES[canonical]
        payload = self._get({"function": "GOLD_SILVER_SPOT", "symbol": symbol})

        record = _spot_record(payload)
        # Identity check wherever the vendor echoes what it priced --
        # checked on the envelope and the record, since either may carry it.
        for source in (payload, record):
            returned = str(source.get("symbol") or "").strip().upper()
            if returned and returned != symbol:
                raise CrossAssetDataInvalid(
                    f"Alpha Vantage priced '{returned}', not the requested instrument"
                )

        return ProviderQuote(
            provider=self.provider_id.value,
            instrument=canonical,
            kind=QuoteKind.SPOT,
            price=_positive_decimal(
                _first(record, "price", "value", "close", "rate"), "spot price"
            ),
            # No timestamp, or one whose timezone is not established, means
            # `None`. The local wall clock is never substituted.
            as_of=_optional_utc(
                _first(record, "timestamp", "date", "last_refreshed", "last_updated")
            ),
        )

    def fetch_metal_daily(
        self, *, instrument: str, limit: int = 5
    ) -> Sequence[ReferenceSeriesPoint]:
        """``GOLD_SILVER_HISTORY`` -- a daily reference series.

        Returns ``ReferenceSeriesPoint`` values **only**. This endpoint is
        a daily close/reference history, not a verified OHLC feed, so no
        ``CrossAssetCandle`` is constructed from it under any
        circumstances -- not even if a row happened to carry extra fields.

        Each point keeps a **date**. The vendor states a trading date, not
        an instant, and inventing UTC midnight for it would fabricate a
        timestamp.
        """
        canonical = _validate_metal(instrument)
        symbol = ALPHA_VANTAGE_CANDIDATES[canonical]
        payload = self._get(
            {
                "function": "GOLD_SILVER_HISTORY",
                "symbol": symbol,
                "interval": "daily",
            }
        )

        returned = str(payload.get("symbol", "")).strip().upper()
        if returned and returned != symbol:
            raise CrossAssetDataInvalid(
                f"Alpha Vantage returned '{returned}', not the requested instrument"
            )

        rows = payload.get("data")
        if not isinstance(rows, list):
            raise CrossAssetDataInvalid("Alpha Vantage body has no 'data' list")

        points: list[ReferenceSeriesPoint] = []
        for row in rows[: max(1, int(limit))]:
            if not isinstance(row, dict):
                raise CrossAssetDataInvalid("Alpha Vantage metals row is not an object")
            raw_value = _first(row, "value", "close", "price")
            # A non-publication day is a hole, not a price: skipped rather
            # than carried forward from the previous row.
            if isinstance(raw_value, str) and raw_value.strip() in (".", ""):
                continue
            points.append(
                ReferenceSeriesPoint(
                    provider=self.provider_id.value,
                    instrument=canonical,
                    observed_on=_iso_date(_first(row, "date", "timestamp")),
                    value=_decimal(raw_value, "value"),
                )
            )
        return tuple(points)

    def fetch_crude_daily(
        self, *, instrument: str, limit: int = 5
    ) -> Sequence[ReferenceSeriesPoint]:
        """WTI / BRENT -- a published daily benchmark.

        One value per date. It is **never** widened into a candle: the
        vendor states no open, high or low, and inventing them would
        fabricate a bar.
        """
        canonical = validate_instrument(instrument)
        function = _CRUDE_FUNCTION.get(canonical)
        if function is None:
            raise CrossAssetProviderNotConfigured(
                f"Alpha Vantage has no crude benchmark for '{canonical}'"
            )
        payload = self._get({"function": function, "interval": "daily"})
        rows = payload.get("data")
        if not isinstance(rows, list):
            raise CrossAssetDataInvalid("Alpha Vantage body has no 'data' list")

        points: list[ReferenceSeriesPoint] = []
        for row in rows[: max(1, int(limit))]:
            if not isinstance(row, dict):
                raise CrossAssetDataInvalid("Alpha Vantage crude row is not an object")
            raw_value = row.get("value")
            # The series legitimately carries "." for a non-publication
            # day. That is a hole, not a price, and it is skipped rather
            # than carried forward from the previous day.
            if isinstance(raw_value, str) and raw_value.strip() in (".", ""):
                continue
            points.append(
                ReferenceSeriesPoint(
                    provider=self.provider_id.value,
                    instrument=canonical,
                    observed_on=_iso_date(row.get("date")),
                    value=_decimal(raw_value, "value"),
                )
            )
        return tuple(points)


def _validate_metal(instrument: str) -> str:
    canonical = validate_instrument(instrument)
    if CANONICAL_INSTRUMENTS[canonical].asset_class is not AssetClass.METAL:
        raise CrossAssetProviderNotConfigured(
            f"'{canonical}' is not an Alpha Vantage metals capability"
        )
    return canonical


def _raise_for_inband_refusal(payload: dict) -> None:
    """Alpha Vantage refuses under HTTP 200, so the body decides.

    Only the vendor's short message is inspected, and only a sanitized
    classification leaves this function -- never the body itself.
    """
    for key in ("Note", "Information", "Error Message"):
        message = payload.get(key)
        if not isinstance(message, str) or not message.strip():
            continue
        lowered = message.lower()
        if any(marker in lowered for marker in _RATE_LIMIT_MARKERS):
            raise CrossAssetRateLimited(
                "Alpha Vantage free-tier request limit reached"
            )
        if any(marker in lowered for marker in _ENTITLEMENT_MARKERS):
            raise CrossAssetEntitlementUnavailable(
                "Alpha Vantage does not serve this data on the free tier"
            )
        raise CrossAssetDataUnavailable("Alpha Vantage refused the request")


def _spot_record(payload: dict) -> dict:
    """The single spot record, from whichever envelope the vendor used."""
    block = payload.get("data")
    if isinstance(block, list):
        block = block[0] if block else None
    if isinstance(block, dict):
        return block
    if block is None and any(
        key in payload for key in ("price", "value", "close", "rate")
    ):
        # Flat top-level record.
        return payload
    raise CrossAssetDataInvalid("Alpha Vantage body has no recognizable spot record")


def _positive_decimal(raw: object, field: str) -> Decimal:
    value = _decimal(raw, field)
    if not value.is_finite() or value <= 0:
        raise CrossAssetDataInvalid(f"Alpha Vantage {field} is not a positive decimal")
    return value


def _optional_utc(raw: object) -> datetime | None:
    """Aware timestamp -> UTC. Naive or absent -> ``None``.

    A naive vendor timestamp has no established timezone on this endpoint,
    so attaching UTC would invent one and silently shift the observation.
    ``None`` says what is actually known.
    """
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip().replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(UTC)


def _first(block: dict, *keys: str) -> object:
    """First present key. Vendor commodity shapes vary by endpoint, and a
    missing value must surface as a typed parse error rather than as a
    silently-defaulted zero."""
    for key in keys:
        if key in block and block[key] not in (None, ""):
            return block[key]
    return None


def _decimal(raw: object, field: str) -> Decimal:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        # `repr` keeps the printed value rather than the binary float
        # expansion, so a JSON number survives as the decimal it looked like.
        raw = repr(raw)
    if not isinstance(raw, str) or not raw.strip():
        raise CrossAssetDataInvalid(f"Alpha Vantage {field} is missing")
    try:
        return Decimal(raw.strip())
    except InvalidOperation as exc:
        raise CrossAssetDataInvalid(f"Alpha Vantage {field} is not a decimal") from exc


def _iso_date(raw: object) -> date:
    if not isinstance(raw, str) or not raw.strip():
        raise CrossAssetDataInvalid("Alpha Vantage row has no date")
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError as exc:
        raise CrossAssetDataInvalid("Alpha Vantage date is not ISO-8601") from exc
