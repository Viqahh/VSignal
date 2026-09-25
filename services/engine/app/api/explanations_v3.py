"""D165 public AI Explanation boundary for crypto Signal AI v3."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.history.signing import sign_artifact
from app.multi_strategy.news import NewsService
from app.reference_quotes import ReferenceQuoteService
from app.trading_modes.acquisition import TradingModeMarketDataService

from .ai_dependencies import get_explanation_provider_factory
from .ai_models import ExplanationV3HttpResponse
from .ai_service import ExplanationV3HttpService
from .analysis_v3 import get_clock, get_market_data_service, get_news_service, get_quote_service
from .analysis_v3_service import AnalysisV3HttpService
from .errors import deterministic_analysis_http_exception

router = APIRouter(prefix="/api/v3/explanations", tags=["explanations-v3"])


def get_explanation_v3_http_service(
    market_data_service: Annotated[TradingModeMarketDataService, Depends(get_market_data_service)],
    news_service: Annotated[NewsService, Depends(get_news_service)],
    quote_service: Annotated[ReferenceQuoteService, Depends(get_quote_service)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
    provider_factory: Annotated[Callable, Depends(get_explanation_provider_factory)],
) -> ExplanationV3HttpService:
    analysis_service = AnalysisV3HttpService(
        market_data_service,
        news_service,
        quote_service,
        clock=clock,
    )
    return ExplanationV3HttpService(analysis_service, provider_factory)


@router.post("/{symbol}", response_model=ExplanationV3HttpResponse)
async def post_explanation_v3(
    symbol: str,
    timeframe: str,
    trading_style: str,
    strategy_family: str,
    response: Response,
    service: Annotated[ExplanationV3HttpService, Depends(get_explanation_v3_http_service)],
) -> ExplanationV3HttpResponse:
    try:
        result = await service.explain(
            symbol=symbol,
            timeframe=timeframe,
            trading_style=trading_style,
            strategy_family=strategy_family,
        )
    except Exception as exc:
        raise deterministic_analysis_http_exception(exc) from exc

    token = sign_artifact("ANALYSIS_V3", result.analysis)
    if token is not None:
        response.headers["X-VSignal-History-Capture"] = token
    return result
