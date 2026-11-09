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
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_DOWN, Decimal, InvalidOperation
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.local_gold_broker import (
    BAR,
    BrokerAdapter,
    BrokerPosition,
    ExecutionNotAuthorized,
    SymbolSpec,
)

JAKARTA = ZoneInfo("Asia/Jakarta")
# A decision may only be acted on inside the bar after the one it was cut
# from. Anything older is a stale signal and is refused, not re-used.
MAX_SIGNAL_AGE = BAR * 2


class ExecSettings(BaseModel):
    """Owner-configured execution policy. Rejected outright if inconsistent."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["DISABLED", "SIMULATED"] = "DISABLED"
    direction: Literal["BOTH", "BUY_ONLY", "SELL_ONLY"] = "BOTH"
    lot_mode: Literal["AUTO_COMPOUND", "MANUAL"] = "AUTO_COMPOUND"
    manual_lot: Decimal = Field(default=Decimal("0.01"), gt=0, le=50)
    equity_divisor: int = Field(default=100_000, ge=1_000, le=10_000_000)
    exit_mode: Literal["MANUAL", "DYNAMIC"] = "MANUAL"
    tp_distance: Decimal = Field(default=Decimal("6"), gt=0, le=500)
    sl_distance: Decimal = Field(default=Decimal("4"), gt=0, le=500)
    session_mode: Literal["BROKER_HOURS", "CUSTOM"] = "BROKER_HOURS"
    session_start: str = "08:00"
    session_end: str = "22:00"
    daily_profit_target_pct: Decimal = Field(default=Decimal("3"), gt=0, le=100)
    daily_loss_limit_pct: Decimal = Field(default=Decimal("2"), gt=0, le=100)
    max_trades_per_day: int = Field(default=2, ge=1, le=50)
    max_concurrent: int = Field(default=1, ge=1, le=10)
    cooldown_minutes_after_tp: int = Field(default=60, ge=0, le=1440)
    max_reentry_after_sl: int = Field(default=1, ge=0, le=10)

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
        if self.sl_distance >= self.tp_distance * 5:
            raise ValueError("stop distance is implausibly wide against the target")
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
        }


# --- position sizing ---------------------------------------------------------


def round_down_to_step(volume: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        raise ValueError("volume step must be positive")
    return (volume // step) * step


def auto_lot(equity: Decimal, divisor: int, spec: SymbolSpec) -> tuple[Decimal | None, str]:
    """`equity / divisor`, rounded DOWN to the broker's volume step.

    Risk is never raised to reach the broker minimum: a result below it is a
    refusal with the arithmetic shown, not a silent promotion to `volume_min`.
    """
    if divisor <= 0:
        return None, "Equity divisor must be positive."
    raw = equity / Decimal(divisor)
    stepped = round_down_to_step(raw, spec.volume_step)
    if stepped < spec.volume_min:
        return None, (
            f"Equity {equity} / {divisor} = "
            f"{raw.quantize(Decimal('0.0001'), rounding=ROUND_DOWN)} lot, which rounds "
            f"down to {stepped} — below the broker minimum {spec.volume_min}. The order is "
            f"blocked. Raising the lot to the minimum would increase risk beyond the setting, "
            f"so it is never done automatically."
        )
    if stepped > spec.volume_max:
        return spec.volume_max, (
            f"Capped at the broker maximum volume {spec.volume_max}."
        )
    return stepped, f"Equity {equity} / {divisor} rounded down to {stepped} lot."


def loss_per_lot(sl_distance: Decimal, spec: SymbolSpec) -> Decimal:
    """Cash lost per lot if the protective stop is reached, commission included."""
    return sl_distance * spec.contract_size + spec.commission_per_lot


def risk_cap(remaining_budget: Decimal, sl_distance: Decimal, spec: SymbolSpec) -> Decimal:
    """Largest volume whose stop-out stays inside the remaining cash budget."""
    per_lot = loss_per_lot(sl_distance, spec)
    if per_lot <= 0 or remaining_budget <= 0:
        return Decimal("0")
    return round_down_to_step(remaining_budget / per_lot, spec.volume_step)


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
                    lot TEXT NOT NULL, entry TEXT, sl TEXT, tp TEXT,
                    status TEXT NOT NULL, retcode TEXT, ticket TEXT,
                    refusals TEXT NOT NULL DEFAULT '[]',
                    signal_bar TEXT, signal_nonce TEXT,
                    closed TEXT, exit_price TEXT, exit_reason TEXT,
                    gross TEXT, fees TEXT, net TEXT);
                """
            )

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
        self.set_state("settings", settings.model_dump_json())

    def killed(self) -> bool:
        return self.state("kill_switch") == "1"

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
        account_mode: str,
    ) -> str:
        intent_id = f"blocked-{uuid.uuid4().hex}"
        with self._connect() as db:
            db.execute(
                "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
                " lot, entry, sl, tp, status, refusals, signal_bar, signal_nonce)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'BLOCKED', ?, ?, ?)",
                (
                    intent_id, now.isoformat(), trading_day(now).isoformat(), account_mode,
                    signal.direction, str(plan.lot or Decimal("0")),
                    str(plan.reference_price) if plan.reference_price else None,
                    str(plan.sl) if plan.sl else None, str(plan.tp) if plan.tp else None,
                    json.dumps(list(plan.refusals)),
                    signal.bar_open_utc.isoformat() if signal.bar_open_utc else None,
                    signal.nonce,
                ),
            )
        _ = settings
        return intent_id

    def reserve_intent(
        self, *, signal: ExecSignal, plan: Plan, now: datetime, account_mode: str
    ) -> str | None:
        """Claim a durable, unique intent for one bar before anything is sent.

        The bar and direction are part of the key, so a replayed request for
        the same bar cannot become a second order even if it arrives while the
        first is still in flight.
        """
        bar = signal.bar_open_utc.isoformat() if signal.bar_open_utc else now.isoformat()
        intent_id = f"{account_mode}:{signal.direction}:{bar}"
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT status FROM exec_orders WHERE intent_id=?", (intent_id,)
            ).fetchone()
            if existing is not None:
                return None
            db.execute(
                "INSERT INTO exec_orders (intent_id, created, trade_day, account_mode, direction,"
                " lot, entry, sl, tp, status, signal_bar, signal_nonce)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'RESERVED', ?, ?)",
                (
                    intent_id, now.isoformat(), trading_day(now).isoformat(), account_mode,
                    signal.direction, str(plan.lot),
                    str(plan.reference_price) if plan.reference_price else None,
                    str(plan.sl), str(plan.tp),
                    signal.bar_open_utc.isoformat() if signal.bar_open_utc else None,
                    signal.nonce,
                ),
            )
        return intent_id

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
            "sl", "tp", "status", "retcode", "ticket", "refusals", "signal_bar", "signal_nonce",
            "closed", "exit_price", "exit_reason", "gross", "fees", "net",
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

    def clear(self) -> None:
        """Drop the ledger and the day anchors.

        Settings, the connection and the kill switch survive: a safety state
        the owner engaged is never released by a data operation.
        """
        with self._connect() as db:
            db.execute("DELETE FROM exec_orders")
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
        "stops": sum(1 for row in closed if row["exit_reason"] in ("SL", "AMBIGUOUS_SL_ASSUMED")),
        "targets": sum(1 for row in closed if row["exit_reason"] == "TP"),
        "blocked": sum(1 for row in rows if row["status"] == "BLOCKED"),
        "last_target_close": max(
            (row["closed"] for row in closed if row["exit_reason"] == "TP"), default=None
        ),
        "last_stop_bar": max(
            (row["signal_bar"] or "" for row in closed
             if row["exit_reason"] in ("SL", "AMBIGUOUS_SL_ASSUMED")),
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
) -> Plan:
    """Every pre-trade check, evaluated together so the owner sees all of them.

    A single `BLOCK` refuses the entry. Nothing in here can turn `NO_TRADE`
    into an order or flip a direction.
    """
    gates: list[Gate] = []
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
        Gate("Execution mode", "PASS" if settings.mode == "SIMULATED" else "BLOCK",
             f"Mode {settings.mode}. Simulated execution only; MT5 demo and live sending are "
             "not authorized." if settings.mode == "SIMULATED"
             else "Execution is DISABLED. No order may be placed.")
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

    direction_ok = signal.direction in ("BUY", "SELL") and (
        settings.direction == "BOTH"
        or (settings.direction == "BUY_ONLY" and signal.direction == "BUY")
        or (settings.direction == "SELL_ONLY" and signal.direction == "SELL")
    )
    gates.append(
        Gate("Canonical decision", "PASS" if direction_ok else "BLOCK",
             f"{signal.direction} accepted under filter {settings.direction}." if direction_ok
             else f"{signal.direction} is not actionable under filter {settings.direction}. "
                  "NO_TRADE is never converted into an order.")
    )
    gates.append(
        Gate("Evidence verified", "PASS" if signal.verification == "VERIFIED" else "BLOCK",
             f"Broker/reference verification is {signal.verification}."
             + ("" if signal.verification == "VERIFIED" else " Entry refused."))
    )

    age_ok = signal.bar_open_utc is not None and now - signal.bar_open_utc <= MAX_SIGNAL_AGE
    gates.append(
        Gate("Signal freshness", "PASS" if age_ok else "BLOCK",
             f"Decision bar {signal.bar_open_utc.isoformat()} is inside the "
             f"{int(MAX_SIGNAL_AGE.total_seconds() // 60)} minute window." if age_ok
             else "No fresh decision bar. A stale or replayed candle is refused.")
    )

    session_ok = in_session(now, settings)
    gates.append(
        Gate("Trading session", "PASS" if session_ok else "BLOCK",
             ("Broker market hours." if settings.session_mode == "BROKER_HOURS"
              else f"{settings.session_start}-{settings.session_end} Asia/Jakarta.")
             if session_ok else "Outside the configured trading window or the market is closed.")
    )

    gates.append(
        Gate("Concurrent positions", "PASS" if len(positions) < settings.max_concurrent else
             "BLOCK",
             f"{len(positions)} of {settings.max_concurrent} open.")
    )
    gates.append(
        Gate("Trades today", "PASS" if stats["entries"] < settings.max_trades_per_day else "BLOCK",
             f"{stats['entries']} of {settings.max_trades_per_day} entries used today "
             "(Asia/Jakarta).")
    )

    anchor_raw = store.state(f"day_anchor:{trading_day(now).isoformat()}")
    try:
        anchor_equity = Decimal(anchor_raw) if anchor_raw else account.equity
    except (InvalidOperation, ValueError):
        anchor_equity = account.equity
    if not anchor_raw:
        store.set_state(f"day_anchor:{trading_day(now).isoformat()}", str(anchor_equity))
    loss_budget = (anchor_equity * settings.daily_loss_limit_pct / Decimal(100)).quantize(
        Decimal("0.01")
    )
    profit_target = (anchor_equity * settings.daily_profit_target_pct / Decimal(100)).quantize(
        Decimal("0.01")
    )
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
    if stats["last_target_close"] and settings.cooldown_minutes_after_tp:
        try:
            cooldown_until = datetime.fromisoformat(stats["last_target_close"]) + timedelta(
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
        reentry_ok = stats["stops"] <= settings.max_reentry_after_sl and not same_bar
        reentry_detail = (
            f"{stats['stops']} stop(s) today; up to {settings.max_reentry_after_sl} re-entry "
            "allowed, and only on a new decision bar."
        )
        if same_bar:
            reentry_detail += " This is the same bar that was stopped out. Refused."
        elif not reentry_ok:
            reentry_detail += " Re-entry budget exhausted. Lot is never increased to recover."
    gates.append(Gate("Re-entry after stop", "PASS" if reentry_ok else "BLOCK", reentry_detail))

    # --- sizing -------------------------------------------------------------
    if settings.lot_mode == "AUTO_COMPOUND":
        lot, sizing_detail = auto_lot(account.equity, settings.equity_divisor, spec)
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

    remaining_budget = loss_budget + min(realized, Decimal("0"))
    cap = risk_cap(remaining_budget, settings.sl_distance, spec)
    if lot is not None:
        if cap < spec.volume_min:
            gates.append(Gate("Risk budget", "BLOCK",
                              f"Remaining daily risk budget {remaining_budget} cannot fund one "
                              f"{spec.volume_min} lot at a {settings.sl_distance} stop "
                              f"({loss_per_lot(settings.sl_distance, spec)} per lot)."))
            lot = None
        elif cap < lot:
            gates.append(Gate("Risk budget", "PASS",
                              f"Reduced from {lot} to {cap} lot so a stop-out stays inside the "
                              f"{remaining_budget} remaining daily budget."))
            lot = cap
        else:
            gates.append(Gate("Risk budget", "PASS",
                              f"A stop-out costs about "
                              f"{(loss_per_lot(settings.sl_distance, spec) * lot)
                                 .quantize(Decimal('0.01'))} of the {remaining_budget} remaining."))
    else:
        gates.append(Gate("Risk budget", "INFO", "Not evaluated: no valid volume."))

    reference = quote.ask if signal.direction == "BUY" else quote.bid
    if signal.direction == "BUY":
        sl = reference - settings.sl_distance
        tp = reference + settings.tp_distance
    else:
        sl = reference + settings.sl_distance
        tp = reference - settings.tp_distance
    gates.append(
        Gate("Protective stop", "PASS" if sl > 0 and tp > 0 else "BLOCK",
             f"Broker-side stop {sl} and target {tp} from a {reference} reference "
             f"({settings.exit_mode} distances in price units)."
             if sl > 0 and tp > 0 else "A protective broker-side stop could not be placed.")
    )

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
        sl=sl if sl > 0 else None,
        tp=tp if tp > 0 else None,
        reference_price=reference,
    )


# --- lifecycle ----------------------------------------------------------------


def submit(
    *,
    store: ExecStore,
    broker: BrokerAdapter,
    settings: ExecSettings,
    signal: ExecSignal,
    now: datetime,
) -> dict:
    """Validate, reserve, send once, then reconcile against the broker's book.

    An order is never assumed to have succeeded because it was submitted: the
    row only becomes `OPEN` after the broker's book is read back.
    """
    positions = broker.positions()
    plan = plan_entry(
        store=store, broker=broker, settings=settings, signal=signal, now=now,
        positions=positions,
    )
    account_mode = broker.provenance
    if not plan.allowed or plan.lot is None or plan.sl is None or plan.tp is None:
        intent_id = store.record_block(
            signal=signal, settings=settings, plan=plan, now=now, account_mode=account_mode,
        )
        return {"status": "BLOCKED", "intent_id": intent_id, "plan": plan.as_dict()}

    intent_id = store.reserve_intent(
        signal=signal, plan=plan, now=now, account_mode=account_mode
    )
    if intent_id is None:
        return {"status": "DUPLICATE", "intent_id": None, "plan": plan.as_dict()}

    try:
        ack = broker.order_send(
            intent_id=intent_id, direction=signal.direction, lot=plan.lot, sl=plan.sl, tp=plan.tp,
        )
    except ExecutionNotAuthorized as exc:
        store.mark(intent_id, status="REFUSED_BY_ADAPTER", retcode="NOT_AUTHORIZED",
                   refusals=json.dumps([str(exc)]))
        return {"status": "REFUSED_BY_ADAPTER", "intent_id": intent_id, "plan": plan.as_dict()}
    except Exception as exc:  # noqa: BLE001 - uncertainty is a state, not a crash
        store.mark(intent_id, status="UNCERTAIN", retcode="SEND_FAILED",
                   refusals=json.dumps([f"Send outcome unknown: {exc}"]))
        reconcile(store=store, broker=broker)
        return {"status": "UNCERTAIN", "intent_id": intent_id, "plan": plan.as_dict()}

    if not ack.accepted:
        store.mark(intent_id, status="REJECTED", retcode=ack.retcode,
                   refusals=json.dumps([ack.reason or ack.retcode]))
        return {"status": "REJECTED", "intent_id": intent_id, "plan": plan.as_dict()}

    confirmed = next(
        (item for item in broker.positions() if item.intent_id == intent_id), None
    )
    if confirmed is None:
        store.mark(intent_id, status="UNCERTAIN", retcode=ack.retcode,
                   refusals=json.dumps(["Broker acknowledged but the position was not found."]))
        return {"status": "UNCERTAIN", "intent_id": intent_id, "plan": plan.as_dict()}
    store.mark(intent_id, status="OPEN", retcode=ack.retcode, ticket=confirmed.ticket,
               entry=str(confirmed.entry), lot=str(confirmed.lot))
    return {"status": "OPEN", "intent_id": intent_id, "ticket": confirmed.ticket,
            "plan": plan.as_dict()}


def reconcile(*, store: ExecStore, broker: BrokerAdapter) -> list[str]:
    """Bring the ledger back in step with the broker's own book.

    A reserved or uncertain intent the broker is in fact holding becomes
    `OPEN`; one the broker has never heard of becomes `NOT_PLACED`.
    """
    notes: list[str] = []
    try:
        positions = {item.intent_id: item for item in broker.positions()}
    except Exception as exc:  # noqa: BLE001 - an unreadable broker is reported, not fatal
        return [f"Broker book unreadable: {exc}"]
    for row in store.orders(500):
        if row["status"] not in ("RESERVED", "UNCERTAIN"):
            continue
        found = positions.get(row["intent_id"])
        if found is not None:
            store.mark(row["intent_id"], status="OPEN", ticket=found.ticket,
                       entry=str(found.entry), lot=str(found.lot))
            notes.append(f"{row['intent_id']} confirmed open as {found.ticket}")
        elif row["status"] == "UNCERTAIN":
            store.mark(row["intent_id"], status="NOT_PLACED")
            notes.append(f"{row['intent_id']} was never placed")
    return notes


def settle_closures(*, store: ExecStore, broker: BrokerAdapter) -> list[str]:
    """Record the broker's own closes against the ledger."""
    settle = getattr(broker, "settle", None)
    if settle is None:
        return []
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
    return closed


def performance(store: ExecStore) -> dict:
    """Simulated-only statistics, with the sample size stated beside them.

    Simulated and real outcomes are never mixed: rows are grouped by the
    account mode that produced them.
    """
    buckets: dict[str, list[dict]] = {}
    for row in store.orders(500):
        if row["status"] == "CLOSED" and row["net"]:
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
    return {
        "trade_day": trading_day(now).isoformat(),
        "entries": stats["entries"],
        "closed": stats["closed"],
        "blocked": stats["blocked"],
        "targets": stats["targets"],
        "stops": stats["stops"],
        "realized": str(stats["realized"].quantize(Decimal("0.01"))),
        "last_target_close": stats["last_target_close"],
    }
