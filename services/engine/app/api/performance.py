"""A12B read-only endpoints. Registered only behind process startup gate."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.performance.contracts import (
    ForwardAnalyticsResponse,
    HistoricalAnalyticsResponse,
)
from app.performance.forward import forward_slice
from app.performance.historical import historical_slice, verified_report
from app.performance.rates import AnalyticsError

router = APIRouter(prefix="/api/v1/performance", tags=["performance"])


def _fail(exc: AnalyticsError) -> HTTPException:
    return HTTPException(
        status_code=exc.status,
        detail={"code": exc.code, "message": "performance evidence not available"},
    )


@router.get("/historical", response_model=HistoricalAnalyticsResponse)
def historical(
    population: str = Query(..., max_length=96),
    asset_class: str | None = Query(default=None, max_length=24),
    dimension: str = Query(default="asset_class", max_length=32),
    key: str | None = Query(default=None, max_length=48),
) -> HistoricalAnalyticsResponse:
    try:
        if asset_class is not None:
            if dimension != "asset_class" or key is not None:
                raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
            key = asset_class
        return historical_slice(
            verified_report(), population=population, dimension=dimension, key=key
        )
    except AnalyticsError as exc:
        raise _fail(exc) from exc


@router.get("/forward", response_model=ForwardAnalyticsResponse)
def forward(
    family: str = Query(..., max_length=24),
    level: str = Query(..., max_length=12),
    instrument: str | None = Query(default=None, max_length=48),
    timeframe: str | None = Query(default=None, max_length=12),
    asset_family: str | None = Query(default=None, max_length=24),
    surface: str | None = Query(default=None, max_length=24),
    trading_style: str | None = Query(default=None, max_length=24),
    requested_strategy_family: str | None = Query(default=None, max_length=32),
    selected_strategy_family: str | None = Query(default=None, max_length=32),
    breakdown_by: str | None = Query(default=None, max_length=32),
) -> ForwardAnalyticsResponse:
    filters = {
        k: v for k, v in {
            "instrument": instrument,
            "timeframe": timeframe,
            "asset_family": asset_family,
            "surface": surface,
            "trading_style": trading_style,
            "requested_strategy_family": requested_strategy_family,
            "selected_strategy_family": selected_strategy_family,
        }.items()
        if v is not None
    }
    try:
        return forward_slice(family=family, level=level, filters=filters, breakdown_by=breakdown_by)
    except AnalyticsError as exc:
        raise _fail(exc) from exc
