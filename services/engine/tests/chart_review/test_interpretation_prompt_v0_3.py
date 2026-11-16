"""A2C UAT-1 correction — `chart-review-prompt-v0.3`.

The first live run returned a well-formed, grounded `market_structure`
but an empty `level_zones` and `conditional_scenarios`. The cause was not
a validator and not a malformed schema: it was instruction text. Under
OpenAI strict mode every property is required, so the instruction to
"omit a block" is unsatisfiable for an array — `[]` is the only
expressible omission — while the evidence requirement itself lived only
in a pydantic validator the provider never sees. The one block whose
class docstring stated its requirement, and therefore carried it across
the wire as the schema `description`, is the one block the provider
filled correctly.

What is pinned here is that the requirement now *reaches the provider*:
in the strict schema both zones and scenarios state their evidence
requirement and the structural floor, the floor quoted there is the
floor the validator enforces, and the instruction text no longer tells
the model to omit what it cannot express.

What is deliberately **not** pinned is any new obligation on the
provider. No block became mandatory, nothing acquired `minItems`, and an
empty array remains a valid and correct answer for a chart that shows
nothing — fabrication is the failure mode this phase exists to avoid.
"""

from __future__ import annotations

import json

from app.ai_schema import MAX_NESTING_DEPTH
from app.chart_review.gemini_prompt import (
    GEMINI_CHART_SYSTEM_INSTRUCTION,
    build_gemini_chart_response_schema,
    build_gemini_chart_text_prompt,
)
from app.chart_review.models import (
    CHART_READING_SCHEMA_VERSION,
    CHART_REVIEW_CONTRACT_VERSION,
    CHART_REVIEW_PROMPT_VERSION,
    MIN_EVIDENCE_CHARS,
    ChartReading,
)
from app.chart_review.openai_prompt import build_openai_chart_response_schema
from app.chart_review.prompt import (
    PROMPT_CONSTRAINTS,
    REQUIRED_OUTPUT_SECTIONS,
    build_chart_vision_request,
)

from .conftest import make_image_payload, readable_reading_payload

_INTERPRETATION_DEFS = (
    "MarketStructureReading",
    "LevelZoneReading",
    "IndicatorReading",
    "ConditionalScenarioReading",
)

#: The blocks that carry an `evidence` field. `IndicatorReading` has
#: none by design — its `name`/`reading` are literal chart-visible
#: content, and its `interpretation` is gated on a legible `reading`
#: instead.
_EVIDENCE_BEARING_DEFS = (
    "MarketStructureReading",
    "LevelZoneReading",
    "ConditionalScenarioReading",
)


def _request():
    payload = make_image_payload()
    return build_chart_vision_request(
        payload.envelope, user_selected_symbol="BTCUSDT", user_selected_timeframe="H1"
    )


# --- versioning -----------------------------------------------------------


def test_the_prompt_version_moved_while_schema_and_contract_did_not():
    """Instruction text is recorded in provenance, so it versions. The
    reading schema and the review contract did not change, so a stored
    v0.2 artifact and its capture token are untouched."""
    assert CHART_REVIEW_PROMPT_VERSION == "chart-review-prompt-v0.3"
    assert CHART_READING_SCHEMA_VERSION == "chart-reading-schema-v0.2"
    assert CHART_REVIEW_CONTRACT_VERSION == "chart-review-v0.2"


def test_the_request_carries_the_bumped_prompt_version_to_the_provider():
    request = _request()
    assert request.prompt_version == "chart-review-prompt-v0.3"
    assert request.schema_version == "chart-reading-schema-v0.2"


# --- the requirement reaches the provider through the schema --------------


def test_every_interpretation_block_states_its_evidence_requirement_in_the_schema():
    """The root cause of UAT-1. A pydantic validator is invisible to the
    provider; the class docstring is not, because pydantic emits it as
    the schema `description`. Each block that *has* an evidence
    requirement must say so where the provider can read it."""
    defs = build_openai_chart_response_schema()["$defs"]
    for name in _EVIDENCE_BEARING_DEFS:
        description = defs[name].get("description", "")
        assert "evidence" in description.lower(), f"{name} does not mention evidence"
        assert "eight characters" in description.lower(), f"{name} omits the floor"


def test_zones_and_scenarios_quote_the_floor_the_validator_actually_enforces():
    """A description that drifts from `MIN_EVIDENCE_CHARS` would teach
    the provider the wrong bar, which is worse than teaching it none."""
    defs = build_openai_chart_response_schema()["$defs"]
    floor_words = {8: "eight"}[MIN_EVIDENCE_CHARS]
    for name in ("LevelZoneReading", "ConditionalScenarioReading"):
        description = defs[name]["description"].lower()
        assert floor_words in description, f"{name} does not state the evidence floor"
        assert "character" in description


def test_the_strict_schema_still_adds_no_minimum_item_count():
    """`minItems` is outside OpenAI's strict subset, and requiring an
    entry would force the provider to invent one. Absence is the
    contract: an empty array stays a valid answer."""
    serialized = json.dumps(build_openai_chart_response_schema())
    assert "minItems" not in serialized
    assert "maxItems" not in serialized


def test_an_empty_reading_still_validates_after_the_correction():
    """The negative half of the fix: nothing became mandatory."""
    reading = ChartReading.model_validate(readable_reading_payload())
    assert reading.level_zones == ()
    assert reading.conditional_scenarios == ()
    assert reading.market_structure is None


# --- the instruction text no longer contradicts the strict schema ---------


def test_the_instruction_no_longer_asks_for_an_omission_strict_mode_forbids():
    instruction = GEMINI_CHART_SYSTEM_INSTRUCTION
    assert "omit a block entirely" not in instruction
    assert "empty array" in instruction
    assert "null for market_structure" in instruction


def test_the_instruction_says_when_a_block_should_be_filled():
    """UAT-1 had three instructions to omit and none to report. The
    positive condition is what distinguishes a chart that shows nothing
    from a provider that declines to look."""
    instruction = GEMINI_CHART_SYSTEM_INSTRUCTION
    assert "Fill a block whenever the screenshot does support it." in instruction
    assert "as wrong as inventing one" in instruction


def test_the_instruction_states_the_evidence_floor_in_words_the_validator_shares():
    instruction = GEMINI_CHART_SYSTEM_INSTRUCTION
    assert "at least eight characters" in instruction
    assert MIN_EVIDENCE_CHARS == 8


def test_a_scenario_is_named_an_educational_observation_not_a_forecast():
    """`do not predict future price` is an unqualified constraint. With
    no carve-out a conditional scenario reads as a prohibited forecast,
    which is why the most-prohibited block came back emptiest."""
    instruction = GEMINI_CHART_SYSTEM_INSTRUCTION
    assert "educational observation" in instruction
    assert "not a forecast" in instruction
    assert "does not stop you describing a condition" in instruction


def test_the_prohibitions_that_make_a_scenario_safe_are_all_retained():
    instruction = GEMINI_CHART_SYSTEM_INSTRUCTION
    for prohibition in (
        "trade recommendation",
        "at most one bullish",
        "never rank them",
        "Never output a probability",
        "Do not predict future price",
    ):
        assert prohibition in instruction


def test_the_constraint_list_carries_the_same_two_corrections():
    """`PROMPT_CONSTRAINTS` travels in the text payload, separately from
    the system instruction. The two must not disagree."""
    joined = " | ".join(PROMPT_CONSTRAINTS)
    assert "return null or an empty array" in joined
    assert "omit any interpretation" not in joined
    assert "educational observation" in joined
    assert "not a forecast" in joined
    assert "do not predict future price" in joined


# --- what actually crosses the wire ---------------------------------------


def test_the_serialized_text_payload_carries_the_corrected_constraints():
    """The provider receives `build_gemini_chart_text_prompt`, not the
    tuple. Asserting on the tuple alone would not prove delivery."""
    payload = json.loads(build_gemini_chart_text_prompt(_request()))
    assert payload["prompt_version"] == "chart-review-prompt-v0.3"
    constraints = " | ".join(payload["positioning_constraints"])
    assert "return null or an empty array" in constraints
    assert "educational observation" in constraints
    assert tuple(payload["required_output_sections"]) == REQUIRED_OUTPUT_SECTIONS
    for section in ("market_structure", "level_zones", "conditional_scenarios"):
        assert section in payload["required_output_sections"]


def test_the_corrected_schema_still_fits_the_strict_mode_limits():
    """A longer description is free, but the build must still succeed —
    `build_strict_openai_schema` fails closed on depth and keyword
    violations, so this proves the request is still constructible."""
    schema = build_openai_chart_response_schema()
    assert schema["additionalProperties"] is False
    assert set(_INTERPRETATION_DEFS) <= set(schema["$defs"])
    assert MAX_NESTING_DEPTH == 10


def test_gemini_receives_the_same_corrected_descriptions():
    """One prompt, two providers. The sanitized Gemini schema strips only
    `const`/`default`/`pattern`, so the descriptions must survive it."""
    defs = build_gemini_chart_response_schema()["$defs"]
    for name in ("LevelZoneReading", "ConditionalScenarioReading"):
        assert "evidence" in defs[name]["description"].lower()
    assert GEMINI_CHART_SYSTEM_INSTRUCTION.startswith(
        "You are VSignal's AI Chart Review screenshot extractor."
    )
