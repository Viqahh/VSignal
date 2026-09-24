"""Closed, read-only Massive candidate adapter for D163F.1 verification."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation

import httpx

from .capability import MASSIVE_CANDIDATES, DataKind, verified_capabilities_for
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
from .providers import CrossAssetCandle, CrossAssetProviderId, ensure_ascending_unique
from .quotes import DailyOhlcBar
from .settings import CrossAssetSettings, cross_asset_settings

TIMEFRAME_TO_MASSIVE: dict[str, tuple[int, str]] = {
    "M1": (1, "minute"),
    "M5": (5, "minute"),
    "M15": (15, "minute"),
    "M30": (30, "minute"),
    "H1": (1, "hour"),
    "H4": (4, "hour"),
    "D1": (1, "day"),
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


class MassiveCrossAssetProvider:
    """Probe only the three documented canonical candidates; no free ticker input."""

    provider_id = CrossAssetProviderId.MASSIVE

    def __init__(
        self,
        settings: CrossAssetSettings | None = None,
        *,
        client: httpx.Client | None = None,
        timeout: float = 15.0,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._settings = settings or cross_asset_settings
        self._clock = clock
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=self._settings.massive_base_url, timeout=timeout
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> MassiveCrossAssetProvider:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def probe_candidate(
        self, *, instrument: str, timeframe: str, limit: int = 120
    ) -> Sequence[CrossAssetCandle]:
        canonical = validate_instrument(instrument)
        canonical_timeframe = validate_cross_asset_timeframe(timeframe)
        if canonical_timeframe == "D1":
            raise ProviderTimeframeUnsupported(
                "D1 is date-keyed; use probe_candidate_daily"
            )
        ticker = self._candidate(canonical)
        payload = self._request(ticker=ticker, timeframe=canonical_timeframe)
        candles = self._parse_intraday(
            payload,
            instrument=canonical,
            timeframe=canonical_timeframe,
            ticker=ticker,
        )
        ensure_ascending_unique(candles)
        return candles[-max(1, int(limit)) :]

    def fetch_candles(
        self, *, instrument: str, timeframe: str, limit: int = 120
    ) -> Sequence[CrossAssetCandle]:
        canonical = validate_instrument(instrument)
        canonical_timeframe = validate_cross_asset_timeframe(timeframe)
        if canonical_timeframe == "D1":
            raise ProviderTimeframeUnsupported(
                "D1 is date-keyed; use fetch_daily"
            )
        self._require_evidence(
            canonical, canonical_timeframe, DataKind.INTRADAY_CANDLES
        )
        return self.probe_candidate(
            instrument=canonical, timeframe=canonical_timeframe, limit=limit
        )

    def probe_candidate_daily(
        self, *, instrument: str, limit: int = 120
    ) -> Sequence[DailyOhlcBar]:
        canonical = validate_instrument(instrument)
        ticker = self._candidate(canonical)
        payload = self._request(ticker=ticker, timeframe="D1")
        bars = self._parse_daily(payload, instrument=canonical, ticker=ticker)
        return bars[-max(1, int(limit)) :]

    def fetch_daily(
        self, *, instrument: str, limit: int = 120
    ) -> Sequence[DailyOhlcBar]:
        canonical = validate_instrument(instrument)
        self._require_evidence(canonical, "D1", DataKind.D1_CANDLES)
        return self.probe_candidate_daily(instrument=canonical, limit=limit)

    @staticmethod
    def _require_evidence(
        instrument: str, timeframe: str, data_kind: DataKind
    ) -> None:
        if not any(
            evidence.provider == "MASSIVE"
            and evidence.data_kind is data_kind
            and evidence.timeframe == timeframe
            for evidence in verified_capabilities_for(instrument)
        ):
            raise ProviderTimeframeUnsupported(
                f"Massive {timeframe} is not a verified capability for '{instrument}'"
            )

    def _candidate(self, instrument: str) -> str:
        ticker = MASSIVE_CANDIDATES.get(instrument)
        if ticker is None:
            raise CrossAssetProviderNotConfigured(
                f"no Massive candidate is registered for '{instrument}'"
            )
        if not self._settings.has_massive_credential():
            raise CrossAssetProviderNotConfigured(
                "Massive credential is not configured"
            )
        return ticker

    def _request(self, *, ticker: str, timeframe: str) -> object:
        multiplier, timespan = TIMEFRAME_TO_MASSIVE[timeframe]
        end = self._clock().date()
        start = end - timedelta(days=180)
        path = (
            f"/v2/aggs/ticker/{ticker}/range/{multiplier}/{timespan}/"
            f"{start.isoformat()}/{end.isoformat()}"
        )
        try:
            response = self._client.get(
                path,
                params={
                    "sort": "desc",
                    "limit": 50_000,
                },
                headers={
                    "Authorization": (
                        "Bearer "
                        + self._settings.massive_api_key.get_secret_value()  # type: ignore[union-attr]
                    )
                },
            )
        except httpx.TimeoutException as exc:
            raise CrossAssetDataUnavailable("Massive request timed out") from exc
        except httpx.HTTPError as exc:
            raise CrossAssetDataUnavailable(
                f"Massive request failed: {type(exc).__name__}"
            ) from exc

        if response.status_code in (401, 403):
            raise CrossAssetEntitlementUnavailable(
                "Massive does not serve this symbol on the current plan"
            )
        if response.status_code == 429:
            raise CrossAssetRateLimited("Massive free-tier request limit reached")
        if response.status_code != 200:
            raise CrossAssetDataUnavailable(
                f"Massive returned HTTP {response.status_code}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise CrossAssetDataInvalid("Massive returned a non-JSON body") from exc
        if not isinstance(payload, dict):
            raise CrossAssetDataInvalid("Massive returned an unexpected body")
        status = str(payload.get("status", "")).upper()
        if status in {"NOT_AUTHORIZED", "UNAUTHORIZED"}:
            raise CrossAssetEntitlementUnavailable(
                "Massive does not serve this symbol on the current plan"
            )
        if status == "ERROR":
            raise CrossAssetDataUnavailable("Massive refused the request")
        return payload

    def _rows(self, payload: object, ticker: str) -> list[dict[str, object]]:
        assert isinstance(payload, dict)
        returned = str(payload.get("ticker", "")).strip()
        if returned != ticker:
            raise CrossAssetDataInvalid(
                "Massive returned a different symbol than the one requested"
            )
        rows = payload.get("results")
        if not isinstance(rows, list):
            raise CrossAssetDataInvalid("Massive body has no aggregate row list")
        if not all(isinstance(row, dict) for row in rows):
            raise CrossAssetDataInvalid("Massive aggregate row is not an object")
        return rows

    def _parse_intraday(
        self, payload: object, *, instrument: str, timeframe: str, ticker: str
    ) -> tuple[CrossAssetCandle, ...]:
        closed_before = self._clock()
        candles: list[CrossAssetCandle] = []
        for row in self._rows(payload, ticker):
            opened = _timestamp(row.get("t"))
            if opened + timedelta(seconds=interval_seconds(timeframe)) > closed_before:
                continue
            candles.append(
                CrossAssetCandle(
                    provider=self.provider_id,
                    instrument=instrument,
                    asset_class=CANONICAL_INSTRUMENTS[instrument].asset_class,
                    timeframe=timeframe,
                    open_time=opened,
                    open=_positive_decimal(row.get("o"), "open"),
                    high=_positive_decimal(row.get("h"), "high"),
                    low=_positive_decimal(row.get("l"), "low"),
                    close=_positive_decimal(row.get("c"), "close"),
                    volume=None,
                    is_closed=True,
                )
            )
        return tuple(sorted(candles, key=lambda candle: candle.open_time))

    def _parse_daily(
        self, payload: object, *, instrument: str, ticker: str
    ) -> tuple[DailyOhlcBar, ...]:
        today = self._clock().date()
        bars = [
            DailyOhlcBar(
                provider=self.provider_id.value,
                instrument=instrument,
                session_date=_session_date(row.get("t")),
                open=_positive_decimal(row.get("o"), "open"),
                high=_positive_decimal(row.get("h"), "high"),
                low=_positive_decimal(row.get("l"), "low"),
                close=_positive_decimal(row.get("c"), "close"),
                volume=None,
            )
            for row in self._rows(payload, ticker)
            if _session_date(row.get("t")) < today
        ]
        ordered = tuple(sorted(bars, key=lambda bar: bar.session_date))
        if len({bar.session_date for bar in ordered}) != len(ordered):
            raise CrossAssetDataInvalid("Massive returned duplicate session dates")
        return ordered


def _positive_decimal(raw: object, field: str) -> Decimal:
    if isinstance(raw, (int, float)):
        raw = repr(raw)
    if not isinstance(raw, str) or not raw.strip():
        raise CrossAssetDataInvalid(f"Massive {field} is missing")
    try:
        value = Decimal(raw.strip())
    except InvalidOperation as exc:
        raise CrossAssetDataInvalid(f"Massive {field} is not a decimal") from exc
    if not value.is_finite() or value <= 0:
        raise CrossAssetDataInvalid(f"Massive {field} is not finite and positive")
    return value


def _timestamp(raw: object) -> datetime:
    if not isinstance(raw, int):
        raise CrossAssetDataInvalid("Massive aggregate has no millisecond timestamp")
    try:
        return datetime.fromtimestamp(raw / 1000, UTC)
    except (OverflowError, OSError, ValueError) as exc:
        raise CrossAssetDataInvalid("Massive timestamp is invalid") from exc


def _session_date(raw: object) -> date:
    return _timestamp(raw).date()
