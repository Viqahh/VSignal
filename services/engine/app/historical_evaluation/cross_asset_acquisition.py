"""Deterministic, restartable A10B3C cross-asset acquisition."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from app.cross_asset import twelve_data
from app.cross_asset.capability import FMP_INDEX_CANDIDATES, TWELVE_DATA_CANDIDATES
from app.cross_asset.errors import CrossAssetDataInvalid
from app.cross_asset.fmp import _decimal as fmp_decimal
from app.cross_asset.fmp import _iso_date as fmp_date
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.cross_asset.quotes import DailyOhlcBar
from app.cross_asset.settings import CrossAssetSettings
from app.cross_asset.twelve_data import (
    TIMEFRAME_TO_TWELVE_DATA,
    TwelveDataCrossAssetProvider,
)

from .cross_asset_dataset import (
    CROSS_ASSET_SERIES_KEYS,
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    CrossAssetSeriesState,
    _is_intraday_grid_key,
    append_cross_asset_page,
    complete_cross_asset_series,
    init_cross_asset_snapshot,
    prepare_cross_asset_resume,
    read_cross_asset_state,
    series_paths,
    twelve_data_exchange_timezone,
    write_cross_asset_state,
)
from .dataset import FROZEN_WINDOW_END, FROZEN_WINDOW_START
from .errors import HistoricalAcquisitionError

__all__ = [
    "MAX_TWELVE_DATA_POINTS",
    "AcquisitionWindow",
    "CrossAssetHistoricalTransport",
    "acquire_cross_asset_component",
    "acquire_cross_asset_series",
    "iter_acquisition_windows",
]

MAX_TWELVE_DATA_POINTS = 5000
MAX_TRANSIENT_ATTEMPTS = 4
RATE_LIMIT_RETRY_DELAYS = (60.0, 120.0, 240.0)
TRANSPORT_RETRY_DELAYS = (5.0, 10.0, 20.0)
MAX_RATE_LIMIT_COOLDOWN = 300.0
_COMPLETE_CURSOR = "COMPLETE"


@dataclass(frozen=True)
class _RejectedOhlcRow:
    key: date | datetime
    reason: str


class _TransientProviderError(HistoricalAcquisitionError):
    def __init__(self, kind: str, *, retry_after: float | None = None) -> None:
        super().__init__(f"transient provider failure: {kind}")
        self.kind = kind
        self.retry_after = retry_after


@dataclass(frozen=True)
class AcquisitionWindow:
    start: date | datetime
    end: date | datetime


def _canonical(value: date | datetime) -> str:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return value.isoformat()


def _parse_cursor(raw: str, timeframe: str) -> date | datetime:
    if timeframe == "D1":
        return date.fromisoformat(raw)
    return datetime.strptime(raw, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)


def iter_acquisition_windows(
    key: CrossAssetSeriesKey, *, start: date | datetime | None = None
) -> Iterator[AcquisitionWindow]:
    """Yield bounded inclusive provider windows in deterministic order."""
    if key.timeframe == "D1":
        current = start or FROZEN_WINDOW_START.date()
        if isinstance(current, datetime):
            raise TypeError("D1 acquisition cursor must be a date")
        last = FROZEN_WINDOW_END.date() - timedelta(days=1)
        if key.provider is CrossAssetProviderId.FMP:
            while current <= last:
                end = min(date(current.year, 12, 31), last)
                yield AcquisitionWindow(current, end)
                current = end + timedelta(days=1)
            return
        if current <= last:
            yield AcquisitionWindow(current, last)
        return

    current_dt = start or FROZEN_WINDOW_START
    if not isinstance(current_dt, datetime):
        raise TypeError("intraday acquisition cursor must be a datetime")
    # Request bounds need not be candle keys. Stopping at window_end minus
    # the interval would omit a final exchange-local candle when DST shifts
    # its displayed UTC phase.
    last_dt = FROZEN_WINDOW_END - timedelta(seconds=1)
    while current_dt <= last_dt:
        # Provider boundaries are inclusive. 4,999 intervals therefore cap
        # the response at exactly 5,000 possible observations. The next
        # window repeats the boundary, which is deduplicated only if exact.
        end = min(current_dt + (MAX_TWELVE_DATA_POINTS - 1) * key.interval, last_dt)
        yield AcquisitionWindow(current_dt, end)
        if end == last_dt:
            return
        current_dt = end


class CrossAssetHistoricalTransport:
    """Accepted A10B3B mappings/parsers with explicit historical ranges."""

    def __init__(
        self,
        settings: CrossAssetSettings,
        *,
        twelve_client: httpx.Client | None = None,
        fmp_client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.settings = settings
        self._twelve = twelve_client or httpx.Client(
            base_url=settings.twelve_data_base_url, timeout=timeout
        )
        self._fmp = fmp_client or httpx.Client(base_url=settings.fmp_base_url, timeout=timeout)
        self._owns_twelve = twelve_client is None
        self._owns_fmp = fmp_client is None

    def close(self) -> None:
        if self._owns_twelve:
            self._twelve.close()
        if self._owns_fmp:
            self._fmp.close()

    def __enter__(self) -> CrossAssetHistoricalTransport:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def fetch(
        self, key: CrossAssetSeriesKey, window: AcquisitionWindow
    ) -> Sequence[CrossAssetCandle | DailyOhlcBar]:
        if key.provider is CrossAssetProviderId.TWELVE_DATA:
            return self._fetch_twelve(key, window)
        if key.provider is CrossAssetProviderId.FMP:
            return self._fetch_fmp(key, window)
        raise HistoricalAcquisitionError("A10B3C never calls Massive or another provider")

    def _fetch_twelve(
        self, key: CrossAssetSeriesKey, window: AcquisitionWindow
    ) -> Sequence[CrossAssetCandle | DailyOhlcBar]:
        ticker = TWELVE_DATA_CANDIDATES[key.instrument]
        params = {
            "symbol": ticker,
            "interval": TIMEFRAME_TO_TWELVE_DATA[key.timeframe],
            "start_date": _provider_bound(window.start),
            "end_date": _provider_bound(window.end),
            "timezone": "UTC",
            "order": "ASC",
            "apikey": self.settings.twelve_data_api_key.get_secret_value(),  # type: ignore[union-attr]
        }
        payload = self._json(self._twelve, "/time_series", params=params, provider="Twelve Data")
        if isinstance(payload, dict) and payload.get("status") == "error":
            code = payload.get("code")
            if str(code) == "429":
                raise _TransientProviderError("RATE_LIMIT")
            if code in (401, 403):
                raise HistoricalAcquisitionError(
                    f"Twelve Data access boundary ({code}); provider acquisition stopped"
                )
            raise HistoricalAcquisitionError("Twelve Data reported a provider error")
        _validate_twelve_exchange_timezone(payload, key)
        parser = TwelveDataCrossAssetProvider(
            self.settings,
            client=self._twelve,
            clock=lambda: FROZEN_WINDOW_END + timedelta(days=1),
        )
        try:
            rows = (
                parser._parse_daily(payload, key.instrument, ticker)
                if key.timeframe == "D1"
                else parser._parse(payload, key.instrument, key.timeframe, ticker)
            )
        except CrossAssetDataInvalid as exc:
            try:
                rows, rejected = _parse_twelve_after_ohlc_quarantine(
                    parser, payload, key, ticker, window
                )
            except CrossAssetDataInvalid:
                raise HistoricalAcquisitionError(
                    "Twelve Data historical response failed canonical OHLC validation"
                ) from exc
            for item in rejected:
                print(
                    "historical OHLC row quarantined: "
                    f"instrument={key.instrument} timeframe={key.timeframe} "
                    f"key={_canonical(item.key)} reason={item.reason}",
                    flush=True,
                )
        return _bounded_rows(rows, window)

    def _fetch_fmp(
        self, key: CrossAssetSeriesKey, window: AcquisitionWindow
    ) -> Sequence[DailyOhlcBar]:
        if not isinstance(window.start, date) or isinstance(window.start, datetime):
            raise TypeError("FMP D1 windows require dates")
        ticker = FMP_INDEX_CANDIDATES[key.instrument]
        payload = self._json(
            self._fmp,
            "/stable/historical-price-eod/full",
            params={
                "symbol": ticker,
                "from": window.start.isoformat(),
                "to": window.end.isoformat(),
                "apikey": self.settings.fmp_api_key.get_secret_value(),  # type: ignore[union-attr]
            },
            provider="FMP",
        )
        if isinstance(payload, dict):
            if payload.get("Error Message"):
                raise HistoricalAcquisitionError(
                    "FMP access boundary; provider acquisition stopped"
                )
            returned = str(payload.get("symbol", "")).strip()
            if returned and returned.upper() != ticker.upper():
                raise HistoricalAcquisitionError("FMP returned a different cash-index identity")
            raw_rows = payload.get("historical")
        else:
            raw_rows = payload
        if not isinstance(raw_rows, list):
            raise HistoricalAcquisitionError("FMP historical response is malformed")
        bars: list[DailyOhlcBar] = []
        try:
            for raw in raw_rows:
                if not isinstance(raw, dict):
                    raise ValueError
                returned = str(raw.get("symbol", "")).strip()
                if returned and returned.upper() != ticker.upper():
                    raise HistoricalAcquisitionError(
                        "FMP returned a different cash-index identity"
                    )
                bars.append(
                    DailyOhlcBar(
                        provider=key.provider.value,
                        instrument=key.instrument,
                        session_date=fmp_date(raw.get("date")),
                        open=fmp_decimal(raw.get("open"), "open"),
                        high=fmp_decimal(raw.get("high"), "high"),
                        low=fmp_decimal(raw.get("low"), "low"),
                        close=fmp_decimal(raw.get("close"), "close"),
                        volume=None,
                    )
                )
        except HistoricalAcquisitionError:
            raise
        except (TypeError, ValueError) as exc:
            raise HistoricalAcquisitionError(
                "FMP historical response failed canonical OHLC validation"
            ) from exc
        bars.sort(key=lambda item: item.session_date)
        if len({bar.session_date for bar in bars}) != len(bars):
            raise HistoricalAcquisitionError("FMP returned duplicate session dates")
        return _bounded_rows(bars, window)  # type: ignore[return-value]

    @staticmethod
    def _json(
        client: httpx.Client,
        path: str,
        *,
        params: dict[str, object],
        provider: str,
    ) -> object:
        try:
            response = client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise _TransientProviderError("TRANSPORT") from exc
        if response.status_code == 429:
            raise _TransientProviderError(
                "RATE_LIMIT", retry_after=_retry_after_seconds(response)
            )
        if response.status_code in (401, 402, 403):
            raise HistoricalAcquisitionError(
                f"{provider} access boundary (HTTP {response.status_code}); provider stopped"
            )
        if response.status_code != 200:
            raise HistoricalAcquisitionError(f"{provider} returned HTTP {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise HistoricalAcquisitionError(f"{provider} returned non-JSON data") from exc


def _retry_after_seconds(response: httpx.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        seconds = float(raw)
    except ValueError:
        try:
            target = parsedate_to_datetime(raw)
            if target.tzinfo is None:
                return None
            seconds = (target - datetime.now(UTC)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return None
    return max(0.0, seconds)


def _provider_bound(value: date | datetime) -> str:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return value.isoformat()


def _parse_twelve_after_ohlc_quarantine(
    parser: TwelveDataCrossAssetProvider,
    payload: object,
    key: CrossAssetSeriesKey,
    ticker: str,
    window: AcquisitionWindow,
) -> tuple[
    tuple[CrossAssetCandle, ...] | tuple[DailyOhlcBar, ...],
    tuple[_RejectedOhlcRow, ...],
]:
    """Remove only unambiguous relation-invalid rows, then reuse the parser."""
    if not isinstance(payload, dict) or not isinstance(payload.get("values"), list):
        raise CrossAssetDataInvalid("historical quarantine requires a values list")
    twelve_data._validate_metadata(payload, ticker=ticker, timeframe=key.timeframe)

    retained: list[object] = []
    rejected: list[_RejectedOhlcRow] = []
    observed_keys: list[date | datetime] = []
    for raw in payload["values"]:
        if not isinstance(raw, dict):
            raise CrossAssetDataInvalid("historical quarantine requires object rows")
        raw_key = raw.get("datetime")
        if key.timeframe == "D1":
            if not isinstance(raw_key, str) or raw_key != raw_key.strip():
                raise CrossAssetDataInvalid("historical quarantine requires a canonical date")
            try:
                observation: date | datetime = date.fromisoformat(raw_key)
            except ValueError as exc:
                raise CrossAssetDataInvalid(
                    "historical quarantine requires a canonical date"
                ) from exc
            if raw_key != observation.isoformat():
                raise CrossAssetDataInvalid("historical quarantine requires a canonical date")
        else:
            observation = twelve_data._parse_utc(raw_key)
            if not isinstance(raw_key, str) or raw_key != observation.strftime(
                "%Y-%m-%d %H:%M:%S"
            ):
                raise CrossAssetDataInvalid(
                    "historical quarantine requires a canonical UTC timestamp"
                )
        if observation < window.start or observation > window.end:
            raise CrossAssetDataInvalid("historical quarantine row is outside its request")
        observed_keys.append(observation)

        prices = tuple(
            twelve_data._parse_decimal(raw.get(field))
            for field in ("open", "high", "low", "close")
        )
        if not all(value.is_finite() for value in prices):
            raise CrossAssetDataInvalid("historical quarantine requires finite OHLC")
        open_price, high, low, close = prices
        reasons = []
        if high < low:
            reasons.append("HIGH_BELOW_LOW")
        else:
            if not low <= open_price <= high:
                reasons.append("OPEN_OUTSIDE_RANGE")
            if not low <= close <= high:
                reasons.append("CLOSE_OUTSIDE_RANGE")
        if reasons:
            rejected.append(_RejectedOhlcRow(observation, "+".join(reasons)))
        else:
            retained.append(raw)

    if observed_keys != sorted(observed_keys) or len(observed_keys) != len(
        set(observed_keys)
    ):
        raise CrossAssetDataInvalid(
            "historical quarantine requires ascending unique timestamps"
        )
    if not rejected:
        raise CrossAssetDataInvalid("historical quarantine found no relation-invalid row")

    sanitized = {**payload, "values": retained}
    rows = (
        parser._parse_daily(sanitized, key.instrument, ticker)
        if key.timeframe == "D1"
        else parser._parse(sanitized, key.instrument, key.timeframe, ticker)
    )
    return rows, tuple(rejected)


def _validate_twelve_exchange_timezone(payload: object, key: CrossAssetSeriesKey) -> None:
    if not isinstance(payload, dict) or not isinstance(payload.get("meta"), dict):
        return
    returned = payload["meta"].get("exchange_timezone")
    if returned is not None and returned != twelve_data_exchange_timezone(key):
        raise HistoricalAcquisitionError(
            "Twelve Data returned a different exchange timezone"
        )


def _bounded_rows(
    rows: Sequence[CrossAssetCandle | DailyOhlcBar], window: AcquisitionWindow
) -> tuple[CrossAssetCandle | DailyOhlcBar, ...]:
    keys = tuple(
        item.session_date if isinstance(item, DailyOhlcBar) else item.open_time
        for item in rows
    )
    if keys != tuple(sorted(keys)) or len(keys) != len(set(keys)):
        raise HistoricalAcquisitionError("provider observations are not ascending and unique")
    if any(key < window.start or key > window.end for key in keys):
        raise HistoricalAcquisitionError("provider returned an observation outside its request")
    return tuple(rows)


def _dataset_bars(
    key: CrossAssetSeriesKey,
    rows: Sequence[CrossAssetCandle | DailyOhlcBar],
    window: AcquisitionWindow,
) -> list[CrossAssetDatasetBar]:
    bars: list[CrossAssetDatasetBar] = []
    for index, row in enumerate(rows):
        row_key = row.session_date if isinstance(row, DailyOhlcBar) else row.open_time
        if isinstance(row_key, datetime) and not _is_intraday_grid_key(key, row_key):
            exchange_timezone = twelve_data_exchange_timezone(key)
            fields = [
                f"instrument={key.instrument}",
                f"timeframe={key.timeframe}",
                f"offending_utc={_canonical(row_key)}",
                f"exchange_timezone={exchange_timezone}",
                f"offending_local={row_key.astimezone(ZoneInfo(exchange_timezone)).isoformat()}",
                f"request_start={_canonical(window.start)}",
                f"request_end={_canonical(window.end)}",
            ]
            if index:
                previous = rows[index - 1]
                previous_key = (
                    previous.session_date
                    if isinstance(previous, DailyOhlcBar)
                    else previous.open_time
                )
                fields.append(f"previous_utc={_canonical(previous_key)}")
            if index + 1 < len(rows):
                following = rows[index + 1]
                following_key = (
                    following.session_date
                    if isinstance(following, DailyOhlcBar)
                    else following.open_time
                )
                fields.append(f"next_utc={_canonical(following_key)}")
            raise HistoricalAcquisitionError(
                "provider-grid validation failed: " + " ".join(fields)
            )
        bars.append(
            CrossAssetDatasetBar(
                provider=key.provider,
                instrument=key.instrument,
                asset_class=key.asset_class,
                timeframe=key.timeframe,
                key=row_key,
                open=row.open,
                high=row.high,
                low=row.low,
                close=row.close,
                volume=None,
            )
        )
    return bars


def acquire_cross_asset_series(
    transport: CrossAssetHistoricalTransport,
    root: Path,
    key: CrossAssetSeriesKey,
    *,
    before_request: Callable[[CrossAssetProviderId], None] = lambda _provider: None,
    sleeper: Callable[[float], None] = time.sleep,
) -> None:
    paths = series_paths(root, key)
    state = read_cross_asset_state(paths, key)
    if state is None:
        initial: date | datetime = (
            FROZEN_WINDOW_START.date() if key.timeframe == "D1" else FROZEN_WINDOW_START
        )
        state = CrossAssetSeriesState(
            instrument=key.instrument,
            timeframe=key.timeframe,
            status="IN_PROGRESS",
            next_window_start=_canonical(initial),
            committed_byte_offset=0,
            committed_candle_count=0,
            request_count=0,
            last_record=None,
        )
        write_cross_asset_state(paths, state)
    if state.status == "COMPLETE":
        prepare_cross_asset_resume(paths, state)
        return
    if state.next_window_start == _COMPLETE_CURSOR:
        if paths.final.exists() and paths.final.stat().st_size == state.committed_byte_offset:
            write_cross_asset_state(
                paths, CrossAssetSeriesState(**{**state.__dict__, "status": "COMPLETE"})
            )
            return
        complete_cross_asset_series(paths, state)
        return
    prepare_cross_asset_resume(paths, state)
    cursor = _parse_cursor(state.next_window_start, key.timeframe)
    for window in iter_acquisition_windows(key, start=cursor):
        rows = _fetch_with_transient_retries(
            transport,
            key,
            window,
            before_request=before_request,
            sleeper=sleeper,
        )
        final_key: date | datetime = (
            FROZEN_WINDOW_END.date() - timedelta(days=1)
            if key.timeframe == "D1"
            else FROZEN_WINDOW_END - key.interval
        )
        if window.end == final_key:
            next_cursor = _COMPLETE_CURSOR
        elif key.provider is CrossAssetProviderId.FMP:
            assert isinstance(window.end, date) and not isinstance(window.end, datetime)
            next_cursor = _canonical(window.end + timedelta(days=1))
        else:
            next_cursor = _canonical(window.end)
        state = append_cross_asset_page(
            paths,
            _dataset_bars(key, rows, window),
            state,
            next_window_start=next_cursor,
        )
    complete_cross_asset_series(paths, state)


def _fetch_with_transient_retries(
    transport: CrossAssetHistoricalTransport,
    key: CrossAssetSeriesKey,
    window: AcquisitionWindow,
    *,
    before_request: Callable[[CrossAssetProviderId], None],
    sleeper: Callable[[float], None],
) -> Sequence[CrossAssetCandle | DailyOhlcBar]:
    for attempt in range(1, MAX_TRANSIENT_ATTEMPTS + 1):
        before_request(key.provider)
        try:
            return transport.fetch(key, window)
        except _TransientProviderError as exc:
            if attempt == MAX_TRANSIENT_ATTEMPTS:
                break
            if exc.kind == "RATE_LIMIT":
                delay = (
                    exc.retry_after
                    if exc.retry_after is not None
                    else RATE_LIMIT_RETRY_DELAYS[attempt - 1]
                )
                if delay > MAX_RATE_LIMIT_COOLDOWN:
                    raise HistoricalAcquisitionError(
                        "provider rate-limit cooldown exceeds the active-task bound"
                    ) from exc
            else:
                delay = TRANSPORT_RETRY_DELAYS[attempt - 1]
            print(
                "historical transient retry: "
                f"provider={key.provider.value} instrument={key.instrument} "
                f"timeframe={key.timeframe} kind={exc.kind} "
                f"attempt={attempt + 1}/{MAX_TRANSIENT_ATTEMPTS} "
                f"cooldown_seconds={delay:g}",
                flush=True,
            )
            sleeper(delay)
    raise HistoricalAcquisitionError(
        f"{key.instrument}/{key.timeframe}: transient provider failure persisted after "
        f"{MAX_TRANSIENT_ATTEMPTS} attempts for "
        f"[{_canonical(window.start)}, {_canonical(window.end)}]"
    )


def acquire_cross_asset_component(
    transport: CrossAssetHistoricalTransport,
    root: Path,
    *,
    before_request: Callable[[CrossAssetProviderId], None] = lambda _provider: None,
) -> None:
    init_cross_asset_snapshot(root)
    for key in CROSS_ASSET_SERIES_KEYS:
        acquire_cross_asset_series(
            transport, root, key, before_request=before_request
        )
