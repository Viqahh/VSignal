"""A2C — `chart-reading-schema-v0.2` structured interpretation.

Three properties are pinned here, in order of how much they matter:

1. **v0.1 compatibility.** A stored v0.1 reading still validates, still
   reconciles identically, and still replays through the History artifact
   model. v0.2 is additive or it is a migration, and A2C authorizes no
   migration.
2. **Grounding is mechanical.** An interpretation claim with no visible
   evidence is a validation failure contained as `INVALID_RESPONSE`, not
   a rendered claim — the prompt asks, the schema enforces.
3. **No likelihood, no authority, no recommendation.** No numeric
   likelihood field exists anywhere in the contract, every interpretation
   block stays `authoritative=False`, and reconciliation never reads one.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.chart_review.claims import validate_chart_reading_claims
from app.chart_review.models import (
    CHART_READING_SCHEMA_VERSION,
    CHART_RECONCILIATION_VERSION,
    CHART_REVIEW_CONTRACT_VERSION,
    CHART_REVIEW_PROMPT_VERSION,
    MAX_INDICATOR_READINGS,
    MAX_LEVEL_ZONES,
    SUPPORTED_CHART_READING_SCHEMA_VERSIONS,
    ChartReading,
    ChartReviewStatus,
    LevelInteraction,
    LevelKind,
    MomentumState,
    ScenarioBias,
    StructurePhase,
    TrendDirection,
)
from app.chart_review.reconciliation import reconcile
from app.chart_review.service import ChartReviewService

from .conftest import (
    FakeChartVisionResource,
    make_context,
    make_image_payload,
    make_provider_response,
    readable_reading_payload,
    run,
)

# The exact v0.1 wire payload, written out literally rather than built
# from the current model, so a future field becoming required breaks this
# test instead of silently rewriting the historical shape.
V0_1_READING = {
    "readable": True,
    "visible_symbol": {"value": "BTCUSDT", "source": "IMAGE_EXTRACTION", "authoritative": False},
    "visible_timeframe": {"value": "H1", "source": "IMAGE_EXTRACTION", "authoritative": False},
    "visible_timestamp": None,
    "visible_current_price": {
        "value": "100.5",
        "source": "IMAGE_EXTRACTION",
        "authoritative": False,
    },
    "visible_price_levels": [],
    "trend_structure": {
        "value": "higher lows",
        "source": "IMAGE_EXTRACTION",
        "authoritative": False,
    },
    "support_candidates": [],
    "resistance_candidates": [],
    "visible_indicators": [],
    "annotations": [],
    "limitations": [],
}


def structure(**overrides):
    data = {
        "trend_direction": "UPTREND",
        "swing_sequence": ["HIGHER_LOW", "HIGHER_HIGH"],
        "phase": "BREAKOUT",
        "momentum": "EXPANDING",
        "evidence": ["two rising swing lows left of centre"],
    }
    data.update(overrides)
    return {"value": data}


def zone(**overrides):
    data = {
        "kind": "SUPPORT",
        "lower": "99.0",
        "upper": "99.8",
        "evidence": ["horizontal line drawn across two prior lows"],
        "interactions": ["RETEST"],
        "invalidation": "candle close below the zone",
    }
    data.update(overrides)
    return {"value": data}


def indicator(**overrides):
    data = {"name": "RSI(14)", "reading": "58", "interpretation": "above the midline"}
    data.update(overrides)
    return {"value": data}


def scenario(**overrides):
    data = {
        "bias": "BULLISH",
        "evidence": ["price holding above the drawn support"],
        "trigger": "break above the marked swing high",
        "confirmation": "a close above it on the next candle",
        "invalidation": "a close back under the support zone",
    }
    data.update(overrides)
    return {"value": data}


def full_v0_2_payload(**overrides):
    payload = readable_reading_payload(
        market_structure=structure(),
        level_zones=[zone()],
        indicator_readings=[indicator()],
        conditional_scenarios=[scenario(), scenario(bias="BEARISH")],
    )
    payload.update(overrides)
    return payload


# --- 1. versioning + v0.1 compatibility ----------------------------------


def test_version_triple_bumped_and_reconciliation_untouched():
    assert CHART_READING_SCHEMA_VERSION == "chart-reading-schema-v0.2"
    assert CHART_REVIEW_CONTRACT_VERSION == "chart-review-v0.2"
    assert CHART_REVIEW_PROMPT_VERSION == "chart-review-prompt-v0.3"
    # A2C adds interpretation and changes no comparison rule.
    assert CHART_RECONCILIATION_VERSION == "chart-reconciliation-v0.2"
    assert SUPPORTED_CHART_READING_SCHEMA_VERSIONS == (
        "chart-reading-schema-v0.1",
        "chart-reading-schema-v0.2",
    )


def test_v0_1_payload_still_validates_with_absent_interpretation():
    reading = ChartReading.model_validate(V0_1_READING)
    assert reading.market_structure is None
    assert reading.level_zones == ()
    assert reading.indicator_readings == ()
    assert reading.conditional_scenarios == ()


def test_v0_1_payload_reconciles_identically():
    """The v0.2 fields are invisible to reconciliation, so a stored v0.1
    reading must produce the byte-identical outcome it always did."""
    context = make_context()
    v0_1 = reconcile(context, ChartReading.model_validate(V0_1_READING))
    # The same reading with empty interpretation blocks explicitly set.
    explicit = dict(V0_1_READING)
    explicit.update(
        market_structure=None,
        level_zones=[],
        indicator_readings=[],
        conditional_scenarios=[],
    )
    assert reconcile(context, ChartReading.model_validate(explicit)) == v0_1


def test_interpretation_does_not_change_reconciliation_outcome():
    """Adding a full interpretation block to an otherwise identical
    reading must not move the classification: reconciliation compares
    symbol/timeframe/timestamp/price only."""
    context = make_context()
    plain = reconcile(context, ChartReading.model_validate(readable_reading_payload()))
    interpreted = reconcile(context, ChartReading.model_validate(full_v0_2_payload()))
    assert interpreted.classification is plain.classification
    assert interpreted.warnings == plain.warnings


def test_history_artifact_replays_a_v0_1_chart_review_result():
    """A persisted v0.1 `ChartReviewResult` payload still validates
    through the History artifact model it is replayed with."""
    from app.history.models import _ARTIFACT_MODEL_BY_TYPE, HistoryArtifactType

    service = ChartReviewService(
        FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    )
    result = run(service.review(make_context(), make_image_payload()))
    stored = result.model_dump(mode="json")
    # Simulate a row written before A2C existed.
    del stored["ai_chart_reading"]["reading"]["market_structure"]
    del stored["ai_chart_reading"]["reading"]["level_zones"]
    del stored["ai_chart_reading"]["reading"]["indicator_readings"]
    del stored["ai_chart_reading"]["reading"]["conditional_scenarios"]

    model_cls = _ARTIFACT_MODEL_BY_TYPE[HistoryArtifactType.CHART_REVIEW]
    replayed = model_cls.model_validate(stored)
    assert replayed.status is ChartReviewStatus.AVAILABLE
    assert replayed.ai_chart_reading.reading.market_structure is None
    assert replayed.classification == result.classification


# --- 2. grounding is mechanical ------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"market_structure": structure(evidence=[])}, id="structure-no-evidence"),
        pytest.param(
            {"market_structure": structure(evidence=["   "])}, id="structure-blank-evidence"
        ),
        pytest.param({"level_zones": [zone(evidence=[])]}, id="zone-no-evidence"),
        pytest.param({"conditional_scenarios": [scenario(evidence=[])]}, id="scenario-no-evidence"),
    ],
)
def test_definite_claim_without_evidence_is_rejected(payload):
    with pytest.raises(ValidationError):
        ChartReading.model_validate(readable_reading_payload(**payload))


def test_unclear_structure_needs_no_evidence():
    """An honest "I could not tell" must remain expressible — otherwise
    the grounding rule would push a model toward inventing a direction."""
    reading = ChartReading.model_validate(
        readable_reading_payload(
            market_structure=structure(
                trend_direction="UNCLEAR",
                swing_sequence=[],
                phase="NOT_VISIBLE",
                momentum="NOT_VISIBLE",
                evidence=[],
            )
        )
    )
    assert reading.market_structure.value.trend_direction is TrendDirection.UNCLEAR
    assert reading.market_structure.value.phase is StructurePhase.NOT_VISIBLE
    assert reading.market_structure.value.momentum is MomentumState.NOT_VISIBLE


def test_indicator_interpretation_requires_a_legible_reading():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(
                indicator_readings=[indicator(reading=None, interpretation="overbought")]
            )
        )


def test_indicator_named_but_unreadable_is_still_reportable():
    reading = ChartReading.model_validate(
        readable_reading_payload(indicator_readings=[indicator(reading=None, interpretation=None)])
    )
    assert reading.indicator_readings[0].value.name == "RSI(14)"
    assert reading.indicator_readings[0].value.reading is None


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"trigger": "   "}, id="blank-trigger"),
        pytest.param({"invalidation": "   "}, id="blank-invalidation"),
    ],
)
def test_scenario_needs_both_trigger_and_invalidation(overrides):
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(conditional_scenarios=[scenario(**overrides)])
        )


def test_zone_upper_below_lower_is_rejected():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(level_zones=[zone(lower="100", upper="99")])
        )


def test_single_line_level_needs_no_upper_bound():
    """A drawn horizontal line has no band; inventing one would invent a
    boundary the chart does not show."""
    reading = ChartReading.model_validate(readable_reading_payload(level_zones=[zone(upper=None)]))
    assert reading.level_zones[0].value.upper is None
    assert reading.level_zones[0].value.kind is LevelKind.SUPPORT
    assert reading.level_zones[0].value.interactions == (LevelInteraction.RETEST,)


# --- 3. no likelihood, no authority, no recommendation -------------------


def test_no_interpretation_field_accepts_a_numeric_likelihood():
    """`extra="forbid"` must reject a smuggled likelihood on every new
    block, not merely on `ChartReading` itself."""
    for field, item in (
        ("market_structure", structure(confidence=0.9)),
        ("level_zones", [zone(probability=0.7)]),
        ("indicator_readings", [indicator(win_rate="62%")]),
        ("conditional_scenarios", [scenario(likelihood="high")]),
    ):
        with pytest.raises(ValidationError):
            ChartReading.model_validate(readable_reading_payload(**{field: item}))


def test_interpretation_blocks_cannot_be_promoted_to_authoritative():
    for field, item in (
        ("market_structure", {**structure(), "authoritative": True}),
        ("level_zones", [{**zone(), "authoritative": True}]),
        ("indicator_readings", [{**indicator(), "source": "MARKET_DATA"}]),
        ("conditional_scenarios", [{**scenario(), "authoritative": True}]),
    ):
        with pytest.raises(ValidationError):
            ChartReading.model_validate(readable_reading_payload(**{field: item}))


def test_every_interpretation_block_is_tagged_non_authoritative():
    reading = ChartReading.model_validate(full_v0_2_payload())
    blocks = [
        reading.market_structure,
        *reading.level_zones,
        *reading.indicator_readings,
        *reading.conditional_scenarios,
    ]
    assert blocks
    for block in blocks:
        assert block.source == "IMAGE_EXTRACTION"
        assert block.authoritative is False


def test_at_most_one_scenario_per_bias():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(
                conditional_scenarios=[scenario(), scenario(trigger="a second bullish trigger")]
            )
        )


def test_both_directions_are_allowed_together():
    reading = ChartReading.model_validate(full_v0_2_payload())
    assert {s.value.bias for s in reading.conditional_scenarios} == {
        ScenarioBias.BULLISH,
        ScenarioBias.BEARISH,
    }


@pytest.mark.parametrize(
    ("field", "item", "limit"),
    [
        ("level_zones", zone(), MAX_LEVEL_ZONES),
        ("indicator_readings", indicator(), MAX_INDICATOR_READINGS),
    ],
)
def test_collection_bounds_are_enforced(field, item, limit):
    ChartReading.model_validate(readable_reading_payload(**{field: [item] * limit}))
    with pytest.raises(ValidationError):
        ChartReading.model_validate(readable_reading_payload(**{field: [item] * (limit + 1)}))


# --- claim validation over the new prose ---------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(
            {"market_structure": structure(evidence=["guaranteed profit above the range"])},
            id="structure-evidence",
        ),
        pytest.param(
            {"level_zones": [zone(invalidation="pasti naik from this zone")]},
            id="zone-invalidation",
        ),
        pytest.param(
            {"indicator_readings": [indicator(interpretation="certain to rise from here")]},
            id="indicator-interpretation",
        ),
        pytest.param(
            {"conditional_scenarios": [scenario(confirmation="win probability 80%")]},
            id="scenario-confirmation",
        ),
    ],
)
def test_prohibited_claim_in_interpretation_prose_is_caught(payload):
    reading = ChartReading.model_validate(readable_reading_payload(**payload))
    assert validate_chart_reading_claims(reading) is not None


def test_literal_indicator_label_and_reading_are_not_claim_scanned():
    """Promotional text a trader drew on their own chart is image
    content, not a VSignal claim — the v0.1 policy for
    `visible_indicators`, applied to the same kind of field."""
    reading = ChartReading.model_validate(
        readable_reading_payload(
            indicator_readings=[
                indicator(name="win probability", reading="95%", interpretation=None)
            ]
        )
    )
    assert validate_chart_reading_claims(reading) is None


def test_clean_interpretation_passes_claim_validation():
    assert validate_chart_reading_claims(ChartReading.model_validate(full_v0_2_payload())) is None


# --- service containment --------------------------------------------------


def test_ungrounded_interpretation_is_contained_as_invalid_response():
    """A provider that invents an unevidenced structure claim must not
    crash the service and must not reach the user as a reading."""
    service = ChartReviewService(
        FakeChartVisionResource(
            result=make_provider_response(
                readable_reading_payload(market_structure=structure(evidence=[]))
            )
        )
    )
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.INVALID_RESPONSE
    assert result.ai_chart_reading is None
    assert result.failure_detail == "invalid chart vision response"
    # The authoritative context survives the rejected reading untouched.
    assert result.authoritative_market_snapshot.symbol == "BTCUSDT"


def test_prohibited_interpretation_claim_is_contained_as_content_policy():
    service = ChartReviewService(
        FakeChartVisionResource(
            result=make_provider_response(
                readable_reading_payload(
                    conditional_scenarios=[scenario(trigger="guaranteed profit on the break")]
                )
            )
        )
    )
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.INVALID_RESPONSE
    assert result.failure_detail == "chart vision response violates content policy"
    assert result.ai_chart_reading is None


def test_full_interpretation_survives_the_service_and_is_provenanced():
    service = ChartReviewService(
        FakeChartVisionResource(result=make_provider_response(full_v0_2_payload()))
    )
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.AVAILABLE
    assert result.provenance.schema_version == "chart-reading-schema-v0.2"
    assert result.provenance.contract_version == "chart-review-v0.2"
    assert result.provenance.prompt_version == "chart-review-prompt-v0.3"
    assert result.provenance.reconciliation_version == "chart-reconciliation-v0.2"
    reading = result.ai_chart_reading.reading
    assert reading.market_structure.value.trend_direction is TrendDirection.UPTREND
    assert len(reading.conditional_scenarios) == 2


# --- A2C review pass: what the evidence requirement does and does not do --
#
# The requirement is **structural**. These tests pin both halves of that
# honestly: the placeholders it does reject, and the fluent fabrication it
# does not. The second half is not a wish list -- it is the documented
# limit (spec §19.6), and a test that asserts the limit stops a later
# change from quietly claiming more.


@pytest.mark.parametrize(
    "placeholder",
    [
        pytest.param("", id="empty"),
        pytest.param("   ", id="whitespace"),
        pytest.param("x", id="single-letter"),
        pytest.param("-", id="dash"),
        pytest.param("n/a", id="n-a"),
        pytest.param("123456789", id="digits-only"),
        pytest.param("...", id="punctuation"),
        pytest.param("ok", id="too-short"),
    ],
)
def test_placeholder_evidence_is_rejected(placeholder):
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(market_structure=structure(evidence=[placeholder]))
        )


@pytest.mark.parametrize(
    "field",
    ["trigger", "invalidation", "confirmation"],
)
def test_placeholder_scenario_text_is_rejected(field):
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(conditional_scenarios=[scenario(**{field: "x"})])
        )


def test_placeholder_indicator_interpretation_is_rejected():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(indicator_readings=[indicator(interpretation="up")])
        )


def test_placeholder_zone_invalidation_is_rejected():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(readable_reading_payload(level_zones=[zone(invalidation="no")]))


def test_the_evidence_check_is_structural_and_does_not_verify_the_image():
    """**Documented limit, asserted so it cannot be forgotten.**

    Nothing in A2C reads the screenshot. A provider that writes a fluent,
    plausible sentence about a feature that is not in the image passes
    every check, because the check establishes that a justification was
    written -- not that it is true. This is why reconciliation against
    authoritative market data remains the only verification on this
    surface, and why every interpretation block stays
    `authoritative=False`.

    If a future change makes grounding genuinely verifiable, this test
    should be the one that fails.
    """
    fabricated = ChartReading.model_validate(
        readable_reading_payload(
            market_structure=structure(
                evidence=["a clear head-and-shoulders neckline is drawn across the highs"]
            )
        )
    )
    assert fabricated.market_structure is not None
    # It validated, and it is still labelled non-authoritative.
    assert fabricated.market_structure.authoritative is False
    assert validate_chart_reading_claims(fabricated) is None


# --- negative: fabricated fields -----------------------------------------


@pytest.mark.parametrize(
    ("field", "payload"),
    [
        pytest.param(
            "market_structure",
            structure(trend_strength="strong"),
            id="structure-extra-field",
        ),
        pytest.param("level_zones", [zone(score=4)], id="zone-extra-field"),
        pytest.param("indicator_readings", [indicator(signal="BUY")], id="indicator-extra-field"),
        pytest.param("conditional_scenarios", [scenario(rank=1)], id="scenario-extra-field"),
    ],
)
def test_a_fabricated_extra_field_is_rejected(field, payload):
    with pytest.raises(ValidationError):
        ChartReading.model_validate(readable_reading_payload(**{field: payload}))


@pytest.mark.parametrize(
    ("field", "payload"),
    [
        pytest.param("market_structure", structure(trend_direction="MOON"), id="trend"),
        pytest.param("market_structure", structure(swing_sequence=["SIDEWAYS_HIGH"]), id="swing"),
        pytest.param("market_structure", structure(phase="REVERSAL"), id="phase"),
        pytest.param("market_structure", structure(momentum="STRONG"), id="momentum"),
        pytest.param("level_zones", [zone(kind="PIVOT")], id="level-kind"),
        pytest.param("level_zones", [zone(interactions=["BOUNCE"])], id="interaction"),
        pytest.param("conditional_scenarios", [scenario(bias="NEUTRAL")], id="bias"),
    ],
)
def test_an_invented_enum_member_is_rejected(field, payload):
    """A provider cannot widen the vocabulary. `UNCLEAR`/`NOT_VISIBLE`
    exist precisely so it never needs to."""
    with pytest.raises(ValidationError):
        ChartReading.model_validate(readable_reading_payload(**{field: payload}))


def test_a_zone_without_a_price_is_rejected():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(
                level_zones=[{"value": {"kind": "SUPPORT", "evidence": ["a drawn line"]}}]
            )
        )


def test_a_non_numeric_zone_price_is_rejected():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(level_zones=[zone(lower="about ninety-nine")])
        )


def test_an_empty_indicator_name_is_rejected():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(indicator_readings=[indicator(name="   ")])
        )


# --- negative: unsupported interpretations -------------------------------


def test_an_interpretation_without_a_reading_is_rejected_even_when_substantive():
    """Fluent prose does not substitute for a legible value: an
    interpretation of a number nobody could read is unsupported by
    construction."""
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(
                indicator_readings=[
                    indicator(
                        reading=None,
                        interpretation="momentum is clearly fading on the histogram",
                    )
                ]
            )
        )


def test_a_blank_reading_counts_as_no_reading():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(
                indicator_readings=[
                    indicator(reading="  ", interpretation="above the midline already")
                ]
            )
        )


def test_a_swing_sequence_alone_still_needs_evidence():
    """A swing sequence is a structural claim, not an observation label."""
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(
                market_structure=structure(
                    trend_direction="UNCLEAR",
                    phase="NOT_VISIBLE",
                    swing_sequence=["HIGHER_HIGH"],
                    evidence=[],
                )
            )
        )


def test_a_named_phase_alone_still_needs_evidence():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(
                market_structure=structure(
                    trend_direction="UNCLEAR",
                    swing_sequence=[],
                    phase="BREAKDOWN",
                    evidence=[],
                )
            )
        )


# --- negative: invalid scenarios -----------------------------------------


def test_a_scenario_missing_its_trigger_field_is_rejected():
    payload = scenario()
    del payload["value"]["trigger"]
    with pytest.raises(ValidationError):
        ChartReading.model_validate(readable_reading_payload(conditional_scenarios=[payload]))


def test_a_scenario_missing_its_invalidation_field_is_rejected():
    payload = scenario()
    del payload["value"]["invalidation"]
    with pytest.raises(ValidationError):
        ChartReading.model_validate(readable_reading_payload(conditional_scenarios=[payload]))


def test_three_scenarios_are_rejected_however_they_are_biased():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            readable_reading_payload(
                conditional_scenarios=[
                    scenario(),
                    scenario(bias="BEARISH"),
                    scenario(trigger="a third trigger that is quite long"),
                ]
            )
        )


# --- unknown / NOT_VISIBLE remain first-class ----------------------------


def test_a_fully_unknown_structure_block_is_accepted():
    reading = ChartReading.model_validate(
        readable_reading_payload(
            market_structure=structure(
                trend_direction=None,
                swing_sequence=[],
                phase=None,
                momentum=None,
                evidence=[],
            )
        )
    )
    assert reading.market_structure.value.trend_direction is None
    assert reading.market_structure.value.momentum is None


def test_not_visible_momentum_needs_no_evidence_of_its_own():
    """Momentum is never a definite claim on its own -- it has an
    explicit `NOT_VISIBLE` member, so reporting it costs nothing."""
    reading = ChartReading.model_validate(
        readable_reading_payload(
            market_structure=structure(
                trend_direction="UNCLEAR",
                swing_sequence=[],
                phase="NOT_VISIBLE",
                momentum="NOT_VISIBLE",
                evidence=[],
            )
        )
    )
    assert reading.market_structure.value.momentum is MomentumState.NOT_VISIBLE


def test_an_indicator_with_neither_reading_nor_interpretation_is_accepted():
    reading = ChartReading.model_validate(
        readable_reading_payload(indicator_readings=[indicator(reading=None, interpretation=None)])
    )
    assert reading.indicator_readings[0].value.reading is None
    assert reading.indicator_readings[0].value.interpretation is None


def test_an_unreadable_chart_carries_no_interpretation_requirement():
    reading = ChartReading.model_validate({"readable": False})
    assert reading.readable is False
    assert reading.market_structure is None
    assert reading.conditional_scenarios == ()
