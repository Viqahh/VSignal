# A2C — review findings

Findings raised during A2C review that are **not** A2C defects and are
not fixed by A2C. Recorded here so they are tracked rather than carried
in a session transcript. None blocks the A2C workstream.

---

## F5 — the strict-schema guard does not reject the length keywords

**Where:** `services/engine/app/ai_schema.py`,
`_REJECTED_SCHEMA_KEYWORDS`.

**Status:** open, latent, non-blocking. Pre-existing — introduced with
the guard itself, not by A2C.

`build_strict_openai_schema` documents itself as failing closed: a
source schema that cannot be expressed in OpenAI's strict
structured-output subset must raise `StrictSchemaError` at build time
rather than reach the provider as a request the API rejects "or, worse,
one it accepts while ignoring the constraint".

`_REJECTED_SCHEMA_KEYWORDS` lists the composition and property keywords
(`allOf`, `not`, `if`/`then`/`else`, `dependentRequired`,
`dependentSchemas`, `patternProperties`, `propertyNames`,
`unevaluatedProperties`, `unevaluatedItems`) but **not** the length and
cardinality keywords that strict mode also excludes: `minItems`,
`maxItems`, `uniqueItems`, `minLength`, `maxLength`. `_DROPPED_SCHEMA_
KEYWORDS` does not cover them either, so such a keyword passes through
untouched.

**Why it is latent today.** No field in `ChartReading` uses a pydantic
length constraint, so `model_json_schema()` emits none of these
keywords. The gap is reachable only by a future edit — and a plausible
one: adding `min_length=1` to an `evidence` tuple is the obvious way to
express "at least one item", and it is exactly the change the UAT-1
correction considered and rejected. It would have shipped a constraint
the guard promised to catch.

**Pinned by:** `tests/chart_review/test_interpretation_prompt_v0_3.py::
test_the_strict_schema_still_adds_no_minimum_item_count` asserts the
emitted schema is free of `minItems`/`maxItems`. That pins the current
schema, not the guard, so it would catch the specific regression above
while leaving the guard's stated contract incomplete.

**Minimal fix when taken up:** add the five keywords to
`_REJECTED_SCHEMA_KEYWORDS` and cover each with a case in
`tests/test_ai_schema.py`. Out of A2C scope: the guard is shared with
the explanation surface, and no demonstrated blocker exists.
