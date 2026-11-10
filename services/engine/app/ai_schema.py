"""Provider-neutral JSON-Schema adaptation for OpenAI strict structured
outputs.

This module is deliberately top-level and provider-agnostic in the same
way ``app/ai_failures.py`` is: both ``app.explanations`` and
``app.chart_review`` need the identical transform, and the accepted
structural boundary forbids ``app/chart_review/*`` from importing
``app.explanations``. Duplicating the transform in two packages would be
two implementations of one correctness-critical rule, so it lives here
once.

It imports no provider SDK, no pydantic model, and no package under
``app/explanations`` or ``app/chart_review`` — it transforms a plain
``dict`` JSON Schema into a plain ``dict`` JSON Schema.

**What the transform guarantees** (OpenAI strict ``json_schema`` mode,
verified against the published supported-schema subset):

* every object lists *all* of its properties in ``required``,
* every object carries ``additionalProperties: false``,
* ``const`` is rewritten as a single-value ``enum`` rather than dropped,
* annotation keywords (``default``, ``title``) and the wire-only string
  constraints (``pattern``, ``format``) are removed,
* the documented structural limits are checked, and
* the root is an object and is not an ``anyOf``.

**What it must never do** is weaken the meaning of the source schema.
Two properties of the transform matter for correctness and are pinned by
tests:

1. *Optionality is preserved, not forced.* OpenAI strict mode has no
   notion of an absent property, so an optional field is expressed by
   listing it in ``required`` while its type permits ``null`` (or, for a
   collection, permits the empty collection). Nothing here edits a
   ``type``/``anyOf`` union, so a field that could be null or empty in
   the source schema can still be null or empty in the response. The
   model is required to *mention* every field, not to invent a value for
   it.
2. *Pinned provenance stays pinned.* ``const`` is converted to
   ``enum: [<value>]`` instead of being stripped. Stripping it and then
   requiring the property — which is what a naive "make it strict" pass
   does — would let the model author its own value for a field the
   application pins mechanically (``ImageObservation.source`` /
   ``.authoritative``), turning a silent provenance forgery into the
   likely outcome rather than an impossible one. Under strict mode a
   single-value ``enum`` makes the pinned value the only accepted one.

The owning pydantic model is never modified and remains the final
authoritative validator of whatever the provider actually returns; this
transform only shapes the request.
"""

from __future__ import annotations

from typing import Any

#: Keywords removed from the wire schema. Two groups:
#:
#: ``default``/``title`` carry no constraint and are not part of the
#: documented strict subset. ``default`` is doubly unwanted: a strict
#: schema requires every property anyway, so a default can only mislead
#: the model about whether a field may be omitted.
#:
#: ``pattern``/``format`` are **supported** in general Structured
#: Outputs; the extra restriction documented for them applies to
#: fine-tuned models, which none of the configured models is. They are
#: dropped here as a deliberate *compatibility experiment*, not as a
#: known fix: two Chart Review requests carrying them were refused with
#: HTTP 400 ``invalid_json_schema`` on ``text.format.schema``
#: (``req_10b36e8a70fa487b9fe5f761a7e3b142``,
#: ``req_a1b16247555c402ebfadb4c7e99937a5``) while the Explanation
#: schema — which carries neither — was accepted, so removing them
#: narrows the Chart Review schema to constructs the accepted request
#: also used. **The root cause is not confirmed.** Empirically, five
#: subsequent live Chart Review requests carrying this schema were
#: accepted (Phase 3 Gate B request 5 and Gate C requests 12-15) — the
#: change works, but acceptance alone does not single out which removed
#: construct the server objected to, and this file removes two keywords
#: and rewrites ``const`` in the same pass. Treat it as a working
#: compatibility adaptation with an open cause: if a future request is
#: refused again, reconsider these rather than assume them guilty.
#:
#: Dropping them costs nothing that decides an outcome either way: they
#: are hints to the model, and the owning pydantic model still enforces
#: the `date-time` parse and the decimal pattern on validation. See
#: `test_fail_closed_without_wire_constraints` in
#: `tests/test_ai_schema.py`.
_DROPPED_SCHEMA_KEYWORDS = frozenset({"default", "title", "pattern", "format"})

#: Keywords OpenAI strict mode rejects outright. Their presence is a
#: defect in the source model, not something to silently paper over, so
#: the transform fails closed instead of emitting a schema the API will
#: reject at request time (or, worse, one it accepts while ignoring the
#: constraint).
_REJECTED_SCHEMA_KEYWORDS = frozenset(
    {
        "allOf",
        "not",
        "if",
        "then",
        "else",
        "dependentRequired",
        "dependentSchemas",
        "patternProperties",
        "propertyNames",
        "unevaluatedProperties",
        "unevaluatedItems",
    }
)

#: Keywords whose value maps *names* to subschemas. Their keys are data,
#: not schema keywords, and must never be filtered or rewritten.
_NAME_KEYED_SUBSCHEMA_KEYWORDS = frozenset({"properties", "$defs", "definitions"})

#: Documented OpenAI strict-mode limits.
MAX_NESTING_DEPTH = 10
MAX_TOTAL_PROPERTIES = 5000
MAX_ENUM_VALUES = 1000


class StrictSchemaError(ValueError):
    """Raised when a source schema cannot be expressed in OpenAI's strict
    structured-output subset. Raised at schema-build time — before any
    request is constructed — so a schema defect can never reach the
    provider as a malformed request or a silently ignored constraint."""


def _is_object_node(node: dict[str, Any]) -> bool:
    """True for a JSON-Schema object node with declared properties.

    ``type`` may be a plain string or a union list (pydantic emits
    ``["object", "null"]`` for an optional nested model in some
    configurations), so both forms are recognised.
    """
    if "properties" not in node:
        return False
    node_type = node.get("type")
    if isinstance(node_type, str):
        return node_type == "object"
    if isinstance(node_type, list):
        return "object" in node_type
    # A node with `properties` and no `type` is still an object schema.
    return True


def _transform(node: Any) -> Any:
    if isinstance(node, dict):
        rejected = sorted(_REJECTED_SCHEMA_KEYWORDS & set(node))
        if rejected:
            raise StrictSchemaError(
                f"schema uses keywords unsupported by OpenAI strict mode: {rejected}"
            )

        transformed: dict[str, Any] = {}
        pinned: list[Any] | None = None
        for key, value in node.items():
            if key in _DROPPED_SCHEMA_KEYWORDS:
                continue
            if key == "const":
                # Preserve the pin as the only permitted value rather
                # than dropping the constraint. See the module docstring.
                pinned = [value]
                continue
            if key in _NAME_KEYED_SUBSCHEMA_KEYWORDS and isinstance(value, dict):
                # These map *names* to subschemas. A name is data, never
                # a schema keyword, so a property or definition
                # legitimately called `default`/`const`/`allOf` must
                # survive untouched: recurse into the values only and
                # never filter or rewrite this mapping's own keys.
                transformed[key] = {name: _transform(sub) for name, sub in value.items()}
                continue
            transformed[key] = _transform(value)

        if pinned is not None:
            existing = transformed.get("enum")
            if existing is not None and list(existing) != pinned:
                raise StrictSchemaError(
                    "schema node declares both `const` and a conflicting `enum`"
                )
            transformed["enum"] = pinned

        if _is_object_node(transformed):
            # Strict mode has no concept of an absent property.
            transformed["required"] = list(transformed["properties"])
            transformed["additionalProperties"] = False
        return transformed

    if isinstance(node, list):
        return [_transform(item) for item in node]
    return node


def _audit(node: Any, *, depth: int = 0) -> tuple[int, int]:
    """Return ``(max_depth, property_count)`` and enforce the enum limit."""
    if isinstance(node, dict):
        enum = node.get("enum")
        if isinstance(enum, list) and len(enum) > MAX_ENUM_VALUES:
            raise StrictSchemaError(f"enum has {len(enum)} values (limit {MAX_ENUM_VALUES})")
        max_depth = depth
        count = 0
        if _is_object_node(node):
            count += len(node["properties"])
        for key, value in node.items():
            child_depth = depth + 1 if key == "properties" else depth
            sub_depth, sub_count = _audit(value, depth=child_depth)
            max_depth = max(max_depth, sub_depth)
            count += sub_count
        return max_depth, count
    if isinstance(node, list):
        max_depth = depth
        count = 0
        for item in node:
            sub_depth, sub_count = _audit(item, depth=depth)
            max_depth = max(max_depth, sub_depth)
            count += sub_count
        return max_depth, count
    return depth, 0


def build_strict_openai_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Adapt ``schema`` (typically ``SomeModel.model_json_schema()``) to
    OpenAI's strict structured-output subset.

    Raises `StrictSchemaError` rather than returning a schema the API
    would reject or silently under-enforce.
    """
    if schema.get("type") != "object":
        raise StrictSchemaError("the root schema must be an object")
    if "anyOf" in schema:
        raise StrictSchemaError("the root schema must not be an anyOf")

    adapted = _transform(schema)

    depth, properties = _audit(adapted)
    if depth > MAX_NESTING_DEPTH:
        raise StrictSchemaError(f"schema nests {depth} levels (limit {MAX_NESTING_DEPTH})")
    if properties > MAX_TOTAL_PROPERTIES:
        raise StrictSchemaError(
            f"schema declares {properties} properties (limit {MAX_TOTAL_PROPERTIES})"
        )
    return adapted
