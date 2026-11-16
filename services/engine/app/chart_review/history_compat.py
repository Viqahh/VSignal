"""Version-aware canonical projection for stored Chart Review artifacts.

A2C added four fields to `ChartReading`. They are optional, so a v0.1
payload still *validates* — but validation fills them with their
defaults, and `canonicalize_artifact()` then serializes those defaults.
The canonical bytes therefore differ from what a v0.1 engine produced
for the identical artifact, so a capture token minted before A2C no
longer verifies: an in-flight save, signed seconds before a deployment,
is rejected as if the client had tampered with it.

The fix is to canonicalize at the **version the artifact itself
declares**, not at the version the running engine happens to implement.
`provenance.schema_version` is part of the signed payload, so it is not
attacker-chosen in any useful way: changing it changes the digest, which
invalidates the MAC.

**This weakens no part of verification.** The MAC, the key, the
domain separation and the artifact-type binding are untouched; only the
preimage is selected by a declared version. The one way this could have
weakened anything is a v0.1-declared payload carrying fabricated v0.2
interpretation: stripping it before hashing would let unsigned content
be stored under a signature that never covered it. So the projection is
**conditional** — v0.2 fields are dropped only when they are empty,
which is exactly the case where dropping them is a no-op in meaning.
A v0.1-declared payload that actually carries interpretation is left
intact, its digest does not match the old token, and the save is
rejected. Fail-closed is preserved by doing nothing, rather than by a
new error path.
"""

from __future__ import annotations

from typing import Any

from .models import CHART_READING_SCHEMA_VERSION

#: The schema version this module can project *back* to. Exactly one
#: predecessor exists; a future v0.3 must add its own entry deliberately
#: rather than inherit this behaviour.
LEGACY_CHART_READING_SCHEMA_VERSION = "chart-reading-schema-v0.1"

#: The fields v0.2 added to `ChartReading`. A v0.1 engine emitted none of
#: them, so a v0.1 canonical payload must carry none of them either.
V0_2_READING_FIELDS: tuple[str, ...] = (
    "market_structure",
    "level_zones",
    "indicator_readings",
    "conditional_scenarios",
)


def _is_empty(value: Any) -> bool:
    """True for exactly the v0.2 defaults: `None` for the optional block,
    `[]` for the three collections. Anything else — including a
    collection with one entry — counts as real content."""
    return value is None or value == []


def project_chart_review_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Return `data` canonicalized at its own declared schema version.

    Returns the input unchanged unless it declares the legacy version
    *and* carries no v0.2 content. Never mutates the argument.
    """
    provenance = data.get("provenance")
    if not isinstance(provenance, dict):
        return data
    if provenance.get("schema_version") != LEGACY_CHART_READING_SCHEMA_VERSION:
        # Current version, or something unrecognised. Either way the
        # running engine's serialization is the right preimage, and an
        # unrecognised version is left for the MAC to reject.
        return data

    ai_reading = data.get("ai_chart_reading")
    if not isinstance(ai_reading, dict):
        # A non-AVAILABLE result carries no reading, so v0.1 and v0.2
        # serialize identically.
        return data
    if ai_reading.get("schema_version") != LEGACY_CHART_READING_SCHEMA_VERSION:
        # Provenance and the reading disagree about their own version.
        # Not something to reconcile on a signing path.
        return data

    reading = ai_reading.get("reading")
    if not isinstance(reading, dict):
        return data
    if not all(_is_empty(reading.get(field)) for field in V0_2_READING_FIELDS):
        # v0.2 content under a v0.1 label. Leave it in: the digest will
        # not match a v0.1 token, and the save fails closed.
        return data
    if not any(field in reading for field in V0_2_READING_FIELDS):
        return data

    projected_reading = {
        key: value for key, value in reading.items() if key not in V0_2_READING_FIELDS
    }
    return {
        **data,
        "ai_chart_reading": {**ai_reading, "reading": projected_reading},
    }


__all__ = [
    "CHART_READING_SCHEMA_VERSION",
    "LEGACY_CHART_READING_SCHEMA_VERSION",
    "V0_2_READING_FIELDS",
    "project_chart_review_payload",
]
