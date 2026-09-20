"""A3B3 AI provider *factory* dependencies.

Resolving these dependencies never constructs a Gemini client and never
makes a network request — each dependency simply returns the accepted
concrete provider *builder* function itself
(`app.explanations.gemini.build_gemini_provider` /
`app.chart_review.gemini.build_gemini_chart_vision_provider`), which is
only ever invoked later, by `ai_service.py`, after deterministic analysis
has already succeeded and the corresponding A1/A2 context has already
been built successfully. This is deliberate: an invalid symbol, an
invalid timeframe, a market-data failure, or A3A's own explanation-context
compatibility guard must all cause zero Gemini provider constructions and
zero Gemini API requests.
"""

from __future__ import annotations

from collections.abc import Callable

from app.chart_review.gemini import build_gemini_chart_vision_provider
from app.chart_review.provider import ChartVisionProvider
from app.explanations.gemini import build_gemini_provider
from app.explanations.provider import ExplanationProvider


def get_explanation_provider_factory() -> Callable[[], ExplanationProvider | None]:
    """Every A3B3 explanation test overrides this dependency — see
    `test_ai_boundaries.py`'s structural guard proving it is never left
    wired to the real builder for any request the focused suite makes."""
    return build_gemini_provider


def get_chart_vision_provider_factory() -> Callable[[], ChartVisionProvider | None]:
    """Every A3B3 chart-review test overrides this dependency — see
    `test_ai_boundaries.py`'s structural guard proving it is never left
    wired to the real builder for any request the focused suite makes."""
    return build_gemini_chart_vision_provider
