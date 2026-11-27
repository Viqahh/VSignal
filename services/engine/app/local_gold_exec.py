"""Owner-local Gold execution: validated settings, risk gates, order lifecycle.

This module decides nothing about the market. `CrossAssetAnalysisService`
remains the only BUY/SELL/NO_TRADE authority; what arrives here is an
already-made decision that may be refused, never created or reversed.

Everything is deterministic and offline. The only executor wired in is the
simulated broker; the MT5 adapter refuses to send, by design.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_DOWN, ROUND_UP, Decimal, InvalidOperation
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.local_gold import period
from app.local_gold_broker import (
    BAR,
    BrokerAdapter,
    BrokerPosition,
    BrokerUnavailable,
    ExecutionNotAuthorized,
    SymbolSpec,
)

JAKARTA = ZoneInfo("Asia/Jakarta")
# A decision may only be acted on inside the bar after the one it was cut
# from. Anything older is a stale signal and is refused, not re-used.
MAX_SIGNAL_AGE = BAR * 2
EXEC_TIMEFRAMES = ("M15", "H1")
# A quote older than this is not a price an order may be planned against.
MAX_QUOTE_AGE = timedelta(seconds=60)


def signal_window(timeframe: str) -> timedelta:
    """The freshness window of a decision on its own timeframe: two of its bars."""
    return period(timeframe) * 2
# A decision bar may sit marginally ahead of the local clock without being a
# forgery; beyond this it is refused rather than explained away.
SIGNAL_CLOCK_SKEW = timedelta(seconds=90)
# Said in the UI and in every refusal: offline there is no broker session
# calendar, so "broker hours" is weekend-only knowledge, not a trading calendar.
BROKER_HOURS_NOTICE = (
    "Broker-hours mode. No verified session calendar is available offline, so only the "
    "weekend close is enforced; holidays and session breaks are not known."
)


class TimeframeSettings(BaseModel):
    """One timeframe's own parameters. A field left `None` uses the account-wide value."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    direction: Literal["BOTH", "BUY_ONLY", "SELL_ONLY"] | None = None
    exit_mode: Literal["MANUAL", "DYNAMIC", "NONE"] | None = None
    sl_distance: Decimal | None = Field(default=None, gt=0, le=500)
    tp_distance: Decimal | None = Field(default=None, gt=0, le=500)
    manual_lot: Decimal | None = Field(default=None, gt=0, le=50)
    max_trades_per_day: int | None = Field(default=None, ge=1, le=50)
    max_spread: Decimal | None = Field(default=None, gt=0, le=50)


# A preset only fixes risk controls and manual distances that already exist; it adds no
# signal rule. The 2026 research promoted no strategy, so neither preset is a validated
# edge: they trade less and risk less, nothing more. Everything a preset does not name
# (mode, side, session, auto timeframes, spread) stays the owner's own saved value.
PRESETS: dict[str, dict] = {
    "CONSERVATIVE": {
        "lot_mode": "RISK_PCT", "risk_per_trade_pct": Decimal("0.25"), "max_trades_per_day": 1,
        "max_concurrent": 1, "reentry_mode": "OFF", "exit_mode": "MANUAL",
        "daily_limit_unit": "PCT", "daily_loss_limit_pct": Decimal("1"),
        "daily_profit_target_pct": Decimal("1.5"),
    },
    "BALANCED": {
        "lot_mode": "RISK_PCT", "risk_per_trade_pct": Decimal("0.5"), "max_trades_per_day": 2,
        "max_concurrent": 1, "reentry_mode": "RISK_LIMITED", "exit_mode": "MANUAL",
        "daily_limit_unit": "PCT", "daily_loss_limit_pct": Decimal("2"),
        "daily_profit_target_pct": Decimal("3"),
    },
}
# Distances a preset uses per timeframe (pre-registered FIX_TF geometry).
PRESET_TIMEFRAMES = {
    "M15": {"sl_distance": Decimal("8"), "tp_distance": Decimal("12")},
    "H1": {"sl_distance": Decimal("16"), "tp_distance": Decimal("24")},
}
# RISK_LIMITED re-entry: hard stop count, and the share of the daily loss budget that
# realized loss plus the new order's stop-out may use.
RISK_LIMITED_MAX_STOPS = 3
RISK_LIMITED_SHARE = Decimal("0.5")


class ExecSettings(BaseModel):
    """Owner-configured execution policy. Rejected outright if inconsistent."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["DISABLED", "SIMULATED", "MT5_DEMO"] = "DISABLED"
    direction: Literal["BOTH", "BUY_ONLY", "SELL_ONLY"] = "BOTH"
    lot_mode: Literal["AUTO_COMPOUND", "MANUAL", "RISK_PCT"] = "AUTO_COMPOUND"
    manual_lot: Decimal = Field(default=Decimal("0.01"), gt=0, le=50)
    equity_divisor: Literal[100_000] = 100_000
    # NONE: no SL and no TP, the owner's explicit choice. Demo only, and only inside a native
    # session whose owner policy allows it (`plan_entry`, `Mt5DemoBroker.allow_unprotected`).
    exit_mode: Literal["MANUAL", "DYNAMIC", "NONE"] = "MANUAL"
    tp_distance: Decimal = Field(default=Decimal("6"), gt=0, le=500)
    sl_distance: Decimal = Field(default=Decimal("4"), gt=0, le=500)
    session_mode: Literal["BROKER_HOURS", "CUSTOM"] = "BROKER_HOURS"
    session_start: str = "08:00"
    session_end: str = "22:00"
    daily_profit_target_pct: Decimal = Field(default=Decimal("3"), gt=0, le=100)
    daily_loss_limit_pct: Decimal = Field(default=Decimal("2"), gt=0, le=100)
    max_trades_per_day: int = Field(default=2, ge=1, le=50)
    max_concurrent: int = Field(default=2, ge=1, le=2)
    cooldown_minutes_after_tp: Literal[60] = 60
    max_reentry_after_sl: int = Field(default=1, ge=0, le=10)
    close_after_24h: bool = False
    # Broker-quote and exposure limits, enforced in the plan and again under
    # the reservation lock.
    max_spread: Decimal = Field(default=Decimal("0.50"), gt=0, le=50)
    max_exposure_lots: Decimal = Field(default=Decimal("1.00"), gt=0, le=100)
    # G6 automatic SIMULATED execution. Off by default; when on, it acts only
    # on completed-bar cycles of the timeframes named here, one account-wide
    # ledger and risk budget across all of them.
    auto_execute: bool = False
    auto_timeframes: tuple[Literal["M15", "H1"], ...] = ("M15",)
    # Adaptive MVP. Every default below is the behavior that existed before it, so a
    # settings row saved by an earlier build means exactly what it meant then.
    strategy_profile: Literal["CUSTOM", "CONSERVATIVE", "BALANCED"] = "CUSTOM"
    rr_ratio: Literal["1", "2"] | None = None
    risk_per_trade_pct: Decimal = Field(default=Decimal("0.5"), gt=0, le=2)
    reentry_mode: Literal["LIMITED", "RISK_LIMITED", "OFF"] = "LIMITED"
    daily_limit_unit: Literal["PCT", "USD"] = "PCT"
    daily_profit_target_usd: Decimal = Field(default=Decimal("100"), gt=0, le=1_000_000)
    daily_loss_limit_usd: Decimal = Field(default=Decimal("50"), gt=0, le=1_000_000)
    m15: TimeframeSettings | None = None
    h1: TimeframeSettings | None = None
    # AUTO_COMPOUND: size from this capital plus what VSignal has realized since it was set,
    # never above the broker balance. None sizes from the balance, as before.
    starting_capital: Decimal | None = Field(default=None, gt=0, le=100_000_000)

    def effective(self, timeframe: str) -> ExecSettings:
        """The policy one timeframe's entry is actually judged against.

        CUSTOM: account-wide values with that timeframe's own overrides. A preset
        replaces the fields it names and ignores the overrides, which stay saved.
        `max_trades_per_day` here is the account-wide cap; the timeframe's own cap is
        an additional limit (`timeframe_trades`), never a wider one.
        """
        if self.strategy_profile != "CUSTOM":
            changes = {**PRESETS[self.strategy_profile],
                       **PRESET_TIMEFRAMES.get(timeframe, {})}
            # A preset never loosens what the owner already saved as a ceiling.
            for name in ("max_trades_per_day", "max_concurrent", "risk_per_trade_pct",
                         "daily_loss_limit_pct", "daily_profit_target_pct"):
                changes[name] = min(changes[name], getattr(self, name))
            if self.daily_limit_unit == "USD":
                for name in ("daily_limit_unit", "daily_loss_limit_pct",
                             "daily_profit_target_pct"):
                    del changes[name]
            if self.reentry_mode == "OFF":
                changes["reentry_mode"] = "OFF"
            effective = self.model_copy(update=changes)
        else:
            own = self.override(timeframe)
            effective = self.model_copy(update=own.model_dump(
                exclude_none=True, exclude={"max_trades_per_day"}) if own else {})
        if self.rr_ratio is not None and effective.exit_mode == "MANUAL":
            effective = effective.model_copy(update={
                "tp_distance": effective.sl_distance * Decimal(self.rr_ratio)})
        return effective

    def override(self, timeframe: str) -> TimeframeSettings | None:
        if self.strategy_profile != "CUSTOM":
            return None
        return {"M15": self.m15, "H1": self.h1}.get(timeframe)

    def reentry_allowance(self) -> int:
        """How many stops a day may have before re-entry ends, in this policy's mode."""
        return {"OFF": 0, "RISK_LIMITED": RISK_LIMITED_MAX_STOPS}.get(
            self.reentry_mode, self.max_reentry_after_sl)

    def timeframe_trades(self, timeframe: str) -> int | None:
        own = self.override(timeframe)
        return own.max_trades_per_day if own else None

    def daily_limits(self, anchor: Decimal) -> tuple[Decimal, Decimal]:
        """(loss budget, profit target) in account currency for a day-open equity."""
        if self.daily_limit_unit == "USD":
            return self.daily_loss_limit_usd, self.daily_profit_target_usd
        cent = Decimal("0.01")
        return ((anchor * self.daily_loss_limit_pct / Decimal(100)).quantize(cent),
                (anchor * self.daily_profit_target_pct / Decimal(100)).quantize(cent))

    @field_validator("session_start", "session_end")
    @classmethod
    def _clock(cls, value: str) -> str:
        try:
            time.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("session times must be HH:MM") from exc
        return value

    @model_validator(mode="after")
    def _coherent(self) -> ExecSettings:
        if self.session_mode == "CUSTOM" and self.session_start == self.session_end:
            raise ValueError("custom session must span a non-zero window")
        # A protective stop is mandatory, so a stop that is not tighter than
        # the target would make every trade a guaranteed loss on noise.
        if self.rr_ratio is None and self.sl_distance >= self.tp_distance * 5:
            raise ValueError("stop distance is implausibly wide against the target")
        for frame in (self.m15, self.h1):
            if self.rr_ratio is None and frame and (frame.sl_distance or self.sl_distance) >= (
                frame.tp_distance or self.tp_distance
            ) * 5:
                raise ValueError("stop distance is implausibly wide against the target")
        for timeframe in ("M15", "H1"):
            if self.effective(timeframe).tp_distance > 500:
                raise ValueError(f"{timeframe} target distance exceeds 500")
        if not self.auto_timeframes or len(set(self.auto_timeframes)) != len(
            self.auto_timeframes
        ):
            raise ValueError("automatic timeframes must be a non-empty set")
        return self

    def as_dict(self) -> dict:
        return json.loads(self.model_dump_json())


@dataclass(frozen=True)
class ExecSignal:
    """A canonical decision handed to the executor. Never produced here."""

    direction: str
    bar_open_utc: datetime | None
    entry: Decimal | None
    verification: str
    nonce: str | None
    # The timeframe whose completed bar produced this decision. It sets the
    # freshness window and is part of the intent identity, so an M15 and an
    # H1 decision on the same timestamp are never the same order.
    timeframe: str = "M15"


@dataclass(frozen=True)
class Gate:
    name: str
    state: Literal["PASS", "BLOCK", "INFO"]
    detail: str

    def as_dict(self) -> dict:
        return {"name": self.name, "state": self.state, "detail": self.detail}


@dataclass(frozen=True)
class Plan:
    gates: tuple[Gate, ...]
    lot: Decimal | None
    sl: Decimal | None
    tp: Decimal | None
    reference_price: Decimal | None
    # The day's cash ceiling this plan was sized against. The reservation
    # re-checks it under lock, so it travels with the plan.
    risk_budget: Decimal = Decimal("0")
    # Set only for an entry without a stop: the cash it is charged against the daily budget.
    planned_risk: Decimal | None = None

    @property
    def allowed(self) -> bool:
        return all(gate.state != "BLOCK" for gate in self.gates)

    @property
    def refusals(self) -> tuple[str, ...]:
        return tuple(gate.detail for gate in self.gates if gate.state == "BLOCK")

    def as_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "gates": [gate.as_dict() for gate in self.gates],
            "lot": str(self.lot) if self.lot is not None else None,
            "sl": str(self.sl) if self.sl is not None else None,
            "tp": str(self.tp) if self.tp is not None else None,
            "reference_price": str(self.reference_price)
            if self.reference_price is not None
            else None,
            "risk_budget": str(self.risk_budget),
        }


# --- position sizing ---------------------------------------------------------


def round_down_to_step(volume: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        raise ValueError("volume step must be positive")
    return (volume // step) * step


def auto_lot(capital: Decimal, divisor: int, spec: SymbolSpec) -> tuple[Decimal | None, str]:
    """`balance / 100000`, rounded DOWN to the broker's volume step.

    Risk is never raised to reach the broker minimum: a result below it is a
    refusal with the arithmetic shown, not a silent promotion to `volume_min`.
    """
    if divisor <= 0:
        return None, "Balance divisor must be positive."
    raw = capital / Decimal(divisor)
    stepped = round_down_to_step(raw, spec.volume_step)
    if stepped < spec.volume_min:
        return None, (
            f"Balance {capital} / {divisor} = "
            f"{raw.quantize(Decimal('0.0001'), rounding=ROUND_DOWN)} lot, which rounds "
            f"down to {stepped} — below the broker minimum {spec.volume_min}. The order is "
            f"blocked. Raising the lot to the minimum would increase risk beyond the setting, "
            f"so it is never done automatically."
        )
    if stepped > spec.volume_max:
        return spec.volume_max, (
            f"Capped at the broker maximum volume {spec.volume_max}."
        )
    return stepped, f"Balance {capital} / {divisor} rounded down to {stepped} lot."


def loss_per_lot(sl_distance: Decimal, spec: SymbolSpec) -> Decimal:
    """Cash lost per lot if the protective stop is reached, commission included."""
    return sl_distance * spec.contract_size + spec.commission_per_lot


def risk_cap(remaining_budget: Decimal, sl_distance: Decimal, spec: SymbolSpec) -> Decimal:
    """Largest volume whose stop-out stays inside the remaining cash budget."""
    per_lot = loss_per_lot(sl_distance, spec)
    if per_lot <= 0 or remaining_budget <= 0:
        return Decimal("0")
    cap = min(round_down_to_step(remaining_budget / per_lot, spec.volume_step),
              spec.volume_max)
    while cap > 0 and (sl_distance * cap * spec.contract_size
                       + spec.settled_commission(cap)) > remaining_budget:
        cap -= spec.volume_step
    return cap


def sizing_capital(
    store: ExecStore, settings: ExecSettings, balance: Decimal, account_mode: str,
) -> tuple[Decimal, str]:
    """What AUTO_COMPOUND sizes from. Never more than the broker actually holds."""
    if settings.starting_capital is None:
        return balance, ""
    mode = "SIMULATED" if account_mode == "SIMULATED" else "MT5_DEMO"
    realized = store.realized_since(mode, store.state("capital_since"))
    capital = min(balance, max(Decimal("0"), settings.starting_capital + realized))
    return capital, (f" Capital is {settings.starting_capital} plus {realized} realized since it "
                     f"was set, at most the balance {balance}.")


UNRESOLVED = ("RESERVED", "OPEN", "UNCERTAIN")
STOPS = ("SL", "AMBIGUOUS_SL_ASSUMED", "LOSS_GUARD", "STOP_OUT", "UNKNOWN", "OTHER")
# What starts the pause after a target: a target, or an exit the broker did not name.
TARGET_LIKE = ("TP", "UNKNOWN", "OTHER")
# A RESERVED intent younger than this may still have its send in flight in
# another process, so reconciliation leaves it alone: asking the broker about
# it now would find it absent and release a claim that is about to be filled.
RESERVATION_GRACE = timedelta(seconds=30)
# An entry counts against the day as soon as it is claimed, not once it is
# confirmed: a reservation the broker may already be holding has spent the
# day's allowance whatever its outcome turns out to be.
DAY_ENTRIES = (*UNRESOLVED, "CLOSED")


def order_risk(
    lot: Decimal, entry: Decimal, stop: Decimal, spec: SymbolSpec
) -> Decimal:
    """Cash this order loses if its protective stop is reached, fees included."""
    return (abs(entry - stop) * lot * spec.contract_size
            + spec.settled_commission(lot)).quantize(Decimal("0.01"), rounding=ROUND_UP)


def _exposure(db, spec: SymbolSpec, day: str) -> dict:
    """Risk already committed, read inside the caller's transaction.

    Committed risk is the stop-out cost of every intent the broker may
    still be holding -- open, reserved, or of unknown outcome -- not only
    of confirmed positions. An intent whose fate is unknown is counted as
    live, because treating it as free would let the next order exceed the
    daily ceiling exactly when the engine can least afford it.
    """
    committed = Decimal("0")
    live = 0
    lots = Decimal("0")
    unpriced = 0
    directions: set[str] = set()
    for lot, entry, stop, direction, risk in db.execute(
        f"SELECT lot, entry, sl, direction, risk FROM exec_orders WHERE status IN "  # noqa: S608
        f"({', '.join('?' * len(UNRESOLVED))})",
        UNRESOLVED,
    ).fetchall():
        live += 1
        directions.add(direction)
        try:
            lots += Decimal(lot)
            committed += (Decimal(risk) if risk is not None else
                          order_risk(Decimal(lot), Decimal(entry), Decimal(stop), spec))
        except (ArithmeticError, TypeError, ValueError):
            # A live intent whose risk cannot be computed is not free risk.
            # It is counted so the reservation can refuse rather than treat
            # the unknown as zero.
            unpriced += 1
    (day_entries,) = db.execute(
        f"SELECT COUNT(*) FROM exec_orders WHERE trade_day=? AND status IN "  # noqa: S608
        f"({', '.join('?' * len(DAY_ENTRIES))})",
        (day, *DAY_ENTRIES),
    ).fetchone()
    frame_entries = dict(db.execute(
        f"SELECT timeframe, COUNT(*) FROM exec_orders WHERE trade_day=? AND status IN "  # noqa: S608
        f"({', '.join('?' * len(DAY_ENTRIES))}) GROUP BY timeframe",
        (day, *DAY_ENTRIES),
    ).fetchall())
    realized = Decimal("0")
    for net, in db.execute(
        "SELECT net FROM exec_orders WHERE trade_day=? AND status='CLOSED' AND net IS NOT NULL",
        (day,),
    ).fetchall():
        try:
            realized += Decimal(net)
        except ArithmeticError:
            continue
    return {
        "committed": committed,
        "live_intents": live,
        "live_lots": lots,
        "live_directions": directions,
        "unpriced": unpriced,
        "day_entries": day_entries,
        "timeframe_entries": frame_entries,
        "realized": realized,
        "used": committed + max(-realized, Decimal("0")),
    }


def _stops_today(db, day: str) -> tuple[int, Decimal | None, set[str]]:
    """Stops of the day, the last stopped lot and the stopped decision bars, read in the
    caller's transaction so a reservation sees what was settled a moment before it."""
    rows = db.execute(
        "SELECT lot, signal_bar FROM exec_orders WHERE trade_day=? AND status='CLOSED' "
        f"AND net IS NOT NULL AND exit_reason IN ({','.join('?' * len(STOPS))}) ORDER BY closed",
        (day, *STOPS),
    ).fetchall()
    return (len(rows), Decimal(rows[-1][0]) if rows else None,
            {row[1] for row in rows if row[1]})


def reentry_ceiling(
    risk_budget: Decimal, account_mode: str,
    owner_daily_loss: Callable[[], Decimal | None] | None,
) -> Decimal | None:
    """Half of the strictest applicable daily loss limit: the saved setting's and, for a
    Demo account, the owner policy's. None when a Demo account has no readable current
    owner limit: an unknown limit is refused, never treated as absent.
    """
    if account_mode == "MT5_DEMO":
        owner = owner_daily_loss() if owner_daily_loss is not None else None
        if owner is None:
            return None
        risk_budget = min(risk_budget, owner)
    return (risk_budget * RISK_LIMITED_SHARE).quantize(Decimal("0.01"), rounding=ROUND_DOWN)


def external_positions(
    store: ExecStore, positions: tuple[BrokerPosition, ...]
) -> tuple[BrokerPosition, ...]:
    """Broker positions this ledger did not open or no longer tracks as live.

    They are real exposure on the same account all the same: they count
    against concurrency, volume and the risk budget, and one without a
    protective stop has unbounded risk, so it blocks every new entry.
    """
    live = store.live_intent_ids()
    return tuple(item for item in positions if item.intent_id not in live)


def external_risk(
    positions: tuple[BrokerPosition, ...], spec: SymbolSpec
) -> tuple[Decimal, Decimal, int]:
    """Stop-out cost and volume of positions outside the ledger, and how many have no stop."""
    risk = Decimal("0")
    lots = Decimal("0")
    unbounded = 0
    for item in positions:
        lots += item.lot
        if item.sl <= 0:
            unbounded += 1
            continue
        risk += order_risk(item.lot, item.entry, item.sl, spec)
    return risk, lots, unbounded


def required_margin(lot: Decimal, price: Decimal, spec: SymbolSpec, leverage: int) -> Decimal:
    if leverage <= 0:
        raise ValueError("leverage must be positive")
    return (lot * spec.contract_size * price) / Decimal(leverage)


# --- session ------------------------------------------------------------------


def in_session(now: datetime, settings: ExecSettings) -> bool:
    """Broker-hours mode means every hour the market is open, not forced 24/7.

    Offline there is no broker calendar, so weekend is the one thing that can
    be stated without inventing an approval: Saturday and all but the late
    Sunday open are closed.
    """
    local = now.astimezone(JAKARTA)
    weekday = local.weekday()
    if weekday == 5 or (weekday == 6 and local.hour < 5):
        return False
    if settings.session_mode == "BROKER_HOURS":
        return True
    start = time.fromisoformat(settings.session_start)
    end = time.fromisoformat(settings.session_end)
    current = local.time()
    if start <= end:
        return start <= current < end
    return current >= start or current < end


def trading_day(now: datetime) -> date:
    return now.astimezone(JAKARTA).date()


# --- durable store ------------------------------------------------------------


class ExecStore:
    """Append-mostly order ledger in the owner's existing local journal."""

    def __init__(self, connect) -> None:
        self._connect = connect
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS exec_state (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS exec_orders (
                    intent_id TEXT PRIMARY KEY,
                    created TEXT NOT NULL, trade_day TEXT NOT NULL,
                    account_mode TEXT NOT NULL, direction TEXT NOT NULL,
                    lot TEXT NOT NULL, entry TEXT, planned_entry TEXT, sl TEXT, tp TEXT,
                    status TEXT NOT NULL, retcode TEXT, ticket TEXT,
                    refusals TEXT NOT NULL DEFAULT '[]',
                    signal_bar TEXT, signal_nonce TEXT,
                    closed TEXT, exit_price TEXT, exit_reason TEXT,
                    gross TEXT, fees TEXT, net TEXT);
                CREATE TABLE IF NOT EXISTS exec_auto_attempts (
                    timeframe TEXT NOT NULL, bar_open TEXT NOT NULL,
                    nonce TEXT NOT NULL, direction TEXT NOT NULL,
                    claimed TEXT NOT NULL, outcome TEXT, intent_id TEXT, detail TEXT,
                    PRIMARY KEY (timeframe, bar_open));
                """
            )
            # Ledgers written before G6 carry no timeframe or origin. Every row
            # they hold was an M15, owner-submitted entry.
            columns = {row[1] for row in db.execute("PRAGMA table_info(exec_orders)")}
            if "timeframe" not in columns:
                db.execute("ALTER TABLE exec_orders ADD COLUMN timeframe TEXT NOT NULL "
                           "DEFAULT 'M15'")
            if "origin" not in columns:
                db.execute("ALTER TABLE exec_orders ADD COLUMN origin TEXT NOT NULL "
                           "DEFAULT 'MANUAL'")
            if "planned_entry" not in columns:
                db.execute("ALTER TABLE exec_orders ADD COLUMN planned_entry TEXT")
            if "profile" not in columns:
                db.execute("ALTER TABLE exec_orders ADD COLUMN profile TEXT NOT NULL "
                           "DEFAULT 'CUSTOM'")
            if "risk" not in columns:
                db.execute("ALTER TABLE exec_orders ADD COLUMN risk TEXT")

    def state(self, key: str, default: str = "") -> str:
        with self._connect() as db:
            row = db.execute("SELECT value FROM exec_state WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def set_state(self, key: str, value: str) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO exec_state VALUES (?, ?)", (key, value))

    def settings(self) -> ExecSettings:
        raw = self.state("settings")
        if not raw:
            return ExecSettings()
        try:
            return ExecSettings.model_validate_json(raw)
        except ValueError:
            # A ledger that cannot be parsed must not silently widen risk.
            return ExecSettings()

    def save_settings(self, settings: ExecSettings) -> None:
        if settings.starting_capital != self.settings().starting_capital:
            self.set_state("capital_since", datetime.now(UTC).isoformat())
        self.set_state("settings", settings.model_dump_json())

    def killed(self) -> bool:
        return self.state("kill_switch", "1") == "1"

    def set_killed(self, killed: bool) -> None:
        self.set_state("kill_switch", "1" if killed else "0")

    def connection(self) -> dict:
        raw = self.state("connection")
        try:
            value = json.loads(raw) if raw else {}
        except ValueError:
            value = {}
        return value if isinstance(value, dict) else {}

    def set_connection(self, value: dict | None) -> None:
        self.set_state("connection", json.dumps(value) if value else "")

    def record_block(
        self, *, signal: ExecSignal, settings: ExecSettings, plan: Plan, now: datetime,
        account_mode: str, origin: str = "MANUAL",
    ) -> str:
        intent_id = f"blocked-{uuid.uuid4().hex}"
        with self._connect() as db:
            db.execute(
                "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
                " lot, entry, planned_entry, sl, tp, status, refusals, signal_bar, signal_nonce, timeframe,"
                " origin, profile)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'BLOCKED', ?, ?, ?, ?, ?, ?)",
                (
                    intent_id, now.isoformat(), trading_day(now).isoformat(), account_mode,
                    signal.direction, str(plan.lot or Decimal("0")),
                    None,  # never filled: no executed price
                    str(plan.reference_price) if plan.reference_price else None,
                    str(plan.sl) if plan.sl else None, str(plan.tp) if plan.tp else None,
                    json.dumps(list(plan.refusals)),
                    signal.bar_open_utc.isoformat() if signal.bar_open_utc else None,
                    signal.nonce, signal.timeframe, origin, settings.strategy_profile,
                ),
            )
        return intent_id

    def decision_used(self, nonce: str | None) -> bool:
        """Has this decision already reached the broker?

        Identity is the evidence nonce alone, never the bar timestamp. A
        timestamp can be shifted by a replay, a clock or a caller; the nonce
        is what the verification contract issued for one decision, so it is
        what a replay cannot change without becoming a different decision.
        """
        if not nonce:
            return False
        with self._connect() as db:
            row = db.execute(
                "SELECT 1 FROM exec_orders WHERE signal_nonce=? "
                "AND status NOT IN ('BLOCKED', 'NOT_PLACED') LIMIT 1",
                (nonce,),
            ).fetchone()
        return row is not None

    def live_intent_ids(self) -> set[str]:
        with self._connect() as db:
            rows = db.execute(
                f"SELECT intent_id FROM exec_orders WHERE status IN "  # noqa: S608
                f"({', '.join('?' * len(UNRESOLVED))})",
                UNRESOLVED,
            ).fetchall()
        return {row[0] for row in rows}

    # --- automatic execution attempts (G6) ----------------------------------

    def claim_auto(
        self, *, timeframe: str, bar_open: datetime, nonce: str, direction: str, now: datetime
    ) -> bool:
        """Claim the one automatic attempt a completed bar of a timeframe may have.

        Durable and atomic: a restart, a retry or a second concurrent loop
        finds the claim and does nothing. A claim left without an outcome by
        a crash is never retried -- a missed simulated entry is safe, a
        doubled one is not -- and any intent it reserved is resolved by
        reconciliation, not by a second attempt.
        """
        with self._connect() as db:
            cursor = db.execute(
                "INSERT OR IGNORE INTO exec_auto_attempts "
                "(timeframe, bar_open, nonce, direction, claimed) VALUES (?, ?, ?, ?, ?)",
                (timeframe, bar_open.isoformat(), nonce, direction, now.isoformat()),
            )
            return cursor.rowcount == 1

    def auto_claimed(self, timeframe: str, bar_open: datetime) -> bool:
        with self._connect() as db:
            return db.execute(
                "SELECT 1 FROM exec_auto_attempts WHERE timeframe=? AND bar_open=?",
                (timeframe, bar_open.isoformat()),
            ).fetchone() is not None

    def finish_auto(
        self, *, timeframe: str, bar_open: datetime, outcome: str,
        intent_id: str | None, detail: str,
    ) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE exec_auto_attempts SET outcome=?, intent_id=?, detail=? "
                "WHERE timeframe=? AND bar_open=? AND outcome IS NULL",
                (outcome, intent_id, detail[:600], timeframe, bar_open.isoformat()),
            )

    def auto_attempts(self, limit: int = 20) -> list[dict]:
        columns = ("timeframe", "bar_open", "nonce", "direction", "claimed", "outcome",
                   "intent_id", "detail")
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {', '.join(columns)} FROM exec_auto_attempts "  # noqa: S608
                "ORDER BY claimed DESC, timeframe LIMIT ?",
                (limit,),
            ).fetchall()
        result = []
        for row in rows:
            record = dict(zip(columns, row, strict=True))
            record["nonce"] = (record["nonce"] or "")[:12]
            # A claim with no outcome was interrupted before it finished.
            record["outcome"] = record["outcome"] or "INTERRUPTED"
            result.append(record)
        return result

    def realized_since(self, account_mode: str, since: str) -> Decimal:
        with self._connect() as db:
            rows = db.execute("SELECT net FROM exec_orders WHERE account_mode=? AND "
                              "status='CLOSED' AND net IS NOT NULL AND closed>=?",
                              (account_mode, since)).fetchall()
        return sum((Decimal(row[0]) for row in rows), Decimal("0"))

    def exposure(self, spec: SymbolSpec, now: datetime) -> dict:
        """Committed stop-out risk and realized P/L, read outside a transaction.

        The pre-trade view and the reservation use the same arithmetic; only
        the reservation's reading is authoritative, because only it is taken
        under the lock that decides the race.
        """
        with self._connect() as db:
            return _exposure(db, spec, trading_day(now).isoformat())

    def reserve_intent(
        self,
        *,
        signal: ExecSignal,
        plan: Plan,
        now: datetime,
        account_mode: str,
        spec: SymbolSpec,
        risk_budget: Decimal,
        settings: ExecSettings,
        external: tuple[BrokerPosition, ...] = (),
        origin: str = "MANUAL",
        entry_buffer: Decimal = Decimal("0"),
        owner_daily_loss: Callable[[], Decimal | None] | None = None,
    ) -> tuple[str | None, str]:
        """Claim a durable, unique intent for one decision before anything is sent.

        Every check whose answer another caller could change -- the kill
        switch, the saved policy, duplicate suppression, decision reuse, the
        concurrent-position cap, the daily entry cap and the aggregate risk
        ceiling -- is decided inside one immediate transaction against the
        persisted state, so two requests racing each other cannot both pass a
        check only one of them should: whichever commits first is the one the
        other then sees. `plan_entry` evaluates the same rules beforehand so
        the owner can see them, but that evaluation is a preview; this is the
        decision.

        `settings` is the policy the plan was made against. If the saved
        policy has moved on, the plan is stale and the reservation fails
        closed rather than sending an order the current policy never sized.
        """
        bar = signal.bar_open_utc.isoformat() if signal.bar_open_utc else now.isoformat()
        intent_id = f"{account_mode}:{signal.timeframe}:{signal.direction}:{bar}"
        assert plan.lot is not None and plan.sl is not None and plan.reference_price is not None
        worst_entry = plan.reference_price + (entry_buffer if signal.direction == "BUY"
                                               else -entry_buffer)
        risk = (plan.planned_risk if plan.planned_risk is not None
                else order_risk(plan.lot, worst_entry, plan.sl, spec))
        outside_risk, outside_lots, unbounded = external_risk(external, spec)
        day = trading_day(now).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            kill = db.execute(
                "SELECT value FROM exec_state WHERE key='kill_switch'"
            ).fetchone()
            if kill is not None and kill[0] == "1":
                return None, (
                    "The kill switch is engaged. It was read under the reservation lock, so an "
                    "entry planned a moment earlier is refused rather than sent."
                )
            saved = db.execute("SELECT value FROM exec_state WHERE key='settings'").fetchone()
            try:
                live = ExecSettings.model_validate_json(saved[0]) if saved else ExecSettings()
            except ValueError:
                # An unreadable policy row must not widen risk, so it reads as
                # the default, which is DISABLED and refuses below.
                live = ExecSettings()
            if (live.mode not in ("SIMULATED", "MT5_DEMO")
                and not (origin == "DEMO_TRANSPORT_SMOKE" and live.mode == "DISABLED"
                         and not live.auto_execute and account_mode == "MT5_DEMO")):
                return None, (
                    f"The saved execution policy is {live.mode}. No order is placed."
                )
            if live.model_dump_json() != settings.model_dump_json():
                return None, (
                    "The saved execution policy changed after this entry was planned. The plan "
                    "is stale, so it is refused rather than sent under a policy that never "
                    "sized it. Plan again."
                )
            if db.execute(
                "SELECT 1 FROM exec_orders WHERE intent_id=?", (intent_id,)
            ).fetchone():
                return None, "An intent for this decision bar already exists."
            if signal.nonce and db.execute(
                "SELECT 1 FROM exec_orders WHERE signal_nonce=? "
                "AND status NOT IN ('BLOCKED', 'NOT_PLACED') LIMIT 1",
                (signal.nonce,),
            ).fetchone():
                return None, "This decision has already been acted on."
            live = live.effective(signal.timeframe)
            exposure = _exposure(db, spec, day)
            frame_cap = settings.timeframe_trades(signal.timeframe)
            frame_entries = exposure["timeframe_entries"].get(signal.timeframe, 0)
            if frame_cap is not None and frame_entries >= frame_cap:
                return None, (
                    f"{frame_entries} of {frame_cap} {signal.timeframe} entries for {day} "
                    "(Asia/Jakarta) are already claimed."
                )
            if exposure["unpriced"] or unbounded:
                return None, (
                    "Committed risk cannot be computed: a live intent or a broker position has no "
                    "price or no protective stop. Unknown exposure is never treated as zero."
                )
            occupied = exposure["live_intents"] + len(external)
            if occupied >= live.max_concurrent:
                return None, (
                    f"{occupied} unresolved intent(s) or broker position(s) already hold the "
                    f"{live.max_concurrent} concurrent-position slot(s), across every timeframe. "
                    "An order the broker may be holding is not free capacity, so this one is "
                    "refused."
                )
            if exposure["live_lots"] + outside_lots + plan.lot > live.max_exposure_lots:
                return None, (
                    f"Maximum exposure: {exposure['live_lots'] + outside_lots} lot already "
                    f"live, so a further {plan.lot} would exceed the "
                    f"{live.max_exposure_lots} lot limit."
                )
            if exposure["day_entries"] >= live.max_trades_per_day:
                return None, (
                    f"{exposure['day_entries']} of {live.max_trades_per_day} entries for "
                    f"{day} (Asia/Jakarta) are already claimed. The daily cap counts a claimed "
                    "entry, not only a confirmed one, so this one is refused."
                )
            # Re-entry is decided here, not only previewed: a stop settled, or another
            # timeframe reserved, after this entry was planned must count.
            stops, stopped_lot, stopped_bars = _stops_today(db, day)
            if stops:
                allowed = live.reentry_allowance()
                if stops > allowed:
                    return None, (
                        f"{stops} stop(s) today and re-entry {live.reentry_mode} allows {allowed}. "
                        "Read under the reservation lock."
                    )
                if signal.bar_open_utc and bar in stopped_bars:
                    return None, "This decision bar was already stopped out today."
                if live.reentry_mode == "RISK_LIMITED":
                    ceiling = reentry_ceiling(risk_budget, account_mode, owner_daily_loss)
                    if ceiling is None:
                        return None, (
                            "Risk-limited re-entry: no current owner daily loss limit could be "
                            "read, so the ceiling is unknown."
                        )
                    if plan.lot > stopped_lot:
                        return None, (
                            f"Risk-limited re-entry: {plan.lot} lot exceeds the {stopped_lot} lot "
                            "that was stopped. Lot is never increased to recover."
                        )
                    if exposure["used"] + outside_risk + risk > ceiling:
                        return None, (
                            f"Risk-limited re-entry: {exposure['used'] + outside_risk} already "
                            f"lost or at risk plus {risk} exceeds {ceiling}, half the "
                            "strictest applicable daily loss limit."
                        )
            if exposure["used"] + outside_risk + risk > risk_budget:
                return None, (
                    f"Aggregate risk ceiling: {exposure['committed'] + outside_risk} already "
                    f"committed to live intents and positions and "
                    f"{max(-exposure['realized'], Decimal('0'))} realized loss, "
                    f"so a further {risk} would exceed the {risk_budget} daily budget."
                )
            opposite = {"BUY": "SELL", "SELL": "BUY"}.get(signal.direction)
            if opposite in exposure["live_directions"] or any(
                item.direction == opposite for item in external
            ):
                return None, (
                    f"A live {opposite} position or intent exists on this account. An opposite "
                    "entry from another timeframe would hedge rather than trade, so it is refused."
                )
            db.execute(
                "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
                " lot, entry, planned_entry, sl, tp, status, signal_bar, signal_nonce, timeframe, origin,"
                " profile, risk) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'RESERVED', ?, ?, ?, ?, ?, ?)",
                (
                    intent_id, now.isoformat(), trading_day(now).isoformat(), account_mode,
                    signal.direction, str(plan.lot), str(worst_entry), str(plan.reference_price),
                    str(plan.sl), str(plan.tp),
                    signal.bar_open_utc.isoformat() if signal.bar_open_utc else None,
                    signal.nonce, signal.timeframe, origin, live.strategy_profile,
                    str(plan.planned_risk) if plan.planned_risk is not None else None,
                ),
            )
        return intent_id, "Reserved."

    # The only columns a lifecycle step may rewrite. `mark` interpolates the
    # column names into SQL, so the set is closed here rather than trusted
    # from a caller: a future caller passing a name through would otherwise
    # be writing SQL.
    MUTABLE = frozenset({
        "status", "retcode", "ticket", "refusals", "entry", "lot", "sl", "tp",
        "closed", "exit_price", "exit_reason", "gross", "fees", "net",
    })

    def mark(self, intent_id: str, **fields: str | None) -> None:
        if not fields:
            return
        unknown = set(fields) - self.MUTABLE
        if unknown:
            raise ValueError(f"not a mutable order column: {sorted(unknown)}")
        assignment = ", ".join(f"{key}=?" for key in fields)
        with self._connect() as db:
            db.execute(
                f"UPDATE exec_orders SET {assignment} WHERE intent_id=?",
                (*fields.values(), intent_id),
            )

    def orders(self, limit: int = 200) -> list[dict]:
        columns = (
            "intent_id", "created", "trade_day", "account_mode", "direction", "lot", "entry",
            "planned_entry",
            "sl", "tp", "status", "retcode", "ticket", "refusals", "signal_bar", "signal_nonce",
            "closed", "exit_price", "exit_reason", "gross", "fees", "net", "timeframe", "origin",
            "profile", "risk",
        )
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {', '.join(columns)} FROM exec_orders ORDER BY created DESC LIMIT ?",
                (limit,),
            ).fetchall()
        result = []
        for row in rows:
            record = dict(zip(columns, row, strict=True))
            try:
                record["refusals"] = json.loads(record["refusals"] or "[]")
            except ValueError:
                record["refusals"] = []
            result.append(record)
        return result

    def day_rows(self, day: date) -> list[dict]:
        return [row for row in self.orders(500) if row["trade_day"] == day.isoformat()]

    def last_target_close(self) -> str | None:
        with self._connect() as db:
            return db.execute(
                "SELECT MAX(closed) FROM exec_orders WHERE status='CLOSED' "
                "AND exit_reason IN (?, ?, ?)", TARGET_LIKE,
            ).fetchone()[0]

    def clear(self) -> None:
        """Drop the ledger and the day anchors.

        Settings, the connection and the kill switch survive: a safety state
        the owner engaged is never released by a data operation.
        """
        with self._connect() as db:
            db.execute("DELETE FROM exec_orders")
            db.execute("DELETE FROM exec_auto_attempts")
            db.execute(
                "DELETE FROM exec_state "
                "WHERE key NOT IN ('settings', 'connection', 'kill_switch')"
            )


# --- gates --------------------------------------------------------------------


def _day_stats(store: ExecStore, now: datetime) -> dict:
    rows = store.day_rows(trading_day(now))
    executed = [row for row in rows if row["status"] in ("OPEN", "CLOSED")]
    closed = [row for row in rows if row["status"] == "CLOSED" and row["net"]]
    realized = sum((Decimal(row["net"]) for row in closed), Decimal("0"))
    return {
        "entries": len(executed),
        "closed": len(closed),
        "realized": realized,
        "stops": sum(1 for row in closed if row["exit_reason"] in STOPS),
        "targets": sum(1 for row in closed if row["exit_reason"] == "TP"),
        "blocked": sum(1 for row in rows if row["status"] == "BLOCKED"),
        "last_target_close": max(
            (row["closed"] for row in closed if row["exit_reason"] in TARGET_LIKE), default=None
        ),
        "last_stop_lot": max(
            ((row["closed"] or "", row["lot"]) for row in closed
             if row["exit_reason"] in STOPS),
            default=("", None),
        )[1],
        "last_stop_bar": max(
            (row["signal_bar"] or "" for row in closed
             if row["exit_reason"] in STOPS),
            default="",
        ),
    }


def plan_entry(
    *,
    store: ExecStore,
    broker: BrokerAdapter,
    settings: ExecSettings,
    signal: ExecSignal,
    now: datetime,
    positions: tuple[BrokerPosition, ...],
    demo_uat: bool = False,
    transport_smoke: bool = False,
    broker_first_approval=None,
    exit_candles: list[dict] | None = None,
    persist_anchor: bool = True,
) -> Plan:
    """Every pre-trade check, evaluated together so the owner sees all of them.

    A single `BLOCK` refuses the entry. Nothing in here can turn `NO_TRADE`
    into an order or flip a direction.
    """
    gates: list[Gate] = []
    saved = settings
    settings = saved.effective(signal.timeframe)
    account = broker.account()
    spec = broker.spec()
    quote = broker.quote()
    stats = _day_stats(store, now)

    gates.append(
        Gate("Kill switch", "BLOCK" if store.killed() else "PASS",
             "Kill switch engaged; all new entries refused until it is released."
             if store.killed() else "Released.")
    )
    gates.append(
        Gate("Execution mode", "PASS" if (
            (settings.mode == "SIMULATED" and broker.provenance == "SIMULATED") or
            (settings.mode == "MT5_DEMO" and broker.provenance == "MT5_DEMO") or
            (transport_smoke and settings.mode == "DISABLED" and not settings.auto_execute
             and broker.provenance == "MT5_DEMO")
        ) else "BLOCK", f"Mode {settings.mode}; broker {broker.provenance}.")
    )
    gates.append(
        Gate("Demo account", "PASS" if account.is_demo else "BLOCK",
             f"{account.provenance} · {account.server} · demo"
             if account.is_demo else "Account is not a demo account. Refused.")
    )
    gates.append(
        Gate("Symbol tradable", "PASS" if spec.trade_allowed else "BLOCK",
             f"{spec.symbol} min {spec.volume_min} / step {spec.volume_step} / "
             f"max {spec.volume_max}" if spec.trade_allowed
             else f"Broker reports trading not permitted on {spec.symbol}.")
    )
    if settings.close_after_24h:
        gates.append(Gate(
            "Timed close support", "PASS" if hasattr(broker, "close_owned") else "BLOCK",
            "Broker supports identified VSignal-only closes after 24 hours."
            if hasattr(broker, "close_owned") else
            "The broker cannot close identified positions after 24 hours.",
        ))

    spread = quote.ask - quote.bid
    quote_age = now - quote.at_utc
    quote_ok = quote.bid > 0 and spread >= 0 and -SIGNAL_CLOCK_SKEW <= quote_age <= MAX_QUOTE_AGE
    gates.append(
        Gate("Broker quote", "PASS" if quote_ok else "BLOCK",
             f"Bid {quote.bid} / ask {quote.ask}, read {quote.at_utc.isoformat()}."
             if quote_ok else
             f"The broker quote (bid {quote.bid}, ask {quote.ask}, read "
             f"{quote.at_utc.isoformat()}) is missing, inverted or older than "
             f"{int(MAX_QUOTE_AGE.total_seconds())} seconds. No order is planned on it.")
    )
    gates.append(
        Gate("Spread", "PASS" if 0 <= spread <= settings.max_spread else "BLOCK",
             f"Spread {spread} against a {settings.max_spread} limit."
             + ("" if 0 <= spread <= settings.max_spread else " Too wide. Refused."))
    )

    direction_ok = signal.direction in ("BUY", "SELL") and (
        settings.direction == "BOTH"
        or (settings.direction == "BUY_ONLY" and signal.direction == "BUY")
        or (settings.direction == "SELL_ONLY" and signal.direction == "SELL")
    )
    gates.append(
        Gate("Owner-selected smoke side" if transport_smoke else "Canonical decision",
             "PASS" if direction_ok else "BLOCK",
             f"{signal.direction} accepted under filter {settings.direction}." if direction_ok
             else f"{signal.direction} is not actionable under filter {settings.direction}. "
                  "NO_TRADE is never converted into an order.")
    )
    if transport_smoke:
        allowed = broker.provenance == "MT5_DEMO" and signal.verification == "TRANSPORT_SMOKE"
        gates.append(Gate("Transport smoke isolation", "PASS" if allowed else "BLOCK",
                          "Manual Demo transport check; no AI signal or reference verdict."
                          if allowed else "Not an authorized Demo transport check."))
    elif demo_uat:
        allowed = broker.provenance == "MT5_DEMO" and signal.verification == "MISMATCH"
        gates.append(Gate("Demo-only UAT evidence", "PASS" if allowed else "BLOCK",
                          "Separate owner approval required; reference remains MISMATCH."
                          if allowed else "No price-mismatch Demo UAT evidence."))
    else:
        separately_approved = bool(
            broker_first_approval is not None
            and broker_first_approval.current(now, mode=settings.mode, timeframe=signal.timeframe)
            and signal.verification == "BROKER_VERIFIED"
        )
        evidence_ok = signal.verification == "VERIFIED" or separately_approved
        gates.append(Gate(
            "Execution eligibility", "PASS" if evidence_ok else "BLOCK",
            f"Monitoring verification is {signal.verification}; "
            + ("separate broker-first Demo execution approval is current."
               if separately_approved else "no separate broker-first eligibility. Entry refused."
               if signal.verification != "VERIFIED" else "reference verification is current."),
        ))

    # Freshness is two-sided. A bar dated in the future is not "very fresh":
    # it is a clock disagreement or a fabricated timestamp, and either way it
    # cannot have been cut from a candle that has closed. The window is two
    # bars of the decision's own timeframe.
    if transport_smoke and signal.timeframe == "SMOKE":
        gates.append(Gate("Smoke identity", "PASS", "One owner preview, not a candle signal."))
        window = timedelta(minutes=2)
    elif signal.timeframe not in EXEC_TIMEFRAMES:
        gates.append(Gate("Decision timeframe", "BLOCK",
                          f"Timeframe {signal.timeframe} is not an execution timeframe."))
        window = MAX_SIGNAL_AGE
    else:
        gates.append(Gate("Decision timeframe", "PASS",
                          f"{signal.timeframe} completed-bar decision."))
        window = signal_window(signal.timeframe)
    age = None if signal.bar_open_utc is None else now - signal.bar_open_utc
    if age is None:
        age_state, age_detail = "BLOCK", "No preview or decision time. Nothing to act on."
    elif age < -SIGNAL_CLOCK_SKEW:
        age_state, age_detail = "BLOCK", (
            f"Decision bar {signal.bar_open_utc.isoformat()} is dated "
            f"{abs(age)} in the future. A future-dated decision is refused."
        )
    elif age > window:
        age_state, age_detail = "BLOCK", (
            f"Decision bar {signal.bar_open_utc.isoformat()} is {age} old, past the "
            f"{int(window.total_seconds() // 60)} minute window. A stale or "
            "replayed candle is refused."
        )
    else:
        age_state, age_detail = "PASS", (
            f"Decision bar {signal.bar_open_utc.isoformat()} is inside the "
            f"{int(window.total_seconds() // 60)} minute window."
        )
    gates.append(Gate("Smoke preview freshness" if transport_smoke else "Signal freshness",
                      age_state, age_detail))

    # Freshness alone cannot tell a new decision from an old one re-presented
    # under a new timestamp. The evidence nonce can, so it is required and is
    # spent exactly once.
    if not signal.nonce:
        identity_state, identity_detail = "BLOCK", (
            "The decision carries no evidence nonce, so it cannot be identified as new. "
            "Refused: an unidentifiable decision may be a replay."
        )
    elif store.decision_used(signal.nonce):
        identity_state, identity_detail = "BLOCK", (
            f"Decision {signal.nonce[:12]} on bar "
            f"{signal.bar_open_utc.isoformat() if signal.bar_open_utc else 'unknown'} has "
            "already been acted on. The same decision is never traded twice."
        )
    else:
        identity_state, identity_detail = "PASS", (
            f"Decision {signal.nonce[:12]} has not been acted on before."
        )
    gates.append(Gate("Decision identity", identity_state, identity_detail))

    session_ok = in_session(now, settings)
    gates.append(
        Gate("Trading session", "PASS" if session_ok else "BLOCK",
             (BROKER_HOURS_NOTICE if settings.session_mode == "BROKER_HOURS"
              else f"{settings.session_start}-{settings.session_end} Asia/Jakarta.")
             if session_ok else "Outside the configured trading window or the market is closed.")
    )

    # An intent the broker may be holding counts against the concurrency limit
    # even before its fill is confirmed; otherwise a send of unknown outcome
    # would let a second position through on the grounds that it is invisible.
    exposure = store.exposure(spec, now)
    outside = external_positions(store, positions)
    outside_risk, outside_lots, unbounded = external_risk(outside, spec)
    live = exposure["live_intents"] + len(outside)
    gates.append(
        Gate("Concurrent positions", "PASS" if live < settings.max_concurrent else "BLOCK",
             f"{len(positions)} confirmed open and {exposure['live_intents']} unresolved "
             f"intent(s) across every timeframe, against a limit of {settings.max_concurrent}.")
    )
    known = not exposure["unpriced"] and not unbounded
    gates.append(
        Gate("Account exposure known", "PASS" if known else "BLOCK",
             f"{len(outside)} broker position(s) outside this ledger, all with a protective stop."
             if known else
             "A live intent or broker position has no price or no protective stop, so the "
             "account's exposure cannot be stated. It is never assumed to be zero.")
    )
    opposite = {"BUY": "SELL", "SELL": "BUY"}.get(signal.direction)
    hedged = opposite in exposure["live_directions"] or any(
        item.direction == opposite for item in outside
    )
    gates.append(
        Gate("No opposing exposure", "BLOCK" if hedged else "PASS",
             f"A live {opposite} exists. An opposite entry would hedge rather than trade."
             if hedged else "No live position or intent in the opposite direction.")
    )
    gates.append(
        Gate("Trades today",
             "PASS" if exposure["day_entries"] < settings.max_trades_per_day else "BLOCK",
             f"{exposure['day_entries']} of {settings.max_trades_per_day} entries claimed today "
             "(Asia/Jakarta), counting any still unresolved.")
    )

    frame_cap = saved.timeframe_trades(signal.timeframe)
    if frame_cap is not None:
        used = exposure["timeframe_entries"].get(signal.timeframe, 0)
        gates.append(Gate(
            f"{signal.timeframe} trades today", "PASS" if used < frame_cap else "BLOCK",
            f"{used} of {frame_cap} {signal.timeframe} entries claimed today (Asia/Jakarta)."))

    anchor_raw = store.state(f"day_anchor:{trading_day(now).isoformat()}")
    try:
        anchor_equity = Decimal(anchor_raw) if anchor_raw else account.equity
    except (InvalidOperation, ValueError):
        anchor_equity = account.equity
    if not anchor_raw and persist_anchor:
        store.set_state(f"day_anchor:{trading_day(now).isoformat()}", str(anchor_equity))
    loss_budget, profit_target = settings.daily_limits(anchor_equity)
    realized = stats["realized"]
    loss_hit = realized <= -loss_budget
    gates.append(
        Gate("Daily loss limit", "BLOCK" if loss_hit else "PASS",
             f"Realized {realized} against a {loss_budget} limit on a {anchor_equity} day-open "
             f"equity." + (" Limit reached; new entries stop." if loss_hit else ""))
    )
    target_hit = realized >= profit_target
    gates.append(
        Gate("Daily profit target", "BLOCK" if target_hit else "PASS",
             f"Realized {realized} against a {profit_target} target."
             + (" Target reached; new entries stop. Open risk is still managed."
                if target_hit else ""))
    )

    cooldown_until = None
    last_target_close = store.last_target_close()
    if last_target_close and settings.cooldown_minutes_after_tp:
        try:
            cooldown_until = datetime.fromisoformat(last_target_close) + timedelta(
                minutes=settings.cooldown_minutes_after_tp
            )
        except ValueError:
            cooldown_until = None
    in_cooldown = cooldown_until is not None and now < cooldown_until
    gates.append(
        Gate("Cooldown after target", "BLOCK" if in_cooldown else "PASS",
             f"Cooldown until {cooldown_until.isoformat()} "
             f"({settings.cooldown_minutes_after_tp} minutes after the last target)."
             if in_cooldown else
             f"No cooldown active ({settings.cooldown_minutes_after_tp} minutes after a target).")
    )

    # Re-entry after a stop is bounded and needs a *new* decision bar: the bar
    # that produced the stopped trade can never be traded again.
    reentry_ok = True
    reentry_detail = "No stop recorded today."
    if stats["stops"]:
        same_bar = (
            signal.bar_open_utc is not None
            and stats["last_stop_bar"] == signal.bar_open_utc.isoformat()
        )
        allowed = settings.reentry_allowance()
        reentry_ok = stats["stops"] <= allowed and not same_bar
        reentry_detail = (
            f"{stats['stops']} stop(s) today; up to {allowed} re-entry "
            "allowed, and only on a new decision bar."
        ) if settings.reentry_mode != "OFF" else (
            f"{stats['stops']} stop(s) today and re-entry is OFF."
        )
        if same_bar:
            reentry_detail += " This is the same bar that was stopped out. Refused."
        elif not reentry_ok:
            reentry_detail += " Re-entry budget exhausted. Lot is never increased to recover."
    gates.append(Gate("Re-entry after stop", "PASS" if reentry_ok else "BLOCK", reentry_detail))

    stop_distance, target_distance = settings.sl_distance, settings.tp_distance
    unprotected = settings.exit_mode == "NONE"
    exit_available = settings.exit_mode == "MANUAL" or (
        unprotected and getattr(broker, "allow_unprotected", False))
    if settings.exit_mode == "DYNAMIC" and exit_candles is not None and len(exit_candles) >= 15:
        recent = exit_candles[-15:]
        bar_span = signal_window(signal.timeframe) / 2 if signal.timeframe in EXEC_TIMEFRAMES else None
        if bar_span is not None and all(
            recent[i]["bar_open_server"] - recent[i-1]["bar_open_server"] == bar_span
            for i in range(1, 15)
        ):
            ranges = [max(
                recent[i]["high"] - recent[i]["low"],
                abs(recent[i]["high"] - recent[i-1]["close"]),
                abs(recent[i]["low"] - recent[i-1]["close"]),
            ) for i in range(1, 15)]
            atr = sum(ranges, Decimal(0)) / Decimal(14)
            stop_distance = max(atr * Decimal("1.5"), (quote.ask - quote.bid) * 2)
            target_distance = stop_distance * 2
            exit_available = stop_distance > 0 and target_distance > 0
    gates.append(
        Gate("Exit policy", "PASS" if exit_available else "BLOCK",
             ("No SL and no TP, by the owner's explicit choice. The broker limits nothing: the "
              "engine closes at the planned loss only while it, the host and the terminal run."
              if unprotected and exit_available else
              "Entries without SL/TP need a Demo session whose owner policy allows them."
              if unprotected else
              f"{settings.exit_mode} stop {stop_distance}, target {target_distance} "
              "in price units." if exit_available else
              "DYNAMIC exits require 15 consecutive closed broker candles; entry refused."))
    )

    # --- sizing -------------------------------------------------------------
    if settings.lot_mode == "AUTO_COMPOUND":
        capital, source = sizing_capital(store, settings, account.balance, broker.provenance)
        lot, sizing_detail = auto_lot(capital, settings.equity_divisor, spec)
        sizing_detail += source
    elif settings.lot_mode == "RISK_PCT" and unprotected:
        lot, sizing_detail = None, "Risk sizing needs a stop distance; choose SL/TP or another lot."
    elif settings.lot_mode == "RISK_PCT":
        budget = (anchor_equity * settings.risk_per_trade_pct / Decimal(100)).quantize(
            Decimal("0.01"), rounding=ROUND_DOWN)
        lot = risk_cap(budget, stop_distance, spec) if exit_available else Decimal("0")
        sizing_detail = (
            f"{settings.risk_per_trade_pct}% of {anchor_equity} day-open equity is {budget}; "
            f"at a {stop_distance} stop that is {lot} lot, commission included."
        )
        # Only ever downwards: a separate approval or the adapter's own cap.
        caps = [item.max_lot for item in (broker_first_approval,
                                          getattr(broker, "approval", None))
                if getattr(item, "max_lot", None) is not None]
        if caps and lot > min(caps):
            lot = round_down_to_step(min(caps), spec.volume_step)
            sizing_detail += f" Reduced to the separate approval cap {lot}."
        if lot < spec.volume_min:
            sizing_detail += (f" Below the broker minimum {spec.volume_min}. Blocked; the lot is "
                              "never raised for you.")
            lot = None
    else:
        lot = round_down_to_step(settings.manual_lot, spec.volume_step)
        if lot < spec.volume_min:
            sizing_detail = (
                f"Manual lot {settings.manual_lot} rounds down to {lot}, below the broker "
                f"minimum {spec.volume_min}. Blocked; the lot is never raised for you."
            )
            lot = None
        elif lot > spec.volume_max:
            lot = spec.volume_max
            sizing_detail = f"Manual lot capped at the broker maximum {spec.volume_max}."
        else:
            sizing_detail = f"Manual lot {lot}."
    gates.append(Gate("Volume rules", "PASS" if lot is not None else "BLOCK", sizing_detail))
    if broker_first_approval is not None and lot is not None:
        gates.append(Gate(
            "Demo approval lot", "PASS" if lot <= broker_first_approval.max_lot else "BLOCK",
            f"Lot {lot} against separate approval cap {broker_first_approval.max_lot}.",
        ))

    # The day's budget is spent by realized losses *and* by the stop-out cost
    # of every intent still live. Counting only realized losses would let two
    # concurrent positions each claim the whole remaining budget.
    committed = exposure["committed"] + outside_risk
    remaining_budget = loss_budget - committed + min(realized, Decimal("0"))
    cap = risk_cap(remaining_budget, stop_distance, spec)
    # Without a stop nothing can be priced, so each slot is charged its share of the day's
    # loss limit, and the engine closes the position when that share is lost.
    planned_risk = ((loss_budget / settings.max_concurrent).quantize(
        Decimal("0.01"), rounding=ROUND_DOWN) if unprotected else None)
    spent = (
        f"{committed} is committed to {exposure['live_intents']} live intent(s) and "
        f"{max(-realized, Decimal('0'))} is realized loss against the {loss_budget} "
        f"daily budget, leaving {remaining_budget}"
    )
    if lot is not None and planned_risk is not None:
        fits = Decimal("0") < planned_risk <= remaining_budget
        gates.append(Gate("Risk budget", "PASS" if fits else "BLOCK",
                          f"{spent}; an entry without a stop is charged {planned_risk}."
                          + ("" if fits else " Refused.")))
        lot = lot if fits else None
    elif lot is not None:
        if cap < spec.volume_min:
            gates.append(Gate("Risk budget", "BLOCK",
                              f"{spent}, which cannot fund one {spec.volume_min} lot at a "
                              f"{stop_distance} stop "
                              f"({(stop_distance * spec.volume_min * spec.contract_size + spec.settled_commission(spec.volume_min)).quantize(Decimal('0.01'))} at minimum lot)."))
            lot = None
        elif cap < lot:
            gates.append(Gate("Risk budget", "PASS",
                              f"{spent}; the lot is reduced from {lot} to {cap} so a stop-out "
                              "stays inside it."))
            lot = cap
        else:
            gates.append(Gate("Risk budget", "PASS",
                              f"{spent}; this stop-out costs about "
                              f"{(stop_distance * lot * spec.contract_size + spec.settled_commission(lot))
                                 .quantize(Decimal('0.01'))}."))
    else:
        gates.append(Gate("Risk budget", "INFO", "Not evaluated: no valid volume."))

    if settings.reentry_mode == "RISK_LIMITED" and stats["stops"]:
        ceiling = reentry_ceiling(
            loss_budget, broker.provenance, getattr(broker, "owner_daily_loss", None))
        at_risk = max(-realized, Decimal("0")) + committed
        if ceiling is None:
            gates.append(Gate("Risk-limited re-entry", "BLOCK",
                              "No current owner daily loss limit could be read, so the "
                              "re-entry ceiling is unknown. Refused."))
        elif lot is None:
            gates.append(Gate("Risk-limited re-entry", "INFO",
                              "Not evaluated: no valid volume."))
        else:
            # Never larger than the trade that was stopped: no recovery sizing.
            lot = min(lot, Decimal(stats["last_stop_lot"]))
            this = (planned_risk if planned_risk is not None else
                    stop_distance * lot * spec.contract_size + spec.settled_commission(lot))
            fits = at_risk + this <= ceiling
            gates.append(Gate(
                "Risk-limited re-entry", "PASS" if fits else "BLOCK",
                f"{at_risk} already lost or at risk + {this.quantize(Decimal('0.01'))} for "
                f"{lot} lot against {ceiling} (half the strictest applicable daily loss "
                "limit)."
                + ("" if fits else " Refused.")))

    reference = quote.ask if signal.direction == "BUY" else quote.bid
    if exit_available and unprotected:
        sl = tp = Decimal("0")
        gates.append(Gate("Protective stop", "INFO", "Disabled by the owner: no SL and no TP."))
    elif not exit_available:
        sl = tp = None
        gates.append(Gate("Protective stop", "INFO",
                          "Not evaluated: no exit policy is available for DYNAMIC mode."))
    else:
        if signal.direction == "BUY":
            sl = reference - stop_distance
            tp = reference + target_distance
        else:
            sl = reference + stop_distance
            tp = reference - target_distance
        placeable = sl > 0 and tp > 0
        gates.append(
            Gate("Protective stop", "PASS" if placeable else "BLOCK",
                 f"Broker-side stop {sl} and target {tp} from a {reference} reference "
                 "(MANUAL distances in price units)." if placeable
                 else "A protective broker-side stop could not be placed.")
        )
        if not placeable:
            sl = tp = None

    held = exposure["live_lots"] + outside_lots
    if lot is not None:
        room = settings.max_exposure_lots - held
        if room < lot:
            gates.append(Gate("Maximum exposure", "BLOCK",
                              f"{held} lot already live; a further {lot} would exceed the "
                              f"{settings.max_exposure_lots} lot limit."))
        else:
            gates.append(Gate("Maximum exposure", "PASS",
                              f"{held} lot live + {lot} within the "
                              f"{settings.max_exposure_lots} lot limit."))
    else:
        gates.append(Gate("Maximum exposure", "INFO", "Not evaluated: no valid volume."))

    if lot is not None:
        margin = required_margin(lot, quote.ask, spec, account.leverage)
        margin_ok = margin <= account.free_margin
        gates.append(
            Gate("Margin", "PASS" if margin_ok else "BLOCK",
                 f"{margin.quantize(Decimal('0.01'))} required against "
                 f"{account.free_margin} free margin."
                 + ("" if margin_ok else " Insufficient. Refused."))
        )
    else:
        gates.append(Gate("Margin", "INFO", "Not evaluated: no valid volume."))

    return Plan(
        gates=tuple(gates),
        lot=lot,
        sl=sl,
        tp=tp,
        reference_price=reference,
        risk_budget=loss_budget,
        planned_risk=planned_risk,
    )


# --- lifecycle ----------------------------------------------------------------


def submit(
    *,
    store: ExecStore,
    broker: BrokerAdapter,
    settings: ExecSettings,
    signal: ExecSignal,
    now: datetime,
    origin: str = "MANUAL",
    demo_uat: bool = False,
    transport_smoke: bool = False,
    broker_first_approval=None,
    exit_candles: list[dict] | None = None,
) -> dict:
    """Validate, reserve, send once, then reconcile against the broker's book.

    An order is never assumed to have succeeded because it was submitted: the
    row only becomes `OPEN` after the broker's book is read back.
    """
    if demo_uat:
        from app.platform.demo_bridge import Mt5DemoBroker

        if (not isinstance(broker, Mt5DemoBroker) or broker.uat_approval is None
            or not broker.uat_approval.current(now)):
            raise ExecutionNotAuthorized("one-order Demo UAT approval required")
    if transport_smoke:
        from app.platform.demo_bridge import Mt5DemoBroker

        if (origin != "DEMO_TRANSPORT_SMOKE" or not isinstance(broker, Mt5DemoBroker)
            or broker.smoke_approval is None or not broker.smoke_approval.current(now)):
            raise ExecutionNotAuthorized("one-order Demo transport approval required")
    positions = broker.positions()
    plan = plan_entry(
        store=store, broker=broker, settings=settings, signal=signal, now=now,
        positions=positions, demo_uat=demo_uat, transport_smoke=transport_smoke,
        broker_first_approval=broker_first_approval,
        exit_candles=exit_candles,
    )
    account_mode = broker.provenance
    if not plan.allowed or plan.lot is None or plan.sl is None or plan.tp is None:
        intent_id = store.record_block(
            signal=signal, settings=settings, plan=plan, now=now, account_mode=account_mode,
            origin=origin,
        )
        return {"status": "BLOCKED", "intent_id": intent_id, "plan": plan.as_dict()}

    intent_id, reason = store.reserve_intent(
        signal=signal, plan=plan, now=now, account_mode=account_mode,
        spec=broker.spec(), risk_budget=plan.risk_budget, settings=settings,
        external=external_positions(store, positions), origin=origin,
        entry_buffer=(2 * broker.approval.max_deviation_points *
                      Decimal(str(broker._data["symbol_spec"]["point"])))
                     if account_mode == "MT5_DEMO" else Decimal("0"),
        owner_daily_loss=getattr(broker, "owner_daily_loss", None),
    )
    if intent_id is None:
        return {
            "status": "DUPLICATE", "intent_id": None, "reason": reason,
            "plan": plan.as_dict(),
        }

    # The reservation is the commit point, but the send is a separate step.
    # A kill switch engaged in between must stop the pending send, so it is
    # read once more and the claimed intent is released instead of sent.
    if store.killed():
        store.mark(intent_id, status="BLOCKED", retcode="KILL_SWITCH", refusals=json.dumps(
            ["The kill switch was engaged before this reserved entry was sent. Nothing was sent."]
        ))
        return {"status": "BLOCKED", "intent_id": intent_id, "plan": plan.as_dict(),
                "reason": "The kill switch was engaged before the send."}
    if signal.verification == "BROKER_VERIFIED" and (
        broker_first_approval is None
        or not broker_first_approval.current(now, mode=settings.mode, timeframe=signal.timeframe)
    ):
        store.mark(intent_id, status="BLOCKED", retcode="APPROVAL_EXPIRED")
        return {"status": "BLOCKED", "intent_id": intent_id, "plan": plan.as_dict(),
                "reason": "Separate broker-first execution approval expired before sending."}

    try:
        kwargs = dict(intent_id=intent_id, direction=signal.direction,
                      lot=plan.lot, sl=plan.sl, tp=plan.tp)
        if account_mode == "MT5_DEMO":
            kwargs["reference_price"] = plan.reference_price
            if plan.planned_risk is not None:
                kwargs["planned_risk"] = plan.planned_risk
        ack = broker.order_send(**kwargs)
    except ExecutionNotAuthorized as exc:
        store.mark(intent_id, status="REFUSED_BY_ADAPTER", retcode="NOT_AUTHORIZED",
                   refusals=json.dumps([str(exc)]))
        return {"status": "REFUSED_BY_ADAPTER", "intent_id": intent_id, "plan": plan.as_dict()}
    except Exception as exc:  # noqa: BLE001 - uncertainty is a state, not a crash
        store.mark(intent_id, status="UNCERTAIN", retcode="SEND_FAILED",
                   refusals=json.dumps([f"Send outcome unknown: {exc}"]))
        notes = reconcile(store=store, broker=broker)
        resolved = next(
            (row["status"] for row in store.orders(500) if row["intent_id"] == intent_id),
            "UNCERTAIN",
        )
        return {"status": resolved, "intent_id": intent_id, "plan": plan.as_dict(),
                "notes": notes}

    if not ack.accepted:
        store.mark(intent_id, status="REJECTED", retcode=ack.retcode,
                   refusals=json.dumps([ack.reason or ack.retcode]))
        return {"status": "REJECTED", "intent_id": intent_id, "plan": plan.as_dict()}

    # An acknowledgement is not a fill. The row only leaves `RESERVED` once
    # the broker's own evidence says what happened to the order; until then
    # the send is done and its outcome is uncertain.
    store.mark(intent_id, retcode=ack.retcode)
    evidence = broker.order_evidence(intent_id)
    if evidence.state == "OPEN" and evidence.position is not None:
        confirmed = evidence.position
        store.mark(intent_id, status="OPEN", ticket=confirmed.ticket, refusals="[]",
                   entry=str(confirmed.entry), lot=str(confirmed.lot),
                   **({"retcode": evidence.retcode} if evidence.retcode else {}))
        return {"status": "OPEN", "intent_id": intent_id, "ticket": confirmed.ticket,
                "plan": plan.as_dict()}
    store.mark(intent_id, status="UNCERTAIN")
    notes = reconcile(store=store, broker=broker)
    status = next(
        (row["status"] for row in store.orders(500) if row["intent_id"] == intent_id),
        "UNCERTAIN",
    )
    if status in ("RESERVED", "UNCERTAIN"):
        store.mark(intent_id, status="UNCERTAIN", refusals=json.dumps(
            [evidence.detail or "The broker acknowledged the order but cannot confirm its fill."]
        ))
        status = "UNCERTAIN"
    return {"status": status, "intent_id": intent_id, "plan": plan.as_dict(), "notes": notes}


def reconcile(
    *, store: ExecStore, broker: BrokerAdapter, now: datetime | None = None
) -> list[str]:
    """Bring the ledger back in step with the broker's own book.

    Resolution requires definitive evidence about the order itself. Absence
    from the open-position book is not that evidence: an accepted order may
    already have closed, and a read-only adapter may be unable to see order
    history at all. Only a broker that holds its complete order and deal
    history may state `ABSENT`, and only that resolves an uncertain intent to
    `NOT_PLACED`. Anything else stays `UNCERTAIN` with the reason recorded,
    because an unresolved order is a risk the owner must still be shown.
    """
    notes: list[str] = []
    now = now or datetime.now(UTC)
    for row in store.orders(500):
        closed_pending = row["status"] == "CLOSED" and row["retcode"] == "QUEUED_UNCONFIRMED"
        if row["status"] not in ("RESERVED", "UNCERTAIN", "OPEN") and not closed_pending:
            continue
        intent = row["intent_id"]
        if row["status"] == "RESERVED":
            try:
                young = now - datetime.fromisoformat(row["created"]) < RESERVATION_GRACE
            except (TypeError, ValueError):
                young = False
            if young:
                notes.append(f"{intent} reserved moments ago; its send may be in flight")
                continue
        try:
            evidence = broker.order_evidence(intent)
        except Exception as exc:  # noqa: BLE001 - an unreadable broker is reported, not fatal
            if closed_pending:
                notes.append(f"{intent} receipt remains unconfirmed: broker evidence unreadable")
                continue
            store.mark(intent, status="UNCERTAIN",
                       refusals=json.dumps([f"Broker evidence unreadable: {exc}"]))
            notes.append(f"{intent} still unresolved: broker evidence unreadable")
            continue
        if closed_pending:
            if evidence.state == "CLOSED" and evidence.retcode:
                store.mark(intent, retcode=evidence.retcode)
            continue
        if evidence.state == "OPEN" and evidence.position is not None:
            found = evidence.position
            store.mark(intent, status="OPEN", ticket=found.ticket, refusals="[]",
                       entry=str(found.entry), lot=str(found.lot),
                       **({"retcode": evidence.retcode} if evidence.retcode else {}))
            notes.append(f"{intent} confirmed open as {found.ticket}")
        elif evidence.state == "CLOSED" and evidence.deal is not None:
            deal = evidence.deal
            net = (deal.gross - deal.fees).quantize(Decimal("0.01"))
            store.mark(intent, status="CLOSED", ticket=deal.ticket, refusals="[]",
                       closed=deal.closed_utc.isoformat(), exit_price=str(deal.exit_price),
                       exit_reason=deal.exit_reason, gross=str(deal.gross),
                       fees=str(deal.fees), net=str(net),
                       **({"retcode": evidence.retcode} if evidence.retcode else {}))
            notes.append(f"{intent} was filled and has already closed {deal.exit_reason}")
        elif evidence.state == "ABSENT":
            # Never filled: the planned price stays in planned_entry, no fill price is shown.
            store.mark(intent, status="NOT_PLACED", entry=None,
                       refusals=json.dumps([evidence.detail or "The broker has no record."]))
            notes.append(f"{intent} was never placed")
        else:
            store.mark(intent, status="UNCERTAIN", refusals=json.dumps([
                evidence.detail
                or "The broker cannot state this order's outcome. It stays unresolved."
            ]))
            notes.append(f"{intent} outcome still unknown")
    return notes


# Gates that judge one decision rather than the account. Without a decision they say
# nothing, so the standing view leaves them out.
DECISION_GATES = frozenset({
    "Canonical decision", "Execution eligibility", "Decision timeframe", "Signal freshness",
    "Decision identity", "Demo approval lot",
})


def limits_view(
    *, store: ExecStore, broker: BrokerAdapter | None, settings: ExecSettings, now: datetime,
    candles: dict[str, list[dict]], broker_first_approval=None, envelope=None,
) -> dict:
    """Effective limits, what is left today and why an entry would be blocked. Read-only.

    Runs the real `plan_entry` for each timeframe and side without persisting anything, so
    the page can never show a different rule from the one an order meets. `envelope` is
    the owner's Demo envelope when this account's entries would be published under one
    (`app.platform.demo_bridge.OwnerEnvelope`): its remaining room caps every figure here
    and its own publication check supplies the reasons.
    """
    if broker is None:
        return {"available": False, "detail": "No connected broker account.", "timeframes": {}}
    spec, account = broker.spec(), broker.account()
    positions = broker.positions()
    exposure = store.exposure(spec, now)
    outside = external_positions(store, positions)
    outside_risk, outside_lots, unbounded = external_risk(outside, spec)
    anchor_raw = store.state(f"day_anchor:{trading_day(now).isoformat()}")
    try:
        anchor = Decimal(anchor_raw) if anchor_raw else account.equity
    except InvalidOperation:
        anchor = account.equity
    frames: dict[str, dict] = {}
    for timeframe in EXEC_TIMEFRAMES:
        eff = settings.effective(timeframe)
        budget, target = eff.daily_limits(anchor)
        used = exposure["used"] + outside_risk
        blocks: dict[str, str] = {}
        sides: dict[str, dict] = {}
        for side in ("BUY", "SELL"):
            plan = plan_entry(
                store=store, broker=broker, settings=settings, now=now, positions=positions,
                signal=ExecSignal(side, now, None, "PREVIEW", None, timeframe),
                exit_candles=candles.get(timeframe), persist_anchor=False,
                broker_first_approval=broker_first_approval,
            )
            found = {g.name: g.detail for g in plan.gates
                     if g.state == "BLOCK" and g.name not in DECISION_GATES}
            sides[side] = {"blocked": bool(found) or (eff.direction != "BOTH"
                                                      and not eff.direction.startswith(side)),
                           "lot": str(plan.lot) if plan.lot is not None else None,
                           "sl": str(plan.sl) if plan.sl else None,
                           "tp": str(plan.tp) if plan.tp else None}
            if envelope is not None:
                refused = envelope.refusals(
                    timeframe=timeframe, side=side, plan=plan, spec=spec,
                    positions=positions, orders=store.orders(500),
                    day_entries=exposure["day_entries"], realized=exposure["realized"])
                found.update(refused)
                sides[side]["blocked"] = sides[side]["blocked"] or bool(refused)
            blocks.update(found)
        if eff.direction != "BOTH":
            blocks["Direction filter"] = f"Only {eff.direction} entries are allowed."
        cap = settings.timeframe_trades(timeframe)
        taken = exposure["timeframe_entries"].get(timeframe, 0)
        left = max(0, eff.max_trades_per_day - exposure["day_entries"])
        if cap is not None:
            left = min(left, max(0, cap - taken))
        risk_left = (None if unbounded or exposure["unpriced"]
                     else max(Decimal(0), budget - used).quantize(Decimal("0.01")))
        slots = max(0, eff.max_concurrent - exposure["live_intents"] - len(outside))
        room = max(Decimal(0), eff.max_exposure_lots - exposure["live_lots"] - outside_lots)
        spread_cap, bound = eff.max_spread, []
        if envelope is not None:
            owner = envelope.remaining(
                spec=spec, positions=positions, orders=store.orders(500),
                day_entries=exposure["day_entries"], realized=exposure["realized"])
            # `bound` names each figure the owner's policy, not the form, decides.
            if owner["daily_risk"] is None or risk_left is None:
                risk_left = None
            elif owner["daily_risk"] < risk_left:
                risk_left = owner["daily_risk"]
                bound.append("daily_risk_remaining")
            if owner["trades"] < left:
                left = owner["trades"]
                bound.append("trades_remaining")
            if owner["positions"] < slots:
                slots = owner["positions"]
                bound.append("positions_remaining")
            if owner["lots"] < room:
                room = owner["lots"]
                bound.append("exposure_lots_remaining")
            if envelope.policy.max_spread < spread_cap:
                spread_cap = envelope.policy.max_spread
                bound.append("max_spread")
            budget_shown = min(budget, envelope.policy.max_daily_loss)
        else:
            budget_shown = budget
        frames[timeframe] = {
            "enabled": timeframe in settings.auto_timeframes,
            "effective": eff.model_dump(mode="json", include={
                "direction", "lot_mode", "manual_lot", "risk_per_trade_pct", "exit_mode",
                "sl_distance", "tp_distance", "reentry_mode", "max_reentry_after_sl",
                "max_trades_per_day", "max_concurrent", "max_spread", "max_exposure_lots",
                "daily_limit_unit"}),
            "timeframe_trades_cap": cap,
            "owner_policy_binds": bound,
            "max_spread": str(spread_cap),
            "daily_loss_limit": str(budget_shown), "daily_profit_target": str(target),
            "daily_risk_used": str(used.quantize(Decimal("0.01"))),
            "daily_risk_remaining": str(risk_left) if risk_left is not None else None,
            "trades_remaining": left,
            "positions_remaining": slots,
            "exposure_lots_remaining": str(room),
            "sides": sides,
            "blocks": [{"gate": k, "detail": v} for k, v in blocks.items()],
        }
    return {"available": True, "profile": settings.strategy_profile,
            "day_open_equity": str(anchor), "realized_today": str(exposure["realized"]),
            "timeframes": frames}


def settle_closures(*, store: ExecStore, broker: BrokerAdapter) -> list[str]:
    """Record the broker's own closes against the ledger."""
    settle = getattr(broker, "settle", None)
    if settle is None:
        return correct_exits(store=store, broker=broker)
    closed: list[str] = []
    for deal in settle():
        net = (deal.gross - deal.fees).quantize(Decimal("0.01"))
        store.mark(
            deal.intent_id,
            status="CLOSED",
            closed=deal.closed_utc.isoformat(),
            exit_price=str(deal.exit_price),
            exit_reason=deal.exit_reason,
            gross=str(deal.gross),
            fees=str(deal.fees),
            net=str(net),
        )
        closed.append(f"{deal.ticket} closed {deal.exit_reason} net {net}")
    return closed + correct_exits(store=store, broker=broker)


def correct_exits(*, store: ExecStore, broker: BrokerAdapter) -> list[str]:
    """An exit recorded before the broker named it, named now from the broker's own deal.

    Only a named reason replaces OTHER or UNKNOWN; the earlier word stays in the row's
    audit text. Nothing is inferred from prices.
    """
    evidence_of = getattr(broker, "order_evidence", None)
    if evidence_of is None:
        return []
    notes = []
    for row in store.orders(500):
        if row["status"] != "CLOSED" or row["exit_reason"] not in ("OTHER", "UNKNOWN"):
            continue
        try:
            evidence = evidence_of(row["intent_id"])
        except Exception:  # noqa: BLE001 - an unreadable book corrects nothing
            continue
        named = evidence.deal.exit_reason if evidence.state == "CLOSED" and evidence.deal else ""
        if named and named not in ("OTHER", "UNKNOWN"):
            store.mark(row["intent_id"], exit_reason=named, refusals=json.dumps([
                f"Alasan keluar {row['exit_reason']} dikoreksi menjadi {named} dari catatan "
                "deal broker"]))
            notes.append(f"{row['intent_id']} exit {row['exit_reason']} -> {named}")
    return notes


def _breached(store, broker, settings, owned, positions, now) -> set[str]:
    """Managed positions without a stop whose planned loss, or the day's limit, is reached."""
    bare = [item for item in positions if owned[item.intent_id]["risk"] is not None]
    if not bare:
        return set()
    quote, spec = broker.quote(), broker.spec()
    floating = {item.intent_id: ((quote.bid - item.entry if item.direction == "BUY"
                                  else item.entry - quote.ask) * item.lot * spec.contract_size
                                 - spec.settled_commission(item.lot)) for item in bare}
    found = {key for key, value in floating.items() if value <= -Decimal(owned[key]["risk"])}
    try:
        anchor = Decimal(store.state(f"day_anchor:{trading_day(now).isoformat()}")
                         or str(broker.account().equity))
    except InvalidOperation:
        anchor = broker.account().equity
    budget, _ = settings.daily_limits(anchor)
    if _day_stats(store, now)["realized"] + sum(floating.values()) <= -budget:
        found |= set(floating)
    return found


def close_expired_positions(
    *, store: ExecStore, broker: BrokerAdapter, now: datetime, settings: ExecSettings,
) -> list[str]:
    """The optional 24-hour hold limit and the loss guard, for VSignal-owned positions only."""
    close_owned = getattr(broker, "close_owned", None)
    if close_owned is None:
        return (["24-hour close is unavailable on this broker; new entries must stay blocked"]
                if settings.close_after_24h else [])
    owned = {row["intent_id"]: row for row in store.orders(500) if row["status"] == "OPEN"}
    if not settings.close_after_24h and all(row["risk"] is None for row in owned.values()):
        return []
    positions = [item for item in broker.positions() if item.intent_id in owned]
    breached = _breached(store, broker, settings, owned, positions, now)
    notes = []
    for position in positions:
        breach = position.intent_id in breached
        if not breach and not (settings.close_after_24h
                               and now - position.opened_utc >= timedelta(hours=24)):
            continue
        try:
            deal = (close_owned(position.intent_id, now, breach=True) if breach
                    else close_owned(position.intent_id, now))
        except (BrokerUnavailable, ExecutionNotAuthorized) as exc:
            notes.append(f"{position.intent_id} timed close remains unresolved: {exc}")
            continue
        if deal is None:
            notes.append(f"{position.intent_id} timed close remains unresolved")
            continue
        net = (deal.gross - deal.fees).quantize(Decimal("0.01"))
        store.mark(position.intent_id, status="CLOSED", closed=deal.closed_utc.isoformat(),
                   exit_price=str(deal.exit_price), exit_reason="TIME_LIMIT",
                   gross=str(deal.gross), fees=str(deal.fees), net=str(net))
        notes.append(f"{position.ticket} closed after 24 hours net {net}")
    return notes


def performance(store: ExecStore) -> dict:
    """Simulated-only statistics, with the sample size stated beside them.

    Simulated and real outcomes are never mixed: rows are grouped by the
    account mode that produced them.
    """
    buckets: dict[str, list[dict]] = {}
    for row in store.orders(500):
        if (row["origin"] != "DEMO_TRANSPORT_SMOKE"
            and row["status"] == "CLOSED" and row["net"]):
            buckets.setdefault(row["account_mode"], []).append(row)
    result = {}
    for mode, rows in buckets.items():
        wins = sum(1 for row in rows if Decimal(row["net"]) > 0)
        net = sum((Decimal(row["net"]) for row in rows), Decimal("0"))
        result[mode] = {
            "closed_trades": len(rows),
            "wins": wins,
            "losses": len(rows) - wins,
            "net": str(net.quantize(Decimal("0.01"))),
            "win_rate": str((Decimal(wins) / Decimal(len(rows)) * 100).quantize(Decimal("0.1")))
            if rows else None,
            "sample_note": f"{len(rows)} closed {mode} trade(s). Too small to describe as "
                           "performance." if len(rows) < 30 else
                           f"{len(rows)} closed {mode} trades.",
        }
    return result


def day_summary(store: ExecStore, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    stats = _day_stats(store, now)
    # The totals are the account-wide risk ledger's, which every gate counts. They are not
    # performance: each evidence class is also reported on its own.
    by_mode: dict[str, dict] = {}
    for row in store.day_rows(trading_day(now)):
        item = by_mode.setdefault(row["account_mode"], {
            "entries": 0, "closed": 0, "targets": 0, "stops": 0, "blocked": 0,
            "realized": Decimal("0")})
        item["entries"] += row["status"] in ("OPEN", "CLOSED")
        item["blocked"] += row["status"] == "BLOCKED"
        if row["status"] == "CLOSED" and row["net"]:
            item["closed"] += 1
            item["targets"] += row["exit_reason"] == "TP"
            item["stops"] += row["exit_reason"] in STOPS
            item["realized"] += Decimal(row["net"])
    for item in by_mode.values():
        item["realized"] = str(item["realized"].quantize(Decimal("0.01")))
    return {
        "by_account_mode": by_mode,
        "trade_day": trading_day(now).isoformat(),
        "entries": stats["entries"],
        "closed": stats["closed"],
        "blocked": stats["blocked"],
        "targets": stats["targets"],
        "stops": stats["stops"],
        "realized": str(stats["realized"].quantize(Decimal("0.01"))),
        "last_target_close": stats["last_target_close"],
    }
