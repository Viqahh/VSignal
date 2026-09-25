"""A6 D104: scanner response-contract semantic invariants — pure,
fully offline (§2-§5 of the D104 hardening prompt).

Proves the hardened `ScannerItem`/`DailyScannerResult` Pydantic models
reject every meaningful cross-field contradiction the external review
identified, while a genuinely valid object of each shape still
constructs successfully.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.scanner.models import (
    DailyScannerResult,
    ScannerCondition,
    ScannerItem,
    ScannerItemStatus,
    ScannerUnavailableReason,
    eligible_scanner_universe,
    scanner_asset_class,
)
from app.signals.models import Direction

_AS_OF = datetime(2026, 9, 20, 7, 0, 5, tzinfo=UTC)
_OPEN_TIME = datetime(2026, 9, 20, 6, 0, tzinfo=UTC)
_CLOSE_TIME = datetime(2026, 9, 20, 6, 59, 59, 999000, tzinfo=UTC)


def _available_item(**overrides) -> dict:
    base = dict(
        symbol="BTCUSDT",
        asset_class="CRYPTO",
        timeframe="H1",
        status=ScannerItemStatus.AVAILABLE,
        market_data_as_of=_AS_OF,
        market_data_provider="BINANCE",
        latest_observation=_CLOSE_TIME.isoformat(),
        latest_closed_candle_open_time=_OPEN_TIME,
        latest_closed_candle_close_time=_CLOSE_TIME,
        latest_closed_candle_close=Decimal("65000.5"),
        technical_bias=Direction.BUY,
        final_decision=None,
        technical_score=5,
        signal_strength=80,
        rsi14=55.0,
        adx14=20.0,
        breakout_high20=True,
        breakdown_low20=False,
        quality_notes=(),
        matched_conditions=(ScannerCondition.TECHNICAL_BIAS_BUY, ScannerCondition.BREAKOUT_HIGH20),
        qualifies=True,
        feature_version="features-v0.1",
        strategy_version="trend-baseline-v0.1",
        unavailable_reason=None,
    )
    base.update(overrides)
    return base


def _unavailable_item(symbol: str = "BTCUSDT", **overrides) -> dict:
    base = dict(
        symbol=symbol,
        asset_class=scanner_asset_class(symbol),
        timeframe="H1",
        status=ScannerItemStatus.UNAVAILABLE,
        unavailable_reason=ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE,
    )
    base.update(overrides)
    return base


def _items(timeframe: str = "H1") -> list[dict]:
    crypto = [
        _available_item(
            symbol="BTCUSDT",
            timeframe=timeframe,
            technical_bias=Direction.BUY,
            matched_conditions=(ScannerCondition.TECHNICAL_BIAS_BUY,),
            breakout_high20=False,
            qualifies=True,
        ),
        _available_item(
            symbol="ETHUSDT",
            timeframe=timeframe,
            technical_bias=Direction.SELL,
            matched_conditions=(ScannerCondition.TECHNICAL_BIAS_SELL,),
            breakout_high20=False,
            qualifies=True,
        ),
        _available_item(
            symbol="BNBUSDT",
            timeframe=timeframe,
            technical_bias=Direction.NO_TRADE,
            matched_conditions=(),
            breakout_high20=False,
            qualifies=False,
        ),
        _unavailable_item(symbol="SOLUSDT", timeframe=timeframe),
    ]
    return crypto + [
        _unavailable_item(symbol=symbol, timeframe=timeframe)
        for symbol in eligible_scanner_universe(timeframe)[4:]
    ]


def _valid_result(**overrides) -> dict:
    items = overrides.pop("items", _items())
    universe = eligible_scanner_universe("H1")
    base = dict(
        timeframe="H1",
        scan_reference_time=_AS_OF,
        universe=universe,
        total_markets=len(universe),
        available_markets=3,
        unavailable_markets=len(universe) - 3,
        qualifying_markets=2,
        items=items,
    )
    base.update(overrides)
    return base


# --- valid objects still pass ------------------------------------------


def test_valid_available_item_constructs():
    ScannerItem(**_available_item())


def test_valid_unavailable_item_constructs():
    ScannerItem(**_unavailable_item())


def test_valid_daily_result_constructs():
    DailyScannerResult(**_valid_result())


def test_valid_no_trade_item_with_no_conditions_constructs():
    ScannerItem(
        **_available_item(
            technical_bias=Direction.NO_TRADE,
            breakout_high20=False,
            matched_conditions=(),
            qualifies=False,
        )
    )


# --- ScannerItem: symbol/timeframe enums --------------------------------


def test_unsupported_symbol_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_available_item(symbol="DOGEUSDT"))


def test_unsupported_timeframe_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_available_item(timeframe="W1"))


# --- ScannerItem: AVAILABLE invariants -----------------------------------


def test_available_missing_market_data_as_of_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_available_item(market_data_as_of=None))


def test_available_with_unavailable_reason_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(
            **_available_item(unavailable_reason=ScannerUnavailableReason.SCANNER_ITEM_ERROR)
        )


# --- ScannerItem: UNAVAILABLE invariants ---------------------------------


def test_unavailable_missing_reason_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_unavailable_item(unavailable_reason=None))


def test_unavailable_with_technical_bias_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_unavailable_item(technical_bias=Direction.BUY))


def test_unavailable_with_latest_close_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_unavailable_item(latest_closed_candle_close=Decimal("100")))


def test_unavailable_with_matched_conditions_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_unavailable_item(matched_conditions=(ScannerCondition.BREAKOUT_HIGH20,)))


def test_unavailable_with_qualifies_true_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_unavailable_item(qualifies=True))


def test_unavailable_with_quality_notes_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_unavailable_item(quality_notes=("some note",)))


# --- ScannerItem: condition/qualification consistency --------------------


def test_qualifies_true_with_empty_matched_conditions_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(**_available_item(matched_conditions=(), qualifies=True))


def test_qualifies_false_with_nonempty_matched_conditions_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(
            **_available_item(
                matched_conditions=(ScannerCondition.BREAKOUT_HIGH20,), qualifies=False
            )
        )


def test_buy_item_missing_technical_bias_buy_condition_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(
            **_available_item(
                technical_bias=Direction.BUY,
                breakout_high20=False,
                matched_conditions=(),
                qualifies=False,
            )
        )


def test_no_trade_item_incorrectly_carrying_technical_bias_buy_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(
            **_available_item(
                technical_bias=Direction.NO_TRADE,
                breakout_high20=False,
                matched_conditions=(ScannerCondition.TECHNICAL_BIAS_BUY,),
                qualifies=True,
            )
        )


def test_breakout_true_without_condition_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(
            **_available_item(
                technical_bias=Direction.NO_TRADE,
                breakout_high20=True,
                matched_conditions=(),
                qualifies=False,
            )
        )


def test_breakout_false_carrying_condition_rejected():
    with pytest.raises(ValidationError):
        ScannerItem(
            **_available_item(
                technical_bias=Direction.NO_TRADE,
                breakout_high20=False,
                matched_conditions=(ScannerCondition.BREAKOUT_HIGH20,),
                qualifies=True,
            )
        )


def test_condition_order_must_be_deterministic():
    with pytest.raises(ValidationError):
        ScannerItem(
            **_available_item(
                technical_bias=Direction.BUY,
                breakout_high20=True,
                matched_conditions=(
                    ScannerCondition.BREAKOUT_HIGH20,
                    ScannerCondition.TECHNICAL_BIAS_BUY,
                ),
                qualifies=True,
            )
        )


# --- DailyScannerResult: universe/order ----------------------------------


def test_wrong_universe_symbol_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(universe=("BTCUSDT", "ETHUSDT", "BNBUSDT", "DOGEUSDT")))


def test_duplicate_universe_symbol_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(universe=("BTCUSDT", "BTCUSDT", "BNBUSDT", "SOLUSDT")))


def test_wrong_universe_order_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(universe=("ETHUSDT", "BTCUSDT", "BNBUSDT", "SOLUSDT")))


def test_fewer_than_four_items_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(items=_items()[:3], total_markets=3))


def test_more_than_four_items_rejected():
    extra = _items() + [_unavailable_item(symbol="BTCUSDT")]
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(items=extra))


def test_wrong_item_order_rejected():
    items = _items()
    items[0], items[1] = items[1], items[0]
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(items=items))


def test_duplicate_item_symbol_rejected():
    items = _items()
    items[3] = _unavailable_item(symbol="BTCUSDT")
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(items=items))


def test_item_timeframe_mismatch_with_result_timeframe_rejected():
    items = _items(timeframe="H1")
    items[0] = _available_item(
        symbol="BTCUSDT", timeframe="H4", matched_conditions=(ScannerCondition.TECHNICAL_BIAS_BUY,)
    )
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(items=items, timeframe="H1"))


# --- DailyScannerResult: counts -------------------------------------------


def test_total_markets_wrong_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(total_markets=999))


def test_available_markets_incorrect_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(available_markets=4, unavailable_markets=1))


def test_unavailable_markets_incorrect_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(unavailable_markets=0))


def test_qualifying_markets_incorrect_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(qualifying_markets=999))


def test_contract_version_mismatch_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(contract_version="daily-scanner-v0.1"))


def test_extra_field_rejected():
    with pytest.raises(ValidationError):
        DailyScannerResult(**_valid_result(predicted_side="BUY"))
