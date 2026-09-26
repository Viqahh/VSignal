"""A10B3B bounded old-window capability preflight; never acquisition or replay."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType

import httpx

from app.cross_asset.capability import (
    FMP_INDEX_CANDIDATES,
    FORBIDDEN_INDEX_SUBSTITUTES,
    MASSIVE_CANDIDATES,
    TWELVE_DATA_CANDIDATES,
)
from app.cross_asset.errors import CrossAssetDataInvalid
from app.cross_asset.fmp import _decimal as fmp_decimal
from app.cross_asset.fmp import _iso_date as fmp_date
from app.cross_asset.massive import TIMEFRAME_TO_MASSIVE, MassiveCrossAssetProvider
from app.cross_asset.providers import CrossAssetProviderId, ensure_ascending_unique
from app.cross_asset.quotes import DailyOhlcBar
from app.cross_asset.settings import CrossAssetSettings
from app.cross_asset.twelve_data import (
    TIMEFRAME_TO_TWELVE_DATA,
    TwelveDataCrossAssetProvider,
)
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

__all__ = [
    "HISTORICAL_PREFLIGHT_PLAN",
    "PROVIDER_BUDGETS",
    "HistoricalPreflightOutcome",
    "HistoricalPreflightProbe",
    "HistoricalPreflightReport",
    "HistoricalPreflightResult",
    "HistoricalPreflightSample",
    "HistoricalPreflightTransport",
    "PreflightFailure",
    "run_historical_preflight",
]


class HistoricalPreflightOutcome(StrEnum):
    AVAILABLE_OLD_WINDOW = "AVAILABLE_OLD_WINDOW"
    NO_DATA = "NO_DATA"
    AUTH_BLOCKED = "AUTH_BLOCKED"
    ENTITLEMENT_BLOCKED = "ENTITLEMENT_BLOCKED"
    RATE_LIMITED = "RATE_LIMITED"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    MALFORMED_RESPONSE = "MALFORMED_RESPONSE"
    IDENTITY_MISMATCH = "IDENTITY_MISMATCH"
    TIMEFRAME_MISMATCH = "TIMEFRAME_MISMATCH"
    OUTSIDE_REQUESTED_WINDOW = "OUTSIDE_REQUESTED_WINDOW"
    UNTESTED_DUE_PROVIDER_STOP = "UNTESTED_DUE_PROVIDER_STOP"


@dataclass(frozen=True)
class HistoricalPreflightProbe:
    provider: CrossAssetProviderId
    instrument: str
    provider_ticker: str
    timeframe: str
    requested_start: str
    requested_end: str


@dataclass(frozen=True)
class HistoricalPreflightSample:
    provider: CrossAssetProviderId
    instrument: str
    timeframe: str
    keys: tuple[date | datetime, ...]
    ohlc_validated: bool


@dataclass(frozen=True)
class HistoricalPreflightResult:
    provider: CrossAssetProviderId
    instrument: str
    timeframe: str
    requested_start: str
    requested_end: str
    outcome: HistoricalPreflightOutcome
    returned_row_count: int = 0
    first_returned_key: str | None = None
    last_returned_key: str | None = None
    ohlc_validation_passed: bool = False
    note: str | None = None


@dataclass(frozen=True)
class HistoricalPreflightReport:
    results: tuple[HistoricalPreflightResult, ...]
    request_counts: tuple[tuple[CrossAssetProviderId, int], ...]

    def requests_for(self, provider: CrossAssetProviderId) -> int:
        return dict(self.request_counts)[provider]

    @property
    def total_requests(self) -> int:
        return sum(count for _, count in self.request_counts)


class PreflightFailure(Exception):
    """Typed, sanitized preflight failure. Never carries a vendor body or URL."""

    def __init__(self, outcome: HistoricalPreflightOutcome, note: str) -> None:
        super().__init__(note)
        self.outcome = outcome
        self.note = note


PROVIDER_BUDGETS: Mapping[CrossAssetProviderId, int] = MappingProxyType(
    {
        CrossAssetProviderId.TWELVE_DATA: 34,
        CrossAssetProviderId.MASSIVE: 15,
        CrossAssetProviderId.FMP: 2,
    }
)

_ALL_TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
_TWELVE_INTRADAY_START = datetime(2022, 1, 4, 10, tzinfo=UTC)


def _probe(
    provider: CrossAssetProviderId,
    instrument: str,
    ticker: str,
    timeframe: str,
) -> HistoricalPreflightProbe:
    if provider is CrossAssetProviderId.TWELVE_DATA and timeframe != "D1":
        start = _TWELVE_INTRADAY_START
        end = start + 4 * timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe])
        return HistoricalPreflightProbe(
            provider, instrument, ticker, timeframe, start.isoformat(), end.isoformat()
        )
    end = "2022-01-04" if provider is CrossAssetProviderId.MASSIVE else "2022-01-10"
    return HistoricalPreflightProbe(
        provider, instrument, ticker, timeframe, "2022-01-04", end
    )


HISTORICAL_PREFLIGHT_PLAN: tuple[HistoricalPreflightProbe, ...] = (
    *(
        _probe(
            CrossAssetProviderId.TWELVE_DATA,
            instrument,
            TWELVE_DATA_CANDIDATES[instrument],
            timeframe,
        )
        for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD")
        for timeframe in _ALL_TIMEFRAMES
    ),
    *(
        _probe(
            CrossAssetProviderId.TWELVE_DATA,
            "XAUUSD",
            TWELVE_DATA_CANDIDATES["XAUUSD"],
            timeframe,
        )
        for timeframe in _ALL_TIMEFRAMES[:-1]
    ),
    _probe(
        CrossAssetProviderId.MASSIVE,
        "XAUUSD",
        MASSIVE_CANDIDATES["XAUUSD"],
        "D1",
    ),
    *(
        _probe(
            CrossAssetProviderId.MASSIVE,
            instrument,
            MASSIVE_CANDIDATES[instrument],
            timeframe,
        )
        for instrument in ("XAGUSD", "NDX")
        for timeframe in _ALL_TIMEFRAMES
    ),
    *(
        _probe(
            CrossAssetProviderId.FMP,
            instrument,
            FMP_INDEX_CANDIDATES[instrument],
            "D1",
        )
        for instrument in ("SPX", "DJI")
    ),
)

assert len(HISTORICAL_PREFLIGHT_PLAN) == 51
assert Counter(probe.provider for probe in HISTORICAL_PREFLIGHT_PLAN) == Counter(
    PROVIDER_BUDGETS
)
assert len(
    {(probe.provider, probe.instrument, probe.timeframe) for probe in HISTORICAL_PREFLIGHT_PLAN}
) == 51
assert not {probe.provider_ticker for probe in HISTORICAL_PREFLIGHT_PLAN} & set(
    FORBIDDEN_INDEX_SUBSTITUTES
)


_STOP_OUTCOMES = frozenset(
    {
        HistoricalPreflightOutcome.AUTH_BLOCKED,
        HistoricalPreflightOutcome.ENTITLEMENT_BLOCKED,
        HistoricalPreflightOutcome.RATE_LIMITED,
    }
)


def run_historical_preflight(
    *,
    execute: Callable[[HistoricalPreflightProbe], HistoricalPreflightSample],
    has_credential: Callable[[CrossAssetProviderId], bool],
    plan: Sequence[HistoricalPreflightProbe] = HISTORICAL_PREFLIGHT_PLAN,
) -> HistoricalPreflightReport:
    """Run the frozen plan sequentially, once per cell, with provider stops."""
    spent = {provider: 0 for provider in PROVIDER_BUDGETS}
    stopped: set[CrossAssetProviderId] = set()
    results: list[HistoricalPreflightResult] = []

    for probe in plan:
        if probe.provider not in PROVIDER_BUDGETS:
            raise ValueError("probe provider is outside the frozen budget")
        if probe.provider in stopped:
            results.append(
                _failure_result(
                    probe,
                    HistoricalPreflightOutcome.UNTESTED_DUE_PROVIDER_STOP,
                    "provider stopped after an access boundary",
                )
            )
            continue
        if not has_credential(probe.provider):
            result = _failure_result(
                probe,
                HistoricalPreflightOutcome.AUTH_BLOCKED,
                "credential is not configured; no request made",
            )
            stopped.add(probe.provider)
            results.append(result)
            continue
        if spent[probe.provider] >= PROVIDER_BUDGETS[probe.provider]:
            raise RuntimeError("historical preflight provider budget exceeded")

        spent[probe.provider] += 1
        try:
            result = _result_from_sample(probe, execute(probe))
        except PreflightFailure as exc:
            result = _failure_result(probe, exc.outcome, exc.note)
        if result.outcome in _STOP_OUTCOMES:
            stopped.add(probe.provider)
        results.append(result)

    return HistoricalPreflightReport(
        results=tuple(results),
        request_counts=tuple((provider, spent[provider]) for provider in PROVIDER_BUDGETS),
    )


def _failure_result(
    probe: HistoricalPreflightProbe,
    outcome: HistoricalPreflightOutcome,
    note: str,
) -> HistoricalPreflightResult:
    return HistoricalPreflightResult(
        provider=probe.provider,
        instrument=probe.instrument,
        timeframe=probe.timeframe,
        requested_start=probe.requested_start,
        requested_end=probe.requested_end,
        outcome=outcome,
        note=note,
    )


def _result_from_sample(
    probe: HistoricalPreflightProbe, sample: HistoricalPreflightSample
) -> HistoricalPreflightResult:
    if sample.provider is not probe.provider or sample.instrument != probe.instrument:
        return _failure_result(
            probe,
            HistoricalPreflightOutcome.IDENTITY_MISMATCH,
            "returned provider or canonical instrument differs from the request",
        )
    if sample.timeframe != probe.timeframe:
        return _failure_result(
            probe,
            HistoricalPreflightOutcome.TIMEFRAME_MISMATCH,
            "returned timeframe differs from the request",
        )
    if not sample.ohlc_validated:
        return _failure_result(
            probe,
            HistoricalPreflightOutcome.MALFORMED_RESPONSE,
            "returned OHLC did not pass canonical validation",
        )
    if not sample.keys:
        return _failure_result(
            probe,
            HistoricalPreflightOutcome.NO_DATA,
            "provider returned no rows in the requested old window",
        )
    if tuple(sorted(sample.keys)) != sample.keys or len(set(sample.keys)) != len(sample.keys):
        return _failure_result(
            probe,
            HistoricalPreflightOutcome.MALFORMED_RESPONSE,
            "returned observation keys are not ascending and unique",
        )
    if not _keys_match_timeframe(sample.keys, probe.timeframe):
        return _failure_result(
            probe,
            HistoricalPreflightOutcome.TIMEFRAME_MISMATCH,
            "returned observation key shape differs from the requested timeframe",
        )
    if not _inside_requested_window(probe, sample.keys):
        return _failure_result(
            probe,
            HistoricalPreflightOutcome.OUTSIDE_REQUESTED_WINDOW,
            "returned observations fall outside the requested old window",
        )
    return HistoricalPreflightResult(
        provider=probe.provider,
        instrument=probe.instrument,
        timeframe=probe.timeframe,
        requested_start=probe.requested_start,
        requested_end=probe.requested_end,
        outcome=HistoricalPreflightOutcome.AVAILABLE_OLD_WINDOW,
        returned_row_count=len(sample.keys),
        first_returned_key=sample.keys[0].isoformat(),
        last_returned_key=sample.keys[-1].isoformat(),
        ohlc_validation_passed=True,
        note="old-window sample only; not dataset or replay eligibility",
    )


def _keys_match_timeframe(keys: Sequence[date | datetime], timeframe: str) -> bool:
    if timeframe == "D1":
        return all(isinstance(key, date) and not isinstance(key, datetime) for key in keys)
    return all(
        isinstance(key, datetime)
        and key.tzinfo is not None
        and key.utcoffset() == timedelta(0)
        for key in keys
    )


def _inside_requested_window(
    probe: HistoricalPreflightProbe, keys: Sequence[date | datetime]
) -> bool:
    if probe.timeframe == "D1":
        start = date.fromisoformat(probe.requested_start)
        end = date.fromisoformat(probe.requested_end)
    else:
        start = _utc_bound(probe.requested_start, end=False)
        end = _utc_bound(probe.requested_end, end=True)
    return all(start <= key <= end for key in keys)


def _utc_bound(raw: str, *, end: bool) -> datetime:
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is not None:
        return parsed
    if "T" not in raw:
        return parsed.replace(
            hour=23 if end else 0,
            minute=59 if end else 0,
            second=59 if end else 0,
            microsecond=999999 if end else 0,
            tzinfo=UTC,
        )
    return parsed.replace(tzinfo=UTC)


class HistoricalPreflightTransport:
    """One explicit old-window request per probe, with accepted DTO parsing."""

    def __init__(
        self,
        settings: CrossAssetSettings,
        *,
        twelve_client: httpx.Client | None = None,
        massive_client: httpx.Client | None = None,
        fmp_client: httpx.Client | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.settings = settings
        self._clients = {
            CrossAssetProviderId.TWELVE_DATA: twelve_client
            or httpx.Client(base_url=settings.twelve_data_base_url, timeout=timeout),
            CrossAssetProviderId.MASSIVE: massive_client
            or httpx.Client(base_url=settings.massive_base_url, timeout=timeout),
            CrossAssetProviderId.FMP: fmp_client
            or httpx.Client(base_url=settings.fmp_base_url, timeout=timeout),
        }
        self._owned = {
            CrossAssetProviderId.TWELVE_DATA: twelve_client is None,
            CrossAssetProviderId.MASSIVE: massive_client is None,
            CrossAssetProviderId.FMP: fmp_client is None,
        }

    def close(self) -> None:
        for provider, client in self._clients.items():
            if self._owned[provider]:
                client.close()

    def __enter__(self) -> HistoricalPreflightTransport:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def has_credential(self, provider: CrossAssetProviderId) -> bool:
        return {
            CrossAssetProviderId.TWELVE_DATA: self.settings.has_twelve_data_credential,
            CrossAssetProviderId.MASSIVE: self.settings.has_massive_credential,
            CrossAssetProviderId.FMP: self.settings.has_fmp_credential,
        }[provider]()

    def execute(self, probe: HistoricalPreflightProbe) -> HistoricalPreflightSample:
        if probe.provider is CrossAssetProviderId.TWELVE_DATA:
            return self._twelve(probe)
        if probe.provider is CrossAssetProviderId.MASSIVE:
            return self._massive(probe)
        if probe.provider is CrossAssetProviderId.FMP:
            return self._fmp(probe)
        raise ValueError("provider is outside the frozen preflight plan")

    def _twelve(self, probe: HistoricalPreflightProbe) -> HistoricalPreflightSample:
        params = {
            "symbol": probe.provider_ticker,
            "interval": TIMEFRAME_TO_TWELVE_DATA[probe.timeframe],
            "start_date": probe.requested_start.replace("T", " ").replace("+00:00", ""),
            "end_date": probe.requested_end.replace("T", " ").replace("+00:00", ""),
            "timezone": "UTC",
            "order": "ASC",
            "apikey": self.settings.twelve_data_api_key.get_secret_value(),  # type: ignore[union-attr]
        }
        payload = self._json(
            self._clients[probe.provider], "/time_series", params=params, provider=probe.provider
        )
        if isinstance(payload, dict) and payload.get("status") == "error":
            self._raise_in_band(payload.get("code"), probe.provider)
        self._check_twelve_metadata(payload, probe)
        parser = TwelveDataCrossAssetProvider(
            self.settings, client=self._clients[probe.provider]
        )
        try:
            rows = (
                parser._parse_daily(payload, probe.instrument, probe.provider_ticker)
                if probe.timeframe == "D1"
                else parser._parse(
                    payload,
                    probe.instrument,
                    probe.timeframe,
                    probe.provider_ticker,
                )
            )
            if probe.timeframe != "D1":
                ensure_ascending_unique(rows)
        except CrossAssetDataInvalid as exc:
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                "Twelve Data sample failed canonical OHLC validation",
            ) from exc
        return _sample(probe, rows)

    def _massive(self, probe: HistoricalPreflightProbe) -> HistoricalPreflightSample:
        multiplier, timespan = TIMEFRAME_TO_MASSIVE[probe.timeframe]
        path = (
            f"/v2/aggs/ticker/{probe.provider_ticker}/range/{multiplier}/{timespan}/"
            f"{probe.requested_start}/{probe.requested_end}"
        )
        payload = self._json(
            self._clients[probe.provider],
            path,
            params={"sort": "asc", "limit": 5},
            headers={
                "Authorization": (
                    "Bearer " + self.settings.massive_api_key.get_secret_value()  # type: ignore[union-attr]
                )
            },
            provider=probe.provider,
        )
        if not isinstance(payload, dict):
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                "Massive returned an unexpected response shape",
            )
        status = str(payload.get("status", "")).upper()
        if status == "UNAUTHORIZED":
            raise PreflightFailure(
                HistoricalPreflightOutcome.AUTH_BLOCKED,
                "Massive rejected authentication",
            )
        if status == "NOT_AUTHORIZED":
            raise PreflightFailure(
                HistoricalPreflightOutcome.ENTITLEMENT_BLOCKED,
                "Massive refused this old-window capability on the current plan",
            )
        if status == "ERROR":
            raise PreflightFailure(
                HistoricalPreflightOutcome.PROVIDER_ERROR,
                "Massive reported a provider error",
            )
        if str(payload.get("ticker", "")).strip() != probe.provider_ticker:
            raise PreflightFailure(
                HistoricalPreflightOutcome.IDENTITY_MISMATCH,
                "Massive returned a different provider ticker",
            )
        raw_rows = payload.get("results")
        if raw_rows == [] or (
            raw_rows is None
            and payload.get("resultsCount", payload.get("count")) == 0
        ):
            return HistoricalPreflightSample(
                probe.provider, probe.instrument, probe.timeframe, (), True
            )
        if not isinstance(raw_rows, list) or not all(
            isinstance(row, dict) for row in raw_rows
        ):
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                "Massive returned malformed aggregate rows",
            )
        timestamps = [row.get("t") for row in raw_rows]
        if not all(isinstance(value, int) for value in timestamps) or timestamps != sorted(
            timestamps
        ) or len(timestamps) != len(set(timestamps)):
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                "Massive aggregate keys are not ascending and unique",
            )
        parser = MassiveCrossAssetProvider(
            self.settings, client=self._clients[probe.provider]
        )
        try:
            rows = (
                parser._parse_daily(
                    payload, instrument=probe.instrument, ticker=probe.provider_ticker
                )
                if probe.timeframe == "D1"
                else parser._parse_intraday(
                    payload,
                    instrument=probe.instrument,
                    timeframe=probe.timeframe,
                    ticker=probe.provider_ticker,
                )
            )
        except (CrossAssetDataInvalid, TypeError, ValueError) as exc:
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                "Massive sample failed canonical OHLC validation",
            ) from exc
        return _sample(probe, rows)

    def _fmp(self, probe: HistoricalPreflightProbe) -> HistoricalPreflightSample:
        payload = self._json(
            self._clients[probe.provider],
            "/stable/historical-price-eod/full",
            params={
                "symbol": probe.provider_ticker,
                "from": probe.requested_start,
                "to": probe.requested_end,
                "apikey": self.settings.fmp_api_key.get_secret_value(),  # type: ignore[union-attr]
            },
            provider=probe.provider,
        )
        if isinstance(payload, dict):
            if payload.get("Error Message"):
                raise PreflightFailure(
                    HistoricalPreflightOutcome.ENTITLEMENT_BLOCKED,
                    "FMP refused this old-window capability on the current plan",
                )
            returned = str(payload.get("symbol", "")).strip()
            if returned and returned.upper() != probe.provider_ticker.upper():
                raise PreflightFailure(
                    HistoricalPreflightOutcome.IDENTITY_MISMATCH,
                    "FMP returned a different provider ticker",
                )
            raw_rows = payload.get("historical")
        else:
            raw_rows = payload
        if raw_rows == []:
            return HistoricalPreflightSample(
                probe.provider, probe.instrument, probe.timeframe, (), True
            )
        if not isinstance(raw_rows, list):
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                "FMP returned malformed EOD rows",
            )
        bars: list[DailyOhlcBar] = []
        try:
            for raw in raw_rows:
                if not isinstance(raw, dict):
                    raise ValueError("row is not an object")
                returned = str(raw.get("symbol", "")).strip()
                if returned and returned.upper() != probe.provider_ticker.upper():
                    raise PreflightFailure(
                        HistoricalPreflightOutcome.IDENTITY_MISMATCH,
                        "FMP returned a different provider ticker",
                    )
                bars.append(
                    DailyOhlcBar(
                        provider=probe.provider.value,
                        instrument=probe.instrument,
                        session_date=fmp_date(raw.get("date")),
                        open=fmp_decimal(raw.get("open"), "open"),
                        high=fmp_decimal(raw.get("high"), "high"),
                        low=fmp_decimal(raw.get("low"), "low"),
                        close=fmp_decimal(raw.get("close"), "close"),
                        volume=None,
                    )
                )
        except PreflightFailure:
            raise
        except (CrossAssetDataInvalid, TypeError, ValueError) as exc:
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                "FMP sample failed canonical OHLC validation",
            ) from exc
        bars.sort(key=lambda bar: bar.session_date)
        if len({bar.session_date for bar in bars}) != len(bars):
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                "FMP returned duplicate session dates",
            )
        return _sample(probe, bars)

    @staticmethod
    def _check_twelve_metadata(payload: object, probe: HistoricalPreflightProbe) -> None:
        if not isinstance(payload, dict):
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                "Twelve Data returned an unexpected response shape",
            )
        meta = payload.get("meta")
        if not isinstance(meta, dict):
            return
        returned_symbol = meta.get("symbol")
        if returned_symbol is not None and returned_symbol != probe.provider_ticker:
            raise PreflightFailure(
                HistoricalPreflightOutcome.IDENTITY_MISMATCH,
                "Twelve Data returned a different provider ticker",
            )
        returned_interval = meta.get("interval")
        if (
            returned_interval is not None
            and returned_interval != TIMEFRAME_TO_TWELVE_DATA[probe.timeframe]
        ):
            raise PreflightFailure(
                HistoricalPreflightOutcome.TIMEFRAME_MISMATCH,
                "Twelve Data returned a different interval",
            )

    @staticmethod
    def _raise_in_band(code: object, provider: CrossAssetProviderId) -> None:
        if code == 401:
            raise PreflightFailure(
                HistoricalPreflightOutcome.AUTH_BLOCKED,
                f"{provider.value} rejected authentication",
            )
        if code in (402, 403):
            raise PreflightFailure(
                HistoricalPreflightOutcome.ENTITLEMENT_BLOCKED,
                f"{provider.value} refused the old-window capability",
            )
        if code == 429:
            raise PreflightFailure(
                HistoricalPreflightOutcome.RATE_LIMITED,
                f"{provider.value} free-tier request limit reached",
            )
        raise PreflightFailure(
            HistoricalPreflightOutcome.PROVIDER_ERROR,
            f"{provider.value} reported a provider error",
        )

    @classmethod
    def _json(
        cls,
        client: httpx.Client,
        path: str,
        *,
        provider: CrossAssetProviderId,
        params: Mapping[str, object] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> object:
        try:
            response = client.get(path, params=params, headers=headers)
        except httpx.TimeoutException as exc:
            raise PreflightFailure(
                HistoricalPreflightOutcome.PROVIDER_ERROR,
                f"{provider.value} request timed out",
            ) from exc
        except httpx.HTTPError as exc:
            raise PreflightFailure(
                HistoricalPreflightOutcome.PROVIDER_ERROR,
                f"{provider.value} transport failed",
            ) from exc
        if response.status_code == 401:
            raise PreflightFailure(
                HistoricalPreflightOutcome.AUTH_BLOCKED,
                f"{provider.value} rejected authentication",
            )
        if response.status_code in (402, 403):
            raise PreflightFailure(
                HistoricalPreflightOutcome.ENTITLEMENT_BLOCKED,
                f"{provider.value} refused the old-window capability",
            )
        if response.status_code == 429:
            raise PreflightFailure(
                HistoricalPreflightOutcome.RATE_LIMITED,
                f"{provider.value} free-tier request limit reached",
            )
        if response.status_code != 200:
            raise PreflightFailure(
                HistoricalPreflightOutcome.PROVIDER_ERROR,
                f"{provider.value} returned HTTP {response.status_code}",
            )
        try:
            return response.json()
        except ValueError as exc:
            raise PreflightFailure(
                HistoricalPreflightOutcome.MALFORMED_RESPONSE,
                f"{provider.value} returned non-JSON data",
            ) from exc


def _sample(
    probe: HistoricalPreflightProbe, rows: Sequence[object]
) -> HistoricalPreflightSample:
    keys = tuple(
        row.session_date if probe.timeframe == "D1" else row.open_time  # type: ignore[attr-defined]
        for row in rows
    )
    return HistoricalPreflightSample(
        provider=probe.provider,
        instrument=probe.instrument,
        timeframe=probe.timeframe,
        keys=keys,
        ohlc_validated=True,
    )
