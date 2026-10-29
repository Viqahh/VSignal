"""Pure, synthetic-fixture-only XAUUSD trade evaluation; no market-data access."""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Context, Decimal, localcontext
from hashlib import sha256


POLICY = "synthetic-xauusd-trade-v0.2"
INPUT_VERSION = "synthetic-quote-fixture-v0.2"
LABEL = "SYNTHETIC_TEST_ONLY"


@dataclass(frozen=True)
class Plan:
    decision_id: str
    decision_at: datetime
    direction: str
    entry_limit: Decimal
    stop: Decimal
    target: Decimal
    expires_at: datetime
    units: Decimal
    entry_slippage: Decimal
    exit_slippage: Decimal
    commission_per_side: Decimal
    other_fees: Decimal
    excluded_reason: str | None = None


@dataclass(frozen=True)
class Quote:
    at: datetime
    bid: Decimal
    ask: Decimal
    spread: Decimal


@dataclass(frozen=True)
class Range:
    """Synthetic side-price envelope for [start, end); never an executable fill."""
    start: datetime
    end: datetime
    bid_low: Decimal
    bid_high: Decimal
    ask_low: Decimal
    ask_high: Decimal


@dataclass(frozen=True)
class Case:
    plan: Plan
    events: tuple[Quote | Range, ...]


def _number(value: Decimal, *, positive: bool = False) -> str:
    if (
        not isinstance(value, Decimal)
        or not value.is_finite()
        or value < 0
        or (positive and value == 0)
    ):
        raise ValueError("numeric inputs must be finite Decimal values with the required sign")
    if len(value.as_tuple().digits) > 50 or not -18 <= value.as_tuple().exponent <= 18:
        raise ValueError("synthetic decimal exceeds supported precision or scale")
    return _canonical(value)


def _canonical(value: Decimal) -> str:
    if value == 0:
        return "0"
    rendered = format(value, "f")
    return rendered.rstrip("0").rstrip(".") if "." in rendered else rendered


def _time(value: datetime) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _plan_data(plan: Plan) -> dict:
    if not isinstance(plan, Plan):
        raise ValueError("a Plan is required")
    if (not isinstance(plan.decision_id, str) or not plan.decision_id.strip()
            or plan.direction not in ("BUY", "SELL")):
        raise ValueError("decision_id and BUY/SELL direction are required")
    if plan.excluded_reason is not None and (
        not isinstance(plan.excluded_reason, str) or not plan.excluded_reason.strip()
    ):
        raise ValueError("excluded_reason must be nonempty")
    decision, expiry = _time(plan.decision_at), _time(plan.expires_at)
    if expiry <= decision:
        raise ValueError("expiry must follow decision")
    numbers = {
        name: _number(
            getattr(plan, name), positive=name in {"entry_limit", "stop", "target", "units"}
        )
        for name in (
            "entry_limit", "stop", "target", "units", "entry_slippage", "exit_slippage",
            "commission_per_side", "other_fees",
        )
    }
    entry, stop, target = (getattr(plan, name) for name in ("entry_limit", "stop", "target"))
    if not (stop < entry < target if plan.direction == "BUY" else target < entry < stop):
        raise ValueError("invalid stop/entry/target geometry")
    return {"decision_id": plan.decision_id, "decision_at": decision, "expires_at": expiry,
            "direction": plan.direction, "excluded_reason": plan.excluded_reason, **numbers}


def _event_data(event: Quote | Range) -> dict:
    if isinstance(event, Quote):
        bid, ask = _number(event.bid, positive=True), _number(event.ask, positive=True)
        spread = _number(event.spread)
        if event.ask < event.bid:
            raise ValueError("ask must be at least bid")
        with localcontext(Context(prec=128)):
            if event.ask - event.bid != event.spread:
                raise ValueError("explicit spread must equal ask minus bid")
        return {"kind": "QUOTE", "at": _time(event.at), "bid": bid, "ask": ask, "spread": spread}
    if not isinstance(event, Range):
        raise ValueError("unknown market event")
    start, end = _time(event.start), _time(event.end)
    if end <= start:
        raise ValueError("range end must follow start")
    values = {name: _number(getattr(event, name), positive=True)
              for name in ("bid_low", "bid_high", "ask_low", "ask_high")}
    if (event.bid_low > event.bid_high or event.ask_low > event.ask_high
            or event.bid_low > event.ask_low or event.bid_high > event.ask_high):
        raise ValueError("invalid bid/ask range")
    return {"kind": "RANGE", "start": start, "end": end, **values}


def _evaluate(case: Case, plan_data: dict, event_data: list[dict]) -> dict:
    plan = case.plan
    trade_id = _digest({"policy": POLICY, "input_version": INPUT_VERSION, "plan": plan_data})
    base = {"label": LABEL, "policy": POLICY, "input_version": INPUT_VERSION,
            "trade_id": trade_id, "decision_id": plan.decision_id,
            "input_hash": _digest({"plan": plan_data, "events": event_data})}
    if plan.excluded_reason is not None:
        if case.events:
            raise ValueError("excluded decisions cannot carry events")
        return {**base, "state": "EXCLUDED", "net": None, "reason": plan.excluded_reason}

    fill: Quote | None = None
    exit_price: Decimal | None = None
    exit_at: datetime | None = None
    covered_until: datetime | None = None
    state = "UNFILLED"
    for event in case.events:
        at = event.at if isinstance(event, Quote) else event.end
        if at > plan.expires_at:
            break
        if fill is None:
            if isinstance(event, Quote) and plan.decision_at < event.at < plan.expires_at:
                if (plan.direction == "BUY" and event.ask <= plan.entry_limit) or (
                    plan.direction == "SELL" and event.bid >= plan.entry_limit
                ):
                    side = event.ask if plan.direction == "BUY" else event.bid
                    with localcontext(Context(prec=128)):
                        actual = (side + plan.entry_slippage if plan.direction == "BUY"
                                  else side - plan.entry_slippage)
                    if not (plan.stop < actual <= plan.entry_limit < plan.target
                            if plan.direction == "BUY"
                            else plan.target < plan.entry_limit <= actual < plan.stop):
                        raise ValueError("slippage-adjusted fill violates limit or geometry")
                    fill = event
                    covered_until = event.at
                    state = "UNRESOLVED"
                    exit_side = event.bid if plan.direction == "BUY" else event.ask
                    if (exit_side <= plan.stop if plan.direction == "BUY"
                            else exit_side >= plan.stop):
                        state = "AMBIGUOUS"
                        break
            continue
        start = event.at if isinstance(event, Quote) else event.start
        if start != covered_until:
            state = "UNRESOLVED"
            break
        if isinstance(event, Quote):
            side = event.bid if plan.direction == "BUY" else event.ask
            tp = side >= plan.target if plan.direction == "BUY" else side <= plan.target
            sl = side <= plan.stop if plan.direction == "BUY" else side >= plan.stop
        else:
            tp = (event.bid_high >= plan.target if plan.direction == "BUY"
                  else event.ask_low <= plan.target)
            sl = (event.bid_low <= plan.stop if plan.direction == "BUY"
                  else event.ask_high >= plan.stop)
        if isinstance(event, Range) and (tp or sl):
            state = "AMBIGUOUS" if tp and sl else "UNRESOLVED"
            break
        covered_until = at
        if tp or sl:
            state = "TP" if tp else "SL"
            exit_price = side
            exit_at = at
            break
        if isinstance(event, Quote) and event.at == plan.expires_at:
            state, exit_price, exit_at = "EXPIRY", side, at

    if fill is None:
        return {**base, "state": "UNFILLED", "net": None, "reason": "NO_POST_DECISION_FILL"}
    if exit_price is None or exit_at is None:
        return {**base, "state": state, "net": None, "reason": "NO_UNAMBIGUOUS_EXIT"}

    entry_side = fill.ask if plan.direction == "BUY" else fill.bid
    # Bid/Ask already includes spread; only supplied slippage and fees are added.
    with localcontext(Context(prec=128)):
        entry_fill = (entry_side + plan.entry_slippage if plan.direction == "BUY"
                      else entry_side - plan.entry_slippage)
        exit_fill = (exit_price - plan.exit_slippage if plan.direction == "BUY"
                     else exit_price + plan.exit_slippage)
        if entry_fill <= 0 or exit_fill <= 0:
            raise ValueError("slippage makes an executable price nonpositive")
        gross = exit_fill - entry_fill if plan.direction == "BUY" else entry_fill - exit_fill
        net = gross * plan.units - 2 * plan.commission_per_side - plan.other_fees
    outcome = "WIN" if net > 0 else "LOSS" if net < 0 else "FLAT"
    net_text = _canonical(net) if net >= 0 else "-" + _canonical(-net)
    return {**base, "state": state, "outcome": outcome, "net": net_text,
            "fill_at": _time(fill.at), "exit_at": _time(exit_at), "reason": None}


def evaluate(cases: tuple[Case, ...]) -> dict:
    """Return byte-stable ledger and counts; inputs must be synthetic fixtures."""
    seen: dict[str, dict] = {}
    for case in cases:
        if not isinstance(case, Case) or not isinstance(case.events, tuple):
            raise ValueError("cases require a Plan and tuple of events")
        plan_data = _plan_data(case.plan)
        event_data = [_event_data(event) for event in case.events]
        previous_end = case.plan.decision_at
        previous_event: Quote | Range | None = None
        for event in case.events:
            start = event.at if isinstance(event, Quote) else event.start
            end = event.at if isinstance(event, Quote) else event.end
            if start <= case.plan.decision_at or start < previous_end or (
                start == previous_end and not isinstance(event, Range)
                and not isinstance(previous_event, Range)
            ):
                raise ValueError("events must be chronological and non-overlapping")
            if isinstance(event, Range) and isinstance(previous_event, Quote):
                if start == previous_event.at and not (
                    event.bid_low <= previous_event.bid <= event.bid_high
                    and event.ask_low <= previous_event.ask <= event.ask_high
                ):
                    raise ValueError("range contradicts its starting quote")
            previous_end = end
            previous_event = event
        row = _evaluate(case, plan_data, event_data)
        prior = seen.get(case.plan.decision_id)
        if prior is not None and prior != row:
            raise ValueError("conflicting duplicate decision_id")
        seen[case.plan.decision_id] = row

    ledger = sorted(seen.values(), key=lambda row: row["trade_id"])
    counts = {name: 0 for name in (
        "decisions", "eligible", "filled", "closed_adjudicable", "wins", "losses", "flats",
        "unfilled", "ambiguous", "unresolved", "excluded",
    )}
    counts["decisions"] = len(ledger)
    for row in ledger:
        if row["state"] == "EXCLUDED":
            counts["excluded"] += 1
            continue
        counts["eligible"] += 1
        if row["state"] == "UNFILLED":
            counts["unfilled"] += 1
            continue
        counts["filled"] += 1
        if row["state"] == "AMBIGUOUS":
            counts["ambiguous"] += 1
        elif row["state"] == "UNRESOLVED":
            counts["unresolved"] += 1
        else:
            counts["closed_adjudicable"] += 1
            counts[{"WIN": "wins", "LOSS": "losses", "FLAT": "flats"}[row["outcome"]]] += 1
    denominator = counts["closed_adjudicable"]
    with localcontext(Context(prec=28)):
        rate = None if denominator == 0 else str(Decimal(counts["wins"]) / Decimal(denominator))
    result = {"label": LABEL, "policy": POLICY, "input_version": INPUT_VERSION,
              "ledger": ledger, "counts": counts, "numerator": counts["wins"],
              "denominator": denominator, "sample_size": denominator,
              "win_rate": rate, "rate_status": "N/A" if denominator == 0 else "COMPUTED"}
    result["ledger_hash"] = _digest(ledger)
    result["aggregate_hash"] = _digest({key: value for key, value in result.items()
                                        if key != "ledger"})
    return result
