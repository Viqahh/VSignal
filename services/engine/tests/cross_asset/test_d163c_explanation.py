from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.api.cross_asset_analysis_service import CrossAssetAnalysisService
from app.cross_asset.explanation import CrossAssetExplanationService
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.cross_asset.runtime import CrossAssetAnalysis
from app.explanations.models import ProviderResponse
from app.explanations.provider import ProviderError
from app.history.models import HistoryArtifactType, validate_artifact
from app.history.signing import canonicalize_artifact

NOW = datetime(2026, 9, 23, 12, tzinfo=UTC)


def _candles() -> tuple[CrossAssetCandle, ...]:
    start = NOW - timedelta(minutes=15 * 61)
    return tuple(
        CrossAssetCandle(
            provider=CrossAssetProviderId.TWELVE_DATA,
            instrument="EURUSD",
            asset_class="FOREX",
            timeframe="M15",
            open_time=start + timedelta(minutes=15 * index),
            open=Decimal("1.10") + Decimal("0.001") * index,
            high=Decimal("1.103") + Decimal("0.001") * index,
            low=Decimal("1.099") + Decimal("0.001") * index,
            close=Decimal("1.102") + Decimal("0.001") * index,
            volume=None,
            is_closed=True,
        )
        for index in range(60)
    )


class Gateway:
    def fetch(self, *_args, **_kwargs):
        return _candles()


def _analysis():
    return CrossAssetAnalysisService(Gateway(), clock=lambda: NOW).analyze(
        instrument="EURUSD",
        timeframe="M15",
        style="DAY_TRADE",
        strategy="TREND_FOLLOWING",
    )


def _output() -> dict[str, object]:
    return {
        "market_context": "The supplied market state is TRENDING_UP.",
        "why_technical_bias_exists": "The deterministic direction is BUY.",
        "supporting_evidence": [
            {"statement": "The indicator bias is BULLISH.", "fact_refs": ["indicator_0_bias"]}
        ],
        "contradicting_evidence": [
            {
                "statement": "No supplied contradiction changes the direction.",
                "fact_refs": ["direction"],
            }
        ],
        "risk_invalidation": "Use only the supplied stop loss.",
        "what_would_change_interpretation": "A different deterministic direction would change it.",
        "limitations": ["This explains only supplied technical facts."],
    }


class Provider:
    def __init__(self, output: dict[str, object] | None = None, error: Exception | None = None):
        self.output = output or _output()
        self.error = error
        self.closed = 0
        self.calls = 0

    async def generate(self, _request):
        self.calls += 1
        if self.error:
            raise self.error
        return ProviderResponse(provider="GEMINI", model="test", output=self.output)

    async def aclose(self):
        self.closed += 1


def test_validated_explanation_changes_only_explanation() -> None:
    baseline = _analysis()
    provider = Provider()
    result = asyncio.run(CrossAssetExplanationService(lambda: provider).explain(baseline))
    assert result.explanation.status == "GENERATED"
    assert result.explanation.summary == "The deterministic direction is BUY."
    assert result.explanation.sections is not None
    assert result.explanation.sections.model_dump(mode="json") == _output()
    assert result.model_copy(update={"explanation": baseline.explanation}) == baseline
    assert provider.calls == 1
    assert provider.closed == 1


def test_legacy_explanation_without_sections_round_trips_without_shape_change() -> None:
    old_payload = _analysis().model_dump(mode="json")
    assert "sections" not in old_payload["explanation"]

    restored = validate_artifact(HistoryArtifactType.CROSS_ASSET_ANALYSIS, old_payload)

    assert isinstance(restored, CrossAssetAnalysis)
    assert restored.explanation.sections is None
    assert restored.model_dump(mode="json") == old_payload
    assert canonicalize_artifact(restored) == json.dumps(
        old_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def test_no_provider_keeps_deterministic_fallback_provider_free() -> None:
    baseline = _analysis()

    result = asyncio.run(CrossAssetExplanationService(lambda: None).explain(baseline))

    assert result == baseline
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


@pytest.mark.parametrize(
    "provider,timeout",
    [
        (Provider(error=ProviderError("down", retryable=False)), 1.0),
        (Provider(output={"market_context": "malformed"}), 1.0),
        (Provider(output={**_output(), "market_context": "Invented level 999."}), 1.0),
    ],
)
def test_provider_failure_malformed_and_ungrounded_content_fall_back(
    provider: Provider, timeout: float
) -> None:
    baseline = _analysis()
    result = asyncio.run(
        CrossAssetExplanationService(
            lambda: provider, timeout_seconds=timeout, max_attempts=1
        ).explain(baseline)
    )
    assert result == baseline
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"


def test_cross_asset_observability_surface_and_category_remain_unchanged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    baseline = _analysis()
    output = _output()
    output["supporting_evidence"][0]["fact_refs"] = ["unknown.private.fact"]

    with caplog.at_level(logging.INFO, logger="vsignal.ai_explanation"):
        result = asyncio.run(
            CrossAssetExplanationService(lambda: Provider(output=output)).explain(baseline)
        )

    assert result == baseline
    assert caplog.records[-1].getMessage() == (
        "ai_explanation_outcome surface=CROSS_ASSET outcome=FACT_REFERENCE_FAILURE"
    )


def test_timeout_falls_back_without_changing_levels() -> None:
    class SlowProvider(Provider):
        async def generate(self, _request):
            await asyncio.sleep(0.05)
            return ProviderResponse(provider="GEMINI", model="test", output=_output())

    baseline = _analysis()
    result = asyncio.run(
        CrossAssetExplanationService(
            lambda: SlowProvider(), timeout_seconds=0.001, max_attempts=1
        ).explain(baseline)
    )
    assert result.direction == baseline.direction
    assert (result.entry, result.stop_loss, result.take_profit) == (
        baseline.entry,
        baseline.stop_loss,
        baseline.take_profit,
    )
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"


# --- claim validation: denials are not affirmative claims ---------------


def _with_prose(**overrides) -> dict[str, object]:
    output = _output()
    output.update(overrides)
    return output


def _explain(output: dict[str, object]):
    return asyncio.run(CrossAssetExplanationService(lambda: Provider(output)).explain(_analysis()))


@pytest.mark.parametrize(
    "limitation",
    [
        "No news facts were supplied.",
        "Signal strength is a score, not a confidence or probability.",
        "This is not a measure of accuracy and makes no historical performance claim.",
        "The supplied facts do not establish a win rate.",
        "Tidak ada berita yang disediakan.",
    ],
)
def test_safe_disclaimers_are_not_rejected_as_unsupported_claims(limitation: str) -> None:
    """Production regression: the Cross-Asset vocabulary is bare topic
    words, and the prompt asks for exactly the disclaimers that contain
    them. Rejecting those denials sent every Cross-Asset explanation to
    the deterministic fallback with CLAIM_VALIDATION_FAILURE although the
    output was safe."""
    result = _explain(_with_prose(limitations=[limitation]))
    assert result.explanation.status == "GENERATED"
    assert result.explanation.sections is not None


@pytest.mark.parametrize(
    "prose",
    [
        "The win rate is high.",
        "Recent news confirms the move.",
        "This reflects the model's confidence.",
        "Historical performance supports the direction.",
        "Akurasi sinyal ini tinggi.",
    ],
)
def test_affirmative_unsupported_claims_still_fail_closed(prose: str) -> None:
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


def test_a_denial_does_not_license_a_later_affirmative_claim() -> None:
    """The negation lookback is short and local by design: a denial early
    in a field must not excuse an affirmative claim further along it."""
    result = _explain(
        _with_prose(
            market_context="This is not a probability statement. The supplied win rate is high."
        )
    )
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"


def test_the_shared_prohibited_phrases_still_apply_to_cross_asset() -> None:
    """The surface-specific vocabulary is additive: `validate_claims` is
    still the first gate, and this correction does not widen it."""
    result = _explain(_with_prose(risk_invalidation="This is a guaranteed profit."))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"


def test_grounding_and_fact_references_still_gate_before_claims() -> None:
    """Fail-closed ordering is unchanged: an ungrounded number is
    rejected whatever the claim validators say."""
    result = _explain(_with_prose(market_context="The supplied close is 9.9999."))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


@pytest.mark.parametrize(
    "prose",
    [
        "No news; the win rate is high.",
        "Not financial advice; confidence is high.",
        "No caveat; win rate is high.",
        "No news, the win rate is high.",
        "Tidak ada berita; akurasi tinggi.",
    ],
)
def test_a_disclaimer_in_another_clause_does_not_excuse_a_claim(prose: str) -> None:
    """Proximity is not scope. A denial ends at its clause boundary, so a
    disclaimer worn as a prefix cannot smuggle an affirmative claim past
    the validator."""
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


@pytest.mark.parametrize(
    "prose",
    [
        "No news and the win rate is high.",
        "Not financial advice but confidence is high.",
        "No news although the win rate is high.",
        "Tidak ada berita tetapi akurasi sinyal tinggi.",
        "Bukan nasihat keuangan dan akurasi tinggi.",
    ],
)
def test_a_denial_does_not_leak_across_a_conjunction(prose: str) -> None:
    """A conjunction starts a new assertion, so the denial before it does
    not cover the claim after it."""
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


@pytest.mark.parametrize(
    "limitation",
    [
        "This is not a measure of accuracy and makes no historical performance claim.",
        "Not a prediction, no win rate implied.",
        "Signal strength is a score, not a confidence or probability.",
        "Ini bukan ukuran akurasi.",
    ],
)
def test_denials_spanning_their_own_claim_are_still_accepted(limitation: str) -> None:
    """Each claim here carries its own negation, including the one after
    the `and`. Tightening the scope must not reject these."""
    result = _explain(_with_prose(limitations=[limitation]))
    assert result.explanation.status == "GENERATED"


@pytest.mark.parametrize(
    "prose",
    [
        "No news plus the win rate is high.",
        "No news because the win rate is high.",
        "No news so the win rate is high.",
        "Tidak ada berita sehingga akurasi sinyal tinggi.",
        "No news probability is high.",
    ],
)
def test_a_denial_reaches_only_the_claim_it_denies(prose: str) -> None:
    """The denial policy is a closed set of bridge words, not a distance.
    Any other word between the negation and the claim — a conjunction, a
    preposition, a verb outside the set — leaves the claim affirmative,
    and an ambiguous run-on is rejected rather than excused."""
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


@pytest.mark.parametrize(
    "limitation",
    [
        "The supplied facts do not establish a win rate.",
        "No news facts were supplied.",
        "No probability of profit is implied.",
        "Tidak ada berita yang disediakan.",
    ],
)
def test_recognised_denial_constructions_are_accepted(limitation: str) -> None:
    """A negation linked to its claim by an article, a copula or a single
    verb of denial is a denial, in English and Indonesian."""
    result = _explain(_with_prose(limitations=[limitation]))
    assert result.explanation.status == "GENERATED"


@pytest.mark.parametrize(
    "prose",
    [
        "No news or confidence is high.",
        "No news or win rate is high.",
        "Tidak ada berita atau akurasi sinyal tinggi.",
    ],
)
def test_an_or_chain_does_not_excuse_an_asserted_claim(prose: str) -> None:
    """`or` carries a denial over a list of claim terms, not over a new
    assertion about the last one."""
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


@pytest.mark.parametrize(
    "limitation",
    [
        "Signal strength is a score, not a confidence or probability.",
        "This is not a confidence or a win rate.",
    ],
)
def test_an_or_chain_that_closes_its_clause_is_still_a_denial(limitation: str) -> None:
    result = _explain(_with_prose(limitations=[limitation]))
    assert result.explanation.status == "GENERATED"


@pytest.mark.parametrize(
    "prose",
    [
        "No news or confidence: high.",
        "No news or confidence; high.",
        "No news or win rate: 70 percent.",
    ],
)
def test_a_chained_denial_ends_only_at_a_sentence_terminator(prose: str) -> None:
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


@pytest.mark.parametrize(
    "limitation",
    [
        "The supplied facts do not establish profitability or historical performance.",
        "Signal strength is a score; neither is a probability nor a confidence.",
    ],
)
def test_denials_recorded_from_live_output_are_accepted(limitation: str) -> None:
    """Both shapes came out of Phase 3 live output and were sending safe
    explanations to the deterministic fallback."""
    result = _explain(_with_prose(limitations=[limitation]))
    assert result.explanation.status == "GENERATED"


@pytest.mark.parametrize(
    "limitation",
    [
        # Denied by the predicate that follows the term (subject position),
        # which a lookback-only policy cannot see at all.
        "Win rate is not tracked by this system.",
        "Confidence is not expressed as a number.",
        "Probability is never estimated by the rule engine.",
        "Accuracy and historical performance are not evaluated here.",
        "News flow is not considered because no news facts were supplied.",
        # Denied by a preceding negation reaching the term through a denial
        # verb the original bridge set omitted.
        "This explanation does not include news analysis.",
        "Signal strength does not represent a probability.",
        "The score does not reflect historical performance.",
        "This analysis does not consider news.",
        "The engine does not evaluate accuracy.",
    ],
)
def test_a_denial_after_the_term_is_accepted(limitation: str) -> None:
    """The Cross-Asset vocabulary is bare topic nouns, and a bare noun is
    as often denied by what follows it as by what precedes it. With only
    the lookback policy, every shape here failed closed as
    CLAIM_VALIDATION_FAILURE even though the prompt asks for exactly
    these disclaimers — which is why one request returned AVAILABLE and
    another did not, on the same surface and the same provider."""
    result = _explain(_with_prose(limitations=[limitation]))
    assert result.explanation.status == "GENERATED"
    assert result.explanation.sections is not None


@pytest.mark.parametrize(
    "prose",
    [
        # A clause boundary ends the subject-denial search, so a negation
        # in the next clause never licenses the term.
        "No news; the win rate is high.",
        "No news, the win rate is high.",
        "The win rate is high and not disclosed elsewhere.",
        "Accuracy is around 70 percent, not that it is guaranteed.",
        # An affirmative predicate stays affirmative.
        "The supplied win rate is high.",
        "Historical performance supports this setup.",
        "Confidence is strong on this instrument.",
    ],
)
def test_a_subject_position_denial_does_not_cross_its_clause(prose: str) -> None:
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


def test_subject_denial_is_not_applied_to_the_shared_phrase_list() -> None:
    """`validate_claims` runs without `bare_noun_patterns`: a multiword
    affirmative phrase is not denied by its own predicate, so widening it
    there would accept "guaranteed profit is likely". The shared
    surfaces' full boundary is proved in
    `tests/test_ai_claim_denial_scope.py`."""
    result = _explain(_with_prose(risk_invalidation="Guaranteed profit is not unusual here."))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"


@pytest.mark.parametrize(
    "limitation",
    [
        "Win rate is not provided.",
        "Confidence is not available.",
        "Probability is not calculated by the deterministic engine.",
        "Accuracy is not measured on this surface.",
        "Historical performance is not recorded.",
        "Win rate is not yet tracked.",
        "Confidence is not currently available.",
        "Akurasi tidak tersedia.",
        "Probabilitas tidak dihitung.",
    ],
)
def test_a_factual_absence_disclaimer_is_accepted(limitation: str) -> None:
    """The only subject-position shape that denies a bare topic noun is
    one saying the term is absent - not provided, not tracked, not
    calculated, not available."""
    result = _explain(_with_prose(limitations=[limitation]))
    assert result.explanation.status == "GENERATED"
    assert result.explanation.sections is not None


@pytest.mark.parametrize(
    "prose",
    [
        # A negated value or quality asserts an assessment of the very
        # thing this surface has no basis for. "Confidence is not low"
        # claims a confidence as surely as "confidence is high" does.
        "Confidence is not low.",
        "Win rate is not low.",
        "Accuracy is not poor.",
        "Confidence is not weak.",
        "Probability is not small.",
        "Win rate is not below average.",
        "Accuracy is not 70 percent.",
        "Historical performance is not bad.",
        "Confidence is not negligible.",
        "Win rate is not unimpressive.",
        # An unlisted predicate is not a recognised absence denial and
        # fails closed rather than being guessed at.
        "Win rate is not something we publish.",
    ],
)
def test_a_negated_value_is_not_a_denial(prose: str) -> None:
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


@pytest.mark.parametrize(
    "prose",
    [
        # A contrast re-asserts what the denial appeared to withdraw, and
        # this policy cannot judge what the contrasting clause says.
        "Win rate is not tracked but is high.",
        "Confidence is not available, although it is strong.",
        "Accuracy is not measured, however the setup looks reliable.",
        "Historical performance is not recorded though it is favourable.",
    ],
)
def test_an_absence_denial_followed_by_a_contrast_fails_closed(prose: str) -> None:
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
    assert result.explanation.sections is None


@pytest.mark.parametrize(
    "prose",
    [
        "No historical performance or accuracy is claimed.",
        "No news or probability facts were supplied.",
        "This is not a confidence or a win rate figure.",
        "No attempt is made to compute a win rate.",
    ],
)
def test_the_chained_denial_safeguard_is_unchanged(prose: str) -> None:
    """These four are safe prose that still fails closed. Narrowing the
    subject-position check must not have quietly accepted them: the
    chained-denial end rule and the bridge-word ceiling are untouched,
    and loosening either needs its own demonstrably safe correction."""
    result = _explain(_with_prose(market_context=prose))
    assert result.explanation.status == "DETERMINISTIC_FALLBACK"
