"""Frozen Phase 8 evaluation protocol — ``baseline-eval-v0.2`` (active).

External review accepted ``baseline-eval-v0.1`` as legitimately BLOCKED by the
2023-03-24 Binance Spot exchange-halt discontinuity, and approved a **documented
exchange-halt exclusion with segmented evaluation**: exclude one fixed,
H4-aligned incident interval and run the accepted, unchanged ``backtest-v0.1``
on two clean contiguous segments.

Nothing about the strategy / features / risk / backtest contracts changes. The
outer 2022–2025 window, the provider, the four cost scenarios, the sample
guardrails, the calendar-year buckets, the TP gates, and
``mirror-direction-v0.1`` are all inherited unchanged from v0.1. Every value
here is fixed **before** any baseline performance number is seen. Widening or
tightening the incident interval, or changing the segment boundaries, after
seeing results requires a new ``baseline_evaluation_version``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import MappingProxyType

from .protocol import (
    BENCHMARK_VERSION as _BENCHMARK_VERSION,
)

# inherited unchanged from v0.1
from .protocol import (
    COST_SCENARIO_ORDER,
    COST_SCENARIOS,
    MARKET,
    MAX_CANDLES_PER_CALL,
    MIN_OVERALL_EVALUATED,
    MIN_SUBGROUP_EVALUATED,
    OFFICIAL_END,
    OFFICIAL_START,
    PROVIDER,
    REFERENCE_TIME,
    SYMBOLS,
    TIMEFRAMES,
    TP_LEVELS,
    YEAR_BUCKETS,
)

__all__ = [
    "BASELINE_EVALUATION_VERSION",
    "BENCHMARK_VERSION",
    "PHASE8_DATASET_PREFIX",
    "INCIDENT_ID",
    "INCIDENT_START",
    "INCIDENT_END",
    "SEGMENTS",
    "SEGMENT_NAMES",
    "EXPECTED_SEGMENT_COUNTS",
    "EXPECTED_INCLUDED_PER_SYMBOL",
    "EXPECTED_INCLUDED_TOTAL",
    "COST_SCENARIOS",
    "COST_SCENARIO_ORDER",
    "MARKET",
    "MAX_CANDLES_PER_CALL",
    "MIN_OVERALL_EVALUATED",
    "MIN_SUBGROUP_EVALUATED",
    "OFFICIAL_END",
    "OFFICIAL_START",
    "PROVIDER",
    "REFERENCE_TIME",
    "SYMBOLS",
    "TIMEFRAMES",
    "TP_LEVELS",
    "YEAR_BUCKETS",
]

BASELINE_EVALUATION_VERSION = "baseline-eval-v0.2"
PHASE8_DATASET_PREFIX = "phase8-dataset-v2"
BENCHMARK_VERSION = _BENCHMARK_VERSION  # unchanged: "mirror-direction-v0.1"

# --------------------------------------------------------------------------- #
# Frozen incident exclusion (protocol rule, not a data-cleaning heuristic)
# --------------------------------------------------------------------------- #
INCIDENT_ID = "BINANCE_SPOT_2023_03_24"
#: fixed, H4-aligned interval that fully encloses the documented Spot
#: interruption; excluded [start, end).
INCIDENT_START = datetime(2023, 3, 24, 8, 0, 0, tzinfo=UTC)
INCIDENT_END = datetime(2023, 3, 24, 16, 0, 0, tzinfo=UTC)

# --------------------------------------------------------------------------- #
# Official v0.2 segments — same outer window, incident interval removed.
# Never concatenated into one Phase 7 series.
# --------------------------------------------------------------------------- #
SEGMENTS: tuple[tuple[str, datetime, datetime], ...] = (
    ("SEGMENT_A", OFFICIAL_START, INCIDENT_START),
    ("SEGMENT_B", INCIDENT_END, OFFICIAL_END),
)
SEGMENT_NAMES: tuple[str, ...] = tuple(s[0] for s in SEGMENTS)

# --------------------------------------------------------------------------- #
# Frozen expected *included* candle counts (protocol-excluded bars are NOT
# "missing data"). 8 hours excluded per symbol -> M15 32, H1 8, H4 2 bars.
# --------------------------------------------------------------------------- #
EXPECTED_SEGMENT_COUNTS: MappingProxyType = MappingProxyType(
    {
        ("SEGMENT_A", "M15"): 42944,
        ("SEGMENT_A", "H1"): 10736,
        ("SEGMENT_A", "H4"): 2684,
        ("SEGMENT_B", "M15"): 97280,
        ("SEGMENT_B", "H1"): 24320,
        ("SEGMENT_B", "H4"): 6080,
    }
)
EXPECTED_INCLUDED_PER_SYMBOL: MappingProxyType = MappingProxyType(
    {"M15": 140224, "H1": 35056, "H4": 8764}
)
EXPECTED_INCLUDED_TOTAL = 736176  # 184044 per symbol x 4 symbols

# --------------------------------------------------------------------------- #
# Consistency guards (fail import loudly if the frozen numbers ever drift)
# --------------------------------------------------------------------------- #
assert INCIDENT_START.hour % 4 == 0 and INCIDENT_END.hour % 4 == 0  # H4-aligned
assert (INCIDENT_END - INCIDENT_START).total_seconds() == 8 * 3600
for _tf, _secs in (("M15", 900), ("H1", 3600), ("H4", 14400)):
    _a = int((INCIDENT_START - OFFICIAL_START).total_seconds()) // _secs
    _b = int((OFFICIAL_END - INCIDENT_END).total_seconds()) // _secs
    assert EXPECTED_SEGMENT_COUNTS[("SEGMENT_A", _tf)] == _a, (_tf, _a)
    assert EXPECTED_SEGMENT_COUNTS[("SEGMENT_B", _tf)] == _b, (_tf, _b)
    assert EXPECTED_INCLUDED_PER_SYMBOL[_tf] == _a + _b
assert sum(EXPECTED_INCLUDED_PER_SYMBOL.values()) * len(SYMBOLS) == EXPECTED_INCLUDED_TOTAL


def segment_of(dt: datetime) -> str | None:
    """Return the official segment name for an ``analysis_open_time``.

    The incident interval belongs to neither segment.
    """
    for name, lo, hi in SEGMENTS:
        if lo <= dt < hi:
            return name
    return None
