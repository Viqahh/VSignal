"""A12B read-only endpoints. Registered only behind process startup gate."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.performance.historical import historical_slice, verified_report
from app.performance.forward import forward_slice
from app.performance.rates import AnalyticsError

router = APIRouter(prefix="/api/v1/performance", tags=["performance"])


def _fail(exc: AnalyticsError) -> HTTPException:
    return HTTPException(
        status_code=exc.status,
        detail={"code": exc.code, "message": "performance evidence not available"},
    )


@router.get("/historical")
def historical(
    population: str = Query(..., max_length=96),
    asset_class: str = Query(..., max_length=24),
):
    try:
        return historical_slice(verified_report(), population=population, asset_class=asset_class)
    except AnalyticsError as exc:
        raise _fail(exc) from exc


@router.get("/forward")
def forward(
    family: str = Query(..., max_length=24),
    level: str = Query(..., max_length=12),
    instrument: str | None = Query(default=None, max_length=48),
    timeframe: str | None = Query(default=None, max_length=12),
):
    filters = {
        k: v for k, v in {"instrument": instrument, "timeframe": timeframe}.items()
        if v is not None
    }
    try:
        return forward_slice(family=family, level=level, filters=filters)
    except AnalyticsError as exc:
        raise _fail(exc) from exc
