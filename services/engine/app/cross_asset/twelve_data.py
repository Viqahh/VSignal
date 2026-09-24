"""Twelve Data adapter for spot FX and spot metals.

Scope is exactly the six instruments whose vendor ticker is frozen in
``PROVIDER_MAPPINGS``. The adapter refuses anything else rather than
improvising a ticker.

No credential means no request: the adapter fails closed with
``CrossAssetProviderNotConfigured`` before any network call. The key is
sent as a query parameter because that is the vendor's documented scheme;
it is never logged, never echoed into an error message and never returned
to a caller.

Two time-semantics rules, both deliberate:

**D1 stays date-keyed.** The vendor's ``1day`` row states a session date,
not a verified UTC instant. Daily reads therefore produce
``DailyOhlcBar`` and never attach a made-up midnight timestamp.

**Closedness is derived, never assumed.** The vendor returns the running
bar alongside completed ones, so a bar is treated as closed only when
``open_time + interval <= reference_time`` against an injected UTC clock,
and any bar that is not yet closed is dropped. Nothing partial is ever
returned, and no test has to depend on a wall clock.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation

import httpx

from .capability import TWELVE_DATA_CANDIDATES
from .domain import (
    CANONICAL_INSTRUMENTS,
    interval_seconds,
    validate_cross_asset_timeframe,
    validate_instrument,
)
from .errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetEntitlementUnavailable,
    CrossAssetProviderNotConfigured,
    CrossAssetRateLimited,
    ProviderTimeframeUnsupported,
)
from .providers import (
    CrossAssetCandle,
    CrossAssetProviderId,
    ensure_ascending_unique,
    provider_mapping_for,
)
from .quotes import DailyOhlcBar
from .settings import CrossAssetSettings, cross_asset_settings

_TIME_SERIES_PATH = "/time_series"

#: canonical VSignal timeframe -> Twelve Data interval string, for the
#: timeframes whose time semantics are verified. ``D1`` is absent on
#: purpose -- see the module docstring and ``PROVIDER_UNSUPPORTED_NOTE``.
TIMEFRAME_TO_TWELVE_DATA: dict[str, str] = {
    "M1": "1min",
    "M5": "5min",
    "M15": "15min",
    "M30": "30min",
    "H1": "1h",
    "H4": "4h",
    "D1": "1day",
}

#: Canonical VSignal timeframes this adapter cannot yet fetch, with why.
#: A product timeframe is not automatically a provider capability.
PROVIDER_UNSUPPORTED_TIMEFRAMES: dict[str, str] = {}


def _utc_now() -> datetime:
    return datetime.now(UTC)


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
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._settings = settings or cross_asset_settings
        # Injected so closedness is deterministic and no test reads a wall
        # clock to decide whether a fixture bar is complete.
        self._clock = clock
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

        if canonical_timeframe == "D1":
            raise ProviderTimeframeUnsupported(
                "D1 is date-keyed; use fetch_daily rather than inventing an open_time"
            )
        if canonical_timeframe in PROVIDER_UNSUPPORTED_TIMEFRAMES:
            raise ProviderTimeframeUnsupported(
                f"Twelve Data fetch for timeframe '{canonical_timeframe}' is not "
                f"a verified capability: "
                f"{PROVIDER_UNSUPPORTED_TIMEFRAMES[canonical_timeframe]}"
            )
        if mapping.provider is not self.provider_id or mapping.provider_ticker is None:
            raise CrossAssetProviderNotConfigured(
                f"no Twelve Data ticker is frozen for instrument '{canonical}'"
            )
        if not self._settings.has_twelve_data_credential():
            raise CrossAssetProviderNotConfigured(
                "Twelve Data credential is not configured"
            )

        payload = self._request_series(
            ticker=mapping.provider_ticker,
            timeframe=canonical_timeframe,
            limit=limit,
        )
        candles = self._parse(
            payload, canonical, canonical_timeframe, mapping.provider_ticker
        )
        ensure_ascending_unique(candles)
        return candles

    # -- candidate capability probe ----------------------------------------

    def probe_candidate(
        self, *, instrument: str, timeframe: str, limit: int = 5
    ) -> Sequence[CrossAssetCandle]:
        """Fetch through a **candidate** ticker, for capability probing only.

        The candidate comes from the closed ``TWELVE_DATA_CANDIDATES``
        registry -- there is no arbitrary ticker input here either. A
        successful probe records a capability; it does **not** promote the
        candidate into the accepted ``PROVIDER_MAPPINGS``, which only a
        separate explicit acceptance may do.

        The same transport and the same parser as ``fetch_candles`` are
        used, so a probe cannot accidentally accept data the production
        path would reject.
        """
        canonical = validate_instrument(instrument)
        canonical_timeframe = validate_cross_asset_timeframe(timeframe)

        if canonical_timeframe == "D1":
            raise ProviderTimeframeUnsupported(
                "D1 is date-keyed; use probe_candidate_daily"
            )
        if canonical_timeframe in PROVIDER_UNSUPPORTED_TIMEFRAMES:
            raise ProviderTimeframeUnsupported(
                f"Twelve Data fetch for timeframe '{canonical_timeframe}' is not "
                f"a verified capability: "
                f"{PROVIDER_UNSUPPORTED_TIMEFRAMES[canonical_timeframe]}"
            )
        candidate = TWELVE_DATA_CANDIDATES.get(canonical)
        if candidate is None:
            raise CrossAssetProviderNotConfigured(
                f"no Twelve Data candidate is registered for '{canonical}'"
            )
        if not self._settings.has_twelve_data_credential():
            raise CrossAssetProviderNotConfigured(
                "Twelve Data credential is not configured"
            )

        payload = self._request_series(
            ticker=candidate, timeframe=canonical_timeframe, limit=limit
        )
        candles = self._parse(payload, canonical, canonical_timeframe, candidate)
        ensure_ascending_unique(candles)
        return candles

    def fetch_daily(
        self, *, instrument: str, limit: int = 100
    ) -> Sequence[DailyOhlcBar]:
        canonical = validate_instrument(instrument)
        mapping = provider_mapping_for(canonical)
        if mapping.provider is not self.provider_id or mapping.provider_ticker is None:
            raise CrossAssetProviderNotConfigured(
                f"no Twelve Data ticker is frozen for instrument '{canonical}'"
            )
        return self._fetch_daily(
            instrument=canonical, ticker=mapping.provider_ticker, limit=limit
        )

    def probe_candidate_daily(
        self, *, instrument: str, limit: int = 5
    ) -> Sequence[DailyOhlcBar]:
        canonical = validate_instrument(instrument)
        candidate = TWELVE_DATA_CANDIDATES.get(canonical)
        if candidate is None:
            raise CrossAssetProviderNotConfigured(
                f"no Twelve Data candidate is registered for '{canonical}'"
            )
        return self._fetch_daily(instrument=canonical, ticker=candidate, limit=limit)

    def _fetch_daily(
        self, *, instrument: str, ticker: str, limit: int
    ) -> Sequence[DailyOhlcBar]:
        if not self._settings.has_twelve_data_credential():
            raise CrossAssetProviderNotConfigured(
                "Twelve Data credential is not configured"
            )
        payload = self._request_series(ticker=ticker, timeframe="D1", limit=limit)
        return self._parse_daily(payload, instrument, ticker)

    # -- transport ----------------------------------------------------------

    def _request_series(self, *, ticker: str, timeframe: str, limit: int) -> object:
        """One request. Shared by the production fetch and the probe."""
        page_size = max(1, min(int(limit), self.MAX_PAGE_SIZE))
        params = {
            "symbol": ticker,
            "interval": TIMEFRAME_TO_TWELVE_DATA[timeframe],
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

        if response.status_code in (401, 403):
            raise CrossAssetEntitlementUnavailable(
                "Twelve Data does not serve this symbol on the current plan"
            )
        if response.status_code == 429:
            raise CrossAssetRateLimited("Twelve Data free-tier request limit reached")
        if response.status_code != 200:
            raise CrossAssetDataUnavailable(
                f"Twelve Data returned HTTP {response.status_code}"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise CrossAssetDataInvalid("Twelve Data returned a non-JSON body") from exc

    # -- parsing ------------------------------------------------------------

    def _parse(
        self, payload: object, instrument: str, timeframe: str, ticker: str
    ) -> tuple[CrossAssetCandle, ...]:
        if not isinstance(payload, dict):
            raise CrossAssetDataInvalid("Twelve Data returned an unexpected body")

        # The vendor signals errors in-band with a 200 status, including
        # plan/entitlement refusals and its free-tier request budget.
        if payload.get("status") == "error":
            code = payload.get("code")
            if code in (401, 403):
                raise CrossAssetEntitlementUnavailable(
                    "Twelve Data does not serve this symbol on the current plan"
                )
            if code == 429:
                raise CrossAssetRateLimited(
                    "Twelve Data free-tier request limit reached"
                )
            raise CrossAssetDataUnavailable("Twelve Data reported an error status")

        values = payload.get("values")
        if not isinstance(values, list):
            raise CrossAssetDataInvalid("Twelve Data body has no 'values' list")

        _validate_metadata(payload, ticker=ticker, timeframe=timeframe)

        spec = CANONICAL_INSTRUMENTS[instrument]
        interval = timedelta(seconds=interval_seconds(timeframe))
        reference_time = self._clock()
        parsed: list[CrossAssetCandle] = []
        for row in values:
            if not isinstance(row, dict):
                raise CrossAssetDataInvalid("Twelve Data row is not an object")

            open_time = _parse_utc(row.get("datetime"))
            # The vendor includes the running bar. A bar counts as closed
            # only once its whole interval is in the past; anything else is
            # dropped rather than relabelled complete. `<=` makes the exact
            # boundary closed: at open_time + interval the bar is over.
            if open_time + interval > reference_time:
                continue

            try:
                candle = CrossAssetCandle(
                    provider=self.provider_id,
                    instrument=instrument,
                    asset_class=spec.asset_class,
                    timeframe=timeframe,
                    open_time=open_time,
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

    def _parse_daily(
        self, payload: object, instrument: str, ticker: str
    ) -> tuple[DailyOhlcBar, ...]:
        if not isinstance(payload, dict):
            raise CrossAssetDataInvalid("Twelve Data returned an unexpected body")
        if payload.get("status") == "error":
            code = payload.get("code")
            if code in (401, 403):
                raise CrossAssetEntitlementUnavailable(
                    "Twelve Data does not serve this symbol on the current plan"
                )
            if code == 429:
                raise CrossAssetRateLimited(
                    "Twelve Data free-tier request limit reached"
                )
            raise CrossAssetDataUnavailable("Twelve Data reported an error status")
        values = payload.get("values")
        if not isinstance(values, list):
            raise CrossAssetDataInvalid("Twelve Data body has no 'values' list")
        _validate_metadata(payload, ticker=ticker, timeframe="D1")

        today = self._clock().date()
        parsed: list[DailyOhlcBar] = []
        for row in values:
            if not isinstance(row, dict):
                raise CrossAssetDataInvalid("Twelve Data row is not an object")
            raw_date = row.get("datetime")
            if not isinstance(raw_date, str) or "T" in raw_date or " " in raw_date:
                raise CrossAssetDataInvalid("Twelve Data D1 row is not date-keyed")
            try:
                session_date = date.fromisoformat(raw_date)
            except ValueError as exc:
                raise CrossAssetDataInvalid("Twelve Data D1 date is not ISO-8601") from exc
            if session_date >= today:
                continue
            try:
                parsed.append(
                    DailyOhlcBar(
                        provider=self.provider_id.value,
                        instrument=instrument,
                        session_date=session_date,
                        open=_parse_decimal(row.get("open")),
                        high=_parse_decimal(row.get("high")),
                        low=_parse_decimal(row.get("low")),
                        close=_parse_decimal(row.get("close")),
                        volume=None,
                    )
                )
            except (TypeError, ValueError) as exc:
                raise CrossAssetDataInvalid(
                    f"Twelve Data D1 row failed validation: {type(exc).__name__}"
                ) from exc
        dates = [bar.session_date for bar in parsed]
        if dates != sorted(dates) or len(dates) != len(set(dates)):
            raise CrossAssetDataInvalid(
                "Twelve Data D1 rows must be ascending and unique"
            )
        return tuple(parsed)


def _validate_metadata(payload: dict, *, ticker: str, timeframe: str) -> None:
    meta = payload.get("meta")
    if not isinstance(meta, dict):
        return
    returned_symbol = meta.get("symbol")
    if returned_symbol is not None and returned_symbol != ticker:
        raise CrossAssetDataInvalid("Twelve Data returned a different symbol")
    returned_interval = meta.get("interval")
    expected_interval = TIMEFRAME_TO_TWELVE_DATA[timeframe]
    if returned_interval is not None and returned_interval != expected_interval:
        raise CrossAssetDataInvalid("Twelve Data returned a different interval")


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
