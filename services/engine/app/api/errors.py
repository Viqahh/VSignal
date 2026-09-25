"""Shared sanitized deterministic-analysis error mapping for A3B3's two
new routes.

Deliberately a small, independent copy of the same
`AnalysisError.code -> HTTP status` mapping `app/api/analysis.py` (A3B1/
A3B2, accepted) already uses — not an import of that module's private
`_ANALYSIS_ERROR_HTTP_STATUS` dict, so A3B3 never needs to modify the
accepted A3B1/A3B2 route file to add a public name. `MarketDataError`
subclasses continue to map via their own existing `exc.http_status`/
`exc.code` (reused, never reimplemented).
"""

from __future__ import annotations

from fastapi import HTTPException

from app.analysis import AnalysisError
from app.market_data.errors import MarketDataError
from app.multi_strategy.errors import UnsupportedStrategyFamilyError
from app.trading_modes.domain import UnsupportedTradingStyle

#: HTTP status for each stable A3A error code (`app.analysis.errors`).
#: Identical in meaning to A3B1/A3B2's own mapping in `app/api/analysis.py`.
ANALYSIS_ERROR_HTTP_STATUS: dict[str, int] = {
    "EMPTY_MARKET_DATA": 503,
    "INSUFFICIENT_FEATURE_HISTORY": 503,
    "INVALID_MARKET_DATA": 502,
    "MISALIGNED_ANALYSIS_INPUT": 500,
    "INVALID_REFERENCE_QUOTE": 500,
    "EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE": 500,
}


def deterministic_analysis_http_exception(exc: Exception) -> HTTPException:
    """Map a deterministic-analysis failure to the existing stable public
    error shape (`{"detail": {"code", "message"}}`). Never exposes
    `str(exc)` for an unexpected exception type; `MarketDataError`/
    `AnalysisError` messages are already sanitized by their own accepted
    classes."""
    if isinstance(exc, MarketDataError):
        return HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        )
    if isinstance(exc, UnsupportedStrategyFamilyError):
        return HTTPException(
            status_code=400,
            detail={"code": "UNSUPPORTED_STRATEGY_FAMILY", "message": str(exc)},
        )
    if isinstance(exc, UnsupportedTradingStyle):
        return HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        )
    if isinstance(exc, AnalysisError):
        return HTTPException(
            status_code=ANALYSIS_ERROR_HTTP_STATUS.get(exc.code, 500),
            detail={"code": exc.code, "message": str(exc)},
        )
    return HTTPException(
        status_code=500,
        detail={"code": "INTERNAL_ERROR", "message": "an unexpected internal error occurred"},
    )
