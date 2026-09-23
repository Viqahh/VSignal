"""A5 Analysis History / Journal public HTTP boundary.

``POST /api/v1/history`` persists an exact, already-produced accepted
public artifact (`DecisionSupportAnalysis`/`ExplanationHttpResponse`/
`ChartReviewResult`) — proven authentic via an engine-signed History
Capture Token (see `app.history.signing`), never recomputed here.
``GET /api/v1/history`` / ``GET /api/v1/history/{id}`` / ``POST
/api/v1/history/{id}/notes`` are owner-scoped reads/append-only journal
writes over that store. No route here calls Binance, Gemini, or any
deterministic-analysis engine — this module only ever talks to
`app.history.service`.

Every request must carry a syntactically valid anonymous
``X-VSignal-History-Session`` (browser-scoped capability, not real
authentication — see `app.history.principal`); an invalid/missing
session is rejected before any database work.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.cross_asset.domain import CANONICAL_INSTRUMENTS, CROSS_ASSET_TIMEFRAMES
from app.history import service
from app.history.errors import HistoryError
from app.history.models import (
    HistoryArtifactType,
    HistoryEntryDetail,
    HistoryListResponse,
    HistoryNoteRevisionPublic,
    SaveHistoryRequest,
    SaveNoteRequest,
)
from app.history.principal import derive_owner_key, validate_session_token_syntax
from app.market_data.symbols import SUPPORTED_SYMBOLS, TIMEFRAME_TO_BINANCE

from .history_body import (
    MAX_HISTORY_ARTIFACT_BYTES,
    MAX_HISTORY_NOTE_BODY_BYTES,
    HistoryBodyError,
    read_bounded_json,
)

router = APIRouter(prefix="/api/v1/history", tags=["history"])

_SESSION_HEADER = "X-VSignal-History-Session"
_CAPTURE_HEADER = "X-VSignal-History-Capture"
_IDEMPOTENCY_HEADER = "Idempotency-Key"


def _history_http_exception(exc: HistoryError) -> HTTPException:
    return HTTPException(
        status_code=exc.http_status, detail={"code": exc.code, "message": str(exc)}
    )


def _require_owner_key(session_header: str | None) -> str:
    decoded = validate_session_token_syntax(session_header)
    if decoded is None:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_HISTORY_SESSION", "message": "invalid history session"},
        )
    return derive_owner_key(decoded)


def _require_idempotency_key(raw: str | None) -> UUID:
    if raw is None:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "INVALID_HISTORY_ARTIFACT",
                "message": "Idempotency-Key header is required",
            },
        )
    try:
        return UUID(raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "INVALID_HISTORY_ARTIFACT",
                "message": "Idempotency-Key must be a UUID",
            },
        ) from exc


@router.post("", response_model=HistoryEntryDetail)
async def save_history_entry(
    request: Request,
    x_vsignal_history_session: str | None = Header(default=None, alias=_SESSION_HEADER),
    x_vsignal_history_capture: str | None = Header(default=None, alias=_CAPTURE_HEADER),
    idempotency_key: str | None = Header(default=None, alias=_IDEMPOTENCY_HEADER),
):
    owner_key = _require_owner_key(x_vsignal_history_session)
    key = _require_idempotency_key(idempotency_key)

    try:
        body = await read_bounded_json(request, max_bytes=MAX_HISTORY_ARTIFACT_BYTES)
    except HistoryBodyError as exc:
        raise HTTPException(
            status_code=exc.http_status, detail={"code": exc.code, "message": str(exc)}
        ) from exc

    try:
        save_request = SaveHistoryRequest.model_validate(body)
    except Exception as exc:  # noqa: BLE001 - any shape mismatch is a sanitized 400
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_HISTORY_ARTIFACT", "message": "malformed save request"},
        ) from exc

    # D101: `service.save_artifact` runs a synchronous SQLAlchemy/
    # PostgreSQL transaction -- calling it directly here would block the
    # event loop for the duration of that DB work. `run_in_threadpool`
    # offloads it to Starlette's worker-thread pool (the same mechanism
    # FastAPI itself uses for a plain `def` route) so unrelated async
    # HTTP work is never stalled by a slow save/lock wait.
    try:
        return await run_in_threadpool(
            service.save_artifact,
            owner_key=owner_key,
            artifact_type=save_request.artifact_type,
            raw_artifact=save_request.artifact,
            capture_token=x_vsignal_history_capture,
            idempotency_key=key,
        )
    except HistoryError as exc:
        raise _history_http_exception(exc) from exc


@router.get("", response_model=HistoryListResponse)
def list_history_entries(
    x_vsignal_history_session: str | None = Header(default=None, alias=_SESSION_HEADER),
    symbol: str | None = None,
    timeframe: str | None = None,
    artifact_type: str | None = None,
    cursor: str | None = None,
    limit: int | None = None,
):
    owner_key = _require_owner_key(x_vsignal_history_session)

    if symbol is not None and symbol not in (*SUPPORTED_SYMBOLS, *CANONICAL_INSTRUMENTS):
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_HISTORY_ARTIFACT", "message": "unsupported symbol filter"},
        )
    if timeframe is not None and timeframe not in (
        *TIMEFRAME_TO_BINANCE,
        *CROSS_ASSET_TIMEFRAMES,
    ):
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_HISTORY_ARTIFACT", "message": "unsupported timeframe filter"},
        )
    if artifact_type is not None:
        try:
            artifact_type = HistoryArtifactType(artifact_type).value
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "INVALID_HISTORY_ARTIFACT",
                    "message": "unsupported artifact_type filter",
                },
            ) from exc

    try:
        return service.list_entries(
            owner_key=owner_key,
            symbol=symbol,
            timeframe=timeframe,
            artifact_type=artifact_type,
            cursor=cursor,
            limit=limit,
        )
    except HistoryError as exc:
        raise _history_http_exception(exc) from exc


@router.get("/{history_id}", response_model=HistoryEntryDetail)
def get_history_entry(
    history_id: str,
    x_vsignal_history_session: str | None = Header(default=None, alias=_SESSION_HEADER),
):
    owner_key = _require_owner_key(x_vsignal_history_session)
    try:
        entry_id = UUID(history_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "HISTORY_NOT_FOUND", "message": "no such history entry"},
        ) from exc

    try:
        return service.get_detail(owner_key=owner_key, entry_id=entry_id)
    except HistoryError as exc:
        raise _history_http_exception(exc) from exc


@router.post("/{history_id}/notes", response_model=HistoryNoteRevisionPublic)
async def save_history_note(
    history_id: str,
    request: Request,
    x_vsignal_history_session: str | None = Header(default=None, alias=_SESSION_HEADER),
    idempotency_key: str | None = Header(default=None, alias=_IDEMPOTENCY_HEADER),
):
    owner_key = _require_owner_key(x_vsignal_history_session)
    key = _require_idempotency_key(idempotency_key)
    try:
        entry_id = UUID(history_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "HISTORY_NOT_FOUND", "message": "no such history entry"},
        ) from exc

    try:
        body = await read_bounded_json(request, max_bytes=MAX_HISTORY_NOTE_BODY_BYTES)
    except HistoryBodyError as exc:
        raise HTTPException(
            status_code=exc.http_status, detail={"code": exc.code, "message": str(exc)}
        ) from exc

    try:
        note_request = SaveNoteRequest.model_validate(body)
    except Exception as exc:  # noqa: BLE001 - any shape mismatch is a sanitized 400
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_HISTORY_ARTIFACT", "message": "malformed note request"},
        ) from exc

    # D101: same event-loop-offload rationale as `save_history_entry`
    # above -- `service.save_note` is a synchronous DB transaction.
    try:
        return await run_in_threadpool(
            service.save_note,
            owner_key=owner_key,
            entry_id=entry_id,
            expected_revision=note_request.expected_revision,
            note_text=note_request.note_text,
            idempotency_key=key,
        )
    except HistoryError as exc:
        raise _history_http_exception(exc) from exc
