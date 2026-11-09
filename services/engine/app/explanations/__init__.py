"""VSignal A1A structured AI explanation core.

Provider-neutral explanation domain/service: a server-owned ``AnalysisContext``
is turned into an explicit, deterministic fact catalog, sent to an abstract
``ExplanationProvider``, and the raw output is mechanically validated for
schema conformance, fact-reference grounding, numeric grounding, and
unsupported-claim policy before ever being marked ``AVAILABLE``.

No concrete provider (Gemini/OpenAI/other) is implemented here — that is a
separately reviewed A1B slice. No public HTTP route exposes this package.
No module here imports from ``services/engine/research/``.
"""

from .context import AnalysisContext, ContextAlignmentError, RiskContext, build_analysis_context
from .facts import build_fact_catalog
from .models import (
    ANALYSIS_CONTEXT_VERSION,
    CRYPTO_V3_EXPLANATION_PROMPT_VERSION,
    EXPLANATION_CONTRACT_VERSION,
    EXPLANATION_PROMPT_VERSION,
    EXPLANATION_SCHEMA_VERSION,
    EvidenceItem,
    ExplanationProvenance,
    ExplanationResult,
    ExplanationStatus,
    Fact,
    ProviderExplanationOutput,
    ProviderResponse,
    RiskContextStatus,
)
from .prompt import ExplanationProviderRequest, build_provider_request
from .provider import ExplanationProvider, ProviderError
from .service import ExplanationService

__all__ = [
    "ANALYSIS_CONTEXT_VERSION",
    "EXPLANATION_CONTRACT_VERSION",
    "CRYPTO_V3_EXPLANATION_PROMPT_VERSION",
    "EXPLANATION_PROMPT_VERSION",
    "EXPLANATION_SCHEMA_VERSION",
    "AnalysisContext",
    "ContextAlignmentError",
    "EvidenceItem",
    "ExplanationProvenance",
    "ExplanationProvider",
    "ExplanationProviderRequest",
    "ExplanationResult",
    "ExplanationService",
    "ExplanationStatus",
    "Fact",
    "ProviderError",
    "ProviderExplanationOutput",
    "ProviderResponse",
    "RiskContext",
    "RiskContextStatus",
    "build_analysis_context",
    "build_fact_catalog",
    "build_provider_request",
]
