"""Minimal read-only Alpha Vantage cross-asset adapter (D159, free tier).

Scope is four capabilities and nothing else:

* ``GOLD_SILVER_SPOT`` -- one exchange rate for ``XAU``/``XAG`` vs USD.
* ``GOLD_SILVER_HISTORY`` -- the daily FX series for the same pairs.
* ``WTI`` / ``BRENT`` -- the published daily crude benchmarks.

**Honest typing is the whole point.** The crude endpoints return one
value per date, so they produce ``ReferenceSeriesPoint``, never a candle:
turning a single value into ``open == high == low == close`` would
manufacture a bar that never existed. The metals daily series produces a
``CrossAssetCandle`` **only when the provider genuinely supplies all four
OHLC fields**, and degrades to reference points otherwise.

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
from .providers import CrossAssetCandle, CrossAssetProviderId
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
        """GOLD_SILVER_SPOT -- one reference rate, explicitly not a bar."""
        canonical = _validate_metal(instrument)
        payload = self._get(
            {
                "function": "CURRENCY_EXCHANGE_RATE",
                "from_currency": ALPHA_VANTAGE_CANDIDATES[canonical],
                "to_currency": "USD",
            }
        )
        block = payload.get("Realtime Currency Exchange Rate")
        if not isinstance(block, dict):
            raise CrossAssetDataInvalid("Alpha Vantage body has no exchange-rate block")

        # Identity check: the vendor echoes the pair it actually priced.
        returned = str(block.get("1. From_Currency Code", "")).strip().upper()
        expected = ALPHA_VANTAGE_CANDIDATES[canonical]
        if returned and returned != expected:
            raise CrossAssetDataInvalid(
                f"Alpha Vantage priced '{returned}', not the requested instrument"
            )

        return ProviderQuote(
            provider=self.provider_id.value,
            instrument=canonical,
            kind=QuoteKind.SPOT,
            price=_decimal(block.get("5. Exchange Rate"), "exchange rate"),
            as_of=_utc_datetime(block.get("6. Last Refreshed")),
        )

    def fetch_metal_daily(
        self, *, instrument: str, limit: int = 5
    ) -> tuple[Sequence[CrossAssetCandle], Sequence[ReferenceSeriesPoint]]:
        """GOLD_SILVER_HISTORY.

        Returns ``(candles, reference_points)``. A row becomes a candle
        **only** when the provider supplies all four OHLC fields; a row
        that carries only a close becomes a reference point instead. The
        two lists are never merged, and a missing field is never filled in
        from a neighbouring one.
        """
        canonical = _validate_metal(instrument)
        symbol = ALPHA_VANTAGE_CANDIDATES[canonical]
        payload = self._get(
            {
                "function": "FX_DAILY",
                "from_symbol": symbol,
                "to_symbol": "USD",
                "outputsize": "compact",
            }
        )
        series = payload.get("Time Series FX (Daily)")
        if not isinstance(series, dict):
            raise CrossAssetDataInvalid("Alpha Vantage body has no daily FX series")

        spec = CANONICAL_INSTRUMENTS[canonical]
        candles: list[CrossAssetCandle] = []
        points: list[ReferenceSeriesPoint] = []
        for raw_date in sorted(series)[-max(1, int(limit)):]:
            row = series[raw_date]
            if not isinstance(row, dict):
                raise CrossAssetDataInvalid("Alpha Vantage daily row is not an object")
            observed_on = _iso_date(raw_date)
            fields = {
                name: row.get(key)
                for name, key in (
                    ("open", "1. open"),
                    ("high", "2. high"),
                    ("low", "3. low"),
                    ("close", "4. close"),
                )
            }
            if all(isinstance(value, str) and value.strip() for value in fields.values()):
                try:
                    candles.append(
                        CrossAssetCandle(
                            provider=self.provider_id,
                            instrument=canonical,
                            asset_class=spec.asset_class,
                            timeframe="D1",
                            # A daily FX row's session boundary is the
                            # vendor's own; it is recorded as that date at
                            # 00:00Z, which is the only instant the vendor
                            # actually states.
                            open_time=datetime(
                                observed_on.year, observed_on.month,
                                observed_on.day, tzinfo=UTC,
                            ),
                            open=_decimal(fields["open"], "open"),
                            high=_decimal(fields["high"], "high"),
                            low=_decimal(fields["low"], "low"),
                            close=_decimal(fields["close"], "close"),
                            # Spot metals have no consolidated exchange
                            # volume; nothing is invented here.
                            volume=None,
                            is_closed=True,
                        )
                    )
                except (TypeError, ValueError) as exc:
                    raise CrossAssetDataInvalid(
                        f"Alpha Vantage daily row failed validation: {type(exc).__name__}"
                    ) from exc
            elif isinstance(fields["close"], str) and fields["close"].strip():
                # Close only: a reference point, never a one-value candle.
                points.append(
                    ReferenceSeriesPoint(
                        provider=self.provider_id.value,
                        instrument=canonical,
                        observed_on=observed_on,
                        value=_decimal(fields["close"], "close"),
                    )
                )
            else:
                raise CrossAssetDataInvalid("Alpha Vantage daily row has no usable price")
        return tuple(candles), tuple(points)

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


def _decimal(raw: object, field: str) -> Decimal:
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


def _utc_datetime(raw: object) -> datetime:
    """Alpha Vantage stamps its exchange-rate block in UTC and says so in
    a sibling field; the timestamp itself is naive, so UTC is attached
    explicitly rather than left ambiguous."""
    if not isinstance(raw, str) or not raw.strip():
        raise CrossAssetDataInvalid("Alpha Vantage quote has no timestamp")
    text = raw.strip().replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise CrossAssetDataInvalid("Alpha Vantage timestamp is not ISO-8601") from exc
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)

