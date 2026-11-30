"""Disabled-by-default, loopback-only owner-local Gold HTTP boundary."""

from __future__ import annotations

import hashlib
import hmac
import os
import stat
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.concurrency import run_in_threadpool

from app.api.cross_asset_analysis_service import (
    CrossAssetAnalysisService,
    LiveCrossAssetMarketDataGateway,
)
from app.cross_asset.providers import CrossAssetCandle
from app.local_gold import (
    BROKER_ONLY_SOURCE,
    MONITORING_VERIFIED,
    UNAVAILABLE_BROKER_REASONS,
    ApprovedPolicy,
    CorruptWatermark,
    Journal,
    broker_evidence_status,
    broker_freshness,
    compare,
    period,
    quote_eligibility,
    reference_freshness,
    verify_broker_only,
)
from app.local_gold_broker_data import (
    INSUFFICIENT_HISTORY,
    BrokerCandleGateway,
    InsufficientBrokerHistory,
)
from app.local_gold_cycle import CandleMismatch, run_cycle
from app.local_gold_evidence import EvidenceRefused, capture_lower_bound
from app.local_gold_evidence import accept as accept_evidence
from app.local_gold_scheduler_status import scheduler_status
from app.multi_strategy.domain import StrategyFamily
from app.platform.host_fs import open_private
from app.trading_modes.domain import TradingStyle

router = APIRouter(prefix="/api/local/gold", tags=["local-gold"])


def _guard(request: Request, role: str = "owner") -> None:
    if (os.environ.get("VSIGNAL_LOCAL_GOLD_ENABLED") != "true"
        or os.environ.get("VSIGNAL_PLATFORM_ENABLED") == "true"):
        raise HTTPException(404, "local Gold monitor disabled")
    if request.client is None or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "loopback access required")
    owner_token = os.environ.get("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "")
    bridge_token = os.environ.get("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "")
    if (
        len(owner_token) < 32
        or len(bridge_token) < 32
        or hmac.compare_digest(owner_token, bridge_token)
    ):
        raise HTTPException(503, "local authorization unavailable")
    expected = bridge_token if role == "bridge" else owner_token
    presented = request.headers.get("authorization", "")
    if not hmac.compare_digest(presented, f"Bearer {expected}"):
        raise HTTPException(401, "local authorization required")


# Each timeframe has its own journal and its own approval. H1 has no default:
# unset, its routes are unavailable and its policy is absent, exactly as M15 is
# without one. Nothing M15 carries over to H1 (MVP2-E).
Timeframe = Literal["M15", "H1"]
JOURNAL_ENV = {"M15": "VSIGNAL_LOCAL_GOLD_DB", "H1": "VSIGNAL_LOCAL_GOLD_H1_DB"}
#: Which market data GOLD monitoring runs on. `BROKER` is the broker-first
#: path: the monitored MT5 terminal is the primary and sufficient source and no
#: provider is reached. Anything else, unset included, keeps the existing
#: provider-comparison contract unchanged.
MARKET_DATA_ENV = "VSIGNAL_LOCAL_GOLD_MARKET_DATA"
BROKER_FIRST = "BROKER"


def _broker_first() -> bool:
    return os.environ.get(MARKET_DATA_ENV, "") == BROKER_FIRST


POLICY_ENV = {
    "M15": "VSIGNAL_LOCAL_GOLD_APPROVED_POLICY",
    "H1": "VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY",
}


def _journal(timeframe: str = "M15") -> Journal:
    path = os.environ.get(JOURNAL_ENV[timeframe], "")
    if not path or not Path(path).is_absolute():
        raise HTTPException(503, "local journal unavailable")
    others = {
        os.environ.get(env, "") for name, env in JOURNAL_ENV.items() if name != timeframe
    }
    if any(other and Path(other).resolve() == Path(path).resolve() for other in others):
        # Two timeframes sharing one file would share every piece of state.
        raise HTTPException(503, "local journal shared between timeframes")
    try:
        return Journal(Path(path), timeframe)
    except ValueError as refusal:
        raise HTTPException(503, "local journal unavailable") from refusal


def _policy() -> ApprovedPolicy | None:
    """The M15 approval, exactly as before G3/G4."""
    return _read_policy("M15")


def _h1_policy() -> ApprovedPolicy | None:
    """The H1 approval: its own file, never the M15 one."""
    return _read_policy("H1")


def _policy_for(timeframe: str) -> ApprovedPolicy | None:
    return _policy() if timeframe == "M15" else _h1_policy()


def _read_policy(timeframe: str) -> ApprovedPolicy | None:
    path = os.environ.get(POLICY_ENV[timeframe], "")
    if not path:
        return None
    try:
        fd = open_private(path, os.O_RDONLY)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
                return None
            raw = os.read(fd, 4097)
        finally:
            os.close(fd)
        policy = ApprovedPolicy.model_validate_json(raw)
    except (OSError, ValidationError, ValueError):
        return None
    # An approval for another timeframe is no approval for this one.
    return policy if policy.timeframe == timeframe else None


def _monitor(journal: Journal, now: datetime | None = None) -> dict:
    """Read-only cycle audit and monitor health for the owner's dashboard.

    Derived from rows the cycles already wrote, so it is never saved with the
    view and never decides anything.

    It claims no more than the engine can support. `manual_session` is the
    owner's manual session and nothing else, and it is never a heartbeat: an
    open session means an eligible alert could be reserved, never that anything
    is observing. `scheduler` is the owner-local scheduler's own state, read
    from the state file it writes (G8A) and `NONE` where no scheduler is
    configured; it reports `STOPPED` rather than whatever the file claims once
    the scheduler's own heartbeat has expired, so a dead process is never shown
    as monitoring. Capture provenance stays `UNVERIFIED`, since the engine
    cannot attest whether a capture was synthetic or real; only the local demo
    environment may label a run simulated. `notification` stays `DISABLED`
    because D6 is unanswered, so a stopped-for-cause monitor is shown here and
    nowhere else.
    """
    now = now or datetime.now(UTC)
    scheduler = scheduler_status(journal.timeframe, now)
    history = journal.cycle_history()
    watermark = None
    try:
        processed = journal.last_processed_bar()
        watermark = processed.isoformat() if processed else None
    except CorruptWatermark:
        watermark = "UNREADABLE"
    return {
        "timeframe": journal.timeframe,
        "cycles": history,
        "monitor": {
            "last_processed_bar_utc": watermark,
            "latest": history[0] if history else None,
            "cycles_recorded": sum(
                1 for row in history if row["verification"] not in ("CLAIMED", "MISSED")
            ),
            "missed": sum(1 for row in history if row["verification"] == "MISSED"),
            "gaps": sum(
                1 for row in history if row["verification"] not in MONITORING_VERIFIED
            ),
            "interrupted": sum(1 for row in history if row["verification"] == "INTERRUPTED"),
            "last_cycle_utc": history[0]["recorded_utc"] if history else None,
            "manual_session": "LIVE" if journal.running(now) else "STOPPED",
            "scheduler": scheduler["state"],
            "scheduler_detail": scheduler,
            "provenance": "UNVERIFIED",
            "notification": "DISABLED",
        },
    }


def _status(journal: Journal, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    return {**_view(journal, now), **_monitor(journal, now)}


def _view(journal: Journal, now: datetime | None = None) -> dict:
    # A handoff the journal could not take back is owner-actionable: the file
    # is still in the terminal folder where the manual sender would find it.
    stuck = journal.withdrawal_failure()
    evidence = journal.latest()
    previous = journal.last_view()
    policy = _policy_for(journal.timeframe)
    now = now or datetime.now(UTC)
    policy_fingerprint = (
        hashlib.sha256(policy.model_dump_json().encode()).hexdigest() if policy else None
    )
    if (
        previous
        and evidence
        and policy
        and previous.get("evidence_nonce") == evidence.nonce
        and previous.get("policy_fingerprint") == policy_fingerprint
    ):
        try:
            checked = datetime.fromisoformat(previous["checked_at_utc"])
            generated = datetime.fromisoformat(previous["decision"]["generated_at"])
            open_utc = datetime.fromisoformat(previous["reference"]["open_utc"])
            fresh = (
                policy.valid_from_utc <= now <= policy.valid_until_utc
                and checked <= now
                and now - checked <= timedelta(seconds=policy.max_reference_age_seconds)
                and not broker_freshness(evidence, policy, now)
                and not reference_freshness(generated, open_utc, policy, now)
            )
        except (KeyError, TypeError, ValueError):
            fresh = False
        if fresh:
            running = journal.running(now)
            consent = journal.consent()
            return {
                **previous,
                "broker_evidence_status": previous.get("broker_evidence_status", "UNVERIFIED"),
                "source_invalid": journal.source_invalid(),
                "reference_status": previous.get("reference_status", "UNVERIFIED"),
                "trade_eligible": False,
                "running": running,
                "consent": consent,
                "device_bound": journal.device_bound(),
                "alert": previous["alert"] if running and consent else "SUPPRESSED",
                "handoff_withdrawal_failed": stuck,
            }
        return {
            **previous,
            "broker_evidence_status": "STALE",
            "source_invalid": journal.source_invalid(),
            "reference_status": "STALE",
            "trade_eligible": False,
            "running": journal.running(now),
            "consent": journal.consent(),
            "device_bound": journal.device_bound(),
            "verification": "STALE",
            "reason": "Last comparison expired",
            "alert": "NONE",
            "quote_eligibility": "STALE",
            "delivery": "DISABLED",
            "handoff_withdrawal_failed": stuck,
        }
    status = "UNAVAILABLE"
    reason = (
        "Broker source invalid or unavailable"
        if journal.source_invalid()
        else "No broker evidence"
        if evidence is None
        else "UTC/DST and comparison unverified"
    )
    approved_witness = bool(evidence and policy and evidence.host_observed_before_utc
                            and policy.host_clock_proof_id)
    if evidence and evidence.terminal_capture_utc is None and not approved_witness:
        reason = ("Host-observed file; terminal capture UTC unverified"
                  if evidence.host_observed_before_utc else "Terminal capture UTC unverified")
    elif evidence and policy:
        freshness = broker_freshness(evidence, policy, now)
        if freshness:
            status = ("UNAVAILABLE" if freshness in (
                "Broker approval window inactive",
                *UNAVAILABLE_BROKER_REASONS,
            ) else "STALE")
            reason = freshness
    return {
        "running": journal.running(now),
        "consent": journal.consent(),
        "device_bound": journal.device_bound(),
        "verification": status,
        "broker_evidence_status": broker_evidence_status(evidence, policy, now),
        # A refused capture, a replay or an outage latches this until a valid
        # capture clears it. `broker_evidence_status` cannot say so on its own:
        # it reads UNVERIFIED both for a source that was refused and for a
        # capture that has simply not arrived for this candle yet, and those
        # two need different answers from anything that waits on a capture.
        "source_invalid": journal.source_invalid(),
        "reference_status": "UNVERIFIED",
        "trade_eligible": False,
        "reason": reason,
        "broker": {
            "server": evidence.server,
            "symbol": evidence.symbol,
            "chart_price_basis": evidence.chart_price_basis,
            "bid": str(evidence.bid),
            "ask": str(evidence.ask),
            "bridge_read_at_utc": evidence.bridge_read_after_utc.isoformat(),
            "file_modified_utc": evidence.file_modified_utc.isoformat(),
            "terminal_capture_utc": evidence.terminal_capture_utc.isoformat()
            if evidence.terminal_capture_utc else None,
            "host_observed_before_utc": evidence.host_observed_before_utc.isoformat()
            if evidence.host_observed_before_utc else None,
            "host_observed_after_utc": evidence.host_observed_after_utc.isoformat()
            if evidence.host_observed_after_utc else None,
            "closed_open_server": evidence.closed_open_server.isoformat(),
            "running_open_server": evidence.running_open_server.isoformat(),
            "session_gap": evidence.session_gap,
            "capture_after_utc": evidence.capture_after_utc.isoformat()
            if evidence.capture_after_utc else None,
        }
        if evidence
        else None,
        "reference": None,
        "decision": None,
        "alert": "NONE",
        "delivery": "DISABLED",
        "handoff_withdrawal_failed": stuck,
    }


@router.get("")
def status(request: Request, timeframe: Timeframe = "M15") -> dict:
    _guard(request)
    return _status(_journal(timeframe))


@router.post("/start")
def start(request: Request, timeframe: Timeframe = "M15") -> dict:
    _guard(request)
    journal = _journal(timeframe)
    now = datetime.now(UTC)
    current = _status(journal, now)
    policy = _policy_for(timeframe)
    # Broker-only monitoring is started by a BROKER_VERIFIED verdict as well as
    # a VERIFIED one: Start governs observation, not execution. Nothing here
    # grants the alert, quote or order gates, which still require "VERIFIED".
    if (current["running"] or current["verification"] not in MONITORING_VERIFIED
            or policy is None):
        raise HTTPException(409, "fresh verified broker comparison required before Start")
    journal.set_running(True, now, policy.max_monitor_gap_seconds)
    result = _status(journal)
    if result["verification"] not in MONITORING_VERIFIED:
        journal.set_running(False)
        raise HTTPException(409, "comparison expired during Start")
    return result


@router.post("/stop")
def stop(request: Request, timeframe: Timeframe = "M15") -> dict:
    _guard(request)
    journal = _journal(timeframe)
    journal.set_running(False)
    return _status(journal)


class ConsentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


@router.post("/consent")
def consent(request: Request, body: ConsentRequest, timeframe: Timeframe = "M15") -> dict:
    _guard(request)
    journal = _journal(timeframe)
    journal.set_consent(body.enabled)
    return _status(journal)


def check(
    journal: Journal,
    *,
    new_candle_event: bool = False,
    policy_source: Callable[[], ApprovedPolicy | None] | None = None,
    gateway: object | None = None,
    market_data_provenance: str = "UNVERIFIED",
    broker_first: bool | None = None,
) -> dict:
    """One canonical comparison for this journal's timeframe.

    `policy_source` and `gateway` exist so a caller that owns its own approval
    and its own market-data gateway — the multi-user platform, where neither
    comes from this process's environment — can reuse this exact comparison
    instead of a second copy of it. Omitting both keeps the owner-local
    contract unchanged: the approval is read from the environment and the live
    gateway is constructed here.
    """
    now = datetime.now(UTC)
    capture_checked_at = now
    evidence = journal.latest()
    policy = (policy_source or (lambda: _policy_for(journal.timeframe)))()
    if (
        evidence is None
        or policy is None
        or (evidence.terminal_capture_utc is None and not (
            evidence.host_observed_before_utc and policy.host_clock_proof_id
        ))
        or not policy.valid_from_utc <= now <= policy.valid_until_utc
        or broker_freshness(evidence, policy, now)
    ):
        journal.set_running(False)
        return _status(journal)
    try:
        analysis_started = time.monotonic_ns()
        broker_only = (
            broker_first if broker_first is not None else _broker_first()
        ) and gateway is None
        if broker_only:
            # Broker-first: the monitored terminal's own completed bars are the
            # market data. No provider is constructed, so none can be called.
            source = BrokerCandleGateway(journal, policy)
            market_data_provenance = BROKER_ONLY_SOURCE
        else:
            source = gateway if gateway is not None else LiveCrossAssetMarketDataGateway()
        build = CrossAssetAnalysisService(
            source,
            clock=lambda: now,
        ).build(
            instrument=policy.instrument,
            timeframe=journal.timeframe,
            style=TradingStyle.DAY_TRADE,
            strategy=StrategyFamily.TREND_FOLLOWING,
        )
        analysis_ms = (time.monotonic_ns() - analysis_started) // 1_000_000
        reference = next(
            (
                bar
                for bar in reversed(build.observations)
                if isinstance(bar, CrossAssetCandle) and bar.is_closed
            ),
            None,
        )
        evaluated_at = datetime.now(UTC)
        if evaluated_at < now:
            raise ValueError("Clock moved backwards during acquisition")
        now = evaluated_at
        verification_started = time.monotonic_ns()
        if broker_only:
            verification, reason, details = verify_broker_only(
                evidence, build.analysis, reference, policy, now,
                capture_checked_at=capture_checked_at,
            )
        else:
            verification, reason, details = compare(
                evidence, build.analysis, reference, policy, now,
                capture_checked_at=capture_checked_at,
            )
        verification_ms = (time.monotonic_ns() - verification_started) // 1_000_000
        # A broker-only pass validates the capture and decides; it corroborates
        # nothing, so it monitors but reserves no alert and never executes.
        decided = verification in ("VERIFIED", "BROKER_VERIFIED")
        if not decided:
            journal.set_running(False)
        if not decided or build.analysis.direction.value == "NO_TRADE":
            journal.cancel_pending()
        alert = "SUPPRESSED"
        if decided:
            # Verification above is judged at capture time; the tradable quote
            # is judged here, at the acting clock, and reported separately.
            quote_status = (
                "STALE" if broker_freshness(evidence, policy, now)
                else quote_eligibility(evidence, build.analysis.entry, policy, now=now)
            )
        else:
            quote_status = "STALE" if verification == "STALE" else "UNVERIFIED"
        if broker_only:
            # The insufficient-history and provider-identity refusals are the
            # only ways a broker-only pass reaches here unverified, and neither
            # is a tradable quote.
            market_data_provenance = BROKER_ONLY_SOURCE
            history = journal.candle_provenance()
        # New-bar and expiry are checked here; duplicate and cooldown are durable in SQLite.
        if (
            new_candle_event
            and journal.running(now)
            and verification == "VERIFIED"  # never BROKER_VERIFIED: see above
            and journal.consent()
            and journal.device_bound()
            and quote_status == "ELIGIBLE"
            and build.analysis.direction.value in ("BUY", "SELL")
        ):
            assert policy is not None
            bar_open = datetime.fromisoformat(
                build.analysis.latest_observation.replace("Z", "+00:00")
            )
            if now <= bar_open + period(policy.timeframe) + timedelta(
                seconds=policy.alert_expiry_seconds
            ):
                alert = (
                    "RESERVED_DISABLED"
                    if journal.reserve_alert(build.analysis, evidence, policy, now)
                    else "DUPLICATE_OR_COOLDOWN"
                )
            else:
                alert = "EXPIRED"
        view = {
            "running": journal.running(now),
            "consent": journal.consent(),
            "device_bound": journal.device_bound(),
            "verification": verification,
            "market_data_provenance": market_data_provenance,
            # Only on the broker-only path, where part of the series may be
            # attested history rather than witnessed capture.
            **({"candle_history": history} if broker_only else {}),
            "broker_evidence_status": broker_evidence_status(evidence, policy, capture_checked_at),
            "reference_status": details.get("reference_status", "UNVERIFIED"),
            "trade_eligible": False,
            "reason": reason,
            "broker": details.get("broker"),
            "reference": details.get("reference") or details.get("decision_source"),
            "decision": {
                "direction": build.analysis.direction.value,
                "generated_at": build.analysis.generated_at.isoformat(),
                "latest_observation": build.analysis.latest_observation,
                "entry": str(build.analysis.entry) if build.analysis.entry else None,
            },
            "differences": details.get("price_differences"),
            "signed_differences": details.get("signed_price_differences"),
            "alert": alert,
            "quote_eligibility": quote_status,
            "delivery": "DISABLED",
            "checked_at_utc": now.isoformat(),
            "capture_checked_at_utc": capture_checked_at.isoformat(),
            "latency_ms": {
                "broker_capture": (evidence.host_monotonic_elapsed_ns // 1_000_000
                                   if evidence.host_monotonic_elapsed_ns is not None else None),
                "agent_relay": int((capture_checked_at - (
                    evidence.host_observed_after_utc or evidence.bridge_read_after_utc
                )).total_seconds() * 1000),
                "provider": build.market_data_elapsed_ns // 1_000_000,
                "analysis": max(0, analysis_ms - build.market_data_elapsed_ns // 1_000_000),
                "verification": verification_ms,
            },
            "evidence_nonce": evidence.nonce,
            "policy_fingerprint": hashlib.sha256(policy.model_dump_json().encode()).hexdigest()
            if policy
            else None,
        }
        # One unit: no reader can pair this view with another check's decision.
        journal.save_checked(view, build.analysis)
        return view
    except InsufficientBrokerHistory as shortfall:
        # A broker-first deployment decides nothing until it has watched the
        # market for long enough. Saying so is not a degraded comparison; it
        # is the honest state of a source that is still filling up.
        journal.clear_view()
        journal.set_running(False)
        return {
            **_status(journal),
            "verification": "UNAVAILABLE",
            "quote_eligibility": "UNVERIFIED",
            "market_data_provenance": BROKER_ONLY_SOURCE,
            "reason": str(shortfall)[:300] or INSUFFICIENT_HISTORY,
            "alert": "SUPPRESSED",
            "delivery": "DISABLED",
        }
    except Exception:
        journal.clear_view()
        journal.set_running(False)
        return {
            **_status(journal),
            "verification": "UNAVAILABLE",
            # Never omit the field: an absent key reads as "unknown" downstream,
            # and an unusable comparison has an unusable quote by definition.
            "quote_eligibility": "UNVERIFIED",
            "reason": "Canonical analysis or broker comparison unavailable",
            "alert": "SUPPRESSED",
            "delivery": "DISABLED",
        }


@router.post("/check")
async def check_now(request: Request, timeframe: Timeframe = "M15") -> dict:
    _guard(request)
    journal = _journal(timeframe)
    result = await run_in_threadpool(check, journal)
    return {**result, **_monitor(journal)}


class CycleRequest(BaseModel):
    """The candle a caller means, if it means to name one."""

    model_config = ConfigDict(extra="forbid")
    bar_open_utc: datetime


@router.post("/cycle")
async def cycle(request: Request, timeframe: Timeframe = "M15") -> dict:
    """One offline monitoring cycle for the timeframe's latest completed candle.

    The bar is still the engine's own: it comes from the engine's clock, and
    nothing a caller sends can move the bar, the clock or the deduplication
    watermark. A caller may now *name* the candle it means — the candle its
    verified evidence was about — and a request naming any other candle is
    refused with 409 before the claim, so a boundary that moved between
    accepting evidence and asking for a cycle can no longer be discovered only
    after the fact. The body stays optional, so existing callers are unchanged.

    MVP2-A acquires no market data and reserves no alert, so this handler
    passes the cycle nothing but the journal, the approved policy reader and
    the candle the caller named.
    """
    _guard(request)
    raw = await request.body()
    wanted: datetime | None = None
    if raw.strip():
        if len(raw) > 4096:
            raise HTTPException(413, "oversized cycle request")
        try:
            wanted = CycleRequest.model_validate_json(raw).bar_open_utc
        except (ValidationError, ValueError) as exc:
            raise HTTPException(422, "invalid cycle request") from exc
        if wanted.tzinfo is None or wanted.utcoffset() != timedelta(0):
            raise HTTPException(422, "cycle request must name a UTC candle")
    journal = _journal(timeframe)
    try:
        result = await run_in_threadpool(
            run_cycle, journal, lambda: _policy_for(timeframe), bar_open_utc=wanted
        )
    except CandleMismatch as refusal:
        # Nothing was claimed, evaluated or recorded for either candle.
        raise HTTPException(409, refusal.reason) from refusal
    return {**result, **_monitor(journal)}


@router.post("/challenge")
def issue_capture_challenge(request: Request, timeframe: Timeframe = "M15") -> dict:
    """Single-use nonce for the next capture. Proves script execution order only."""
    _guard(request, "bridge")
    journal = _journal(timeframe)
    now = datetime.now(UTC)
    return {"challenge": journal.issue_challenge(now), "issued_at_utc": now.isoformat()}


@router.post("/evidence")
async def ingest(request: Request, timeframe: Timeframe = "M15") -> dict:
    _guard(request, "bridge")
    journal = _journal(timeframe)
    raw = await request.body()
    try:
        approved = _policy_for(timeframe)
        evidence, previous = accept_evidence(
            journal, raw, timeframe,
            scope=(approved.server, approved.symbol) if approved else None,
        )
    except EvidenceRefused as refusal:
        raise HTTPException(refusal.status, refusal.reason) from refusal
    now = datetime.now(UTC)
    policy = approved
    capture_lower = capture_lower_bound(evidence)
    if policy is None or capture_lower is None or broker_freshness(evidence, policy, now):
        journal.set_running(False)
        return _status(journal)
    # Start means observe new local evidence; it never starts a cloud scheduler.
    if (
        policy
        and policy.valid_from_utc <= now <= policy.valid_until_utc
        and journal.refresh_running(now, policy.max_monitor_gap_seconds, capture_lower)
    ):
        new_candle = (
            previous is not None
            and evidence.closed_open_server > previous.closed_open_server
        )
        return await run_in_threadpool(check, journal, new_candle_event=new_candle)
    if journal.running(now) and (
        policy is None or not policy.valid_from_utc <= now <= policy.valid_until_utc
    ):
        journal.set_running(False)
    return _status(journal)


class FailureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str


@router.post("/failure")
def source_failure(
    request: Request, body: FailureRequest, timeframe: Timeframe = "M15"
) -> dict:
    _guard(request, "bridge")
    if body.reason not in ("INVALID_SNAPSHOT", "SOURCE_UNAVAILABLE"):
        raise HTTPException(422, "invalid source failure")
    journal = _journal(timeframe)
    journal.invalidate_source()
    return _status(journal)
