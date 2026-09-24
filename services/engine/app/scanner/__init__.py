"""A6 Daily Market Scanner / Watchlist -- deterministic scanner domain.

A new sibling package, exactly like A5's `app.history` -- never a
modification of `app.analysis`/`app.features`/`app.signals`/`app.risk`/
`app.market_data`/`app.reference_quotes`/`app.explanations`/
`app.chart_review`/`app.history`/`app.persistence`. This package reuses
the accepted `DecisionSupportAnalysis` (via `AnalysisHttpService` in
`app.api.scanner_service`) and derives presentation facts from it; it
never fetches a candle, computes an indicator, calls an AI provider,
resolves a `ReferenceQuote`, or touches PostgreSQL.
"""

from __future__ import annotations

from .engine import (
    build_available_item,
    build_cross_asset_available_item,
    build_scanner_result,
    build_unavailable_item,
    evaluate_conditions,
)
from .models import (
    CANONICAL_SCANNER_UNIVERSE,
    SCANNER_VERSION,
    DailyScannerResult,
    ScannerAssetClass,
    ScannerCondition,
    ScannerItem,
    ScannerItemStatus,
    ScannerUnavailableReason,
    eligible_scanner_universe,
    scanner_asset_class,
)

__all__ = [
    "CANONICAL_SCANNER_UNIVERSE",
    "SCANNER_VERSION",
    "DailyScannerResult",
    "ScannerCondition",
    "ScannerAssetClass",
    "ScannerItem",
    "ScannerItemStatus",
    "ScannerUnavailableReason",
    "build_available_item",
    "build_cross_asset_available_item",
    "build_scanner_result",
    "build_unavailable_item",
    "evaluate_conditions",
    "eligible_scanner_universe",
    "scanner_asset_class",
]
