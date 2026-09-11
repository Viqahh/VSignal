"""Predeclared R1 diagnostic dimensions, cost-drag/score/frequency/rule/expiry/
gap diagnoses, interaction tables, and candidate-hypothesis generation.

All arithmetic is Decimal; every subgroup reuses the accepted Phase 8
``group``/``metric_row`` (§10-§19 of the R1 prompt) so subgroup statistics are
computed by the exact same code Phase 8 used, not a re-implementation.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from decimal import Decimal

from app.backtest.models import Outcome
from research.phase8.analysis import _O, _T, group, metric_row

from .collector import TradeDiagnostic
from .protocol import (
    ADX_BINS,
    CONTRIBUTION_IDS,
    INTERACTIONS,
    MIN_CANDIDATE_COUNT,
    MIN_DIAGNOSTIC_COUNT,
    R_OVER_ATR_BINS,
    RESOLUTIONS,
    SCORE_BUCKETS,
    STRENGTH_BUCKETS,
    YEAR_BUCKETS,
    adx_bin,
    bps_bin,
    r_over_atr_bin,
)

_ZERO = Decimal(0)


def _d(value: Decimal | None) -> str | None:
    from app.backtest import canonical_decimal

    return None if value is None else canonical_decimal(value)


def _median(values: Sequence[Decimal]) -> Decimal:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _pair(rec: TradeDiagnostic, level_index: int) -> tuple[_T, _O]:
    to = rec.targets[level_index]
    return (
        _T(rec.symbol, rec.timeframe, rec.side, rec.analysis_open_time),
        _O(to.outcome, to.gross_r, to.net_r),
    )


def flags_for(count: int) -> list[str]:
    return ["LOW_SAMPLE"] if count < MIN_DIAGNOSTIC_COUNT else []


def bucket_row(records: Sequence[TradeDiagnostic], level_index: int, total_all: int) -> dict:
    pairs = [_pair(r, level_index) for r in records]
    g = group(pairs)
    row = metric_row(g)
    drags = [
        r.targets[level_index].cost_drag_r
        for r in records
        if r.targets[level_index].cost_drag_r is not None
    ]
    row["count"] = len(records)
    row["count_share"] = _d(Decimal(len(records)) / Decimal(total_all)) if total_all else None
    row["cost_drag_r_mean"] = _d(sum(drags, _ZERO) / Decimal(len(drags))) if drags else None
    row["cost_drag_r_median"] = _d(_median(drags)) if drags else None
    row["flags"] = flags_for(len(records))
    return row


def bucket_table(
    records: Sequence[TradeDiagnostic],
    level_index: int,
    key_fn: Callable[[TradeDiagnostic], str],
    ordered_keys: Sequence[str] | None = None,
) -> dict[str, dict]:
    buckets: dict[str, list[TradeDiagnostic]] = {}
    for r in records:
        buckets.setdefault(key_fn(r), []).append(r)
    total = len(records)
    keys = ordered_keys if ordered_keys is not None else sorted(buckets)
    return {k: bucket_row(buckets[k], level_index, total) for k in keys if k in buckets}


# --------------------------------------------------------------------------- #
# Bucket key functions (§10)
# --------------------------------------------------------------------------- #

def key_timeframe(r: TradeDiagnostic) -> str:
    return r.timeframe


def key_symbol(r: TradeDiagnostic) -> str:
    return r.symbol


def key_side(r: TradeDiagnostic) -> str:
    return r.side


def key_abs_score(r: TradeDiagnostic) -> str:
    return str(abs(r.technical_score))


def key_strength(r: TradeDiagnostic) -> str:
    return str(r.signal_strength)


def key_full_trend_stack(r: TradeDiagnostic) -> str:
    has = "TREND_FULL_BULL" in r.contribution_ids or "TREND_FULL_BEAR" in r.contribution_ids
    return "FULL_TREND_STACK" if has else "NO_FULL_TREND_STACK"


def key_breakout_family(r: TradeDiagnostic) -> str:
    has = "BREAKOUT_HIGH20" in r.contribution_ids or "BREAKDOWN_LOW20" in r.contribution_ids
    return "BREAKOUT_OR_BREAKDOWN" if has else "NO_BREAKOUT_OR_BREAKDOWN"


def key_volume_confirmed(r: TradeDiagnostic) -> str:
    has = (
        "VOLUME_BREAKOUT_CONFIRM" in r.contribution_ids
        or "VOLUME_BREAKDOWN_CONFIRM" in r.contribution_ids
    )
    return "VOLUME_CONFIRMED_BREAKOUT" if has else "OTHER"


def key_adx_bin(r: TradeDiagnostic) -> str:
    return adx_bin(r.adx14)


def key_risk_distance_bps_bin(r: TradeDiagnostic) -> str:
    return bps_bin(r.risk_distance_bps)


def key_atr_bps_bin(r: TradeDiagnostic) -> str:
    return bps_bin(r.atr_bps)


def key_r_over_atr_bin(r: TradeDiagnostic) -> str:
    return r_over_atr_bin(r.risk_distance_over_atr)


def key_resolution(level_index: int) -> Callable[[TradeDiagnostic], str]:
    def _key(r: TradeDiagnostic) -> str:
        return r.targets[level_index].resolution

    return _key


def key_year(r: TradeDiagnostic) -> str | None:
    for label, lo, hi in YEAR_BUCKETS:
        if lo <= r.analysis_open_time < hi:
            return label
    return None


# --------------------------------------------------------------------------- #
# §10 A-M — one table per predeclared dimension, per TP policy
# --------------------------------------------------------------------------- #

def dimension_tables(records: Sequence[TradeDiagnostic], level_index: int) -> dict:
    return {
        "timeframe": bucket_table(records, level_index, key_timeframe, ("M15", "H1", "H4")),
        "symbol": bucket_table(records, level_index, key_symbol),
        "side": bucket_table(records, level_index, key_side, ("BUY", "SELL")),
        "abs_technical_score": bucket_table(
            records, level_index, key_abs_score, [str(s) for s in SCORE_BUCKETS]
        ),
        "signal_strength": bucket_table(
            records, level_index, key_strength, [str(s) for s in STRENGTH_BUCKETS]
        ),
        "full_trend_stack": bucket_table(
            records, level_index, key_full_trend_stack, ("FULL_TREND_STACK", "NO_FULL_TREND_STACK")
        ),
        "breakout_family": bucket_table(
            records,
            level_index,
            key_breakout_family,
            ("BREAKOUT_OR_BREAKDOWN", "NO_BREAKOUT_OR_BREAKDOWN"),
        ),
        "volume_confirmed_breakout": bucket_table(
            records, level_index, key_volume_confirmed, ("VOLUME_CONFIRMED_BREAKOUT", "OTHER")
        ),
        "adx_bin": bucket_table(records, level_index, key_adx_bin, ADX_BINS),
        "risk_distance_bps_bin": bucket_table(
            records, level_index, key_risk_distance_bps_bin,
            ("LT_25_BPS", "25_TO_LT_50_BPS", "50_TO_LT_100_BPS", "100_TO_LT_200_BPS", "GE_200_BPS"),
        ),
        "atr_bps_bin": bucket_table(
            records, level_index, key_atr_bps_bin,
            ("LT_25_BPS", "25_TO_LT_50_BPS", "50_TO_LT_100_BPS", "100_TO_LT_200_BPS", "GE_200_BPS"),
        ),
        "risk_distance_over_atr_bin": bucket_table(
            records, level_index, key_r_over_atr_bin, R_OVER_ATR_BINS
        ),
        "outcome_resolution": bucket_table(
            records, level_index, key_resolution(level_index), RESOLUTIONS
        ),
    }


# --------------------------------------------------------------------------- #
# §18 — predeclared two-dimensional interactions only
# --------------------------------------------------------------------------- #

def interaction_tables(records: Sequence[TradeDiagnostic], level_index: int) -> dict:
    def combo_table(dim_a, dim_b, keys_a, keys_b=None) -> dict:
        out: dict[str, dict] = {}
        for a in keys_a:
            subset = [r for r in records if dim_a(r) == a]
            if not subset:
                continue
            out[a] = bucket_table(subset, level_index, dim_b, keys_b)
        return out

    tables = {
        "timeframe_x_abs_score": combo_table(
            key_timeframe, key_abs_score, ("M15", "H1", "H4"), [str(s) for s in SCORE_BUCKETS]
        ),
        "timeframe_x_risk_distance_bps": combo_table(
            key_timeframe,
            key_risk_distance_bps_bin,
            ("M15", "H1", "H4"),
            ("LT_25_BPS", "25_TO_LT_50_BPS", "50_TO_LT_100_BPS", "100_TO_LT_200_BPS", "GE_200_BPS"),
        ),
        "timeframe_x_full_trend_stack": combo_table(
            key_timeframe,
            key_full_trend_stack,
            ("M15", "H1", "H4"),
            ("FULL_TREND_STACK", "NO_FULL_TREND_STACK"),
        ),
        "timeframe_x_breakout_family": combo_table(
            key_timeframe,
            key_breakout_family,
            ("M15", "H1", "H4"),
            ("BREAKOUT_OR_BREAKDOWN", "NO_BREAKOUT_OR_BREAKDOWN"),
        ),
        "side_x_abs_score": combo_table(
            key_side, key_abs_score, ("BUY", "SELL"), [str(s) for s in SCORE_BUCKETS]
        ),
    }
    assert tuple(tables) == INTERACTIONS
    return tables


# --------------------------------------------------------------------------- #
# §12 — score monotonicity
# --------------------------------------------------------------------------- #

def score_monotonicity(records: Sequence[TradeDiagnostic], level_index: int) -> dict:
    overall = dimension_tables(records, level_index)["abs_technical_score"]
    by_timeframe: dict[str, dict] = {}
    for tf in ("M15", "H1", "H4"):
        subset = [r for r in records if r.timeframe == tf]
        by_timeframe[tf] = bucket_table(
            subset, level_index, key_abs_score, [str(s) for s in SCORE_BUCKETS]
        )

    def _net_expectancies(table: dict) -> list[Decimal | None]:
        return [
            Decimal(table[str(s)]["net_expectancy_r"]) if table.get(str(s), {}).get(
                "net_expectancy_r"
            ) is not None else None
            for s in SCORE_BUCKETS
        ]

    values = [v for v in _net_expectancies(overall) if v is not None]
    if len(values) < 2:
        verdict = "MIXED"
    else:
        non_decreasing = all(b >= a for a, b in zip(values, values[1:], strict=False))
        non_increasing = all(b <= a for a, b in zip(values, values[1:], strict=False))
        if non_decreasing and not non_increasing:
            verdict = "YES"
        elif non_increasing and not non_decreasing:
            verdict = "NO"
        else:
            verdict = "MIXED"

    return {
        "overall": overall,
        "by_timeframe": by_timeframe,
        "monotonic_verdict": verdict,
    }


# --------------------------------------------------------------------------- #
# §13 — cost-to-risk diagnosis
# --------------------------------------------------------------------------- #

def cost_to_risk(records: Sequence[TradeDiagnostic], level_index: int) -> dict:
    by_bin = dimension_tables(records, level_index)["risk_distance_bps_bin"]
    by_timeframe: dict[str, dict] = {}
    for tf in ("M15", "H1", "H4"):
        subset = [r for r in records if r.timeframe == tf]
        by_timeframe[tf] = bucket_table(
            subset,
            level_index,
            key_risk_distance_bps_bin,
            ("LT_25_BPS", "25_TO_LT_50_BPS", "50_TO_LT_100_BPS", "100_TO_LT_200_BPS", "GE_200_BPS"),
        )
    bps_values = sorted(r.risk_distance_bps for r in records)
    drag_values = sorted(
        r.targets[level_index].cost_drag_r
        for r in records
        if r.targets[level_index].cost_drag_r is not None
    )
    median_bps = _d(_median(bps_values)) if bps_values else None
    median_drag = _d(_median(drag_values)) if drag_values else None

    # verdict: cost drag concentrated in the smallest risk-distance bins?
    small = by_bin.get("LT_25_BPS", {}).get("cost_drag_r_mean")
    large = by_bin.get("GE_200_BPS", {}).get("cost_drag_r_mean")
    if small is not None and large is not None:
        verdict = "YES" if Decimal(small) > Decimal(large) else "MIXED"
    else:
        verdict = "MIXED"

    return {
        "by_risk_distance_bps_bin": by_bin,
        "by_timeframe": by_timeframe,
        "median_risk_distance_bps": median_bps,
        "median_cost_drag_r": median_drag,
        "small_r_dominates_cost_drag_verdict": verdict,
    }


# --------------------------------------------------------------------------- #
# §14 — frequency diagnosis
# --------------------------------------------------------------------------- #

def frequency_diagnosis(
    records: Sequence[TradeDiagnostic], level_index: int, included_days: dict[str, int]
) -> dict:
    total = len(records)
    out: dict[str, dict] = {}
    for tf in ("M15", "H1", "H4"):
        subset = [r for r in records if r.timeframe == tf]
        row = bucket_row(subset, level_index, total)
        days = included_days.get(tf, 0)
        row["accepted_signals"] = len(subset)
        row["signals_per_included_calendar_day"] = (
            _d(Decimal(len(subset)) / Decimal(days)) if days else None
        )
        row["share_of_all_accepted_signals"] = row.pop("count_share")
        row["median_risk_distance_bps"] = (
            _d(_median(sorted(r.risk_distance_bps for r in subset))) if subset else None
        )
        drags = [
            r.targets[level_index].cost_drag_r
            for r in subset
            if r.targets[level_index].cost_drag_r is not None
        ]
        row["median_cost_drag_r"] = _d(_median(sorted(drags))) if drags else None
        out[tf] = row
    return out


# --------------------------------------------------------------------------- #
# §15 — rule-contribution diagnosis (descriptive attribution only)
# --------------------------------------------------------------------------- #

def rule_contribution_diagnosis(records: Sequence[TradeDiagnostic], level_index: int) -> dict:
    out: dict[str, dict] = {}
    total = len(records)
    for rule_id in CONTRIBUTION_IDS:
        subset = [r for r in records if rule_id in r.contribution_ids]
        if not subset:
            out[rule_id] = {"count": 0, "flags": ["LOW_SAMPLE"]}
            continue
        out[rule_id] = bucket_row(subset, level_index, total)
    return out


# --------------------------------------------------------------------------- #
# §16 — expiry diagnosis
# --------------------------------------------------------------------------- #

def expiry_diagnosis(records: Sequence[TradeDiagnostic], level_index: int) -> dict:
    out: dict[str, dict] = {}
    for tf in ("M15", "H1", "H4"):
        expired = [
            r for r in records
            if r.timeframe == tf and r.targets[level_index].outcome is Outcome.EXPIRED
        ]
        gross = sorted(r.targets[level_index].gross_r for r in expired)
        net = sorted(r.targets[level_index].net_r for r in expired)
        pos = sum(1 for g in gross if g > 0)
        zero = sum(1 for g in gross if g == 0)
        neg = sum(1 for g in gross if g < 0)
        total_tf = sum(1 for r in records if r.timeframe == tf)
        mean_gross = sum(gross, _ZERO) / Decimal(len(gross)) if gross else None
        mean_net = sum(net, _ZERO) / Decimal(len(net)) if net else None
        out[tf] = {
            "expired_count": len(expired),
            "expired_rate": _d(Decimal(len(expired)) / Decimal(total_tf)) if total_tf else None,
            "mean_gross_r_of_expired": _d(mean_gross),
            "mean_net_r_of_expired": _d(mean_net),
            "median_gross_r_of_expired": _d(_median(gross)) if gross else None,
            "median_net_r_of_expired": _d(_median(net)) if net else None,
            "expired_positive_gross_r_count": pos,
            "expired_zero_gross_r_count": zero,
            "expired_negative_gross_r_count": neg,
        }
    return out


# --------------------------------------------------------------------------- #
# §17 — gap / ambiguity diagnosis
# --------------------------------------------------------------------------- #

_GAP_RESOLUTIONS = (
    "STOP_GAP",
    "TARGET_GAP_CAPPED",
    "AMBIGUOUS_SL_FIRST",
    "LOWER_TIMEFRAME_TARGET",
    "LOWER_TIMEFRAME_STOP",
)


def gap_ambiguity_diagnosis(records: Sequence[TradeDiagnostic], level_index: int) -> dict:
    total = len(records)
    out: dict[str, dict] = {}
    for res in _GAP_RESOLUTIONS:
        subset = [r for r in records if r.targets[level_index].resolution == res]
        row = (
            bucket_row(subset, level_index, total)
            if subset
            else {"count": 0, "flags": ["LOW_SAMPLE"]}
        )
        row["share"] = row.pop("count_share", None)
        out[res] = row
    return out


# --------------------------------------------------------------------------- #
# §20-22 — candidate hypotheses
# --------------------------------------------------------------------------- #

def candidate_eligibility(discovery_count: int) -> str:
    return "INSUFFICIENT_FOR_PRIMARY_CANDIDATE" if discovery_count < MIN_CANDIDATE_COUNT else "OK"


def years_positive(records: Sequence[TradeDiagnostic], level_index: int) -> int:
    positive = 0
    for label, _lo, _hi in YEAR_BUCKETS:
        subset = [r for r in records if key_year(r) == label]
        if not subset:
            continue
        row = bucket_row(subset, level_index, len(records))
        if row["net_expectancy_r"] is not None and Decimal(row["net_expectancy_r"]) > 0:
            positive += 1
    return positive


def symbols_improved(
    candidate_records: Sequence[TradeDiagnostic],
    baseline_symbol_expectancy: dict[str, Decimal | None],
    level_index: int,
) -> int:
    count = 0
    for symbol in {r.symbol for r in candidate_records}:
        subset = [r for r in candidate_records if r.symbol == symbol]
        row = bucket_row(subset, level_index, len(candidate_records))
        base = baseline_symbol_expectancy.get(symbol)
        if (
            row["net_expectancy_r"] is not None
            and base is not None
            and Decimal(row["net_expectancy_r"]) > base
        ):
            count += 1
    return count


def rank_candidate(
    *,
    discovery_count: int,
    improves_expectancy: bool,
    symbols_improved: int,
    years_positive: int,
    side_isolated: bool,
) -> str:
    if discovery_count < MIN_CANDIDATE_COUNT:
        return "REJECT"
    if not improves_expectancy:
        return "REJECT"
    if symbols_improved >= 3 and years_positive >= 2 and not side_isolated:
        return "PRIMARY"
    return "SECONDARY"
