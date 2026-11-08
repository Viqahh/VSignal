"""A1A structured explanation core — shared enums, frozen versions, and the
provider-facing / final result models.

No numeric confidence, probability, or predicted-price field exists anywhere
in this module — Phase 4 has no calibrated probability, and this package
does not add one.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.ai_failures import AiProviderFailureReason

ANALYSIS_CONTEXT_VERSION = "analysis-context-v0.1"
EXPLANATION_CONTRACT_VERSION = "ai-explanation-v0.1"
EXPLANATION_SCHEMA_VERSION = "ai-explanation-schema-v0.1"
#: The legacy v1 prompt identity. FROZEN: stored v1 artifacts, their
#: schemas and their validators are attributed to this exact string.
EXPLANATION_PROMPT_VERSION = "decision-support-explanation-v0.1"

#: The CRYPTO_V3 surface sends a strictly larger constraint set
#: (``CRYPTO_V3_PROMPT_CONSTRAINTS``), so it cannot honestly claim the v1
#: identity: two different prompts would be attributable to one version.
#: Carried by both the provider request and the stored provenance, so a
#: stored explanation names the constraints it was actually generated
#: under. Bump only when those constraints change.
CRYPTO_V3_EXPLANATION_PROMPT_VERSION = "decision-support-explanation-crypto-v3-v0.2"


class ExplanationStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    GROUNDING_FAILURE = "GROUNDING_FAILURE"
    PROVIDER_ERROR = "PROVIDER_ERROR"


class RiskContextStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE_NO_REFERENCE_ENTRY = "UNAVAILABLE_NO_REFERENCE_ENTRY"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNAVAILABLE_STRATEGY = "UNAVAILABLE_STRATEGY"


class Fact(BaseModel):
    """One deterministic, catalog-allowlisted fact available to the provider.

    ``value`` is always a string; numeric facts are the decimal-string form of
    the underlying value so grounding checks can parse them uniformly.
    """

    model_config = {"frozen": True}

    fact_id: str
    category: str
    value: str
    unit: str | None = None


class EvidenceItem(BaseModel):
    model_config = {"frozen": True, "extra": "forbid"}

    statement: str
    #: Every evidentiary statement must cite at least one fact — an empty
    #: list is a schema-validation failure (`INVALID_RESPONSE`), not a
    #: grounding failure, so an ungrounded evidence item can never reach
    #: the grounding checker in the first place.
    fact_refs: tuple[str, ...] = Field(min_length=1)


class ProviderExplanationOutput(BaseModel):
    """Strict raw provider output schema.

    ``extra = forbid`` rejects any field beyond this frozen shape — a
    provider can never add ``confidence``/``probability``/``win_rate``/
    ``expected_profit``/``predicted_price``/new entry-stop-target values by
    smuggling them in as extra fields.
    """

    model_config = {"frozen": True, "extra": "forbid"}

    market_context: str
    why_technical_bias_exists: str
    supporting_evidence: tuple[EvidenceItem, ...]
    #: Must contain at least one item — the provider must explicitly state
    #: there is no material contradiction (itself grounded in a fact
    #: reference) rather than omitting the section. A synthetic
    #: contradiction fact is never invented on the provider's behalf.
    contradicting_evidence: tuple[EvidenceItem, ...] = Field(min_length=1)
    risk_invalidation: str
    what_would_change_interpretation: str
    limitations: tuple[str, ...] = ()

    def prose_fields(self) -> tuple[str, ...]:
        """Every free-text field a grounding/claims checker must scan."""
        fields: list[str] = [
            self.market_context,
            self.why_technical_bias_exists,
            self.risk_invalidation,
            self.what_would_change_interpretation,
        ]
        fields.extend(item.statement for item in self.supporting_evidence)
        fields.extend(item.statement for item in self.contradicting_evidence)
        fields.extend(self.limitations)
        return tuple(fields)


class ProviderResponse(BaseModel):
    """What a concrete ``ExplanationProvider`` returns for one attempt."""

    model_config = {"frozen": True}

    provider: str
    model: str
    output: dict[str, Any]
    token_usage: int | None = None


class ExplanationProvenance(BaseModel):
    """Deterministic identity/version metadata, present on every result —
    success or failure — never mutated, never partial."""

    model_config = {"frozen": True}

    context_version: str
    contract_version: str
    prompt_version: str
    schema_version: str

    symbol: str
    timeframe: str
    analysis_open_time: datetime
    market_data_as_of: datetime
    #: The authoritative market-data source (e.g. "BINANCE"), taken verbatim
    #: from the trusted `Candle.provider` — never restated or invented by
    #: the LLM. Distinct from `provider`/`model` on `ExplanationResult`,
    #: which identify the *explanation* provider, not the market-data source.
    market_data_provider: str

    technical_bias: str
    strategy_version: str
    feature_version: str
    risk_version: str | None
    risk_status: RiskContextStatus


class ExplanationResult(BaseModel):
    """The final, immutable explanation outcome for one status."""

    model_config = {"frozen": True}

    status: ExplanationStatus
    provenance: ExplanationProvenance

    # Populated only when status == AVAILABLE.
    sections: ProviderExplanationOutput | None = None
    provider: str | None = None
    model: str | None = None
    latency_ms: float | None = None
    token_usage: int | None = None

    # Populated only for a non-AVAILABLE status; never partial AI prose.
    failure_detail: str | None = None
    failure_code: AiProviderFailureReason | None = None
