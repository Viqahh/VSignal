"""A6 scanner condition evaluation — pure, fully offline (§58)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.analysis.models import (
    AnalysisVersions,
    DecisionSupportAnalysis,
    MarketOverview,
    RiskScenario,
    RiskScenarioStatus,
    TechnicalAnalysis,
)
from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.scanner import SCANNER_VERSION, ScannerCondition, ScannerItemStatus
from app.scanner.engine import build_available_item, evaluate_conditions
from app.signals.models import Direction


def _candle(symbol: str = "BTCUSDT") -> Candle:
    return Candle(
        symbol=symbol,
        timeframe="H1",
        open_time=datetime(2024, 6, 1, tzinfo=UTC),
        close_time=datetime(2024, 6, 1, 0, 59, 59, 999000, tzinfo=UTC),
        open=Decimal("100"),
        high=Decimal("110"),
        low=Decimal("90"),
        close=Decimal("105"),
        volume=Decimal("10"),
        quote_volume=Decimal("1000"),
        trade_count=5,
        is_closed=True,
        fetched_at=datetime(2024, 6, 1, 1, 0, tzinfo=UTC),
    )


def _feature_row(
    *,
    symbol: str = "BTCUSDT",
    rsi14: float = 55.0,
    adx14: float = 18.0,
    breakout_high20: bool = False,
    breakdown_low20: bool = False,
) -> FeatureRow:
    return FeatureRow(
        feature_version="features-v0.1",
        symbol=symbol,
        timeframe="H1",
        open_time=datetime(2024, 6, 1, tzinfo=UTC),
        ema20=100.0, ema50=100.0, ema100=100.0, ema20_slope=0.0, ema50_slope=0.0,
        close_vs_ema20=0.0, close_vs_ema50=0.0, close_vs_ema100=0.0, rsi14=rsi14,
        atr14=4.0, atr14_pct=0.04,
        bb_middle20=100.0, bb_upper20_2=102.0, bb_lower20_2=98.0,
        bb_position20=0.5, bb_width20=0.04, return_volatility20=0.01,
        adx14=adx14, plus_di14=10.0, minus_di14=10.0,
        structure_high20=101.0, structure_low20=99.0,
        distance_to_structure_high20=0.05, distance_to_structure_low20=0.05,
        breakout_high20=breakout_high20, breakdown_low20=breakdown_low20,
        volume_change_1=0.0, volume_zscore20=0.0,
        return_1=0.0, return_3=0.0, return_12=0.0, return_24h_equivalent=0.0,
        is_ready=True,
    )


def _analysis(
    *,
    symbol: str = "BTCUSDT",
    bias: Direction = Direction.NO_TRADE,
    breakout_high20: bool = False,
    breakdown_low20: bool = False,
    technical_score: int | None = 5,
    signal_strength: int | None = 80,
    rsi14: float = 55.0,
    adx14: float = 18.0,
) -> DecisionSupportAnalysis:
    candle = _candle(symbol)
    return DecisionSupportAnalysis(
        contract_version="decision-support-analysis-v0.1",
        market_overview=MarketOverview(
            symbol=symbol,
            timeframe="H1",
            latest_closed_candle=candle,
            features=_feature_row(
                symbol=symbol,
                rsi14=rsi14,
                adx14=adx14,
                breakout_high20=breakout_high20,
                breakdown_low20=breakdown_low20,
            ),
            market_data_as_of=candle.close_time,
            market_data_provider="BINANCE",
        ),
        technical_analysis=TechnicalAnalysis(
            technical_bias=bias,
            technical_score=technical_score,
            signal_strength=signal_strength,
            contributions=(),
            quality_notes=("note-a", "note-b"),
        ),
        risk_scenario=RiskScenario(
            status=RiskScenarioStatus.UNAVAILABLE_NO_REFERENCE_ENTRY,
            analysis_price=candle.close,
        ),
        versions=AnalysisVersions(
            contract_version="decision-support-analysis-v0.1",
            feature_version="features-v0.1",
            strategy_version="trend-baseline-v0.1",
            risk_version="risk-v0.1",
        ),
    )


def test_buy_bias_adds_technical_bias_buy_condition():
    conditions = evaluate_conditions(_analysis(bias=Direction.BUY))
    assert conditions == (ScannerCondition.TECHNICAL_BIAS_BUY,)


def test_sell_bias_adds_technical_bias_sell_condition():
    conditions = evaluate_conditions(_analysis(bias=Direction.SELL))
    assert conditions == (ScannerCondition.TECHNICAL_BIAS_SELL,)


def test_no_trade_bias_adds_no_direction_condition():
    conditions = evaluate_conditions(_analysis(bias=Direction.NO_TRADE))
    assert ScannerCondition.TECHNICAL_BIAS_BUY not in conditions
    assert ScannerCondition.TECHNICAL_BIAS_SELL not in conditions


def test_breakout_true_adds_breakout_condition():
    conditions = evaluate_conditions(_analysis(breakout_high20=True))
    assert ScannerCondition.BREAKOUT_HIGH20 in conditions


def test_breakdown_true_adds_breakdown_condition():
    conditions = evaluate_conditions(_analysis(breakdown_low20=True))
    assert ScannerCondition.BREAKDOWN_LOW20 in conditions


def test_no_trade_with_breakout_still_matches_breakout_only():
    """A NO_TRADE bias with a true breakout flag qualifies via
    BREAKOUT_HIGH20 alone -- breakout is not itself a directional claim,
    and qualification never infers a trade direction from it."""
    conditions = evaluate_conditions(_analysis(bias=Direction.NO_TRADE, breakout_high20=True))
    assert conditions == (ScannerCondition.BREAKOUT_HIGH20,)


def test_multiple_conditions_preserved_in_deterministic_order():
    conditions = evaluate_conditions(
        _analysis(bias=Direction.BUY, breakout_high20=True, breakdown_low20=True)
    )
    assert conditions == (
        ScannerCondition.TECHNICAL_BIAS_BUY,
        ScannerCondition.BREAKOUT_HIGH20,
        ScannerCondition.BREAKDOWN_LOW20,
    )


def test_no_condition_qualifies_false():
    item = build_available_item(symbol="BTCUSDT", timeframe="H1", analysis=_analysis())
    assert item.matched_conditions == ()
    assert item.qualifies is False
    assert item.status == ScannerItemStatus.AVAILABLE


def test_any_condition_qualifies_true():
    item = build_available_item(
        symbol="BTCUSDT", timeframe="H1", analysis=_analysis(bias=Direction.SELL)
    )
    assert item.qualifies is True


def test_rsi_and_adx_do_not_create_conditions():
    conditions = evaluate_conditions(_analysis(rsi14=95.0, adx14=99.0))
    assert conditions == ()


def test_signal_strength_does_not_create_conditions():
    conditions = evaluate_conditions(_analysis(signal_strength=100))
    assert conditions == ()


def test_no_confidence_or_probability_field_exists():
    from app.scanner.models import ScannerItem

    fields = set(ScannerItem.model_fields)
    forbidden = {"confidence", "probability", "win_probability", "profit_probability",
                 "reference_entry", "stop", "target", "risk_scenario", "ai_score"}
    assert not fields & forbidden


def test_public_decimal_close_stays_string_serialized_through_api_model():
    item = build_available_item(symbol="BTCUSDT", timeframe="H1", analysis=_analysis())
    dumped = item.model_dump(mode="json")
    assert isinstance(dumped["latest_closed_candle_close"], str)
    assert dumped["latest_closed_candle_close"] == "105"


def test_scanner_version_exact():
    assert SCANNER_VERSION == "daily-scanner-v0.1"


def test_rsi_adx_breakout_flags_carried_through_item():
    item = build_available_item(
        symbol="BTCUSDT",
        timeframe="H1",
        analysis=_analysis(rsi14=71.5, adx14=23.0, breakout_high20=True),
    )
    assert item.rsi14 == 71.5
    assert item.adx14 == 23.0
    assert item.breakout_high20 is True
    assert item.breakdown_low20 is False
    assert item.quality_notes == ("note-a", "note-b")
    assert item.feature_version == "features-v0.1"
    assert item.strategy_version == "trend-baseline-v0.1"
