"""Triple-barrier golden cases (§§11-14, §22 Barriers).

All hand-computable. ``resolve_target`` is called directly with tiny candle
lists; ``stop`` / ``target`` are fixed and every equality boundary is inclusive.
"""

from datetime import timedelta
from decimal import Decimal

import pytest

from app.backtest.barriers import LOWER_TIMEFRAME_PREFERENCE, resolve_target
from app.backtest.models import Outcome, Resolution

from .conftest import START, candle

D = Decimal
H1 = "H1"
M15 = "M15"
STOP = D("95")
TARGET = D("110")
IV = timedelta(hours=1)


def _h1(i, o, h, low, c):
    return candle(open_time=START + IV * i, timeframe=H1, o=o, h=h, low=low, c=c)


def _m15(i, o, h, low, c):
    return candle(
        open_time=START + timedelta(minutes=15) * i,
        timeframe=M15, o=o, h=h, low=low, c=c,
    )


def _resolve(side, cands, *, expires_idx=None, lower=()):
    expires_at = cands[expires_idx if expires_idx is not None else len(cands) - 1].close_time
    return resolve_target(
        side=side,
        stop=STOP,
        target=TARGET,
        series=cands,
        entry_index=0,
        expires_at=expires_at,
        base_timeframe=H1,
        lower_candidates=lower,
    )


# --------------------------------------------------------------------------- #
# BUY
# --------------------------------------------------------------------------- #

def test_buy_target_intrabar():
    r = _resolve("BUY", [_h1(0, 100, 111, 99, 105)])
    assert (r.outcome, r.resolution, r.exit_reference) == (
        Outcome.WIN, Resolution.TARGET_INTRABAR, TARGET,
    )


def test_buy_stop_intrabar():
    r = _resolve("BUY", [_h1(0, 100, 104, 94, 96)])
    assert (r.outcome, r.resolution, r.exit_reference) == (
        Outcome.LOSS, Resolution.STOP_INTRABAR, STOP,
    )


def test_buy_target_gap_capped():
    r = _resolve("BUY", [_h1(0, 112, 115, 111, 113)])
    assert r.outcome is Outcome.WIN
    assert r.resolution is Resolution.TARGET_GAP_CAPPED
    assert r.exit_reference == TARGET  # capped, not the 112 open


def test_buy_stop_gap_uses_open_and_may_exceed_1r():
    r = _resolve("BUY", [_h1(0, 93, 94, 90, 92)])
    assert r.outcome is Outcome.LOSS
    assert r.resolution is Resolution.STOP_GAP
    assert r.exit_reference == D("93")  # the open, worse than the 95 stop


def test_buy_exact_equality_boundaries_inclusive():
    assert _resolve("BUY", [_h1(0, 100, 110, 96, 108)]).resolution is Resolution.TARGET_INTRABAR
    assert _resolve("BUY", [_h1(0, 100, 109, 95, 100)]).resolution is Resolution.STOP_INTRABAR
    assert _resolve("BUY", [_h1(0, 110, 112, 109, 111)]).resolution is Resolution.TARGET_GAP_CAPPED
    assert _resolve("BUY", [_h1(0, 95, 96, 90, 94)]).resolution is Resolution.STOP_GAP


def test_buy_both_hit_no_lower_data_sl_first():
    r = _resolve("BUY", [_h1(0, 100, 111, 94, 105)], lower=())
    assert r.outcome is Outcome.LOSS
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST
    assert r.exit_reference == STOP


def test_buy_final_horizon_barrier_wins_over_expiry():
    cands = [_h1(0, 100, 101, 99, 100), _h1(1, 100, 101, 99, 100), _h1(2, 100, 112, 99, 108)]
    r = _resolve("BUY", cands)  # expires at last candle
    assert r.outcome is Outcome.WIN
    assert r.resolution is Resolution.TARGET_INTRABAR


def test_buy_expiry_when_full_horizon_and_no_barrier():
    cands = [_h1(i, 100, 101, 99, 100.5) for i in range(4)]
    r = _resolve("BUY", cands)
    assert r.outcome is Outcome.EXPIRED
    assert r.resolution is Resolution.TIME_EXPIRED
    assert r.exit_reference == D("100.5")  # final horizon candle close
    assert r.occurred_at == cands[-1].close_time


def test_buy_truncated_horizon_is_insufficient_not_expired():
    cands = [_h1(i, 100, 101, 99, 100) for i in range(3)]
    # expiry is far beyond the available data -> horizon not fully covered
    r = resolve_target(
        side="BUY", stop=STOP, target=TARGET, series=cands, entry_index=0,
        expires_at=cands[-1].close_time + timedelta(hours=50), base_timeframe=H1,
    )
    assert r.outcome is Outcome.INSUFFICIENT_DATA
    assert r.resolution is Resolution.INSUFFICIENT_DATA
    assert r.exit_reference is None and r.occurred_at is None


def test_buy_barrier_after_expires_at_does_not_count():
    cands = [_h1(0, 100, 101, 99, 100), _h1(1, 100, 101, 99, 100),
             _h1(2, 100, 101, 99, 100), _h1(3, 100, 130, 99, 120)]
    r = _resolve("BUY", cands, expires_idx=2)  # candle 3 is past expiry
    assert r.outcome is Outcome.EXPIRED


# --------------------------------------------------------------------------- #
# Lower-timeframe ambiguity resolution
# --------------------------------------------------------------------------- #

def _ambiguous_base():
    return _h1(0, 100, 111, 94, 105)  # spans both 110 and 95


def test_complete_lower_data_resolves_target_first():
    base = _ambiguous_base()
    m15 = [
        _m15(0, 100, 111, 99, 108),   # hits target first
        _m15(1, 108, 109, 94, 96),    # would have hit stop, but later
        _m15(2, 96, 100, 95.5, 99),
        _m15(3, 99, 105, 98, 104),
    ]
    r = _resolve("BUY", [base], lower=[(M15, m15)])
    assert r.outcome is Outcome.WIN
    assert r.resolution is Resolution.LOWER_TIMEFRAME_TARGET


def test_complete_lower_data_resolves_stop_first():
    base = _ambiguous_base()
    m15 = [
        _m15(0, 100, 104, 94, 96),    # hits stop first
        _m15(1, 96, 111, 95, 108),    # target later
        _m15(2, 108, 109, 100, 105),
        _m15(3, 105, 106, 100, 103),
    ]
    r = _resolve("BUY", [base], lower=[(M15, m15)])
    assert r.outcome is Outcome.LOSS
    assert r.resolution is Resolution.LOWER_TIMEFRAME_STOP
    assert r.exit_reference == STOP


def test_partial_lower_data_is_never_used():
    base = _ambiguous_base()
    only_three = [_m15(0, 100, 111, 99, 108), _m15(1, 108, 109, 94, 96), _m15(2, 96, 100, 95, 99)]
    r = _resolve("BUY", [base], lower=[(M15, only_three)])
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST  # fell back, did not peek
    assert r.outcome is Outcome.LOSS


def test_misaligned_lower_data_is_never_used():
    base = _ambiguous_base()
    shifted = [_m15(i, 100, 111, 94, 105) for i in range(1, 5)]  # starts 15m late
    r = _resolve("BUY", [base], lower=[(M15, shifted)])
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST


def test_lower_candle_still_ambiguous_falls_to_sl_first():
    base = _ambiguous_base()
    m15 = [
        _m15(0, 100, 111, 94, 100),   # this M15 itself spans both -> SL first
        _m15(1, 100, 101, 99, 100),
        _m15(2, 100, 101, 99, 100),
        _m15(3, 100, 101, 99, 100),
    ]
    r = _resolve("BUY", [base], lower=[(M15, m15)])
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST
    assert r.outcome is Outcome.LOSS


def test_h4_prefers_m15_over_h1_when_both_complete():
    # base H4 ambiguous candle; both M15 (16 bars) and H1 (4 bars) fully cover it.
    base = candle(open_time=START, timeframe="H4", o=100, h=111, low=94, c=105)
    m15 = [
        candle(
            open_time=START + timedelta(minutes=15) * i,
            timeframe="M15",
            o=100,
            h=(111 if i == 0 else 101),
            low=99,
            c=(108 if i == 0 else 100),
        )
        for i in range(16)
    ]
    h1 = [
        candle(
            open_time=START + timedelta(hours=i),
            timeframe="H1",
            o=(100 if i == 0 else 96),
            h=(104 if i == 0 else 100),
            low=(94 if i == 0 else 95),
            c=(96 if i == 0 else 99),
        )
        for i in range(4)
    ]
    r = resolve_target(
        side="BUY", stop=STOP, target=TARGET, series=[base], entry_index=0,
        expires_at=base.close_time, base_timeframe="H4",
        lower_candidates=[("M15", m15), ("H1", h1)],
    )
    # M15 (preferred) shows target first -> WIN, not the H1 stop-first LOSS
    assert r.outcome is Outcome.WIN
    assert r.resolution is Resolution.LOWER_TIMEFRAME_TARGET


# --------------------------------------------------------------------------- #
# SELL mirror + symmetry
# --------------------------------------------------------------------------- #

SELL_STOP = D("110")
SELL_TARGET = D("95")


def _resolve_sell(cands, lower=()):
    return resolve_target(
        side="SELL", stop=SELL_STOP, target=SELL_TARGET, series=cands, entry_index=0,
        expires_at=cands[-1].close_time, base_timeframe=H1, lower_candidates=lower,
    )


def test_sell_target_intrabar():
    r = _resolve_sell([_h1(0, 100, 101, 94, 97)])
    assert (r.outcome, r.resolution, r.exit_reference) == (
        Outcome.WIN, Resolution.TARGET_INTRABAR, SELL_TARGET,
    )


def test_sell_stop_intrabar():
    r = _resolve_sell([_h1(0, 100, 111, 99, 105)])
    assert (r.outcome, r.resolution, r.exit_reference) == (
        Outcome.LOSS, Resolution.STOP_INTRABAR, SELL_STOP,
    )


def test_sell_target_gap_capped():
    r = _resolve_sell([_h1(0, 93, 94, 90, 92)])
    assert r.outcome is Outcome.WIN
    assert r.resolution is Resolution.TARGET_GAP_CAPPED
    assert r.exit_reference == SELL_TARGET


def test_sell_stop_gap_uses_open():
    r = _resolve_sell([_h1(0, 112, 115, 111, 113)])
    assert r.outcome is Outcome.LOSS
    assert r.resolution is Resolution.STOP_GAP
    assert r.exit_reference == D("112")


def test_sell_both_hit_no_lower_data_sl_first():
    r = _resolve_sell([_h1(0, 100, 111, 94, 100)])
    assert r.outcome is Outcome.LOSS
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST
    assert r.exit_reference == SELL_STOP


def test_buy_sell_symmetry_for_mirrored_candles():
    # BUY with stop 95 / target 110 and a mirrored SELL with stop 105 / target 90
    # about the 100 axis should reach the mirror outcome.
    buy = resolve_target(
        side="BUY", stop=D("95"), target=D("110"), series=[_h1(0, 100, 111, 99, 105)],
        entry_index=0, expires_at=_h1(0, 100, 111, 99, 105).close_time, base_timeframe=H1,
    )
    sell = resolve_target(
        side="SELL", stop=D("105"), target=D("90"), series=[_h1(0, 100, 101, 89, 95)],
        entry_index=0, expires_at=_h1(0, 100, 101, 89, 95).close_time, base_timeframe=H1,
    )
    assert buy.outcome is Outcome.WIN and sell.outcome is Outcome.WIN
    assert buy.resolution is sell.resolution is Resolution.TARGET_INTRABAR


def test_lower_timeframe_preference_is_read_only_and_unchanged():
    from types import MappingProxyType

    assert isinstance(LOWER_TIMEFRAME_PREFERENCE, MappingProxyType)
    assert LOWER_TIMEFRAME_PREFERENCE["H4"] == ("M15", "H1")
    assert LOWER_TIMEFRAME_PREFERENCE["H1"] == ("M15",)
    assert LOWER_TIMEFRAME_PREFERENCE["M15"] == ()

    with pytest.raises(TypeError):
        LOWER_TIMEFRAME_PREFERENCE["H4"] = ("H1",)
    with pytest.raises(TypeError):
        del LOWER_TIMEFRAME_PREFERENCE["H1"]
    with pytest.raises((AttributeError, TypeError)):
        LOWER_TIMEFRAME_PREFERENCE["H4"].append("H1")  # tuple has no append

    assert LOWER_TIMEFRAME_PREFERENCE["H4"] == ("M15", "H1")


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_no_candles_in_horizon_is_insufficient(side):
    # entry_index past the end
    cands = [_h1(0, 100, 101, 99, 100)]
    r = resolve_target(
        side=side, stop=STOP, target=TARGET, series=cands, entry_index=5,
        expires_at=cands[-1].close_time, base_timeframe=H1,
    )
    assert r.outcome is Outcome.INSUFFICIENT_DATA
