"""`app.ai_schema.build_strict_openai_schema`: the strict-mode contract,
and — more importantly — the two semantic guarantees the transform must
not break (optionality preserved, pinned provenance preserved).

Fully offline: a pure dict -> dict transform, no SDK, no network.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.ai_schema import (
    MAX_NESTING_DEPTH,
    StrictSchemaError,
    build_strict_openai_schema,
)
from app.chart_review.models import ChartReading
from app.explanations.models import ProviderExplanationOutput

REAL_SCHEMAS = {
    "explanation": ProviderExplanationOutput,
    "chart_reading": ChartReading,
}


def _object_nodes(node: Any, path: str = "#") -> list[tuple[str, dict[str, Any]]]:
    """Every object node, found without following `$ref` (so recursion
    cannot loop) and without mistaking a property *name* for a keyword."""
    found: list[tuple[str, dict[str, Any]]] = []
    if isinstance(node, dict):
        if "properties" in node:
            found.append((path, node))
        for key, value in node.items():
            if key in ("properties", "$defs") and isinstance(value, dict):
                for name, sub in value.items():
                    found.extend(_object_nodes(sub, f"{path}/{key}/{name}"))
            else:
                found.extend(_object_nodes(value, f"{path}/{key}"))
    elif isinstance(node, list):
        for index, item in enumerate(node):
            found.extend(_object_nodes(item, f"{path}[{index}]"))
    return found


# --- the strict-mode contract -----------------------------------------


@pytest.mark.parametrize("name", sorted(REAL_SCHEMAS))
def test_every_object_requires_every_property(name):
    adapted = build_strict_openai_schema(REAL_SCHEMAS[name].model_json_schema())
    for path, node in _object_nodes(adapted):
        assert list(node["properties"]) == node["required"], path


@pytest.mark.parametrize("name", sorted(REAL_SCHEMAS))
def test_every_object_forbids_additional_properties(name):
    adapted = build_strict_openai_schema(REAL_SCHEMAS[name].model_json_schema())
    for path, node in _object_nodes(adapted):
        assert node["additionalProperties"] is False, path


@pytest.mark.parametrize("name", sorted(REAL_SCHEMAS))
def test_unsupported_annotation_keywords_removed(name):
    adapted = build_strict_openai_schema(REAL_SCHEMAS[name].model_json_schema())
    for path, node in _object_nodes(adapted):
        # Property names are data and must survive; only schema-level
        # keywords are checked here, which `_object_nodes` keeps distinct.
        assert "default" not in node, path
        assert "title" not in node, path
    assert '"const"' not in json.dumps(adapted)


@pytest.mark.parametrize("name", sorted(REAL_SCHEMAS))
def test_source_schemas_actually_needed_the_transform(name):
    """Guards the guard: if the raw schema were already strict-valid, the
    tests above would pass vacuously and a regression in the transform
    would go unnoticed."""
    raw = REAL_SCHEMAS[name].model_json_schema()
    offenders = [
        path
        for path, node in _object_nodes(raw)
        if set(node["properties"]) != set(node.get("required", []))
    ]
    assert offenders, "raw schema is already strict-valid; this test needs rewriting"


@pytest.mark.parametrize("name", sorted(REAL_SCHEMAS))
def test_owning_model_is_never_mutated(name):
    model = REAL_SCHEMAS[name]
    before = model.model_json_schema()
    build_strict_openai_schema(model.model_json_schema())
    assert model.model_json_schema() == before


# --- guarantee 1: optionality preserved, not forced -------------------


def test_nullable_fields_stay_nullable():
    """Requiring a property must not remove its ability to be null —
    otherwise the model is forced to invent a reading for something it
    cannot see, which is exactly what the chart prompt forbids."""
    adapted = build_strict_openai_schema(ChartReading.model_json_schema())
    nullable = adapted["properties"]["visible_symbol"]
    branches = nullable["anyOf"]
    assert {"type": "null"} in branches


def test_all_null_and_empty_reading_still_validates():
    """The canonical 'saw nothing usable' response: every optional field
    explicitly null, every collection empty. It must satisfy the adapted
    schema's `required` list *and* the unmodified owning model."""
    adapted = build_strict_openai_schema(ChartReading.model_json_schema())
    response = {
        "readable": False,
        "visible_symbol": None,
        "visible_timeframe": None,
        "visible_timestamp": None,
        "visible_current_price": None,
        "visible_price_levels": [],
        "trend_structure": None,
        "support_candidates": [],
        "resistance_candidates": [],
        "visible_indicators": [],
        "annotations": [],
        "limitations": [],
    }
    assert set(response) == set(adapted["required"])
    reading = ChartReading.model_validate(response)
    assert reading.readable is False
    assert reading.visible_symbol is None
    assert reading.limitations == ()


def test_empty_collection_field_stays_an_array_not_a_nullable():
    """`limitations` has a default but is not nullable. Requiring it must
    make the model emit an array — possibly empty — never null."""
    adapted = build_strict_openai_schema(ProviderExplanationOutput.model_json_schema())
    assert adapted["properties"]["limitations"]["type"] == "array"
    assert "anyOf" not in adapted["properties"]["limitations"]
    assert "limitations" in adapted["required"]


# --- guarantee 2: pinned image provenance preserved -------------------


@pytest.mark.parametrize(
    "definition",
    [
        "ImageObservation_str_",
        "ImageObservation_datetime_",
        "ImageObservation_Annotated_Decimal__PlainSerializer__",
    ],
)
def test_image_provenance_stays_pinned_as_a_single_value_enum(definition):
    """The failure this prevents: stripping `const` and then requiring
    the property would let the model author its own `source` /
    `authoritative`, making provenance forgery the likely outcome rather
    than an impossible one. A single-value `enum` makes the pinned value
    the only accepted one under strict mode."""
    adapted = build_strict_openai_schema(ChartReading.model_json_schema())
    node = adapted["$defs"][definition]
    assert node["properties"]["source"]["enum"] == ["IMAGE_EXTRACTION"]
    assert node["properties"]["authoritative"]["enum"] == [False]
    assert "source" in node["required"]
    assert "authoritative" in node["required"]


def test_pinned_provenance_round_trips_through_the_owning_model():
    reading = ChartReading.model_validate(
        {
            "readable": True,
            "visible_symbol": {
                "value": "BTCUSDT",
                "source": "IMAGE_EXTRACTION",
                "authoritative": False,
            },
        }
    )
    assert reading.visible_symbol is not None
    assert reading.visible_symbol.source == "IMAGE_EXTRACTION"
    assert reading.visible_symbol.authoritative is False


# --- fail-closed behaviour --------------------------------------------


def test_rejects_a_non_object_root():
    with pytest.raises(StrictSchemaError):
        build_strict_openai_schema({"type": "array", "items": {"type": "string"}})


def test_rejects_an_anyof_root():
    with pytest.raises(StrictSchemaError):
        build_strict_openai_schema(
            {"type": "object", "properties": {}, "anyOf": [{"type": "object"}]}
        )


@pytest.mark.parametrize(
    "keyword",
    ["allOf", "not", "if", "then", "else", "patternProperties", "dependentRequired"],
)
def test_rejects_keywords_strict_mode_does_not_support(keyword):
    with pytest.raises(StrictSchemaError):
        build_strict_openai_schema(
            {"type": "object", "properties": {"a": {keyword: {"type": "string"}}}}
        )


def test_rejects_excessive_nesting():
    node: dict[str, Any] = {"type": "object", "properties": {"leaf": {"type": "string"}}}
    for _ in range(MAX_NESTING_DEPTH + 1):
        node = {"type": "object", "properties": {"child": node}}
    with pytest.raises(StrictSchemaError):
        build_strict_openai_schema(node)


def test_rejects_conflicting_const_and_enum():
    with pytest.raises(StrictSchemaError):
        build_strict_openai_schema(
            {
                "type": "object",
                "properties": {"a": {"type": "string", "const": "x", "enum": ["y"]}},
            }
        )


def test_a_property_named_like_a_keyword_survives():
    """Property names are data. Filtering the `properties` mapping's own
    keys would silently delete a field called `default` or `title`."""
    adapted = build_strict_openai_schema(
        {
            "type": "object",
            "properties": {
                "default": {"type": "string"},
                "title": {"type": "string"},
            },
        }
    )
    assert sorted(adapted["properties"]) == ["default", "title"]
    assert sorted(adapted["required"]) == ["default", "title"]


def test_a_definition_named_like_a_keyword_survives():
    adapted = build_strict_openai_schema(
        {
            "type": "object",
            "properties": {"a": {"$ref": "#/$defs/title"}},
            "$defs": {"title": {"type": "object", "properties": {"b": {"type": "string"}}}},
        }
    )
    assert "title" in adapted["$defs"]
    assert adapted["$defs"]["title"]["required"] == ["b"]


def test_transform_is_deterministic():
    schema = ChartReading.model_json_schema()
    assert build_strict_openai_schema(schema) == build_strict_openai_schema(schema)
