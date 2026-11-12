"""Grounded Gemini explanation adapter for deterministic cross-asset analysis."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable

from pydantic import ValidationError

from app.explanations.claims import find_affirmative_match, validate_claims
from app.explanations.grounding import validate_fact_references, validate_numeric_grounding
from app.explanations.models import Fact, ProviderExplanationOutput, ProviderResponse
from app.explanations.observability import (
    ExplanationOutcome,
    log_explanation_outcome,
    provider_failure_outcome,
)
from app.explanations.prompt import ExplanationProviderRequest, build_provider_request
from app.explanations.provider import ExplanationProvider, ProviderError
from app.explanations.service import MAX_ATTEMPTS, TIMEOUT_SECONDS

from .runtime import CrossAssetAnalysis, CrossAssetExplanation, ExplanationStatus

#: Cross-Asset-only vocabulary, on top of the shared prohibited phrases:
#: this surface has no news facts, no probability model and no performance
#: record, so affirmatively raising any of these topics is unsupported.
#:
#: Matched through `find_affirmative_match`, not directly: these are bare
#: topic words, and the prompt asks the model for exactly the disclaimers
#: that contain them ("No news facts were supplied", "a score, not a
#: confidence or probability"). Rejecting those denials sent every
#: Cross-Asset explanation to the deterministic fallback with
#: `CLAIM_VALIDATION_FAILURE` even though the output was safe. An
#: affirmative use ("the win rate is high") is still rejected.
#:
#: Matched with `bare_noun_patterns=True`, because these are bare nouns:
#: a topic noun is as often denied by what follows it ("win rate is not
#: tracked", "accuracy and historical performance are not evaluated") as
#: by what precedes it, and the lookback-only policy alone rejected those
#: genuine disclaimers. That flag is what scopes both the extra bridge
#: verbs and the subject-position check to this list. The shared
#: affirmative-phrase list (`validate_claims`) and Chart Review do not
#: opt in and keep the main-branch backward policy unchanged —
#: "guaranteed profit" is not denied by its own predicate, nor by a
#: denial verb in front of it.
_UNSUPPORTED_CLAIM_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:news|berita|probability|probabilitas|confidence|win\s*rate"
        r"|accuracy|akurasi|historical\s+performance|kinerja\s+historis)\b",
        re.IGNORECASE,
    ),
)


def _facts(analysis: CrossAssetAnalysis) -> tuple[Fact, ...]:
    facts = [
        Fact(fact_id="instrument", category="identity", value=analysis.instrument),
        Fact(fact_id="asset_class", category="identity", value=analysis.asset_class.value),
        Fact(
            fact_id="timeframe_or_shape",
            category="identity",
            value=analysis.timeframe or analysis.data_shape.value,
        ),
        Fact(fact_id="direction", category="decision", value=analysis.direction.value),
        Fact(
            fact_id="signal_strength",
            category="decision",
            value=str(analysis.signal_strength),
        ),
        Fact(
            fact_id="strategy_used",
            category="decision",
            value=analysis.strategy_used.value,
        ),
        Fact(fact_id="market_state", category="market", value=analysis.market_state.value),
        Fact(fact_id="provider", category="provenance", value=analysis.provider),
        Fact(
            fact_id="latest_observation",
            category="provenance",
            value=analysis.latest_observation,
        ),
        Fact(fact_id="data_semantics", category="provenance", value=analysis.data_semantics),
    ]
    for index, item in enumerate(analysis.indicators):
        facts.extend(
            (
                Fact(
                    fact_id=f"indicator_{index}_name",
                    category="indicator",
                    value=item.indicator,
                ),
                Fact(
                    fact_id=f"indicator_{index}_value",
                    category="indicator",
                    value=str(item.value),
                ),
                Fact(
                    fact_id=f"indicator_{index}_bias",
                    category="indicator",
                    value=item.bias.value,
                ),
                Fact(
                    fact_id=f"indicator_{index}_score",
                    category="indicator",
                    value=str(item.score),
                ),
            )
        )
    for fact_id, value in (
        ("entry", analysis.entry),
        ("stop_loss", analysis.stop_loss),
        ("take_profit", analysis.take_profit),
    ):
        facts.append(
            Fact(
                fact_id=fact_id,
                category="risk",
                value=str(value) if value is not None else "NOT_AVAILABLE",
            )
        )
    return tuple(facts)


async def _safe_aclose(provider: object | None) -> None:
    if provider is None:
        return
    try:
        await provider.aclose()  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - cleanup cannot invalidate deterministic analysis
        pass


class CrossAssetExplanationService:
    def __init__(
        self,
        provider_factory: Callable[[], ExplanationProvider | None],
        *,
        timeout_seconds: float = TIMEOUT_SECONDS,
        max_attempts: int = MAX_ATTEMPTS,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0")
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self._provider_factory = provider_factory
        self._timeout_seconds = timeout_seconds
        self._max_attempts = max_attempts

    async def explain(self, analysis: CrossAssetAnalysis) -> CrossAssetAnalysis:
        try:
            provider = self._provider_factory()
        except Exception:  # noqa: BLE001 - provider construction is non-authoritative
            provider = None
        if provider is None:
            log_explanation_outcome("CROSS_ASSET", ExplanationOutcome.UNAVAILABLE)
            return analysis

        facts = _facts(analysis)
        request = build_provider_request(facts)
        try:
            response, failure_outcome = await self._generate(provider, request)
            if response is None:
                log_explanation_outcome(
                    "CROSS_ASSET", failure_outcome or ExplanationOutcome.PROVIDER_ERROR
                )
                return analysis
            try:
                sections = ProviderExplanationOutput.model_validate(response.output)
            except ValidationError:
                log_explanation_outcome(
                    "CROSS_ASSET", ExplanationOutcome.STRUCTURED_OUTPUT_INVALID
                )
                return analysis
            if not validate_fact_references(sections, frozenset(request.allowed_fact_ids)):
                log_explanation_outcome(
                    "CROSS_ASSET", ExplanationOutcome.FACT_REFERENCE_FAILURE
                )
                return analysis
            if not validate_numeric_grounding(sections, facts):
                log_explanation_outcome(
                    "CROSS_ASSET", ExplanationOutcome.NUMERIC_GROUNDING_FAILURE
                )
                return analysis
            if validate_claims(sections) is not None:
                log_explanation_outcome(
                    "CROSS_ASSET", ExplanationOutcome.CLAIM_VALIDATION_FAILURE
                )
                return analysis
            if any(
                find_affirmative_match(text, _UNSUPPORTED_CLAIM_PATTERNS, bare_noun_patterns=True)
                is not None
                for text in sections.prose_fields()
            ):
                log_explanation_outcome(
                    "CROSS_ASSET", ExplanationOutcome.CLAIM_VALIDATION_FAILURE
                )
                return analysis
            explanation = CrossAssetExplanation(
                status=ExplanationStatus.GENERATED,
                summary=sections.why_technical_bias_exists,
                points=(
                    sections.market_context,
                    *(item.statement for item in sections.supporting_evidence),
                    *(item.statement for item in sections.contradicting_evidence),
                    sections.risk_invalidation,
                    sections.what_would_change_interpretation,
                    *sections.limitations,
                ),
                sections=sections,
            )
            log_explanation_outcome("CROSS_ASSET", ExplanationOutcome.AVAILABLE)
            return analysis.model_copy(update={"explanation": explanation})
        except Exception:  # noqa: BLE001 - AI always degrades safely
            log_explanation_outcome("CROSS_ASSET", ExplanationOutcome.PROVIDER_ERROR)
            return analysis
        finally:
            await _safe_aclose(provider)

    async def _generate(
        self, provider: ExplanationProvider, request: ExplanationProviderRequest
    ) -> tuple[ProviderResponse | None, ExplanationOutcome | None]:
        failure_outcome = ExplanationOutcome.PROVIDER_ERROR
        for _attempt in range(self._max_attempts):
            try:
                return (
                    await asyncio.wait_for(
                        provider.generate(request), timeout=self._timeout_seconds
                    ),
                    None,
                )
            except TimeoutError:
                failure_outcome = ExplanationOutcome.PROVIDER_TIMEOUT
            except ProviderError as exc:
                failure_outcome = provider_failure_outcome(exc.reason)
                if not exc.retryable:
                    return None, failure_outcome
        return None, failure_outcome
