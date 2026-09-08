"""Application persistence services — transactions, idempotency, concurrency.

Every write runs in a single ``engine.begin()`` transaction. Lifecycle writes
take a row lock (``SELECT … FOR UPDATE``) on the signal before validating and
inserting. No market data is read here; lifecycle facts are supplied by the
caller (Phase 7 will produce them from historical candles).
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError

from app.market_data.errors import MarketDataError
from app.market_data.symbols import (
    TIMEFRAME_SECONDS,
    validate_symbol,
    validate_timeframe,
)
from app.risk.config import (
    EXPECTED_FEATURE_VERSION,
    EXPECTED_STRATEGY_VERSION,
    RISK_VERSION,
    TIMEFRAME_HORIZON_BARS,
    TIMEFRAME_STYLE,
)
from app.risk.models import RiskDecision
from app.signals.models import Direction, SignalDecision

from . import repository as repo
from .db import get_engine
from .enums import MARKET, PROVIDER, SIGNAL_SCHEMA_VERSION, GenerationResult, SignalEventType
from .errors import (
    PersistenceConflict,
    PersistenceInputError,
    PersistenceNotFound,
)
from .lifecycle import (
    is_terminal_event,
    require_utc,
    status_after,
    validate_event_price,
    validate_event_time,
    validate_lifecycle_event_type,
    validate_transition,
)
from .models import GenerationRunRecord, PersistedGenerationResult, SignalEventRecord, SignalRecord
from .schema import signals

_IDENTITY_COLUMNS = [
    signals.c.symbol,
    signals.c.timeframe,
    signals.c.analysis_open_time,
    signals.c.strategy_version,
    signals.c.feature_version,
    signals.c.risk_version,
]
_MATERIAL_SIGNAL_FIELDS = (
    "side",
    "style",
    "analysis_price",
    "entry",
    "stop_loss",
    "tp1",
    "tp2",
    "tp3",
    "raw_score",
    "technical_score",
    "signal_strength",
    "generated_at",
    "market_data_as_of",
    "expires_at",
)
#: Audit payload stored on the signal row. Ordering is material: the sequences
#: must match position-for-position, and each element exactly.
_MATERIAL_AUDIT_FIELDS = (
    "contributions",
    "quality_reasons",
    "risk_reasons",
)

#: A generation error_code is a stable machine-readable identifier, never prose,
#: a header, a URL, or a stack trace. SCREAMING_SNAKE_CASE, ASCII, <= 100 chars.
_ERROR_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,99}$")


# --------------------------------------------------------------------------- #
# Generation-result persistence
# --------------------------------------------------------------------------- #

def persist_generation_result(
    *,
    signal_decision: SignalDecision,
    risk_decision: RiskDecision,
    analysis_candle,
    generated_at: datetime,
    duration_ms: int,
) -> PersistedGenerationResult:
    _validate_alignment(signal_decision, risk_decision, analysis_candle)
    require_utc(generated_at, "generated_at")
    if not isinstance(duration_ms, int) or isinstance(duration_ms, bool) or duration_ms < 0:
        raise PersistenceInputError(f"duration_ms must be an int >= 0, got {duration_ms!r}")

    market_data_as_of = analysis_candle.close_time
    engine = get_engine()

    if risk_decision.direction is Direction.NO_TRADE:
        with engine.begin() as conn:
            run = repo.insert_generation_run(
                conn,
                _generation_run_values(
                    signal_decision,
                    result=GenerationResult.NO_TRADE,
                    data_as_of=market_data_as_of,
                    duration_ms=duration_ms,
                    signal_id=None,
                    error_code=None,
                ),
            )
        return PersistedGenerationResult(generation_run=run, signal=None, created_signal=False)

    _require_accepted_plan(risk_decision)
    _validate_accepted_plan_coherence(signal_decision, risk_decision, analysis_candle)
    if not (market_data_as_of <= generated_at < risk_decision.expires_at):
        raise PersistenceInputError(
            "require market_data_as_of <= generated_at < expires_at"
        )

    signal_values = _signal_values(
        signal_decision, risk_decision, market_data_as_of, generated_at
    )

    with engine.begin() as conn:
        run_uuid = uuid4()
        signal_id = uuid4()
        insert_stmt = (
            pg_insert(signals)
            .values(id=signal_id, generation_run_id=run_uuid, **signal_values)
            .on_conflict_do_nothing(index_elements=_IDENTITY_COLUMNS)
            .returning(*signals.c)
        )
        created_row = conn.execute(insert_stmt).one_or_none()

        if created_row is not None:
            signal = repo._to_signal_record(created_row)
            repo.insert_event(
                conn,
                {
                    "id": uuid4(),
                    "signal_id": signal.id,
                    "event_type": str(SignalEventType.SIGNAL_CREATED),
                    "price": signal.entry,
                    "occurred_at": generated_at,
                    "metadata": {},
                },
            )
            run = repo.insert_generation_run(
                conn,
                _generation_run_values(
                    signal_decision,
                    result=GenerationResult.SIGNAL,
                    data_as_of=market_data_as_of,
                    duration_ms=duration_ms,
                    signal_id=signal.id,
                    error_code=None,
                    run_id=run_uuid,
                ),
            )
            return PersistedGenerationResult(
                generation_run=run, signal=signal, created_signal=True
            )

        # identity already persisted — idempotent reuse or conflict
        existing = repo.find_signal_by_identity(
            conn,
            symbol=signal_values["symbol"],
            timeframe=signal_values["timeframe"],
            analysis_open_time=signal_values["analysis_open_time"],
            strategy_version=signal_values["strategy_version"],
            feature_version=signal_values["feature_version"],
            risk_version=signal_values["risk_version"],
        )
        assert existing is not None  # noqa: S101 - guaranteed by the failed insert
        _assert_signal_equivalent(existing, signal_values)
        run = repo.insert_generation_run(
            conn,
            _generation_run_values(
                signal_decision,
                result=GenerationResult.SIGNAL,
                data_as_of=market_data_as_of,
                duration_ms=duration_ms,
                signal_id=existing.id,
                error_code=None,
            ),
        )
        return PersistedGenerationResult(
            generation_run=run, signal=existing, created_signal=False
        )


def record_generation_error(
    *,
    symbol: str,
    timeframe: str,
    data_as_of: datetime,
    strategy_version: str,
    feature_version: str,
    risk_version: str,
    error_code: str,
    duration_ms: int,
) -> GenerationRunRecord:
    symbol = _canonical_symbol(symbol)
    timeframe = _canonical_timeframe(timeframe)
    require_utc(data_as_of, "data_as_of")
    if not isinstance(error_code, str) or not _ERROR_CODE_RE.fullmatch(error_code):
        raise PersistenceInputError(
            "error_code must be a stable machine-readable code matching "
            r"^[A-Z][A-Z0-9_]{0,99}$ (e.g. MARKET_DATA_UNAVAILABLE); "
            "raw exception text, headers, URLs, and stack traces are rejected"
        )
    if not isinstance(duration_ms, int) or isinstance(duration_ms, bool) or duration_ms < 0:
        raise PersistenceInputError(f"duration_ms must be an int >= 0, got {duration_ms!r}")
    for name, value in (
        ("strategy_version", strategy_version),
        ("feature_version", feature_version),
        ("risk_version", risk_version),
    ):
        if not isinstance(value, str) or not value.strip():
            raise PersistenceInputError(f"{name} must be a non-empty string")

    engine = get_engine()
    with engine.begin() as conn:
        return repo.insert_generation_run(
            conn,
            {
                "id": uuid4(),
                "provider": PROVIDER,
                "market": MARKET,
                "symbol": symbol,
                "timeframe": timeframe,
                "data_as_of": data_as_of,
                "strategy_version": strategy_version,
                "feature_version": feature_version,
                "risk_version": risk_version,
                "result": str(GenerationResult.ERROR),
                "error_code": error_code,
                "duration_ms": duration_ms,
                "signal_id": None,
            },
        )


# --------------------------------------------------------------------------- #
# Lifecycle
# --------------------------------------------------------------------------- #

def record_lifecycle_event(
    *,
    signal_id: UUID,
    event_type: SignalEventType | str,
    occurred_at: datetime,
    price: Decimal | None = None,
    metadata: dict | None = None,
) -> SignalEventRecord:
    try:
        event_type = SignalEventType(event_type)
    except ValueError as exc:
        raise PersistenceInputError(f"unknown event type: {event_type!r}") from exc
    validate_lifecycle_event_type(event_type)
    require_utc(occurred_at, "occurred_at")
    validate_event_price(event_type, price)
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise PersistenceInputError("metadata must be a dict")

    engine = get_engine()
    with engine.begin() as conn:
        signal = repo.get_signal_for_update(conn, signal_id)
        if signal is None:
            raise PersistenceNotFound(f"signal {signal_id} not found")

        existing = repo.get_event(conn, signal_id, event_type)
        if existing is not None:
            if _event_equivalent(existing, occurred_at, price, metadata):
                return existing
            raise PersistenceConflict(
                f"{event_type} already recorded for signal {signal_id} "
                "with a different payload"
            )

        validate_event_time(
            event_type=event_type,
            occurred_at=occurred_at,
            generated_at=signal.generated_at,
            expires_at=signal.expires_at,
            latest_event_at=repo.latest_event_time(conn, signal_id),
        )
        validate_transition(signal.status, event_type)

        new_status = status_after(event_type)
        closed_at = occurred_at if is_terminal_event(event_type) else None
        try:
            record = repo.insert_event(
                conn,
                {
                    "id": uuid4(),
                    "signal_id": signal_id,
                    "event_type": str(event_type),
                    "price": price,
                    "occurred_at": occurred_at,
                    "metadata": metadata,
                },
            )
        except IntegrityError as exc:  # unique (signal_id, event_type) race
            raise PersistenceConflict(
                f"{event_type} was concurrently recorded for signal {signal_id}"
            ) from exc
        repo.update_signal_status(
            conn, signal_id, status=str(new_status), closed_at=closed_at
        )
        return record


# --------------------------------------------------------------------------- #
# Retrieval
# --------------------------------------------------------------------------- #

def get_signal(signal_id: UUID) -> SignalRecord:
    with get_engine().connect() as conn:
        record = repo.get_signal(conn, signal_id)
    if record is None:
        raise PersistenceNotFound(f"signal {signal_id} not found")
    return record


def get_signal_events(signal_id: UUID) -> list[SignalEventRecord]:
    with get_engine().connect() as conn:
        if repo.get_signal(conn, signal_id) is None:
            raise PersistenceNotFound(f"signal {signal_id} not found")
        return repo.get_events(conn, signal_id)


def list_signals(
    *,
    symbol: str | None = None,
    timeframe: str | None = None,
    side: str | None = None,
    status: str | None = None,
    limit: int = repo.LIST_LIMIT_DEFAULT,
    offset: int = 0,
) -> list[SignalRecord]:
    with get_engine().connect() as conn:
        return repo.list_signals(
            conn,
            symbol=_canonical_symbol(symbol) if symbol else None,
            timeframe=_canonical_timeframe(timeframe) if timeframe else None,
            side=side,
            status=status,
            limit=limit,
            offset=offset,
        )


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _canonical_symbol(symbol: str) -> str:
    try:
        canonical = validate_symbol(symbol)
    except MarketDataError as exc:
        raise PersistenceInputError(str(exc)) from exc
    if symbol != canonical:
        raise PersistenceInputError(f"non-canonical symbol {symbol!r}")
    return canonical


def _canonical_timeframe(timeframe: str) -> str:
    try:
        canonical = validate_timeframe(timeframe)
    except MarketDataError as exc:
        raise PersistenceInputError(str(exc)) from exc
    if timeframe != canonical:
        raise PersistenceInputError(f"non-canonical timeframe {timeframe!r}")
    return canonical


def _validate_alignment(
    signal: SignalDecision, risk: RiskDecision, candle
) -> None:
    if signal.strategy_version != EXPECTED_STRATEGY_VERSION:
        raise PersistenceInputError(
            f"unsupported strategy_version {signal.strategy_version!r}"
        )
    if signal.feature_version != EXPECTED_FEATURE_VERSION:
        raise PersistenceInputError(
            f"unsupported feature_version {signal.feature_version!r}"
        )
    if risk.risk_version != RISK_VERSION:
        raise PersistenceInputError(f"unsupported risk_version {risk.risk_version!r}")
    if not (
        risk.strategy_version == signal.strategy_version
        and risk.feature_version == signal.feature_version
    ):
        raise PersistenceInputError("SignalDecision / RiskDecision versions disagree")
    _canonical_symbol(signal.symbol)
    _canonical_timeframe(signal.timeframe)
    if not (signal.symbol == risk.symbol == candle.symbol):
        raise PersistenceInputError("symbol mismatch across signal / risk / candle")
    if not (signal.timeframe == risk.timeframe == candle.timeframe):
        raise PersistenceInputError("timeframe mismatch across signal / risk / candle")
    if not (
        signal.analysis_open_time == risk.analysis_open_time == candle.open_time
    ):
        raise PersistenceInputError("analysis_open_time / open_time mismatch")
    if risk.candidate_direction != signal.direction:
        raise PersistenceInputError(
            "risk.candidate_direction does not match signal.direction"
        )
    if risk.analysis_price != candle.close:
        raise PersistenceInputError("risk.analysis_price does not match candle.close")
    if not candle.is_closed:
        raise PersistenceInputError("analysis candle is not closed")
    for name, value in (
        ("analysis_candle.open_time", candle.open_time),
        ("analysis_candle.close_time", candle.close_time),
        ("signal.analysis_open_time", signal.analysis_open_time),
    ):
        require_utc(value, name)


def _require_accepted_plan(risk: RiskDecision) -> None:
    if risk.direction not in (Direction.BUY, Direction.SELL):
        raise PersistenceInputError("only accepted BUY/SELL plans are persisted")
    missing = [
        name
        for name in ("entry", "stop", "risk_distance", "expires_at", "horizon_bars")
        if getattr(risk, name) is None
    ]
    if missing or len(risk.targets) != 3:
        raise PersistenceInputError(
            f"accepted plan is incomplete (missing {missing or '3 targets'})"
        )


def _validate_accepted_plan_coherence(
    signal: SignalDecision, risk: RiskDecision, candle
) -> None:
    """Durable coherence checks for an accepted BUY/SELL plan.

    These guard the *persisted fact*: the final direction, the deterministic
    Phase 5 lifecycle metadata (style / horizon / expiry), and the empty
    risk-reason set. Any violation is rejected before a signal, event, or run is
    written. Stop/R/TP geometry is Phase 5's contract and is not recomputed here.
    """
    if risk.direction != signal.direction:
        raise PersistenceInputError(
            "risk.direction does not match signal.direction on an accepted plan"
        )
    if risk.direction != risk.candidate_direction:
        raise PersistenceInputError(
            "risk.direction does not match risk.candidate_direction on an accepted plan"
        )
    if risk.risk_reasons != ():
        raise PersistenceInputError(
            f"accepted plan must have no risk_reasons, got {risk.risk_reasons!r}"
        )

    timeframe = risk.timeframe
    expected_style = TIMEFRAME_STYLE[timeframe]
    if risk.style != expected_style:
        raise PersistenceInputError(
            f"risk.style {risk.style!r} != TIMEFRAME_STYLE[{timeframe!r}] {expected_style!r}"
        )
    expected_horizon = TIMEFRAME_HORIZON_BARS[timeframe]
    if risk.horizon_bars != expected_horizon:
        raise PersistenceInputError(
            f"risk.horizon_bars {risk.horizon_bars!r} != "
            f"TIMEFRAME_HORIZON_BARS[{timeframe!r}] {expected_horizon!r}"
        )
    expected_expiry = candle.close_time + timedelta(
        seconds=TIMEFRAME_SECONDS[timeframe] * expected_horizon
    )
    if risk.expires_at != expected_expiry:
        raise PersistenceInputError(
            "risk.expires_at does not equal "
            "analysis_candle.close_time + horizon_bars * timeframe_duration"
        )


def _signal_values(
    signal: SignalDecision,
    risk: RiskDecision,
    market_data_as_of: datetime,
    generated_at: datetime,
) -> dict:
    tp1, tp2, tp3 = (t.price for t in risk.targets)
    return {
        "signal_schema_version": SIGNAL_SCHEMA_VERSION,
        "market": MARKET,
        "provider": PROVIDER,
        "symbol": signal.symbol,
        "timeframe": signal.timeframe,
        "style": risk.style,
        "side": str(risk.direction),
        "analysis_open_time": signal.analysis_open_time,
        "analysis_price": risk.analysis_price,
        "entry": risk.entry,
        "stop_loss": risk.stop,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "raw_score": signal.raw_score,
        "technical_score": signal.technical_score,
        "signal_strength": signal.signal_strength,
        "confidence": None,
        "strategy_version": signal.strategy_version,
        "feature_version": signal.feature_version,
        "risk_version": risk.risk_version,
        "generated_at": generated_at,
        "market_data_as_of": market_data_as_of,
        "expires_at": risk.expires_at,
        "closed_at": None,
        "status": "ACTIVE",
        "contributions": [c.model_dump() for c in signal.contributions],
        "quality_reasons": list(signal.quality_reasons),
        "risk_reasons": list(risk.risk_reasons),
    }


def _generation_run_values(
    signal: SignalDecision,
    *,
    result: GenerationResult,
    data_as_of: datetime,
    duration_ms: int,
    signal_id: UUID | None,
    error_code: str | None,
    run_id: UUID | None = None,
) -> dict:
    return {
        "id": run_id or uuid4(),
        "provider": PROVIDER,
        "market": MARKET,
        "symbol": signal.symbol,
        "timeframe": signal.timeframe,
        "data_as_of": data_as_of,
        "strategy_version": signal.strategy_version,
        "feature_version": signal.feature_version,
        "risk_version": RISK_VERSION,
        "result": str(result),
        "error_code": error_code,
        "duration_ms": duration_ms,
        "signal_id": signal_id,
    }


def _assert_signal_equivalent(existing: SignalRecord, values: dict) -> None:
    diffs = []
    for field in _MATERIAL_SIGNAL_FIELDS:
        current = getattr(existing, field)
        incoming = values[field]
        if isinstance(current, Decimal) or isinstance(incoming, Decimal):
            equal = Decimal(str(current)) == Decimal(str(incoming))
        else:
            equal = current == incoming
        if not equal:
            diffs.append(field)
    for field in _MATERIAL_AUDIT_FIELDS:
        # order-sensitive, element-exact comparison of the stored audit payload
        if list(getattr(existing, field)) != list(values[field]):
            diffs.append(field)
    if diffs:
        raise PersistenceConflict(
            f"signal identity already persisted with different {', '.join(diffs)}"
        )


def _event_equivalent(
    existing: SignalEventRecord,
    occurred_at: datetime,
    price: Decimal | None,
    metadata: dict,
) -> bool:
    same_price = (existing.price is None and price is None) or (
        existing.price is not None
        and price is not None
        and existing.price == price
    )
    return (
        existing.occurred_at == occurred_at
        and same_price
        and existing.event_metadata == metadata
    )
