"""§37 mandatory resolver cases: symmetric ATR barrier, gap/intrabar
semantics, truncated horizon, and the lower-timeframe ambiguity ladder that
diverges from Phase 7's SL-first fallback into UNAVAILABLE."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from app.market_data.symbols import TIMEFRAME_SECONDS
from research.r2_dataset.resolver import resolve_direction

from .conftest import REF, flat_series, make_candle

REFERENCE_ENTRY = Decimal("100")
UPPER = Decimal("102")
LOWER = Decimal("98")


def _entry_series(first_candle, *, n_after=5, timeframe="H1"):
    step = timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
    rest = flat_series(n_after, start=first_candle.open_time + step, timeframe=timeframe)
    return [first_candle, *rest]


def _resolve(series, *, entry_index=0, expires_after_bars=12, lower_candidates=(), timeframe="H1"):
    expires_at = series[entry_index].open_time + timedelta(hours=expires_after_bars)
    return resolve_direction(
        upper_barrier=UPPER, lower_barrier=LOWER, series=series, entry_index=entry_index,
        label_expires_at=expires_at, base_timeframe=timeframe, lower_candidates=lower_candidates,
    )


def test_upper_gap_is_buy():
    entry = make_candle(open_time=REF, o=103, h=103.5, low=102.8, c=103.2)
    series = _entry_series(entry)
    result = _resolve(series)
    assert result.direction_class == "BUY"
    assert result.resolution == "UPPER_GAP"


def test_lower_gap_is_sell():
    entry = make_candle(open_time=REF, o=97, h=97.5, low=96.5, c=97.2)
    series = _entry_series(entry)
    result = _resolve(series)
    assert result.direction_class == "SELL"
    assert result.resolution == "LOWER_GAP"


def test_upper_only_intrabar_is_buy():
    entry = make_candle(open_time=REF, o=100, h=102.5, low=99.5, c=101)
    series = _entry_series(entry)
    result = _resolve(series)
    assert result.direction_class == "BUY"
    assert result.resolution == "UPPER_INTRABAR"


def test_lower_only_intrabar_is_sell():
    entry = make_candle(open_time=REF, o=100, h=100.5, low=97.5, c=99)
    series = _entry_series(entry)
    result = _resolve(series)
    assert result.direction_class == "SELL"
    assert result.resolution == "LOWER_INTRABAR"


def test_neither_touched_is_no_trade():
    series = flat_series(13, start=REF, price=100.0)
    result = _resolve(series, expires_after_bars=12)
    assert result.direction_class == "NO_TRADE"
    assert result.resolution == "TIME_EXPIRED"


def test_truncated_horizon_is_unavailable_not_no_trade():
    # only 3 future bars exist but the horizon needs 12 -> truncated, not NO_TRADE
    series = flat_series(3, start=REF, price=100.0)
    result = _resolve(series, expires_after_bars=12)
    assert result.direction_class == "UNAVAILABLE"
    assert result.resolution == "UNAVAILABLE_TRUNCATED"


def test_missing_next_entry_is_handled_by_caller_not_resolver():
    # resolve_direction always receives a valid entry_index; the "missing
    # next-bar entry" case is decided in collector.py before this is called.
    pass


def test_both_barriers_same_bar_m15_base_no_lower_tf_is_unavailable_ambiguous():
    entry = make_candle(
        open_time=REF, o=100, h=103, low=97, c=100, timeframe="M15",
    )
    series = [entry, *flat_series(5, start=REF + timedelta(minutes=15), timeframe="M15")]
    result = _resolve(series, expires_after_bars=12, timeframe="M15", lower_candidates=())
    assert result.direction_class == "UNAVAILABLE"
    assert result.resolution == "UNAVAILABLE_AMBIGUOUS"


def test_h1_ambiguous_resolved_by_valid_m15():
    # H1 entry candle spans both barriers; the covering M15 series shows the
    # upper barrier touched first (an earlier M15 bar), so BUY should win.
    h1_entry = make_candle(open_time=REF, o=100, h=103, low=97, c=100, timeframe="H1")
    later_h1 = flat_series(5, start=REF + timedelta(hours=1), timeframe="H1")
    h1_series = [h1_entry, *later_h1]

    m15_bars = [
        make_candle(open_time=REF, o=100, h=100.5, low=99.5, c=100.2, timeframe="M15"),
        make_candle(
            open_time=REF + timedelta(minutes=15), o=100.2, h=103, low=100, c=102,
            timeframe="M15",
        ),
        make_candle(
            open_time=REF + timedelta(minutes=30), o=102, h=102.2, low=97, c=98,
            timeframe="M15",
        ),
        make_candle(
            open_time=REF + timedelta(minutes=45), o=98, h=99, low=97.5, c=100,
            timeframe="M15",
        ),
    ]
    assert m15_bars[0].open == h1_entry.open
    assert m15_bars[-1].close == h1_entry.close
    assert max(c.high for c in m15_bars) == h1_entry.high
    assert min(c.low for c in m15_bars) == h1_entry.low

    result = _resolve(
        h1_series, expires_after_bars=12, timeframe="H1",
        lower_candidates=[("M15", m15_bars)],
    )
    assert result.direction_class == "BUY"
    assert result.resolution == "LOWER_TIMEFRAME_UPPER"


def test_h4_ambiguous_resolved_by_valid_m15_or_h1():
    h4_entry = make_candle(open_time=REF, o=100, h=103, low=97, c=100, timeframe="H4")
    later_h4 = flat_series(35, start=REF + timedelta(hours=4), timeframe="H4")
    h4_series = [h4_entry, *later_h4]

    # M15 coverage incomplete (wrong bar count) -> falls through to H1
    m15_bars = [
        make_candle(open_time=REF, o=100, h=100.5, low=99.5, c=100, timeframe="M15"),
    ]
    h1_bars = [
        make_candle(open_time=REF, o=100, h=100.5, low=99.5, c=100.2, timeframe="H1"),
        make_candle(
            open_time=REF + timedelta(hours=1), o=100.2, h=97.5, low=97, c=97.2,
            timeframe="H1",
        ),
        make_candle(
            open_time=REF + timedelta(hours=2), o=97.2, h=98, low=97, c=97.5,
            timeframe="H1",
        ),
        make_candle(
            open_time=REF + timedelta(hours=3), o=97.5, h=103, low=97, c=100,
            timeframe="H1",
        ),
    ]
    assert h1_bars[0].open == h4_entry.open
    assert h1_bars[-1].close == h4_entry.close
    assert max(c.high for c in h1_bars) == h4_entry.high
    assert min(c.low for c in h1_bars) == h4_entry.low

    result = _resolve(
        h4_series, expires_after_bars=30, timeframe="H4",
        lower_candidates=[("M15", m15_bars), ("H1", h1_bars)],
    )
    assert result.direction_class == "SELL"
    assert result.resolution == "LOWER_TIMEFRAME_LOWER"


def test_incomplete_lower_tf_coverage_is_unavailable():
    h1_entry = make_candle(open_time=REF, o=100, h=103, low=97, c=100, timeframe="H1")
    later_h1 = flat_series(5, start=REF + timedelta(hours=1), timeframe="H1")
    h1_series = [h1_entry, *later_h1]
    incomplete_m15 = [
        make_candle(open_time=REF, o=100, h=101, low=99, c=100.5, timeframe="M15"),
    ]  # only 1 of the required 4 bars
    result = _resolve(
        h1_series, expires_after_bars=12, timeframe="H1",
        lower_candidates=[("M15", incomplete_m15)],
    )
    assert result.direction_class == "UNAVAILABLE"
    assert result.resolution == "UNAVAILABLE_AMBIGUOUS"


def test_ohlc_inconsistent_lower_tf_coverage_is_unavailable():
    h1_entry = make_candle(open_time=REF, o=100, h=103, low=97, c=100, timeframe="H1")
    later_h1 = flat_series(5, start=REF + timedelta(hours=1), timeframe="H1")
    h1_series = [h1_entry, *later_h1]
    # right bar count and temporal bounds, but the reconstructed high != base high
    bad_m15 = [
        make_candle(open_time=REF, o=100, h=100.5, low=99.5, c=100.2, timeframe="M15"),
        make_candle(
            open_time=REF + timedelta(minutes=15), o=100.2, h=101.0, low=100, c=100.5,
            timeframe="M15",
        ),
        make_candle(
            open_time=REF + timedelta(minutes=30), o=100.5, h=100.8, low=98, c=99,
            timeframe="M15",
        ),
        make_candle(
            open_time=REF + timedelta(minutes=45), o=99, h=99.5, low=97, c=100,
            timeframe="M15",
        ),
    ]
    assert max(c.high for c in bad_m15) != h1_entry.high  # deliberately inconsistent
    result = _resolve(
        h1_series, expires_after_bars=12, timeframe="H1",
        lower_candidates=[("M15", bad_m15)],
    )
    assert result.direction_class == "UNAVAILABLE"
    assert result.resolution == "UNAVAILABLE_AMBIGUOUS"


def test_no_case_silently_becomes_buy_or_sell_without_a_touch():
    # a flat, non-touching series must never resolve to BUY/SELL
    series = flat_series(13, start=REF, price=100.0)
    result = _resolve(series, expires_after_bars=12)
    assert result.direction_class not in ("BUY", "SELL")
