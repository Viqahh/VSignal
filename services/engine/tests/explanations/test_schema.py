"""Strict raw provider output schema: extra fields rejected, disallowed
fields impossible, contradiction section required."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.explanations.models import EvidenceItem, ProviderExplanationOutput

from .conftest import valid_output_payload


def _base_payload() -> dict:
    return valid_output_payload(("technical.bias",))


def test_valid_payload_parses():
    output = ProviderExplanationOutput.model_validate(_base_payload())
    assert output.contradicting_evidence


def test_extra_field_rejected():
    payload = _base_payload()
    payload["confidence"] = 0.9
    with pytest.raises(ValidationError):
        ProviderExplanationOutput.model_validate(payload)


def test_disallowed_field_names_rejected():
    disallowed = ("probability", "win_rate", "expected_profit", "predicted_price", "entry", "stop")
    for field_name in disallowed:
        payload = _base_payload()
        payload[field_name] = 1
        with pytest.raises(ValidationError):
            ProviderExplanationOutput.model_validate(payload)


def test_contradicting_evidence_field_required():
    payload = _base_payload()
    del payload["contradicting_evidence"]
    with pytest.raises(ValidationError):
        ProviderExplanationOutput.model_validate(payload)


def test_evidence_item_rejects_extra_fields():
    with pytest.raises(ValidationError):
        EvidenceItem.model_validate({"statement": "x", "fact_refs": [], "confidence": 1})


def test_output_is_frozen():
    output = ProviderExplanationOutput.model_validate(_base_payload())
    with pytest.raises(Exception):  # noqa: B017 - pydantic frozen model raises its own error type
        output.market_context = "mutated"


# --------------------------------------------------------------------------- #
# Findings C/D — every evidence item requires >=1 fact_ref, and
# contradicting_evidence itself requires >=1 item.
# --------------------------------------------------------------------------- #


def test_empty_fact_refs_on_supporting_evidence_rejected():
    payload = _base_payload()
    payload["supporting_evidence"] = [{"statement": "Ungrounded claim.", "fact_refs": []}]
    with pytest.raises(ValidationError):
        ProviderExplanationOutput.model_validate(payload)


def test_empty_fact_refs_on_contradicting_evidence_rejected():
    payload = _base_payload()
    payload["contradicting_evidence"] = [{"statement": "Ungrounded denial.", "fact_refs": []}]
    with pytest.raises(ValidationError):
        ProviderExplanationOutput.model_validate(payload)


def test_one_known_fact_ref_passes_schema():
    payload = _base_payload()
    payload["supporting_evidence"] = [
        {"statement": "Grounded claim.", "fact_refs": ["technical.bias"]}
    ]
    output = ProviderExplanationOutput.model_validate(payload)
    assert output.supporting_evidence[0].fact_refs == ("technical.bias",)


def test_empty_contradicting_evidence_list_rejected():
    payload = _base_payload()
    payload["contradicting_evidence"] = []
    with pytest.raises(ValidationError):
        ProviderExplanationOutput.model_validate(payload)


def test_single_grounded_no_contradiction_item_accepted():
    payload = _base_payload()
    payload["contradicting_evidence"] = [
        {
            "statement": "No material contradiction is present in the supplied facts.",
            "fact_refs": ["technical.bias"],
        }
    ]
    output = ProviderExplanationOutput.model_validate(payload)
    assert len(output.contradicting_evidence) == 1
