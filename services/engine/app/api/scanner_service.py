"""A6 Daily Market Scanner orchestration -- no FastAPI import here, kept
thin and independently testable, exactly like `analysis_service.py`'s own
`AnalysisHttpService`.

`DailyScannerService.scan()` reuses the accepted crypto and cross-asset
analysis boundaries once per eligible canonical symbol -- never reimplementing candle acquisition,
feature calculation, Technical Bias, or Signal Strength. Every symbol in
one scan is evaluated against the exact same `scan_reference_time` (the
injected clock is called exactly once per scan, not once per symbol);
`quote_service` is never passed to `AnalysisHttpService`, so a scan
performs zero `ReferenceQuote`/Binance-last-trade calls. A single market
failure degrades only that market to `UNAVAILABLE` -- it never destroys
the rest of the scan, and an all-unavailable scan is still a valid `200`
result, not fabricated data.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from app.analysis import AnalysisError
from app.cross_asset.errors import CrossAssetError
from app.cross_asset.runtime import CrossAssetRuntimeError
from app.market_data.errors import MarketDataError
from app.market_data.service import MarketDataService
from app.market_data.symbols import SUPPORTED_SYMBOLS, TIMEFRAME_TO_BINANCE
from app.multi_strategy.domain import StrategyFamily
from app.scanner import (
    DailyScannerResult,
    ScannerUnavailableReason,
    build_available_item,
    build_cross_asset_available_item,
    build_scanner_result,
    build_unavailable_item,
    eligible_scanner_universe,
)
from app.trading_modes.acquisition import TradingModeMarketDataService
from app.trading_modes.analysis import build_analysis_snapshot_v2
from app.trading_modes.domain import TradingStyle, validate_timeframe_v2

from .analysis_service import AnalysisHttpService, default_clock
from .cross_asset_analysis_service import CrossAssetAnalysisService, CrossAssetMarketDataGateway

#: `AnalysisError.code` -> `ScannerUnavailableReason`. Deliberately a
#: small, independent mapping -- never a reuse of A3B1/A3B2's own HTTP
#: status table, since a scanner item failure is never itself an HTTP
#: status (it degrades to one `UNAVAILABLE` item in an otherwise-`200`
#: response).
_ANALYSIS_ERROR_REASON: dict[str, ScannerUnavailableReason] = {
    "EMPTY_MARKET_DATA": ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE,
    "INSUFFICIENT_FEATURE_HISTORY": ScannerUnavailableReason.INSUFFICIENT_HISTORY,
    "INVALID_MARKET_DATA": ScannerUnavailableReason.INVALID_MARKET_DATA,
}

#: `MarketDataError.code` -> `ScannerUnavailableReason`.
_MARKET_DATA_ERROR_REASON: dict[str, ScannerUnavailableReason] = {
    "MARKET_DATA_UNAVAILABLE": ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE,
    "MARKET_DATA_STALE": ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE,
    "PROVIDER_RATE_LIMITED": ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE,
    "MARKET_DATA_INVALID": ScannerUnavailableReason.INVALID_MARKET_DATA,
}


def _automatic_style(timeframe: str) -> TradingStyle:
    if timeframe in ("M1", "M5"):
        return TradingStyle.SCALPING
    if timeframe in ("M15", "M30", "H1"):
        return TradingStyle.DAY_TRADE
    return TradingStyle.SWING


class DailyScannerService:
    """Scans the evidence-backed eligible universe at one requested
    timeframe. Sequential and bounded -- no async fanout, no
    thread pool per symbol, no new provider client per symbol. The
    caller (the FastAPI route) is responsible for offloading this whole
    synchronous `scan()` call off the event loop via
    `starlette.concurrency.run_in_threadpool`."""

    def __init__(
        self,
        market_data_service: MarketDataService,
        *,
        expanded_market_data_service: TradingModeMarketDataService | None = None,
        cross_asset_gateway: CrossAssetMarketDataGateway | None = None,
        clock: Callable[[], datetime] = default_clock,
    ) -> None:
        self._market_data_service = market_data_service
        self._expanded_market_data_service = expanded_market_data_service
        self._cross_asset_gateway = cross_asset_gateway
        self._clock = clock

    def scan(self, *, timeframe: str) -> DailyScannerResult:
        # Reject an invalid timeframe before any clock call or provider
        # work -- the only client-controlled input to the whole scan.
        canonical_timeframe = validate_timeframe_v2(timeframe)

        # Called exactly once per scan: every eligible symbol below is
        # evaluated against this same instant, never independent
        # wall-clock reads.
        scan_reference_time = self._clock()
        fixed_clock: Callable[[], datetime] = lambda: scan_reference_time  # noqa: E731

        items = []
        for symbol in eligible_scanner_universe(canonical_timeframe):
            if symbol not in SUPPORTED_SYMBOLS:
                try:
                    if self._cross_asset_gateway is None:
                        raise RuntimeError("cross-asset scanner dependency unavailable")
                    analysis = CrossAssetAnalysisService(
                        self._cross_asset_gateway, clock=fixed_clock
                    ).analyze(
                        instrument=symbol,
                        timeframe=canonical_timeframe,
                        style=_automatic_style(canonical_timeframe),
                        strategy=StrategyFamily.AUTO,
                    )
                    items.append(build_cross_asset_available_item(analysis))
                except CrossAssetRuntimeError as exc:
                    reason = (
                        ScannerUnavailableReason.INSUFFICIENT_HISTORY
                        if exc.code == "CROSS_ASSET_INSUFFICIENT_HISTORY"
                        else ScannerUnavailableReason.INVALID_MARKET_DATA
                        if exc.code == "CROSS_ASSET_INVALID_HISTORY"
                        else ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE
                    )
                    items.append(
                        build_unavailable_item(
                            symbol=symbol, timeframe=canonical_timeframe, reason=reason
                        )
                    )
                except CrossAssetError:
                    items.append(
                        build_unavailable_item(
                            symbol=symbol,
                            timeframe=canonical_timeframe,
                            reason=ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE,
                        )
                    )
                except Exception:  # noqa: BLE001
                    items.append(
                        build_unavailable_item(
                            symbol=symbol,
                            timeframe=canonical_timeframe,
                            reason=ScannerUnavailableReason.SCANNER_ITEM_ERROR,
                        )
                    )
                continue

            if canonical_timeframe not in TIMEFRAME_TO_BINANCE:
                try:
                    if self._expanded_market_data_service is None:
                        raise RuntimeError("expanded crypto scanner dependency unavailable")
                    candles = self._expanded_market_data_service.get_analysis_history(
                        symbol=symbol,
                        timeframe=canonical_timeframe,
                        reference_time=scan_reference_time,
                    )
                    # `.analysis` is the snapshot; the call returns the
                    # build *wrapper* around it, exactly like the v1
                    # branch's `build.analysis` below. Passing the wrapper
                    # here degraded every expanded-timeframe crypto market
                    # to `SCANNER_ITEM_ERROR`.
                    build_v2 = build_analysis_snapshot_v2(
                        candles,
                        trading_style=_automatic_style(canonical_timeframe),
                        reference_quote=None,
                    )
                    items.append(
                        build_available_item(
                            symbol=symbol,
                            timeframe=canonical_timeframe,
                            analysis=build_v2.analysis,
                        )
                    )
                except MarketDataError as exc:
                    reason = _MARKET_DATA_ERROR_REASON.get(
                        exc.code, ScannerUnavailableReason.SCANNER_ITEM_ERROR
                    )
                    items.append(
                        build_unavailable_item(
                            symbol=symbol, timeframe=canonical_timeframe, reason=reason
                        )
                    )
                except AnalysisError as exc:
                    reason = _ANALYSIS_ERROR_REASON.get(
                        exc.code, ScannerUnavailableReason.SCANNER_ITEM_ERROR
                    )
                    items.append(
                        build_unavailable_item(
                            symbol=symbol, timeframe=canonical_timeframe, reason=reason
                        )
                    )
                except Exception:  # noqa: BLE001
                    items.append(
                        build_unavailable_item(
                            symbol=symbol,
                            timeframe=canonical_timeframe,
                            reason=ScannerUnavailableReason.SCANNER_ITEM_ERROR,
                        )
                    )
                continue
            # A fresh AnalysisHttpService per symbol (cheap, stateless) --
            # quote_service is never supplied, so this never resolves a
            # ReferenceQuote or calls Binance's last-trade endpoint.
            analysis_service = AnalysisHttpService(
                self._market_data_service, quote_service=None, clock=fixed_clock
            )
            try:
                build = analysis_service.build_analysis(
                    symbol=symbol, timeframe=canonical_timeframe
                )
            except MarketDataError as exc:
                reason = _MARKET_DATA_ERROR_REASON.get(
                    exc.code, ScannerUnavailableReason.SCANNER_ITEM_ERROR
                )
                items.append(
                    build_unavailable_item(
                        symbol=symbol, timeframe=canonical_timeframe, reason=reason
                    )
                )
            except AnalysisError as exc:
                reason = _ANALYSIS_ERROR_REASON.get(
                    exc.code, ScannerUnavailableReason.SCANNER_ITEM_ERROR
                )
                items.append(
                    build_unavailable_item(
                        symbol=symbol, timeframe=canonical_timeframe, reason=reason
                    )
                )
            except Exception:  # noqa: BLE001 - one bad market must never fail the whole scan
                items.append(
                    build_unavailable_item(
                        symbol=symbol,
                        timeframe=canonical_timeframe,
                        reason=ScannerUnavailableReason.SCANNER_ITEM_ERROR,
                    )
                )
            else:
                items.append(
                    build_available_item(
                        symbol=symbol, timeframe=canonical_timeframe, analysis=build.analysis
                    )
                )

        return build_scanner_result(
            timeframe=canonical_timeframe,
            scan_reference_time=scan_reference_time,
            items=tuple(items),
        )
