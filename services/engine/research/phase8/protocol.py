"""Frozen Phase 8 evaluation protocol — ``baseline-eval-v0.1``.

``baseline-eval-v0.1`` is **BLOCKED** — the real Binance Spot history for the
frozen window is not gap-free (2023-03-24 exchange-halt discontinuity), and
Phase 8 forbids filling / interpolating / substituting a source. Its blocked
evidence is preserved verbatim in
``research/phase8/results/DATASET_ACQUISITION_BLOCKED.md``. This module keeps
v0.1's frozen identity unchanged; the active protocol is
``research/phase8/protocol_v0_2.py`` (``baseline-eval-v0.2``, segmented
exchange-halt exclusion).

Every value here is fixed **before** any result is seen. Changing an official
date, a period bucket, a cost scenario, a sample guardrail, an outlier
diagnostic, the benchmark definition, or a disposition rule requires a new
``baseline_evaluation_version``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from types import MappingProxyType

from app.backtest import BACKTEST_V0_1, BacktestConfig

BASELINE_EVALUATION_VERSION = "baseline-eval-v0.1"
BENCHMARK_VERSION = "mirror-direction-v0.1"
PHASE8_DATASET_PREFIX = "phase8-dataset-v1"

# -- official historical window (start inclusive, end exclusive) ------------- #
OFFICIAL_START = datetime(2022, 1, 1, tzinfo=UTC)
OFFICIAL_END = datetime(2026, 1, 1, tzinfo=UTC)
#: every historical request uses this fixed reference time (no wall clock).
REFERENCE_TIME = datetime(2026, 1, 1, tzinfo=UTC)

PROVIDER = "BINANCE"
MARKET = "CRYPTO"
SYMBOLS: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
TIMEFRAMES: tuple[str, ...] = ("M15", "H1", "H4")

#: research-only deterministic chunk cap (Phase 2 service rejects > 50000).
MAX_CANDLES_PER_CALL = 45000

# -- exact expected candle counts (1461 days in 2022-2025) ------------------- #
EXPECTED_COUNTS: MappingProxyType = MappingProxyType({"M15": 140256, "H1": 35064, "H4": 8766})
EXPECTED_PER_SYMBOL = 184086
EXPECTED_TOTAL = 736344

# -- calendar-year buckets (by signal analysis_open_time) ------------------- #
YEAR_BUCKETS: tuple[tuple[str, datetime, datetime], ...] = (
    ("2022", datetime(2022, 1, 1, tzinfo=UTC), datetime(2023, 1, 1, tzinfo=UTC)),
    ("2023", datetime(2023, 1, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)),
    ("2024", datetime(2024, 1, 1, tzinfo=UTC), datetime(2025, 1, 1, tzinfo=UTC)),
    ("2025", datetime(2025, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)),
)

# -- sample-size guardrails (evidence caution, not statistical guarantees) --- #
MIN_OVERALL_EVALUATED = 100
MIN_SUBGROUP_EVALUATED = 30

# -- official cost scenarios (predefined) ---------------------------------- #
COST_SCENARIOS: MappingProxyType = MappingProxyType(
    {
        "ZERO_COST_DIAGNOSTIC": BacktestConfig(
            fee_bps=Decimal("0"), slippage_bps=Decimal("0"), spread_bps=Decimal("0")
        ),
        "BASE": BacktestConfig(
            fee_bps=Decimal("10"), slippage_bps=Decimal("2"), spread_bps=Decimal("0")
        ),
        "STRESS_MEDIUM": BacktestConfig(
            fee_bps=Decimal("10"), slippage_bps=Decimal("5"), spread_bps=Decimal("2")
        ),
        "STRESS_HIGH": BacktestConfig(
            fee_bps=Decimal("20"), slippage_bps=Decimal("10"), spread_bps=Decimal("5")
        ),
    }
)
COST_SCENARIO_ORDER: tuple[str, ...] = (
    "ZERO_COST_DIAGNOSTIC",
    "BASE",
    "STRESS_MEDIUM",
    "STRESS_HIGH",
)

TP_LEVELS: tuple[tuple[int, int], ...] = ((1, 2), (2, 3), (3, 4))  # (level, rr)

# The accepted Phase 7 production config must equal the BASE scenario.
assert COST_SCENARIOS["BASE"] == BACKTEST_V0_1, "BASE scenario must equal BACKTEST_V0_1"
