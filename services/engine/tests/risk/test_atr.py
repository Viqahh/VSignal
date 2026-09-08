import math
from decimal import Decimal

import pytest

from app.risk.engine import evaluate_risk
from app.risk.errors import RiskInputError
from app.risk.models import ATR_TOO_SMALL
from app.signals.models import Direction

from .conftest import aligned, make_candle, make_feature_row, make_signal

ENTRY = Decimal("100")


def test_atr_zero_is_no_trade_atr_too_small():
    signal, features, candle = aligned(Direction.BUY, atr14=0.0)
    d = evaluate_risk(signal, features, candle, ENTRY)
    assert d.candidate_direction is Direction.BUY
    assert d.direction is Direction.NO_TRADE
    assert d.risk_reasons == (ATR_TOO_SMALL,)
    assert d.stop is None
    assert d.risk_distance is None
    assert d.targets == ()
    assert d.confidence is None


def test_negative_atr_on_ready_row_is_input_error():
    signal, features, candle = aligned(Direction.BUY, atr14=-1.0)
    with pytest.raises(RiskInputError, match="negative atr14"):
        evaluate_risk(signal, features, candle, ENTRY)


@pytest.mark.parametrize("bad", [None, math.nan, math.inf, -math.inf])
def test_none_or_non_finite_atr_on_ready_row_is_input_error(bad):
    signal = make_signal(Direction.BUY)
    features = make_feature_row(atr14=bad)
    candle = make_candle()
    with pytest.raises(RiskInputError, match="invalid atr14"):
        evaluate_risk(signal, features, candle, ENTRY)
