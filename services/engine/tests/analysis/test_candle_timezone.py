"""Finding 1 (external-review hardening): A3A mechanically requires exact,
timezone-aware UTC (`utcoffset() == timedelta(0)`) for every trusted
candle's `open_time`/`close_time`/`fetched_at` — the same semantic rule
A1's and A2's own accepted context builders already enforce — so a
snapshot can never build successfully from timestamps that would only
later fail `AnalysisBuildResult.build_analysis_context()`/
`build_chart_review_context()`.
"""

from __future__ import annotations

from datetime import timedelta, timezone

import pytest

from app.analysis import InvalidMarketDataError, build_analysis_snapshot

from .conftest import make_candles, wavy_closes

_OFFSET_PLUS_7 = timezone(timedelta(hours=7))
_OFFSET_PLUS_8 = timezone(timedelta(hours=8))


def _with_naive(candles, *, field: str, index: int = -1):
    target = candles[index]
    naive_value = target.__getattribute__(field).replace(tzinfo=None)
    updated = target.model_copy(update={field: naive_value})
    result = list(candles)
    result[index] = updated
    return result


def _with_offset(candles, *, field: str, offset: timezone, index: int = -1):
    target = candles[index]
    original = target.__getattribute__(field)
    offset_value = original.replace(tzinfo=offset)
    updated = target.model_copy(update={field: offset_value})
    result = list(candles)
    result[index] = updated
    return result


@pytest.mark.parametrize("field", ["open_time", "close_time", "fetched_at"])
def test_naive_timestamp_rejected(field):
    candles = make_candles(wavy_closes(140))
    bad = _with_naive(candles, field=field)
    with pytest.raises(InvalidMarketDataError) as excinfo:
        build_analysis_snapshot(bad)
    assert excinfo.value.code == "INVALID_MARKET_DATA"


@pytest.mark.parametrize("field", ["open_time", "close_time", "fetched_at"])
@pytest.mark.parametrize("offset", [_OFFSET_PLUS_7, _OFFSET_PLUS_8])
def test_non_zero_offset_timestamp_rejected(field, offset):
    candles = make_candles(wavy_closes(140))
    bad = _with_offset(candles, field=field, offset=offset)
    with pytest.raises(InvalidMarketDataError) as excinfo:
        build_analysis_snapshot(bad)
    assert excinfo.value.code == "INVALID_MARKET_DATA"


def test_naive_timestamp_on_non_latest_candle_also_rejected():
    """Every candle in the trusted sequence is checked, not only the
    latest one."""
    candles = make_candles(wavy_closes(140))
    bad = _with_naive(candles, field="open_time", index=0)
    with pytest.raises(InvalidMarketDataError):
        build_analysis_snapshot(bad)


def test_exact_utc_accepted():
    candles = make_candles(wavy_closes(140))
    # Every timestamp `make_candles` produces is already tzinfo=UTC; this
    # is the control case proving the guard does not over-reject valid
    # input.
    result = build_analysis_snapshot(candles)
    assert result.candle.open_time.utcoffset() == timedelta(0)
    assert result.candle.close_time.utcoffset() == timedelta(0)
    assert result.candle.fetched_at.utcoffset() == timedelta(0)
    assert result.market_data_as_of.utcoffset() == timedelta(0)


def test_success_mechanically_guarantees_a1_and_a2_contexts_do_not_fail_on_timezone():
    """A successful `build_analysis_snapshot()` must mechanically
    guarantee that `build_analysis_context()`/`build_chart_review_context()`
    cannot later fail merely because of timestamp timezone validity —
    that is exactly the integration gap Finding 1 closed."""
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    # Neither call should raise a timezone-related error.
    result.build_analysis_context()
    result.build_chart_review_context()
