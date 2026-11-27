"""G7 preparation: the broker-native Monex-Demo order path, offline and disabled.

Nothing here can send an order. It prepares the two pieces of a future demo
executor that can be built and tested without a terminal:

* `build_order_request` — the exact `MqlTradeRequest` a broker-native
  `OrderSend` would receive, validated against the broker's own symbol
  specification and the current quote. It never rounds risk up: a volume off
  the step, a stop on the wrong side or too close, or a price that is not the
  side being hit is a refusal, not a correction.
* `classify_retcode` — how an `MqlTradeResult.retcode` maps onto the engine's
  lifecycle. Only definitive codes resolve an intent; a timeout, a lost
  connection or an unknown code is `UNCERTAIN`, so the intent stays live and
  keeps its slot until broker history proves its fate.

`PreparedMt5DemoExecutor.order_send` builds and validates the request, then
refuses unconditionally. There is no setting, environment variable or route
that changes that: `DEMO_SEND_AUTHORIZED` is a code constant, and flipping it
is a reviewed change that must close every item in `REMAINING_APPROVALS`.
This adapter is not wired into any route.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Literal

from app.local_gold_broker import (
    BrokerAck,
    ExecutionNotAuthorized,
    Mt5LocalReadOnlyBroker,
    Quote,
    SymbolSpec,
)

DEMO_SEND_AUTHORIZED = False

# Identifies this engine's orders in the terminal, apart from SAS StarEA and
# from the owner's own manual trades. A fixed value: it is part of the order.
VSIGNAL_MAGIC = 26_092_023
# MT5 truncates `comment` at 31 characters and a broker may rewrite it, so it
# carries only a short fingerprint and is never the sole identity proof.
MAX_COMMENT = 31
DEFAULT_DEVIATION_POINTS = 20

REMAINING_APPROVALS = (
    "GOLD-X0 PRD, threat model and execution risk policy accepted independently",
    "W2 host-observed evidence contract accepted",
    "Broker UTC/DST proof, source rights, Bid/Ask/spread policy and comparison bounds "
    "(D3-D5) approved for the Monex-Demo account",
    "Reviewed MQL5 demo executor: broker-native OrderSend on its own chart, its own magic "
    "number, no UI automation, SAS StarEA and the snapshot EA untouched",
    "Enumerable position and deal-history export (per-position ticket, magic, comment, "
    "SL/TP; complete history for the reconciliation window) so ABSENT can be stated",
    "Explicit owner authorization for demo sending, recorded with scope, account and expiry",
    "Controlled demo UAT across sessions, spread spikes, gaps, restarts, terminal "
    "disconnects, requotes and limit breaches, with evidence reviewed",
    "Final CI verification on the exact merge SHA for the executor change",
)

Retcode = Literal["FILLED", "PARTIAL", "PLACED", "REJECTED", "UNCERTAIN"]

# MqlTradeResult retcodes (MQL5 TRADE_RETCODE_*). Anything not listed is
# UNCERTAIN: an unknown answer is not a rejection.
_RETCODES: dict[int, tuple[str, Retcode]] = {
    10008: ("PLACED", "PLACED"),
    10009: ("DONE", "FILLED"),
    10010: ("DONE_PARTIAL", "PARTIAL"),
    10004: ("REQUOTE", "REJECTED"),
    10006: ("REJECT", "REJECTED"),
    10007: ("CANCEL", "REJECTED"),
    10013: ("INVALID", "REJECTED"),
    10014: ("INVALID_VOLUME", "REJECTED"),
    10015: ("INVALID_PRICE", "REJECTED"),
    10016: ("INVALID_STOPS", "REJECTED"),
    10017: ("TRADE_DISABLED", "REJECTED"),
    10018: ("MARKET_CLOSED", "REJECTED"),
    10019: ("NO_MONEY", "REJECTED"),
    10020: ("PRICE_CHANGED", "REJECTED"),
    10021: ("PRICE_OFF", "REJECTED"),
    10022: ("INVALID_EXPIRATION", "REJECTED"),
    10024: ("TOO_MANY_REQUESTS", "REJECTED"),
    10026: ("SERVER_DISABLES_AT", "REJECTED"),
    10027: ("CLIENT_DISABLES_AT", "REJECTED"),
    10030: ("INVALID_FILL", "REJECTED"),
    10033: ("LIMIT_ORDERS", "REJECTED"),
    10034: ("LIMIT_VOLUME", "REJECTED"),
    10040: ("LIMIT_POSITIONS", "REJECTED"),
    # The request may or may not have reached the trade server.
    10011: ("ERROR", "UNCERTAIN"),
    10012: ("TIMEOUT", "UNCERTAIN"),
    10031: ("CONNECTION", "UNCERTAIN"),
    # The host's own statement, not the broker's: the command expired in the terminal folder
    # and the EA never claimed it, so no request was ever made.
    90010: ("NOT_SENT", "REJECTED"),
}


def classify_retcode(code: int | None) -> tuple[str, Retcode]:
    """`(name, lifecycle)` for an MT5 retcode. Missing or unknown is UNCERTAIN."""
    if code is None:
        return "NO_RESULT", "UNCERTAIN"
    return _RETCODES.get(int(code), (f"UNKNOWN_{int(code)}", "UNCERTAIN"))


@dataclass(frozen=True)
class Mt5OrderRequest:
    """The fields of an `MqlTradeRequest` for one market entry."""

    action: Literal["TRADE_ACTION_DEAL"]
    symbol: str
    volume: str
    type: Literal["ORDER_TYPE_BUY", "ORDER_TYPE_SELL"]
    price: str
    sl: str
    tp: str
    deviation: int
    magic: int
    comment: str
    type_filling: Literal["ORDER_FILLING_IOC", "ORDER_FILLING_FOK"]
    type_time: Literal["ORDER_TIME_GTC"]

    def as_dict(self) -> dict:
        return asdict(self)


def intent_comment(intent_id: str) -> str:
    """A short, deterministic order comment that names the intent."""
    comment = f"VSG:{hashlib.sha256(intent_id.encode()).hexdigest()[:16]}"
    assert len(comment) <= MAX_COMMENT
    return comment


def _normalize(value: Decimal, digits: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_EVEN)


def build_order_request(
    *,
    intent_id: str,
    direction: str,
    lot: Decimal,
    sl: Decimal,
    tp: Decimal,
    quote: Quote,
    spec: SymbolSpec,
    min_stop_distance: Decimal = Decimal("0"),
    filling: Literal["ORDER_FILLING_IOC", "ORDER_FILLING_FOK"] = "ORDER_FILLING_IOC",
    deviation: int = DEFAULT_DEVIATION_POINTS,
    tick_size: Decimal | None = None,
    unprotected: bool = False,
) -> Mt5OrderRequest:
    """Validate and build one broker-native market entry. Raises `ValueError` on any defect.

    `unprotected` is the owner's explicit choice of an entry without SL and TP: both are
    then exactly zero, and nothing else is relaxed.
    """
    if direction not in ("BUY", "SELL"):
        raise ValueError("direction must be BUY or SELL")
    if not re.fullmatch(r"[A-Za-z0-9._#-]{1,32}", spec.symbol):
        raise ValueError("invalid broker symbol")
    if not spec.trade_allowed:
        raise ValueError(f"trading is not permitted on {spec.symbol}")
    if any(not value.is_finite() for value in (
        lot, sl, tp, quote.bid, quote.ask, spec.volume_min, spec.volume_step,
        spec.volume_max, min_stop_distance,
    )) or spec.volume_step <= 0 or spec.volume_min <= 0 or min_stop_distance < 0:
        raise ValueError("order values or broker specification are invalid")
    if lot < spec.volume_min or lot > spec.volume_max:
        raise ValueError(f"volume {lot} outside [{spec.volume_min}, {spec.volume_max}]")
    if lot % spec.volume_step != 0:
        raise ValueError(f"volume {lot} is not a multiple of the step {spec.volume_step}")
    if quote.bid <= 0 or quote.ask < quote.bid:
        raise ValueError("quote missing or inverted")
    if not 0 <= deviation <= 1000:
        raise ValueError("deviation out of range")
    # A buy is filled at the ask and closed at the bid; a sell the reverse.
    price = quote.ask if direction == "BUY" else quote.bid
    exit_side = quote.bid if direction == "BUY" else quote.ask
    price, sl, tp = (_normalize(item, spec.digits) for item in (price, sl, tp))
    if tick_size is not None and (tick_size <= 0 or any(
        item % tick_size != 0 for item in (price, sl, tp)
    )):
        raise ValueError("entry, stop or target is off the broker tick grid")
    if unprotected:
        if sl != 0 or tp != 0:
            raise ValueError("an unprotected entry carries neither stop nor target")
    elif sl <= 0 or tp <= 0:
        raise ValueError("a protective stop and a target are both required")
    elif direction == "BUY" and not sl < exit_side < tp:
        raise ValueError("BUY stop must be below and target above the bid")
    elif direction == "SELL" and not tp < exit_side < sl:
        raise ValueError("SELL stop must be above and target below the ask")
    if not unprotected and min(abs(exit_side - sl), abs(tp - exit_side)) < min_stop_distance:
        raise ValueError(f"stop or target inside the broker's {min_stop_distance} stop level")
    return Mt5OrderRequest(
        action="TRADE_ACTION_DEAL",
        symbol=spec.symbol,
        volume=str(lot),
        type="ORDER_TYPE_BUY" if direction == "BUY" else "ORDER_TYPE_SELL",
        price=str(price),
        sl=str(sl),
        tp=str(tp),
        deviation=deviation,
        magic=VSIGNAL_MAGIC,
        comment=intent_comment(intent_id),
        type_filling=filling,
        type_time="ORDER_TIME_GTC",
    )


class PreparedMt5DemoExecutor(Mt5LocalReadOnlyBroker):
    """The Monex-Demo executor's shape, with sending compiled out.

    It reads exactly what the read-only adapter reads, so unknown exposure
    still fails closed. `order_send` validates the request it *would* send,
    so the whole pipeline up to the terminal is exercised offline, and then
    refuses. Its provenance is not SIMULATED, so automatic execution refuses
    it before planning anything.
    """

    provenance = "MT5_DEMO_EXECUTOR_PREPARED"

    def order_send(  # type: ignore[override]
        self, *, intent_id: str, direction: str, lot: Decimal, sl: Decimal, tp: Decimal,
    ) -> BrokerAck:
        request = build_order_request(
            intent_id=intent_id, direction=direction, lot=lot, sl=sl, tp=tp,
            quote=self.quote(), spec=self.spec(),
        )
        if not DEMO_SEND_AUTHORIZED:
            raise ExecutionNotAuthorized(
                f"Monex-Demo order sending is not authorized. A validated request "
                f"({request.comment}) was prepared and not sent. "
                f"{len(REMAINING_APPROVALS)} approvals remain."
            )
        raise ExecutionNotAuthorized("no broker transport is implemented")  # pragma: no cover
