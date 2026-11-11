"""Loopback-only owner-local Gold execution boundary.

Mounted under the same disabled-by-default prefix, behind the same owner
token and the same loopback check as the monitoring routes. Nothing here can
send a real broker order: the only executor wired in is the offline simulator
and the MT5 adapter is read-only by construction.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.local_gold import _guard, _journal, _policy_for
from app.local_gold_auto import auto_tick, preview
from app.local_gold_broker import (
    BrokerUnavailable,
    Mt5LocalReadOnlyBroker,
    SimulatedBook,
    SimulatedBroker,
)
from app.local_gold_exec import (
    BROKER_HOURS_NOTICE,
    ExecSettings,
    ExecSignal,
    ExecStore,
    day_summary,
    performance,
    plan_entry,
    reconcile,
    settle_closures,
    submit,
    trading_day,
)
from app.local_gold_exec import (
    in_session as _in_session,
)

router = APIRouter(prefix="/api/local/gold/exec", tags=["local-gold-exec"])


def _journals() -> dict:
    """Each timeframe's own monitoring journal, or None where it is not configured."""
    found = {}
    for timeframe in ("M15", "H1"):
        try:
            found[timeframe] = _journal(timeframe)
        except HTTPException:
            found[timeframe] = None
    return found

CHART_BARS = 60
MT5_ACCOUNT_FILE = "VSIGNAL_LOCAL_GOLD_MT5_ACCOUNT_FILE"


def _broker(store: ExecStore, journal):
    """The connected adapter, or None when the owner has connected nothing."""
    connection = store.connection()
    kind = connection.get("kind")
    if kind == "SIMULATED":
        return SimulatedBroker(SimulatedBook(journal.open))
    if kind == "MT5_LOCAL":
        path = os.environ.get(MT5_ACCOUNT_FILE, "")
        if not path or not Path(path).is_absolute():
            raise BrokerUnavailable(
                "No local MT5 account export is configured. Set "
                f"{MT5_ACCOUNT_FILE} to an absolute path written by the owner's own terminal."
            )
        return Mt5LocalReadOnlyBroker(Path(path))
    return None


def _signal(journal) -> ExecSignal:
    """The last canonical decision this engine recorded. Never invented here.

    The decision's own bar timestamp and evidence nonce are passed through
    exactly as recorded. Nothing here re-dates a decision: the simulated
    replay offset moves synthetic *prices* only, so an old decision can never
    be presented to the gates as a fresh one.
    """
    view = journal.last_view() or {}
    decision = view.get("decision") or {}
    bar = None
    raw = decision.get("latest_observation")
    if raw:
        try:
            bar = datetime.fromisoformat(str(raw).replace("Z", "+00:00")).astimezone(UTC)
        except ValueError:
            bar = None
    entry = decision.get("entry")
    return ExecSignal(
        direction=str(decision.get("direction") or "NO_TRADE"),
        bar_open_utc=bar,
        entry=Decimal(str(entry)) if entry else None,
        verification=str(view.get("verification") or "UNAVAILABLE"),
        nonce=view.get("evidence_nonce"),
    )


def _state() -> dict:
    journal = _journal()
    store = ExecStore(journal.open)
    settings = store.settings()
    connection = store.connection()
    broker = None
    broker_error = None
    try:
        broker = _broker(store, journal)
    except BrokerUnavailable as exc:
        broker_error = str(exc)

    offset = 0
    account = None
    spec = None
    quote = None
    candles: tuple = ()
    positions: tuple = ()
    if broker is not None:
        try:
            if isinstance(broker, SimulatedBroker):
                offset = broker.store.offset_bars()
            account = broker.account().as_dict()
            spec = broker.spec().as_dict()
            quote_value = broker.quote()
            quote = {
                "bid": str(quote_value.bid),
                "ask": str(quote_value.ask),
                "at_utc": quote_value.at_utc.isoformat(),
            }
            candles = broker.candles(CHART_BARS)
            positions = broker.positions()
        except BrokerUnavailable as exc:
            # A broker that cannot complete its own read is reported as
            # unavailable with the reason, and nothing partial is kept. An
            # account beside an empty position list would read as "no
            # exposure" when the truth is that the exposure is unknown.
            broker, broker_error = None, str(exc)
            account = spec = quote = None
            candles = positions = ()

    now = datetime.now(UTC)
    signal = _signal(journal)
    plan = None
    if broker is not None:
        plan = plan_entry(
            store=store, broker=broker, settings=settings, signal=signal, now=now,
            positions=positions,
        ).as_dict()

    journals = _journals()
    auto = {
        "enabled": settings.auto_execute and settings.mode == "SIMULATED",
        "timeframes": list(settings.auto_timeframes),
        "h1_filter_for_m15": "INACTIVE",
        "candidates": {
            timeframe: preview(store, journals[timeframe], timeframe, now,
                               _policy_for(timeframe))
            for timeframe in ("M15", "H1")
        },
        "attempts": store.auto_attempts(20),
        "detail": (
            "Each pass settles and reconciles the SIMULATED book, then acts at most once per "
            "completed bar of each enabled timeframe on the decision its monitoring cycle "
            "verified. All timeframes share one ledger, one risk budget and one set of limits. "
            "The H1 filter for M15 is not approved and is not applied."
        ),
    }

    return {
        "auto": auto,
        "simulated": connection.get("kind") == "SIMULATED",
        "execution_authorization": {
            "simulated": "AVAILABLE",
            "mt5_demo": "NOT_AUTHORIZED",
            "live": "LOCKED",
        },
        "connection": {
            "kind": connection.get("kind"),
            "state": "CONNECTED" if broker is not None else "DISCONNECTED",
            "error": broker_error,
            "connected_at_utc": connection.get("connected_at_utc"),
        },
        "account": account,
        "symbol_spec": spec,
        "quote": quote,
        "candles": [candle.as_dict() for candle in candles],
        "positions": [
            {
                "ticket": item.ticket,
                "intent_id": item.intent_id,
                "direction": item.direction,
                "lot": str(item.lot),
                "entry": str(item.entry),
                "sl": str(item.sl),
                "tp": str(item.tp),
                "opened_utc": item.opened_utc.isoformat(),
            }
            for item in positions
        ],
        "settings": settings.as_dict(),
        "kill_switch": store.killed(),
        "plan": plan,
        "signal": {
            "direction": signal.direction,
            "bar_open_utc": signal.bar_open_utc.isoformat() if signal.bar_open_utc else None,
            "entry": str(signal.entry) if signal.entry else None,
            "verification": signal.verification,
            "timeframe": signal.timeframe,
        },
        "orders": store.orders(200),
        "performance": performance(store),
        "day": day_summary(store, now),
        "clock": {
            "now_utc": now.isoformat(),
            "replay_bars": offset,
            "replay_label": (
                f"{offset} synthetic M15 bar(s) of SIMULATED price replay. The clock above is "
                "the real one: replay never re-dates a decision or a trading day."
            ) if offset else "No synthetic price replay.",
            "trade_day_jakarta": trading_day(now).isoformat(),
            "in_session": _in_session(now, settings),
        },
        "exit_policy": {
            "mode": settings.exit_mode,
            "status": "AVAILABLE" if settings.exit_mode == "MANUAL" else "UNAVAILABLE",
            "detail": (
                f"Manual distances: stop {settings.sl_distance}, target {settings.tp_distance}."
                if settings.exit_mode == "MANUAL" else
                "No grounded dynamic stop/target policy is implemented in this phase, so "
                "DYNAMIC mode blocks every entry instead of silently using manual distances."
            ),
        },
        "session_policy": {
            "mode": settings.session_mode,
            "calendar": "NONE",
            "detail": BROKER_HOURS_NOTICE if settings.session_mode == "BROKER_HOURS"
            else f"Custom window {settings.session_start}-{settings.session_end} Asia/Jakarta.",
        },
        "notice": "All execution on this page is SIMULATED. No broker order is sent.",
    }


@router.get("")
def state(request: Request) -> dict:
    _guard(request)
    return _state()


class ConnectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(pattern="^(SIMULATED|MT5_LOCAL)$")


@router.post("/connect")
def connect(request: Request, body: ConnectRequest) -> dict:
    _guard(request)
    journal = _journal()
    store = ExecStore(journal.open)
    store.set_connection({"kind": body.kind, "connected_at_utc": datetime.now(UTC).isoformat()})
    try:
        broker = _broker(store, journal)
        assert broker is not None
        account = broker.account()
    except BrokerUnavailable as exc:
        store.set_connection(None)
        raise HTTPException(503, str(exc)) from exc
    if not account.is_demo:
        store.set_connection(None)
        raise HTTPException(409, "only a demo account may be connected")
    return _state()


@router.post("/disconnect")
def disconnect(request: Request) -> dict:
    _guard(request)
    store = ExecStore(_journal().open)
    store.set_connection(None)
    return _state()


@router.post("/settings")
def save_settings(request: Request, body: ExecSettings) -> dict:
    _guard(request)
    store = ExecStore(_journal().open)
    store.save_settings(body)
    return _state()


@router.post("/submit")
def submit_entry(request: Request) -> dict:
    """Attempt one entry from the last canonical decision. Refusals are recorded."""
    _guard(request)
    journal = _journal()
    store = ExecStore(journal.open)
    try:
        broker = _broker(store, journal)
    except BrokerUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    if broker is None:
        raise HTTPException(409, "connect an account before attempting an entry")
    try:
        outcome = submit(
            store=store, broker=broker, settings=store.settings(),
            signal=_signal(journal), now=datetime.now(UTC),
        )
    except BrokerUnavailable as exc:
        # `submit` reads the broker's own position book before it plans, reserves
        # or sends anything, so a broker that cannot complete that read refuses
        # here with nothing claimed and nothing sent. A 500 would say the engine
        # failed; the truth is that the broker could not answer.
        raise HTTPException(503, str(exc)) from exc
    return {"outcome": outcome, **_state()}


@router.post("/auto")
def auto(request: Request) -> dict:
    """Run one automatic SIMULATED execution pass. Idempotent per completed bar."""
    _guard(request)
    journal = _journal()
    store = ExecStore(journal.open)
    try:
        broker = _broker(store, journal)
    except BrokerUnavailable as exc:
        broker = None
        result = {"state": "BROKER_UNAVAILABLE", "detail": str(exc)[:300], "events": [],
                  "timeframes": {}}
    else:
        result = auto_tick(store=store, broker=broker, journals=_journals(),
                           policies={tf: _policy_for(tf) for tf in ("M15", "H1")},
                           now=datetime.now(UTC))
    return {"auto_result": result, "events": result.get("events", []), **_state()}


class StepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bars: int = Field(default=1, ge=1, le=96)


@router.post("/step")
def step(request: Request, body: StepRequest) -> dict:
    """Move the SIMULATED clock forward whole M15 bars and settle the book."""
    _guard(request)
    journal = _journal()
    store = ExecStore(journal.open)
    try:
        broker = _broker(store, journal)
    except BrokerUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    if not isinstance(broker, SimulatedBroker):
        raise HTTPException(409, "only the simulated account has a steppable clock")
    broker.store.step(body.bars)
    broker = SimulatedBroker(SimulatedBook(journal.open))
    notes = settle_closures(store=store, broker=broker)
    notes += reconcile(store=store, broker=broker)
    return {"events": notes, **_state()}


class KillRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    engaged: bool


@router.post("/kill")
def kill(request: Request, body: KillRequest) -> dict:
    _guard(request)
    store = ExecStore(_journal().open)
    store.set_killed(body.engaged)
    if body.engaged:
        # A kill switch stops new entries. It never silently closes an open
        # position: a close can slip or fail, and no hidden close is allowed.
        store.save_settings(store.settings().model_copy(update={"mode": "DISABLED"}))
    return _state()


@router.post("/reset")
def reset(request: Request) -> dict:
    """Clear the SIMULATED ledger and book. Refused for any other account."""
    _guard(request)
    journal = _journal()
    store = ExecStore(journal.open)
    if store.connection().get("kind") not in (None, "SIMULATED"):
        raise HTTPException(409, "only a simulated account may be reset")
    store.clear()
    SimulatedBook(journal.open).reset(Decimal("1000.00"))
    return _state()
