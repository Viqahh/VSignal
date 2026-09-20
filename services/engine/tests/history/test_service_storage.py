"""A5 History storage — DB-gated integration tests (§41).

Exercises `app.history.service.save_artifact`/`get_detail` against a
real, disposable PostgreSQL database, using genuine engine-produced
artifacts/capture tokens obtained by driving the real accepted A3
routes (`tests.history.conftest.get_signed_*_response`).
"""

from __future__ import annotations

import json
from uuid import uuid4

from fastapi.testclient import TestClient

from app.history import service
from app.history.errors import HistoryUnavailable, InvalidHistoryCapture
from app.history.models import HistoryArtifactType
from app.main import app

from .conftest import (
    get_signed_analysis_response,
    get_signed_chart_review_response,
    get_signed_explanation_response,
    make_session_header,
    requires_db,
)

pytestmark = requires_db


def _client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def test_save_and_get_analysis_round_trip(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    owner_key = "a" * 64

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    assert detail.artifact_type == HistoryArtifactType.ANALYSIS
    assert detail.symbol == "BTCUSDT"
    assert detail.artifact.model_dump(mode="json") == body

    fetched = service.get_detail(owner_key=owner_key, entry_id=detail.id)
    assert fetched.artifact.model_dump(mode="json") == body


def test_save_and_get_explanation_round_trip(signing_key):
    client = _client()
    body, token = get_signed_explanation_response(client, ai_outcome="AVAILABLE")
    owner_key = "b" * 64

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.EXPLANATION,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    assert detail.artifact_type == HistoryArtifactType.EXPLANATION
    fetched = service.get_detail(owner_key=owner_key, entry_id=detail.id)
    assert fetched.artifact.model_dump(mode="json") == body


def test_save_and_get_chart_review_round_trip(signing_key):
    client = _client()
    body, token = get_signed_chart_review_response(client, ai_outcome="AVAILABLE")
    owner_key = "c" * 64

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.CHART_REVIEW,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    assert detail.artifact_type == HistoryArtifactType.CHART_REVIEW
    fetched = service.get_detail(owner_key=owner_key, entry_id=detail.id)
    assert fetched.artifact.model_dump(mode="json") == body


def test_no_trade_analysis_save(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client, no_trade=True)
    assert body["technical_analysis"]["technical_bias"] == "NO_TRADE"
    owner_key = "d" * 64

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    assert detail.artifact.technical_analysis.technical_bias.value == "NO_TRADE"


def test_risk_unavailable_analysis_save(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    assert body["risk_scenario"]["status"] == "UNAVAILABLE_NO_REFERENCE_ENTRY"
    owner_key = "e" * 64

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    assert detail.artifact.risk_scenario.status.value == "UNAVAILABLE_NO_REFERENCE_ENTRY"


def test_ai_timeout_explanation_save_preserves_deterministic_analysis(signing_key):
    client = _client()
    body, token = get_signed_explanation_response(client, ai_outcome="TIMEOUT")
    assert body["ai_explanation"]["status"] == "TIMEOUT"
    owner_key = "f" * 64

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.EXPLANATION,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    assert detail.artifact.ai_explanation.status.value == "TIMEOUT"
    assert detail.artifact.analysis.market_overview.symbol == "BTCUSDT"


def test_chart_provider_error_save_preserves_authoritative_snapshot(signing_key):
    client = _client()
    body, token = get_signed_chart_review_response(client, ai_outcome="PROVIDER_ERROR")
    assert body["status"] == "PROVIDER_ERROR"
    owner_key = "1" + "a" * 63

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.CHART_REVIEW,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    assert detail.artifact.status.value == "PROVIDER_ERROR"
    assert detail.artifact.authoritative_market_snapshot.symbol == "BTCUSDT"


def test_decimal_and_timestamp_fidelity_round_trip(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    owner_key = "2" + "b" * 63

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    fetched = service.get_detail(owner_key=owner_key, entry_id=detail.id)
    original_close = body["market_overview"]["latest_closed_candle"]["close"]
    assert isinstance(original_close, str)
    assert str(fetched.artifact.market_overview.latest_closed_candle.close) == original_close
    original_as_of = body["market_overview"]["market_data_as_of"]
    round_tripped = fetched.artifact.model_dump(mode="json")
    assert round_tripped["market_overview"]["market_data_as_of"] == original_as_of


def test_versions_preserved(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    owner_key = "3" + "c" * 63

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    assert detail.artifact.versions.feature_version == body["versions"]["feature_version"]
    assert detail.artifact.versions.strategy_version == body["versions"]["strategy_version"]
    assert detail.artifact.versions.risk_version == body["versions"]["risk_version"]


def test_payload_digest_matches_canonical_payload(signing_key):
    from sqlalchemy import select

    from app.history.models import validate_artifact
    from app.history.schema import history_entries
    from app.history.signing import canonicalize_artifact, payload_digest_hex
    from app.persistence.db import get_engine

    client = _client()
    body, token = get_signed_analysis_response(client)
    owner_key = "4" + "d" * 63

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    model = validate_artifact(HistoryArtifactType.ANALYSIS, body)
    expected_digest = payload_digest_hex(canonicalize_artifact(model))

    with get_engine().connect() as conn:
        row = conn.execute(
            select(history_entries).where(history_entries.c.id == detail.id)
        ).one()
    assert row.payload_digest == expected_digest
    assert json.loads(row.payload_json) == json.loads(canonicalize_artifact(model))


def _count_history_entries() -> int:
    from sqlalchemy import func, select

    from app.history.schema import history_entries
    from app.persistence.db import get_engine

    with get_engine().connect() as conn:
        return conn.execute(select(func.count()).select_from(history_entries)).scalar_one()


def test_missing_signing_key_raises_history_unavailable_not_invalid_capture(
    signing_key, monkeypatch
):
    """D100 Finding 1: a server signing-configuration problem must raise
    `HistoryUnavailable`, never `InvalidHistoryCapture`, even when the
    caller supplies a token that was genuinely valid under a
    previously-configured key -- and must write nothing."""
    client = _client()
    body, token = get_signed_analysis_response(client)
    assert token is not None
    owner_key = "6" + "f" * 63
    before = _count_history_entries()

    monkeypatch.delenv("VSIGNAL_HISTORY_SIGNING_KEY", raising=False)
    try:
        service.save_artifact(
            owner_key=owner_key,
            artifact_type=HistoryArtifactType.ANALYSIS,
            raw_artifact=body,
            capture_token=token,
            idempotency_key=uuid4(),
        )
        raise AssertionError("expected HistoryUnavailable")
    except HistoryUnavailable:
        pass
    assert _count_history_entries() == before


def test_blank_signing_key_raises_history_unavailable(signing_key, monkeypatch):
    client = _client()
    body, token = get_signed_analysis_response(client)
    assert token is not None
    owner_key = "7" + "a" * 63
    before = _count_history_entries()

    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "   ")
    try:
        service.save_artifact(
            owner_key=owner_key,
            artifact_type=HistoryArtifactType.ANALYSIS,
            raw_artifact=body,
            capture_token=token,
            idempotency_key=uuid4(),
        )
        raise AssertionError("expected HistoryUnavailable")
    except HistoryUnavailable:
        pass
    assert _count_history_entries() == before


def test_missing_signing_key_with_no_token_still_raises_history_unavailable(
    signing_key, monkeypatch
):
    """The server-unavailable check must run first: a misconfigured
    server must never claim an absent client token was invalid."""
    client = _client()
    body, _token = get_signed_analysis_response(client)
    owner_key = "8" + "b" * 63
    before = _count_history_entries()

    monkeypatch.delenv("VSIGNAL_HISTORY_SIGNING_KEY", raising=False)
    try:
        service.save_artifact(
            owner_key=owner_key,
            artifact_type=HistoryArtifactType.ANALYSIS,
            raw_artifact=body,
            capture_token=None,
            idempotency_key=uuid4(),
        )
        raise AssertionError("expected HistoryUnavailable")
    except HistoryUnavailable:
        pass
    assert _count_history_entries() == before


def test_signing_key_available_but_token_missing_raises_invalid_capture_not_unavailable(
    signing_key,
):
    """The inverse of the above: when signing IS available, a missing
    token is a genuine CLIENT error, not a server-unavailability."""
    client = _client()
    body, _token = get_signed_analysis_response(client)
    owner_key = "9" + "c" * 63
    before = _count_history_entries()

    try:
        service.save_artifact(
            owner_key=owner_key,
            artifact_type=HistoryArtifactType.ANALYSIS,
            raw_artifact=body,
            capture_token=None,
            idempotency_key=uuid4(),
        )
        raise AssertionError("expected InvalidHistoryCapture")
    except InvalidHistoryCapture:
        pass
    assert _count_history_entries() == before


def test_no_raw_image_session_or_capture_token_persisted(signing_key):
    from sqlalchemy import select

    from app.history.schema import history_entries
    from app.persistence.db import get_engine

    client = _client()
    body, token = get_signed_chart_review_response(client, ai_outcome="AVAILABLE")
    owner_key = "5" + "e" * 63
    session_header = make_session_header()

    detail = service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.CHART_REVIEW,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    with get_engine().connect() as conn:
        row = conn.execute(
            select(history_entries).where(history_entries.c.id == detail.id)
        ).one()
    payload_text = row.payload_json
    assert token not in payload_text
    assert session_header not in payload_text
    assert "base64" not in payload_text.lower()
    # No column in the schema stores a raw image or the raw session bearer.
    assert "image_bytes" not in history_entries.c
    assert "screenshot" not in history_entries.c
    assert "session_token" not in history_entries.c
    assert "raw_session" not in history_entries.c
