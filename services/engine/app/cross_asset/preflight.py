"""Zero-cost cross-asset capability preflight (D159).

Runs the fixed ``PROBE_PLAN`` **sequentially**, with a strict budget of
**one request per probe and no retries**. Nothing here polls, loops,
schedules or bulk-downloads, and nothing here spends money: every probe
targets a provider's free tier, and a refusal is recorded as a limitation
rather than worked around or upgraded.

Results carry operator-safe fields only -- instrument, provider, data
kind, status, a count and a date/timestamp. No price, no raw payload, no
URL, no header and no credential ever enters a ``CapabilityResult``.

A missing credential means **zero requests** for that provider and does
not stop the others: one unconfigured provider must never hide what the
configured ones can do.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from .alpha_vantage import AlphaVantageCrossAssetProvider
from .capability import (
    PROBE_PLAN,
    CandidateProbe,
    CapabilityResult,
    CapabilityStatus,
    DataKind,
)
from .errors import (
    CrossAssetEntitlementUnavailable,
    CrossAssetError,
    CrossAssetProviderNotConfigured,
    CrossAssetRateLimited,
)
from .fmp import FmpIndexProvider
from .massive import MassiveCrossAssetProvider
from .settings import CrossAssetSettings, cross_asset_settings
from .twelve_data import TwelveDataCrossAssetProvider

__all__ = ["run_free_preflight", "PreflightReport"]


class PreflightReport(list[CapabilityResult]):
    """The run's results, plus the request count actually spent."""

    def __init__(
        self, results: Sequence[CapabilityResult], requests_by_provider: dict[str, int]
    ) -> None:
        super().__init__(results)
        self.requests_by_provider = dict(requests_by_provider)

    @property
    def total_requests(self) -> int:
        return sum(self.requests_by_provider.values())


def _credential_missing(probe: CandidateProbe, settings: CrossAssetSettings) -> bool:
    return {
        "TWELVE_DATA": lambda: not settings.has_twelve_data_credential(),
        "ALPHA_VANTAGE": lambda: not settings.has_alpha_vantage_credential(),
        "FMP": lambda: not settings.has_fmp_credential(),
        "MASSIVE": lambda: not settings.has_massive_credential(),
    }[probe.provider]()


def _classify(exc: CrossAssetError) -> tuple[CapabilityStatus, str]:
    """Map a typed failure to an operator-safe status + sanitized note.

    ``ENTITLEMENT_UNAVAILABLE`` is kept distinct from ``BLOCKED`` because
    only the first is a deliberate provider "no" -- and neither is ever a
    reason to buy a plan.
    """
    if isinstance(exc, CrossAssetEntitlementUnavailable):
        return CapabilityStatus.ENTITLEMENT_UNAVAILABLE, "not served on the free tier"
    if isinstance(exc, CrossAssetRateLimited):
        return CapabilityStatus.BLOCKED, "free-tier request limit reached"
    if isinstance(exc, CrossAssetProviderNotConfigured):
        return CapabilityStatus.CREDENTIAL_MISSING, "provider not configured"
    # str(exc) on these classes is already a fixed, sanitized sentence
    # written by this package -- never provider text and never a payload.
    return CapabilityStatus.BLOCKED, str(exc)[:120]


def run_free_preflight(
    *,
    settings: CrossAssetSettings | None = None,
    plan: Sequence[CandidateProbe] = PROBE_PLAN,
    twelve_data_factory: Callable[[], TwelveDataCrossAssetProvider] | None = None,
    alpha_vantage_factory: Callable[[], AlphaVantageCrossAssetProvider] | None = None,
    fmp_factory: Callable[[], FmpIndexProvider] | None = None,
    massive_factory: Callable[[], MassiveCrossAssetProvider] | None = None,
) -> PreflightReport:
    resolved = settings or cross_asset_settings
    results: list[CapabilityResult] = []
    spent: dict[str, int] = {
        "TWELVE_DATA": 0,
        "ALPHA_VANTAGE": 0,
        "FMP": 0,
        "MASSIVE": 0,
    }

    # Providers are constructed lazily and only when their credential is
    # present, so an unconfigured provider opens no client and makes no
    # request at all.
    clients: dict[str, object] = {}

    def client(name: str):
        if name not in clients:
            factory = {
                "TWELVE_DATA": twelve_data_factory
                or (lambda: TwelveDataCrossAssetProvider(resolved)),
                "ALPHA_VANTAGE": alpha_vantage_factory
                or (lambda: AlphaVantageCrossAssetProvider(resolved)),
                "FMP": fmp_factory or (lambda: FmpIndexProvider(resolved)),
                "MASSIVE": massive_factory
                or (lambda: MassiveCrossAssetProvider(resolved)),
            }[name]
            clients[name] = factory()
        return clients[name]

    try:
        for probe in plan:
            if _credential_missing(probe, resolved):
                results.append(
                    CapabilityResult(
                        provider=probe.provider,
                        instrument=probe.instrument,
                        data_kind=probe.data_kind,
                        timeframe=probe.timeframe,
                        status=CapabilityStatus.CREDENTIAL_MISSING,
                        note="no free credential configured; no request made",
                    )
                )
                continue

            try:
                result = _run_probe(probe, client(probe.provider))
                spent[probe.provider] += 1
            except CrossAssetError as exc:
                # The request was still spent unless the provider was
                # never contacted.
                if not isinstance(exc, CrossAssetProviderNotConfigured):
                    spent[probe.provider] += 1
                status, note = _classify(exc)
                result = CapabilityResult(
                    provider=probe.provider,
                    instrument=probe.instrument,
                    data_kind=probe.data_kind,
                    timeframe=probe.timeframe,
                    status=status,
                    note=note,
                )
            results.append(result)
    finally:
        for opened in clients.values():
            close = getattr(opened, "close", None)
            if callable(close):
                close()

    return PreflightReport(results, spent)


def _run_probe(probe: CandidateProbe, provider) -> CapabilityResult:
    """Exactly one request. No retry, no fallback to another instrument."""
    if probe.provider == "TWELVE_DATA":
        candles = (
            provider.probe_candidate_daily(instrument=probe.instrument, limit=5)
            if probe.timeframe == "D1"
            else provider.probe_candidate(
                instrument=probe.instrument,
                timeframe=probe.timeframe or "M15",
                limit=5,
            )
        )
        return _candle_result(probe, candles)

    if probe.provider == "FMP":
        bars = provider.fetch_index_daily(instrument=probe.instrument, limit=5)
        return CapabilityResult(
            provider=probe.provider,
            instrument=probe.instrument,
            data_kind=DataKind.D1_CANDLES,
            timeframe="D1",
            status=CapabilityStatus.PASS if bars else CapabilityStatus.BLOCKED,
            sample_count=len(bars),
            latest_observation=bars[-1].session_date.isoformat() if bars else None,
            note="date-keyed EOD OHLC; no intraday instant is claimed",
        )

    if probe.provider == "MASSIVE":
        rows = (
            provider.probe_candidate_daily(instrument=probe.instrument, limit=120)
            if probe.timeframe == "D1"
            else provider.probe_candidate(
                instrument=probe.instrument,
                timeframe=probe.timeframe,
                limit=120,
            )
        )
        result = _candle_result(probe, rows)
        if len(rows) < 60:
            return result.model_copy(
                update={
                    "status": CapabilityStatus.BLOCKED,
                    "note": "fewer than 60 genuine OHLC observations",
                }
            )
        return result

    # Alpha Vantage: three distinct shapes, kept distinct.
    if probe.data_kind is DataKind.SPOT_QUOTE:
        quote = provider.fetch_metal_spot(instrument=probe.instrument)
        return CapabilityResult(
            provider=probe.provider,
            instrument=probe.instrument,
            data_kind=DataKind.SPOT_QUOTE,
            # A spot quote has no timeframe, and an absent provider
            # timestamp stays absent rather than becoming a wall clock.
            timeframe=None,
            status=CapabilityStatus.PASS,
            sample_count=1,
            latest_observation=quote.as_of.isoformat() if quote.as_of else None,
            note="reference quote only; not a candle and not history",
        )

    if probe.data_kind is DataKind.DAILY_REFERENCE and probe.instrument in (
        "XAUUSD",
        "XAGUSD",
    ):
        points = provider.fetch_metal_daily(instrument=probe.instrument, limit=5)
        return CapabilityResult(
            provider=probe.provider,
            instrument=probe.instrument,
            data_kind=DataKind.DAILY_REFERENCE,
            timeframe=None,
            status=CapabilityStatus.PASS if points else CapabilityStatus.BLOCKED,
            sample_count=len(points),
            latest_observation=points[-1].observed_on.isoformat() if points else None,
            note="daily reference series; not a verified OHLC feed",
        )

    points = provider.fetch_crude_daily(instrument=probe.instrument, limit=5)
    return CapabilityResult(
        provider=probe.provider,
        instrument=probe.instrument,
        data_kind=DataKind.DAILY_REFERENCE,
        timeframe=None,
        status=CapabilityStatus.PASS if points else CapabilityStatus.BLOCKED,
        sample_count=len(points),
        latest_observation=points[-1].observed_on.isoformat() if points else None,
        note="published daily benchmark value; never widened into OHLC",
    )


def _candle_result(probe: CandidateProbe, candles) -> CapabilityResult:
    kind = (
        DataKind.D1_CANDLES
        if probe.timeframe == "D1"
        else DataKind.INTRADAY_CANDLES
    )
    return CapabilityResult(
        provider=probe.provider,
        instrument=probe.instrument,
        data_kind=kind,
        timeframe=probe.timeframe,
        status=CapabilityStatus.PASS if candles else CapabilityStatus.BLOCKED,
        sample_count=len(candles),
        latest_observation=(
            (
                candles[-1].session_date.isoformat()
                if probe.timeframe == "D1"
                else candles[-1].open_time.isoformat()
            )
            if candles
            else None
        ),
        note=(
            f"verified at {probe.timeframe} only; other timeframes are not implied"
            if candles
            else "provider returned no rows"
        ),
    )
