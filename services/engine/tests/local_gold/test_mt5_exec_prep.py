"""G7 preparation: the Monex-Demo request path, offline and send-disabled.

No terminal, socket or order. These pin what the future executor must send
and how it must read the answer, and that sending stays impossible.
"""

from __future__ import annotations

import inspect
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

import app.local_gold_mt5_exec as prep
from app.local_gold_broker import BrokerUnavailable, ExecutionNotAuthorized, Quote, SymbolSpec
from app.local_gold_mt5_exec import (
    DEMO_SEND_AUTHORIZED,
    MAX_COMMENT,
    REMAINING_APPROVALS,
    VSIGNAL_MAGIC,
    PreparedMt5DemoExecutor,
    build_order_request,
    classify_retcode,
    intent_comment,
)

NOW = datetime(2026, 9, 23, 6, 0, tzinfo=UTC)
SPEC = SymbolSpec(symbol="XAUUSD.m", volume_min=Decimal("0.01"), volume_step=Decimal("0.01"),
                  volume_max=Decimal("20"), contract_size=Decimal("100"), digits=2,
                  commission_per_lot=Decimal("0"), trade_allowed=True)
QUOTE = Quote(bid=Decimal("2700.00"), ask=Decimal("2700.30"), at_utc=NOW)


def build(**overrides):
    base = {"intent_id": "SIMULATED:M15:BUY:2026-09-23T05:45:00+00:00", "direction": "BUY",
            "lot": Decimal("0.02"), "sl": Decimal("2696.30"), "tp": Decimal("2706.30"),
            "quote": QUOTE, "spec": SPEC}
    return build_order_request(**{**base, **overrides})


def test_sending_is_disabled_in_code_and_not_configurable():
    assert DEMO_SEND_AUTHORIZED is False
    source = inspect.getsource(prep)
    assert "os.environ" not in source and "getenv" not in source
    assert len(REMAINING_APPROVALS) >= 7


def test_a_buy_request_is_broker_native_and_hits_the_ask():
    request = build()
    assert request.action == "TRADE_ACTION_DEAL" and request.type == "ORDER_TYPE_BUY"
    assert request.price == "2700.30" and request.sl == "2696.30" and request.tp == "2706.30"
    assert request.volume == "0.02" and request.magic == VSIGNAL_MAGIC
    assert request.type_time == "ORDER_TIME_GTC"
    assert len(request.comment) <= MAX_COMMENT
    assert request.comment == intent_comment("SIMULATED:M15:BUY:2026-09-23T05:45:00+00:00")


def test_a_sell_request_hits_the_bid():
    request = build(direction="SELL", sl=Decimal("2704.00"), tp=Decimal("2694.00"))
    assert request.type == "ORDER_TYPE_SELL" and request.price == "2700.00"


def test_the_comment_differs_per_intent_and_carries_no_raw_identity():
    first, second = intent_comment("a:M15:BUY:x"), intent_comment("a:H1:BUY:x")
    assert first != second and "M15" not in first


def test_prices_are_normalized_to_the_symbol_digits():
    request = build(sl=Decimal("2696.304"), tp=Decimal("2706.296"))
    assert (request.sl, request.tp) == ("2696.30", "2706.30")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"direction": "NO_TRADE"}, "BUY or SELL"),
        ({"lot": Decimal("0.015")}, "step"),
        ({"lot": Decimal("0.001")}, "outside"),
        ({"lot": Decimal("25")}, "outside"),
        ({"sl": Decimal("0")}, "protective stop"),
        ({"sl": Decimal("2701")}, "below"),
        ({"tp": Decimal("2699")}, "below"),
        ({"direction": "SELL"}, "above"),
        ({"quote": Quote(bid=Decimal("2700.3"), ask=Decimal("2700"), at_utc=NOW)}, "inverted"),
        ({"spec": SymbolSpec(**{**SPEC.__dict__, "trade_allowed": False})}, "not permitted"),
        ({"deviation": -1}, "deviation"),
        ({"tick_size": Decimal("0.04")}, "tick grid"),
        ({"lot": Decimal("NaN")}, "invalid"),
        ({"spec": SymbolSpec(**{**SPEC.__dict__, "volume_step": Decimal("0")})}, "invalid"),
        ({"spec": SymbolSpec(**{**SPEC.__dict__, "symbol": "XAU/USD"})}, "invalid broker symbol"),
    ],
)
def test_a_defective_request_is_refused_never_corrected(change, message):
    with pytest.raises(ValueError, match=message):
        build(**change)


def test_the_broker_stop_level_is_enforced():
    with pytest.raises(ValueError, match="stop level"):
        build(min_stop_distance=Decimal("5"))


@pytest.mark.parametrize(
    ("code", "lifecycle"),
    [(10009, "FILLED"), (10008, "PLACED"), (10010, "PARTIAL"), (10006, "REJECTED"),
     (10016, "REJECTED"), (10019, "REJECTED"), (10018, "REJECTED"), (10012, "UNCERTAIN"),
     (10031, "UNCERTAIN"), (10011, "UNCERTAIN"), (99999, "UNCERTAIN"), (None, "UNCERTAIN")],
)
def test_only_definitive_retcodes_resolve_an_intent(code, lifecycle):
    assert classify_retcode(code)[1] == lifecycle


def _export(tmp_path: Path, **extra) -> Path:
    path = tmp_path / "monex.json"
    path.write_text(json.dumps({
        "login_masked": "MT5-****1234", "server": "Monex-Demo", "currency": "USD",
        "is_demo": True, "balance": "1000", "equity": "1000", "free_margin": "1000",
        "leverage": 100, "read_at_utc": NOW.isoformat(), "bid": "2700.00", "ask": "2700.30",
        "symbol_spec": {"symbol": "XAUUSD.m", "volume_min": "0.01", "volume_step": "0.01",
                        "volume_max": "20", "contract_size": "100", "digits": 2,
                        "trade_allowed": True},
        **extra,
    }))
    return path


def test_the_prepared_executor_validates_then_refuses_to_send(tmp_path: Path):
    executor = PreparedMt5DemoExecutor(_export(tmp_path, positions=[]))
    with pytest.raises(ExecutionNotAuthorized, match="not authorized"):
        executor.order_send(intent_id="i", direction="BUY", lot=Decimal("0.01"),
                            sl=Decimal("2696.30"), tp=Decimal("2706.30"))
    # A defective request fails validation before the authorization refusal.
    with pytest.raises(ValueError):
        executor.order_send(intent_id="i", direction="BUY", lot=Decimal("0.01"),
                            sl=Decimal("2701"), tp=Decimal("2706.30"))


def test_the_prepared_executor_never_assumes_flat_exposure(tmp_path: Path):
    unknown = PreparedMt5DemoExecutor(_export(tmp_path, positions_unavailable="aggregates only"))
    with pytest.raises(BrokerUnavailable):
        unknown.positions()
    silent = PreparedMt5DemoExecutor(_export(tmp_path))
    with pytest.raises(BrokerUnavailable, match="never assumed to be zero"):
        silent.positions()


def test_the_prepared_executor_is_wired_into_no_route():
    from app.api import local_gold_exec as api

    assert "local_gold_mt5_exec" not in inspect.getsource(api)
    assert "PreparedMt5DemoExecutor" not in inspect.getsource(api)
