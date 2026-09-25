"""A5 History service — the one place capture verification, canonical
artifact storage, idempotency, owner isolation, and append-only
constraints all come together.

No historical read ever recomputes market data or calls an AI provider:
`get_detail()` only ever replays the persisted canonical `payload_json`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.analysis.models import DecisionSupportAnalysis
from app.api.ai_models import ExplanationHttpResponse
from app.chart_review.models import ChartReviewResult
from app.cross_asset.runtime import CrossAssetAnalysis
from app.multi_strategy.analysis import DecisionSupportAnalysisV3
from app.persistence.db import get_engine
from app.persistence.errors import PersistenceConfigurationError

from . import HISTORY_SCHEMA_VERSION
from . import repository as repo
from .config import get_history_signing_key
from .cursor import decode_cursor, encode_cursor
from .errors import (
    HistoryDataIntegrityError,
    HistoryIdempotencyConflict,
    HistoryNoteConflict,
    HistoryNotFound,
    HistoryUnavailable,
    InvalidHistoryCapture,
    InvalidHistoryCursor,
)
from .models import (
    HistoryArtifactType,
    HistoryEntryDetail,
    HistoryEntrySummary,
    HistoryListResponse,
    HistoryNoteRevisionPublic,
    validate_artifact,
)
from .signing import canonicalize_artifact, payload_digest_hex, verify_capture_token

LIST_LIMIT_DEFAULT = 20
LIST_LIMIT_MAX = 50

_ARTIFACT_MODEL_BY_TYPE: dict[HistoryArtifactType, type[BaseModel]] = {
    HistoryArtifactType.ANALYSIS: DecisionSupportAnalysis,
    HistoryArtifactType.EXPLANATION: ExplanationHttpResponse,
    HistoryArtifactType.CHART_REVIEW: ChartReviewResult,
    HistoryArtifactType.CROSS_ASSET_ANALYSIS: CrossAssetAnalysis,
    HistoryArtifactType.ANALYSIS_V3: DecisionSupportAnalysisV3,
}


@dataclass(frozen=True)
class _Summary:
    artifact_contract_version: str
    symbol: str
    timeframe: str
    analysis_open_time: datetime
    market_data_as_of: datetime
    market_data_provider: str
    data_observation: str | None
    technical_bias: str | None
    feature_version: str | None
    strategy_version: str | None
    risk_version: str | None
    risk_status: str | None
    artifact_status: str | None
    reconciliation_classification: str | None
    image_digest: str | None


def _summarize(artifact_type: HistoryArtifactType, model: BaseModel) -> _Summary:
    if artifact_type is HistoryArtifactType.ANALYSIS_V3:
        analysis_v3: DecisionSupportAnalysisV3 = model  # type: ignore[assignment]
        mo = analysis_v3.market_overview
        decision = analysis_v3.strategy_analysis.decision
        return _Summary(
            artifact_contract_version=analysis_v3.contract_version,
            symbol=mo.symbol,
            timeframe=mo.timeframe,
            analysis_open_time=mo.latest_closed_candle.open_time,
            market_data_as_of=mo.market_data_as_of,
            market_data_provider=mo.market_data_provider,
            data_observation=mo.market_data_as_of.isoformat(),
            technical_bias=None if decision is None else decision.direction.value,
            feature_version=analysis_v3.versions.feature_version,
            strategy_version=analysis_v3.versions.strategy_version,
            risk_version=analysis_v3.versions.risk_version,
            risk_status=analysis_v3.risk_scenario.status.value,
            artifact_status=analysis_v3.strategy_analysis.status.value,
            reconciliation_classification=None,
            image_digest=None,
        )
    if artifact_type is HistoryArtifactType.ANALYSIS:
        analysis: DecisionSupportAnalysis = model  # type: ignore[assignment]
        mo = analysis.market_overview
        return _Summary(
            artifact_contract_version=analysis.contract_version,
            symbol=mo.symbol,
            timeframe=mo.timeframe,
            analysis_open_time=mo.latest_closed_candle.open_time,
            market_data_as_of=mo.market_data_as_of,
            market_data_provider=mo.market_data_provider,
            data_observation=mo.market_data_as_of.isoformat(),
            technical_bias=str(analysis.technical_analysis.technical_bias),
            feature_version=analysis.versions.feature_version,
            strategy_version=analysis.versions.strategy_version,
            risk_version=analysis.versions.risk_version,
            risk_status=str(analysis.risk_scenario.status),
            artifact_status=None,
            reconciliation_classification=None,
            image_digest=None,
        )
    if artifact_type is HistoryArtifactType.EXPLANATION:
        explanation: ExplanationHttpResponse = model  # type: ignore[assignment]
        analysis = explanation.analysis
        mo = analysis.market_overview
        provenance = explanation.ai_explanation.provenance
        contract_version = (
            provenance.contract_version if provenance is not None else analysis.contract_version
        )
        return _Summary(
            artifact_contract_version=contract_version,
            symbol=mo.symbol,
            timeframe=mo.timeframe,
            analysis_open_time=mo.latest_closed_candle.open_time,
            market_data_as_of=mo.market_data_as_of,
            market_data_provider=mo.market_data_provider,
            data_observation=mo.market_data_as_of.isoformat(),
            technical_bias=str(analysis.technical_analysis.technical_bias),
            feature_version=analysis.versions.feature_version,
            strategy_version=analysis.versions.strategy_version,
            risk_version=analysis.versions.risk_version,
            risk_status=str(analysis.risk_scenario.status),
            artifact_status=str(explanation.ai_explanation.status),
            reconciliation_classification=None,
            image_digest=None,
        )
    if artifact_type is HistoryArtifactType.CROSS_ASSET_ANALYSIS:
        cross_asset: CrossAssetAnalysis = model  # type: ignore[assignment]
        return _Summary(
            artifact_contract_version=cross_asset.contract_version,
            symbol=cross_asset.instrument,
            timeframe=cross_asset.timeframe or "D1",
            analysis_open_time=cross_asset.generated_at,
            market_data_as_of=cross_asset.generated_at,
            market_data_provider=cross_asset.provider,
            data_observation=cross_asset.latest_observation,
            technical_bias=cross_asset.direction.value,
            feature_version=cross_asset.feature_version,
            strategy_version=cross_asset.strategy_used.value,
            risk_version=cross_asset.risk_version,
            risk_status=(
                "AVAILABLE" if cross_asset.direction.value != "NO_TRADE" else "NO_ACTIONABLE_LEVELS"
            ),
            artifact_status=cross_asset.explanation.status.value,
            reconciliation_classification=None,
            image_digest=None,
        )
    # CHART_REVIEW
    chart: ChartReviewResult = model  # type: ignore[assignment]
    snapshot = chart.authoritative_market_snapshot
    return _Summary(
        artifact_contract_version=chart.provenance.contract_version,
        symbol=snapshot.symbol,
        timeframe=snapshot.timeframe,
        analysis_open_time=chart.provenance.analysis_open_time,
        market_data_as_of=snapshot.market_data_as_of,
        market_data_provider=snapshot.market_data_provider,
        data_observation=snapshot.market_data_as_of.isoformat(),
        technical_bias=snapshot.technical_bias,
        feature_version=snapshot.feature_version,
        strategy_version=snapshot.strategy_version,
        risk_version=None,
        risk_status=None,
        artifact_status=str(chart.status),
        reconciliation_classification=(
            None if chart.classification is None else str(chart.classification)
        ),
        image_digest=chart.provenance.image_digest,
    )


def _entry_dict_to_summary(entry: dict) -> HistoryEntrySummary:
    return HistoryEntrySummary(
        id=entry["id"],
        artifact_type=HistoryArtifactType(entry["artifact_type"]),
        symbol=entry["symbol"],
        timeframe=entry["timeframe"],
        technical_bias=entry["technical_bias"],
        market_data_as_of=entry["market_data_as_of"],
        data_observation=entry.get("data_observation"),
        saved_at=entry["saved_at"],
        artifact_status=entry["artifact_status"],
        risk_status=entry["risk_status"],
        reconciliation_classification=entry["reconciliation_classification"],
        feature_version=entry["feature_version"],
        strategy_version=entry["strategy_version"],
        risk_version=entry["risk_version"],
    )


def _reconstruct_artifact(entry: dict) -> BaseModel:
    artifact_type = HistoryArtifactType(entry["artifact_type"])
    model_cls = _ARTIFACT_MODEL_BY_TYPE[artifact_type]
    try:
        raw = json.loads(entry["payload_json"])
        return model_cls.model_validate(raw)
    except (ValidationError, ValueError, TypeError) as exc:
        raise HistoryDataIntegrityError(
            "stored history artifact failed schema validation on read-back"
        ) from exc


def _entry_dict_to_detail(entry: dict, *, latest_note: dict | None) -> HistoryEntryDetail:
    artifact = _reconstruct_artifact(entry)
    note = (
        None
        if latest_note is None
        else HistoryNoteRevisionPublic(
            revision=latest_note["revision"],
            note_text=latest_note["note_text"],
            created_at=latest_note["created_at"],
        )
    )
    return HistoryEntryDetail(
        id=entry["id"],
        artifact_type=HistoryArtifactType(entry["artifact_type"]),
        symbol=entry["symbol"],
        timeframe=entry["timeframe"],
        saved_at=entry["saved_at"],
        artifact=artifact,
        latest_note=note,
    )


def save_artifact(
    *,
    owner_key: str,
    artifact_type: HistoryArtifactType,
    raw_artifact: dict,
    capture_token: str | None,
    idempotency_key: UUID,
) -> HistoryEntryDetail:
    # D100 (Finding 1): a server-side signing-configuration problem
    # (absent/blank/too-short key) is a SERVER unavailability, never a
    # CLIENT capture-token error -- `verify_capture_token()` itself
    # returns `False` for both "signing unavailable" and "token
    # invalid", so this check must happen here, before either the
    # missing-token or the verification-failure branch, or a
    # misconfigured server would incorrectly tell every client its own
    # capture token was invalid.
    if get_history_signing_key() is None:
        raise HistoryUnavailable("history capture verification is unavailable")

    if capture_token is None:
        raise InvalidHistoryCapture("a valid history capture token is required to save")

    model = validate_artifact(artifact_type, raw_artifact)
    canonical = canonicalize_artifact(model)
    if not verify_capture_token(
        capture_token, expected_artifact_type=artifact_type.value, canonical_payload=canonical
    ):
        raise InvalidHistoryCapture("history capture token verification failed")

    summary = _summarize(artifact_type, model)
    digest_hex = payload_digest_hex(canonical)

    values = {
        "id": uuid4(),
        "owner_key": owner_key,
        "history_schema_version": HISTORY_SCHEMA_VERSION,
        "artifact_type": artifact_type.value,
        "artifact_contract_version": summary.artifact_contract_version,
        "symbol": summary.symbol,
        "timeframe": summary.timeframe,
        "analysis_open_time": summary.analysis_open_time,
        "market_data_as_of": summary.market_data_as_of,
        "market_data_provider": summary.market_data_provider,
        "data_observation": summary.data_observation,
        "technical_bias": summary.technical_bias,
        "feature_version": summary.feature_version,
        "strategy_version": summary.strategy_version,
        "risk_version": summary.risk_version,
        "risk_status": summary.risk_status,
        "artifact_status": summary.artifact_status,
        "reconciliation_classification": summary.reconciliation_classification,
        "image_digest": summary.image_digest,
        "payload_json": canonical.decode("utf-8"),
        "payload_digest": digest_hex,
        "idempotency_key": idempotency_key,
    }

    try:
        engine = get_engine()
        with engine.begin() as conn:
            inserted = repo.insert_history_entry(conn, values)
            if inserted is not None:
                return _entry_dict_to_detail(inserted, latest_note=None)
            existing = repo.find_entry_by_idempotency_key(
                conn, owner_key=owner_key, idempotency_key=idempotency_key
            )
    except (SQLAlchemyError, PersistenceConfigurationError) as exc:
        raise HistoryUnavailable("history storage is unavailable") from exc

    if existing is None:
        # Should be unreachable: the conflicting row must exist for
        # on_conflict_do_nothing to have fired. Treated as unavailable
        # rather than a 500 leak.
        raise HistoryUnavailable("history storage is unavailable")
    if existing["payload_digest"] != digest_hex:
        raise HistoryIdempotencyConflict(
            "the same idempotency key was already used for a different artifact"
        )
    return _entry_dict_to_detail(existing, latest_note=None)


def list_entries(
    *,
    owner_key: str,
    symbol: str | None,
    timeframe: str | None,
    artifact_type: str | None,
    cursor: str | None,
    limit: int | None,
) -> HistoryListResponse:
    effective_limit = LIST_LIMIT_DEFAULT if limit is None else limit
    effective_limit = max(1, min(effective_limit, LIST_LIMIT_MAX))

    before: tuple[datetime, UUID] | None = None
    if cursor is not None:
        decoded = decode_cursor(cursor)
        if decoded is None:
            raise InvalidHistoryCursor("the supplied history cursor is invalid")
        before = decoded

    try:
        engine = get_engine()
        with engine.connect() as conn:
            rows = repo.list_entries(
                conn,
                owner_key=owner_key,
                symbol=symbol,
                timeframe=timeframe,
                artifact_type=artifact_type,
                before=before,
                limit=effective_limit + 1,
            )
    except (SQLAlchemyError, PersistenceConfigurationError) as exc:
        raise HistoryUnavailable("history storage is unavailable") from exc

    next_cursor: str | None = None
    if len(rows) > effective_limit:
        rows = rows[:effective_limit]
        last = rows[-1]
        next_cursor = encode_cursor(last["saved_at"], last["id"])

    return HistoryListResponse(
        items=tuple(_entry_dict_to_summary(row) for row in rows),
        next_cursor=next_cursor,
    )


def get_detail(*, owner_key: str, entry_id: UUID) -> HistoryEntryDetail:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            entry = repo.find_entry_by_id_owner(conn, entry_id=entry_id, owner_key=owner_key)
            if entry is None:
                raise HistoryNotFound("no such history entry")
            latest_note = repo.latest_note_revision(conn, entry_id=entry_id)
    except (SQLAlchemyError, PersistenceConfigurationError) as exc:
        raise HistoryUnavailable("history storage is unavailable") from exc

    return _entry_dict_to_detail(entry, latest_note=latest_note)


def save_note(
    *,
    owner_key: str,
    entry_id: UUID,
    expected_revision: int,
    note_text: str,
    idempotency_key: UUID,
) -> HistoryNoteRevisionPublic:
    try:
        engine = get_engine()
        with engine.begin() as conn:
            entry = repo.lock_entry_for_update(conn, entry_id=entry_id, owner_key=owner_key)
            if entry is None:
                raise HistoryNotFound("no such history entry")

            existing_by_key = repo.find_note_by_idempotency_key(
                conn, entry_id=entry_id, idempotency_key=idempotency_key
            )
            if existing_by_key is not None:
                if (
                    existing_by_key["base_revision"] == expected_revision
                    and existing_by_key["note_text"] == note_text
                ):
                    return HistoryNoteRevisionPublic(
                        revision=existing_by_key["revision"],
                        note_text=existing_by_key["note_text"],
                        created_at=existing_by_key["created_at"],
                    )
                raise HistoryIdempotencyConflict(
                    "the same idempotency key was already used for a different note revision"
                )

            latest_revision = repo.latest_note_revision_number(conn, entry_id=entry_id)
            if latest_revision != expected_revision:
                raise HistoryNoteConflict(
                    "the note has a newer revision than the one this request was based on"
                )

            inserted = repo.insert_note_revision(
                conn,
                {
                    "id": uuid4(),
                    "entry_id": entry_id,
                    "owner_key": owner_key,
                    "revision": expected_revision + 1,
                    "base_revision": expected_revision,
                    "note_text": note_text,
                    "idempotency_key": idempotency_key,
                },
            )
    except (SQLAlchemyError, PersistenceConfigurationError) as exc:
        raise HistoryUnavailable("history storage is unavailable") from exc

    return HistoryNoteRevisionPublic(
        revision=inserted["revision"],
        note_text=inserted["note_text"],
        created_at=inserted["created_at"],
    )
