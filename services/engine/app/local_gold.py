"""Owner-local Gold monitoring. Broker evidence can only corroborate a final decision."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import stat
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.cross_asset.providers import CrossAssetCandle
from app.cross_asset.runtime import CrossAssetAnalysis

RUN_ID = secrets.token_hex(16)


def utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("UTC timestamp required")
    return value


# Monitored timeframes (G3/G4). Each one is monitored on its own: shared code,
# never shared runtime state (MVP2-E, design section 12).
Timeframe = Literal["M15", "H1"]
TIMEFRAMES: dict[str, timedelta] = {"M15": timedelta(minutes=15), "H1": timedelta(hours=1)}


def period(timeframe: str) -> timedelta:
    """The candle length of a monitored timeframe; anything else is refused."""
    if timeframe not in TIMEFRAMES:
        raise ValueError("unmonitored timeframe")
    return TIMEFRAMES[timeframe]


def aligned(value: datetime, timeframe: str) -> bool:
    """Whether a candle open sits on this timeframe's boundary."""
    step = int(period(timeframe).total_seconds())
    return (value.hour * 3600 + value.minute * 60 + value.second) % step == 0


def session_started(raw: str | None, now: datetime) -> datetime | None:
    if not raw or raw == "0":
        return None
    try:
        state = json.loads(raw)
        started = utc(datetime.fromisoformat(state["started_at_utc"]))
        deadline = utc(datetime.fromisoformat(state["deadline_utc"]))
        return started if state["run_id"] == RUN_ID and started <= utc(now) <= deadline else None
    except (ValueError, TypeError, KeyError):
        return None


def active_session(raw: str | None, now: datetime) -> bool:
    return session_started(raw, now) is not None


MQL_DAYS = ("SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY")
MAX_SESSION_GAP = timedelta(days=4)
GAP_REASON = "Broker session gap: no completed candle adjacent to the running candle"


def _overlaps_session(
    start: datetime, end: datetime, sessions: dict[str, list[tuple[int, int]]]
) -> bool:
    """Any overlap of the half-open candle [start, end) with a scheduled session.

    Raw broker time only. A session may be shorter than the candle or cover only
    part of it, so testing the candle's start alone would accept a gap the broker
    was open during. A session range may also run past midnight, hence the lookback.
    """
    for days_back in range(3):
        day = (start - timedelta(days=days_back)).date()
        midnight = datetime(day.year, day.month, day.day)  # noqa: DTZ001 - raw broker time
        for from_seconds, to_seconds in sessions.get(MQL_DAYS[(day.weekday() + 1) % 7], ()):
            if (
                midnight + timedelta(seconds=from_seconds) < end
                and start < midnight + timedelta(seconds=to_seconds)
            ):
                return True
    return False


def scheduled_gap(
    closed_open: datetime,
    running_open: datetime,
    sessions: dict[str, list[tuple[int, int]]] | None,
    timeframe: str = "M15",
) -> bool:
    """True only when the broker's own schedule shuts every missing candle whole.

    Both inputs are raw broker chart times and the schedule is raw broker session
    seconds, so this establishes no UTC offset or DST rule. A gap the schedule does
    not account for is missing trading data, not a closed market.
    """
    if not sessions:
        return False
    step = period(timeframe)
    moment = closed_open + step
    if running_open - moment > MAX_SESSION_GAP:
        return False
    while moment < running_open:
        if _overlaps_session(moment, moment + step, sessions):
            return False
        moment += step
    return True


class BrokerEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source: str = "VSigMonexSnapshot"
    account_mode: str = "DEMO"
    server: str = "Monex-Demo"
    symbol: str = "XAUUSD.m"
    timeframe: Timeframe = "M15"
    chart_price_basis: Literal["BID", "LAST"] | None = None
    nonce: str = Field(min_length=16, max_length=64, pattern=r"^[a-f0-9]+$")
    tick_time_msc_raw: int = Field(gt=0, le=9223372036854775807)
    snapshot_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    bridge_read_before_utc: datetime
    bridge_read_after_utc: datetime
    file_modified_utc: datetime
    terminal_capture_utc: datetime | None = None
    host_observed_before_utc: datetime | None = None
    host_observed_after_utc: datetime | None = None
    host_monotonic_elapsed_ns: int | None = Field(default=None, gt=0, le=9223372036854775807)
    tick_time_server: datetime
    closed_open_server: datetime
    running_open_server: datetime
    sessions: dict[str, list[tuple[int, int]]] | None = None
    capture_challenge: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    # Server-derived from the challenge this backend issued; never client supplied.
    capture_after_utc: datetime | None = None
    bid: Decimal
    ask: Decimal
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal

    @model_validator(mode="after")
    def valid(self) -> BrokerEvidence:
        # MT5-first and broker-agnostic: the engine checks that a capture
        # names *a* terminal, server and symbol, and the approved policy says
        # which ones are in scope (`compare` and `_reservable` bind the two).
        # DEMO stays pinned here: that is a safety restriction on the account,
        # not broker identity.
        if self.account_mode != "DEMO":
            raise ValueError("only a demo account may be monitored")
        if not all(
            value and value.strip() == value and len(value) <= 64
            for value in (self.source, self.server, self.symbol)
        ):
            raise ValueError("wrong broker source identity")
        for value in (
            self.bridge_read_before_utc, self.bridge_read_after_utc, self.file_modified_utc
        ):
            utc(value)
        if self.terminal_capture_utc is not None:
            utc(self.terminal_capture_utc)
            if self.terminal_capture_utc > self.bridge_read_after_utc:
                raise ValueError("terminal capture is future dated")
        witnessed = (self.host_observed_before_utc, self.host_observed_after_utc,
                     self.host_monotonic_elapsed_ns)
        if any(value is not None for value in witnessed):
            if any(value is None for value in witnessed):
                raise ValueError("incomplete host observation")
            assert self.host_observed_before_utc is not None
            assert self.host_observed_after_utc is not None
            if not (utc(self.host_observed_before_utc) < utc(self.host_observed_after_utc)
                    and self.host_observed_before_utc <= self.bridge_read_before_utc
                    <= self.bridge_read_after_utc <= utc(self.host_observed_after_utc)):
                raise ValueError("invalid host observation order")
        if self.capture_after_utc is not None:
            utc(self.capture_after_utc)
            if self.capture_challenge is None:
                raise ValueError("capture binding without a challenge")
            if self.capture_after_utc > self.bridge_read_after_utc:
                raise ValueError("capture binding is future dated")
        if self.file_modified_utc > self.bridge_read_after_utc:
            raise ValueError("snapshot file is future dated")
        if self.bridge_read_after_utc < self.bridge_read_before_utc:
            raise ValueError("invalid bridge read order")
        for value in (self.tick_time_server, self.closed_open_server, self.running_open_server):
            if value.tzinfo is not None:
                raise ValueError("broker time must remain raw")
        step = period(self.timeframe)
        if not all(
            aligned(value, self.timeframe)
            for value in (self.closed_open_server, self.running_open_server)
        ):
            raise ValueError("off-boundary candle")
        if self.closed_open_server + step > self.running_open_server:
            raise ValueError("missing or incomplete candle")
        if self.sessions is not None and (
            not self.sessions
            or len(self.sessions) > 7
            or any(
                day not in MQL_DAYS
                or not ranges
                or len(ranges) > 32
                or any(not 0 <= start < end <= 172800 for start, end in ranges)
                for day, ranges in self.sessions.items()
            )
        ):
            raise ValueError("invalid broker session schedule")
        if self.session_gap and not scheduled_gap(
            self.closed_open_server, self.running_open_server, self.sessions, self.timeframe
        ):
            raise ValueError("unscheduled missing candles between closed and running")
        if not (
            self.running_open_server <= self.tick_time_server
            < self.running_open_server + step
        ):
            raise ValueError("tick outside running candle")
        if any(
            v <= 0 or not v.is_finite()
            for v in (self.bid, self.ask, self.open, self.high, self.low, self.close)
        ):
            raise ValueError("invalid price")
        if (
            self.ask < self.bid
            or not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high
        ):
            raise ValueError("invalid quote or OHLC")
        return self

    @property
    def session_gap(self) -> bool:
        """The chart series skipped candles between the completed and running bar."""
        return self.closed_open_server + period(self.timeframe) != self.running_open_server


class ApprovedPolicy(BaseModel):
    """Server-owned values require separate owner approval and real broker proof."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    approval_id: str = Field(min_length=1, max_length=128)
    source_rights_id: str = Field(min_length=1, max_length=128)
    valid_from_utc: datetime
    valid_until_utc: datetime
    # The broker scope this approval covers. Monex-Demo / XAUUSD.m is the
    # initial test fixture, not an engine constant: any MT5 server and symbol
    # may be approved, and a capture that names another is refused.
    server: str = Field(default="Monex-Demo", min_length=1, max_length=64)
    symbol: str = Field(default="XAUUSD.m", min_length=1, max_length=64)
    # The canonical cross-asset instrument the broker symbol maps to. The
    # broker's own symbol carries a venue suffix; the canonical name does not.
    instrument: str = Field(default="XAUUSD", min_length=1, max_length=32)
    # An approval authorizes exactly one timeframe. The M15 default keeps
    # existing approvals valid; it never reaches H1, because an H1 journal only
    # accepts a policy that names H1 (MVP2-E: no implicit policy reuse).
    timeframe: Timeframe = "M15"
    chart_price_basis: Literal["BID", "LAST"]
    broker_utc_offset_seconds: int = Field(ge=-50400, le=50400)
    utc_dst_proof_id: str = Field(min_length=1, max_length=128)
    host_clock_proof_id: str | None = Field(default=None, min_length=1, max_length=128)
    max_host_observation_seconds: int | None = Field(default=None, gt=0)
    max_host_clock_drift_seconds: Decimal | None = Field(default=None, ge=0)
    max_bridge_lag_seconds: int = Field(gt=0)
    max_quote_age_seconds: int = Field(gt=0)
    max_bar_age_seconds: int = Field(gt=0)
    max_reference_age_seconds: int = Field(gt=0)
    max_price_delta: Decimal = Field(ge=0)
    quote_policy_id: str | None = None
    max_quote_entry_delta: Decimal | None = Field(default=None, ge=0)
    max_spread: Decimal | None = Field(default=None, ge=0)
    alert_expiry_seconds: int = Field(gt=0)
    cooldown_seconds: int = Field(ge=0)
    max_monitor_gap_seconds: int = Field(gt=0)
    # The broker states its own basis in every capture; the reference provider
    # states nothing, so the basis of the reference series is an owner-attested
    # fact, approved like the host-clock and quote policies, or it is unknown.
    reference_price_basis: Literal["BID", "ASK", "MID", "LAST"] | None = None
    reference_basis_proof_id: str | None = Field(default=None, min_length=1, max_length=128)
    monitoring_session_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{8,64}$")
    max_session_provider_requests: int | None = Field(default=None, ge=1, le=32)

    @model_validator(mode="after")
    def fixed_scope(self) -> ApprovedPolicy:
        if utc(self.valid_from_utc) >= utc(self.valid_until_utc):
            raise ValueError("invalid approval window")
        if not self.max_price_delta.is_finite():
            raise ValueError("invalid comparison bound")
        if (self.monitoring_session_id is None) != (self.max_session_provider_requests is None):
            raise ValueError("bounded monitoring session needs an id and total request cap")
        if self.monitoring_session_id and (
            utc(self.valid_until_utc) - utc(self.valid_from_utc) > timedelta(hours=8)
        ):
            raise ValueError("monitoring session exceeds eight hours")
        host_fields = (self.host_clock_proof_id, self.max_host_observation_seconds,
                       self.max_host_clock_drift_seconds)
        if any(value is not None for value in host_fields) and (
            not self.host_clock_proof_id
            or self.max_host_observation_seconds is None
            or self.max_host_clock_drift_seconds is None
            or not self.max_host_clock_drift_seconds.is_finite()
        ):
            raise ValueError("complete separately approved host clock policy required")
        if (self.reference_price_basis is None) != (self.reference_basis_proof_id is None):
            # A basis without an attestation is a guess, and an attestation
            # without a basis attests to nothing.
            raise ValueError("reference price basis needs its own attestation")
        quote_fields = (self.quote_policy_id, self.max_quote_entry_delta, self.max_spread)
        if any(value is not None for value in quote_fields) and (
            not self.quote_policy_id
            or self.max_quote_entry_delta is None
            or self.max_spread is None
            or not self.max_quote_entry_delta.is_finite()
            or not self.max_spread.is_finite()
        ):
            raise ValueError("complete separately approved quote policy required")
        return self


CYCLE_HISTORY_LIMIT = 1000
# What the status view carries: six hours of M15 audit, not the whole table.
CYCLE_VIEW_LIMIT = 24
INTERRUPTED_REASON = "Cycle interrupted before its verdict was recorded"
MISSED_REASON = "No cycle ran for this candle"
# A long outage is recorded as its most recent candles, not an unbounded burst.
MISSED_ROW_LIMIT = 96


class CorruptWatermark(ValueError):
    """The deduplication watermark cannot be read, so no candle may be processed."""


def _watermark(row: tuple | None) -> datetime | None:
    if row is None:
        return None
    try:
        return utc(datetime.fromisoformat(row[0]))
    except (ValueError, TypeError) as failure:
        raise CorruptWatermark("unreadable deduplication watermark") from failure


def _claimed_row(raw: str) -> int | None:
    try:
        claimed = json.loads(raw)["row_id"]
    except (ValueError, TypeError, KeyError):
        return None
    return claimed if isinstance(claimed, int) else None


def alert_bar_key(analysis: CrossAssetAnalysis) -> str:
    """The one-alert-per-candle identity, shared by reservation and withdrawal."""
    return hashlib.sha256(
        json.dumps(
            [analysis.instrument, analysis.timeframe, analysis.latest_observation]
        ).encode()
    ).hexdigest()


def view_binding(view: dict | None) -> str | None:
    """What a saved decision must be bound to: the very view it came from."""
    if not view:
        return None
    decision = view.get("decision") or {}
    return hashlib.sha256(
        json.dumps(
            [
                view.get("evidence_nonce"),
                view.get("policy_fingerprint"),
                view.get("checked_at_utc"),
                decision.get("latest_observation"),
                decision.get("generated_at"),
            ]
        ).encode()
    ).hexdigest()


def _scope_of(evidence: BrokerEvidence) -> str:
    """The broker scope a capture belongs to. Not a display string."""
    return f"{evidence.server}\x1f{evidence.symbol}"


def policy_fingerprint(policy: ApprovedPolicy) -> str:
    return hashlib.sha256(policy.model_dump_json().encode()).hexdigest()


def completed_bar(now: datetime, timeframe: str = "M15") -> datetime:
    """The latest candle of `timeframe` the clock says is finished.

    The same rule `reference_freshness` applies to the canonical reference, so a
    verified cycle is always about this candle. It needs no policy and no broker
    offset, which is what lets a cycle run — and record `UNAVAILABLE` — with
    nothing approved.
    """
    step = period(timeframe)
    midnight = utc(now).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight + (now - midnight) // step * step - step


UNBOUND_CAPTURE_REASON = "Capture provenance unbound: no server-issued challenge"
TIMEFRAME_REASON = "Broker timeframe differs from approved policy"
# Two reasons a comparison cannot be made at all, kept distinct from MISMATCH
# so a basis problem can never be mistaken for prices that disagree, nor
# silenced by widening `max_price_delta`.
#: How many completed broker bars a journal keeps. Enough for the analysis
#: minimum with room to spare, and bounded so a journal cannot grow without
#: limit.
BROKER_CANDLE_HISTORY = 200

SCOPE_MISMATCH = "Capture names a broker, symbol or timeframe outside the approved scope"
REFERENCE_BASIS_UNDECLARED = "Reference price basis undeclared in the approved policy"
REFERENCE_BASIS_INCOMPATIBLE = "Reference price basis differs from the broker candle basis"

UNAVAILABLE_BROKER_REASONS = (
    UNBOUND_CAPTURE_REASON,
    TIMEFRAME_REASON,
    "Host observation interval or clock drift unapproved",
    "Broker candle price basis missing or differs from approved policy",
    GAP_REASON,
)


def broker_freshness(evidence: BrokerEvidence, policy: ApprovedPolicy, now: datetime) -> str | None:
    utc(now)
    if evidence.timeframe != policy.timeframe:
        return TIMEFRAME_REASON
    if evidence.chart_price_basis != policy.chart_price_basis:
        return "Broker candle price basis missing or differs from approved policy"
    if evidence.session_gap:
        # A scheduled gap is valid broker evidence, but the completed candle it
        # carries is not the candle the current interval would hold.
        return GAP_REASON
    capture_lower = evidence.terminal_capture_utc
    if capture_lower is None:
        if not (evidence.host_observed_before_utc and evidence.host_observed_after_utc
                and evidence.host_monotonic_elapsed_ns and policy.host_clock_proof_id
                and policy.max_host_observation_seconds is not None
                and policy.max_host_clock_drift_seconds is not None):
            return "Host clock or terminal observation unapproved"
        wall = evidence.host_observed_after_utc - evidence.host_observed_before_utc
        wall_ns = ((wall.days * 86400 + wall.seconds) * 1_000_000
                   + wall.microseconds) * 1000
        if (wall > timedelta(seconds=policy.max_host_observation_seconds)
                or Decimal(abs(wall_ns - evidence.host_monotonic_elapsed_ns))
                > policy.max_host_clock_drift_seconds * 1_000_000_000):
            return "Host observation interval or clock drift unapproved"
        if evidence.capture_after_utc is None:
            # Host witnessing bounds the read, not the capture: a genuine but
            # older snapshot dropped into the watched folder would pass it. Such
            # evidence stays observable as UNAVAILABLE, and this single gate
            # keeps it out of verification, comparison and alerts.
            return UNBOUND_CAPTURE_REASON
        # A single-use challenge this backend issued, echoed by the script,
        # proves the capture postdates issuance. It bounds script execution
        # only: it is not a trusted UTC source, it does not establish the
        # broker's offset, and it says nothing about how fresh the tick is.
        capture_lower = max(evidence.host_observed_before_utc, evidence.capture_after_utc)
    if not policy.valid_from_utc <= now <= policy.valid_until_utc:
        return "Broker approval window inactive"
    if evidence.bridge_read_after_utc - evidence.bridge_read_before_utc > timedelta(
        seconds=policy.max_bridge_lag_seconds
    ) or evidence.bridge_read_after_utc - evidence.file_modified_utc > timedelta(
        seconds=policy.max_bridge_lag_seconds
    ):
        return "Broker file or bridge read stale"
    if evidence.bridge_read_after_utc > now or now - capture_lower > timedelta(
        seconds=policy.max_quote_age_seconds
    ):
        return "Capture observation stale or future dated"
    tick_utc = tick_utc_of(evidence, policy)
    tick_upper = evidence.terminal_capture_utc or evidence.host_observed_after_utc
    if (tick_upper is None or tick_utc > tick_upper or tick_utc > now
            or (evidence.terminal_capture_utc is None and tick_utc < capture_lower)
            or now - tick_utc > timedelta(
        seconds=policy.max_quote_age_seconds
    )):
        return "Broker tick stale or future dated"
    bar_utc = (
        evidence.closed_open_server - timedelta(seconds=policy.broker_utc_offset_seconds)
    ).replace(tzinfo=UTC)
    step = period(policy.timeframe)
    if bar_utc + step > now or now - (bar_utc + step) > timedelta(
        seconds=policy.max_bar_age_seconds
    ):
        return "Broker candle stale or incomplete"
    return None


def broker_evidence_status(
    evidence: BrokerEvidence | None, policy: ApprovedPolicy | None, now: datetime
) -> str:
    if evidence is None or policy is None or broker_freshness(evidence, policy, now):
        return "UNVERIFIED"
    bar_utc = (
        evidence.closed_open_server - timedelta(seconds=policy.broker_utc_offset_seconds)
    ).replace(tzinfo=UTC)
    return ("BROKER_EVIDENCE_VALID" if bar_utc == completed_bar(now, policy.timeframe)
            else "UNVERIFIED")


def reference_freshness(
    generated_at: datetime, open_utc: datetime, policy: ApprovedPolicy, now: datetime
) -> str | None:
    if open_utc != completed_bar(now, policy.timeframe):
        return f"Reference is not the latest completed {policy.timeframe} candle"
    if generated_at > now or now - generated_at > timedelta(
        seconds=policy.max_reference_age_seconds
    ):
        return "Canonical decision expired or future dated"
    step = period(policy.timeframe)
    if open_utc + step > now or now - (open_utc + step) > timedelta(
        seconds=policy.max_reference_age_seconds
    ):
        return "Reference candle stale or incomplete"
    return None


def tick_utc_of(evidence: BrokerEvidence, policy: ApprovedPolicy) -> datetime:
    """The quote's own UTC instant, at the finest precision the evidence allows.

    One derivation, used by both freshness gates, so the two can never drift
    apart about what "the quote's time" means.
    """
    tick_server = evidence.tick_time_server
    try:
        tick_seconds, tick_milliseconds = divmod(evidence.tick_time_msc_raw, 1000)
        precise_tick = datetime.fromtimestamp(tick_seconds, UTC).replace(
            tzinfo=None, microsecond=tick_milliseconds * 1000
        )
        if precise_tick.replace(microsecond=0) == tick_server:
            tick_server = precise_tick
    except (OverflowError, OSError, ValueError):
        pass
    return (tick_server - timedelta(seconds=policy.broker_utc_offset_seconds)).replace(tzinfo=UTC)


def capture_observed_at(evidence: BrokerEvidence) -> datetime | None:
    """The tightest lower bound on when this capture was taken, or `None`.

    `None` means the capture is unbound, which is never treated as fresh.
    """
    if evidence.terminal_capture_utc is not None:
        return evidence.terminal_capture_utc
    if evidence.host_observed_before_utc and evidence.capture_after_utc:
        return max(evidence.host_observed_before_utc, evidence.capture_after_utc)
    return None


def quote_age_stale(
    evidence: BrokerEvidence, policy: ApprovedPolicy, now: datetime
) -> str | None:
    """Is the tradable quote too old to act on **now**? Execution-time only.

    This is deliberately not the same question as whether the capture was valid
    when it was taken. A completed candle stays a true record of its interval
    however long the comparison afterwards takes, so verification is judged at
    capture time; a bid/ask is only worth acting on while it is current, so it
    is judged here, against the clock of whoever is about to act.

    Fail-closed: an unbound capture is stale, and the same approved
    `max_quote_age_seconds` governs both the capture and the tick.
    """
    utc(now)
    observed = capture_observed_at(evidence)
    if observed is None:
        return UNBOUND_CAPTURE_REASON
    limit = timedelta(seconds=policy.max_quote_age_seconds)
    if now - observed > limit:
        return "Capture observation stale or future dated"
    if now - tick_utc_of(evidence, policy) > limit:
        return "Broker tick stale or future dated"
    return None


def quote_eligibility(
    evidence: BrokerEvidence, entry: Decimal | None, policy: ApprovedPolicy, *, now: datetime
) -> str:
    """Whether this quote may back an alert or an entry, judged at `now`.

    `now` is keyword-only and required on purpose: eligibility is meaningless
    without the clock it is judged against, so a caller cannot omit it and
    silently inherit the capture's own moment.
    """
    if evidence.chart_price_basis != policy.chart_price_basis:
        return "UNAPPROVED"
    if evidence.terminal_capture_utc is None and not (
        evidence.host_observed_before_utc and policy.host_clock_proof_id
    ):
        return "UNVERIFIED"
    if (
        not policy.quote_policy_id
        or policy.max_quote_entry_delta is None
        or policy.max_spread is None
    ):
        return "UNAPPROVED"
    if quote_age_stale(evidence, policy, now):
        # The candle comparison may well be VERIFIED — that is about the
        # completed interval. This quote is still too old to act on.
        return "STALE"
    if entry is None or not entry.is_finite() or entry <= 0:
        return "MISMATCH"
    if (
        abs(evidence.bid - entry) > policy.max_quote_entry_delta
        or abs(evidence.ask - entry) > policy.max_quote_entry_delta
        or evidence.ask - evidence.bid > policy.max_spread
    ):
        return "MISMATCH"
    return "ELIGIBLE"


BROKER_ONLY_SOURCE = "MT5_BROKER"
BROKER_CANDLE_DISAGREES = "Decision candle differs from the captured completed candle"
BROKER_ONLY_PASSED = "Approved broker-only candle validation passed"
#: The verdicts that let **monitoring** run: start a session, record a cycle and
#: count that cycle as observed rather than as a gap. This is deliberately not a
#: synonym for execution eligibility. Every alert, quote, reservation and order
#: gate keeps comparing against the literal `"VERIFIED"`, so a broker-only
#: verdict can monitor and can never reserve an alert, trade or become
#: `trade_eligible`. (The platform may record a separate, opt-in, monitoring-only
#: `BROKER_SIGNAL_OBSERVED`; it passes none of these gates and opens none.) Widening this tuple at one of those gates would promote
#: broker-only evidence to execution evidence, which no approval covers.
MONITORING_VERIFIED = ("VERIFIED", "BROKER_VERIFIED")


def verify_broker_only(
    evidence: BrokerEvidence | None,
    analysis: CrossAssetAnalysis | None,
    candle: CrossAssetCandle | None,
    policy: ApprovedPolicy | None,
    now: datetime,
    *,
    capture_checked_at: datetime | None = None,
) -> tuple[str, str, dict]:
    """Validate one capture against the decision taken from the broker's own bars.

    This is deliberately **not** `compare`, and its verdict is deliberately not
    `VERIFIED`. `VERIFIED` means a second, independent source corroborated the
    broker; nothing here corroborates anything, so the strongest honest verdict
    is `BROKER_VERIFIED` -- the capture is valid, in scope, fresh, on its
    boundary, and the decision was taken from that very candle.

    Every broker-side gate `compare` applies is applied here, in the same order
    and from the same helpers. What is dropped is only the reference half.
    """
    utc(now)
    capture_checked_at = utc(capture_checked_at) if capture_checked_at else now
    if evidence is None or analysis is None or candle is None:
        return "UNAVAILABLE", "Missing broker candle or decision", {}
    details: dict = {
        "broker": broker_details(evidence),
        "decision_source": {
            "provider": analysis.provider,
            "symbol": analysis.instrument,
            "timeframe": candle.timeframe,
            "price_basis": evidence.chart_price_basis,
            "open_utc": candle.open_time.isoformat(),
            "ohlc": {name: str(getattr(candle, name))
                     for name in ("open", "high", "low", "close")},
        },
        "reference_status": "NOT_COMPARED",
    }
    if policy is None:
        return (
            "UNAVAILABLE",
            "UTC/DST, source rights, freshness and price policy unapproved",
            details,
        )
    if (evidence.server, evidence.symbol, evidence.timeframe) != (
        policy.server, policy.symbol, policy.timeframe
    ):
        return "MISMATCH", SCOPE_MISMATCH, details
    if evidence.chart_price_basis != policy.chart_price_basis:
        return (
            "UNAVAILABLE",
            "Broker candle price basis missing or differs from approved policy",
            details,
        )
    if evidence.terminal_capture_utc is None and not (
        evidence.host_observed_before_utc and policy.host_clock_proof_id
    ):
        return "UNAVAILABLE", "Host clock or terminal observation unapproved", details
    if not policy.valid_from_utc <= now <= policy.valid_until_utc:
        return "UNAVAILABLE", "Broker approval window inactive", details
    if (
        analysis.instrument != policy.instrument
        or analysis.timeframe != policy.timeframe
        or analysis.provider != BROKER_ONLY_SOURCE
    ):
        # A decision taken from a vendor feed is never reported as a
        # broker-only one, and vice versa.
        return "MISMATCH", "Wrong final decision source", details
    if (
        candle.provider.value != BROKER_ONLY_SOURCE
        or candle.instrument != policy.instrument
        or candle.timeframe != policy.timeframe
        or not candle.is_closed
    ):
        return "MISMATCH", "Wrong decision candle identity", details
    offset = timedelta(seconds=policy.broker_utc_offset_seconds)
    bar_utc = (evidence.closed_open_server - offset).replace(tzinfo=UTC)
    details["broker"]["closed_open_utc"] = bar_utc.isoformat()
    broker_stale = (
        "Capture check is future dated" if capture_checked_at > now
        else broker_freshness(evidence, policy, capture_checked_at)
    )
    if broker_stale:
        state = "UNAVAILABLE" if broker_stale in UNAVAILABLE_BROKER_REASONS else "STALE"
        return state, broker_stale, details
    if (
        candle.open_time != bar_utc
        or analysis.latest_observation != candle.open_time.isoformat().replace("+00:00", "Z")
    ):
        return "MISMATCH", "Completed candle interval differs", details
    if any(
        getattr(evidence, name) != getattr(candle, name)
        for name in ("open", "high", "low", "close")
    ):
        # Both sides come from the same terminal, so they agree exactly or
        # the journal's history is not the candle this capture attests.
        return "MISMATCH", BROKER_CANDLE_DISAGREES, details
    details["broker_evidence_status"] = "BROKER_EVIDENCE_VALID"
    return "BROKER_VERIFIED", BROKER_ONLY_PASSED, details


def broker_details(evidence: BrokerEvidence) -> dict:
    """Everything a verdict says about the capture itself. One copy."""
    return {
        "server": evidence.server,
        "symbol": evidence.symbol,
        "timeframe": evidence.timeframe,
        "chart_price_basis": evidence.chart_price_basis,
        "bid": str(evidence.bid),
        "ask": str(evidence.ask),
        "ohlc": {name: str(getattr(evidence, name))
                 for name in ("open", "high", "low", "close")},
        "closed_open_server": evidence.closed_open_server.isoformat(),
        "running_open_server": evidence.running_open_server.isoformat(),
        "session_gap": evidence.session_gap,
        "capture_after_utc": evidence.capture_after_utc.isoformat()
        if evidence.capture_after_utc else None,
        "bridge_read_at_utc": evidence.bridge_read_after_utc.isoformat(),
        "file_modified_utc": evidence.file_modified_utc.isoformat(),
        "terminal_capture_utc": evidence.terminal_capture_utc.isoformat()
        if evidence.terminal_capture_utc else None,
        "host_observed_before_utc": evidence.host_observed_before_utc.isoformat()
        if evidence.host_observed_before_utc else None,
        "host_observed_after_utc": evidence.host_observed_after_utc.isoformat()
        if evidence.host_observed_after_utc else None,
    }


def compare(
    evidence: BrokerEvidence | None,
    analysis: CrossAssetAnalysis | None,
    reference: CrossAssetCandle | None,
    policy: ApprovedPolicy | None,
    now: datetime,
    *,
    capture_checked_at: datetime | None = None,
) -> tuple[str, str, dict]:
    """Pure fail-closed comparison. No policy is inferred from data."""
    utc(now)
    capture_checked_at = utc(capture_checked_at) if capture_checked_at else now
    if evidence is None or analysis is None or reference is None:
        return "UNAVAILABLE", "Missing broker or canonical evidence", {}
    details = {
        "broker": broker_details(evidence),
        "reference": {
            "provider": analysis.provider,
            "symbol": analysis.instrument,
            "timeframe": reference.timeframe,
            "price_basis": (
                policy.reference_price_basis
                if policy is not None and policy.reference_price_basis
                else "UNSPECIFIED"
            ),
            "open_utc": reference.open_time.isoformat(),
            "close": str(reference.close),
            "ohlc": {name: str(getattr(reference, name))
                     for name in ("open", "high", "low", "close")},
        },
    }
    if policy is None:
        return (
            "UNAVAILABLE",
            "UTC/DST, source rights, freshness and price policy unapproved",
            details,
        )
    if (evidence.server, evidence.symbol, evidence.timeframe) != (
        policy.server, policy.symbol, policy.timeframe
    ):
        # Previously the engine pinned the Monex literals and never checked
        # the capture against the approval at all. Binding the two is both
        # broker-agnostic and strictly stricter.
        return "MISMATCH", SCOPE_MISMATCH, details
    if policy.reference_price_basis is None:
        # Not a disagreement about price: there is no stated basis to compare
        # against, so `max_price_delta` would be absorbing an unknown
        # systematic offset as well as ordinary venue difference.
        return (
            "UNAVAILABLE",
            REFERENCE_BASIS_UNDECLARED,
            details,
        )
    if policy.reference_price_basis != evidence.chart_price_basis:
        # Bid against mid differs by about half the spread at every point of
        # the bar. That is a basis difference, not a price difference, and
        # widening the tolerance would hide it rather than resolve it.
        return (
            "UNAVAILABLE",
            REFERENCE_BASIS_INCOMPATIBLE,
            details,
        )
    if evidence.terminal_capture_utc is None and not (
        evidence.host_observed_before_utc and policy.host_clock_proof_id
    ):
        return "UNAVAILABLE", "Host clock or terminal observation unapproved", details
    if not policy.valid_from_utc <= now <= policy.valid_until_utc:
        return "UNAVAILABLE", "Broker approval window inactive", details
    reference_stale = reference_freshness(analysis.generated_at, reference.open_time, policy, now)
    if reference_stale:
        return "STALE", reference_stale, details
    if (
        analysis.instrument != policy.instrument
        or analysis.timeframe != policy.timeframe
        or analysis.provider != "TWELVE_DATA"
    ):
        return "MISMATCH", "Wrong final decision source", details
    if (
        reference.provider.value != "TWELVE_DATA"
        or reference.instrument != policy.instrument
        or reference.timeframe != policy.timeframe
        or not reference.is_closed
    ):
        return "MISMATCH", "Wrong reference candle identity", details
    offset = timedelta(seconds=policy.broker_utc_offset_seconds)
    bar_utc = (evidence.closed_open_server - offset).replace(tzinfo=UTC)
    details["broker"]["closed_open_utc"] = bar_utc.isoformat()
    broker_stale = (
        "Capture check is future dated" if capture_checked_at > now
        else broker_freshness(evidence, policy, capture_checked_at)
    )
    if broker_stale:
        state = "UNAVAILABLE" if broker_stale in UNAVAILABLE_BROKER_REASONS else "STALE"
        return state, broker_stale, details
    if (
        reference.open_time != bar_utc
        or analysis.latest_observation != reference.open_time.isoformat().replace("+00:00", "Z")
    ):
        return "MISMATCH", "Completed candle interval differs", details
    details["broker_evidence_status"] = "BROKER_EVIDENCE_VALID"
    signed_differences = {
        name: getattr(evidence, name) - getattr(reference, name)
        for name in ("open", "high", "low", "close")
    }
    differences = {key: abs(value) for key, value in signed_differences.items()}
    details["price_differences"] = {key: str(value) for key, value in differences.items()}
    details["signed_price_differences"] = {
        key: str(value) for key, value in signed_differences.items()
    }
    if any(value > policy.max_price_delta for value in differences.values()):
        details["reference_status"] = "REFERENCE_MISMATCH"
        return "MISMATCH", "Broker/reference price difference exceeds approved bound", details
    details["reference_status"] = "REFERENCE_AGREEMENT"
    return "VERIFIED", f"Approved {policy.timeframe} broker comparison passed", details


class Journal:
    """One journal per monitored timeframe.

    Every piece of runtime state — watermark, claim, session, consent, view,
    evidence, alert ledger and cooldown — lives in this file, so giving each
    timeframe its own file is what keeps M15 and H1 from ever suppressing,
    unblocking or deduplicating each other. The file records the timeframe it
    belongs to and refuses to open as any other.
    """

    def __init__(self, path: Path, timeframe: str = "M15"):
        period(timeframe)
        self.path = path
        self.timeframe = timeframe
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                raise ValueError("unsafe local journal")
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        with self.open() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS evidence (
                    id INTEGER PRIMARY KEY, nonce TEXT UNIQUE NOT NULL,
                    digest TEXT UNIQUE NOT NULL, captured TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS alerts (
                    event_key TEXT PRIMARY KEY, bar_key TEXT UNIQUE NOT NULL,
                    policy_id TEXT NOT NULL, policy_fingerprint TEXT NOT NULL,
                    created TEXT NOT NULL, expires TEXT NOT NULL,
                    payload TEXT NOT NULL, broker_payload TEXT NOT NULL, delivery TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS candles (
                    bar_open_server TEXT PRIMARY KEY, recorded TEXT NOT NULL,
                    open TEXT NOT NULL, high TEXT NOT NULL,
                    low TEXT NOT NULL, close TEXT NOT NULL,
                    origin TEXT NOT NULL DEFAULT 'CAPTURE');
                CREATE TABLE IF NOT EXISTS cycles (
                    id INTEGER PRIMARY KEY, bar_open TEXT NOT NULL, recorded TEXT NOT NULL,
                    verification TEXT NOT NULL, reason TEXT NOT NULL, direction TEXT NOT NULL,
                    alert TEXT NOT NULL, session TEXT NOT NULL);
            """)
            # A journal written before candle provenance existed has the
            # table without the column. Everything already in it came from a
            # live capture, which is exactly the column's default.
            if "origin" not in {
                row[1] for row in db.execute("PRAGMA table_info(candles)").fetchall()
            }:
                db.execute(
                    "ALTER TABLE candles ADD COLUMN origin TEXT NOT NULL DEFAULT 'CAPTURE'"
                )
            db.execute("BEGIN IMMEDIATE")
            held = db.execute("SELECT value FROM state WHERE key='timeframe'").fetchone()
            if held is None:
                # A journal from before timeframes existed is an M15 journal, so
                # only an empty file may be adopted as any other timeframe.
                used = db.execute(
                    "SELECT 1 FROM state UNION ALL SELECT 1 FROM evidence "
                    "UNION ALL SELECT 1 FROM alerts UNION ALL SELECT 1 FROM cycles LIMIT 1"
                ).fetchone()
                if used is not None and timeframe != "M15":
                    raise ValueError("journal belongs to another timeframe")
                db.execute("INSERT INTO state VALUES ('timeframe', ?)", (timeframe,))
            elif held[0] != timeframe:
                raise ValueError("journal belongs to another timeframe")

    def open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA busy_timeout=5000")
        return db

    def set_running(
        self, running: bool, now: datetime | None = None, gap_seconds: int | None = None
    ) -> None:
        value = "0"
        if running:
            if now is None or gap_seconds is None or gap_seconds <= 0:
                raise ValueError("approved monitor gap required")
            value = json.dumps(
                {
                    "run_id": RUN_ID,
                    "started_at_utc": utc(now).isoformat(),
                    "deadline_utc": (utc(now) + timedelta(seconds=gap_seconds)).isoformat(),
                }
            )
        with self.open() as db:
            db.execute("INSERT OR REPLACE INTO state VALUES ('running', ?)", (value,))
            if not running:
                self._cancel_pending(db)

    def refresh_running(self, now: datetime, gap_seconds: int, captured_at: datetime) -> bool:
        if gap_seconds <= 0:
            return False
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT value FROM state WHERE key='running'").fetchone()
            started = session_started(row[0] if row else None, now)
            if started is None or captured_at < started:
                return False
            db.execute(
                "INSERT OR REPLACE INTO state VALUES ('running', ?)",
                (
                    json.dumps(
                        {
                            "run_id": RUN_ID,
                            "started_at_utc": started.isoformat(),
                            "deadline_utc": (utc(now) + timedelta(seconds=gap_seconds)).isoformat(),
                        }
                    ),
                ),
            )
        return True

    def running(self, now: datetime | None = None) -> bool:
        with self.open() as db:
            row = db.execute("SELECT value FROM state WHERE key='running'").fetchone()
        return active_session(row[0] if row else None, now or datetime.now(UTC))

    def issue_challenge(self, now: datetime) -> str:
        """One outstanding challenge per process. A restart invalidates it."""
        challenge = secrets.token_hex(16)
        state = json.dumps(
            {"run_id": RUN_ID, "challenge": challenge, "issued_at_utc": utc(now).isoformat()}
        )
        with self.open() as db:
            db.execute("INSERT OR REPLACE INTO state VALUES ('capture_challenge', ?)", (state,))
        return challenge

    def consume_challenge(self, presented: str | None) -> tuple[bool, datetime | None]:
        """Single use. Returns whether to accept and the issuance time proved.

        An unsolicited challenge, a wrong one, a reused one and a missing one
        while a challenge is outstanding are all refused. With nothing
        outstanding and nothing presented the caller proceeds unbound, exactly
        as before this binding existed.
        """
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT value FROM state WHERE key='capture_challenge'"
            ).fetchone()
            if row is None:
                return (presented is None, None)
            try:
                state = json.loads(row[0])
                issued = utc(datetime.fromisoformat(state["issued_at_utc"]))
                expected = state["challenge"]
                run_id = state["run_id"]
            except (ValueError, TypeError, KeyError):
                db.execute("DELETE FROM state WHERE key='capture_challenge'")
                return (False, None)
            if (
                run_id != RUN_ID
                or presented is None
                or not hmac.compare_digest(presented, expected)
            ):
                db.execute("DELETE FROM state WHERE key='capture_challenge'")
                return (False, None)
            db.execute("DELETE FROM state WHERE key='capture_challenge'")
        return (True, issued)

    def set_consent(self, enabled: bool) -> None:
        with self.open() as db:
            db.execute(
                "INSERT OR REPLACE INTO state VALUES ('consent', ?)", ("1" if enabled else "0",)
            )
            if not enabled:
                self._cancel_pending(db)

    @classmethod
    def _cancel_pending(cls, db: sqlite3.Connection) -> None:
        """Every path that ends a session must cancel alerts the same way.

        Stop, a revoked consent and an invalidated source all mean the owner
        no longer stands behind a reserved alert, so each one also takes back
        a handoff that is still waiting in the terminal folder.
        """
        db.execute("UPDATE alerts SET delivery='CANCELLED' WHERE delivery='DISABLED'")
        cls._withdraw_export(db)

    @staticmethod
    def _withdraw_export(db: sqlite3.Connection) -> None:
        """Take back a handoff the owner exported but has not sent yet.

        Cancelling only the journal row would leave the file sitting in the
        terminal folder, where the manual sender would still find it. A file
        the sender already consumed cannot be recalled, and this does not
        pretend otherwise; a file that is still there and will not go is
        recorded, because a silent failure reads exactly like a withdrawal
        that worked.
        """
        row = db.execute("SELECT value FROM state WHERE key='last_export'").fetchone()
        if row is None:
            return
        db.execute("DELETE FROM state WHERE key='last_export'")
        try:
            state = json.loads(row[0])
            path = Path(state["path"])
            event_key = state["event_key"]
        except (ValueError, TypeError, KeyError):
            # Without the path there is no way to reach the file; say so.
            db.execute(
                "INSERT OR REPLACE INTO state VALUES ('withdraw_failure', ?)",
                ("handoff record unreadable: delete the alert file in the terminal folder",),
            )
            return
        db.execute(
            "UPDATE alerts SET delivery='CANCELLED' WHERE event_key=? AND delivery='EXPORTED'",
            (event_key,),
        )
        try:
            path.unlink()
        except FileNotFoundError:
            pass  # The sender consumed it first: nothing is left to take back.
        except OSError as failure:
            db.execute(
                "INSERT OR REPLACE INTO state VALUES ('withdraw_failure', ?)",
                (f"{path}: {failure.strerror or failure.__class__.__name__}",),
            )
            return
        db.execute("DELETE FROM state WHERE key='withdraw_failure'")

    def withdrawal_failure(self) -> str | None:
        """An exported handoff the journal could not take back, if any."""
        with self.open() as db:
            row = db.execute("SELECT value FROM state WHERE key='withdraw_failure'").fetchone()
        return row[0] if row else None

    def consent(self) -> bool:
        with self.open() as db:
            row = db.execute("SELECT value FROM state WHERE key='consent'").fetchone()
        return row is not None and row[0] == "1"

    def device_bound(self) -> bool:
        with self.open() as db:
            return self._device_bound(db)

    @staticmethod
    def _device_bound(db: sqlite3.Connection) -> bool:
        row = db.execute("SELECT value FROM state WHERE key='device_binding'").fetchone()
        if row is None:
            return False
        try:
            binding = json.loads(row[0])
            return (
                isinstance(binding.get("fingerprint"), str)
                and len(binding["fingerprint"]) == 64
                and utc(datetime.fromisoformat(binding["confirmed_at_utc"])) <= datetime.now(UTC)
            )
        except (ValueError, KeyError, TypeError):
            return False

    def record_owner_attested_binding(self, fingerprint: str, confirmed_at_utc: datetime) -> None:
        if len(fingerprint) != 64 or any(c not in "0123456789abcdef" for c in fingerprint):
            raise ValueError("invalid binding fingerprint")
        utc(confirmed_at_utc)
        binding = json.dumps(
            {"fingerprint": fingerprint, "confirmed_at_utc": confirmed_at_utc.isoformat()}
        )
        with self.open() as db:
            db.execute("INSERT OR REPLACE INTO state VALUES ('device_binding', ?)", (binding,))

    def save_view(self, view: dict) -> None:
        with self.open() as db:
            db.execute("INSERT OR REPLACE INTO state VALUES ('last_view', ?)", (json.dumps(view),))

    def clear_view(self) -> None:
        with self.open() as db:
            db.execute(
                "DELETE FROM state WHERE key IN ('last_view','last_analysis')"
            )

    def cancel_pending(self) -> None:
        with self.open() as db:
            db.execute("UPDATE alerts SET delivery='CANCELLED' WHERE delivery='DISABLED'")

    def last_view(self) -> dict | None:
        with self.open() as db:
            row = db.execute("SELECT value FROM state WHERE key='last_view'").fetchone()
        return json.loads(row[0]) if row else None

    def scope_conflict_for(self, server: str, symbol: str, timeframe: str) -> str | None:
        """Why this (server, symbol, timeframe) does not belong to this journal."""
        if timeframe != self.timeframe:
            return "evidence timeframe differs from the journal"
        with self.open() as db:
            held = db.execute("SELECT value FROM state WHERE key='scope'").fetchone()
        if held is not None and held[0] != f"{server}\x1f{symbol}":
            return "evidence names a broker or symbol outside this journal"
        return None

    def scope_conflict(self, evidence: BrokerEvidence) -> str | None:
        """Why this capture does not belong to this journal, if it does not.

        The journal adopts the (server, symbol) of its first capture and
        refuses every other one afterwards, the same way it already adopts its
        timeframe. That keeps the ingest path closed to a foreign terminal
        without naming any broker in the engine, and without needing a policy
        -- capture-only runs deliberately have none.
        """
        return self.scope_conflict_for(
            evidence.server, evidence.symbol, evidence.timeframe
        )

    def ingest(self, evidence: BrokerEvidence) -> bool:
        if self.scope_conflict(evidence):
            return False
        payload = evidence.model_dump_json()
        digest = hashlib.sha256(payload.encode()).hexdigest()
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            # Legacy SQLite column `captured` stores bridge read time, never MT5 capture UTC.
            previous = db.execute(
                "SELECT captured,payload FROM evidence ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if previous:
                try:
                    prior = json.loads(previous[1])
                    prior_tick = datetime.fromisoformat(prior["tick_time_server"])
                except (ValueError, KeyError, TypeError):
                    return False
                if (
                    evidence.bridge_read_after_utc.isoformat() <= previous[0]
                    or evidence.tick_time_server <= prior_tick
                    or evidence.tick_time_msc_raw <= prior.get("tick_time_msc_raw", 0)
                    or evidence.snapshot_sha256 == prior.get("snapshot_sha256")
                ):
                    return False
            try:
                db.execute(
                    "INSERT INTO evidence (nonce,digest,captured,payload) VALUES (?,?,?,?)",
                    (evidence.nonce, digest, evidence.bridge_read_after_utc.isoformat(), payload),
                )
            except sqlite3.IntegrityError:
                return False
            db.execute(
                "DELETE FROM evidence WHERE id NOT IN "
                "(SELECT id FROM evidence ORDER BY id DESC LIMIT 100)"
            )
            db.execute("INSERT OR REPLACE INTO state VALUES ('source_invalid', '0')")
            db.execute(
                "INSERT OR IGNORE INTO state VALUES ('scope', ?)", (_scope_of(evidence),)
            )
            # The completed bar this capture carries. `INSERT OR IGNORE` keeps
            # the first reading of a bar: every later capture within the same
            # bar reports the same closed candle, and a changed one would be
            # the broker revising history, which is not adopted silently.
            # A live capture always wins: it is challenge-bound and witnessed,
            # where a bootstrapped bar is only attested. `INSERT OR REPLACE`
            # would lose the first live reading of a bar, so the upgrade from
            # BOOTSTRAP to CAPTURE is written explicitly and only that way.
            row = (evidence.closed_open_server.isoformat(),
                   evidence.bridge_read_after_utc.isoformat(),
                   str(evidence.open), str(evidence.high),
                   str(evidence.low), str(evidence.close))
            db.execute(
                "INSERT OR IGNORE INTO candles "
                "(bar_open_server,recorded,open,high,low,close,origin) "
                "VALUES (?,?,?,?,?,?,'CAPTURE')",
                row,
            )
            db.execute(
                "UPDATE candles SET recorded=?,open=?,high=?,low=?,close=?,origin='CAPTURE' "
                "WHERE bar_open_server=? AND origin='BOOTSTRAP'",
                (*row[1:], row[0]),
            )
            db.execute(
                "DELETE FROM candles WHERE bar_open_server NOT IN "
                "(SELECT bar_open_server FROM candles ORDER BY bar_open_server DESC LIMIT ?)",
                (BROKER_CANDLE_HISTORY,),
            )
        return True

    def ingest_history(self, bars, *, now: datetime) -> int:
        """Write bootstrapped bars, never over a bar captured live.

        One transaction: either the whole import lands or none of it does. A
        bar this journal already holds is left exactly as it is, whatever its
        provenance -- re-importing an overlapping export changes nothing, so
        the operation is safe to repeat.
        """
        stamp = utc(now).isoformat()
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            before = db.execute("SELECT COUNT(*) FROM candles").fetchone()[0]
            db.executemany(
                "INSERT OR IGNORE INTO candles "
                "(bar_open_server,recorded,open,high,low,close,origin) "
                "VALUES (?,?,?,?,?,?,'BOOTSTRAP')",
                [(bar.bar_open_server.isoformat(), stamp, str(bar.open),
                  str(bar.high), str(bar.low), str(bar.close)) for bar in bars],
            )
            db.execute(
                "DELETE FROM candles WHERE bar_open_server NOT IN "
                "(SELECT bar_open_server FROM candles ORDER BY bar_open_server DESC LIMIT ?)",
                (BROKER_CANDLE_HISTORY,),
            )
            after = db.execute("SELECT COUNT(*) FROM candles").fetchone()[0]
        return max(0, after - before)

    def candle_provenance(self) -> dict[str, int]:
        """How many held bars were captured live, and how many bootstrapped.

        A broker-only decision reads a series, and part of that series may be
        history the owner attested rather than this engine witnessed. The
        owner is told so, every time, rather than having to go and look.
        """
        with self.open() as db:
            rows = db.execute(
                "SELECT origin,COUNT(*) FROM candles GROUP BY origin"
            ).fetchall()
        held = {"CAPTURE": 0, "BOOTSTRAP": 0}
        for origin, count in rows:
            held[origin] = count
        return held

    def closed_candles(self, limit: int = BROKER_CANDLE_HISTORY) -> list[dict]:
        """The completed broker bars this journal has seen, oldest first.

        Server time, exactly as the terminal reported it: converting to UTC
        needs the approved offset, which the journal deliberately does not
        hold.
        """
        with self.open() as db:
            if db.execute("SELECT value FROM state WHERE key='source_invalid'").fetchone() == (
                "1",
            ):
                return []
            rows = db.execute(
                "SELECT bar_open_server,open,high,low,close,origin FROM candles "
                "ORDER BY bar_open_server DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {"bar_open_server": datetime.fromisoformat(row[0]),
             "open": Decimal(row[1]), "high": Decimal(row[2]),
             "low": Decimal(row[3]), "close": Decimal(row[4]),
             "origin": row[5]}
            for row in reversed(rows)
        ]

    def invalidate_source(self) -> None:
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR REPLACE INTO state VALUES ('source_invalid', '1')")
            db.execute("INSERT OR REPLACE INTO state VALUES ('running', '0')")
            db.execute(
                "DELETE FROM state WHERE key IN ('last_view','last_analysis')"
            )
            self._cancel_pending(db)

    def source_invalid(self) -> bool:
        with self.open() as db:
            row = db.execute("SELECT value FROM state WHERE key='source_invalid'").fetchone()
        return row == ("1",)

    def latest(self) -> BrokerEvidence | None:
        with self.open() as db:
            invalid = db.execute("SELECT value FROM state WHERE key='source_invalid'").fetchone()
            if invalid == ("1",):
                return None
            row = db.execute("SELECT payload FROM evidence ORDER BY id DESC LIMIT 1").fetchone()
        try:
            return BrokerEvidence.model_validate_json(row[0]) if row else None
        except ValidationError:
            return None

    def cycle_history(self, limit: int = CYCLE_VIEW_LIMIT) -> list[dict]:
        """The most recent audit rows, newest first, for the status view."""
        with self.open() as db:
            rows = db.execute(
                "SELECT bar_open,recorded,verification,reason,direction,alert,session "
                "FROM cycles ORDER BY id DESC LIMIT ?",
                (max(0, min(limit, CYCLE_HISTORY_LIMIT)),),
            ).fetchall()
        return [
            {
                "bar_open_utc": row[0],
                "recorded_utc": row[1],
                "verification": row[2],
                "reason": row[3],
                "direction": row[4],
                "alert": row[5],
                "session": row[6],
            }
            for row in rows
        ]

    def save_checked(self, view: dict, analysis: CrossAssetAnalysis) -> None:
        """Store a completed check's view and its canonical decision as one unit.

        Both rows are written in one transaction and the decision carries the
        binding of the view it came from, so a reader can never pair an older
        decision with a newer view, nor see one of the two half-written.
        """
        payload = json.dumps(
            {"binding": view_binding(view), "analysis": analysis.model_dump_json()}
        )
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR REPLACE INTO state VALUES ('last_view', ?)", (json.dumps(view),))
            db.execute("INSERT OR REPLACE INTO state VALUES ('last_analysis', ?)", (payload,))

    def last_analysis(self) -> CrossAssetAnalysis | None:
        """The decision of the current view, or nothing at all.

        View and decision are read in one transaction and the binding must
        match, so a decision left over from an earlier check — or one whose
        view has since been invalidated — is never reservable.
        """
        with self.open() as db:
            db.execute("BEGIN")
            return self._bound_analysis(db)

    @classmethod
    def _bound_analysis(cls, db: sqlite3.Connection) -> CrossAssetAnalysis | None:
        """The decision of the view that is current in this transaction."""
        view = cls._stored_view(db)
        row = db.execute("SELECT value FROM state WHERE key='last_analysis'").fetchone()
        if row is None or view is None:
            return None
        try:
            stored = json.loads(row[0])
            if stored.get("binding") != view_binding(view):
                return None
            return CrossAssetAnalysis.model_validate_json(stored["analysis"])
        except (ValidationError, ValueError, TypeError, KeyError, AttributeError):
            return None

    @staticmethod
    def _stored_view(db: sqlite3.Connection) -> dict | None:
        row = db.execute("SELECT value FROM state WHERE key='last_view'").fetchone()
        try:
            return json.loads(row[0]) if row else None
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _latest_evidence(db: sqlite3.Connection) -> BrokerEvidence | None:
        invalid = db.execute("SELECT value FROM state WHERE key='source_invalid'").fetchone()
        if invalid == ("1",):
            return None
        row = db.execute("SELECT payload FROM evidence ORDER BY id DESC LIMIT 1").fetchone()
        try:
            return BrokerEvidence.model_validate_json(row[0]) if row else None
        except ValidationError:
            return None

    def finalize_cycle(
        self,
        row_id: int,
        verification: str,
        reason: str,
        direction: str,
        *,
        policy: ApprovedPolicy | None,
        bar_open: datetime,
        now: datetime,
    ) -> tuple[bool, str]:
        """Record this cycle's verdict and, if every gate allows, its alert.

        One transaction, so there is no window in which a reservation exists
        without the cycle that claims it: a crash, a takeover or a restart in
        the middle rolls both back, leaving the row `CLAIMED` for the next
        claim to mark `INTERRUPTED` and no reservable or exportable alert.

        The reservation is revalidated here, against the state this
        transaction sees: the claim must still be ours, the current view must
        still be the VERIFIED one this candle was judged on, its decision must
        still be bound to it, the evidence must still be the one it verified,
        and the policy must still be the one it was verified under. MVP 1's own
        gates then decide, at this moment, whether an alert may exist.

        Returns `(resolved, alert state)`.
        """
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self._holds_claim(db, row_id):
                return False, "NONE"
            alert = self._cycle_alert(db, verification, direction, policy, bar_open, now)
            self._record_verdict(db, row_id, verification, reason, direction, alert)
        return True, alert

    def _cycle_alert(
        self,
        db: sqlite3.Connection,
        verification: str,
        direction: str,
        policy: ApprovedPolicy | None,
        bar_open: datetime,
        now: datetime,
    ) -> str:
        if direction not in ("BUY", "SELL"):
            return "NONE"
        if verification != "VERIFIED" or policy is None:
            return "SUPPRESSED"
        view = self._stored_view(db)
        analysis = self._bound_analysis(db)
        evidence = self._latest_evidence(db)
        if (
            view is None
            or analysis is None
            or evidence is None
            # The same check, start to finish: this candle's verdict came from
            # a VERIFIED view, and that is still the view, decision, evidence
            # and policy in force now.
            or view.get("verification") != "VERIFIED"
            or view.get("evidence_nonce") != evidence.nonce
            or view.get("policy_fingerprint") != policy_fingerprint(policy)
            or analysis.direction.value != direction
            or analysis.latest_observation != bar_open.isoformat().replace("+00:00", "Z")
            or not self._reservable(analysis, evidence, policy, now)
            # An unapproved monitor is silence, not a refused duplicate: no
            # device binding, no consent or no live session suppresses.
            or not self._device_bound(db)
            or self._state(db, "consent") != "1"
            or session_started(self._state(db, "running"), now) is None
        ):
            return "SUPPRESSED"
        return "RESERVED_DISABLED" if self._reserve(db, analysis, evidence, policy, now) else (
            "DUPLICATE_OR_COOLDOWN"
        )

    @staticmethod
    def _state(db: sqlite3.Connection, key: str) -> str | None:
        row = db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    @staticmethod
    def _holds_claim(db: sqlite3.Connection, row_id: int) -> bool:
        row = db.execute("SELECT value FROM state WHERE key='cycle_claim'").fetchone()
        try:
            held = json.loads(row[0]) if row else None
        except (ValueError, TypeError):
            return False
        return isinstance(held, dict) and held.get("row_id") == row_id and (
            held.get("run_id") == RUN_ID
        )

    @staticmethod
    def _record_verdict(
        db: sqlite3.Connection,
        row_id: int,
        verification: str,
        reason: str,
        direction: str,
        alert: str,
    ) -> None:
        db.execute(
            "UPDATE cycles SET verification=?, reason=?, direction=?, alert=? "
            "WHERE id=? AND verification='CLAIMED'",
            (verification, reason, direction, alert, row_id),
        )
        db.execute("DELETE FROM state WHERE key='cycle_claim'")

    def last_processed_bar(self) -> datetime | None:
        """The deduplication watermark, or None before the first cycle.

        Pruning the audit can never clear it. A watermark that cannot be read
        raises rather than reading as absent: a corrupt watermark must stop a
        cycle, not open the door to reprocessing every candle.
        """
        with self.open() as db:
            row = db.execute(
                "SELECT value FROM state WHERE key='last_processed_bar'"
            ).fetchone()
        return _watermark(row)

    def claim_cycle(self, bar_open: datetime, now: datetime) -> tuple[str, int | None]:
        """Claim one completed candle, in one transaction, before any evaluation.

        The watermark is both the deduplication authority and the mutual
        exclusion: it moves forward as the claim is taken, so a second request
        for the same bar — concurrent, replayed or after a restart — is refused
        before it can evaluate anything or cause any effect. The audit row is
        written here as `CLAIMED` and the verdict is filled in by
        `resolve_cycle`, so a crash in between leaves a visible claimed row
        rather than an invented verdict, and the bar still cannot be
        re-evaluated. The claim is resolved outside this transaction, so no
        lock is ever held while a cycle evaluates.

        Returns `("CLAIMED", row id)`, or `("DUPLICATE" | "CORRUPT", None)`.
        """
        utc(bar_open)
        utc(now)
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT value FROM state WHERE key='last_processed_bar'"
            ).fetchone()
            try:
                watermark = _watermark(row)
            except CorruptWatermark:
                return "CORRUPT", None
            if watermark is not None and bar_open <= watermark:
                return "DUPLICATE", None
            # Only once this bar is accepted: a live claim for the same bar is
            # refused above, so nothing here can disturb a cycle in flight.
            claim = db.execute("SELECT value FROM state WHERE key='cycle_claim'").fetchone()
            if claim is not None:
                abandoned = _claimed_row(claim[0])
                if abandoned is not None:
                    db.execute(
                        "UPDATE cycles SET verification='INTERRUPTED', reason=? "
                        "WHERE id=? AND verification='CLAIMED'",
                        (INTERRUPTED_REASON, abandoned),
                    )
                db.execute("DELETE FROM state WHERE key='cycle_claim'")
            running = db.execute("SELECT value FROM state WHERE key='running'").fetchone()
            session = (
                "LIVE" if active_session(running[0] if running else None, now) else "STOPPED"
            )
            # Where observation runs in sessions, only a candle that closed inside the
            # current one was due; a journal that never had sessions audits every gap.
            started = session_started(running[0], now) if running else watermark
            if watermark is not None and started is not None:
                # Missed bars are audited, never caught up: each one is a
                # recorded gap with no verdict, no direction and no alert. Only a
                # candle that closed inside this observation session was due.
                step = period(self.timeframe)
                missed = (bar_open - watermark) // step - 1
                first = max(1, missed - MISSED_ROW_LIMIT + 1)
                while first <= missed and watermark + step * (first + 1) <= started:
                    first += 1
                db.executemany(
                    "INSERT INTO cycles "
                    "(bar_open,recorded,verification,reason,direction,alert,session) "
                    "VALUES (?,?,'MISSED',?,'NONE','NONE',?)",
                    [
                        ((watermark + step * index).isoformat(), now.isoformat(),
                         MISSED_REASON, session)
                        for index in range(first, missed + 1)
                    ],
                )
            cursor = db.execute(
                "INSERT INTO cycles "
                "(bar_open,recorded,verification,reason,direction,alert,session) "
                "VALUES (?,?,'CLAIMED','','NONE','NONE',?)",
                (bar_open.isoformat(), now.isoformat(), session),
            )
            row_id = int(cursor.lastrowid or 0)
            # Same transaction as the insert, so the cap is never observed
            # exceeded and a crash cannot leave a half-pruned history.
            db.execute(
                "DELETE FROM cycles WHERE id NOT IN "
                "(SELECT id FROM cycles ORDER BY id DESC LIMIT ?)",
                (CYCLE_HISTORY_LIMIT,),
            )
            db.execute(
                "INSERT OR REPLACE INTO state VALUES ('last_processed_bar', ?)",
                (bar_open.isoformat(),),
            )
            db.execute(
                "INSERT OR REPLACE INTO state VALUES ('cycle_claim', ?)",
                (json.dumps({"run_id": RUN_ID, "row_id": row_id}),),
            )
        return "CLAIMED", row_id

    def resolve_cycle(
        self, row_id: int, verification: str, reason: str, direction: str, alert: str
    ) -> bool:
        """Record a verdict for a claim this process still holds, reserving nothing.

        A claim another cycle has already taken over, or one from a previous
        process, is never resolved: its row keeps the `INTERRUPTED` verdict
        instead of gaining one it did not earn.
        """
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self._holds_claim(db, row_id):
                return False
            self._record_verdict(db, row_id, verification, reason, direction, alert)
        return True

    def reserve_alert(
        self,
        analysis: CrossAssetAnalysis,
        evidence: BrokerEvidence,
        policy: ApprovedPolicy,
        now: datetime,
    ) -> bool:
        if not self._reservable(analysis, evidence, policy, now):
            return False
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._reserve(db, analysis, evidence, policy, now)

    @staticmethod
    def _reservable(
        analysis: CrossAssetAnalysis,
        evidence: BrokerEvidence,
        policy: ApprovedPolicy,
        now: datetime,
    ) -> bool:
        """MVP 1's own approval, scope, freshness, identity and expiry gates."""
        if (
            analysis.direction.value not in ("BUY", "SELL")
            or analysis.instrument != policy.instrument
            or analysis.timeframe != policy.timeframe
            or analysis.provider != "TWELVE_DATA"
            or (evidence.server, evidence.symbol, evidence.timeframe)
            != (policy.server, policy.symbol, policy.timeframe)
            or not policy.valid_from_utc <= utc(now) <= policy.valid_until_utc
        ):
            return False
        try:
            bar_open = datetime.fromisoformat(analysis.latest_observation.replace("Z", "+00:00"))
        except ValueError:
            return False
        if (
            broker_freshness(evidence, policy, now)
            or reference_freshness(analysis.generated_at, bar_open, policy, now)
            or (evidence.closed_open_server - timedelta(
                seconds=policy.broker_utc_offset_seconds
            )).replace(tzinfo=UTC) != bar_open
            or quote_eligibility(evidence, analysis.entry, policy, now=now) != "ELIGIBLE"
        ):
            return False
        return bool(
            bar_open
            <= now
            <= bar_open + period(policy.timeframe) + timedelta(seconds=policy.alert_expiry_seconds)
        )

    def _reserve(
        self,
        db: sqlite3.Connection,
        analysis: CrossAssetAnalysis,
        evidence: BrokerEvidence,
        policy: ApprovedPolicy,
        now: datetime,
    ) -> bool:
        """The durable half: session, consent, binding, cooldown and one per candle.

        It runs inside the caller's transaction, so a cycle can write the alert
        and its own audit verdict together or not at all.
        """
        bar_open = datetime.fromisoformat(analysis.latest_observation.replace("Z", "+00:00"))
        event_key = hashlib.sha256(
            json.dumps(
                [
                    policy.approval_id,
                    analysis.contract_version,
                    analysis.feature_version,
                    analysis.risk_version,
                    analysis.strategy_used.value,
                    analysis.provider,
                    analysis.instrument,
                    analysis.timeframe,
                    analysis.style.value,
                    analysis.latest_observation,
                    analysis.direction.value,
                    "OWNER_MT5_HANDSET",
                ]
            ).encode()
        ).hexdigest()
        bar_key = alert_bar_key(analysis)
        expires = bar_open + period(policy.timeframe) + timedelta(
            seconds=policy.alert_expiry_seconds
        )
        if not self._device_bound(db):
            return False
        running = db.execute("SELECT value FROM state WHERE key='running'").fetchone()
        latest = db.execute("SELECT nonce FROM evidence ORDER BY id DESC LIMIT 1").fetchone()
        invalid = db.execute("SELECT value FROM state WHERE key='source_invalid'").fetchone()
        started = session_started(running[0] if running else None, now)
        capture_lower = evidence.terminal_capture_utc or evidence.host_observed_before_utc
        if (
            started is None
            or capture_lower is None
            or capture_lower < started
            or latest != (evidence.nonce,)
            or invalid == ("1",)
        ):
            return False
        db.execute(
            "DELETE FROM alerts WHERE created < ?", ((now - timedelta(days=30)).isoformat(),)
        )
        consent = db.execute("SELECT value FROM state WHERE key='consent'").fetchone()
        if consent != ("1",):
            return False
        last = db.execute("SELECT created FROM alerts ORDER BY created DESC LIMIT 1").fetchone()
        if last and now - datetime.fromisoformat(last[0]) < timedelta(
            seconds=policy.cooldown_seconds
        ):
            return False
        try:
            db.execute(
                "INSERT INTO alerts VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    event_key,
                    bar_key,
                    policy.approval_id,
                    hashlib.sha256(policy.model_dump_json().encode()).hexdigest(),
                    now.isoformat(),
                    expires.isoformat(),
                    analysis.model_dump_json(),
                    evidence.model_dump_json(),
                    "DISABLED",
                ),
            )
        except sqlite3.IntegrityError:
            return False
        return True

    def export_one(self, path: Path, policy: ApprovedPolicy, now: datetime) -> bool:
        """One-shot local terminal handoff, never invoked by HTTP or Check Now."""
        utc(now)
        if not self.device_bound() or not policy.valid_from_utc <= now <= policy.valid_until_utc:
            return False
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            running = db.execute("SELECT value FROM state WHERE key='running'").fetchone()
            started = session_started(running[0] if running else None, now)
            if started is None:
                return False
            consent = db.execute("SELECT value FROM state WHERE key='consent'").fetchone()
            if consent != ("1",):
                return False
            row = db.execute(
                "SELECT event_key, expires, payload, broker_payload FROM alerts "
                "WHERE delivery='DISABLED' "
                "AND policy_id=? AND policy_fingerprint=? ORDER BY created LIMIT 1",
                (policy.approval_id, hashlib.sha256(policy.model_dump_json().encode()).hexdigest()),
            ).fetchone()
            if row is None or now >= datetime.fromisoformat(row[1]):
                return False
            event_key, _, payload, broker_payload = row
            decision = CrossAssetAnalysis.model_validate_json(payload)
            try:
                broker = BrokerEvidence.model_validate_json(broker_payload)
            except ValidationError:
                return False
            if decision.direction.value not in ("BUY", "SELL"):
                return False
            latest = db.execute("SELECT nonce FROM evidence ORDER BY id DESC LIMIT 1").fetchone()
            invalid = db.execute("SELECT value FROM state WHERE key='source_invalid'").fetchone()
            try:
                bar_open = datetime.fromisoformat(
                    decision.latest_observation.replace("Z", "+00:00")
                )
            except ValueError:
                return False
            if (
                (broker.terminal_capture_utc or broker.host_observed_before_utc) is None
                or (broker.terminal_capture_utc or broker.host_observed_before_utc) < started
                or latest != (broker.nonce,)
                or invalid == ("1",)
                or broker_freshness(broker, policy, now)
                or reference_freshness(decision.generated_at, bar_open, policy, now)
                or (broker.closed_open_server - timedelta(
                    seconds=policy.broker_utc_offset_seconds
                )).replace(tzinfo=UTC) != bar_open
                or quote_eligibility(broker, decision.entry, policy, now=now) != "ELIGIBLE"
            ):
                return False

            def short_time(value: datetime) -> str:
                return value.isoformat().replace("+00:00", "Z")

            message = (
                f"Victory AI decision support {decision.direction.value} XAU/USD {decision.timeframe} "
                f"{decision.provider} bar={decision.latest_observation} "
                f"gen={short_time(decision.generated_at)} broker={policy.server}/{policy.symbol} "
                f"VERIFIED bid={broker.bid} ask={broker.ask} "
                f"obs={short_time(broker.terminal_capture_utc or broker.host_observed_before_utc)}"
            )
            if len(message) > 200:
                return False
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            try:
                os.write(fd, message.encode("ascii"))
                os.fsync(fd)
            finally:
                os.close(fd)
            db.execute("UPDATE alerts SET delivery='EXPORTED' WHERE event_key=?", (event_key,))
            # Remembered so revoking consent can take this file back.
            db.execute(
                "INSERT OR REPLACE INTO state VALUES ('last_export', ?)",
                (json.dumps({"path": str(path), "event_key": event_key}),),
            )
        return True
