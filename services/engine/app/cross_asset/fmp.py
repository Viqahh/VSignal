"""Minimal Financial Modeling Prep cash-index EOD adapter (D159, free).

One capability: end-of-day OHLC for a **cash index**, via the current
dedicated stable endpoint ``/stable/historical-price-eod/full``. Nothing
intraday is claimed, and a bar is produced only when the provider
genuinely supplies all four price fields -- a row with a close alone is
rejected rather than widened into a flat bar.

The output is ``DailyOhlcBar``, keyed by a **session date** (D160). The
prices are real OHLC; the timestamp is not. A cash index's session open
and close instants depend on its exchange calendar, which VSignal has not
frozen, so forcing the date into ``CrossAssetCandle.open_time`` would
invent an instant -- the mistake D157 closed for Twelve Data's D1.

**Never an ETF or a future.** ``SPY`` is not ``SPX``, ``QQQ`` is not
``NDX``, ``DIA`` is not ``DJI``, and an index future is not the cash
index. The candidate symbols are a closed registry
(``FMP_INDEX_CANDIDATES``), the adapter accepts no ticker of its own, and
the returned symbol is checked against the one requested so a vendor-side
redirect to a different instrument cannot pass unnoticed.

Cash indices carry no consolidated exchange volume, so any ``volume``
field the provider sends is **discarded**, never attached.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal, InvalidOperation

import httpx

from .capability import FMP_INDEX_CANDIDATES
from .domain import CANONICAL_INSTRUMENTS, AssetClass, validate_instrument
from .errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetEntitlementUnavailable,
    CrossAssetProviderNotConfigured,
    CrossAssetRateLimited,
)
from .providers import CrossAssetProviderId
from .quotes import DailyOhlcBar
from .settings import CrossAssetSettings, cross_asset_settings

_EOD_FULL_PATH = "/stable/historical-price-eod/full"


class FmpIndexProvider:
    """Read-only cash-index EOD adapter."""

    provider_id = CrossAssetProviderId.FMP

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
            base_url=self._settings.fmp_base_url, timeout=timeout
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> FmpIndexProvider:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def fetch_index_daily(
        self, *, instrument: str, limit: int = 5
    ) -> Sequence[DailyOhlcBar]:
        canonical = validate_instrument(instrument)
        spec = CANONICAL_INSTRUMENTS[canonical]
        if spec.asset_class is not AssetClass.INDEX:
            raise CrossAssetProviderNotConfigured(
                f"'{canonical}' is not an FMP cash-index capability"
            )
        candidate = FMP_INDEX_CANDIDATES.get(canonical)
        if candidate is None:
            raise CrossAssetProviderNotConfigured(
                f"no FMP candidate symbol is registered for '{canonical}'"
            )
        if not self._settings.has_fmp_credential():
            raise CrossAssetProviderNotConfigured("FMP credential is not configured")

        try:
            response = self._client.get(
                _EOD_FULL_PATH,
                params={
                    "symbol": candidate,
                    # Documented vendor auth scheme. Never logged or echoed.
                    "apikey": self._settings.fmp_api_key.get_secret_value(),  # type: ignore[union-attr]
                },
            )
        except httpx.TimeoutException as exc:
            raise CrossAssetDataUnavailable("FMP request timed out") from exc
        except httpx.HTTPError as exc:
            raise CrossAssetDataUnavailable(
                f"FMP request failed: {type(exc).__name__}"
            ) from exc

        if response.status_code in (401, 402, 403):
            raise CrossAssetEntitlementUnavailable(
                "FMP does not serve this symbol on the current plan"
            )
        if response.status_code == 429:
            raise CrossAssetRateLimited("FMP free-tier request limit reached")
        if response.status_code != 200:
            raise CrossAssetDataUnavailable(f"FMP returned HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise CrossAssetDataInvalid("FMP returned a non-JSON body") from exc

        # The stable endpoint returns a bare list of rows; older shapes
        # wrapped them in an object. Both are accepted, neither is guessed.
        if isinstance(payload, dict):
            message = payload.get("Error Message")
            if isinstance(message, str) and message.strip():
                raise CrossAssetEntitlementUnavailable("FMP refused the request")
            returned = str(payload.get("symbol", "")).strip()
            if returned and returned.upper() != candidate.upper():
                raise CrossAssetDataInvalid(
                    "FMP returned a different symbol than the one requested"
                )
            rows = payload.get("historical")
        elif isinstance(payload, list):
            rows = payload
        else:
            raise CrossAssetDataInvalid("FMP returned an unexpected body")

        if not isinstance(rows, list):
            raise CrossAssetDataInvalid("FMP body has no EOD row list")

        bars: list[DailyOhlcBar] = []
        for row in rows[: max(1, int(limit))]:
            if not isinstance(row, dict):
                raise CrossAssetDataInvalid("FMP row is not an object")
            # Per-row identity check: a redirect to a tracking ETF must
            # never pass as the cash index.
            row_symbol = str(row.get("symbol", "")).strip()
            if row_symbol and row_symbol.upper() != candidate.upper():
                raise CrossAssetDataInvalid(
                    "FMP returned a different symbol than the one requested"
                )
            try:
                bars.append(
                    DailyOhlcBar(
                        provider=self.provider_id.value,
                        instrument=canonical,
                        session_date=_iso_date(row.get("date")),
                        open=_decimal(row.get("open"), "open"),
                        high=_decimal(row.get("high"), "high"),
                        low=_decimal(row.get("low"), "low"),
                        close=_decimal(row.get("close"), "close"),
                        # A cash index is a computed level, so any volume
                        # the vendor sends belongs to something else. It is
                        # dropped, not attached.
                        volume=None,
                    )
                )
            except (TypeError, ValueError) as exc:
                raise CrossAssetDataInvalid(
                    f"FMP row failed validation: {type(exc).__name__}"
                ) from exc
        # Newest-first from the vendor; return ascending by session date.
        return tuple(sorted(bars, key=lambda bar: bar.session_date))


def _decimal(raw: object, field: str) -> Decimal:
    """All four OHLC fields are required: a close-only row is rejected
    rather than turned into a flat bar."""
    if isinstance(raw, (int, float)):
        # The vendor sends JSON numbers here. `Decimal(str(...))` keeps the
        # printed value rather than the binary float expansion.
        raw = repr(raw)
    if not isinstance(raw, str) or not raw.strip():
        raise CrossAssetDataInvalid(f"FMP {field} is missing")
    try:
        return Decimal(raw.strip())
    except InvalidOperation as exc:
        raise CrossAssetDataInvalid(f"FMP {field} is not a decimal") from exc


def _iso_date(raw: object) -> date:
    if not isinstance(raw, str) or not raw.strip():
        raise CrossAssetDataInvalid("FMP row has no date")
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError as exc:
        raise CrossAssetDataInvalid("FMP date is not ISO-8601") from exc
