from decimal import Decimal

from app.persistence import get_signal_events
from app.persistence.enums import GenerationResult, SignalEventType, SignalStatus
from app.signals.models import Direction

from .conftest import GENERATED_AT, make_candle, persist, requires_db

pytestmark = requires_db


def _check_created(result, side: str):
    signal = result.signal
    assert result.created_signal is True
    assert signal.status is SignalStatus.ACTIVE
    assert signal.closed_at is None
    assert signal.side == side
    assert signal.style == "DAY_TRADE"  # H1
    assert signal.signal_schema_version == "vsignal-signal-v1"
    assert signal.market == "CRYPTO"
    assert signal.provider == "BINANCE"
    assert signal.strategy_version == "trend-baseline-v0.1"
    assert signal.feature_version == "features-v0.1"
    assert signal.risk_version == "risk-v0.1"
    assert signal.signal_strength == 100
    assert signal.confidence is None
    assert signal.expires_at is not None
    assert signal.market_data_as_of == make_candle().close_time
    assert signal.generated_at == GENERATED_AT

    events = get_signal_events(signal.id)
    assert [e.event_type for e in events] == [SignalEventType.SIGNAL_CREATED]
    assert events[0].price == signal.entry
    assert events[0].occurred_at == signal.generated_at

    run = result.generation_run
    assert run.result is GenerationResult.SIGNAL
    assert run.signal_id == signal.id
    assert run.error_code is None
    assert run.duration_ms == 42
    assert run.data_as_of == make_candle().close_time


def test_accepted_buy_creates_signal_run_and_one_event():
    result = persist(Direction.BUY, structure_low20=99.0, atr14=4.0)
    _check_created(result, "BUY")
    s = result.signal
    # exact Decimal geometry (ATR-min: R = 1.25 * 4 = 5)
    assert s.entry == Decimal("100")
    assert s.stop_loss == Decimal("95.00")
    assert (s.tp1, s.tp2, s.tp3) == (Decimal("110.00"), Decimal("115.00"), Decimal("120.00"))
    assert list(s.contributions) == [{"rule_id": "TREND_FULL_BULL", "score": 3}]
    assert s.quality_reasons == ()
    assert s.risk_reasons == ()


def test_accepted_sell_is_mirrored():
    result = persist(signal=_sell_signal(), structure_high20=101.0, atr14=4.0)
    _check_created(result, "SELL")
    s = result.signal
    assert s.stop_loss == Decimal("105.00")
    assert (s.tp1, s.tp2, s.tp3) == (Decimal("90.00"), Decimal("85.00"), Decimal("80.00"))
    assert s.stop_loss > s.entry > s.tp1 > s.tp2 > s.tp3


def _sell_signal():
    from app.signals.models import Contribution, SignalDecision

    from .conftest import ANALYSIS_OPEN_TIME

    return SignalDecision(
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=ANALYSIS_OPEN_TIME,
        direction=Direction.SELL,
        raw_score=-8,
        technical_score=-8,
        signal_strength=100,
        confidence=None,
        contributions=(Contribution(rule_id="TREND_FULL_BEAR", score=-3),),
        quality_reasons=(),
    )
