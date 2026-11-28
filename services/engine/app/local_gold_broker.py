"""Owner-local broker boundary for the Gold Monitor.

Two adapters sit behind one protocol so the risk and order-lifecycle code
never learns which broker it is talking to:

* `SimulatedBroker` — a deterministic, offline, clearly `SIMULATED` demo
  account and price series. It owns its own position book, so the engine
  must reconcile against it exactly as it would against a real terminal.
* `Mt5LocalReadOnlyBroker` — reads one locally exported MT5 snapshot file.
  It never holds a login or password and its `order_send` always refuses:
  sending a real demo order is a separately authorized phase.

Nothing here opens a socket, and nothing here can reach a live account.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Literal, Protocol

from app.platform.host_fs import open_private

BAR = timedelta(minutes=15)
SIMULATED_BASE_PRICE = Decimal("2700.00")
SIMULATED_SPREAD = Decimal("0.30")


class ExecutionNotAuthorized(RuntimeError):
    """Raised when an adapter is asked to send an order it may never send."""


class BrokerUnavailable(RuntimeError):
    """Raised when the local broker source cannot be read."""


def settled_commission(lot: Decimal, per_lot: Decimal, round_per_side: bool = False) -> Decimal:
    if round_per_side:
        side = (per_lot * lot / 2).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return side * 2
    return per_lot * lot


@dataclass(frozen=True)
class SymbolSpec:
    symbol: str
    volume_min: Decimal
    volume_step: Decimal
    volume_max: Decimal
    contract_size: Decimal
    digits: int
    commission_per_lot: Decimal
    trade_allowed: bool
    commission_round_per_side: bool = False

    def settled_commission(self, lot: Decimal) -> Decimal:
        return settled_commission(lot, self.commission_per_lot, self.commission_round_per_side)

    def as_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "volume_min": str(self.volume_min),
            "volume_step": str(self.volume_step),
            "volume_max": str(self.volume_max),
            "contract_size": str(self.contract_size),
            "digits": self.digits,
            "commission_per_lot": str(self.commission_per_lot),
            "trade_allowed": self.trade_allowed,
            "commission_round_per_side": self.commission_round_per_side,
        }


@dataclass(frozen=True)
class AccountSnapshot:
    login_masked: str
    server: str
    currency: str
    is_demo: bool
    balance: Decimal
    equity: Decimal
    free_margin: Decimal
    leverage: int
    provenance: Literal["SIMULATED", "MT5_LOCAL_READ_ONLY", "MT5_DEMO"]
    read_at_utc: datetime

    def as_dict(self) -> dict:
        return {
            "login_masked": self.login_masked,
            "server": self.server,
            "currency": self.currency,
            "is_demo": self.is_demo,
            "balance": str(self.balance),
            "equity": str(self.equity),
            "free_margin": str(self.free_margin),
            "leverage": self.leverage,
            "provenance": self.provenance,
            "read_at_utc": self.read_at_utc.isoformat(),
        }


@dataclass(frozen=True)
class Quote:
    bid: Decimal
    ask: Decimal
    at_utc: datetime


@dataclass(frozen=True)
class Candle:
    open_utc: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal

    def as_dict(self) -> dict:
        return {
            "open_utc": self.open_utc.isoformat(),
            "open": str(self.open),
            "high": str(self.high),
            "low": str(self.low),
            "close": str(self.close),
        }


@dataclass(frozen=True)
class BrokerPosition:
    ticket: str
    intent_id: str
    direction: Literal["BUY", "SELL"]
    lot: Decimal
    entry: Decimal
    sl: Decimal
    tp: Decimal
    opened_utc: datetime


@dataclass(frozen=True)
class BrokerDeal:
    """A position the broker closed on its own book."""

    ticket: str
    intent_id: str
    exit_price: Decimal
    exit_reason: Literal["TP", "SL", "AMBIGUOUS_SL_ASSUMED", "TIME_LIMIT", "LOSS_GUARD", "OTHER",
                         "STOP_OUT", "MANUAL", "UNKNOWN"]
    closed_utc: datetime
    gross: Decimal
    fees: Decimal


@dataclass(frozen=True)
class OrderEvidence:
    """What a broker can definitively state about one order intent.

    `ABSENT` is a *positive* statement that the broker holds a complete
    order and deal history and this intent is not in it. A broker that
    cannot enumerate that history answers `UNKNOWN`, and the engine keeps
    the intent uncertain rather than deciding it was never placed.
    """

    state: Literal["OPEN", "CLOSED", "ABSENT", "UNKNOWN"]
    position: BrokerPosition | None = None
    deal: BrokerDeal | None = None
    detail: str = ""
    retcode: str | None = None


@dataclass(frozen=True)
class BrokerAck:
    accepted: bool
    retcode: str
    ticket: str | None = None
    fill_price: Decimal | None = None
    reason: str = ""


class BrokerAdapter(Protocol):
    provenance: str

    def account(self) -> AccountSnapshot: ...

    def spec(self) -> SymbolSpec: ...

    def quote(self) -> Quote: ...

    def candles(self, count: int) -> tuple[Candle, ...]: ...

    def positions(self) -> tuple[BrokerPosition, ...]: ...

    def order_evidence(self, intent_id: str) -> OrderEvidence: ...

    def order_send(
        self,
        *,
        intent_id: str,
        direction: str,
        lot: Decimal,
        sl: Decimal,
        tp: Decimal,
    ) -> BrokerAck: ...


# --- deterministic synthetic price series -----------------------------------


def _wiggle(key: str) -> Decimal:
    """A reproducible value in [-0.5, 0.5) derived from `key`."""
    digest = hashlib.sha256(key.encode()).digest()
    return Decimal(int.from_bytes(digest[:4], "big")) / Decimal(2**32) - Decimal("0.5")


def bar_open(moment: datetime) -> datetime:
    moment = moment.astimezone(UTC)
    return moment.replace(minute=moment.minute // 15 * 15, second=0, microsecond=0)


def synthetic_candles(end: datetime, count: int) -> tuple[Candle, ...]:
    """`count` M15 candles ending at the bar containing `end`.

    A pure function of the bar timestamps, so every process, restart and
    replay sees exactly the same series. It is invented price data and is
    never presented as a market observation.
    """
    if count < 1:
        return ()
    last = bar_open(end)
    opens = [last - BAR * index for index in reversed(range(count))]
    # Anchor the walk at the UTC midnight before the window so the series
    # does not shift when the window slides.
    anchor = opens[0].replace(hour=0, minute=0, second=0, microsecond=0)
    price = SIMULATED_BASE_PRICE
    moment = anchor
    while moment < opens[0]:
        price += _wiggle(f"{moment.isoformat()}|close") * 6
        moment += BAR
    candles: list[Candle] = []
    for open_utc in opens:
        close = price + _wiggle(f"{open_utc.isoformat()}|close") * 6
        spread = abs(_wiggle(f"{open_utc.isoformat()}|range")) * 6
        high = max(price, close) + spread
        low = min(price, close) - spread
        candles.append(
            Candle(
                open_utc=open_utc,
                open=price.quantize(Decimal("0.01")),
                high=high.quantize(Decimal("0.01")),
                low=low.quantize(Decimal("0.01")),
                close=close.quantize(Decimal("0.01")),
            )
        )
        price = close
    return tuple(candles)


SIMULATED_SPEC = SymbolSpec(
    symbol="XAUUSD.m",
    volume_min=Decimal("0.01"),
    volume_step=Decimal("0.01"),
    volume_max=Decimal("50.00"),
    contract_size=Decimal("100"),
    digits=2,
    commission_per_lot=Decimal("7.00"),
    trade_allowed=True,
)


class SimulatedBroker:
    """A synthetic demo broker that keeps its own position book in SQLite.

    The book is the broker's, not the engine's: the engine learns a
    position exists only by asking, which is what makes reconciliation and
    idempotent retry testable offline.
    """

    provenance = "SIMULATED"

    def __init__(self, store: SimulatedBook, *, now: datetime | None = None) -> None:
        self.store = store
        self._now = now or datetime.now(UTC)

    def clock(self) -> datetime:
        """The owner's real clock. The replay offset never moves it.

        Timestamps this broker records -- opens, closes, reads -- are real,
        so one clock governs freshness, cooldown and the trading day. What
        the owner steps is the synthetic *price path*, nothing else.
        """
        return self._now

    def replay_offset(self) -> int:
        """How many synthetic M15 bars of price the owner has stepped."""
        return self.store.offset_bars()

    def _price_at(self, offset: int, count: int = 1) -> tuple[Candle, ...]:
        return synthetic_candles(self._now + BAR * offset, count)

    def account(self) -> AccountSnapshot:
        realized = self.store.realized()
        floating = sum(
            (self._floating(position) for position in self.positions()), Decimal("0")
        )
        balance = self.store.opening_balance() + realized
        equity = balance + floating
        used = sum(
            (self._margin(position.lot) for position in self.positions()), Decimal("0")
        )
        return AccountSnapshot(
            login_masked="SIM-****0001",
            server="VSIGNAL-Simulated",
            currency="USD",
            is_demo=True,
            balance=balance.quantize(Decimal("0.01")),
            equity=equity.quantize(Decimal("0.01")),
            free_margin=(equity - used).quantize(Decimal("0.01")),
            leverage=100,
            provenance="SIMULATED",
            read_at_utc=self.clock(),
        )

    def spec(self) -> SymbolSpec:
        return SIMULATED_SPEC

    def quote(self) -> Quote:
        close = self._price_at(self.replay_offset())[-1].close
        return Quote(bid=close, ask=close + SIMULATED_SPREAD, at_utc=self._now)

    def candles(self, count: int) -> tuple[Candle, ...]:
        return self._price_at(self.replay_offset(), count)

    def positions(self) -> tuple[BrokerPosition, ...]:
        return self.store.positions()

    def _margin(self, lot: Decimal) -> Decimal:
        quote = self.quote()
        return (lot * SIMULATED_SPEC.contract_size * quote.ask) / Decimal(100)

    def _floating(self, position: BrokerPosition) -> Decimal:
        quote = self.quote()
        exit_price = quote.bid if position.direction == "BUY" else quote.ask
        sign = Decimal(1) if position.direction == "BUY" else Decimal(-1)
        return (exit_price - position.entry) * sign * position.lot * SIMULATED_SPEC.contract_size

    def order_send(
        self,
        *,
        intent_id: str,
        direction: str,
        lot: Decimal,
        sl: Decimal,
        tp: Decimal,
    ) -> BrokerAck:
        """Broker-native order entry. Idempotent on `intent_id`."""
        existing = next(
            (item for item in self.positions() if item.intent_id == intent_id), None
        )
        if existing is not None:
            return BrokerAck(True, "DUPLICATE_INTENT_EXISTING_POSITION", existing.ticket,
                             existing.entry, "Position already open for this intent")
        spec = SIMULATED_SPEC
        if direction not in ("BUY", "SELL"):
            return BrokerAck(False, "TRADE_RETCODE_INVALID", reason="unsupported direction")
        if lot < spec.volume_min or lot > spec.volume_max or lot % spec.volume_step != 0:
            return BrokerAck(False, "TRADE_RETCODE_INVALID_VOLUME", reason="volume rejected")
        if sl <= 0 or tp <= 0:
            return BrokerAck(
                False, "TRADE_RETCODE_INVALID_STOPS", reason="protective stop required"
            )
        if self._margin(lot) > self.account().free_margin:
            return BrokerAck(False, "TRADE_RETCODE_NO_MONEY", reason="insufficient free margin")
        quote = self.quote()
        fill = quote.ask if direction == "BUY" else quote.bid
        ticket = self.store.open(
            intent_id=intent_id,
            direction=direction,
            lot=lot,
            entry=fill,
            sl=sl,
            tp=tp,
            opened_utc=self._now,
            opened_offset=self.replay_offset(),
        )
        return BrokerAck(True, "TRADE_RETCODE_DONE", ticket, fill)

    def settle(self) -> tuple[BrokerDeal, ...]:
        """Close positions whose stop or target the replayed prices touched.

        Only the synthetic bars that elapsed since a position opened are
        considered, in order. When one bar contains both levels the stop is
        assumed first: the pessimistic reading is the only honest one
        without tick data. Closing times are real clock times, because the
        replay moves prices and never the clock.
        """
        deals: list[BrokerDeal] = []
        current = self.replay_offset()
        for position, opened_offset in self.store.positions_with_offset():
            elapsed = current - opened_offset
            if elapsed < 1:
                continue
            for candle in self._price_at(current, elapsed):
                hit_sl = (
                    candle.low <= position.sl
                    if position.direction == "BUY"
                    else candle.high >= position.sl
                )
                hit_tp = (
                    candle.high >= position.tp
                    if position.direction == "BUY"
                    else candle.low <= position.tp
                )
                if not hit_sl and not hit_tp:
                    continue
                reason = (
                    "AMBIGUOUS_SL_ASSUMED" if hit_sl and hit_tp else "SL" if hit_sl else "TP"
                )
                exit_price = position.sl if hit_sl else position.tp
                sign = Decimal(1) if position.direction == "BUY" else Decimal(-1)
                gross = (
                    (exit_price - position.entry)
                    * sign
                    * position.lot
                    * SIMULATED_SPEC.contract_size
                ).quantize(Decimal("0.01"))
                fees = (SIMULATED_SPEC.commission_per_lot * position.lot).quantize(
                    Decimal("0.01")
                )
                deal = BrokerDeal(
                    ticket=position.ticket,
                    intent_id=position.intent_id,
                    exit_price=exit_price,
                    exit_reason=reason,
                    closed_utc=self._now,
                    gross=gross,
                    fees=fees,
                )
                self.store.close(deal)
                deals.append(deal)
                break
        return tuple(deals)

    def close_owned(self, intent_id: str, now: datetime) -> BrokerDeal | None:
        """Close only an open position with the ledger's exact intent identity."""
        position = next((p for p in self.positions() if p.intent_id == intent_id), None)
        if position is None:
            return None
        quote = self.quote()
        exit_price = quote.bid if position.direction == "BUY" else quote.ask
        sign = Decimal(1) if position.direction == "BUY" else Decimal(-1)
        deal = BrokerDeal(
            ticket=position.ticket, intent_id=intent_id, exit_price=exit_price,
            exit_reason="TIME_LIMIT", closed_utc=now,
            gross=((exit_price - position.entry) * sign * position.lot * self.spec().contract_size)
                  .quantize(Decimal("0.01")),
            fees=self.spec().settled_commission(position.lot),
        )
        self.store.close(deal)
        return deal

    def order_evidence(self, intent_id: str) -> OrderEvidence:
        """What this broker can definitively say about one intent.

        It keeps its whole book, open and closed, so absence here is an
        authoritative absence. A broker that cannot enumerate its own order
        history must answer `UNKNOWN` instead.
        """
        return self.store.evidence(intent_id)


class Mt5LocalReadOnlyBroker:
    """One locally exported MT5 account snapshot, read only.

    The file is written by the owner's own terminal export. No credential of
    any kind is read, stored or accepted here, and no order may be sent.
    """

    provenance = "MT5_LOCAL_READ_ONLY"

    def __init__(self, path: Path) -> None:
        self.path = path
        self._data = self._read()

    def _read(self) -> dict:
        try:
            fd = open_private(self.path, os.O_RDONLY)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
                    raise BrokerUnavailable("unsafe MT5 account snapshot")
                raw = os.read(fd, 65537)
            finally:
                os.close(fd)
            data = json.loads(raw)
        except (OSError, ValueError) as exc:
            raise BrokerUnavailable("no readable local MT5 account snapshot") from exc
        if not isinstance(data, dict):
            raise BrokerUnavailable("invalid MT5 account snapshot")
        for secret in ("password", "investor_password", "login", "token"):
            if secret in data:
                raise BrokerUnavailable(
                    "MT5 snapshot carries a credential field; refusing to read it"
                )
        return data

    def _decimal(self, key: str) -> Decimal:
        try:
            return Decimal(str(self._data[key]))
        except (KeyError, ValueError, ArithmeticError) as exc:
            raise BrokerUnavailable(f"MT5 snapshot missing {key}") from exc

    def cash_unverified(self) -> str:
        """Why lot arithmetic cannot be trusted in this account's currency, or nothing.

        Every risk figure is price distance x lots x contract size. That is cash
        only where the broker's own tick value agrees, which a cent account's, or
        a currency other than the symbol's profit currency, does not.
        """
        currency, spec = self._data.get("currency"), self._data.get("symbol_spec") or {}
        profit, value = spec.get("profit_currency"), spec.get("tick_value")
        if profit is None and value is None:  # an older terminal export reports neither
            return "" if currency == "USD" else "account currency is not verified for risk"
        if profit != currency:
            return "account currency differs from the symbol's profit currency"
        try:
            expected = Decimal(str(spec["contract_size"])) * Decimal(str(spec["tick_size"]))
            agrees = abs(Decimal(str(value)) - expected) <= expected / 100
        except (KeyError, ValueError, ArithmeticError):
            agrees = False
        return "" if agrees else "broker tick value does not match the contract size"

    def account(self) -> AccountSnapshot:
        if self._data.get("is_demo") is not True:
            raise BrokerUnavailable(
                "MT5 snapshot is not a demo account; only demo accounts may be connected"
            )
        try:
            read_at = datetime.fromisoformat(str(self._data["read_at_utc"]))
        except (KeyError, ValueError) as exc:
            raise BrokerUnavailable("MT5 snapshot missing read_at_utc") from exc
        return AccountSnapshot(
            login_masked=str(self._data.get("login_masked", "MT5-****")),
            server=str(self._data.get("server", "UNKNOWN")),
            currency=str(self._data.get("currency", "USD")),
            is_demo=True,
            balance=self._decimal("balance"),
            equity=self._decimal("equity"),
            free_margin=self._decimal("free_margin"),
            leverage=int(self._data.get("leverage", 0)),
            provenance="MT5_LOCAL_READ_ONLY",
            read_at_utc=read_at.astimezone(UTC),
        )

    def spec(self) -> SymbolSpec:
        raw = self._data.get("symbol_spec")
        if not isinstance(raw, dict):
            raise BrokerUnavailable("MT5 snapshot carries no symbol specification")
        try:
            return SymbolSpec(
                symbol=str(raw["symbol"]),
                volume_min=Decimal(str(raw["volume_min"])),
                volume_step=Decimal(str(raw["volume_step"])),
                volume_max=Decimal(str(raw["volume_max"])),
                contract_size=Decimal(str(raw["contract_size"])),
                digits=int(raw["digits"]),
                commission_per_lot=Decimal(str(raw.get("commission_per_lot", "0"))),
                trade_allowed=bool(raw.get("trade_allowed", False)) and not self.cash_unverified(),
            )
        except (KeyError, ValueError, ArithmeticError) as exc:
            raise BrokerUnavailable("invalid MT5 symbol specification") from exc

    def quote(self) -> Quote:
        account = self.account()
        return Quote(bid=self._decimal("bid"), ask=self._decimal("ask"), at_utc=account.read_at_utc)

    def candles(self, count: int) -> tuple[Candle, ...]:
        # A read-only account export carries no candle series. The UI says so
        # rather than drawing an invented one beside real account numbers.
        return ()

    def positions(self) -> tuple[BrokerPosition, ...]:
        # An export that can count open positions but not enumerate them says
        # so here. Refusing is the only honest answer: an empty tuple would be
        # read as "no exposure", and sizing an entry against unknown exposure
        # is exactly what this boundary exists to prevent.
        unavailable = self._data.get("positions_unavailable")
        if unavailable:
            raise BrokerUnavailable(str(unavailable)[:400])
        if "positions" not in self._data:
            # An export that says nothing about positions has not said there
            # are none. Silence is unknown exposure, not zero exposure.
            raise BrokerUnavailable(
                "MT5 snapshot does not state its open positions; exposure is unknown, "
                "never assumed to be zero"
            )
        rows = self._data["positions"]
        if not isinstance(rows, list):
            raise BrokerUnavailable("invalid MT5 positions")
        result = []
        for row in rows:
            try:
                result.append(
                    BrokerPosition(
                        ticket=str(row["ticket"]),
                        intent_id=str(row.get("intent_id", "")),
                        direction="BUY" if str(row["direction"]).upper() == "BUY" else "SELL",
                        lot=Decimal(str(row["lot"])),
                        entry=Decimal(str(row["entry"])),
                        sl=Decimal(str(row.get("sl", "0"))),
                        tp=Decimal(str(row.get("tp", "0"))),
                        opened_utc=datetime.fromisoformat(str(row["opened_utc"])).astimezone(UTC),
                    )
                )
            except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
                raise BrokerUnavailable("invalid MT5 position row") from exc
        return tuple(result)

    def order_evidence(self, intent_id: str) -> OrderEvidence:
        """A read-only account export carries open positions, not history.

        An intent that is not among them may still have been filled and
        closed, so absence here is never authoritative. An export that cannot
        enumerate positions at all raises `BrokerUnavailable` from
        `positions()` rather than answering about an intent it cannot see.
        """
        found = next((item for item in self.positions() if item.intent_id == intent_id), None)
        if found is not None:
            return OrderEvidence("OPEN", position=found)
        return OrderEvidence(
            "UNKNOWN",
            detail="This export lists open positions only. It cannot show whether an order "
                   "was filled and already closed, so the outcome stays unknown.",
        )

    def order_send(self, **_kwargs: object) -> BrokerAck:
        raise ExecutionNotAuthorized(
            "MT5 demo order sending is not authorized. This adapter is read-only until a "
            "separate owner authorization and an independent review of the demo executor."
        )


class SimulatedBook:
    """The simulated broker's own durable position book.

    Kept in the owner's existing local SQLite journal so a restart finds the
    same open positions a real terminal would still be holding.
    """

    def __init__(self, connect) -> None:
        self._connect = connect
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS sim_book (
                    ticket TEXT PRIMARY KEY,
                    intent_id TEXT UNIQUE NOT NULL,
                    direction TEXT NOT NULL, lot TEXT NOT NULL, entry TEXT NOT NULL,
                    sl TEXT NOT NULL, tp TEXT NOT NULL, opened TEXT NOT NULL,
                    opened_offset INTEGER NOT NULL DEFAULT 0,
                    closed TEXT, exit_price TEXT, exit_reason TEXT,
                    gross TEXT, fees TEXT);
                CREATE TABLE IF NOT EXISTS sim_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                """
            )

    def _row(self, intent_id: str) -> tuple | None:
        with self._connect() as db:
            return db.execute(
                "SELECT ticket, intent_id, direction, lot, entry, sl, tp, opened, closed, "
                "exit_price, exit_reason, gross, fees FROM sim_book WHERE intent_id=?",
                (intent_id,),
            ).fetchone()

    def evidence(self, intent_id: str) -> OrderEvidence:
        row = self._row(intent_id)
        if row is None:
            return OrderEvidence(
                "ABSENT",
                detail="The simulated broker holds its complete order and deal history and "
                       "has no record of this intent.",
            )
        position = BrokerPosition(
            ticket=row[0], intent_id=row[1], direction="BUY" if row[2] == "BUY" else "SELL",
            lot=Decimal(row[3]), entry=Decimal(row[4]), sl=Decimal(row[5]), tp=Decimal(row[6]),
            opened_utc=datetime.fromisoformat(row[7]),
        )
        if row[8] is None:
            return OrderEvidence("OPEN", position=position)
        return OrderEvidence(
            "CLOSED",
            position=position,
            deal=BrokerDeal(
                ticket=row[0], intent_id=row[1], exit_price=Decimal(row[9]),
                exit_reason=row[10] if row[10] in ("TP", "SL", "AMBIGUOUS_SL_ASSUMED") else "SL",
                closed_utc=datetime.fromisoformat(row[8]),
                gross=Decimal(row[11]), fees=Decimal(row[12]),
            ),
        )

    def positions_with_offset(self) -> tuple[tuple[BrokerPosition, int], ...]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT ticket, intent_id, direction, lot, entry, sl, tp, opened, opened_offset "
                "FROM sim_book WHERE closed IS NULL ORDER BY opened"
            ).fetchall()
        return tuple(
            (
                BrokerPosition(
                    ticket=row[0], intent_id=row[1],
                    direction="BUY" if row[2] == "BUY" else "SELL",
                    lot=Decimal(row[3]), entry=Decimal(row[4]), sl=Decimal(row[5]),
                    tp=Decimal(row[6]), opened_utc=datetime.fromisoformat(row[7]),
                ),
                int(row[8]),
            )
            for row in rows
        )

    def _state(self, key: str, default: str) -> str:
        with self._connect() as db:
            row = db.execute("SELECT value FROM sim_state WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def set_state(self, key: str, value: str) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO sim_state VALUES (?, ?)", (key, value))

    def offset_bars(self) -> int:
        try:
            return max(0, int(self._state("offset_bars", "0")))
        except ValueError:
            return 0

    def step(self, bars: int) -> int:
        offset = self.offset_bars() + max(0, min(bars, 96))
        self.set_state("offset_bars", str(offset))
        return offset

    def opening_balance(self) -> Decimal:
        return Decimal(self._state("opening_balance", "1000.00"))

    def reset(self, opening_balance: Decimal) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM sim_book")
            db.execute("DELETE FROM sim_state")
            db.execute(
                "INSERT OR REPLACE INTO sim_state VALUES ('opening_balance', ?)",
                (str(opening_balance),),
            )

    def realized(self) -> Decimal:
        with self._connect() as db:
            rows = db.execute(
                "SELECT gross, fees FROM sim_book WHERE closed IS NOT NULL"
            ).fetchall()
        return sum((Decimal(gross) - Decimal(fees) for gross, fees in rows), Decimal("0"))

    def positions(self) -> tuple[BrokerPosition, ...]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT ticket, intent_id, direction, lot, entry, sl, tp, opened "
                "FROM sim_book WHERE closed IS NULL ORDER BY opened"
            ).fetchall()
        return tuple(
            BrokerPosition(
                ticket=row[0],
                intent_id=row[1],
                direction="BUY" if row[2] == "BUY" else "SELL",
                lot=Decimal(row[3]),
                entry=Decimal(row[4]),
                sl=Decimal(row[5]),
                tp=Decimal(row[6]),
                opened_utc=datetime.fromisoformat(row[7]),
            )
            for row in rows
        )

    def open(
        self,
        *,
        intent_id: str,
        direction: str,
        lot: Decimal,
        entry: Decimal,
        sl: Decimal,
        tp: Decimal,
        opened_utc: datetime,
        opened_offset: int = 0,
    ) -> str:
        ticket = f"SIM-{hashlib.sha256(intent_id.encode()).hexdigest()[:10].upper()}"
        with self._connect() as db:
            db.execute(
                "INSERT INTO sim_book "
                "(ticket, intent_id, direction, lot, entry, sl, tp, opened, opened_offset) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ticket, intent_id, direction, str(lot), str(entry), str(sl), str(tp),
                 opened_utc.isoformat(), int(opened_offset)),
            )
        return ticket

    def close(self, deal: BrokerDeal) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE sim_book SET closed=?, exit_price=?, exit_reason=?, gross=?, fees=? "
                "WHERE ticket=? AND closed IS NULL",
                (deal.closed_utc.isoformat(), str(deal.exit_price), deal.exit_reason,
                 str(deal.gross), str(deal.fees), deal.ticket),
            )
