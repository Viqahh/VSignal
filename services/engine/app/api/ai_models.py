"""A3B3 public-only AI Explanation models.

`PublicExplanationResult` is a deliberately narrow, explicit allowlist of
the accepted A1 `ExplanationResult` — it can never carry `failure_detail`
(mechanically, because the field does not exist on this model) and is
never constructed via a denylist/`exclude=` projection of the internal
result, so a future new internal diagnostic field cannot silently become
public merely by being added to `ExplanationResult`.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, model_validator

from app.ai_failures import AiProviderFailureReason
from app.analysis.models import DecisionSupportAnalysis
from app.explanations.models import (
    ExplanationProvenance,
    ExplanationResult,
    ExplanationStatus,
    ProviderExplanationOutput,
)
from app.multi_strategy.analysis import DecisionSupportAnalysisV3


class ExplanationReasonCode(StrEnum):
    """API-layer stable reason codes, distinct from (but derived from)
    the accepted A1 `ExplanationStatus`. `CONTEXT_UNAVAILABLE` has no A1
    equivalent — it is A3B3's own code for the case where A3A's
    `build_analysis_context()` itself refused to build a context at all,
    so `ExplanationService.explain()` was never even called."""

    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    CONTEXT_UNAVAILABLE = "CONTEXT_UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    GROUNDING_FAILURE = "GROUNDING_FAILURE"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    TRANSIENT = "TRANSIENT"
    AUTH_CONFIG = "AUTH_CONFIG"


#: `ExplanationService` only ever produces `ExplanationStatus.UNAVAILABLE`
#: when its own provider is `None` — never for any other reason — so this
#: mapping is exact, not a guess.
_REASON_CODE_BY_STATUS: dict[ExplanationStatus, ExplanationReasonCode] = {
    ExplanationStatus.UNAVAILABLE: ExplanationReasonCode.PROVIDER_UNAVAILABLE,
    ExplanationStatus.TIMEOUT: ExplanationReasonCode.TIMEOUT,
    ExplanationStatus.INVALID_RESPONSE: ExplanationReasonCode.INVALID_RESPONSE,
    ExplanationStatus.GROUNDING_FAILURE: ExplanationReasonCode.GROUNDING_FAILURE,
    ExplanationStatus.PROVIDER_ERROR: ExplanationReasonCode.PROVIDER_ERROR,
}


class PublicExplanationResult(BaseModel):
    """The only AI Explanation shape ever returned to a public client.
    Never `ExplanationResult` itself. No `failure_detail` field exists on
    this model at all — not merely omitted at construction time."""

    model_config = {"frozen": True, "extra": "forbid"}

    status: ExplanationStatus
    reason_code: ExplanationReasonCode | None = None
    provenance: ExplanationProvenance | None = None

    # Populated only when status == AVAILABLE.
    sections: ProviderExplanationOutput | None = None
    provider: str | None = None
    model: str | None = None
    latency_ms: float | None = None
    token_usage: int | None = None

    @model_validator(mode="after")
    def _status_invariants(self) -> PublicExplanationResult:
        if self.status is ExplanationStatus.AVAILABLE:
            if self.reason_code is not None:
                raise ValueError("an AVAILABLE result must not carry a reason_code")
            if self.sections is None:
                raise ValueError("an AVAILABLE result must carry sections")
            if self.provenance is None:
                raise ValueError("an AVAILABLE result must carry provenance")
        else:
            if self.reason_code is None:
                raise ValueError("a non-AVAILABLE result must carry a reason_code")
            if self.sections is not None:
                raise ValueError("a non-AVAILABLE result must not carry sections")
            if self.provider is not None or self.model is not None:
                raise ValueError("a non-AVAILABLE result must not carry provider/model")
        if (
            self.reason_code is ExplanationReasonCode.CONTEXT_UNAVAILABLE
            and self.status is not ExplanationStatus.UNAVAILABLE
        ):
            raise ValueError("CONTEXT_UNAVAILABLE requires status UNAVAILABLE")
        return self


class ExplanationHttpResponse(BaseModel):
    """The public A3B3 Explanation endpoint response: the deterministic
    A3A analysis the explanation was actually grounded against, plus a
    separate, safe AI Explanation object. Never merges the two."""

    model_config = {"frozen": True, "extra": "forbid"}

    analysis: DecisionSupportAnalysis
    ai_explanation: PublicExplanationResult


class ExplanationV3HttpResponse(BaseModel):
    """Exact v3 deterministic artifact plus its non-authoritative explanation."""

    model_config = {"frozen": True, "extra": "forbid"}

    analysis: DecisionSupportAnalysisV3
    ai_explanation: PublicExplanationResult


def context_unavailable_result() -> PublicExplanationResult:
    """The fixed `PublicExplanationResult` used whenever A3A's own
    `build_analysis_context()` refuses to build a context at all (see
    `ExplanationContextUnrepresentableRiskStateError`). No provider is
    ever constructed or called for this branch."""
    return PublicExplanationResult(
        status=ExplanationStatus.UNAVAILABLE,
        reason_code=ExplanationReasonCode.CONTEXT_UNAVAILABLE,
        provenance=None,
        sections=None,
    )


def map_internal_explanation_allowlist(internal: ExplanationResult) -> PublicExplanationResult:
    """Construct the public result field-by-field from an explicit
    allowlist — never `internal.model_dump(exclude={"failure_detail"})`
    or any other denylist projection, so a future new internal diagnostic
    field added to `ExplanationResult` cannot silently become public."""
    if internal.status is ExplanationStatus.AVAILABLE:
        return PublicExplanationResult(
            status=ExplanationStatus.AVAILABLE,
            reason_code=None,
            provenance=internal.provenance,
            sections=internal.sections,
            provider=internal.provider,
            model=internal.model,
            latency_ms=internal.latency_ms,
            token_usage=internal.token_usage,
        )
    reason_code = _REASON_CODE_BY_STATUS[internal.status]
    if internal.failure_code is not None:
        reason_code = {
            AiProviderFailureReason.RATE_LIMITED: ExplanationReasonCode.RATE_LIMITED,
            AiProviderFailureReason.TIMEOUT: ExplanationReasonCode.TIMEOUT,
            AiProviderFailureReason.AUTH_CONFIG: ExplanationReasonCode.AUTH_CONFIG,
            AiProviderFailureReason.TRANSIENT: ExplanationReasonCode.TRANSIENT,
            AiProviderFailureReason.PROVIDER_ERROR: ExplanationReasonCode.PROVIDER_ERROR,
        }[internal.failure_code]
    return PublicExplanationResult(
        status=internal.status,
        reason_code=reason_code,
        provenance=internal.provenance,
        sections=None,
        provider=None,
        model=None,
        latency_ms=None,
        token_usage=None,
    )
