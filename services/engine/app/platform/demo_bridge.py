"""Durable outbound Demo commands and broker evidence, with sending off by default."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_UP, Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.local_gold_broker import (
    BrokerAck,
    BrokerDeal,
    BrokerPosition,
    BrokerUnavailable,
    ExecutionNotAuthorized,
    Mt5LocalReadOnlyBroker,
    OrderEvidence,
    SymbolSpec,
    settled_commission,
)
from app.local_gold_mt5_exec import (
    DEFAULT_DEVIATION_POINTS,
    VSIGNAL_MAGIC,
    build_order_request,
    classify_retcode,
    intent_comment,
)

DEMO_SEND_AUTHORIZED = False
DEMO_SMOKE_SEND_REVIEW_ID = ""
# Legacy one-order UAT: off unless a build names that exact review. The ordinary
# Demo capability never enables it, so it cannot stand in for a native session.
DEMO_UAT_SEND_REVIEW_ID = ""
COMMAND_LIFETIME = timedelta(seconds=45)
MAX_STATE_AGE = timedelta(seconds=30)
# 4B-2 began at 90 minutes. The P4 extension lets the owner choose up to 24 hours, the same
# ceiling a read-only window has; nothing renews a session.
DEMO_SESSION_MAX = timedelta(hours=24)
# A command this long past its expiry can no longer be claimed by the EA.
NEVER_SENT_AFTER = timedelta(seconds=30)
SERVER = r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,63}$"
SYMBOL = r"^[A-Za-z0-9._#-]{1,32}$"


class DemoApproval(BaseModel):
    """Operator-installed approval, bound to one account and one enrolled device."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    user_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    device_id: str = Field(min_length=12, max_length=128)
    account_binding: str = Field(pattern=r"^[0-9a-f]{32}$")
    server: str = Field(default="Monex-Demo", min_length=1, max_length=128)
    symbol: str = Field(default="XAUUSD.m", pattern=r"^[A-Za-z0-9._#-]{1,32}$")
    broker_utc_offset_seconds: int = Field(ge=-50400, le=50400)
    review_id: str = Field(min_length=8, max_length=128)
    valid_until_utc: datetime
    max_lot: Decimal = Field(gt=0, le=10)
    max_deviation_points: int = Field(ge=0, le=1000)
    max_spread: Decimal = Field(ge=0)

    def current(self, now: datetime) -> bool:
        return self.valid_until_utc.tzinfo is not None and now <= self.valid_until_utc


class ReadOnlyFullBookApproval(BaseModel):
    """Account-bound observation only; never passed to a command adapter."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: Literal["READ_ONLY_FULL_BOOK"]
    user_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    device_id: str = Field(min_length=12, max_length=128)
    account_binding: str = Field(pattern=r"^[0-9a-f]{32}$")
    account_masked: str = Field(pattern=r"^\*+[0-9]{3}$")
    # Observation is broker-neutral: the owner's approval names the server and symbol and
    # `permits` binds both exactly. Every execution approval below stays broker-specific.
    server: str = Field(pattern=r"^[A-Za-z0-9._ -]{1,64}$")
    symbol: str = Field(pattern=r"^[A-Za-z0-9._#-]{1,32}$")
    broker_utc_offset_seconds: int = Field(ge=-50400, le=50400)
    review_id: str = Field(pattern=r"^[A-Za-z0-9._-]{8,64}$")
    valid_from_utc: datetime
    valid_until_utc: datetime

    @model_validator(mode="after")
    def bounded(self):
        if (self.valid_from_utc.utcoffset() != timedelta(0)
            or self.valid_until_utc.utcoffset() != timedelta(0)
            or not timedelta(0) < self.valid_until_utc - self.valid_from_utc <= timedelta(hours=8)):
            raise ValueError("invalid read-only full-book window")
        return self

    def current(self, now: datetime) -> bool:
        return self.valid_from_utc <= now <= self.valid_until_utc

    def permits(self, state: DemoState, device_id: str, now: datetime) -> bool:
        return (self.current(now) and self.device_id == device_id
                and state.account_binding == self.account_binding
                and state.login_masked == self.account_masked
                and state.server == self.server
                and state.symbol_spec.symbol == self.symbol
                and state.broker_utc_offset_seconds == self.broker_utc_offset_seconds
                and timedelta(0) <= now - state.read_at_utc <= MAX_STATE_AGE
                and timedelta(0) <= now - state.tick_at_utc <= MAX_STATE_AGE
                and -timedelta(seconds=60) <= now - state.history_through_utc <= MAX_STATE_AGE)


class BrokerFirstExecutionApproval(BaseModel):
    """Separate operator approval to act on broker-first Demo decisions."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    user_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    device_id: str = Field(min_length=12, max_length=128)
    account_masked: str = Field(pattern=r"^\*+[0-9]{3}$")
    server: str = Field(min_length=1, max_length=128)
    symbol: str = Field(min_length=1, max_length=64)
    timeframes: tuple[Literal["M15", "H1"], ...]
    target: Literal["SIMULATED", "MT5_DEMO"]
    review_id: str = Field(min_length=8, max_length=128)
    valid_from_utc: datetime
    valid_until_utc: datetime
    max_lot: Decimal = Field(gt=0, le=10)
    max_concurrent: int = Field(ge=1, le=2)

    @model_validator(mode="after")
    def bounded(self):
        if (not self.timeframes or len(set(self.timeframes)) != len(self.timeframes)
            or self.valid_from_utc.tzinfo is None
            or self.valid_until_utc.tzinfo is None
            or self.valid_from_utc.utcoffset() != timedelta(0)
            or self.valid_until_utc.utcoffset() != timedelta(0)
            or not timedelta(0) < self.valid_until_utc - self.valid_from_utc <= DEMO_SESSION_MAX):
            raise ValueError("invalid broker-first execution approval")
        return self

    def current(self, now: datetime, *, mode: str, timeframe: str) -> bool:
        return (self.valid_from_utc <= now <= self.valid_until_utc
                and self.target == mode and timeframe in self.timeframes)


class DemoExecutionPolicy(BaseModel):
    """The owner's pre-approved Demo execution envelope (4B-2).

    `demo-execution-policy.json` (0600), written only by the owner's own native
    confirmation in VSignal.app (`demo_session.py authorize`), one per account. No route
    writes it. A native session can only narrow it. The broker is named exactly: that the
    account is a Demo account is checked from the terminal's report, by the engine on every
    book and by the EA on every order, never from a name.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: Literal["DEMO_EXECUTION_POLICY"]
    user_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    device_id: str = Field(min_length=12, max_length=128)
    account_binding: str = Field(pattern=r"^[0-9a-f]{32}$")
    account_masked: str = Field(pattern=r"^\*+[0-9]{3}$")
    server: str = Field(pattern=SERVER)
    symbol: str = Field(pattern=SYMBOL)
    broker_utc_offset_seconds: int = Field(ge=-50400, le=50400)
    review_id: str = Field(pattern=r"^[A-Za-z0-9._-]{8,64}$")
    valid_from_utc: datetime
    valid_until_utc: datetime
    timeframes: tuple[Literal["M15", "H1"], ...]
    max_lot: Decimal = Field(gt=0, le=10)
    max_concurrent: int = Field(ge=1, le=2)
    max_deviation_points: int = Field(ge=0, le=1000)
    max_spread: Decimal = Field(gt=0)
    max_session_minutes: int = Field(ge=1, le=1440)
    # Owner-approved cash envelope. Required, never defaulted: the engine enforces
    # these at publication whatever the website settings say.
    max_cash_loss_per_order: Decimal = Field(gt=0)
    max_daily_loss: Decimal = Field(gt=0)
    max_trades_per_day: int = Field(ge=1, le=50)
    max_exposure_lots: Decimal = Field(gt=0, le=100)
    # P4 extension, additive. Entries without SL/TP only if the owner allowed them here.
    allow_unprotected: bool = False

    @model_validator(mode="after")
    def bounded(self):
        if (not self.timeframes or len(set(self.timeframes)) != len(self.timeframes)
            or self.valid_from_utc.utcoffset() != timedelta(0)
            or self.valid_until_utc.utcoffset() != timedelta(0)
            or not timedelta(0) < self.valid_until_utc - self.valid_from_utc <= timedelta(days=31)):
            raise ValueError("invalid Demo execution policy")
        return self

    def current(self, now: datetime) -> bool:
        return self.valid_from_utc <= now <= self.valid_until_utc


class DemoSessionGrant(BaseModel):
    """One native, time-bounded Demo execution session, narrower than the policy.

    Written by the launcher only after its independent cutoff is verified. The
    engine and the host each read their own copy; the EA reads the terminal copy.
    A grant never stands alone: the static send capabilities stay authoritative.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: Literal["DEMO_EXECUTION_SESSION"]
    session_id: str = Field(pattern=r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$")
    policy_review_id: str = Field(pattern=r"^[A-Za-z0-9._-]{8,64}$")
    user_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    device_id: str = Field(min_length=12, max_length=128)
    account_binding: str = Field(pattern=r"^[0-9a-f]{32}$")
    server: str = Field(pattern=SERVER)
    symbol: str = Field(pattern=SYMBOL)
    valid_from_utc: datetime
    valid_until_utc: datetime
    timeframes: tuple[Literal["M15", "H1"], ...]
    max_lot: Decimal = Field(gt=0, le=10)
    max_concurrent: int = Field(ge=1, le=2)
    entries_paused: bool = False
    allow_unprotected: bool = False

    @model_validator(mode="after")
    def bounded(self):
        if (not self.timeframes or len(set(self.timeframes)) != len(self.timeframes)
            or self.valid_from_utc.utcoffset() != timedelta(0)
            or self.valid_until_utc.utcoffset() != timedelta(0)
            or not timedelta(0) < self.valid_until_utc - self.valid_from_utc <= DEMO_SESSION_MAX):
            raise ValueError("invalid Demo execution session")
        return self

    def within(self, policy: DemoExecutionPolicy) -> bool:
        """Never wider than the owner's envelope, in any dimension."""
        return (self.user_id == policy.user_id and self.device_id == policy.device_id
                and self.account_binding == policy.account_binding
                and (self.server, self.symbol) == (policy.server, policy.symbol)
                and (policy.allow_unprotected or not self.allow_unprotected)
                and self.policy_review_id == policy.review_id
                and policy.valid_from_utc <= self.valid_from_utc
                and self.valid_until_utc <= policy.valid_until_utc
                and self.valid_until_utc - self.valid_from_utc
                <= timedelta(minutes=policy.max_session_minutes)
                and set(self.timeframes) <= set(policy.timeframes)
                and self.max_lot <= policy.max_lot
                and self.max_concurrent <= policy.max_concurrent)


ACTIVE_ORDER = ("RESERVED", "UNCERTAIN", "OPEN")
# MT5 ENUM_DEAL_REASON / ENUM_ORDER_REASON share these values.
MT5_SL, MT5_TP, MT5_SO, MT5_EXPERT, MT5_BY_HAND = 4, 5, 6, 3, (0, 1, 2)


def exit_kind(raw: dict) -> str:
    """How one closing deal ended, in the broker's own words only; never from its price.

    The deal's reason, the closing order's reason, or MT5's own "[sl ..]"/"[tp ..]" comment
    names it. A book without those fields (an older EA) keeps its word. Anything unnamed is
    UNKNOWN, which the risk rules treat as both a stop and a target.
    """
    if "deal_reason" not in raw:
        return str(raw["exit_reason"])
    reasons = {raw.get("deal_reason"), raw.get("order_reason")}
    note = str(raw.get("close_comment") or "").strip().lower()
    for code, prefix, kind in ((MT5_SL, "[sl", "SL"), (MT5_TP, "[tp", "TP"),
                               (MT5_SO, "[so", "STOP_OUT")):
        if code in reasons or note.startswith(prefix) or note.endswith(prefix + "]"):
            return kind
    if raw.get("deal_reason") == MT5_EXPERT:
        return "TIME_LIMIT"  # this account's EA closed it; the ledger names which close
    return "MANUAL" if raw.get("deal_reason") in MT5_BY_HAND else "UNKNOWN"


def closing_kind(kinds: list[str], guarded: bool) -> str:
    """One position's exit from its closing deals, partial closes included. Caution wins."""
    for kind in ("SL", "STOP_OUT", "UNKNOWN", "OTHER", "TP"):
        if kind in kinds:
            return kind
    if all(kind == "TIME_LIMIT" for kind in kinds):
        return "LOSS_GUARD" if guarded else "TIME_LIMIT"
    if all(kind == "MANUAL" for kind in kinds):
        return "MANUAL"
    return "AMBIGUOUS_SL_ASSUMED"

# Why the EA left a command, in the owner's words. The broker never saw any of these.
EA_REFUSALS = {
    "QUOTE_MOVED": "price moved beyond tolerance before sending",
    "CASH_RISK_LIMIT": "planned loss at that price exceeds the per-order limit",
    "SPREAD_LIMIT": "spread exceeds the limit",
    "TICK_STALE_OR_FUTURE": "terminal quote is stale",
    "SESSION_NOT_CURRENT": "Demo session is invalid or entries are paused",
    "PROTECTIVE_EXIT_DISTANCE": "SL/TP is too close to the price",
    "BROKER_TRADE_DISABLED": "broker disabled trading for this symbol",
    "COMMAND_EXPIRED": "command expired",
}


def envelope_refusal(policy: DemoExecutionPolicy, grant: DemoSessionGrant, request: dict,
                     orders: list[dict], day_entries: int, realized_today: Decimal,
                     spec: SymbolSpec, point: Decimal,
                     positions: tuple[BrokerPosition, ...]) -> str:
    """Why a new Demo entry would leave the owner's cash envelope, or "" if it fits.

    `orders` already holds this entry's own reservation. Exposure is the broker's
    actual book (every position on the account, VSignal's or not) plus every ledger
    intent the book does not show yet (RESERVED, UNCERTAIN, unreconciled OPEN). Each
    item's planned loss is its stop distance widened by the approved slippage on
    entry and on the stop, on its lot, plus round-trip commission. This is a
    planning bound, not a guaranteed ceiling: a stop can fill beyond any slippage
    allowance (gaps, fast markets), and swaps are not included.
    """
    volume = Decimal(str(request["volume"]))
    if request.get("unprotected") == "1" and not grant.allow_unprotected:
        return "UNPROTECTED_NOT_ALLOWED"
    if (Decimal(str(request["max_cash_loss"])) + spec.settled_commission(volume)
            > policy.max_cash_loss_per_order):
        return "MAX_CASH_LOSS_PER_ORDER"
    count, lots, planned = planned_exposure(policy, orders, spec, point, positions)
    if count > grant.max_concurrent:
        return "MAX_CONCURRENT"
    if lots > policy.max_exposure_lots:
        return "MAX_EXPOSURE_LOTS"
    if day_entries > policy.max_trades_per_day:
        return "MAX_TRADES_PER_DAY"
    if planned is None:
        return "UNPRICED_OPEN_RISK"
    if max(Decimal(0), -realized_today) + planned > policy.max_daily_loss:
        return "MAX_DAILY_LOSS"
    return ""


def planned_exposure(policy: DemoExecutionPolicy, orders: list[dict], spec: SymbolSpec,
                     point: Decimal, positions: tuple[BrokerPosition, ...],
                     ) -> tuple[int, Decimal, Decimal | None]:
    """(items, lots, planned loss) as `envelope_refusal` counts them; loss None = unpriced."""
    slip = 2 * policy.max_deviation_points * point
    shown = {position.intent_id for position in positions if position.intent_id}
    # An entry the owner allowed without a stop carries its own planned loss in the ledger.
    bare = {order["intent_id"]: Decimal(order["risk"]) for order in orders
            if order.get("risk") is not None and policy.allow_unprotected}
    items = [(position.lot, position.entry, position.sl, bare.get(position.intent_id))
             for position in positions]
    for order in orders:
        if order["status"] in ("RESERVED", "UNCERTAIN") or (
                order["status"] == "OPEN" and order["intent_id"] not in shown):
            items.append((Decimal(order["lot"]), order.get("planned_entry")
                          or order.get("entry"), order.get("sl"),
                          bare.get(order["intent_id"])))
    lots = sum((lot for lot, *_ in items), Decimal(0))
    planned = Decimal(0)
    for lot, entry, sl, risk in items:
        if risk is not None:
            planned += risk
            continue
        if not entry or not sl or Decimal(str(sl)) <= 0:
            return len(items), lots, None  # no stop, so no bound: fails closed
        stop = abs(Decimal(str(entry)) - Decimal(str(sl))) + slip
        planned += stop * lot * spec.contract_size + spec.settled_commission(lot)
    return len(items), lots, planned


ENVELOPE_REASONS = {
    "UNPROTECTED_NOT_ALLOWED": "This session does not authorize entries without SL/TP.",
    "MAX_CASH_LOSS_PER_ORDER": "Planned loss exceeds the Demo authorization’s per-order loss limit. "
                               "Reduce the lot or SL distance.",
    "MAX_CONCURRENT": "The Demo authorization’s position limit is in use. Wait for a position to close.",
    "MAX_EXPOSURE_LOTS": "The Demo authorization’s total lot limit would be exceeded. Reduce the lot or wait for "
                         "a position to close.",
    "MAX_TRADES_PER_DAY": "The Demo authorization’s daily entry limit is exhausted until the next day (WIB).",
    "UNPRICED_OPEN_RISK": "A position has no SL, so its risk is unknown. Restore "
                          "its SL in MetaTrader.",
    "MAX_DAILY_LOSS": "The Demo authorization’s daily loss limit would be exceeded. Reduce the lot or SL, or "
                      "wait until the next day (WIB).",
}


def order_loss(sl_distance: Decimal, lot: Decimal, policy, contract: Decimal, point: Decimal,
               commission_per_lot: Decimal) -> tuple[Decimal, str]:
    """The planned loss per order the owner's cash limit is judged on, and how it is reached:
    the stop widened by the approved slippage on entry and stop, plus commission counted as
    `envelope_refusal` counts it (once in the request, once on top)."""
    slip = 2 * policy.max_deviation_points * point
    fee = settled_commission(lot, commission_per_lot, True)
    total = ((sl_distance + slip) * lot * contract + fee).quantize(Decimal("0.01"),
                                                                   rounding=ROUND_UP) + fee
    return total, (f"(SL {sl_distance} + slippage {slip}) × {lot} lot × {contract} "
                   f"+ commission {2 * fee} = {total}")


@dataclass(frozen=True)
class OwnerEnvelope:
    """The owner's Demo envelope as the Gold Monitor shows it. Reads only, grants nothing.

    Uses the publication check itself (`envelope_refusal`), so what the page says and what
    an order meets cannot drift apart.
    """

    policy: DemoExecutionPolicy
    grant: DemoSessionGrant | None
    session: str
    point: Decimal

    @property
    def max_concurrent(self) -> int:
        return (self.grant or self.policy).max_concurrent

    def remaining(self, *, spec, positions, orders, day_entries, realized) -> dict:
        count, lots, planned = planned_exposure(
            self.policy, orders, spec, self.point, positions)
        return {
            "trades": max(0, self.policy.max_trades_per_day - day_entries),
            "positions": max(0, self.max_concurrent - count),
            "lots": max(Decimal(0), self.policy.max_exposure_lots - lots),
            "daily_risk": None if planned is None else max(
                Decimal(0), self.policy.max_daily_loss - planned - max(Decimal(0), -realized)
            ).quantize(Decimal("0.01")),
        }

    def refusals(self, *, timeframe, side, plan, spec, positions, orders, day_entries,
                 realized) -> dict[str, str]:
        found: dict[str, str] = {}
        if self.session != "ACTIVE":
            found["Demo session"] = (
                f"No Demo entry is published: session state {self.session}. Start or resume a "
                "session from VSignal.app.")
        bounds = self.grant or self.policy
        if timeframe not in bounds.timeframes:
            found["Owner policy timeframe"] = (
                f"{timeframe} is outside the owner-approved timeframes "
                f"{', '.join(bounds.timeframes)}.")
        if plan.lot is None or plan.sl is None or plan.reference_price is None:
            return found
        if plan.lot > bounds.max_lot:
            found["Owner policy lot"] = (
                f"Lot {plan.lot} exceeds the owner's {bounds.max_lot}. Reduce the lot.")
        if plan.planned_risk is not None:
            return self._bare(found, bounds, plan, spec, positions, orders, day_entries, realized)
        worst = abs(plan.reference_price - plan.sl) + (
            2 * self.policy.max_deviation_points * self.point)
        order = {"status": "RESERVED", "intent_id": "", "lot": str(plan.lot),
                 "planned_entry": str(plan.reference_price), "sl": str(plan.sl)}
        fee = settled_commission(plan.lot, spec.commission_per_lot, True)
        request = {"volume": str(plan.lot), "max_cash_loss": str(
            (worst * plan.lot * spec.contract_size + fee).quantize(
                Decimal("0.01"), rounding=ROUND_UP))}
        code = envelope_refusal(
            self.policy, bounds, request, [*orders, order], day_entries + 1, realized, spec,
            self.point, positions)
        if code:
            found[f"Owner policy {code}"] = ENVELOPE_REASONS.get(code, code)
            if code == "MAX_CASH_LOSS_PER_ORDER":
                _, how = order_loss(abs(plan.reference_price - plan.sl), plan.lot, self.policy,
                                    spec.contract_size, self.point, spec.commission_per_lot)
                found[f"Owner policy {code}"] += (
                    f" {timeframe}: {how} > limit {self.policy.max_cash_loss_per_order}.")
        return found


    def _bare(self, found, bounds, plan, spec, positions, orders, day_entries, realized):
        order = {"status": "RESERVED", "intent_id": "", "lot": str(plan.lot), "sl": "0",
                 "planned_entry": str(plan.reference_price), "risk": str(plan.planned_risk)}
        code = envelope_refusal(
            self.policy, bounds, {"volume": str(plan.lot), "unprotected": "1",
                                  "max_cash_loss": str(plan.planned_risk)},
            [*orders, order], day_entries + 1, realized, spec, self.point, positions)
        if code:
            found[f"Owner policy {code}"] = ENVELOPE_REASONS.get(code, code)
        return found


def session_grant_state(
    grant: DemoSessionGrant | None, policy: DemoExecutionPolicy | None, now: datetime, *,
    user_id: str, device_id: str | None, account_binding: str | None,
) -> str:
    """`ACTIVE`, `PAUSED`, or why a session cannot send: one rule for engine and host."""
    if grant is None:
        return "NO_SESSION"
    if policy is None:
        return "NO_POLICY"
    if not policy.current(now) or not grant.within(policy):
        return "OUTSIDE_POLICY"
    if now < grant.valid_from_utc:
        return "NOT_STARTED"
    if now > grant.valid_until_utc:
        return "EXPIRED"
    if os.environ.get("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT"):
        from app.platform.cutoff_lease import current

        if not current(now):
            return "CUTOFF_UNAVAILABLE"
    if (grant.user_id != user_id or (device_id is not None and grant.device_id != device_id)
            or (account_binding is not None and grant.account_binding != account_binding)):
        return "BINDING_MISMATCH"
    return "PAUSED" if grant.entries_paused else "ACTIVE"


class DemoUatApproval(BaseModel):
    """Owner-installed authorization for exactly one canonical Demo decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    user_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    device_id: str = Field(min_length=12, max_length=128)
    account_binding: str = Field(pattern=r"^[0-9a-f]{32}$")
    account_masked: str = Field(pattern=r"^\*+[0-9]{3}$")
    server: Literal["Monex-Demo"]
    symbol: Literal["XAUUSD.m"]
    review_id: str = Field(pattern=r"^[A-Za-z0-9._-]{8,64}$")
    timeframe: Literal["M15", "H1"]
    bar_open_utc: datetime
    evidence_nonce: str = Field(min_length=16, max_length=64, pattern=r"^[0-9a-f]+$")
    policy_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    side: Literal["BUY", "SELL"]
    canonical_entry: Decimal = Field(gt=0)
    entry_quote: Decimal = Field(gt=0)
    lot: Decimal = Field(gt=0)
    sl: Decimal = Field(gt=0)
    tp: Decimal = Field(gt=0)
    max_cash_loss: Decimal = Field(gt=0)
    max_exposure_lots: Decimal = Field(gt=0)
    max_spread: Decimal = Field(ge=0)
    issued_at_utc: datetime
    valid_until_utc: datetime

    @model_validator(mode="after")
    def bounded(self):
        if any(value.tzinfo is None or value.utcoffset() != timedelta(0) for value in (
            self.bar_open_utc, self.issued_at_utc, self.valid_until_utc
        )) or not (self.issued_at_utc < self.valid_until_utc <=
                    self.issued_at_utc + timedelta(minutes=5)):
            raise ValueError("Demo UAT approval time is invalid")
        if any(not value.is_finite() for value in (
            self.canonical_entry, self.entry_quote, self.lot, self.sl, self.tp,
            self.max_cash_loss, self.max_exposure_lots, self.max_spread,
        )):
            raise ValueError("Demo UAT approval amount is invalid")
        return self

    def current(self, now: datetime) -> bool:
        return self.issued_at_utc <= now <= self.valid_until_utc


class DemoSmokeApproval(BaseModel):
    """Owner's one-order, account-bound transport check; never an AI decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    user_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    device_id: str = Field(min_length=12, max_length=128)
    account_binding: str = Field(pattern=r"^[0-9a-f]{32}$")
    account_masked: str = Field(pattern=r"^\*+[0-9]{3}$")
    server: Literal["Monex-Demo"]
    symbol: Literal["XAUUSD.m"]
    review_id: str = Field(pattern=r"^[A-Za-z0-9._-]{8,64}$")
    preview_nonce: str = Field(pattern=r"^[0-9a-f]{32}$")
    side: Literal["BUY", "SELL"]
    entry_quote: Decimal = Field(gt=0)
    lot: Decimal = Field(gt=0, le=Decimal("0.01"))
    sl: Decimal = Field(gt=0)
    tp: Decimal = Field(gt=0)
    commission: Decimal = Field(ge=0)
    max_cash_loss: Decimal = Field(gt=0, le=10)
    max_spread: Decimal = Field(ge=0, le=Decimal("0.30"))
    max_deviation_points: int = Field(ge=0, le=1000)
    preview_issued_at_utc: datetime
    issued_at_utc: datetime
    valid_until_utc: datetime

    @model_validator(mode="after")
    def bounded(self):
        times = (self.preview_issued_at_utc, self.issued_at_utc, self.valid_until_utc)
        if (any(value.tzinfo is None or value.utcoffset() != timedelta(0) for value in times)
            or not (self.preview_issued_at_utc <= self.issued_at_utc
                    < self.valid_until_utc <= self.preview_issued_at_utc + timedelta(minutes=2))
            or any(not value.is_finite() for value in (
                self.entry_quote, self.lot, self.sl, self.tp, self.commission,
                self.max_cash_loss, self.max_spread,
            )) or self.commission != Decimal("0.02")):
            raise ValueError("Demo smoke approval is unbounded or inconsistent")
        return self

    def current(self, now: datetime) -> bool:
        return self.issued_at_utc <= now <= self.valid_until_utc


class DemoPosition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(pattern=r"^[0-9]+$")
    intent_id: str = Field(default="", max_length=200)
    intent_comment: str = Field(max_length=31)
    magic: int
    direction: str = Field(pattern=r"^(BUY|SELL)$")
    lot: Decimal = Field(gt=0)
    entry: Decimal = Field(gt=0)
    sl: Decimal = Field(ge=0)
    tp: Decimal = Field(ge=0)
    opened_utc: datetime

    @model_validator(mode="after")
    def aware(self):
        if self.opened_utc.tzinfo is None:
            raise ValueError("position time must be UTC-aware")
        return self


class DemoClosedDeal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position_id: str = Field(pattern=r"^[0-9]+$")
    intent_comment: str = Field(pattern=r"^VSG:[0-9a-f]{16}$")
    magic: int
    exit_price: Decimal = Field(gt=0)
    volume: Decimal = Field(gt=0)
    exit_reason: str = Field(pattern=r"^(TP|SL|TIME_LIMIT|OTHER)$")
    # MT5's own DEAL_REASON and closing ORDER_REASON (-1 unknown) and deal comment.
    deal_reason: int | None = Field(default=None, ge=0, le=99)
    order_reason: int | None = Field(default=None, ge=-1, le=99)
    close_comment: str | None = Field(default=None, pattern=r"^[0-9A-Za-z .\[\]:%/-]{0,32}$")
    closed_utc: datetime
    gross: Decimal
    fees: Decimal

    @model_validator(mode="after")
    def aware(self):
        if self.closed_utc.tzinfo is None:
            raise ValueError("deal time must be UTC-aware")
        return self


class DemoSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: str = Field(pattern=r"^[A-Za-z0-9._#-]{1,32}$")
    volume_min: Decimal = Field(gt=0)
    volume_step: Decimal = Field(gt=0)
    volume_max: Decimal = Field(gt=0)
    contract_size: Decimal = Field(gt=0)
    point: Decimal = Field(gt=0)
    tick_size: Decimal | None = Field(default=None, gt=0)
    execution_mode: int | None = Field(default=None, ge=0, le=3)
    digits: int = Field(ge=1, le=8)
    commission_per_lot: Decimal = Field(ge=0)
    trade_allowed: bool
    filling_flags: int | None = Field(default=None, ge=0, le=7)
    stop_level_points: int | None = Field(default=None, ge=0)
    # Reported by newer terminal builds. Absent means unavailable, never zero.
    tick_value: Decimal | None = Field(default=None, gt=0)  # account currency, 1 lot, 1 tick
    profit_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    margin_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    margin_per_lot: Decimal | None = Field(default=None, gt=0)  # buy, at the exported ask
    freeze_level_points: int | None = Field(default=None, ge=0)
    swap_mode: int | None = Field(default=None, ge=0, le=20)
    swap_long: Decimal | None = None
    swap_short: Decimal | None = None
    commission_reviewed: bool | None = None
    sessions: str | None = Field(default=None, max_length=2000,
                                 pattern=r"^([A-Z]{3}:[0-9]{1,5}-[0-9]{1,5};)*$")

    @model_validator(mode="after")
    def range_is_valid(self):
        if self.volume_max < self.volume_min:
            raise ValueError("Demo volume range inverted")
        return self


def demo_order_rules(raw: dict) -> tuple[str, Decimal]:
    spec = DemoSpec.model_validate(raw)
    if (spec.filling_flags is None or spec.stop_level_points is None
        or spec.tick_size is None or spec.execution_mode is None
        or spec.execution_mode not in (0, 1, 2)
        or spec.tick_size < spec.point or spec.tick_size % spec.point != 0):
        raise BrokerUnavailable("Demo execution mode, tick size, filling or stop rule invalid")
    if spec.filling_flags & 2:
        filling = "ORDER_FILLING_IOC"
    elif spec.filling_flags & 1:
        filling = "ORDER_FILLING_FOK"
    else:
        raise BrokerUnavailable("Demo broker supports neither IOC nor FOK")
    return filling, spec.point * spec.stop_level_points


def uat_planned_max_loss(direction: str, lot: Decimal, entry: Decimal, sl: Decimal,
                         spec: DemoSpec, deviation: int = DEFAULT_DEVIATION_POINTS) -> Decimal:
    """Conservative stop-out estimate including the permitted entry deviation."""
    worst = entry + spec.point * deviation * (1 if direction == "BUY" else -1)
    fee = settled_commission(lot, spec.commission_per_lot, True)
    return (abs(worst - sl) * lot * spec.contract_size + fee).quantize(
        Decimal("0.01"), rounding=ROUND_UP)


class DemoEa(BaseModel):
    """What the attached terminal build says it contains. A report, never a permission."""

    model_config = ConfigDict(extra="forbid")
    order_code: bool
    notify_code: bool
    notify_enabled: bool
    terminal_push: bool  # push allowed and a MetaQuotes ID present in that terminal
    read_only: bool
    algo_allowed: bool | None = None  # Algo Trading on in the terminal, the EA and the account


class DemoState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ea: DemoEa | None = None
    trader: DemoEa | None = None  # the trader worker's own fresh report, inside a Demo session
    # The EA's own refusals of recent commands: command id -> its closed-vocabulary reason.
    ea_refusals: dict[str, str] | None = None
    account_binding: str = Field(pattern=r"^[0-9a-f]{32}$")
    broker_utc_offset_seconds: int = Field(ge=-50400, le=50400)
    is_demo: bool
    server: str
    login_masked: str = Field(pattern=r"^\*+[0-9]{3}$")
    currency: str
    balance: Decimal
    equity: Decimal
    free_margin: Decimal
    leverage: int = Field(gt=0)
    margin_mode: int | None = Field(default=None, ge=0, le=2)  # netting, exchange, hedging
    read_at_utc: datetime
    tick_at_utc: datetime
    bid: Decimal = Field(gt=0)
    ask: Decimal = Field(gt=0)
    symbol_spec: DemoSpec
    positions_total: int = Field(ge=0)
    pending_orders_total: int = Field(ge=0)
    positions: list[DemoPosition]
    history_complete: bool
    history_from_utc: datetime
    history_through_utc: datetime
    closed_deals: list[DemoClosedDeal]

    @model_validator(mode="after")
    def coherent(self):
        if (self.is_demo is not True or not self.server
            or len(self.currency) != 3 or not self.currency.isalpha()
            or self.ask < self.bid
            or any(not value.is_finite() or value < 0
                   for value in (self.balance, self.equity, self.free_margin))
            or self.positions_total != len(self.positions)
            or self.history_complete is not True
            or any(value.tzinfo is None for value in (
                self.read_at_utc, self.tick_at_utc,
                self.history_from_utc, self.history_through_utc
            )) or self.history_from_utc > self.history_through_utc):
            raise ValueError("invalid Demo terminal state")
        return self


class DemoCommands:
    """One account's immutable commands and terminal receipts in platform SQLite."""

    def __init__(self, connect, user_id: str) -> None:
        self.connect = connect
        self.user_id = user_id
        with connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS demo_commands (
                    user_id TEXT NOT NULL, command_id TEXT NOT NULL, intent_id TEXT NOT NULL,
                    created_utc TEXT NOT NULL, expires_utc TEXT NOT NULL,
                    request_json TEXT NOT NULL, receipt_json TEXT,
                    PRIMARY KEY(user_id, command_id), UNIQUE(user_id, intent_id))
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS demo_uat_claims (
                    user_id TEXT PRIMARY KEY, review_id TEXT NOT NULL,
                    intent_id TEXT NOT NULL)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS demo_uat_claims_v2 (
                    user_id TEXT NOT NULL, review_id TEXT NOT NULL,
                    intent_id TEXT NOT NULL, PRIMARY KEY(user_id, review_id))
            """)
            db.execute("INSERT OR IGNORE INTO demo_uat_claims_v2 "
                       "SELECT user_id, review_id, intent_id FROM demo_uat_claims")
            # 4B-2: the native session an ordinary command was created under. Set
            # once at creation and never rewritten; NULL means no session (UAT,
            # smoke, or legacy), which the publisher never delivers as ordinary.
            columns = {row[1] for row in db.execute("PRAGMA table_info(demo_commands)")}
            if "session_id" not in columns:
                db.execute("ALTER TABLE demo_commands ADD COLUMN session_id TEXT")
            # When a command was first handed to a host. A row from before this was recorded
            # may have been handed over, so it is marked as if it was.
            if "delivered_utc" not in columns:
                db.execute("ALTER TABLE demo_commands ADD COLUMN delivered_utc TEXT")
                db.execute("UPDATE demo_commands SET delivered_utc=created_utc")

    def queue(self, intent_id: str, request: dict, now: datetime,
              review_id: str | None = None,
              expires_at: datetime | None = None, session_id: str | None = None) -> str:
        if (request.get("uat_only") == "1") != (review_id is not None):
            raise BrokerUnavailable("Demo UAT command lacks a one-order claim")
        command_id = hashlib.sha256(f"{self.user_id}:{intent_id}".encode()).hexdigest()
        with self.connect() as db:
            try:
                if review_id is not None:
                    if db.execute(
                        "SELECT 1 FROM demo_commands WHERE user_id=? AND receipt_json IS NULL "
                        "AND expires_utc>=? LIMIT 1", (self.user_id, now.isoformat()),
                    ).fetchone():
                        raise BrokerUnavailable("prior Demo command already exists and remains in flight")
                    db.execute("INSERT INTO demo_uat_claims_v2 VALUES (?, ?, ?)",
                               (self.user_id, review_id, intent_id))
                db.execute(
                    "INSERT INTO demo_commands (user_id, command_id, intent_id, created_utc, "
                    "expires_utc, request_json, receipt_json, session_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, NULL, ?)",
                    (self.user_id, command_id, intent_id, now.isoformat(),
                     min(now + COMMAND_LIFETIME, expires_at or now + COMMAND_LIFETIME).isoformat(),
                     json.dumps(request, sort_keys=True), session_id),
                )
            except sqlite3.IntegrityError as exc:
                raise BrokerUnavailable("Demo command or one-order UAT claim already exists") from exc
        return command_id

    def pending(self, now: datetime) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT command_id, intent_id, created_utc, expires_utc, request_json, "
                "session_id FROM demo_commands WHERE user_id=? AND receipt_json IS NULL "
                "ORDER BY created_utc", (self.user_id,),
            ).fetchall()
        # Expiry first, bound second: expired rows must never use up the bound.
        return [dict(command_id=key, intent_id=intent, created_utc=created,
                     expires_utc=expires, request=json.loads(raw), session_id=session)
                for key, intent, created, expires, raw, session in rows
                if datetime.fromisoformat(expires) >= now][:10]

    def delivered(self, command_ids: list[str], now: datetime) -> None:
        """Written before the answer that hands them over: absence proves they never left."""
        with self.connect() as db:
            db.executemany("UPDATE demo_commands SET delivered_utc=COALESCE(delivered_utc, ?) "
                           "WHERE user_id=? AND command_id=?",
                           [(now.isoformat(), self.user_id, key) for key in command_ids])

    def closes(self, intent_id: str) -> list[dict]:
        """Every close command made for one entry, oldest first."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT command_id FROM demo_commands WHERE user_id=? AND (intent_id IN (?, ?) "
                "OR intent_id LIKE ? ESCAPE '!' OR intent_id LIKE ? ESCAPE '!') "
                "ORDER BY created_utc",
                (self.user_id, f"close:{intent_id}", f"guard:{intent_id}",
                 f"close:{_like(intent_id)}#%", f"guard:{_like(intent_id)}#%")).fetchall()
        return [self.row(row[0]) for row in rows]

    def row(self, command_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT intent_id, created_utc, expires_utc, request_json, receipt_json, "
                "session_id, delivered_utc FROM demo_commands WHERE user_id=? AND command_id=?",
                (self.user_id, command_id),
            ).fetchone()
        if row is None:
            return None
        return dict(intent_id=row[0], created_utc=row[1], expires_utc=row[2],
                    request=json.loads(row[3]), receipt=json.loads(row[4]) if row[4] else None,
                    session_id=row[5], delivered_utc=row[6])

    def for_intent(self, intent_id: str) -> dict | None:
        command_id = hashlib.sha256(f"{self.user_id}:{intent_id}".encode()).hexdigest()
        return self.row(command_id)

    def intent_for_comment(self, comment: str) -> str | None:
        with self.connect() as db:
            rows = db.execute(
                "SELECT intent_id FROM demo_commands WHERE user_id=?", (self.user_id,),
            ).fetchall()
        matches = [row[0] for row in rows if intent_comment(row[0]) == comment]
        return matches[0] if len(matches) == 1 else None

    def receipt(self, command_id: str, document: dict) -> None:
        row = self.row(command_id)
        if row is None or document.get("command_id") != command_id:
            raise ValueError("unknown Demo command")
        if row["receipt"] is not None:
            if row["receipt"] != document:
                raise ValueError("conflicting Demo receipt")
            return
        code = document.get("retcode")
        if type(code) is not int:
            raise ValueError("invalid broker retcode")
        name, state = classify_retcode(code)
        if document.get("state") != state or document.get("retcode_name") != name:
            raise ValueError("receipt classification mismatch")
        if not all(type(document.get(key)) is str and document[key].isdigit()
                   for key in ("order_ticket", "deal_ticket", "position_id")
                   if document.get(key) is not None):
            raise ValueError("invalid broker identifier")
        if set(document) != {"command_id", "state", "retcode", "retcode_name",
                            "order_ticket", "deal_ticket", "position_id", "observed_utc"}:
            raise ValueError("invalid broker receipt shape")
        observed = datetime.fromisoformat(document["observed_utc"])
        if (observed.tzinfo is None or observed < datetime.fromisoformat(row["created_utc"])
            or observed > datetime.now(UTC) + timedelta(minutes=1)):
            raise ValueError("receipt precedes command")
        with self.connect() as db:
            changed = db.execute(
                "UPDATE demo_commands SET receipt_json=? WHERE user_id=? AND command_id=? "
                "AND receipt_json IS NULL", (json.dumps(document, sort_keys=True),
                                            self.user_id, command_id),
            ).rowcount
        if changed != 1 and self.row(command_id)["receipt"] != document:
            raise ValueError("conflicting Demo receipt")


def _like(text: str) -> str:
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def close_target(intent_id: str) -> tuple[str, str]:
    """("close" | "guard" | "", entry intent) of a close command's own id."""
    kind, _, rest = intent_id.partition(":")
    return (kind, rest.partition("#")[0]) if kind in ("close", "guard") else ("", intent_id)


def never_sent(command: dict, now: datetime) -> bool:
    """No broker call can have been made for this command, and none can be made any more."""
    expired = now - datetime.fromisoformat(command["expires_utc"]) > NEVER_SENT_AFTER
    return expired and command["delivered_utc"] is None and command["receipt"] is None


def session_commands_unresolved(connect, workspace) -> bool:
    """Commands created under a native session whose outcome is not yet settled."""
    DemoCommands(connect, workspace.user_id)  # creates or migrates the table if needed
    with connect() as db:
        rows = db.execute(
            "SELECT intent_id, receipt_json FROM demo_commands WHERE user_id=? "
            "AND session_id IS NOT NULL", (workspace.user_id,),
        ).fetchall()
    now, commands = datetime.now(UTC), DemoCommands(connect, workspace.user_id)
    if any(receipt is None and not never_sent(commands.for_intent(intent), now)
           for intent, receipt in rows):
        return True
    intents = {close_target(intent)[1] for intent, _ in rows}
    return any(order["intent_id"] in intents and order["status"] in ACTIVE_ORDER
               for order in workspace.store().orders(500))


class ReadOnlyFullBookBroker(Mt5LocalReadOnlyBroker):
    provenance = "MT5_LOCAL_READ_ONLY_FULL_BOOK"

    def __init__(self, path: Path, approval: ReadOnlyFullBookApproval,
                 device_id: str, now: datetime) -> None:
        super().__init__(path)
        try:
            state = DemoState.model_validate(self._data)
        except ValueError as exc:
            raise BrokerUnavailable("invalid read-only Demo book") from exc
        if not approval.permits(state, device_id, now):
            raise BrokerUnavailable("read-only Demo book is unapproved or stale")

    def spec(self) -> SymbolSpec:
        return replace(super().spec(), trade_allowed=False)


@dataclass
class Mt5DemoBroker(Mt5LocalReadOnlyBroker):
    """Read the terminal's full book, and enqueue one account-bound command."""

    path: Path
    commands: DemoCommands
    approval: DemoApproval
    device_id: str
    now: datetime
    uat_approval: DemoUatApproval | None = None
    smoke_approval: DemoSmokeApproval | None = None
    session_id: str | None = None  # 4B-2: stamped on ordinary commands at creation
    # Reads the owner's current daily loss limit (None = no current policy). A callable, so
    # the reservation reads it inside its own lock rather than trusting an earlier copy.
    owner_daily_loss: Callable[[], Decimal | None] | None = None
    # Set from the current session grant and policy, both of which must allow it.
    allow_unprotected: bool = False
    provenance = "MT5_DEMO"

    def spec(self) -> SymbolSpec:
        return replace(super().spec(), commission_round_per_side=True)

    def __post_init__(self) -> None:
        super().__init__(self.path)
        if self.uat_approval is not None and self.smoke_approval is not None:
            raise ExecutionNotAuthorized("Demo execution approval types conflict")
        if self.approval.device_id != self.device_id or (
            self._data.get("account_binding") != self.approval.account_binding
        ) or self._data.get("server") != self.approval.server or (
            self._data.get("broker_utc_offset_seconds") !=
            self.approval.broker_utc_offset_seconds
        ) or self._data.get("symbol_spec", {}).get("symbol") != self.approval.symbol:
            raise ExecutionNotAuthorized("Demo account or device binding mismatch")
        observed = datetime.fromisoformat(str(self._data.get("read_at_utc")))
        if observed.tzinfo is None or not timedelta(0) <= self.now - observed <= MAX_STATE_AGE:
            raise BrokerUnavailable("Demo broker book is stale")
        tick = datetime.fromisoformat(str(self._data.get("tick_at_utc")))
        if tick.tzinfo is None or not timedelta(0) <= self.now - tick <= MAX_STATE_AGE:
            raise BrokerUnavailable("Demo broker tick is stale")
        if self._data.get("history_complete") is not True:
            raise BrokerUnavailable("Demo order and deal history is incomplete")
        if self._data.get("symbol_spec", {}).get("trade_allowed") is not True:
            raise BrokerUnavailable("Demo symbol is read-only or commission is unreviewed")
        if self.cash_unverified():
            raise BrokerUnavailable(self.cash_unverified())
        for row in self._data.get("positions", []):
            row["intent_id"] = (
                self.commands.intent_for_comment(row.get("intent_comment", ""))
                if row.get("magic") == VSIGNAL_MAGIC else ""
            ) or ""
        self.positions()  # Unknown exposure must fail before a command is possible.
        if self.uat_approval is not None or self.smoke_approval is not None:
            approved = self.uat_approval or self.smoke_approval
            if (approved.user_id != self.commands.user_id
                or approved.device_id != self.device_id
                or approved.account_binding != self.approval.account_binding
                or approved.account_masked != self._data.get("login_masked")
                or self._data.get("pending_orders_total") != 0
                or self._data.get("positions_total") != 0):
                raise ExecutionNotAuthorized("Demo UAT account is not bound and flat")

    def trader_ready(self) -> bool:
        """The trader worker said, with this very book, that it can execute. The hub never can."""
        trader = self._data.get("trader") or {}
        return (trader.get("order_code") is True and trader.get("notify_code") is False
                and trader.get("algo_allowed") is True)

    def order_send(self, *, intent_id: str, direction: str, lot: Decimal,
                   sl: Decimal, tp: Decimal, reference_price: Decimal | None = None,
                   planned_risk: Decimal | None = None) -> BrokerAck:
        now = datetime.now(UTC)
        send_enabled = (DEMO_SMOKE_SEND_REVIEW_ID == self.smoke_approval.review_id
                        if self.smoke_approval is not None
                        else DEMO_SEND_AUTHORIZED and (
                            self.uat_approval is None
                            or DEMO_UAT_SEND_REVIEW_ID == self.uat_approval.review_id))
        if not send_enabled or not self.approval.current(now):
            raise ExecutionNotAuthorized("Demo sending is not authorized")
        if lot > self.approval.max_lot:
            raise ExecutionNotAuthorized("lot exceeds Demo approval")
        unprotected = planned_risk is not None
        if unprotected and (not self.allow_unprotected or planned_risk <= 0
                            or self.uat_approval or self.smoke_approval):
            raise ExecutionNotAuthorized("entries without SL/TP are not allowed here")
        quote = self.quote()
        if not timedelta(0) <= now - quote.at_utc <= timedelta(seconds=5):
            raise ExecutionNotAuthorized("Demo quote is older than five seconds")
        raw_spec = DemoSpec.model_validate(self._data["symbol_spec"])
        filling, minimum_stop = demo_order_rules(self._data["symbol_spec"])
        entry = quote.ask if direction == "BUY" else quote.bid
        if (quote.ask - quote.bid > self.approval.max_spread
            or (reference_price is not None and abs(entry - reference_price)
                > self.approval.max_deviation_points * raw_spec.point)):
            raise ExecutionNotAuthorized("Demo spread or plan-to-command price movement exceeds approval")
        request = build_order_request(
            intent_id=intent_id, direction=direction, lot=lot, sl=sl, tp=tp,
            quote=quote, spec=self.spec(), min_stop_distance=minimum_stop,
            filling=filling, deviation=self.approval.max_deviation_points,
            tick_size=raw_spec.tick_size, unprotected=unprotected,
        )
        payload = request.as_dict()
        # One bound covers plan-to-command movement; the second covers the EA timer.
        risk_anchor = reference_price if reference_price is not None else entry
        worst_entry = risk_anchor + (1 if direction == "BUY" else -1) * (
            2 * self.approval.max_deviation_points * raw_spec.point)
        worst_loss = (planned_risk if planned_risk is not None else
                      uat_planned_max_loss(direction, lot, worst_entry, sl, raw_spec, 0))
        payload.update(max_spread=str(min(self.approval.max_spread,
                                          self.smoke_approval.max_spread)
                                          if self.smoke_approval else self.approval.max_spread),
                       max_cash_loss=str(worst_loss),
                       execution_mode=str(raw_spec.execution_mode),
                       tick_size=str(raw_spec.tick_size))
        if unprotected:
            payload["unprotected"] = "1"
        if self.smoke_approval is not None:
            approved = self.smoke_approval
            spec = raw_spec
            cash_loss = worst_loss
            if (not approved.current(now) or approved.side != direction
                or approved.lot != lot or lot != Decimal("0.01")
                or sl - approved.sl != entry - approved.entry_quote
                or tp - approved.tp != entry - approved.entry_quote
                or abs(entry - approved.entry_quote) > approved.max_deviation_points * spec.point
                or approved.max_deviation_points != request.deviation
                or spec.commission_per_lot != Decimal("1.00")
                or approved.commission != self.spec().settled_commission(lot)
                or cash_loss > approved.max_cash_loss
                or quote.ask - quote.bid > approved.max_spread
                or intent_id != f"MT5_DEMO:SMOKE:{direction}:{approved.preview_issued_at_utc.isoformat()}"):
                raise ExecutionNotAuthorized("Demo transport order differs from owner approval")
            payload.update(uat_only="1", uat_review_id=approved.review_id, smoke_only="1")
        if self.uat_approval is not None:
            approved = self.uat_approval
            entry = quote.ask if direction == "BUY" else quote.bid
            spec = self.spec()
            cash_loss = uat_planned_max_loss(
                direction, lot, entry, sl,
                DemoSpec.model_validate(self._data["symbol_spec"]), request.deviation,
            )
            if (not approved.current(now) or approved.side != direction
                or approved.server != self.approval.server
                or approved.symbol != self.approval.symbol
                or approved.lot != lot or approved.sl != sl or approved.tp != tp
                or abs(approved.entry_quote - entry) > request.deviation * raw_spec.point
                or abs(quote.bid - approved.canonical_entry) > Decimal("0.50")
                or abs(quote.ask - approved.canonical_entry) > Decimal("0.50")
                or quote.ask - quote.bid > approved.max_spread
                or lot > approved.max_exposure_lots or cash_loss > approved.max_cash_loss
                or intent_id != f"MT5_DEMO:{approved.timeframe}:{direction}:{approved.bar_open_utc.isoformat()}"):
                raise ExecutionNotAuthorized("Demo UAT order differs from owner approval")
            payload["uat_only"] = "1"
            payload["uat_review_id"] = approved.review_id
        command_id = self.commands.queue(
            intent_id, payload, now,
            review_id=(self.smoke_approval.review_id if self.smoke_approval else
                       self.uat_approval.review_id if self.uat_approval else None),
            expires_at=self.smoke_approval.valid_until_utc if self.smoke_approval else None,
            session_id=None if payload.get("uat_only") == "1" else self.session_id,
        )
        return BrokerAck(accepted=True, retcode="QUEUED_UNCONFIRMED", ticket=command_id)

    def close_owned(self, intent_id: str, now: datetime, *, breach: bool = False) -> None:
        """Queue one bounded close for an identified VSignal position, never an unrelated trade.

        `breach` closes a position without a stop at its planned loss. A further attempt is
        made only after the earlier one certainly did not reach, or was refused by, the broker.
        """
        if not DEMO_SEND_AUTHORIZED or not self.approval.current(now):
            raise ExecutionNotAuthorized("Demo close sending is not authorized")
        position = next((p for p in self.positions() if p.intent_id == intent_id), None)
        if position is None or (now - position.opened_utc < timedelta(hours=24) and not (
                breach and position.sl <= 0)):
            raise BrokerUnavailable("no eligible VSignal position for timed close")
        earlier = self.commands.closes(intent_id)
        if earlier:
            last = earlier[-1]
            refused = last["receipt"] is not None and last["receipt"]["state"] == "REJECTED"
            if not (refused or never_sent(last, now)) or (
                    now - datetime.fromisoformat(last["created_utc"]) < timedelta(minutes=1)):
                return None
        key = f"{'guard' if breach else 'close'}:{intent_id}" + (
            f"#{len(earlier)}" if earlier else "")
        quote = self.quote()
        if not timedelta(0) <= now - quote.at_utc <= timedelta(seconds=5):
            raise BrokerUnavailable("Demo close quote is stale")
        filling, _ = demo_order_rules(self._data["symbol_spec"])
        raw_spec = DemoSpec.model_validate(self._data["symbol_spec"])
        if quote.ask - quote.bid > self.approval.max_spread:
            raise BrokerUnavailable("Demo close spread exceeds approval")
        self.commands.queue(key, {
            "action": "TRADE_ACTION_DEAL", "close_only": "1",
            "symbol": self.spec().symbol, "position": position.ticket,
            "type": "ORDER_TYPE_SELL" if position.direction == "BUY" else "ORDER_TYPE_BUY",
            "volume": str(position.lot),
            "price": str(quote.bid if position.direction == "BUY" else quote.ask),
            "deviation": self.approval.max_deviation_points, "magic": VSIGNAL_MAGIC,
            "max_spread": str(self.approval.max_spread),
            "execution_mode": str(raw_spec.execution_mode),
            "tick_size": str(raw_spec.tick_size),
            "comment": intent_comment(intent_id), "type_time": "ORDER_TIME_GTC",
            "type_filling": filling,
        }, now, session_id=self.session_id)
        return None

    def quote(self):
        from app.local_gold_broker import Quote

        return Quote(self._decimal("bid"), self._decimal("ask"),
                     datetime.fromisoformat(self._data["tick_at_utc"]))

    def account(self):
        return replace(super().account(), provenance="MT5_DEMO")

    def order_evidence(self, intent_id: str) -> OrderEvidence:
        command = self.commands.for_intent(intent_id)
        if command is None:
            return OrderEvidence("UNKNOWN", detail="No terminal command record")
        receipt = command["receipt"]
        comment = intent_comment(intent_id)
        try:
            confirmed_retcode = (f"{receipt['retcode_name']} {receipt['retcode']}"
                                 if receipt and receipt["state"] == "FILLED" else None)
            positions = self.positions()
            found = next((p for p in positions if p.intent_id == intent_id), None)
            if found:
                return OrderEvidence("OPEN", position=found, retcode=confirmed_retcode)
            deals = self._data.get("closed_deals", [])
            if not isinstance(deals, list):
                raise ValueError("invalid deal history")
            matching = [raw for raw in deals if raw.get("magic") == VSIGNAL_MAGIC
                        and raw.get("intent_comment") == comment]
            if self.commands.intent_for_comment(comment) != intent_id:
                return OrderEvidence("UNKNOWN", detail="broker comment identity is ambiguous")
            if matching:
                ids = {str(raw["position_id"]) for raw in matching}
                if len(ids) != 1:
                    return OrderEvidence("UNKNOWN", detail="conflicting broker position identities")
                volume = sum(Decimal(str(raw["volume"])) for raw in matching)
                if volume <= 0:
                    return OrderEvidence("UNKNOWN", detail="invalid close volume")
                deal = BrokerDeal(
                    ticket=ids.pop(), intent_id=intent_id,
                    exit_price=sum(Decimal(str(raw["exit_price"])) * Decimal(str(raw["volume"]))
                                   for raw in matching) / volume,
                    exit_reason=closing_kind(
                        [exit_kind(raw) for raw in matching],
                        any(close_target(item["intent_id"])[0] == "guard"
                            for item in self.commands.closes(intent_id))),
                    closed_utc=max(datetime.fromisoformat(raw["closed_utc"]) for raw in matching),
                    gross=sum(Decimal(str(raw["gross"])) for raw in matching),
                    fees=sum(Decimal(str(raw["fees"])) for raw in matching),
                )
                return OrderEvidence("CLOSED", deal=deal, retcode=confirmed_retcode)
            if never_sent(command, self.now) and self._history_covers(command):
                return OrderEvidence("ABSENT", detail="Not sent: command expired "
                                                      "before reaching the terminal.")
            if receipt and receipt["state"] == "REJECTED" and self._history_covers(command):
                if receipt["retcode_name"] != "NOT_SENT":
                    return OrderEvidence("ABSENT", detail=(
                        f"Rejected by broker: {receipt['retcode_name']} {receipt['retcode']}"))
                why = (self._data.get("ea_refusals") or {}).get(hashlib.sha256(
                    f"{self.commands.user_id}:{intent_id}".encode()).hexdigest())
                return OrderEvidence("ABSENT", detail=(
                    "Not sent to broker: the EA did not send it before expiry"
                    + (f" ({why}: {EA_REFUSALS.get(why, why)})" if why else "")
                    + ". The broker received nothing."))
        except (KeyError, TypeError, ValueError, ArithmeticError):
            return OrderEvidence("UNKNOWN", detail="Broker book or deal history malformed")
        return OrderEvidence(
            "UNKNOWN", detail="No matching position or deal; outcome remains unknown"
        )

    def _history_covers(self, command: dict) -> bool:
        try:
            start = datetime.fromisoformat(self._data["history_from_utc"])
            end = datetime.fromisoformat(self._data["history_through_utc"])
            return (start.tzinfo is not None and end.tzinfo is not None and
                    start <= datetime.fromisoformat(command["created_utc"]) <= end)
        except (KeyError, TypeError, ValueError):
            return False

    def positions(self) -> tuple[BrokerPosition, ...]:
        positions = super().positions()
        for raw, position in zip(self._data["positions"], positions, strict=True):
            if raw.get("direction") not in ("BUY", "SELL") or (
                raw.get("intent_id") and
                raw.get("intent_comment") != intent_comment(raw["intent_id"])
            ) or not position.lot.is_finite() or position.lot <= 0:
                raise BrokerUnavailable("invalid Demo position identity or volume")
        return positions
