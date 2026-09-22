"""``historical-outcome-policy-v0.2`` behaviour.

All synthetic and offline: no provider, no network, no wall clock.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.historical_evaluation import (
    HistoricalResolution,
    TargetState,
    resolve_target_historical,
)
from app.historical_evaluation.errors import (
    InconsistentLowerTimeframeInputError,
    InvalidBarrierGeometryError,
    InvalidBarrierSideError,
    NonUtcTimestampError,
    UnsupportedHistoricalTimeframeError,
)
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .helpers import EPSILON, ORIGIN, candle, flat, series

STOP = Decimal("90")
TARGET = Decimal("110")
SCALPING_SECONDS = 10_800


def _resolve(**kwargs):
    kwargs.setdefault("side", "BUY")
    kwargs.setdefault("stop", STOP)
    kwargs.setdefault("target", TARGET)
    kwargs.setdefault("entry_index", 1)
    kwargs.setdefault("base_timeframe", "H1")
    return resolve_target_historical(**kwargs)


def _expiry(base_tf: str, bars: int) -> datetime:
    """Expiry `bars` base candles after the entry candle opens, expressed
    the accepted way: analysis candle close + horizon."""
    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[base_tf])
    return ORIGIN + (1 + bars) * interval - EPSILON


# --------------------------------------------------------------------------- #
# Open-first semantics
# --------------------------------------------------------------------------- #


def test_buy_target_intrabar():
    base = series("H1", [("100", "100", "100", "100"), ("100", "115", "99", "112")])
    result = _resolve(series=base, expires_at=_expiry("H1", 1))
    assert result.state is TargetState.TP_HIT
    assert result.resolution is HistoricalResolution.TARGET_INTRABAR
    assert result.exit_reference == TARGET
    assert result.occurred_at == base[1].close_time


def test_sell_target_intrabar():
    base = series("H1", [("100", "100", "100", "100"), ("100", "101", "85", "88")])
    result = _resolve(
        side="SELL",
        stop=Decimal("110"),
        target=Decimal("90"),
        series=base,
        expires_at=_expiry("H1", 1),
    )
    assert result.state is TargetState.TP_HIT
    assert result.resolution is HistoricalResolution.TARGET_INTRABAR


def test_stop_intrabar():
    base = series("H1", [("100", "100", "100", "100"), ("100", "105", "88", "92")])
    result = _resolve(series=base, expires_at=_expiry("H1", 1))
    assert result.state is TargetState.SL_HIT
    assert result.resolution is HistoricalResolution.STOP_INTRABAR
    assert result.exit_reference == STOP


def test_target_gap_is_capped_at_target_and_timestamped_at_open():
    base = series("H1", [("100", "100", "100", "100"), ("120", "125", "119", "124")])
    result = _resolve(series=base, expires_at=_expiry("H1", 1))
    assert result.state is TargetState.TP_HIT
    assert result.resolution is HistoricalResolution.TARGET_GAP_CAPPED
    assert result.exit_reference == TARGET  # capped, not the 120 open
    assert result.occurred_at == base[1].open_time


def test_stop_gap_reports_the_observed_open():
    base = series("H1", [("100", "100", "100", "100"), ("80", "82", "79", "81")])
    result = _resolve(series=base, expires_at=_expiry("H1", 1))
    assert result.state is TargetState.SL_HIT
    assert result.resolution is HistoricalResolution.STOP_GAP
    assert result.exit_reference == Decimal("80")  # observed open, not the stop
    assert result.occurred_at == base[1].open_time


def test_expiration_when_fully_covered_and_no_barrier_touched():
    base = flat("H1", 4, "100")
    result = _resolve(series=base, expires_at=_expiry("H1", 2))
    assert result.state is TargetState.EXPIRED
    assert result.resolution is HistoricalResolution.TIME_EXPIRED


def test_truncated_horizon_is_insufficient_data_never_expired():
    base = flat("H1", 3, "100")  # expiry needs 5 bars of coverage
    result = _resolve(series=base, expires_at=_expiry("H1", 5))
    assert result.state is TargetState.INSUFFICIENT_DATA
    assert result.resolution is HistoricalResolution.INSUFFICIENT_DATA


def test_missing_entry_candle_is_insufficient_data():
    base = flat("H1", 1, "100")
    result = _resolve(series=base, entry_index=1, expires_at=_expiry("H1", 1))
    assert result.state is TargetState.INSUFFICIENT_DATA


# --------------------------------------------------------------------------- #
# First-class AMBIGUOUS (accepted divergence 1)
# --------------------------------------------------------------------------- #


def _ambiguous_base() -> list:
    # One H1 candle spans BOTH barriers.
    return series("H1", [("100", "100", "100", "100"), ("100", "115", "85", "100")])


def test_irreducible_ambiguity_is_ambiguous_never_sl_hit():
    result = _resolve(series=_ambiguous_base(), expires_at=_expiry("H1", 1))
    assert result.state is TargetState.AMBIGUOUS
    assert result.state is not TargetState.SL_HIT
    assert result.resolution is HistoricalResolution.AMBIGUOUS_UNRESOLVED
    assert result.evidence_timeframe is None


def test_m1_base_ambiguity_is_irreducible():
    base = series("M1", [("100", "100", "100", "100"), ("100", "115", "85", "100")])
    result = _resolve(series=base, base_timeframe="M1", expires_at=_expiry("M1", 1))
    assert result.state is TargetState.AMBIGUOUS


# --------------------------------------------------------------------------- #
# Mode A -- full-base-candle ambiguity escalation
# --------------------------------------------------------------------------- #


def _m1_cover(pattern: list[tuple[str, str, str, str]]) -> list:
    """60 M1 candles covering the ambiguous H1 candle at ORIGIN + 1h."""
    start = ORIGIN + timedelta(hours=1)
    filler = [("100", "100", "100", "100")] * (60 - len(pattern))
    return series("M1", pattern + filler, start=start)


def test_mode_a_lower_timeframe_resolves_target_first():
    # Target touched in minute 1, stop in minute 2 -> TP first.
    lower = _m1_cover([("100", "115", "100", "100"), ("100", "100", "85", "100")])
    result = _resolve(
        series=_ambiguous_base(), expires_at=_expiry("H1", 1), lower_series={"M1": lower}
    )
    assert result.state is TargetState.TP_HIT
    assert result.resolution is HistoricalResolution.LOWER_TIMEFRAME_TARGET
    assert result.evidence_timeframe == "M1"


def test_mode_a_lower_timeframe_resolves_stop_first():
    lower = _m1_cover([("100", "100", "85", "100"), ("100", "115", "100", "100")])
    result = _resolve(
        series=_ambiguous_base(), expires_at=_expiry("H1", 1), lower_series={"M1": lower}
    )
    assert result.state is TargetState.SL_HIT
    assert result.resolution is HistoricalResolution.LOWER_TIMEFRAME_STOP
    assert result.evidence_timeframe == "M1"


def test_mode_a_requires_exact_ohlc_reconstruction():
    # Temporally complete but the highs do not reconstruct base.high (115).
    lower = _m1_cover([("100", "100", "85", "100")])
    result = _resolve(
        series=_ambiguous_base(), expires_at=_expiry("H1", 1), lower_series={"M1": lower}
    )
    assert result.state is TargetState.AMBIGUOUS
    assert result.evidence_timeframe is None


def test_mode_a_incomplete_candidate_falls_through_to_next():
    # M1 covers only half the base candle -> unusable; M5 fully reconstructs.
    partial_m1 = series(
        "M1", [("100", "100", "100", "100")] * 30, start=ORIGIN + timedelta(hours=1)
    )
    m5 = series(
        "M5",
        [("100", "100", "85", "100"), ("100", "115", "100", "100")]
        + [("100", "100", "100", "100")] * 10,
        start=ORIGIN + timedelta(hours=1),
    )
    result = _resolve(
        series=_ambiguous_base(),
        expires_at=_expiry("H1", 1),
        lower_series={"M1": partial_m1, "M5": m5},
    )
    assert result.state is TargetState.SL_HIT
    assert result.evidence_timeframe == "M5"


def test_mode_a_ambiguous_at_finest_evidence_stays_ambiguous():
    # The covering M1 candle itself spans both barriers.
    lower = _m1_cover([("100", "115", "85", "100")])
    result = _resolve(
        series=_ambiguous_base(), expires_at=_expiry("H1", 1), lower_series={"M1": lower}
    )
    assert result.state is TargetState.AMBIGUOUS
    assert result.resolution is HistoricalResolution.AMBIGUOUS_UNRESOLVED


# --------------------------------------------------------------------------- #
# Mode B -- partial-horizon observation
# --------------------------------------------------------------------------- #


def _scalping_h4_expiry() -> datetime:
    """SCALPING (3h) on H4: expiry precedes the first H4 candle close."""
    analysis_close = ORIGIN + timedelta(hours=4) - EPSILON
    return analysis_close + timedelta(seconds=SCALPING_SECONDS)


def _m1_partial(pattern: list[tuple[str, str, str, str]], count: int = 180) -> list:
    start = ORIGIN + timedelta(hours=4)
    filler = [("100", "100", "100", "100")] * (count - len(pattern))
    return series("M1", pattern + filler, start=start)


def test_scalping_on_h4_resolves_from_partial_horizon_evidence():
    base = flat("H4", 3, "100")
    result = _resolve(
        series=base,
        base_timeframe="H4",
        expires_at=_scalping_h4_expiry(),
        lower_series={"M1": _m1_partial([("100", "115", "100", "112")])},
    )
    assert result.state is TargetState.TP_HIT
    assert result.resolution is HistoricalResolution.PARTIAL_HORIZON_TARGET
    assert result.evidence_timeframe == "M1"


def test_scalping_on_d1_resolves_from_partial_horizon_evidence():
    base = flat("D1", 3, "100")
    analysis_close = ORIGIN + timedelta(days=1) - EPSILON
    expires_at = analysis_close + timedelta(seconds=SCALPING_SECONDS)
    lower = series(
        "M1",
        [("100", "100", "85", "88")] + [("100", "100", "100", "100")] * 179,
        start=ORIGIN + timedelta(days=1),
    )
    result = _resolve(
        series=base, base_timeframe="D1", expires_at=expires_at, lower_series={"M1": lower}
    )
    assert result.state is TargetState.SL_HIT
    assert result.resolution is HistoricalResolution.PARTIAL_HORIZON_STOP


def test_partial_horizon_without_evidence_is_insufficient_data():
    base = flat("H4", 3, "100")
    result = _resolve(series=base, base_timeframe="H4", expires_at=_scalping_h4_expiry())
    assert result.state is TargetState.INSUFFICIENT_DATA


def test_partial_horizon_incomplete_coverage_is_insufficient_data():
    base = flat("H4", 3, "100")
    result = _resolve(
        series=base,
        base_timeframe="H4",
        expires_at=_scalping_h4_expiry(),
        lower_series={"M1": _m1_partial([], count=179)},  # one minute short
    )
    assert result.state is TargetState.INSUFFICIENT_DATA


def test_partial_horizon_untouched_but_fully_covered_expires():
    base = flat("H4", 3, "100")
    result = _resolve(
        series=base,
        base_timeframe="H4",
        expires_at=_scalping_h4_expiry(),
        lower_series={"M1": _m1_partial([])},
    )
    assert result.state is TargetState.EXPIRED
    assert result.evidence_timeframe == "M1"


def test_mode_b_does_not_require_unfinished_base_ohlc_reconstruction():
    """The partial-horizon evidence deliberately does NOT reconstruct the
    (unfinished) base candle -- its high/low differ from the base candle's,
    and resolution must still succeed."""
    base = series("H4", [("100", "999", "1", "100")] * 3)  # base OHLC nothing like the M1 slice
    result = _resolve(
        series=base,
        base_timeframe="H4",
        expires_at=_scalping_h4_expiry(),
        lower_series={"M1": _m1_partial([("100", "115", "100", "112")])},
    )
    assert result.state is TargetState.TP_HIT
    assert result.resolution is HistoricalResolution.PARTIAL_HORIZON_TARGET


# --------------------------------------------------------------------------- #
# Expanded timeframes -- no KeyError where Phase 7 cannot go
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("base_tf", ["M1", "M5", "M15", "M30", "H1", "H4", "D1"])
def test_every_accepted_base_timeframe_resolves(base_tf):
    base = series(base_tf, [("100", "100", "100", "100"), ("100", "115", "99", "112")])
    result = _resolve(series=base, base_timeframe=base_tf, expires_at=_expiry(base_tf, 1))
    assert result.state is TargetState.TP_HIT


@pytest.mark.parametrize("base_tf", ["M5", "M30", "D1"])
def test_expanded_timeframe_ambiguity_escalation_has_no_keyerror(base_tf):
    """Phase 7 raises KeyError here (its v1 map has only M15/H1/H4); the
    A10 resolver must handle it deterministically."""
    base = series(base_tf, [("100", "100", "100", "100"), ("100", "115", "85", "100")])
    interval = TIMEFRAME_SECONDS_V2[base_tf]
    start = ORIGIN + timedelta(seconds=interval)
    ratio = interval // 60
    lower = series(
        "M1",
        [("100", "115", "100", "100"), ("100", "100", "85", "100")]
        + [("100", "100", "100", "100")] * (ratio - 2),
        start=start,
    )
    result = _resolve(
        series=base,
        base_timeframe=base_tf,
        expires_at=_expiry(base_tf, 1),
        lower_series={"M1": lower},
    )
    assert result.state is TargetState.TP_HIT
    assert result.evidence_timeframe == "M1"


# --------------------------------------------------------------------------- #
# Determinism, purity, input contract
# --------------------------------------------------------------------------- #


def test_same_input_same_result():
    base = series("H1", [("100", "100", "100", "100"), ("100", "115", "99", "112")])
    kwargs = {"series": base, "expires_at": _expiry("H1", 1)}
    assert _resolve(**kwargs) == _resolve(**kwargs)


def test_rejects_unsupported_timeframe():
    with pytest.raises(UnsupportedHistoricalTimeframeError):
        _resolve(series=flat("H1", 2, "100"), base_timeframe="H8", expires_at=_expiry("H1", 1))


def test_rejects_invalid_side():
    with pytest.raises(InvalidBarrierSideError):
        _resolve(side="NO_TRADE", series=flat("H1", 2, "100"), expires_at=_expiry("H1", 1))


def test_rejects_naive_expiry():
    with pytest.raises(NonUtcTimestampError):
        _resolve(series=flat("H1", 2, "100"), expires_at=datetime(2024, 1, 1, 2))


def test_rejects_float_prices_and_inverted_geometry():
    base = flat("H1", 2, "100")
    with pytest.raises(InvalidBarrierGeometryError):
        _resolve(series=base, stop=90.0, expires_at=_expiry("H1", 1))
    with pytest.raises(InvalidBarrierGeometryError):
        _resolve(
            series=base, stop=Decimal("110"), target=Decimal("90"), expires_at=_expiry("H1", 1)
        )


def test_lower_series_metadata_contradiction_is_an_input_error():
    mislabelled = series(
        "M5", [("100", "100", "100", "100")] * 12, start=ORIGIN + timedelta(hours=1)
    )
    with pytest.raises(InconsistentLowerTimeframeInputError):
        _resolve(
            series=_ambiguous_base(),
            expires_at=_expiry("H1", 1),
            lower_series={"M1": mislabelled},
        )


def test_lower_series_mixed_symbols_is_an_input_error():
    mixed = [
        candle(
            timeframe="M1",
            open_time=ORIGIN + timedelta(hours=1),
            open="100",
            high="100",
            low="100",
            close="100",
        ),
        candle(
            timeframe="M1",
            open_time=ORIGIN + timedelta(hours=1, minutes=1),
            open="100",
            high="100",
            low="100",
            close="100",
            symbol="ETHUSDT",
        ),
    ]
    with pytest.raises(InconsistentLowerTimeframeInputError):
        _resolve(series=_ambiguous_base(), expires_at=_expiry("H1", 1), lower_series={"M1": mixed})


# --------------------------------------------------------------------------- #
# D134 P1-1 -- AMBIGUOUS never asserts an exit barrier
# --------------------------------------------------------------------------- #


def test_base_irreducible_ambiguity_asserts_no_exit_reference():
    result = _resolve(series=_ambiguous_base(), expires_at=_expiry("H1", 1))
    assert result.state is TargetState.AMBIGUOUS
    assert result.exit_reference is None


def test_mode_a_lower_timeframe_ambiguity_asserts_no_exit_reference():
    # The single covering M1 candle itself spans both barriers.
    lower = _m1_cover([("100", "115", "85", "100")])
    result = _resolve(
        series=_ambiguous_base(), expires_at=_expiry("H1", 1), lower_series={"M1": lower}
    )
    assert result.state is TargetState.AMBIGUOUS
    assert result.exit_reference is None


def test_mode_b_lower_timeframe_ambiguity_asserts_no_exit_reference():
    base = flat("H4", 3, "100")
    result = _resolve(
        series=base,
        base_timeframe="H4",
        expires_at=_scalping_h4_expiry(),
        lower_series={"M1": _m1_partial([("100", "115", "85", "100")])},
    )
    assert result.state is TargetState.AMBIGUOUS
    assert result.exit_reference is None


def test_every_ambiguous_path_reports_no_exit_reference():
    """Invariant sweep across all three ambiguity sources."""
    cases = [
        _resolve(series=_ambiguous_base(), expires_at=_expiry("H1", 1)),
        _resolve(
            series=_ambiguous_base(),
            expires_at=_expiry("H1", 1),
            lower_series={"M1": _m1_cover([("100", "115", "85", "100")])},
        ),
        _resolve(
            series=flat("H4", 3, "100"),
            base_timeframe="H4",
            expires_at=_scalping_h4_expiry(),
            lower_series={"M1": _m1_partial([("100", "115", "85", "100")])},
        ),
    ]
    for result in cases:
        assert result.state is TargetState.AMBIGUOUS
        assert result.exit_reference is None
        assert result.resolution is HistoricalResolution.AMBIGUOUS_UNRESOLVED
        # Resolved outcomes still carry a Decimal; only AMBIGUOUS omits one.
        assert result.occurred_at is not None


def test_resolved_outcomes_still_carry_decimal_exit_references():
    buy = series("H1", [("100", "100", "100", "100"), ("100", "115", "99", "112")])
    tp = _resolve(series=buy, expires_at=_expiry("H1", 1))
    assert isinstance(tp.exit_reference, Decimal)

    sl_series = series("H1", [("100", "100", "100", "100"), ("100", "105", "88", "92")])
    sl = _resolve(series=sl_series, expires_at=_expiry("H1", 1))
    assert isinstance(sl.exit_reference, Decimal)


# --------------------------------------------------------------------------- #
# D134 P1-2 -- UTC enforced at the pure input boundary
# --------------------------------------------------------------------------- #


def _naive(c):
    return c.model_copy(update={"open_time": c.open_time.replace(tzinfo=None)})


def _naive_close(c):
    return c.model_copy(update={"close_time": c.close_time.replace(tzinfo=None)})


def _shifted(c):
    offset = timezone(timedelta(hours=7))
    return c.model_copy(
        update={
            "open_time": c.open_time.astimezone(offset),
            "close_time": c.close_time.astimezone(offset),
        }
    )


def test_rejects_naive_base_open_time():
    base = flat("H1", 2, "100")
    base[1] = _naive(base[1])
    with pytest.raises(NonUtcTimestampError, match="open_time"):
        _resolve(series=base, expires_at=_expiry("H1", 1))


def test_rejects_naive_base_close_time():
    base = flat("H1", 2, "100")
    base[1] = _naive_close(base[1])
    with pytest.raises(NonUtcTimestampError, match="close_time"):
        _resolve(series=base, expires_at=_expiry("H1", 1))


def test_rejects_non_utc_base_timestamp():
    base = flat("H1", 2, "100")
    base[0] = _shifted(base[0])
    with pytest.raises(NonUtcTimestampError):
        _resolve(series=base, expires_at=_expiry("H1", 1))


def test_rejects_naive_lower_open_time():
    lower = _m1_cover([("100", "115", "100", "100"), ("100", "100", "85", "100")])
    lower[0] = _naive(lower[0])
    with pytest.raises(NonUtcTimestampError, match="open_time"):
        _resolve(
            series=_ambiguous_base(), expires_at=_expiry("H1", 1), lower_series={"M1": lower}
        )


def test_rejects_naive_lower_close_time():
    lower = _m1_cover([("100", "115", "100", "100"), ("100", "100", "85", "100")])
    lower[0] = _naive_close(lower[0])
    with pytest.raises(NonUtcTimestampError, match="close_time"):
        _resolve(
            series=_ambiguous_base(), expires_at=_expiry("H1", 1), lower_series={"M1": lower}
        )


def test_rejects_non_utc_lower_timestamp():
    lower = _m1_cover([("100", "115", "100", "100"), ("100", "100", "85", "100")])
    lower[3] = _shifted(lower[3])
    with pytest.raises(NonUtcTimestampError):
        _resolve(
            series=_ambiguous_base(), expires_at=_expiry("H1", 1), lower_series={"M1": lower}
        )


def test_timestamps_are_never_silently_converted():
    """A non-UTC timestamp must raise, never be normalized.

    Detects a real `.astimezone(...)` attribute access in the resolver's
    AST -- a docstring that *mentions* the normalization shortcut in order
    to forbid it is documentation, not a call.
    """
    import ast
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[2] / "app" / "historical_evaluation" / "outcomes.py"
    ).read_text()

    offenders = [
        node.attr
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute) and node.attr in {"astimezone", "replace"}
    ]
    assert offenders == [], f"resolver normalizes timestamps: {offenders}"


def test_incomplete_evidence_is_still_a_result_not_an_exception():
    """UTC violations raise; ordinary evidence insufficiency does not."""
    result = _resolve(series=flat("H1", 3, "100"), expires_at=_expiry("H1", 5))
    assert result.state is TargetState.INSUFFICIENT_DATA
