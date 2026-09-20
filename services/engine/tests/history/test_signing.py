"""History Capture Token signing/verification — fully offline, no
network, no database (§42)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.analysis.models import (
    AnalysisVersions,
    DecisionSupportAnalysis,
    MarketOverview,
    RiskScenario,
    RiskScenarioStatus,
    TechnicalAnalysis,
)
from app.features.models import FeatureRow
from app.history import signing
from app.market_data.models import Candle
from app.signals.models import Direction


def _candle() -> Candle:
    return Candle(
        symbol="BTCUSDT",
        timeframe="H1",
        open_time=datetime(2024, 6, 1, tzinfo=UTC),
        close_time=datetime(2024, 6, 1, 0, 59, 59, 999000, tzinfo=UTC),
        open=Decimal("100"),
        high=Decimal("110"),
        low=Decimal("90"),
        close=Decimal("105"),
        volume=Decimal("10"),
        quote_volume=Decimal("1000"),
        trade_count=5,
        is_closed=True,
        fetched_at=datetime(2024, 6, 1, 1, 0, tzinfo=UTC),
    )


def _feature_row() -> FeatureRow:
    return FeatureRow(
        feature_version="features-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        open_time=datetime(2024, 6, 1, tzinfo=UTC),
        ema20=100.0, ema50=100.0, ema100=100.0, ema20_slope=0.0, ema50_slope=0.0,
        close_vs_ema20=0.0, close_vs_ema50=0.0, close_vs_ema100=0.0, rsi14=50.0,
        atr14=4.0, atr14_pct=0.04,
        bb_middle20=100.0, bb_upper20_2=102.0, bb_lower20_2=98.0,
        bb_position20=0.5, bb_width20=0.04, return_volatility20=0.01,
        adx14=10.0, plus_di14=10.0, minus_di14=10.0,
        structure_high20=101.0, structure_low20=99.0,
        distance_to_structure_high20=0.05, distance_to_structure_low20=0.05,
        breakout_high20=False, breakdown_low20=False,
        volume_change_1=0.0, volume_zscore20=0.0,
        return_1=0.0, return_3=0.0, return_12=0.0, return_24h_equivalent=0.0,
        is_ready=True,
    )


def _analysis() -> DecisionSupportAnalysis:
    candle = _candle()
    return DecisionSupportAnalysis(
        contract_version="decision-support-analysis-v0.1",
        market_overview=MarketOverview(
            symbol="BTCUSDT",
            timeframe="H1",
            latest_closed_candle=candle,
            features=_feature_row(),
            market_data_as_of=candle.close_time,
            market_data_provider="BINANCE",
        ),
        technical_analysis=TechnicalAnalysis(
            technical_bias=Direction.BUY,
            technical_score=5,
            signal_strength=80,
            contributions=(),
            quality_notes=(),
        ),
        risk_scenario=RiskScenario(
            status=RiskScenarioStatus.UNAVAILABLE_NO_REFERENCE_ENTRY,
            analysis_price=candle.close,
        ),
        versions=AnalysisVersions(
            contract_version="decision-support-analysis-v0.1",
            feature_version="features-v0.1",
            strategy_version="trend-baseline-v0.1",
            risk_version="risk-v0.1",
        ),
    )


@pytest.fixture(autouse=True)
def _signing_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "k" * 32)


def test_valid_analysis_sign_and_verify_round_trips():
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    canonical = signing.canonicalize_artifact(model)
    assert signing.verify_capture_token(
        token, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_payload_mutation_fails_verification():
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    canonical = signing.canonicalize_artifact(model)
    mutated = canonical[:-1] + (b"0" if canonical[-1:] != b"0" else b"1")
    assert not signing.verify_capture_token(
        token, expected_artifact_type="ANALYSIS", canonical_payload=mutated
    )


def test_artifact_type_swap_fails_cross_type_replay():
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    canonical = signing.canonicalize_artifact(model)
    assert not signing.verify_capture_token(
        token, expected_artifact_type="EXPLANATION", canonical_payload=canonical
    )


def test_token_with_swapped_artifact_type_label_fails():
    """Even if an attacker directly edits the token string's ARTIFACT_TYPE
    segment (not just the request's declared type), the MAC -- computed
    over the domain-separated artifact type -- no longer matches."""
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    version, _, digest_hex, mac = token.split(".")
    forged = f"{version}.EXPLANATION.{digest_hex}.{mac}"
    canonical = signing.canonicalize_artifact(model)
    assert not signing.verify_capture_token(
        forged, expected_artifact_type="EXPLANATION", canonical_payload=canonical
    )


def test_truncated_token_fails():
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    truncated = token[:-5]
    canonical = signing.canonicalize_artifact(model)
    assert not signing.verify_capture_token(
        truncated, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_invalid_base64_mac_fails():
    model = _analysis()
    canonical = signing.canonicalize_artifact(model)
    digest_hex = signing.payload_digest_hex(canonical)
    forged = f"v1.ANALYSIS.{digest_hex}.not!!valid!!base64"
    assert not signing.verify_capture_token(
        forged, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_bad_digest_fails():
    model = _analysis()
    canonical = signing.canonicalize_artifact(model)
    forged = "v1.ANALYSIS." + ("0" * 64) + ".AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    assert not signing.verify_capture_token(
        forged, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_wrong_key_fails(monkeypatch: pytest.MonkeyPatch):
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "different-key-32-bytes-long-xxx!")
    canonical = signing.canonicalize_artifact(model)
    assert not signing.verify_capture_token(
        token, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_secret_never_appears_in_token(monkeypatch: pytest.MonkeyPatch):
    secret = "super-secret-key-that-must-not-leak-32b"
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", secret)
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    assert secret not in token


def test_missing_key_returns_none_not_exception(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VSIGNAL_HISTORY_SIGNING_KEY", raising=False)
    model = _analysis()
    assert signing.sign_artifact("ANALYSIS", model) is None
    canonical = signing.canonicalize_artifact(model)
    forged_token = "v1.ANALYSIS." + ("a" * 64) + ".x"
    assert not signing.verify_capture_token(
        forged_token, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_parse_capture_token_rejects_oversized_input():
    huge = "v1.ANALYSIS." + ("a" * 64) + "." + ("b" * 1000)
    assert signing.parse_capture_token(huge) is None


def test_padded_mac_variant_is_rejected():
    """D100 Finding 4: a real, otherwise-valid token whose MAC segment is
    re-encoded with standard base64 padding (`=`) must be rejected, not
    silently accepted by a lenient decoder."""
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    version, artifact_type, digest_hex, mac_b64 = token.split(".")
    padding = "=" * (-len(mac_b64) % 4)
    padded = f"{version}.{artifact_type}.{digest_hex}.{mac_b64}{padding}"
    canonical = signing.canonicalize_artifact(model)
    assert not signing.verify_capture_token(
        padded, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_standard_base64_alphabet_mac_variant_is_rejected():
    """D100 Finding 4: a MAC re-encoded with the standard base64 alphabet
    (`+`/`/` instead of `-`/`_`) must be rejected outright."""
    import base64

    from app.history._strict_b64url import strict_b64url_decode

    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    version, artifact_type, digest_hex, mac_b64 = token.split(".")
    raw_mac = strict_b64url_decode(mac_b64)
    assert raw_mac is not None
    standard_b64 = base64.b64encode(raw_mac).decode("ascii")
    forged = f"{version}.{artifact_type}.{digest_hex}.{standard_b64}"
    canonical = signing.canonicalize_artifact(model)
    assert not signing.verify_capture_token(
        forged, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_noncanonical_trailing_bits_mac_variant_is_rejected():
    """D100 Finding 4: an alternate base64url encoding of the same MAC
    bytes that sets otherwise-ignored trailing bits differently must be
    rejected by the round-trip re-encode check, not silently decoded to
    the same bytes."""
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    version, artifact_type, digest_hex, mac_b64 = token.split(".")
    assert len(mac_b64) % 4 == 3, "SHA-256 digest base64url length must leave one pad slot"
    canonical_last_char = mac_b64[-1]
    alt_last_char = "A" if canonical_last_char != "A" else "B"
    tampered_b64 = mac_b64[:-1] + alt_last_char
    canonical = signing.canonicalize_artifact(model)
    forged = f"{version}.{artifact_type}.{digest_hex}.{tampered_b64}"
    assert not signing.verify_capture_token(
        forged, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_malformed_mac_disallowed_characters_rejected():
    """D100 Finding 4: `+`, `/`, and `=` must never be accepted anywhere
    in the MAC segment."""
    model = _analysis()
    token = signing.sign_artifact("ANALYSIS", model)
    assert token is not None
    version, artifact_type, digest_hex, mac_b64 = token.split(".")
    for bad_char_variant in (
        mac_b64[:-1] + "+",
        mac_b64[:-1] + "/",
        mac_b64 + "=",
    ):
        forged = f"{version}.{artifact_type}.{digest_hex}.{bad_char_variant}"
        canonical = signing.canonicalize_artifact(model)
        assert not signing.verify_capture_token(
            forged, expected_artifact_type="ANALYSIS", canonical_payload=canonical
        )


def test_explanation_and_chart_review_sign_and_verify(monkeypatch: pytest.MonkeyPatch):
    # Only structural sanity here -- the full realistic-artifact
    # sign/verify path for EXPLANATION/CHART_REVIEW is exercised through
    # the real routes in tests/history/test_capture_via_routes.py.
    for artifact_type in ("EXPLANATION", "CHART_REVIEW"):
        model = _analysis()  # any frozen pydantic model works for this structural check
        token = signing.sign_artifact(artifact_type, model)  # type: ignore[arg-type]
        assert token is not None
        canonical = signing.canonicalize_artifact(model)
        assert signing.verify_capture_token(
            token, expected_artifact_type=artifact_type, canonical_payload=canonical  # type: ignore[arg-type]
        )
