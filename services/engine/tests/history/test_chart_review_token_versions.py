"""A2C -- capture-token compatibility across `chart-reading-schema`
v0.1 and v0.2.

A2C added four optional fields to `ChartReading`. Validation fills them
with defaults, so without a version-aware preimage a payload signed by a
pre-A2C engine would canonicalize differently after the deployment and
its token would be rejected as if it had been tampered with.

What is pinned here, in order of how much it matters:

1. **A genuine v0.1 token still verifies** -- the compatibility fix.
2. **It cannot be abused.** A v0.1 token plus fabricated v0.2
   interpretation is rejected, so the projection can never launder
   unsigned content into storage.
3. **Nothing else about verification moved.** Tampering, cross-type
   replay, a mutated MAC and a foreign key all still fail, and a v0.2
   token verifies normally.
"""

from __future__ import annotations

import json

import pytest

from app.chart_review.history_compat import (
    LEGACY_CHART_READING_SCHEMA_VERSION,
    V0_2_READING_FIELDS,
    project_chart_review_payload,
)
from app.chart_review.models import (
    CHART_READING_SCHEMA_VERSION,
    ChartReviewResult,
)
from app.history.signing import (
    canonicalize_artifact,
    payload_digest_hex,
    sign_artifact,
    verify_capture_token,
)

pytestmark = pytest.mark.usefixtures("signing_key")

V0_1_ARTIFACT: dict = {
    "status": "AVAILABLE",
    "provenance": {
        "context_version": "chart-review-context-v0.1",
        "contract_version": "chart-review-v0.1",
        "prompt_version": "chart-review-prompt-v0.1",
        "schema_version": LEGACY_CHART_READING_SCHEMA_VERSION,
        "reconciliation_version": "chart-reconciliation-v0.2",
        "symbol": "BTCUSDT",
        "timeframe": "H1",
        "analysis_open_time": "2026-09-20T06:00:00Z",
        "market_data_as_of": "2026-09-20T07:00:05Z",
        "image_digest": "abc123def456",
    },
    "authoritative_market_snapshot": {
        "symbol": "BTCUSDT",
        "timeframe": "H1",
        "latest_closed_candle_open_time": "2026-09-20T06:00:00Z",
        "latest_close": "80380.01000000",
        "market_data_provider": "BINANCE",
        "market_data_as_of": "2026-09-20T07:00:05Z",
        "feature_version": "features-v0.1",
        "strategy_version": "trend-baseline-v0.1",
        "technical_bias": "BUY",
        "atr14": 320.5,
    },
    "classification": "MATCH",
    "warnings": [],
    "ai_chart_reading": {
        "reading": {
            "readable": True,
            "visible_symbol": {
                "value": "BTCUSDT",
                "source": "IMAGE_EXTRACTION",
                "authoritative": False,
            },
            "visible_timeframe": {
                "value": "H1",
                "source": "IMAGE_EXTRACTION",
                "authoritative": False,
            },
            "visible_timestamp": None,
            "visible_current_price": {
                "value": "80380.01000000",
                "source": "IMAGE_EXTRACTION",
                "authoritative": False,
            },
            "visible_price_levels": [],
            "trend_structure": None,
            "support_candidates": [],
            "resistance_candidates": [],
            "visible_indicators": [],
            "annotations": [],
            "limitations": [],
        },
        "provider": "OPENAI",
        "model": "test-vision-model",
        "image_digest": "abc123def456",
        "schema_version": LEGACY_CHART_READING_SCHEMA_VERSION,
        "prompt_version": "chart-review-prompt-v0.1",
    },
    "failure_detail": None,
    "failure_code": None,
}


def legacy_canonical_bytes() -> bytes:
    """Exactly what a pre-A2C engine hashed: the v0.1 dict, with no v0.2
    key present anywhere, serialized by the unchanged canonical rules."""
    return json.dumps(
        V0_1_ARTIFACT,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def legacy_token() -> str:
    """A token minted by a pre-A2C engine, reconstructed from the v0.1
    canonical bytes rather than from today's model."""
    import base64
    import hashlib
    import hmac

    from app.history.config import get_history_signing_key

    digest_hex = payload_digest_hex(legacy_canonical_bytes())
    message = b"\x00".join(
        (b"VSignal history capture", b"v1", b"CHART_REVIEW", digest_hex.encode("ascii"))
    )
    mac = hmac.new(get_history_signing_key(), message, hashlib.sha256).digest()
    encoded = base64.urlsafe_b64encode(mac).rstrip(b"=").decode("ascii")
    return f"v1.CHART_REVIEW.{digest_hex}.{encoded}"


# --- 1. the compatibility fix ---------------------------------------------


def test_v0_1_payload_canonicalizes_to_the_legacy_bytes():
    model = ChartReviewResult.model_validate(V0_1_ARTIFACT)
    assert canonicalize_artifact(model) == legacy_canonical_bytes()


def test_a_pre_a2c_token_still_verifies_after_the_upgrade():
    model = ChartReviewResult.model_validate(V0_1_ARTIFACT)
    assert verify_capture_token(
        legacy_token(),
        expected_artifact_type="CHART_REVIEW",
        canonical_payload=canonicalize_artifact(model),
    )


def test_the_projection_omits_the_v0_2_keys_entirely():
    """Not null/empty values -- absent. A v0.1 engine emitted no such
    key, and an explicit null would hash differently."""
    model = ChartReviewResult.model_validate(V0_1_ARTIFACT)
    payload = json.loads(canonicalize_artifact(model))
    reading = payload["ai_chart_reading"]["reading"]
    for field in V0_2_READING_FIELDS:
        assert field not in reading


# --- 2. the projection cannot launder unsigned content --------------------


def test_v0_1_token_with_fabricated_interpretation_is_rejected():
    """The attack the conditional projection exists to stop: reuse a
    valid v0.1 token while smuggling v0.2 content the signature never
    covered."""
    forged = json.loads(json.dumps(V0_1_ARTIFACT))
    forged["ai_chart_reading"]["reading"]["market_structure"] = {
        "value": {
            "trend_direction": "UPTREND",
            "swing_sequence": [],
            "phase": None,
            "momentum": None,
            "evidence": ["fabricated"],
        },
        "source": "IMAGE_EXTRACTION",
        "authoritative": False,
    }
    model = ChartReviewResult.model_validate(forged)
    canonical = canonicalize_artifact(model)

    # The fabricated block survives canonicalization -- it is not stripped --
    assert b"fabricated" in canonical
    # -- so the digest cannot match the v0.1 token, and the save fails closed.
    assert not verify_capture_token(
        legacy_token(), expected_artifact_type="CHART_REVIEW", canonical_payload=canonical
    )


@pytest.mark.parametrize("field", V0_2_READING_FIELDS)
def test_any_single_fabricated_field_defeats_the_legacy_token(field):
    forged = json.loads(json.dumps(V0_1_ARTIFACT))
    value = (
        {
            "value": {
                "trend_direction": "UNCLEAR",
                "swing_sequence": [],
                "phase": None,
                "momentum": None,
                "evidence": [],
            },
            "source": "IMAGE_EXTRACTION",
            "authoritative": False,
        }
        if field == "market_structure"
        else [
            {
                "value": {
                    "kind": "SUPPORT",
                    "lower": "1.0",
                    "upper": None,
                    "evidence": ["a line drawn across two prior lows"],
                    "interactions": [],
                    "invalidation": None,
                },
                "source": "IMAGE_EXTRACTION",
                "authoritative": False,
            }
        ]
        if field == "level_zones"
        else [
            {
                "value": {"name": "RSI", "reading": "58", "interpretation": None},
                "source": "IMAGE_EXTRACTION",
                "authoritative": False,
            }
        ]
        if field == "indicator_readings"
        else [
            {
                "value": {
                    "bias": "BULLISH",
                    "evidence": ["price is holding above the drawn support"],
                    "trigger": "a break above the marked swing high",
                    "confirmation": None,
                    "invalidation": "a close back under the support zone",
                },
                "source": "IMAGE_EXTRACTION",
                "authoritative": False,
            }
        ]
    )
    forged["ai_chart_reading"]["reading"][field] = value
    model = ChartReviewResult.model_validate(forged)
    assert not verify_capture_token(
        legacy_token(),
        expected_artifact_type="CHART_REVIEW",
        canonical_payload=canonicalize_artifact(model),
    )


def test_relabelling_a_v0_2_artifact_as_v0_1_does_not_help():
    """Downgrading only the label changes the payload, so a token minted
    for either real version fails."""
    relabelled = json.loads(json.dumps(V0_1_ARTIFACT))
    relabelled["provenance"]["schema_version"] = CHART_READING_SCHEMA_VERSION
    model = ChartReviewResult.model_validate(relabelled)
    assert not verify_capture_token(
        legacy_token(),
        expected_artifact_type="CHART_REVIEW",
        canonical_payload=canonicalize_artifact(model),
    )


def test_disagreeing_versions_are_not_reconciled():
    """Provenance says v0.1, the reading says v0.2. The signing path does
    not guess which is true; it projects nothing."""
    mixed = json.loads(json.dumps(V0_1_ARTIFACT))
    mixed["ai_chart_reading"]["schema_version"] = CHART_READING_SCHEMA_VERSION
    model = ChartReviewResult.model_validate(mixed)
    payload = json.loads(canonicalize_artifact(model))
    assert "level_zones" in payload["ai_chart_reading"]["reading"]


def test_projection_never_mutates_its_input():
    original = json.loads(json.dumps(V0_1_ARTIFACT))
    snapshot = json.loads(json.dumps(original))
    project_chart_review_payload(original)
    assert original == snapshot


def test_a_failure_result_needs_no_projection():
    """A non-AVAILABLE result carries no reading, so both versions
    serialize identically and the legacy path is a no-op."""
    failed = {
        "status": "PROVIDER_ERROR",
        "provenance": V0_1_ARTIFACT["provenance"],
        "authoritative_market_snapshot": V0_1_ARTIFACT["authoritative_market_snapshot"],
        "classification": None,
        "warnings": [],
        "ai_chart_reading": None,
        "failure_detail": "chart vision provider error",
        "failure_code": None,
    }
    assert project_chart_review_payload(failed) == failed


# --- 3. nothing else about verification moved -----------------------------


def test_a_current_v0_2_artifact_signs_and_verifies_normally():
    current = json.loads(json.dumps(V0_1_ARTIFACT))
    current["provenance"]["schema_version"] = CHART_READING_SCHEMA_VERSION
    current["ai_chart_reading"]["schema_version"] = CHART_READING_SCHEMA_VERSION
    model = ChartReviewResult.model_validate(current)

    token = sign_artifact("CHART_REVIEW", model)
    assert token is not None
    assert verify_capture_token(
        token, expected_artifact_type="CHART_REVIEW", canonical_payload=canonicalize_artifact(model)
    )
    # The current version keeps its v0.2 keys in the signed payload.
    payload = json.loads(canonicalize_artifact(model))
    for field in V0_2_READING_FIELDS:
        assert field in payload["ai_chart_reading"]["reading"]


def test_a_tampered_payload_still_fails_under_a_valid_token():
    model = ChartReviewResult.model_validate(V0_1_ARTIFACT)
    token = sign_artifact("CHART_REVIEW", model)

    tampered = json.loads(json.dumps(V0_1_ARTIFACT))
    tampered["authoritative_market_snapshot"]["technical_bias"] = "SELL"
    assert not verify_capture_token(
        token,
        expected_artifact_type="CHART_REVIEW",
        canonical_payload=canonicalize_artifact(ChartReviewResult.model_validate(tampered)),
    )


def test_a_tampered_mac_still_fails():
    token = legacy_token()
    version, artifact_type, digest, mac = token.split(".")
    flipped = ("A" if mac[0] != "A" else "B") + mac[1:]
    model = ChartReviewResult.model_validate(V0_1_ARTIFACT)
    assert not verify_capture_token(
        f"{version}.{artifact_type}.{digest}.{flipped}",
        expected_artifact_type="CHART_REVIEW",
        canonical_payload=canonicalize_artifact(model),
    )


def test_cross_artifact_type_replay_still_fails():
    model = ChartReviewResult.model_validate(V0_1_ARTIFACT)
    assert not verify_capture_token(
        legacy_token(),
        expected_artifact_type="ANALYSIS",
        canonical_payload=canonicalize_artifact(model),
    )


def test_a_token_signed_with_another_key_still_fails(monkeypatch: pytest.MonkeyPatch):
    token = legacy_token()
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "an-entirely-different-signing-key-value")
    model = ChartReviewResult.model_validate(V0_1_ARTIFACT)
    assert not verify_capture_token(
        token, expected_artifact_type="CHART_REVIEW", canonical_payload=canonicalize_artifact(model)
    )


# --- stored History replay (provider-free, no database) -------------------


def _store_and_replay(artifact: dict) -> ChartReviewResult:
    """Mirror exactly what `history.service` persists and replays: the
    canonical bytes become the stored `payload_json` string, and a read
    re-validates that string through the artifact model
    (`service.py` `_entry_dict_to_detail`). No database is involved, so
    this runs everywhere; the DB-backed path is covered by the
    `requires_db` suite."""
    model = ChartReviewResult.model_validate(artifact)
    payload_json = canonicalize_artifact(model).decode("utf-8")
    return ChartReviewResult.model_validate(json.loads(payload_json))


def test_a_stored_v0_1_artifact_replays_unchanged():
    replayed = _store_and_replay(V0_1_ARTIFACT)
    assert replayed.status.value == "AVAILABLE"
    assert replayed.classification.value == "MATCH"
    assert replayed.provenance.schema_version == LEGACY_CHART_READING_SCHEMA_VERSION
    # The v0.2 fields come back as their defaults, never invented.
    reading = replayed.ai_chart_reading.reading
    assert reading.market_structure is None
    assert reading.level_zones == ()
    assert reading.indicator_readings == ()
    assert reading.conditional_scenarios == ()


def test_replaying_a_stored_v0_1_artifact_is_idempotent():
    """Replay must be a fixed point: re-canonicalizing what was read back
    reproduces the same stored bytes and the same digest, so a second
    save of a replayed artifact is not a different artifact."""
    first = canonicalize_artifact(ChartReviewResult.model_validate(V0_1_ARTIFACT))
    second = canonicalize_artifact(ChartReviewResult.model_validate(json.loads(first)))
    assert first == second
    assert payload_digest_hex(first) == payload_digest_hex(second)


def test_a_stored_v0_2_artifact_replays_with_its_interpretation():
    current = json.loads(json.dumps(V0_1_ARTIFACT))
    current["provenance"]["schema_version"] = CHART_READING_SCHEMA_VERSION
    current["ai_chart_reading"]["schema_version"] = CHART_READING_SCHEMA_VERSION
    current["ai_chart_reading"]["reading"]["market_structure"] = {
        "value": {
            "trend_direction": "UPTREND",
            "swing_sequence": ["HIGHER_LOW"],
            "phase": None,
            "momentum": None,
            "evidence": ["a rising sequence of swing lows is visible"],
        },
        "source": "IMAGE_EXTRACTION",
        "authoritative": False,
    }
    replayed = _store_and_replay(current)
    structure = replayed.ai_chart_reading.reading.market_structure
    assert structure.value.trend_direction.value == "UPTREND"
    assert structure.authoritative is False
