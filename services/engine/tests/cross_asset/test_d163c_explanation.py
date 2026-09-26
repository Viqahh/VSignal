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
