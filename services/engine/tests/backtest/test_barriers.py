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
# Lower-timeframe ambiguity resolution — temporal completeness AND exact
# Decimal OHLC consistency (lower[0].open == base.open, lower[-1].close ==
# base.close, max(high) == base.high, min(low) == base.low).
# --------------------------------------------------------------------------- #

def _ambiguous_base():
    return _h1(0, 100, 111, 94, 105)  # spans both 110 and 95


#: 4 M15 candles that exactly reconstruct _ambiguous_base()'s OHLC
#: (open 100, close 105, max high 111, min low 94) and show the TARGET first.
_M15_TARGET_FIRST = [
    (100, 111, 99, 108), (108, 109, 94, 96), (96, 100, 95, 99), (99, 105, 96, 105),
]
#: ...and the STOP first.
_M15_STOP_FIRST = [
    (100, 104, 94, 96), (96, 111, 95, 108), (108, 109, 100, 105), (105, 106, 100, 105),
]


def _m15_series(rows):
    return [_m15(i, *r) for i, r in enumerate(rows)]


def test_consistent_complete_lower_data_resolves_target_first():
    r = _resolve("BUY", [_ambiguous_base()], lower=[(M15, _m15_series(_M15_TARGET_FIRST))])
    assert r.outcome is Outcome.WIN
    assert r.resolution is Resolution.LOWER_TIMEFRAME_TARGET


def test_consistent_complete_lower_data_resolves_stop_first():
    r = _resolve("BUY", [_ambiguous_base()], lower=[(M15, _m15_series(_M15_STOP_FIRST))])
    assert r.outcome is Outcome.LOSS
    assert r.resolution is Resolution.LOWER_TIMEFRAME_STOP
    assert r.exit_reference == STOP


@pytest.mark.parametrize(
    "rows, why",
    [
        pytest.param(
            [(100, 110, 99, 108), (108, 109, 94, 96), (96, 100, 95, 99), (99, 105, 96, 105)],
            "max(high) 110 != base.high 111",
            id="max-high-mismatch",
        ),
        pytest.param(
            [(100, 111, 95, 108), (108, 109, 96, 96), (96, 100, 95, 99), (99, 105, 96, 105)],
            "min(low) 95 != base.low 94",
            id="min-low-mismatch",
        ),
        pytest.param(
            [(99, 111, 99, 108), (108, 109, 94, 96), (96, 100, 95, 99), (99, 105, 96, 105)],
            "lower[0].open 99 != base.open 100",
            id="first-open-mismatch",
        ),
        pytest.param(
            [(100, 111, 99, 108), (108, 109, 94, 96), (96, 100, 95, 99), (99, 105, 96, 104)],
            "lower[-1].close 104 != base.close 105",
            id="final-close-mismatch",
        ),
    ],
)
def test_ohlc_inconsistent_complete_lower_data_is_ignored(rows, why):
    r = _resolve("BUY", [_ambiguous_base()], lower=[(M15, _m15_series(rows))])
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST, why
    assert r.outcome is Outcome.LOSS


def test_partial_lower_data_is_never_used():
    only_three = _m15_series(_M15_TARGET_FIRST[:3])
    r = _resolve("BUY", [_ambiguous_base()], lower=[(M15, only_three)])
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST
    assert r.outcome is Outcome.LOSS


def test_misaligned_lower_data_is_never_used():
    shifted = [_m15(i, 100, 111, 94, 105) for i in range(1, 5)]  # starts 15m late
    r = _resolve("BUY", [_ambiguous_base()], lower=[(M15, shifted)])
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST


def test_lower_candle_still_ambiguous_falls_to_sl_first():
    # consistent aggregate OHLC, but the first M15 itself spans both barriers
    m15 = _m15_series(
        [(100, 111, 94, 100), (100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 99, 105)]
    )
    r = _resolve("BUY", [_ambiguous_base()], lower=[(M15, m15)])
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST
    assert r.outcome is Outcome.LOSS


def _h4_ambiguous():
    return candle(open_time=START, timeframe="H4", o=100, h=111, low=94, c=105)


def _h1_consistent_stop_first():
    rows = [(100, 104, 94, 96), (96, 111, 95, 108), (108, 109, 100, 105), (105, 106, 100, 105)]
    return [
        candle(open_time=START + timedelta(hours=i), timeframe="H1", o=o, h=h, low=low, c=c)
        for i, (o, h, low, c) in enumerate(rows)
    ]


def _m15_16_consistent_target_first():
    rows = [(100, 111, 99, 108), (100, 101, 94, 100)] + [(100, 101, 99, 100)] * 13 + [
        (100, 101, 99, 105)
    ]
    return [
        candle(open_time=START + timedelta(minutes=15) * i, timeframe="M15", o=o, h=h, low=low, c=c)
        for i, (o, h, low, c) in enumerate(rows)
    ]


def test_h4_prefers_consistent_m15_over_consistent_h1():
    r = resolve_target(
        side="BUY", stop=STOP, target=TARGET, series=[_h4_ambiguous()], entry_index=0,
        expires_at=_h4_ambiguous().close_time, base_timeframe="H4",
        lower_candidates=[
            ("M15", _m15_16_consistent_target_first()),
            ("H1", _h1_consistent_stop_first()),
        ],
    )
    assert r.outcome is Outcome.WIN
    assert r.resolution is Resolution.LOWER_TIMEFRAME_TARGET


def test_h4_inconsistent_m15_falls_through_to_consistent_h1():
    # M15 aggregate high is wrong (110 not 111) -> skip M15, use H1 (stop first)
    bad_m15 = [
        candle(open_time=START + timedelta(minutes=15) * i, timeframe="M15",
               o=100, h=(110 if i == 0 else 101), low=(94 if i == 1 else 99),
               c=(108 if i == 0 else (105 if i == 15 else 100)))
        for i in range(16)
    ]
    r = resolve_target(
        side="BUY", stop=STOP, target=TARGET, series=[_h4_ambiguous()], entry_index=0,
        expires_at=_h4_ambiguous().close_time, base_timeframe="H4",
        lower_candidates=[("M15", bad_m15), ("H1", _h1_consistent_stop_first())],
    )
    assert r.outcome is Outcome.LOSS
    assert r.resolution is Resolution.LOWER_TIMEFRAME_STOP


def test_h4_inconsistent_m15_and_no_valid_h1_is_sl_first():
    bad_m15 = [
        candle(open_time=START + timedelta(minutes=15) * i, timeframe="M15",
               o=100, h=(110 if i == 0 else 101), low=(94 if i == 1 else 99),
               c=(108 if i == 0 else (105 if i == 15 else 100)))
        for i in range(16)
    ]
    # H1 aggregate low is wrong (95 not 94)
    bad_h1 = [
        candle(open_time=START + timedelta(hours=i), timeframe="H1",
               o=(100 if i == 0 else 96), h=(104 if i == 0 else (111 if i == 1 else 100)),
               low=95, c=(96 if i == 0 else (105 if i == 3 else 99)))
        for i in range(4)
    ]
    r = resolve_target(
        side="BUY", stop=STOP, target=TARGET, series=[_h4_ambiguous()], entry_index=0,
        expires_at=_h4_ambiguous().close_time, base_timeframe="H4",
        lower_candidates=[("M15", bad_m15), ("H1", bad_h1)],
    )
    assert r.resolution is Resolution.AMBIGUOUS_SL_FIRST
    assert r.outcome is Outcome.LOSS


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


# --------------------------------------------------------------------------- #
# occurred_at convention: gap -> candle.open_time, intrabar -> candle.close_time
# --------------------------------------------------------------------------- #

_OPEN_T = START
_CLOSE_T = START + IV - timedelta(milliseconds=1)


def test_buy_gap_outcomes_are_timestamped_at_open():
    assert _resolve("BUY", [_h1(0, 93, 94, 90, 92)]).occurred_at == _OPEN_T      # STOP_GAP
    assert _resolve("BUY", [_h1(0, 112, 115, 111, 113)]).occurred_at == _OPEN_T  # TARGET_GAP


def test_sell_gap_outcomes_are_timestamped_at_open():
    assert _resolve_sell([_h1(0, 112, 115, 111, 113)]).occurred_at == _OPEN_T    # STOP_GAP
    assert _resolve_sell([_h1(0, 93, 94, 90, 92)]).occurred_at == _OPEN_T        # TARGET_GAP


def test_intrabar_outcomes_keep_close_time_timestamp():
    intrabar_target = _resolve("BUY", [_h1(0, 100, 111, 99, 105)])
    intrabar_stop = _resolve("BUY", [_h1(0, 100, 104, 94, 96)])
    sl_first = _resolve("BUY", [_h1(0, 100, 111, 94, 105)], lower=())
    assert intrabar_target.occurred_at == _CLOSE_T
    assert intrabar_stop.occurred_at == _CLOSE_T
    assert sl_first.occurred_at == _CLOSE_T


def test_lower_timeframe_gap_uses_that_lower_candle_open_time():
    base = _h1(0, 100, 111, 90, 105)  # ambiguous (open 100 between 95 and 110)
    m15 = _m15_series(
        [(100, 105, 96, 96), (94, 96, 90, 95), (95, 111, 95, 108), (108, 109, 100, 105)]
    )
    r = _resolve("BUY", [base], lower=[(M15, m15)])
    assert r.resolution is Resolution.LOWER_TIMEFRAME_STOP
    assert r.exit_reference == D("94")  # the lower candle's gapped open
    assert r.occurred_at == START + timedelta(minutes=15)  # m15[1].open_time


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
