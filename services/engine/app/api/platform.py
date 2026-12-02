"""The multi-user platform boundary: authenticated, per-user, disabled by default.

Two credentials reach this router and they are not interchangeable. A browser
presents a **session** token and may read and configure its own account. An
authorized host presents an **agent** token together with the device
fingerprint it enrolled with, and may submit captures and drive the automatic
pipeline — nothing else.

No route takes a user identifier. Every path, journal, ledger, approval and
alert is resolved from the principal the identity layer returned, so a request
has no field in which to name another account.

Disabled by default: without `VSIGNAL_PLATFORM_ENABLED=true` every route here
answers 404, exactly as the owner-local Gold boundary does. Unless the
deployment explicitly says otherwise it also refuses anything but loopback, so
turning it on does not by itself expose it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.local_gold_broker import (
    BrokerUnavailable, ExecutionNotAuthorized, Mt5LocalReadOnlyBroker,
)
from app.local_gold import policy_fingerprint
from app.local_gold_auto import demo_uat_candidate
from app.api.local_gold import check as check_gold
from app.local_gold_exec import (
    BROKER_HOURS_NOTICE,
    ExecSettings,
    ExecSignal,
    auto_lot,
    day_summary,
    limits_view,
    plan_entry,
    performance,
    submit,
)
from app.platform import alerts as alerting
from app.platform.alert_events import sweep
from app.platform import config, demo_bridge, mobile_grant, operation, pipeline, windows_mobile, windows_session
from app.platform import synthetic as synthetic_env
from app.platform.identity import (
    AGENT_HEARTBEAT_TTL,
    Conflict,
    IdentityError,
    Principal,
    Store,
)
from app.platform.workspace import (
    MONITORING_KEY,
    TIMEFRAMES,
    Workspace,
    WorkspaceError,
    monitoring_enabled,
)

router = APIRouter(prefix="/api/platform", tags=["platform"])

Timeframe = Literal["M15", "H1"]
REGISTRATION_ENV = "VSIGNAL_PLATFORM_REGISTRATION"
LOOPBACK_ENV = "VSIGNAL_PLATFORM_LOOPBACK_ONLY"
DEVICE_HEADER = "x-vsignal-device"
# The broker account the page was showing. A page left open on another account
# is refused, so its settings can never land on the one now selected.
ACCOUNT_HEADER = "x-vsignal-account"
MAX_EVIDENCE_BYTES = 32768
MAX_OBSERVATION_BYTES = 98304
# What a deployment says about itself to an agent. An agent compares this with
# its own capture source and refuses a mismatch, so a synthetic capture can
# never be submitted to a real deployment and a real one never to a synthetic.
SYNTHETIC_DEPLOYMENT = "SYNTHETIC_DEMO"
REAL_DEPLOYMENT = "REAL"
def _candle_uat() -> bool:
    return (not config.synthetic()
            and os.environ.get(LOOPBACK_ENV, "true") == "true"
            and os.environ.get(pipeline.READ_ONLY_CANDLE_UAT) == "LOCAL_READ_ONLY")


def _uat_until() -> datetime:
    try:
        until = datetime.fromisoformat(os.environ["VSIGNAL_PLATFORM_CANDLE_UAT_UNTIL"])
        if until.utcoffset() == timedelta(0):
            return until
    except (KeyError, ValueError):
        pass
    return datetime(1970, 1, 1, tzinfo=UTC)


# Per-account request budgets, per hour. They bound what one account can cost
# the deployment, in provider requests and in work.
LOGIN_BUDGET = 20
# Every sign-in attempt for one address, right or wrong. Without this a wrong
# password costs nothing and password guessing is bounded only by hashing cost.
ATTEMPT_BUDGET = 20
AGENT_BUDGET = 600
HOUR = timedelta(hours=1)


def _now() -> datetime:
    return datetime.now(UTC)


def _available(request: Request) -> None:
    if not config.enabled():
        raise HTTPException(404, "platform disabled")
    if os.environ.get(LOOPBACK_ENV, "true") == "true" and (
        request.client is None or request.client.host not in ("127.0.0.1", "::1")
    ):
        raise HTTPException(403, "loopback access required")


def _store() -> Store:
    try:
        return Store(config.database())
    except (config.Unavailable, IdentityError) as exc:
        raise HTTPException(503, "platform storage unavailable") from exc


def _bearer(request: Request) -> str:
    presented = request.headers.get("authorization", "")
    return presented[7:] if presented.startswith("Bearer ") else ""


def _session(request: Request) -> tuple[Store, Principal]:
    """A browser principal, or 401. Never an agent token."""
    _available(request)
    store = _store()
    principal = store.session_principal(_bearer(request), _now())
    if principal is None:
        raise HTTPException(401, "sign in required")
    shown = request.headers.get(ACCOUNT_HEADER)
    if shown is not None and shown != principal.user_id and request.method != "GET":
        raise HTTPException(409, "another broker account is selected; reload this page")
    return store, principal


def _agent(request: Request) -> tuple[Store, Principal]:
    """An agent principal: the token and the device it enrolled with, together."""
    _available(request)
    store = _store()
    now = _now()
    principal = store.agent_principal(
        _bearer(request), request.headers.get(DEVICE_HEADER, ""), now
    )
    if principal is None:
        raise HTTPException(401, "agent authorization required")
    if not store.spend(principal.user_id, "agent", AGENT_BUDGET, HOUR, now):
        raise HTTPException(429, "agent request budget exhausted for this account")
    assert principal.agent_id is not None
    # An authenticated request is evidence the agent is alive, so liveness does
    # not depend on a separate heartbeat arriving as well.
    previous = store.seen(principal.agent_id, now)
    _silence_alert(store, principal, previous, now)
    return store, principal


def _silence_alert(
    store: Store, principal: Principal, previous: datetime | None, now: datetime
) -> None:
    """Record that this host had stopped reporting, once it reports again.

    The gap is a fact the account holder cannot see afterwards: the page only
    ever shows the agent's state right now. Nothing here claims the host is
    down at this moment -- it has just spoken -- and no poller exists on the
    backend, so a host that is still silent shows as NOT_REPORTING on the page
    rather than as an alert.
    """
    if previous is None or now - previous <= AGENT_HEARTBEAT_TTL:
        return
    settings = store.settings(principal.user_id)
    if not any(monitoring_enabled(settings, frame) for frame in TIMEFRAMES):
        return
    minutes = int((now - previous).total_seconds() // 60)
    pipeline.record(
        alerting.Outbox(store.open),
        user_id=principal.user_id,
        settings=settings,
        kind="AGENT_NOT_REPORTING",
        dedupe_key=f"silence:{principal.agent_id}:{previous.isoformat()}",
        subject="A host stopped reporting and has come back",
        detail=(
            f"This account's host sent nothing for about {minutes} minute(s). No candle "
            "was observed in that window, so nothing was verified and nothing was entered."
        ),
        now=now,
    )


def _workspace(principal: Principal) -> Workspace:
    try:
        return Workspace.of(principal)
    except (WorkspaceError, config.Unavailable) as exc:
        raise HTTPException(503, "workspace unavailable") from exc


# --- authentication ----------------------------------------------------------


# Historical research, read-only and kept apart from forward results.
RESEARCH_SUMMARY = Path(__file__).parents[1] / "adaptive_research.json"


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=256)


EXEC_PAUSED_KEY = "exec:paused"


def execution_status(
    settings: ExecSettings, killed: bool, paused: bool,
    broker_ready: bool, broker_detail: str | None, demo_ready: bool,
) -> dict:
    """One owner-facing state for automatic execution. A label, never a permission:
    every entry is still decided by the execution gates themselves."""
    if settings.mode == "DISABLED":
        return {"state": "OFF", "armed": False, "reason": (
            "Execution mode is DISABLED and the kill switch is engaged; nothing is placed."
            if killed else "Execution mode is DISABLED; nothing is placed.")}
    if killed:
        return {"state": "BLOCKED", "armed": False,
                "reason": "The kill switch is engaged; no entry is placed."}
    if settings.mode == "MT5_DEMO" and not demo_ready:
        return {"state": "BLOCKED", "armed": False, "reason": (
            "Demo sending lacks a current operator approval, a bound host or a verified "
            "terminal book.")}
    if not broker_ready:
        return {"state": "BLOCKED", "armed": False,
                "reason": broker_detail or "No connected broker account."}
    # What the engine can and cannot vouch for. The host command gate and the
    # terminal's send-enabled EA build are outside it, so a Demo state is never
    # "send verified" here; SIMULATED never reaches a broker at all.
    send = ({"path": "SIMULATED", "engine_verified": False, "host_and_ea_verified": False,
             "detail": "Simulated adapter; no broker order is ever sent."}
            if settings.mode == "SIMULATED" else
            {"path": "MT5_DEMO", "engine_verified": demo_ready, "host_and_ea_verified": False,
             "detail": "Engine-side Demo approval, bound host and terminal book are current. "
                       "The host command gate and the send-enabled EA are not verifiable "
                       "here: armed is not proof that an order can reach the broker."})
    if settings.auto_execute:
        return {"state": "RUNNING", "armed": True, "send": send, "reason": (
            "Automatic entries are armed for " + ", ".join(settings.auto_timeframes)
            + "; each still needs a fresh canonical BUY/SELL and every risk gate.")}
    if paused:
        return {"state": "PAUSED", "armed": False, "send": send,
                "reason": "Paused by the owner; no new entries."}
    return {"state": "READY", "armed": False, "send": send,
            "reason": "Configured and connected; automatic entries not started."}


def demo_session_view(
    session_state: str, grant, policy, settings: ExecSettings, killed: bool,
    demo_ready: bool, engine_capable: bool,
) -> dict:
    """The native Demo execution session as the owner sees it. Reads only.

    Host and EA readiness are never verifiable from the engine: they stay
    `UNKNOWN` here, so nothing on this page is labelled send-verified.
    """
    if session_state == "NO_SESSION":
        state = "OFF"
    elif session_state == "EXPIRED":
        state = "EXPIRED"
    elif session_state not in ("ACTIVE", "PAUSED") or killed or not demo_ready:
        state = "BLOCKED"
    elif session_state == "PAUSED":
        state = "PAUSED"
    elif settings.mode == "MT5_DEMO" and settings.auto_execute:
        state = "ARMED"
    else:
        state = "READY"
    return {
        "state": state,
        "detail": session_state,
        "session_id": grant.session_id if grant else None,
        "valid_until_utc": grant.valid_until_utc.isoformat() if grant else None,
        "timeframes": list(grant.timeframes) if grant else [],
        "max_lot": str(grant.max_lot) if grant else None,
        "max_concurrent": grant.max_concurrent if grant else None,
        "policy": {
            "review_id": policy.review_id,
            "valid_until_utc": policy.valid_until_utc.isoformat(),
            "account_masked": policy.account_masked,
            "max_session_minutes": policy.max_session_minutes,
        } if policy else None,
        "readiness": {
            "engine": "READY" if engine_capable and demo_ready else "NOT_READY",
            "host": "UNKNOWN",
            "ea": "UNKNOWN",
        },
        "instructions": None if policy else (
            "No owner-approved Demo execution policy is provisioned. Start a Demo "
            "execution session from VSignal.app only after the policy is installed."),
    }


@router.post("/auth/register")
def register(request: Request, body: Credentials) -> dict:
    """Create an account, when this deployment is open to registration.

    A private beta is the default: registration is refused unless the
    deployment's own environment opens it.
    """
    _available(request)
    if os.environ.get(REGISTRATION_ENV) != "open":
        raise HTTPException(403, "registration is closed on this deployment")
    store = _store()
    now = _now()
    try:
        user_id = store.create_user(body.email, body.password, now)
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except IdentityError as exc:
        raise HTTPException(422, str(exc)) from exc
    token = store.issue_session(user_id, now)
    # The workspace exists from the first moment the account does, so nothing
    # later has to decide whether to create one.
    _workspace(Principal(user_id=user_id, kind="SESSION", email=body.email.strip().lower()))
    return {"session_token": token, "email": body.email.strip().lower()}


@router.post("/auth/login")
def login(request: Request, body: Credentials) -> dict:
    _available(request)
    store = _store()
    now = _now()
    if not store.attempt_budget(body.email, ATTEMPT_BUDGET, HOUR, now):
        raise HTTPException(429, "too many sign-in attempts; try again later")
    try:
        token = store.login(body.email, body.password, now)
    except IdentityError as exc:
        raise HTTPException(401, str(exc)) from exc
    principal = store.session_principal(token, now)
    assert principal is not None
    if not store.spend(principal.user_id, "login", LOGIN_BUDGET, HOUR, now):
        store.revoke_session(token)
        raise HTTPException(429, "too many sign-ins for this account")
    return {"session_token": token, "email": principal.email}


@router.post("/auth/logout")
def logout(request: Request) -> dict:
    _available(request)
    store = _store()
    # Revoking an unknown token is a no-op, and says nothing about whether it
    # was ever valid.
    store.revoke_session(_bearer(request))
    return {"state": "SIGNED_OUT"}


@router.post("/auth/revoke-all")
def revoke_all(request: Request) -> dict:
    """End every session of the caller's own account, including this one."""
    store, principal = _session(request)
    return {"revoked": store.revoke_all_sessions(principal.owner)}


# --- broker accounts ---------------------------------------------------------

# What a terminal reports about its symbol and account. Missing is shown as missing.
REPORTED = ("digits", "tick_size", "tick_value", "contract_size", "volume_min", "volume_max",
            "volume_step", "stop_level_points", "freeze_level_points", "margin_per_lot",
            "margin_currency", "profit_currency", "commission_per_lot", "swap_mode",
            "swap_long", "swap_short", "filling_flags", "execution_mode", "sessions")
CENT_CURRENCIES = ("USC", "USX", "EUC")


def _account_view(owner: Principal, item: dict, now: datetime) -> dict:
    """One of the person's accounts as its own terminal last reported it. Reads only.

    A stale book is labelled stale and never counts as a connection, and a figure
    the terminal did not report is listed as unavailable rather than assumed.
    """
    workspace = _workspace(Principal(user_id=item["id"], kind="SESSION", email="",
                                     owner_id=owner.owner))
    view = {**item, "active": item["id"] == owner.user_id, "connection": "NEVER",
            "terminal": None, "specification": {}, "unavailable": [], "cash_note": None}
    try:
        book = Mt5LocalReadOnlyBroker(workspace.demo_state_path())
        account = book.account().as_dict()
        raw = json.loads(workspace.demo_state_path().read_text())
        age = now - datetime.fromisoformat(raw["read_at_utc"])
        tick_age = now - datetime.fromisoformat(raw["tick_at_utc"])
    except (BrokerUnavailable, OSError, ValueError, KeyError, TypeError):
        return view
    spec = raw.get("symbol_spec") or {}
    currency = str(raw.get("currency") or "")
    fresh = max(abs(age), abs(tick_age)) <= timedelta(seconds=30)
    view.update(
        connection="LIVE" if fresh else "STALE",
        terminal={
            "server": account["server"], "login_masked": account["login_masked"],
            "currency": currency, "cent": currency in CENT_CURRENCIES,
            "balance": account["balance"], "equity": account["equity"],
            "free_margin": raw.get("free_margin"), "leverage": raw.get("leverage"),
            "margin_mode": raw.get("margin_mode"), "symbol": spec.get("symbol"),
            "bid": raw.get("bid"), "ask": raw.get("ask"),
            "positions": raw.get("positions_total"), "pending": raw.get("pending_orders_total"),
            "utc_offset_seconds": raw.get("broker_utc_offset_seconds"),
            "read_at_utc": raw.get("read_at_utc"), "tick_at_utc": raw.get("tick_at_utc"),
        },
        cash_note=book.cash_unverified() or None,
    )
    reported = {name: spec.get(name) for name in REPORTED}
    if spec.get("commission_reviewed") is False or (
        spec.get("commission_reviewed") is None and spec.get("trade_allowed") is not True):
        reported["commission_per_lot"] = None  # zero here means "not reviewed", not "free"
    view["specification"] = {k: v for k, v in reported.items() if v is not None}
    view["unavailable"] = [k for k, v in reported.items() if v is None]
    return view


def _switch_blockers(store: Store, workspace: Workspace, view: dict, now: datetime) -> list[str]:
    """Why the selected account may not be left now. Nothing is closed or cancelled."""
    from app.local_gold_exec import UNRESOLVED
    from app.platform.demo_bridge import DemoCommands

    ledger = workspace.store()
    settings = ledger.settings()
    found = []
    if not ledger.killed() or settings.mode != "DISABLED" or settings.auto_execute:
        found.append("EXECUTION_NOT_OFF")
    if any(row["status"] in UNRESOLVED for row in ledger.orders(500)):
        found.append("UNRESOLVED_ORDER")
    terminal = view["terminal"] or {}
    if terminal.get("positions") or terminal.get("pending"):
        found.append("OPEN_POSITION")
    DemoCommands(store.open, workspace.user_id)
    with store.open() as db:
        if db.execute("SELECT 1 FROM demo_commands WHERE user_id=? AND receipt_json IS NULL "
                      "AND expires_utc>=? LIMIT 1",
                      (workspace.user_id, now.isoformat())).fetchone():
            found.append("UNRESOLVED_COMMAND")
    if any(monitoring_enabled(store.settings(workspace.user_id), frame) for frame in TIMEFRAMES):
        found.append("MONITORING_ON")
    if any(path.exists() for path in (
        workspace.read_only_full_book_path(), workspace.demo_session_grant_path(),
        workspace.demo_approval_path(), workspace.root / mobile_grant.NAME)):
        found.append("SESSION_OPEN")
    return found


class AccountAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]*$")


class AccountActivateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: str = Field(pattern=r"^[0-9a-f]{32}$")


@router.post("/accounts")
def add_account(request: Request, body: AccountAddRequest) -> dict:
    """An empty account workspace. It starts OFF and inherits no approval or setting."""
    store, principal = _session(request)
    try:
        account_id = store.add_broker_account(principal.owner, body.label.strip(), _now())
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    workspace = _workspace(Principal(user_id=account_id, kind="SESSION", email="",
                                     owner_id=principal.owner))
    workspace.journal("H1")
    workspace.store().set_killed(True)
    return _dashboard(store, principal, _workspace(principal))


@router.post("/accounts/activate")
def activate_account(request: Request, body: AccountActivateRequest) -> dict:
    """Select which of the caller's own accounts the page works on."""
    store, principal = _session(request)
    now = _now()
    accounts = {item["id"]: item for item in store.broker_accounts(principal.owner)}
    if body.account_id not in accounts:
        raise HTTPException(404, "unknown broker account")
    workspace = _workspace(principal)
    if body.account_id != principal.user_id:
        blockers = _switch_blockers(
            store, workspace, _account_view(principal, accounts[principal.user_id], now), now)
        if blockers:
            raise HTTPException(409, "cannot switch broker account: " + ", ".join(blockers))
        store.set_setting(principal.owner, "broker:active", body.account_id)
    selected = Principal(user_id=body.account_id, kind="SESSION", email=principal.email,
                         owner_id=principal.owner)
    return _dashboard(store, selected, _workspace(selected))


class AccountRenameRequest(AccountAddRequest):
    account_id: str = Field(pattern=r"^[0-9a-f]{32}$")


@router.post("/accounts/rename")
def rename_account(request: Request, body: AccountRenameRequest) -> dict:
    """The owner's own name for an account. Nothing else about it changes."""
    store, principal = _session(request)
    if body.account_id not in {item["id"] for item in store.broker_accounts(principal.owner)}:
        raise HTTPException(404, "unknown broker account")
    try:
        store.rename_broker_account(principal.owner, body.account_id, body.label.strip(), _now())
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return _dashboard(store, principal, _workspace(principal))


def remove_blockers(store: Store, owner: Principal, account_id: str, now: datetime) -> list[str]:
    """Why an account may not be taken off the list now. Reads only."""
    if account_id == owner.owner:
        return ["FIRST_ACCOUNT"]
    if store.active_account(owner.owner) == account_id:
        return ["ACCOUNT_SELECTED"]
    item = next((a for a in store.broker_accounts(owner.owner) if a["id"] == account_id), None)
    if item is None:
        return ["UNKNOWN_ACCOUNT"]
    workspace = _workspace(Principal(user_id=account_id, kind="SESSION", email="",
                                     owner_id=owner.owner))
    found = _switch_blockers(store, workspace, _account_view(owner, item, now), now)
    if workspace.demo_execution_policy_path().exists():
        found.append("DEMO_POLICY_PRESENT")
    return found


# --- user configuration ------------------------------------------------------


class MonitoringRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    timeframe: Timeframe
    enabled: bool


@router.post("/monitoring")
def set_monitoring(request: Request, body: MonitoringRequest) -> dict:
    """Start or stop automatic monitoring for one timeframe.

    This switch is the authorization the automatic pipeline requires. Turning
    it on starts nothing by itself: the account's own agent is what observes,
    and it is refused while this is off.
    """
    store, principal = _session(request)
    workspace = _workspace(principal)
    sweep(store, workspace, _now())  # the state this request changes
    store.set_setting(
        principal.user_id, f"{MONITORING_KEY}:{body.timeframe}", "ON" if body.enabled else "OFF"
    )
    if not body.enabled:
        # An account that is no longer observing must not keep a session open
        # behind which an alert could still be reserved.
        try:
            workspace.journal(body.timeframe).set_running(False)
        except WorkspaceError:
            pass
    sweep(store, workspace, _now())
    return _dashboard(store, principal, workspace)


@router.post("/check-now")
def check_now(request: Request, timeframe: Timeframe = "M15") -> dict:
    """Recheck this account's latest broker capture; never request a provider or order."""
    store, principal = _session(request)
    workspace = _workspace(principal)
    if (os.environ.get(pipeline.MARKET_DATA_ENV) != pipeline.BROKER
        or workspace.store().connection().get("kind") != "MT5_LOCAL"):
        raise HTTPException(409, "connected broker-only monitoring required")
    policy = workspace.policy(timeframe)
    if policy is None or not policy.valid_from_utc <= _now() <= policy.valid_until_utc:
        raise HTTPException(409, "current broker approval required")
    journal = workspace.journal(timeframe)
    if journal.latest() is None:
        raise HTTPException(409, "no current broker capture")
    check_gold(journal, policy_source=lambda: policy, broker_first=True)
    return _dashboard(store, principal, workspace)


class AlertOptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(min_length=1, max_length=64)
    enabled: bool


def _mobile_grant(workspace: Workspace, now: datetime):
    """The owner's native one-message authorization, and why it does not hold."""
    return mobile_grant.permitted(workspace, now)


def _mobile_authorization(workspace: Workspace, now: datetime) -> dict | None:
    """The native authorization as the owner gave it, whether or not it holds right now."""
    grant = mobile_grant.load(workspace.root / mobile_grant.NAME)
    return None if grant is None else {
        "scope": grant.scope, "current": grant.current(now),
        "valid_until_utc": grant.valid_until_utc.isoformat(),
        "max_messages": grant.max_messages, "kinds": list(getattr(grant, "kinds", ())),
    }


def _terminal_ea(workspace: Workspace, now: datetime) -> dict | None:
    """What a *fresh* terminal book says its EA contains, or nothing."""
    try:
        raw = json.loads(workspace.demo_state_path().read_text())
        fresh = abs(now - datetime.fromisoformat(raw["read_at_utc"])) <= timedelta(seconds=30)
        ea = raw.get("ea")
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return ea if fresh and isinstance(ea, dict) else None


def _journey(store: Store, principal: Principal, workspace: Workspace, view: dict,
             monitoring: dict, agents: list[dict], now: datetime) -> list[dict]:
    """The owner's path to monitoring, in the order it can be acted on. Reads only.

    Every state is something this engine or the account's own host observed; the
    page turns a code into what to do. `fault` is the host's own word for why the
    terminal could not be read.
    """
    settings = store.settings(principal.user_id)
    host = next((a for a in agents if a["state"] == "LIVE"), None)
    report = alerting.host_report(settings, host["agent_id"], now) if host else {}
    ea = _terminal_ea(workspace, now)
    approvals = [monitoring[frame].get("approval") or {} for frame in TIMEFRAMES]
    ended = [a["valid_until_utc"] for a in approvals
             if a.get("valid_until_utc") and not a.get("active")]
    enrolled = any(a["state"] != "REVOKED" for a in agents)
    steps = [
        ("HOST_ENROLLED", "OK" if enrolled else "TODO", {}),
        ("APPROVAL", "OK" if all(a.get("active") for a in approvals) else "TODO",
         {"reason": "EXPIRED" if ended else "NONE", "until": max(ended, default=None)}),
        ("HOST_REPORTING", "OK" if host else "TODO", {"profile": report.get("profile")}),
        ("TERMINAL", "OK" if view["connection"] == "LIVE" else "TODO",
         {"fault": report.get("terminal_fault"),
          "server": (view["terminal"] or {}).get("server")}),
        ("EA_BUILD", "WARN" if ea and ea.get("order_code") else "OK" if ea else "UNKNOWN",
         {"order_code": bool(ea and ea.get("order_code"))}),
        ("BROKER_CONNECTED", "OK" if workspace.store().connection().get("kind") == "MT5_LOCAL"
         else "TODO", {}),
        ("MONITORING", "OK" if any(monitoring[frame]["enabled"] for frame in TIMEFRAMES)
         else "TODO", {}),
    ]
    return [{"code": code, "state": state, **extra} for code, state, extra in steps]


class AlertTimeframeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    timeframe: Timeframe
    enabled: bool


class AlertReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[int] | None = Field(default=None, max_length=alerting.MAX_LIST)
    read: bool


class MobileOptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    metaquotes_id: str | None = Field(default=None, max_length=64)
    agent_id: str | None = Field(default=None, max_length=64)


class MobileConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alert_id: int = Field(gt=0)


@router.post("/alerts/mobile")
def mobile_opt(request: Request, body: MobileOptRequest) -> dict:
    """Pair or revoke this user's own MT5 Mobile identity; delivery remains disabled.

    A pairing is bound to one of the caller's own enrolled hosts, and every
    change withdraws what was held for, or proven by, the earlier one.
    """
    store, principal = _session(request)
    user_id = principal.user_id
    values = None
    if body.enabled:
        if body.metaquotes_id is None:
            raise HTTPException(422, "MetaQuotes ID required")
        hosts = [agent["agent_id"] for agent in store.agents(user_id, _now())
                 if agent["state"] != "REVOKED"]
        if body.agent_id is not None and body.agent_id not in hosts:
            raise HTTPException(422, "unknown host")
        try:
            fingerprint, suffix = alerting.mobile_id_record(body.metaquotes_id)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        # One host is unambiguous; with several, the user names one.
        agent_id = body.agent_id or (hosts[0] if len(hosts) == 1 else "")
        before = store.settings(user_id)
        if (before.get("mobile:opted_in") == "ON" and before.get("mobile:agent_id") == agent_id
                and before.get("mobile:pairing_id")
                and alerting.mobile_id_matches(before.get("mobile:id_hash", ""),
                                               body.metaquotes_id)):
            # The same handset, terminal and host: nothing new is paired and no proof is lost.
            return {"enabled": True, "state": "UNCHANGED", "in_flight_not_recallable": 0,
                    "handset_verified": alerting.handset_verified(before)}
        values = {"id_hash": fingerprint, "id_suffix": suffix, "agent_id": agent_id}
    in_flight = alerting.MobileOutbox(store.open).pair(user_id, values, _now())
    return {"enabled": body.enabled, "state": "PREPARED_DISABLED" if body.enabled else "OFF",
            "in_flight_not_recallable": in_flight}


@router.post("/alerts/mobile/test")
def mobile_test(request: Request) -> dict:
    """Queue one non-sensitive test. Refused with the reasons while any gate blocks."""
    store, principal = _session(request)
    now = _now()
    workspace = _workspace(principal)
    grant, refusal = _mobile_grant(workspace, now)
    ready = alerting.mobile_readiness(
        store.settings(principal.user_id), store.agents(principal.user_id, now), refusal,
        _terminal_ea(workspace, now), now)
    if not ready["can_test"]:
        blocked = ", ".join(gate["code"] for gate in ready["gates"]
                            if gate["state"] == "BLOCK" and gate["code"] != "HANDSET_VERIFIED")
        raise HTTPException(409, f"test notification unavailable: {blocked}")
    if alerting.MobileOutbox(store.open).test_spent(principal.user_id, grant.valid_from_utc):
        raise HTTPException(429, "this authorization's one test was already requested")
    pipeline.record(
        alerting.Outbox(store.open), user_id=principal.user_id,
        settings=store.settings(principal.user_id), kind="MOBILE_TEST",
        dedupe_key=f"test:{now.isoformat()}", subject="Notification test",
        detail="A test requested by the account holder. It carries no account or order data.",
        now=now, evidence="TEST",
    )
    return {"state": "QUEUED", "handset_confirmed": False}


@router.post("/alerts/mobile/confirm")
def mobile_confirm(request: Request, body: MobileConfirmRequest) -> dict:
    """The owner's statement that the terminal-accepted test reached the handset."""
    store, principal = _session(request)
    if not alerting.MobileOutbox(store.open).confirm_test(
        principal.user_id, body.alert_id, _now()):
        raise HTTPException(409, "no terminal-accepted test of this pairing to confirm")
    return {"state": "OWNER_CONFIRMED", "handset_confirmed": True}


@router.post("/alerts/opt")
def opt_alert(request: Request, body: AlertOptRequest) -> dict:
    """Opt one kind of alert in or out. Absent is out; nothing is on by default."""
    store, principal = _session(request)
    if body.kind not in alerting.OPTABLE:
        raise HTTPException(422, "unknown alert kind")
    if body.kind == "BROKER_SIGNAL_OBSERVED" and not alerting.BROKER_SIGNAL_ALERT_APPROVED:
        raise HTTPException(409, "this alert's contract is not in force")
    if body.enabled and not alerting.opted_in(store.settings(principal.user_id), body.kind):
        store.set_setting(principal.user_id, f"alert_since:{body.kind}", _now().isoformat())
    store.set_setting(
        principal.user_id, f"alert:{body.kind}", "ON" if body.enabled else "OFF"
    )
    alerting.MobileOutbox(store.open).enforce(principal.user_id)
    return {"kind": body.kind, "enabled": body.enabled, "channel": alerting.OUTBOX,
            "delivery_note": (
                "Alerts are recorded in this account's outbox. No push, email or webhook "
                "delivery is enabled on this deployment."
            )}


@router.post("/alerts/timeframe")
def opt_timeframe(request: Request, body: AlertTimeframeRequest) -> dict:
    """Include or leave out alerts about one timeframe. It changes no monitoring."""
    store, principal = _session(request)
    store.set_setting(principal.user_id, f"alert_tf:{body.timeframe}",
                      "ON" if body.enabled else "OFF")
    alerting.MobileOutbox(store.open).enforce(principal.user_id)
    return {"timeframe": body.timeframe, "enabled": body.enabled}


@router.post("/alerts/read")
def read_alerts(request: Request, body: AlertReadRequest) -> dict:
    store, principal = _session(request)
    return {"changed": alerting.Outbox(store.open).mark_read(
        principal.user_id, body.ids, body.read, _now())}


@router.post("/alerts/refresh")
def refresh_alerts(request: Request) -> dict:
    """Record what has happened since, then answer as the dashboard does."""
    store, principal = _session(request)
    workspace = _workspace(principal)
    sweep(store, workspace, _now())
    return _dashboard(store, principal, workspace)


@router.get("/alerts")
def list_alerts(request: Request, limit: int = 50) -> dict:
    store, principal = _session(request)
    outbox = alerting.Outbox(store.open)
    settings = store.settings(principal.user_id)
    return {
        "alerts": outbox.list(principal.user_id, limit),
        "summary": outbox.summary(principal.user_id),
        "kinds": sorted(alerting.OPTABLE),
        "opted_in": sorted(
            kind for kind in alerting.OPTABLE if alerting.opted_in(settings, kind)
        ),
    }


@router.post("/exec/settings")
def save_exec_settings(request: Request, body: ExecSettings) -> dict:
    """Store this account's execution policy. Rejected outright if inconsistent.

    `mode` may reach `SIMULATED` here. It may never reach a live-money mode:
    `ExecSettings` has no such value, and the only adapters wired in are the
    simulator and a read-only MT5 reader that refuses to send.
    """
    store, principal = _session(request)
    apply_exec_settings(store, principal, _workspace(principal), body)
    return _dashboard(store, principal, _workspace(principal))


def apply_exec_settings(store: Store, principal: Principal, workspace: Workspace,
                        body: ExecSettings) -> None:
    """The one rule for saving a policy, for the page and for the native control panel."""
    ledger = workspace.store()
    if body.auto_execute and os.environ.get(pipeline.MARKET_DATA_ENV) == pipeline.BROKER:
        approval = pipeline.broker_first_execution_approval(workspace, store, _now())
        if (approval is None or body.mode not in ("SIMULATED", "MT5_DEMO")
            or any(body.effective(frame).max_concurrent > approval.max_concurrent
                   for frame in body.auto_timeframes)
            or any(not approval.current(_now(), mode=body.mode, timeframe=frame)
                   for frame in body.auto_timeframes)):
            raise HTTPException(403, "separate bound broker-first Demo execution approval required")
    if body.mode == "MT5_DEMO":

        approval = workspace.demo_approval()
        if (config.synthetic() or not demo_bridge.DEMO_SEND_AUTHORIZED or approval is None
            or not approval.current(_now())
            or not store.agent_bound(principal.user_id, approval.device_id, _now())
            or ledger.connection().get("kind") != "MT5_LOCAL"):
            raise HTTPException(403, "Demo execution needs current operator and device approval")
        # 4B-2: the website never mints or extends a grant; it may only arm inside
        # a current native session, and only within that session's bounds.
        grant = workspace.demo_session_grant()
        session = demo_bridge.session_grant_state(
            grant, workspace.demo_execution_policy(), _now(), user_id=principal.user_id,
            device_id=approval.device_id, account_binding=approval.account_binding,
        )
        if session not in ("ACTIVE", "PAUSED") or (body.auto_execute and session != "ACTIVE"):
            raise HTTPException(
                403, f"a current native Demo execution session is required ({session})")
        if body.auto_execute:
            envelope = workspace.demo_execution_policy()
            beyond = settings_beyond(body, grant, envelope)
            if beyond:
                raise HTTPException(
                    403, "settings exceed the owner-approved Demo envelope: " + ", ".join(beyond))
        try:
            demo_bridge.Mt5DemoBroker(
                workspace.demo_state_path(),
                demo_bridge.DemoCommands(store.open, principal.user_id),
                approval, approval.device_id, _now(),
            )
        except (BrokerUnavailable, ValueError, OSError) as exc:
            raise HTTPException(409, "fresh full Demo terminal book required") from exc
    if ledger.killed() and body.mode != "DISABLED":
        raise HTTPException(
            409,
            "the kill switch is engaged; release it before enabling execution",
        )
    ledger.save_settings(body)


def settings_beyond(body: ExecSettings, bounds, envelope) -> list[str]:
    """Which settings are wider than the session (or the policy it would get) allows.

    What an entry is judged against, not only what was typed: presets and per-timeframe
    values meet the same owner envelope.
    """
    frames = [body.effective(frame) for frame in body.auto_timeframes]
    return [name for name, wider in (
        ("timeframes", not set(body.auto_timeframes) <= set(bounds.timeframes)),
        ("max_concurrent", any(e.max_concurrent > bounds.max_concurrent for e in frames)),
        ("max_trades_per_day",
         any(e.max_trades_per_day > envelope.max_trades_per_day for e in frames)),
        ("max_exposure_lots",
         any(e.max_exposure_lots > envelope.max_exposure_lots for e in frames)),
        ("manual_lot", any(e.lot_mode == "MANUAL" and e.manual_lot > bounds.max_lot
                           for e in frames)),
        ("exit_mode", any(e.exit_mode == "NONE" and not bounds.allow_unprotected
                          for e in frames)),
    ) if wider]


class ExecutionControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["START", "PAUSE", "STOP"]


@router.post("/exec/control")
def execution_control(request: Request, body: ExecutionControl) -> dict:
    store, principal = _session(request)
    workspace = _workspace(principal)
    ledger = workspace.store()
    settings = ledger.settings()
    if body.action == "START":
        # A refused start raises here and leaves the pause record untouched.
        save_exec_settings(request, settings.model_copy(update={"auto_execute": True}))
    else:
        ledger.save_settings(settings.model_copy(update={
            "auto_execute": False,
            "mode": "DISABLED" if body.action == "STOP" else settings.mode,
        }))
    # Display state only, written after the change it describes was saved; a
    # pause is the owner's own record, never a permission.
    store.set_setting(principal.user_id, EXEC_PAUSED_KEY, "ON" if body.action == "PAUSE" else "OFF")
    return _dashboard(store, principal, workspace)


class LotPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    capital: Decimal = Field(gt=0, le=Decimal("100000000"), decimal_places=2)


@router.post("/exec/lot-preview")
def lot_preview(request: Request, body: LotPreviewRequest) -> dict:
    """`capital / 100000` on the connected broker's volume grid. Reads only.

    It saves nothing and places nothing: the same `auto_lot` rule an entry uses,
    shown in advance. Below the broker minimum is a refusal, never a promotion.
    """
    store, principal = _session(request)
    workspace = _workspace(principal)
    ledger = workspace.store()
    try:
        broker = pipeline.broker_for(workspace, ledger, workspace.ledger_journal(), store)
        spec = broker.spec()
        unverified = broker.cash_unverified() if hasattr(broker, "cash_unverified") else ""
    except Exception as exc:  # noqa: BLE001 - no broker, no grid to preview against
        raise HTTPException(409, "connected broker volume specification unavailable") from exc
    if unverified:
        raise HTTPException(409, unverified)
    divisor = ledger.settings().equity_divisor
    lot, detail = auto_lot(body.capital, divisor, spec)
    return {
        "capital": str(body.capital),
        "divisor": divisor,
        "lot": str(lot) if lot is not None else None,
        "blocked": lot is None,
        "detail": detail,
        "volume_min": str(spec.volume_min),
        "volume_step": str(spec.volume_step),
        "volume_max": str(spec.volume_max),
        "hypothetical": True,
        "note": "Hypothetical: this capital is not saved and does not change order sizing. "
                "Entries size from the broker balance (AUTO_COMPOUND) or the manual lot, and "
                "must still pass the cash-risk, margin, exposure and broker limits.",
    }


class ConnectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["SIMULATED", "MT5_LOCAL"]


@router.post("/exec/connect")
def connect(request: Request, body: ConnectRequest) -> dict:
    """Connect this account's own trading account.

    `SIMULATED` is the offline simulator. `MT5_LOCAL` is this account's own
    read-only MT5 export, written into its own workspace by its own agent: it
    is never shared with another account and it cannot send an order.
    """
    store, principal = _session(request)
    workspace = _workspace(principal)
    workspace.store().set_connection({"kind": body.kind, "connected_utc": _now().isoformat()})
    return _dashboard(store, principal, workspace)


@router.post("/exec/disconnect")
def disconnect(request: Request) -> dict:
    store, principal = _session(request)
    workspace = _workspace(principal)
    ledger = workspace.store()
    ledger.set_connection(None)
    # Disconnecting a broker must not leave automatic execution armed against
    # an account that is no longer there.
    ledger.save_settings(ledger.settings().model_copy(update={"auto_execute": False}))
    return _dashboard(store, principal, workspace)


class KillRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    engaged: bool


@router.post("/exec/kill")
def kill(request: Request, body: KillRequest) -> dict:
    """Engage or release this account's kill switch.

    Engaging it stops new entries and disables execution. It never closes an
    open position: a close can slip or fail, and no hidden close is allowed.
    """
    store, principal = _session(request)
    workspace = _workspace(principal)
    ledger = workspace.store()
    if not body.engaged and workspace.demo_session_grant() is None and (
        workspace.read_only_full_book_path().exists()
        or (workspace.root / mobile_grant.NAME).exists()
    ):
        # Read-only observation and phone delivery hold only while execution is off.
        raise HTTPException(409, "emergency stop stays on during read-only monitoring or "
                                 "phone delivery; settings can be saved with it on")
    sweep(store, workspace, _now())  # the state this request changes
    ledger.set_killed(body.engaged)
    if body.engaged:
        ledger.save_settings(
            ledger.settings().model_copy(update={"mode": "DISABLED", "auto_execute": False})
        )
    sweep(store, workspace, _now())
    return _dashboard(store, principal, workspace)


class WindowsAuthorization(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=256)
    confirmation: Literal["AUTHORIZE DEMO"]
    limits: dict[str, object]


class WindowsSessionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["START_MONITORING", "START_DEMO", "PAUSE", "RESUME", "END",
                    "EMERGENCY_STOP", "REVOKE_AUTHORIZATION"]
    minutes: int = Field(default=60, ge=1, le=1440)
    password: str | None = Field(default=None, max_length=256)
    confirmation: str = Field(default="", max_length=40)


class WindowsMobileAuthorization(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=256)
    confirmation: Literal["AUTHORIZE NOTIFICATIONS"]


class WindowsMobileAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["START_TEST", "START_ALERTS", "REVOKE"]
    review_id: str = Field(default="", max_length=64)
    password: str | None = Field(default=None, max_length=256)
    confirmation: str = Field(default="", max_length=40)
    minutes: int = Field(default=30, ge=1, le=1440)
    messages: int = Field(default=1, ge=1, le=50)
    kinds: tuple[str, ...] = Field(default=(), max_length=40)
    beside_demo: bool = False


def _windows_owner(store: Store, principal: Principal, password: str) -> None:
    if not store.attempt_budget(principal.email, ATTEMPT_BUDGET, HOUR, _now()):
        raise HTTPException(429, "too many owner confirmation attempts")
    if not store.reauthenticate(principal.owner, password):
        raise HTTPException(403, "owner confirmation failed")


def _windows_enabled() -> None:
    if os.name != "nt" or os.environ.get("VSIGNAL_WINDOWS_SESSIONS") != "true":
        raise HTTPException(404, "Windows owner sessions are unavailable")


@router.post("/exec/windows/authorize")
def windows_authorize(request: Request, body: WindowsAuthorization) -> dict:
    _windows_enabled()
    store, principal = _session(request)
    _windows_owner(store, principal, body.password)
    try:
        result = windows_session.authorize(store, principal.user_id, dict(body.limits))
    except (windows_session.Refused, BrokerUnavailable, ValidationError,
            ValueError, OSError) as exc:
        raise HTTPException(409, str(exc)[:200]) from exc
    return {"authorization": result,
            "dashboard": _dashboard(store, principal, _workspace(principal))}


@router.post("/alerts/windows/authorize")
def windows_mobile_authorize(request: Request, body: WindowsMobileAuthorization) -> dict:
    _windows_enabled()
    store, principal = _session(request)
    _windows_owner(store, principal, body.password)
    try:
        result = windows_mobile.authorize(store, principal.user_id)
    except (windows_session.Refused, ValueError, OSError) as exc:
        raise HTTPException(409, str(exc)[:200]) from exc
    return {"authorization": result,
            "dashboard": _dashboard(store, principal, _workspace(principal))}


@router.post("/alerts/windows/session")
def windows_mobile_session(request: Request, body: WindowsMobileAction) -> dict:
    _windows_enabled()
    store, principal = _session(request)
    if body.action != "REVOKE":
        if body.confirmation != body.action.replace("_", " ") or not body.password:
            raise HTTPException(403, "explicit owner confirmation is required")
        _windows_owner(store, principal, body.password)
    try:
        if body.action == "REVOKE":
            result = windows_mobile.revoke(store, principal.user_id)
        else:
            result = windows_mobile.start(
                store, principal.user_id, body.review_id, minutes=body.minutes,
                messages=body.messages if body.action == "START_ALERTS" else None,
                kinds=body.kinds if body.action == "START_ALERTS" else (),
                beside_demo=body.beside_demo if body.action == "START_ALERTS" else False,
            )
    except (windows_session.Refused, ValidationError, ValueError, OSError) as exc:
        raise HTTPException(409, str(exc)[:200]) from exc
    return {"session": result, "dashboard": _dashboard(store, principal, _workspace(principal))}


@router.post("/exec/windows/session")
def windows_session_action(request: Request, body: WindowsSessionAction) -> dict:
    _windows_enabled()
    store, principal = _session(request)
    if body.action in ("START_MONITORING", "START_DEMO", "RESUME", "REVOKE_AUTHORIZATION"):
        if body.confirmation != body.action.replace("_", " ") or not body.password:
            raise HTTPException(403, "explicit owner confirmation is required")
        _windows_owner(store, principal, body.password)
    try:
        if body.action == "START_MONITORING":
            result = windows_session.start(store, principal.user_id, "MONITORING", body.minutes)
        elif body.action == "START_DEMO":
            result = windows_session.start(store, principal.user_id, "DEMO", body.minutes)
        elif body.action == "PAUSE":
            result = windows_session.pause(store, principal.user_id)
        elif body.action == "RESUME":
            result = windows_session.resume(store, principal.user_id)
        elif body.action == "REVOKE_AUTHORIZATION":
            result = windows_session.revoke_authorization(store, principal.user_id)
        else:
            reason = "EMERGENCY_STOP" if body.action == "EMERGENCY_STOP" else "OWNER_ENDED"
            if body.action == "EMERGENCY_STOP":
                _workspace(principal).store().set_killed(True)
            result = windows_session.end(store, principal.user_id, reason)
    except (windows_session.Refused, ValidationError, ValueError, OSError) as exc:
        raise HTTPException(409, str(exc)[:200]) from exc
    return {"session": result, "dashboard": _dashboard(store, principal, _workspace(principal))}


def _demo_uat_preview(store: Store, principal: Principal, workspace: Workspace, now: datetime):
    """No provider call and no order: all values come from this user's bound journals/book."""
    from app.platform.demo_bridge import DemoCommands, DemoSpec, Mt5DemoBroker, uat_planned_max_loss

    if config.synthetic() or os.environ.get(pipeline.MARKET_DATA_ENV) != pipeline.LIVE:
        raise HTTPException(403, "real Demo and live canonical source required")
    ledger = workspace.store()
    base = workspace.demo_approval()
    if (base is None or not base.current(now)
        or not store.agent_bound(principal.user_id, base.device_id, now)
        or ledger.connection().get("kind") != "MT5_LOCAL" or ledger.killed()):
        raise HTTPException(409, "bound Demo account, host and released kill switch required")
    try:
        broker = Mt5DemoBroker(workspace.demo_state_path(),
                               DemoCommands(store.open, principal.user_id),
                               base, base.device_id, now)
        if broker._data.get("pending_orders_total") != 0 or broker.positions():
            raise BrokerUnavailable("one-order Demo UAT requires no position or pending order")
        if any(row["status"] in ("RESERVED", "OPEN", "UNCERTAIN") for row in ledger.orders(500)):
            raise BrokerUnavailable("unresolved account exposure blocks one-order UAT")
        for timeframe in TIMEFRAMES:
            policy = workspace.policy(timeframe)
            if policy is None:
                continue
            signal, _ = demo_uat_candidate(workspace.journal(timeframe), timeframe,
                                            policy, broker, now)
            if signal is None:
                continue
            prospective = ledger.settings().model_copy(update={
                "mode": "MT5_DEMO", "auto_execute": False,
            })
            plan = plan_entry(store=ledger, broker=broker, settings=prospective,
                              signal=signal, now=now, positions=(), demo_uat=True)
            if plan.allowed and plan.lot is not None and plan.sl is not None and plan.tp is not None:
                quote = broker.quote()
                entry = quote.ask if signal.direction == "BUY" else quote.bid
                worst_loss = uat_planned_max_loss(
                    signal.direction, plan.lot, entry, plan.sl,
                    DemoSpec.model_validate(broker._data["symbol_spec"]),
                )
                remaining = plan.risk_budget - ledger.exposure(broker.spec(), now)["used"]
                if worst_loss > remaining:
                    continue
                return ledger, broker, signal, plan, {
                    "account_masked": broker.account().login_masked,
                    "server": "Monex-Demo",
                    "account_binding": base.account_binding,
                    "device_id": base.device_id,
                    "user_id": principal.user_id,
                    "symbol": "XAUUSD.m", "timeframe": timeframe,
                    "bar_open_utc": signal.bar_open_utc.isoformat(),
                    "evidence_nonce": signal.nonce, "side": signal.direction,
                    "policy_fingerprint": policy_fingerprint(policy),
                    "canonical_entry": str(signal.entry), "entry_quote": str(entry),
                    "lot": str(plan.lot), "sl": str(plan.sl), "tp": str(plan.tp),
                    "max_cash_loss": str(worst_loss),
                    "cash_loss_basis": "planned stop-out including allowed entry deviation; market gaps can exceed it",
                    "max_exposure_lots": str(plan.lot),
                    "max_spread": str(policy.max_spread),
                    "issued_at_utc": now.isoformat(),
                    "valid_until_utc": (now + timedelta(minutes=5)).isoformat(),
                    "reference_status": "REFERENCE_MISMATCH",
                    "trade_eligible": False,
                }
    except (BrokerUnavailable, ExecutionNotAuthorized, ValueError, OSError) as exc:
        raise HTTPException(409, str(exc)[:200]) from exc
    raise HTTPException(409, "no fresh canonical BUY/SELL passes Demo UAT price and risk gates")


@router.get("/exec/demo-uat/preview")
def demo_uat_preview(request: Request) -> dict:
    store, principal = _session(request)
    _, _, _, _, payload = _demo_uat_preview(store, principal, _workspace(principal), _now())
    return payload


@router.post("/exec/demo-uat/submit")
def demo_uat_submit(request: Request) -> dict:
    """Separate owner-authorized one-order path; disabled by default in code."""

    store, principal = _session(request)
    workspace = _workspace(principal)
    now = _now()
    if not demo_bridge.DEMO_SEND_AUTHORIZED:
        raise HTTPException(403, "Demo sending disabled in code")
    ledger, _, signal, plan, payload = _demo_uat_preview(store, principal, workspace, now)
    approved = workspace.demo_uat_approval()
    if approved is None or not approved.current(now) or not approved.review_id:
        raise HTTPException(403, "current one-order owner approval required")
    fields = ("user_id", "device_id", "account_binding", "account_masked", "server",
              "symbol", "timeframe", "bar_open_utc",
              "evidence_nonce", "policy_fingerprint", "side", "canonical_entry", "entry_quote", "lot",
              "sl", "tp", "max_cash_loss", "max_exposure_lots", "max_spread")
    approved_values = approved.model_dump(mode="python")
    if any((approved_values[key].isoformat() if isinstance(approved_values[key], datetime)
            else str(approved_values[key])) != str(payload[key]) for key in fields):
        raise HTTPException(403, "one-order approval differs from current broker plan")
    settings = ledger.settings()
    if settings.mode != "MT5_DEMO" or settings.auto_execute:
        raise HTTPException(409, "Demo UAT requires MT5_DEMO with ordinary auto-entry off")
    broker = demo_bridge.Mt5DemoBroker(
        workspace.demo_state_path(), demo_bridge.DemoCommands(store.open, principal.user_id),
        workspace.demo_approval(), approved.device_id, now, approved,
    )
    outcome = submit(store=ledger, broker=broker, settings=settings,
                     signal=signal, now=now, origin="DEMO_ONLY_UAT", demo_uat=True)
    return {"uat": "ONE_ORDER", "reference_status": "REFERENCE_MISMATCH",
            "outcome": outcome, "trade_eligible": False}


class SmokeSide(BaseModel):
    model_config = ConfigDict(extra="forbid")
    side: Literal["BUY", "SELL"]


def _demo_smoke_preview(store: Store, principal: Principal, workspace: Workspace,
                        side: str, now: datetime, issued: datetime, nonce: str):
    """Owner-selected Demo transport check; never a canonical market decision."""
    from app.platform.demo_bridge import (
        DemoCommands, DemoSpec, Mt5DemoBroker, demo_order_rules, uat_planned_max_loss,
    )
    from app.local_gold_mt5_exec import build_order_request

    if config.synthetic():
        raise HTTPException(403, "real Demo terminal required")
    ledger = workspace.store()
    base = workspace.demo_approval()
    settings = ledger.settings()
    if (base is None or not base.current(now)
        or not store.agent_bound(principal.user_id, base.device_id, now)
        or ledger.connection().get("kind") != "MT5_LOCAL"
        or settings.mode != "DISABLED" or settings.auto_execute):
        raise HTTPException(409, "bound Demo host and disabled ordinary execution required")
    try:
        broker = Mt5DemoBroker(workspace.demo_state_path(),
                               DemoCommands(store.open, principal.user_id),
                               base, base.device_id, now)
        spec = DemoSpec.model_validate(broker._data["symbol_spec"])
        if (spec.commission_per_lot != Decimal("1.00")
            or broker._data.get("positions_total") != 0
            or broker._data.get("pending_orders_total") != 0
            or any(row["status"] in ("RESERVED", "OPEN", "UNCERTAIN")
                   for row in ledger.orders(500))):
            raise BrokerUnavailable("reviewed fee and flat, resolved Demo book required")
        signal = ExecSignal(side, issued, None, "TRANSPORT_SMOKE", nonce, "SMOKE")
        plan = plan_entry(store=ledger, broker=broker, settings=settings,
                          signal=signal, now=now, positions=(), transport_smoke=True)
        quote = broker.quote()
        entry = quote.ask if side == "BUY" else quote.bid
        if plan.lot is None or plan.lot != Decimal("0.01") or plan.sl is None or plan.tp is None:
            raise BrokerUnavailable("smoke lot or protective exits cannot be planned")
        filling, minimum_stop = demo_order_rules(broker._data["symbol_spec"])
        build_order_request(
            intent_id=f"MT5_DEMO:SMOKE:{side}:{issued.isoformat()}",
            direction=side, lot=plan.lot, sl=plan.sl, tp=plan.tp,
            quote=quote, spec=broker.spec(), min_stop_distance=minimum_stop,
            filling=filling, deviation=base.max_deviation_points,
            tick_size=spec.tick_size,
        )
        loss = uat_planned_max_loss(side, plan.lot, entry, plan.sl, spec,
                                    2 * base.max_deviation_points)
        if loss > Decimal("10") or loss > plan.risk_budget - ledger.exposure(broker.spec(), now)["used"]:
            raise BrokerUnavailable("smoke planned loss exceeds the cash or daily risk cap")
        payload = {
            "origin": "DEMO_TRANSPORT_SMOKE", "ai_generated": False,
            "account_masked": broker.account().login_masked, "server": "Monex-Demo",
            "user_id": principal.user_id, "device_id": base.device_id,
            "account_binding": base.account_binding,
            "symbol": "XAUUSD.m", "side": side, "lot": str(plan.lot),
            "entry_quote": str(entry), "sl": str(plan.sl), "tp": str(plan.tp),
            "commission": str(broker.spec().settled_commission(plan.lot)),
            "max_cash_loss": str(loss), "max_exposure_lots": "0.01",
            "notional_exposure_usd": str((entry * plan.lot * spec.contract_size).quantize(
                Decimal("0.01"))),
            "risk_budget_usd": str(plan.risk_budget),
            "max_spread": str(min(settings.max_spread, base.max_spread)),
            "max_deviation_points": base.max_deviation_points,
            "point": str(spec.point), "tick_size": str(spec.tick_size),
            "execution_mode": spec.execution_mode,
            "cash_loss_basis": "stop-out including allowed entry deviation; gaps may exceed it",
            "preview_nonce": nonce, "preview_issued_at_utc": issued.isoformat(),
            "approval_expires_no_later_than_utc": (issued + timedelta(minutes=2)).isoformat(),
            "positions_total": 0, "pending_orders_total": 0,
            "reference_status": "NOT_APPLICABLE_TRANSPORT_SMOKE",
            "trade_eligible": False, "ready": plan.allowed,
            "risk_gates": [gate.as_dict() for gate in plan.gates],
        }
        return ledger, broker, signal, plan, payload
    except (BrokerUnavailable, ExecutionNotAuthorized, ValueError, OSError) as exc:
        raise HTTPException(409, str(exc)[:200]) from exc


@router.post("/exec/demo-smoke/preview")
def demo_smoke_preview(request: Request, body: SmokeSide) -> dict:
    store, principal = _session(request)
    now = _now()
    return _demo_smoke_preview(store, principal, _workspace(principal), body.side, now,
                               now, secrets.token_hex(16))[4]


@router.post("/exec/demo-smoke/submit")
def demo_smoke_submit(request: Request) -> dict:
    """One owner-approved Demo transport intent; no canonical signal or automatic entry."""

    store, principal = _session(request)
    workspace = _workspace(principal)
    now = _now()
    approved = workspace.demo_smoke_approval()
    if (approved is None or not approved.current(now)
        or demo_bridge.DEMO_SMOKE_SEND_REVIEW_ID != approved.review_id):
        raise HTTPException(403, "one-order Demo transport authorization is off")
    ledger, _, signal, plan, payload = _demo_smoke_preview(
        store, principal, workspace, approved.side, now,
        approved.preview_issued_at_utc, approved.preview_nonce,
    )
    base = workspace.demo_approval()
    if (not plan.allowed or approved.user_id != principal.user_id
        or approved.device_id != base.device_id
        or approved.account_binding != base.account_binding
        or approved.account_masked != payload["account_masked"]
        or any(str(getattr(approved, key)) != payload[key] for key in (
            "side", "lot", "commission", "max_cash_loss",
        )) or approved.max_deviation_points != base.max_deviation_points
        or abs(Decimal(payload["entry_quote"]) - approved.entry_quote)
           > base.max_deviation_points * Decimal(payload["point"])
        or Decimal(payload["sl"]) - approved.sl
           != Decimal(payload["entry_quote"]) - approved.entry_quote
        or Decimal(payload["tp"]) - approved.tp
           != Decimal(payload["entry_quote"]) - approved.entry_quote
        or approved.max_spread > min(ledger.settings().max_spread, base.max_spread)):
        raise HTTPException(409, "smoke approval differs from fresh broker plan or risk gates")
    broker = demo_bridge.Mt5DemoBroker(
        workspace.demo_state_path(), demo_bridge.DemoCommands(store.open, principal.user_id),
        base, base.device_id, now, smoke_approval=approved,
    )
    outcome = submit(store=ledger, broker=broker, settings=ledger.settings(),
                     signal=signal, now=now, origin="DEMO_TRANSPORT_SMOKE",
                     transport_smoke=True)
    return {"origin": "DEMO_TRANSPORT_SMOKE", "ai_generated": False,
            "outcome": outcome, "trade_eligible": False}


class SyntheticApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    timeframe: Timeframe


@router.post("/approval/synthetic")
def install_synthetic_approval(request: Request, body: SyntheticApprovalRequest) -> dict:
    """Install a labelled synthetic approval for one timeframe.

    Refused unless the deployment declares itself synthetic. A real approval is
    an owner and broker gate: it is placed in the workspace by the operator and
    never requested by a user.
    """
    store, principal = _session(request)
    workspace = _workspace(principal)
    now = _now()
    try:
        workspace.install_policy(synthetic_env.approval(now, body.timeframe))
    except (synthetic_env.NotSynthetic, WorkspaceError) as exc:
        raise HTTPException(403, str(exc)[:200]) from exc
    return _dashboard(store, principal, workspace)


# --- agents ------------------------------------------------------------------


class EnrollRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(default="agent", max_length=48)


@router.post("/agents/enroll")
def enroll(request: Request, body: EnrollRequest) -> dict:
    """Issue a short-lived, single-use enrollment code for one host.

    The agent's long-lived token is never shown here: the agent redeems the
    code on the host itself, binding the token to that host's fingerprint.
    """
    store, principal = _session(request)
    try:
        code = store.create_enrollment(principal.user_id, body.label, _now())
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return {
        "enrollment_code": code,
        "expires_in_seconds": 900,
        "note": (
            "Run the agent on your own host with this code. It is single use and the token "
            "it returns is bound to that host."
        ),
    }


@router.get("/agents")
def list_agents(request: Request) -> dict:
    store, principal = _session(request)
    return {"agents": store.agents(principal.user_id, _now())}


class RevokeAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: str = Field(min_length=1, max_length=64)


@router.post("/agents/revoke")
def revoke_agent(request: Request, body: RevokeAgentRequest) -> dict:
    """Revoke one of the caller's own agents. Immediate, and not reversible."""
    store, principal = _session(request)
    if not store.revoke_agent(principal.user_id, body.agent_id):
        raise HTTPException(404, "no such live agent on this account")
    return {"agents": store.agents(principal.user_id, _now())}


class RedeemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enrollment_code: str = Field(min_length=8, max_length=200)
    device_id: str = Field(min_length=16, max_length=128)
    label: str | None = Field(default=None, max_length=48)


@router.post("/agent/enroll")
def redeem(request: Request, body: RedeemRequest) -> dict:
    """Exchange an enrollment code for one device-bound agent token."""
    _available(request)
    store = _store()
    try:
        issued = store.redeem_enrollment(body.enrollment_code, body.device_id, _now())
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except IdentityError as exc:
        raise HTTPException(401, str(exc)) from exc
    return issued


class HostReport(BaseModel):
    """What the host observed about itself. It carries no identifier of a handset or login."""

    model_config = ConfigDict(extra="forbid")
    profile: str = Field(default="default", pattern=r"^[a-z0-9][a-z0-9-]{0,31}$")
    terminal_fault: str | None = Field(default=None, max_length=80)
    read_at_utc: datetime | None = None
    tick_at_utc: datetime | None = None
    mobile_gate: bool = False
    mobile_pairing: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    command_gate: bool = False
    # The notification-only EA's own report, while fresh; and why the EA last refused a command.
    notifier: demo_bridge.DemoEa | None = None
    refusal: str | None = Field(default=None, pattern=r"^[0-9a-f]{64} [A-Z_]{1,40}$")


class HeartbeatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str = Field(min_length=1, max_length=64)
    scheduler: dict | None = None
    host: HostReport | None = None


@router.post("/agent/account-readonly")
async def agent_account_readonly(request: Request) -> dict:
    """Accept only this device-bound agent's non-trading MT5 account export."""
    _, principal = _agent(request)
    if config.synthetic():
        raise HTTPException(403, "real account export refused on synthetic deployment")
    raw = await request.body()
    if len(raw) > 8192:
        raise HTTPException(413, "oversized account export")
    try:
        import json

        from app.local_gold_evidence import _unique

        document = json.loads(raw, object_pairs_hook=_unique)
        expected = {
            "is_demo", "login_masked", "server", "currency", "balance", "equity",
            "free_margin", "leverage", "read_at_utc", "bid", "ask", "symbol_spec",
            "mt5_export_unverified",
        }
        if not isinstance(document, dict) or document.get("is_demo") is not True or (
            not isinstance(document.get("server"), str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{1,63}", document["server"]) is None
        ) or not isinstance(document.get("symbol_spec"), dict) or (
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,31}",
                         str(document["symbol_spec"].get("symbol", ""))) is None
        ) or (
            document["symbol_spec"].get("trade_allowed") is not False
        ) or set(document) not in (
            expected | {"positions"}, expected | {"positions_unavailable"}
        ) or (
            "positions" in document and document["positions"] != []
        ) or ("positions_unavailable" in document and not isinstance(
            document["positions_unavailable"], str
        )) or set(document["symbol_spec"]) != {
            "symbol", "volume_min", "volume_step", "volume_max", "contract_size",
            "digits", "trade_allowed",
        } or set(document["mt5_export_unverified"]) != {
            "broker_time_utc_rule", "quote_freshness", "tick_time_server",
            "host_observed_age_seconds", "used_margin", "margin_level_percent",
            "floating_profit", "positions_symbol_long_volume",
            "positions_symbol_short_volume", "commission_per_lot", "candles",
            "order_history", "trade_readiness", "execution_authorization",
        } or any(document["mt5_export_unverified"].get(key) != value for key, value in {
            "broker_time_utc_rule": "UNVERIFIED",
            "quote_freshness": "UNVERIFIED",
            "commission_per_lot": "NOT_EXPORTED",
            "candles": "NOT_EXPORTED",
            "order_history": "NOT_EXPORTED",
            "trade_readiness": "NOT_ASSESSED",
            "execution_authorization": "NONE",
        }.items()):
            raise ValueError("invalid read-only account export")
        spec = document["symbol_spec"]
        if (
            not re.fullmatch(r"\*+[0-9]{3}", document["login_masked"])
            or document["currency"] != "USD"
            or type(document["leverage"]) is not int
            or document["leverage"] <= 0
            or any(not Decimal(str(document[key])).is_finite()
                   for key in ("balance", "equity", "free_margin", "bid", "ask"))
            or any(Decimal(str(document[key])) <= 0 for key in ("bid", "ask"))
            or any(not Decimal(str(spec[key])).is_finite() or Decimal(str(spec[key])) <= 0
                   for key in ("volume_min", "volume_step", "volume_max", "contract_size"))
            or Decimal(str(document["bid"])) > Decimal(str(document["ask"]))
            or type(spec["digits"]) is not int
            or not 1 <= spec["digits"] <= 8
        ):
            raise ValueError("invalid account values")
        from datetime import datetime

        read_at = datetime.fromisoformat(document["read_at_utc"])
        age = (_now() - read_at).total_seconds()
        if read_at.tzinfo is None or not -1 <= age <= 120:
            raise ValueError("account export is not fresh")
    except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError) as exc:
        raise HTTPException(422, "invalid or stale read-only account export") from exc
    workspace = _workspace(principal)
    workspace.write_mt5_account_snapshot(document)
    return {"state": "READ_ONLY_OBSERVED", "read_at_utc": document["read_at_utc"]}


def _demo_agent(request: Request, *, sending: bool = False,
                authenticated: tuple[Store, Principal] | None = None,
                reconcile: bool = False):
    """A real, bound device may relay broker facts; only the operator can arm sends."""

    store, principal = authenticated if authenticated is not None else _agent(request)
    if config.synthetic() or (sending and not (
        demo_bridge.DEMO_SEND_AUTHORIZED or bool(demo_bridge.DEMO_SMOKE_SEND_REVIEW_ID)
    )):
        raise HTTPException(403, "Demo terminal bridge disabled")
    workspace = _workspace(principal)
    approval = workspace.demo_approval()
    if approval is None and reconcile:
        approval = _reconciliation_approval(store, workspace, principal)
    if approval is None or approval.device_id != principal.device_id:
        raise HTTPException(403, "Demo device is not approved")
    return store, principal, workspace, approval


def _reconciliation_approval(store: Store, workspace, principal: Principal):
    """4B-2 after End or cutoff: the same enrolled host may still report receipts and
    the broker book for commands an earlier session created, so claimed, uncertain
    and open outcomes are reconciled, never forgotten. It is rebuilt in memory from
    the owner's policy, already expired (no adapter can queue with it), and exists
    only while no session grant exists, execution is DISABLED (so nothing can be
    queued or closed) and a session-created command is still unresolved. It is never
    written."""
    from app.platform.demo_bridge import DemoApproval, session_commands_unresolved

    policy = workspace.demo_execution_policy()
    ledger = workspace.store()
    if (policy is None or policy.user_id != principal.user_id
            or policy.device_id != principal.device_id
            or workspace.demo_session_grant() is not None
            or ledger.settings().mode != "DISABLED"
            or not session_commands_unresolved(store.open, workspace)):
        return None
    return DemoApproval(
        user_id=policy.user_id, device_id=policy.device_id,
        account_binding=policy.account_binding, server=policy.server, symbol=policy.symbol,
        broker_utc_offset_seconds=policy.broker_utc_offset_seconds,
        review_id=f"reconcile-{policy.review_id}", valid_until_utc=_now() - timedelta(seconds=1),
        max_lot=policy.max_lot, max_deviation_points=policy.max_deviation_points,
        max_spread=policy.max_spread,
    )


@router.get("/agent/demo/commands")
def agent_demo_commands(request: Request) -> dict:
    from app.platform.demo_bridge import (
        DemoCommands, DemoSpec, Mt5DemoBroker, demo_order_rules, uat_planned_max_loss,
    )
    from app.local_gold_mt5_exec import intent_comment

    store, principal, workspace, approval = _demo_agent(request, sending=True)
    ledger = workspace.store()
    now = _now()
    settings = ledger.settings()
    if not approval.current(now) or ledger.killed():
        return {"commands": [], "state": "NOT_AUTHORIZED"}
    smoke = workspace.demo_smoke_approval()
    smoke_current = bool(
        smoke and smoke.current(now)
        and demo_bridge.DEMO_SMOKE_SEND_REVIEW_ID == smoke.review_id
        and smoke.user_id == principal.user_id and smoke.device_id == approval.device_id
        and smoke.account_binding == approval.account_binding
        and settings.mode == "DISABLED" and not settings.auto_execute
    )
    ordinary_current = demo_bridge.DEMO_SEND_AUTHORIZED and settings.mode == "MT5_DEMO"
    # 4B-2: ordinary sending additionally needs a current native session grant,
    # narrower than the owner's policy and bound to this user, host and account.
    session_grant = workspace.demo_session_grant()
    session_policy = workspace.demo_execution_policy()
    session_state = demo_bridge.session_grant_state(
        session_grant, session_policy, now, user_id=principal.user_id,
        device_id=approval.device_id, account_binding=approval.account_binding,
    )
    ordinary_current = ordinary_current and session_state in ("ACTIVE", "PAUSED")
    broker_first = None
    if ordinary_current and os.environ.get(pipeline.MARKET_DATA_ENV) == pipeline.BROKER:
        broker_first = pipeline.broker_first_execution_approval(workspace, store, now)
        ordinary_current = bool(
            broker_first
            and all(broker_first.current(now, mode="MT5_DEMO", timeframe=frame)
                    for frame in settings.auto_timeframes)
        )
    if not smoke_current and not ordinary_current:
        return {"commands": [], "state": "NOT_AUTHORIZED"}
    uat = workspace.demo_uat_approval()
    uat_policy = workspace.policy(uat.timeframe) if uat else None
    uat_current = bool(uat and uat.review_id == demo_bridge.DEMO_UAT_SEND_REVIEW_ID
                       and uat.current(now) and uat.device_id == approval.device_id
                       and uat.account_binding == approval.account_binding
                       and uat_policy and uat_policy.valid_from_utc <= now <= uat_policy.valid_until_utc
                       and uat.policy_fingerprint == policy_fingerprint(uat_policy))
    managed = any(order["status"] == "OPEN" and order["risk"] is not None
                  for order in ledger.orders(500))
    if (not settings.auto_execute and not settings.close_after_24h and not managed
        and not uat_current and not smoke_current):
        return {"commands": [], "state": "NOT_AUTHORIZED"}
    try:
        terminal = Mt5DemoBroker(
            workspace.demo_state_path(), DemoCommands(store.open, principal.user_id),
            approval, approval.device_id, now,
            smoke_approval=smoke if smoke_current else None,
        )
    except (BrokerUnavailable, ValueError, OSError):
        return {"commands": [], "state": "BROKER_UNAVAILABLE"}
    queue = DemoCommands(store.open, principal.user_id)
    commands = queue.pending(now)
    def permitted(row: dict) -> bool:
        request = row["request"]
        if request.get("close_only") != "1":
            try:
                spec = DemoSpec.model_validate(terminal._data["symbol_spec"])
                filling, _ = demo_order_rules(terminal._data["symbol_spec"])
                quote = terminal.quote()
                side = "BUY" if request["type"] == "ORDER_TYPE_BUY" else "SELL"
                entry = quote.ask if side == "BUY" else quote.bid
                if (request["type_filling"] != filling
                    or int(request["deviation"]) != approval.max_deviation_points
                    or int(request["execution_mode"]) != spec.execution_mode
                    or Decimal(request["tick_size"]) != spec.tick_size
                    or Decimal(request["max_spread"]) > approval.max_spread
                    or quote.ask - quote.bid > Decimal(request["max_spread"])
                    or not timedelta(0) <= now - quote.at_utc <= timedelta(seconds=5)
                    or abs(entry - Decimal(request["price"]))
                       > approval.max_deviation_points * spec.point
                    or (request.get("unprotected") != "1" and uat_planned_max_loss(
                         side, Decimal(request["volume"]), entry,
                         Decimal(request["sl"]), spec, approval.max_deviation_points)
                       > Decimal(request["max_cash_loss"]))):
                    return False
            except (BrokerUnavailable, KeyError, InvalidOperation, TypeError, ValueError):
                return False
        if request.get("smoke_only") == "1":
            if (not smoke_current or terminal._data.get("positions_total") != 0
                or terminal._data.get("pending_orders_total") != 0
                or row["intent_id"] != (
                    f"MT5_DEMO:SMOKE:{smoke.side}:{smoke.preview_issued_at_utc.isoformat()}"
                ) or request.get("uat_only") != "1"
                or request.get("uat_review_id") != smoke.review_id
                or request.get("type") != f"ORDER_TYPE_{smoke.side}"):
                return False
            quote = terminal.quote()
            entry = quote.ask if smoke.side == "BUY" else quote.bid
            try:
                spec = DemoSpec.model_validate(terminal._data["symbol_spec"])
                filling, _ = demo_order_rules(terminal._data["symbol_spec"])
                deviation = int(request["deviation"])
                return (timedelta(0) <= now - quote.at_utc <= timedelta(seconds=5)
                        and spec.commission_per_lot == Decimal("1.00")
                        and request["type_filling"] == filling
                        and deviation == smoke.max_deviation_points
                        and deviation == approval.max_deviation_points
                        and abs(entry - Decimal(request["price"])) <= deviation * spec.point
                        and abs(Decimal(request["price"]) - smoke.entry_quote)
                            <= deviation * spec.point
                        and Decimal(request["max_cash_loss"]) <= smoke.max_cash_loss
                        and Decimal(request["max_spread"]) <= smoke.max_spread
                        and Decimal(request["tick_size"]) == spec.tick_size
                        and int(request["execution_mode"]) == spec.execution_mode
                        and quote.ask - quote.bid <= smoke.max_spread
                        and Decimal(request["volume"]) == smoke.lot
                        and Decimal(request["sl"]) - smoke.sl
                            == Decimal(request["price"]) - smoke.entry_quote
                        and Decimal(request["tp"]) - smoke.tp
                            == Decimal(request["price"]) - smoke.entry_quote)
            except (BrokerUnavailable, KeyError, InvalidOperation, TypeError, ValueError):
                return False
        if not ordinary_current:
            return False
        if request.get("uat_only") != "1" and row.get("session_id") != session_grant.session_id:
            return False  # created under another (or no) session: never relabelled
        if request.get("close_only") == "1":
            kind, intent = demo_bridge.close_target(row["intent_id"])
            if (not kind or (kind == "close" and not settings.close_after_24h)
                or request.get("uat_only") == "1"):
                return False
            owned = next((item for item in ledger.orders(500)
                          if item["intent_id"] == intent and item["status"] == "OPEN"), None)
            position = next((item for item in terminal.positions()
                             if item.intent_id == intent), None)
            quote = terminal.quote()
            try:
                return bool(
                    owned and position and position.ticket == request["position"]
                    and (now - position.opened_utc >= timedelta(hours=24)
                         or (kind == "guard" and owned["risk"] is not None and position.sl <= 0))
                    and timedelta(0) <= now - quote.at_utc <= timedelta(seconds=5)
                    and request["comment"] == intent_comment(intent)
                    and request["type"] == (
                        "ORDER_TYPE_SELL" if position.direction == "BUY" else "ORDER_TYPE_BUY"
                    )
                    and Decimal(request["volume"]) == position.lot
                    and int(request["deviation"]) == approval.max_deviation_points
                    and Decimal(request["max_spread"]) <= approval.max_spread
                    and quote.ask - quote.bid <= Decimal(request["max_spread"])
                    and Decimal(request["tick_size"]) == DemoSpec.model_validate(
                        terminal._data["symbol_spec"]).tick_size
                    and int(request["execution_mode"]) == DemoSpec.model_validate(
                        terminal._data["symbol_spec"]).execution_mode
                    and abs(Decimal(request["price"]) - (
                        quote.bid if position.direction == "BUY" else quote.ask
                    )) <= approval.max_deviation_points * Decimal(
                        terminal._data["symbol_spec"]["point"])
                )
            except (KeyError, InvalidOperation, TypeError, ValueError):
                return False
        if request.get("uat_only") != "1":
            if session_state != "ACTIVE":  # a paused session publishes no new entry
                return False
            # The owner's cash envelope, re-checked here whatever the settings say.
            try:
                summary = day_summary(ledger, now)
                # Claimed entries, this one included: an unresolved intent has spent the
                # owner's daily allowance whatever its outcome turns out to be.
                claimed = ledger.exposure(terminal.spec(), now)["day_entries"]
                if demo_bridge.envelope_refusal(
                        session_policy, session_grant, request, ledger.orders(500),
                        claimed, Decimal(summary["realized"]),
                        terminal.spec(), DemoSpec.model_validate(
                            terminal._data["symbol_spec"]).point, terminal.positions()):
                    return False
            except (BrokerUnavailable, KeyError, InvalidOperation, TypeError, ValueError):
                return False
            owned = next((item for item in ledger.orders(500)
                          if item["intent_id"] == row["intent_id"]), None)
            if not settings.auto_execute or owned is None or owned["status"] not in (
                "RESERVED", "UNCERTAIN",
            ) or owned["origin"] != "AUTO":
                return False
            try:
                lot = Decimal(request["volume"])
                return bool(
                    lot > 0 and lot <= approval.max_lot and lot <= session_grant.max_lot
                    and owned["timeframe"] in session_grant.timeframes
                    and (broker_first is None or (
                        owned["timeframe"] in broker_first.timeframes
                        and lot <= broker_first.max_lot
                    ))
                    and (Decimal(request["sl"]) > 0 and Decimal(request["tp"]) > 0
                         if request.get("unprotected") != "1" else
                         session_grant.allow_unprotected and owned["risk"] is not None
                         and Decimal(request["max_cash_loss"]) == Decimal(owned["risk"]))
                )
            except (KeyError, InvalidOperation, TypeError, ValueError):
                return False
        if (not uat_current or terminal._data.get("positions_total") != 0
            or terminal._data.get("pending_orders_total") != 0 or row["intent_id"] != (
            f"MT5_DEMO:{uat.timeframe}:{uat.side}:{uat.bar_open_utc.isoformat()}"
        ) or request.get("uat_review_id") != uat.review_id):
            return False
        try:
            return all(Decimal(str(request.get(key))) == value for key, value in (
                ("volume", uat.lot), ("price", uat.entry_quote),
                ("sl", uat.sl), ("tp", uat.tp),
            ))
        except (InvalidOperation, TypeError, ValueError):
            return False

    # Each row carries the session it was created under; the host and the EA
    # check it against their own copy of the grant.
    commands = [row for row in commands if permitted(row)]
    queue.delivered([row["command_id"] for row in commands], now)
    return {"commands": commands,
            "state": "READY"}


@router.post("/agent/demo/receipt")
async def agent_demo_receipt(request: Request) -> dict:
    from app.platform.demo_bridge import DemoCommands

    store, principal, workspace, _ = _demo_agent(request, reconcile=True)
    reconciling = workspace.demo_approval() is None
    raw = await request.body()
    if len(raw) > 2048:
        raise HTTPException(413, "oversized terminal receipt")
    try:
        import json

        from app.local_gold_evidence import _unique

        receipt = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(receipt, dict):
            raise ValueError("invalid receipt")
        commands = DemoCommands(store.open, principal.user_id)
        if reconciling and not (commands.row(receipt["command_id"]) or {}).get("session_id"):
            raise HTTPException(403, "Demo device is not approved")
        commands.receipt(receipt["command_id"], receipt)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise HTTPException(422, "invalid terminal receipt") from exc
    return {"state": "RECORDED_UNRECONCILED", "command_id": receipt["command_id"]}


@router.post("/agent/demo/state")
async def agent_demo_state(request: Request) -> dict:
    from app.platform.demo_bridge import DemoState

    store, principal = _agent(request)
    workspace = _workspace(principal)
    ledger = workspace.store()
    read_only = (ledger.settings().mode == "DISABLED"
                 and workspace.read_only_full_book_path().exists())
    if read_only:
        approval = workspace.read_only_full_book_approval()
        if (config.synthetic() or approval is None or approval.device_id != principal.device_id
            or not approval.current(_now()) or not ledger.killed()
            or ledger.settings().mode != "DISABLED"):
            raise HTTPException(403, "read-only full-book authorization required")
    else:
        store, _, workspace, approval = _demo_agent(request, authenticated=(store, principal),
                                                    reconcile=True)
        reconciling = workspace.demo_approval() is None
        if not reconciling and not approval.current(_now()):
            raise HTTPException(403, "Demo terminal observation approval expired")
    raw = await request.body()
    if len(raw) > 65536:
        raise HTTPException(413, "oversized terminal book")
    try:
        state = DemoState.model_validate_json(raw)
        valid = (approval.permits(state, principal.device_id, _now()) if read_only else
                 state.account_binding == approval.account_binding
                 and state.broker_utc_offset_seconds == approval.broker_utc_offset_seconds
                 and timedelta(0) <= _now() - state.read_at_utc <= timedelta(seconds=30)
                 and timedelta(0) <= _now() - state.tick_at_utc <= timedelta(seconds=30))
        if not valid:
            raise ValueError("stale or wrong Demo terminal book")
    except (ValidationError, ValueError, TypeError) as exc:
        raise HTTPException(422, "invalid terminal book") from exc
    workspace.write_demo_state(state.model_dump(mode="json"))
    if read_only:
        return {"state": "READ_ONLY_OBSERVED", "notes": []}
    if not state.symbol_spec.trade_allowed:
        return {"state": "READ_ONLY_OBSERVED", "notes": []}
    from app.local_gold_exec import close_expired_positions, reconcile, settle_closures
    from app.platform.demo_bridge import DemoCommands, Mt5DemoBroker

    # A broker book is evidence, not an instruction; reconciliation never sends.
    try:
        grant = workspace.demo_session_grant()
        broker = Mt5DemoBroker(
            workspace.demo_state_path(), DemoCommands(store.open, workspace.user_id),
            approval, approval.device_id, _now(),
            session_id=grant.session_id if grant else None,
        )
    except (BrokerUnavailable, ExecutionNotAuthorized, ValueError, OSError) as exc:
        raise HTTPException(422, "unusable terminal book; execution remains blocked") from exc
    ledger = workspace.store()
    notes = settle_closures(store=ledger, broker=broker)
    notes += reconcile(store=ledger, broker=broker)
    if not ledger.killed() and ledger.settings().mode == "MT5_DEMO":
        notes += close_expired_positions(
            store=ledger, broker=broker, now=_now(), settings=ledger.settings(),
        )
    sweep(store, workspace, _now())
    return {"state": "RECONCILED_AFTER_REVOCATION" if reconciling else "RECONCILED",
            "notes": notes[:20]}


@router.get("/agent/mobile/status")
def agent_mobile_status(request: Request) -> dict:
    """Whether this host serves the present pairing. It leases nothing."""
    store, principal = _agent(request)
    settings = store.settings(principal.user_id)
    grant, refusal = _mobile_grant(_workspace(principal), _now())
    ready = alerting.mobile_readiness(settings, store.agents(principal.user_id, _now()), refusal)
    if (not ready["host_ready"] or grant.device_id != principal.device_id
        or settings.get("mobile:agent_id") != principal.agent_id):
        return {"state": "DISABLED"}
    return {"state": "READY", "id_hash": settings["mobile:id_hash"],
            "pairing_id": settings["mobile:pairing_id"]}


class MobileLeaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pairing_id: str = Field(pattern=r"^[0-9a-f]{32}$")


@router.post("/agent/mobile/lease")
def agent_mobile_lease(request: Request, body: MobileLeaseRequest) -> dict:
    """At most one current message. Before a confirmed test, only a test may leave."""
    store, principal = _agent(request)
    grant, _ = _mobile_grant(_workspace(principal), _now())
    if grant is None or grant.device_id != principal.device_id:
        return {"alerts": []}
    return {"alerts": alerting.MobileOutbox(store.open).lease(
        principal.user_id, principal.agent_id, body.pairing_id, _now(), grant)}


class MobileValidateRequest(MobileLeaseRequest):
    alert_id: int = Field(gt=0)
    attempt: int = Field(ge=1, le=alerting.MOBILE_MAX_ATTEMPTS)


@router.post("/agent/mobile/validate")
def agent_mobile_validate(request: Request, body: MobileValidateRequest) -> dict:
    """May this exact message still be offered to the terminal? It leases nothing."""
    store, principal = _agent(request)
    grant, _ = _mobile_grant(_workspace(principal), _now())
    if grant is None or grant.device_id != principal.device_id:
        return {"valid": False}
    return {"valid": alerting.MobileOutbox(store.open).valid(
        principal.user_id, principal.agent_id, body.pairing_id, body.alert_id, body.attempt,
        _now())}


class MobileReceiptRequest(MobileValidateRequest):
    accepted: bool
    code: int = Field(default=0, ge=0, le=99999)


@router.post("/agent/mobile/receipt")
def agent_mobile_receipt(request: Request, body: MobileReceiptRequest) -> dict:
    """Record the terminal's answer. One this account cannot own is refused by name,
    so the host can set it aside instead of repeating it."""
    store, principal = _agent(request)
    try:
        state = alerting.MobileOutbox(store.open).receipt(
            principal.user_id, principal.agent_id, body.alert_id, body.accepted, _now(),
            pairing_id=body.pairing_id, attempt=body.attempt, code=body.code,
        )
    except ValueError:
        state = "REFUSED"
    return {"state": state, "handset_confirmed": False}


@router.post("/agent/heartbeat")
def heartbeat(request: Request, body: HeartbeatRequest) -> dict:
    """The agent says it is alive, and what its scheduler state is.

    A heartbeat is a report, never an authorization: it cannot start
    monitoring, change a setting or make a decision. The dashboard reports an
    agent as `NOT_REPORTING` once its heartbeat has expired, whatever the last
    status said.
    """
    store, principal = _agent(request)
    assert principal.agent_id is not None
    store.heartbeat(principal.agent_id, body.status, _now())
    workspace = _workspace(principal)
    if body.host is not None:
        store.set_setting(principal.user_id, "host:report", json.dumps(
            {**body.host.model_dump(mode="json"), "agent_id": principal.agent_id, "at": _now().isoformat()}))
    if body.scheduler is not None:
        try:
            workspace.write_scheduler_state(body.scheduler)
        except (OSError, ValueError, TypeError) as exc:
            raise HTTPException(422, "unreadable scheduler state") from exc
    ledger = workspace.store()
    if (not ledger.killed() and ledger.settings().mode == "SIMULATED"
        and ledger.settings().close_after_24h):
        from app.local_gold_exec import close_expired_positions, reconcile, settle_closures

        try:
            broker = pipeline.broker_for(workspace, ledger, workspace.ledger_journal(), store)
            if broker is not None:
                settle_closures(store=ledger, broker=broker)
                reconcile(store=ledger, broker=broker)
                close_expired_positions(
                    store=ledger, broker=broker, now=_now(), settings=ledger.settings(),
                )
        except BrokerUnavailable:
            pass  # Unknown exposure stays unresolved in the ledger.
    sweep(store, workspace, _now())
    settings = store.settings(principal.user_id)
    return {
        "state": "ACKNOWLEDGED",
        # The deployment saying, server-side, what it is. An agent whose
        # capture source is synthetic refuses to run against anything else,
        # and an agent with a real capture source refuses to run against this.
        "deployment": SYNTHETIC_DEPLOYMENT if config.synthetic() else REAL_DEPLOYMENT,
        "market_data": os.environ.get(pipeline.MARKET_DATA_ENV, ""),
        "monitoring": {
            timeframe: monitoring_enabled(settings, timeframe) for timeframe in TIMEFRAMES
        },
        # The approval *window* only -- the identifier and the two timestamps.
        # It is what the agent's loop needs to refuse to run outside an
        # approval, and it carries none of the policy's bounds, proofs or
        # rights: the comparison that uses those stays server-side. An absent
        # approval is reported as absent, so the agent blocks rather than
        # keeping a window it was once told about.
        "approvals": {
            timeframe: _approval_window(workspace, timeframe) if monitoring_enabled(settings, timeframe) else None
            for timeframe in TIMEFRAMES
        },
        "heartbeat_ttl_seconds": int(AGENT_HEARTBEAT_TTL.total_seconds()),
    }


def _approval_window(workspace: Workspace, timeframe: str) -> dict | None:
    policy = workspace.policy(timeframe)
    if policy is None:
        if _candle_uat() and _now() < _uat_until():
            return {
                # This permits a local capture only; it is not an evidence policy.
                "approval_id": "LOCAL_READ_ONLY_UAT",
                "timeframe": timeframe,
                "valid_from_utc": (_uat_until() - timedelta(hours=2)).isoformat(),
                "valid_until_utc": _uat_until().isoformat(),
            }
        return None
    return {
        "approval_id": policy.approval_id,
        "timeframe": policy.timeframe,
        "valid_from_utc": policy.valid_from_utc.isoformat(),
        "valid_until_utc": policy.valid_until_utc.isoformat(),
        "utc_dst_proof_id": policy.utc_dst_proof_id,
        "source_rights_id": policy.source_rights_id,
        "host_clock_proof_id": policy.host_clock_proof_id,
        "max_host_clock_drift_seconds": str(policy.max_host_clock_drift_seconds),
    }


@router.post("/agent/challenge")
def agent_challenge(request: Request, timeframe: Timeframe = "M15") -> dict:
    """A single-use nonce for this account's next capture of one timeframe."""
    store, principal = _agent(request)
    workspace = _workspace(principal)
    settings = store.settings(principal.user_id)
    if not monitoring_enabled(settings, timeframe):
        raise HTTPException(409, f"automatic {timeframe} monitoring is switched off")
    if _candle_uat() and _now() >= _uat_until():
        raise HTTPException(409, "local read-only UAT window expired")
    now = _now()
    try:
        journal = workspace.journal(timeframe)
    except WorkspaceError as exc:
        raise HTTPException(503, "workspace unavailable") from exc
    return {"challenge": journal.issue_challenge(now), "issued_at_utc": now.isoformat()}


@router.post("/agent/observation")
async def agent_observation(request: Request, timeframe: Timeframe = "M15") -> dict:
    """Submit one capture and get back what the backend decided about it.

    This is the whole automatic pass: the capture is accepted through the
    accepted evidence contract, the canonical comparison runs, the cycle is
    recorded once for that completed candle, and the automatic execution pass
    re-decides every risk gate. The agent carries no verdict and is told one.
    """
    store, principal = _agent(request)
    workspace = _workspace(principal)
    raw = await request.body()
    if len(raw) > MAX_OBSERVATION_BYTES:
        raise HTTPException(413, "oversized broker evidence")
    if _candle_uat():
        if _now() >= _uat_until():
            raise HTTPException(409, "local read-only UAT window expired")
        if not monitoring_enabled(store.settings(principal.user_id), timeframe):
            raise HTTPException(409, "monitoring is switched off")
        try:
            return pipeline.capture_only(
                workspace=workspace, timeframe=timeframe, raw_evidence=raw,
            )
        except WorkspaceError as exc:
            raise HTTPException(503, "workspace unavailable") from exc
    try:
        source = pipeline.market_data()
    except pipeline.MarketDataUnavailable as exc:
        raise HTTPException(503, str(exc)[:200]) from exc
    history = None
    if source.provenance == "MT5_BROKER":
        try:
            import json
            from app.local_gold_evidence import _unique

            document = json.loads(raw, object_pairs_hook=_unique)
            if isinstance(document, dict) and "history" in document:
                history = document["history"]
                evidence = document["evidence"]
                if (not isinstance(history, str) or len(history.encode()) > 32768
                    or not isinstance(evidence, dict)):
                    raise ValueError("invalid history envelope")
                raw = json.dumps(evidence).encode()
        except (ValueError, KeyError, TypeError, UnicodeError) as exc:
            raise HTTPException(422, "invalid broker observation") from exc
    if len(raw) > MAX_EVIDENCE_BYTES:
        raise HTTPException(413, "oversized broker evidence")
    try:
        return pipeline.observe(
            platform=store,
            workspace=workspace,
            timeframe=timeframe,
            raw_evidence=raw,
            source=source,
            history=history,
            attestation_id=principal.agent_id,
            now=_now(),
        )
    except WorkspaceError as exc:
        raise HTTPException(503, "workspace unavailable") from exc


class AgentFailureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Literal["INVALID_SNAPSHOT", "SOURCE_UNAVAILABLE"]
    timeframe: Timeframe = "M15"


@router.post("/agent/failure")
def agent_failure(request: Request, body: AgentFailureRequest) -> dict:
    """The agent reports that its source could not be read. Fails closed."""
    store, principal = _agent(request)
    workspace = _workspace(principal)
    try:
        workspace.journal(body.timeframe).invalidate_source()
    except WorkspaceError as exc:
        raise HTTPException(503, "workspace unavailable") from exc
    now = _now()
    pipeline.record(
        alerting.Outbox(store.open),
        user_id=principal.user_id,
        settings=store.settings(principal.user_id),
        kind="MONITORING_DEGRADED",
        dedupe_key=f"source:{body.timeframe}:{body.reason}:{now.date().isoformat()}",
        subject=f"{body.timeframe} source unavailable",
        detail=(
            f"The agent reported {body.reason}. No candle can be verified until it reads "
            "its source again."
        ),
        now=now, timeframe=body.timeframe,
    )
    return {"state": "RECORDED", "reason": body.reason, "timeframe": body.timeframe}


# --- reading the account -----------------------------------------------------


@router.get("/me")
def me(request: Request) -> dict:
    store, principal = _session(request)
    return {
        "email": principal.email,
        "agents": store.agents(principal.user_id, _now()),
        "synthetic_deployment": config.synthetic(),
    }


@router.get("")
def dashboard(request: Request) -> dict:
    store, principal = _session(request)
    return _dashboard(store, principal, _workspace(principal))


def _dashboard(store: Store, principal: Principal, workspace: Workspace) -> dict:
    """Everything the website needs, for this account only.

    Read-only: it decides nothing, acquires nothing and reserves nothing. Every
    unavailable feature carries the reason it is unavailable, so the page never
    has to guess or stay silent.
    """
    now = _now()
    settings = store.settings(principal.user_id)
    ledger = workspace.store()
    exec_settings = ledger.settings()
    connection = ledger.connection()
    agents = store.agents(principal.user_id, now)
    monitoring: dict[str, dict] = {}
    for timeframe in TIMEFRAMES:
        policy = workspace.policy(timeframe)
        enabled = monitoring_enabled(settings, timeframe)
        try:
            journal = workspace.journal(timeframe)
        except WorkspaceError:
            monitoring[timeframe] = {
                "enabled": enabled, "state": "UNAVAILABLE",
                "detail": "This account's journal could not be opened.",
            }
            continue
        view = journal.last_view() or {}
        history = journal.cycle_history()
        capture = (journal.latest() if _candle_uat()
                   else None)
        approved = policy is not None and policy.valid_from_utc <= now <= policy.valid_until_utc
        if not approved:
            state, detail = "BLOCKED", (
                "Authorization required for this timeframe; no broker observation is active. "
                "UTC/DST, source rights, freshness and price policy are unapproved."
            )
        elif not enabled:
            state, detail = "STOPPED", "Automatic monitoring is switched off."
        elif not any(agent["state"] == "LIVE" for agent in agents):
            state, detail = "DEGRADED", (
                "No agent is reporting for this account, so nothing is observing."
            )
        elif history and datetime.fromisoformat(history[0]["recorded_utc"]) < policy.valid_from_utc:
            state, detail = "RUNNING", (
                f"Waiting for this session's first {timeframe} cycle. "
                f"The previous result was recorded {history[0]['recorded_utc']}."
            )
        elif history and history[0]["verification"] not in ("VERIFIED", "BROKER_VERIFIED"):
            state, detail = "DEGRADED", (
                f"The last {timeframe} cycle was {history[0]['verification']}: "
                f"{history[0]['reason']}"
            )
        elif not history:
            state, detail = "RUNNING", "No candle has been cycled yet."
        else:
            state, detail = "RUNNING", "The last cycle verified."
        monitoring[timeframe] = {
            "enabled": enabled,
            "state": state,
            "detail": detail,
            "approval": {
                "approval_id": policy.approval_id if policy else None,
                "valid_from_utc": policy.valid_from_utc.isoformat() if policy else None,
                "valid_until_utc": policy.valid_until_utc.isoformat() if policy else None,
                "active": approved,
            },
            "decision": {
                "verification": view.get("verification"),
                "reason": view.get("reason"),
                "direction": (view.get("decision") or {}).get("direction"),
                "entry": (view.get("decision") or {}).get("entry"),
                "bar_open_utc": (view.get("decision") or {}).get("latest_observation"),
                "quote_eligibility": view.get("quote_eligibility"),
                "checked_at_utc": view.get("checked_at_utc"),
            },
            "capture": ({
                "closed_open_server": capture.closed_open_server.isoformat(),
                "tick_time_server": capture.tick_time_server.isoformat(),
                "chart_price_basis": capture.chart_price_basis,
                "spread": str(capture.ask - capture.bid),
                "host_observed_after_utc": capture.host_observed_after_utc.isoformat()
                if capture.host_observed_after_utc else None,
                "verification": "UNVERIFIED",
            } if capture is not None else None),
            "cycles": history,
            "counts": {
                "recorded": sum(
                    1 for row in history
                    if row["verification"] not in ("CLAIMED", "MISSED")
                ),
                "missed": sum(1 for row in history if row["verification"] == "MISSED"),
                "verified": sum(1 for row in history if row["verification"] in ("VERIFIED", "BROKER_VERIFIED")),
            },
        }
    try:
        broker = pipeline.broker_for(workspace, ledger, workspace.ledger_journal(), store)
        broker_detail = None
    except Exception as exc:  # noqa: BLE001 - reported, never fatal to a read
        broker, broker_detail = None, str(exc)[:300]
    account = None
    positions: list[dict] = []
    if broker is not None:
        try:
            account = broker.account().as_dict()
            # A broker position is a frozen dataclass of Decimals and a
            # datetime; it is rendered the same way the owner route renders it,
            # as strings, so the page never has to parse a Python repr.
            positions = [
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
                for item in broker.positions()
            ]
        except Exception as exc:  # noqa: BLE001 - reported as unavailable
            broker_detail = str(exc)[:300]
    connected_account = None
    connected_positions: list[dict] = []
    if connection.get("kind") == "MT5_LOCAL":
        try:
            from app.platform.demo_bridge import DemoCommands, Mt5DemoBroker, ReadOnlyFullBookBroker

            approval = workspace.demo_approval()
            read_only = (workspace.read_only_full_book_approval()
                         if ledger.settings().mode == "DISABLED" else None)
            if (ledger.settings().mode == "DISABLED"
                and workspace.read_only_full_book_path().exists() and read_only is None):
                raise BrokerUnavailable("read-only full-book authorization unavailable")
            if read_only:
                if not ledger.killed() or not store.agent_bound(principal.user_id, read_only.device_id, now):
                    raise BrokerUnavailable("read-only full-book host unavailable")
                observed = ReadOnlyFullBookBroker(
                    workspace.demo_state_path(), read_only, read_only.device_id, now,
                )
            elif approval and store.agent_bound(principal.user_id, approval.device_id, now) and workspace.demo_state_path().exists():
                observed = Mt5DemoBroker(
                    workspace.demo_state_path(), DemoCommands(store.open, principal.user_id),
                    approval, approval.device_id, now,
                )
            else:
                observed = Mt5LocalReadOnlyBroker(workspace.mt5_account_path())
            connected_account = observed.account().as_dict()
            connected_positions = [
                {"ticket": item.ticket, "direction": item.direction,
                 "lot": str(item.lot), "entry": str(item.entry)}
                for item in observed.positions()
            ]
        except (BrokerUnavailable, ExecutionNotAuthorized, OSError, ValueError):
            pass
    outbox = alerting.Outbox(store.open)

    approval = workspace.demo_approval()
    demo_ready = (
        not config.synthetic() and demo_bridge.DEMO_SEND_AUTHORIZED
        and approval is not None and approval.current(now)
        and store.agent_bound(principal.user_id, approval.device_id, now)
        and connection.get("kind") == "MT5_LOCAL"
    )
    if demo_ready and os.environ.get(pipeline.MARKET_DATA_ENV) == pipeline.BROKER:
        demo_ready = pipeline.broker_first_execution_approval(workspace, store, now) is not None
    if demo_ready:
        try:
            demo_bridge.Mt5DemoBroker(
                workspace.demo_state_path(),
                demo_bridge.DemoCommands(store.open, principal.user_id),
                approval, approval.device_id, now,
            )
        except (BrokerUnavailable, ValueError, OSError):
            demo_ready = False
    session_grant = workspace.demo_session_grant()
    session_policy = workspace.demo_execution_policy()
    session_state = demo_bridge.session_grant_state(
        session_grant, session_policy, now, user_id=principal.user_id,
        device_id=approval.device_id if approval else None,
        account_binding=approval.account_binding if approval else None,
    )
    demo_ready = demo_ready and session_state in ("ACTIVE", "PAUSED")
    accounts = [_account_view(principal, item, now)
                for item in store.broker_accounts(principal.owner)]
    shown = next(item for item in accounts if item["active"])
    return {
        "email": principal.email,
        "account_id": principal.user_id,
        "journey": _journey(store, principal, workspace, shown, monitoring, agents, now),
        # Demo execution exists only where an owner policy does; elsewhere it is observation.
        "observation_only": session_policy is None,
        "broker_accounts": accounts,
        "operation": operation.view(workspace, settings, agents, now),
        "switch_blockers": _switch_blockers(
            store, workspace, shown, now),
        "synthetic_deployment": config.synthetic(),
        "market_data": _market_data_state(),
        "windows_session": (windows_session.status(principal.user_id)
                            if os.name == "nt" and os.environ.get("VSIGNAL_WINDOWS_SESSIONS") == "true"
                            else None),
        "monitoring": monitoring,
        "agents": agents,
        "execution": {
            "settings": exec_settings.as_dict(),
            "limits": _limits(
                workspace, store, ledger, broker, exec_settings, now,
                demo_bridge.OwnerEnvelope(
                    session_policy, session_grant, session_state,
                    Decimal(1).scaleb(-broker.spec().digits))
                if session_policy is not None and broker is not None
                and exec_settings.mode == "MT5_DEMO" else None),
            "owner_policy": {
                "review_id": session_policy.review_id,
                "max_cash_loss_per_order": str(session_policy.max_cash_loss_per_order),
                "max_daily_loss": str(session_policy.max_daily_loss),
                "max_trades_per_day": session_policy.max_trades_per_day,
                "max_exposure_lots": str(session_policy.max_exposure_lots),
                "max_lot": str(session_policy.max_lot),
                "max_concurrent": session_policy.max_concurrent,
                "max_spread": str(session_policy.max_spread),
                "max_session_minutes": session_policy.max_session_minutes,
                "allow_unprotected": session_policy.allow_unprotected,
                "server": session_policy.server,
                "symbol": session_policy.symbol,
                "valid_until_utc": session_policy.valid_until_utc.isoformat(),
                "current": session_policy.current(now),
            } if session_policy is not None else None,
            "connection": connection,
            "kill_switch": ledger.killed(),
            "account": account,
            "unrealized_pl": str(Decimal(account["equity"]) - Decimal(account["balance"]))
            if account else None,
            "connected_account": connected_account,
            "connected_unrealized_pl": str(
                Decimal(connected_account["equity"]) - Decimal(connected_account["balance"])
            ) if connected_account else None,
            "connected_positions": connected_positions,
            "positions": positions,
            "unavailable_detail": broker_detail,
            "orders": ledger.orders(50),
            "day": day_summary(ledger, now),
            "session_notice": (
                BROKER_HOURS_NOTICE if exec_settings.session_mode == "BROKER_HOURS" else None
            ),
            "latest": _latest(ledger, settings, agents, now, principal.user_id),
            "ea": _terminal_ea(workspace, now),
            "status": execution_status(
                exec_settings, ledger.killed(), settings.get(EXEC_PAUSED_KEY) == "ON",
                account is not None, broker_detail, demo_ready,
            ),
            "session": demo_session_view(
                session_state, session_grant, session_policy, exec_settings,
                ledger.killed(), demo_ready, bool(demo_bridge.DEMO_SEND_AUTHORIZED),
            ),
            "authorization": {
                "review_id": approval.review_id,
                "valid_until_utc": approval.valid_until_utc.isoformat(),
                "current": approval.current(now),
                "max_lot": str(approval.max_lot),
                "server": approval.server,
                "symbol": approval.symbol,
            } if approval is not None else None,
            "live_send": {
                "state": "READY" if demo_ready else "DISABLED",
                "detail": (
                    "Demo execution has current operator and device approval. Each entry "
                    "still requires the risk gates and terminal validation."
                    if demo_ready else
                    "Demo order sending remains disabled until operator approval, a bound "
                    "host and a verified terminal book are present."
                ),
            },
        },
        "performance": _performance(workspace),
        "alerts": {
            "recent": outbox.list(principal.user_id, alerting.MAX_LIST),
            "summary": outbox.summary(principal.user_id),
            "opted_in": sorted(
                kind for kind in alerting.OPTABLE if alerting.opted_in(settings, kind)
            ),
            "timeframes": {frame: alerting.timeframe_on(settings, frame) for frame in TIMEFRAMES},
            "readiness": alerting.mobile_readiness(
                settings, agents, _mobile_grant(workspace, now)[1],
                _terminal_ea(workspace, now), now),
            "proposed": ([] if alerting.BROKER_SIGNAL_ALERT_APPROVED
                         else ["BROKER_SIGNAL_OBSERVED"]),
            "last_test": alerting.MobileOutbox(store.open).last_test(principal.user_id),
            "authorization": _mobile_authorization(workspace, now),
            "windows": (windows_mobile.status(principal.user_id)
                        if os.name == "nt" and os.environ.get("VSIGNAL_WINDOWS_SESSIONS") == "true"
                        else None),
            "mobile": {
                "enabled": settings.get("mobile:opted_in") == "ON",
                "id_suffix": settings.get("mobile:id_suffix") or None,
                "state": "PREPARED_DISABLED" if settings.get("mobile:opted_in") == "ON" else "OFF",
            },
            "delivery": {
                "channel": alerting.OUTBOX,
                "state": "MOBILE_BOUNDED" if alerting.MOBILE_SEND_AUTHORIZED and
                         _mobile_grant(workspace, now)[0] else "RECORD_ONLY",
                "detail": (
                    "Mobile delivery requires this account's current grant, confirmed test, "
                    "paired host and notifier; every message is checked before sending."
                    if alerting.MOBILE_SEND_AUTHORIZED and _mobile_grant(workspace, now)[0] else
                    "Alerts are recorded in this account's outbox. No push, email or webhook "
                    "delivery is enabled on this deployment."
                ),
            },
        },
    }


def _latest(ledger, settings: dict[str, str], agents: list[dict], now: datetime,
            user_id: str) -> dict:
    """The last automatic attempt and what the EA said about it. Reads only."""
    host = next((a for a in agents if a["state"] == "LIVE"), None)
    report = alerting.host_report(settings, host["agent_id"], now) if host else {}
    attempt = next(iter(ledger.auto_attempts(1)), None)
    order = next((row for row in ledger.orders(50) if row["account_mode"] == "MT5_DEMO"), None)
    if (attempt and order and attempt["outcome"] == "UNCERTAIN"
            and attempt["intent_id"] == order["intent_id"]
            and order["status"] in ("NOT_PLACED", "OPEN", "CLOSED")):
        attempt["outcome"] = order["status"]
    refusal = report.get("refusal") or ""
    if (order and order["status"] in ("OPEN", "CLOSED") and refusal.partition(" ")[0]
            == hashlib.sha256(f"{user_id}:{order['intent_id']}".encode()).hexdigest()):
        refusal = ""
    return {"attempt": attempt, "order": order,
            "refusal": refusal.partition(" ")[2] or None}


def _limits(
    workspace, store, ledger, broker, settings: ExecSettings, now, envelope=None,
) -> dict:
    """The standing limits view. A read that fails is reported, never guessed."""
    try:
        return limits_view(
            store=ledger, broker=broker, settings=settings, now=now,
            candles={frame: journal.closed_candles(15)
                     for frame, journal in workspace.journals().items() if journal is not None},
            broker_first_approval=pipeline.broker_first_execution_approval(workspace, store, now)
            if settings.mode == "MT5_DEMO" else None,
            envelope=envelope,
        )
    except Exception as exc:  # noqa: BLE001 - reported as unavailable
        return {"available": False, "detail": type(exc).__name__, "timeframes": {}}


def _market_data_state() -> dict:
    try:
        source = pipeline.market_data()
    except pipeline.MarketDataUnavailable as exc:
        return {"state": "UNAVAILABLE", "detail": str(exc)[:200], "provenance": None}
    return {"state": "AVAILABLE", "detail": None, "provenance": source.provenance}


@router.get("/performance")
def account_performance(request: Request) -> dict:
    _, principal = _session(request)
    return _performance(_workspace(principal))


@router.get("/shadow")
def account_shadow(request: Request) -> dict:
    _, principal = _session(request)
    if request.headers.get(ACCOUNT_HEADER) != principal.user_id:
        raise HTTPException(409, "another broker account is selected; reload this page")
    # The collector is one owner's local Monex research, never a shared account feed.
    if (config.synthetic() or os.environ.get(LOOPBACK_ENV, "true") != "true"
            or request.client is None
            or request.client.host not in ("127.0.0.1", "::1")
            or not os.environ.get("VSIGNAL_SHADOW_ACCOUNT_ID")
            or principal.user_id != os.environ["VSIGNAL_SHADOW_ACCOUNT_ID"]):
        raise HTTPException(404, "shadow unavailable")
    from research.shadow.summary import view
    return view()


def _by_profile(orders: list[dict]) -> list[dict]:
    """Closed trades by the profile that was in force, timeframe and account mode."""
    groups: dict[tuple, list[Decimal]] = {}
    for row in orders:
        if (row["status"] == "CLOSED" and row["net"]
            and row["origin"] != "DEMO_TRANSPORT_SMOKE"):
            key = (row["profile"], row["timeframe"], row["account_mode"])
            groups.setdefault(key, []).append(Decimal(row["net"]))
    return [{"profile": key[0], "timeframe": key[1], "account_mode": key[2],
             "closed_trades": len(nets), "wins": sum(net > 0 for net in nets),
             "net": str(sum(nets, Decimal(0)).quantize(Decimal("0.01")))}
            for key, nets in sorted(groups.items())]


def _figures(rows: list[dict], timeframe: str) -> dict:
    closed = [row for row in rows if row["status"] == "CLOSED" and row["net"]]
    wins = sum(1 for row in closed if Decimal(row["net"]) > 0)
    net = sum((Decimal(row["net"]) for row in closed), Decimal("0"))
    return {
        "intents": len(rows),
        "blocked": sum(1 for row in rows if row["status"] == "BLOCKED"),
        "closed_trades": len(closed),
        "wins": wins,
        "losses": len(closed) - wins,
        "targets": sum(1 for row in closed if row["exit_reason"] == "TP"),
        "stops": sum(
            1 for row in closed
            if row["exit_reason"] in ("SL", "AMBIGUOUS_SL_ASSUMED", "STOP_OUT")
        ),
        "net": str(net.quantize(Decimal("0.01"))),
        "win_rate": (
            str((Decimal(wins) / Decimal(len(closed)) * 100).quantize(Decimal("0.1")))
            if closed else None
        ),
        "limitations": (
            f"{len(closed)} closed trade(s) on {timeframe}. Too small a sample to "
            "describe as performance." if len(closed) < 30 else
            f"{len(closed)} closed {timeframe} trades."
        ),
    }


def _performance(workspace: Workspace) -> dict:
    """Forward, per-timeframe results from this account's own recorded outcomes.

    Derived from closed orders and recorded cycles, never from a backtest and
    never from an estimate. Where there is nothing recorded, the answer is that
    there is nothing recorded.
    """
    ledger = workspace.store()
    orders = ledger.orders(500)
    now = _now()
    analytics = {}
    for mode in ("MT5_DEMO", "SIMULATED"):
        for frame in ("ALL", *TIMEFRAMES):
            for period, days in (("ALL", None), ("30D", 30), ("90D", 90)):
                since = now - timedelta(days=days) if days is not None else None
                closed = [row for row in orders if row["status"] == "CLOSED"
                          and row["net"] is not None and row["origin"] != "DEMO_TRANSPORT_SMOKE"
                          and row["account_mode"] == mode
                          and (frame == "ALL" or row["timeframe"] == frame)
                          and (since is None or row["closed"] and
                               datetime.fromisoformat(row["closed"]) >= since)]
                closed.sort(key=lambda row: (row["closed"] or row["created"], row["intent_id"]))
                net = Decimal(0)
                peak = Decimal(0)
                drawdown = Decimal(0)
                gains = Decimal(0)
                losses = Decimal(0)
                curve = []
                for row in closed:
                    value = Decimal(row["net"])
                    net += value
                    peak = max(peak, net)
                    drawdown = max(drawdown, peak - net)
                    gains += max(value, Decimal(0))
                    losses -= min(value, Decimal(0))
                    curve.append({"at_utc": row["closed"] or row["created"], "net": str(net)})
                wins = sum(Decimal(row["net"]) > 0 for row in closed)
                analytics[f"{mode}:{frame}:{period}"] = {
                    "since_utc": since.isoformat() if since else None,
                    "closed_trades": len(closed), "net": str(net.quantize(Decimal("0.01"))),
                    "win_rate": str((Decimal(wins) * 100 / len(closed)).quantize(Decimal("0.1")))
                    if closed else None,
                    "profit_factor": str((gains / losses).quantize(Decimal("0.01")))
                    if losses > 0 else None,
                    "max_drawdown": str(drawdown.quantize(Decimal("0.01"))) if closed else None,
                    "curve": curve,
                }
    per_timeframe: dict[str, dict] = {}
    for timeframe in TIMEFRAMES:
        rows = [row for row in orders if row["timeframe"] == timeframe
                and row["origin"] != "DEMO_TRANSPORT_SMOKE"]
        modes = sorted({row["account_mode"] for row in rows})
        by_mode = {mode: _figures([row for row in rows if row["account_mode"] == mode], timeframe)
                   for mode in modes}
        try:
            journal = workspace.journal(timeframe)
            history = journal.cycle_history()
        except WorkspaceError:
            history = []
        # Simulated and Demo outcomes are different evidence: with both present no combined
        # figure of any kind exists, only each class's own.
        single = by_mode[modes[0]] if len(modes) == 1 else _figures([], timeframe)
        per_timeframe[timeframe] = {
            **(dict.fromkeys(single) | {
                "limitations": f"{' and '.join(modes)} results are kept apart below."}
               if len(modes) > 1 else single),
            "account_mode": modes[0] if len(modes) == 1 else None,
            "by_account_mode": by_mode,
            "coverage": {
                "cycles_recorded": sum(
                    1 for row in history
                    if row["verification"] not in ("CLAIMED", "MISSED")
                ),
                "verified": sum(1 for row in history if row["verification"] in ("VERIFIED", "BROKER_VERIFIED")),
                "missed": sum(1 for row in history if row["verification"] == "MISSED"),
                "window": "the most recent recorded cycles only",
            },
        }
    return {
        "analytics": analytics,
        "history": [row for row in orders if row["origin"] != "DEMO_TRANSPORT_SMOKE"],
        "by_timeframe": per_timeframe,
        "by_account_mode": performance(ledger),
        "by_profile": _by_profile(orders),
        "research": json.loads(RESEARCH_SUMMARY.read_text()),
        "boundary": (
            "Forward and simulated outcomes only, recorded by this account's own execution "
            "ledger. Historical backtest results are reported separately and are never "
            "mixed in here."
        ),
    }


