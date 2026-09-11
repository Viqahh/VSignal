"""Candidate-universe reconciliation (§33) — by symbol/timeframe/segment.
There is deliberately no Phase 4 accepted-signal reconciliation here: Phase 4
no longer defines the universe (§33)."""

from __future__ import annotations


class ReconciliationError(RuntimeError):
    """The collector's own internal counts do not add up, or a real build's
    reconciliation invariant was violated. Blocks R2A."""


def build_reconciliation_report(reconciliation: dict) -> dict:
    """Converts the collector's ``{(symbol, timeframe, segment): counts}``
    mapping into a JSON-safe nested structure, and cross-checks every row's
    own internal arithmetic invariants."""
    out: dict[str, dict[str, dict[str, dict]]] = {}
    for (symbol, timeframe, segment), counts in sorted(reconciliation.items()):
        unavailable = (
            counts["missing_next_entry_count"] + counts["invalid_barrier_count"]
            + counts["boundary_unavailable_count"] + counts["truncated_count"]
            + counts["ambiguous_count"]
        )
        if counts["candidate_opportunities"] != counts["feature_ready_count"]:
            raise ReconciliationError(
                f"{symbol}/{timeframe}/{segment}: candidate_opportunities "
                f"{counts['candidate_opportunities']} != feature_ready_count "
                f"{counts['feature_ready_count']} — every feature-ready candle must be "
                "a candidate opportunity"
            )
        if counts["candidate_opportunities"] != counts["label_available_count"] + unavailable:
            raise ReconciliationError(
                f"{symbol}/{timeframe}/{segment}: candidate_opportunities "
                f"{counts['candidate_opportunities']} != label_available "
                f"{counts['label_available_count']} + unavailable {unavailable}"
            )
        if counts["label_available_count"] != (
            counts["buy_count"] + counts["sell_count"] + counts["no_trade_count"]
        ):
            raise ReconciliationError(
                f"{symbol}/{timeframe}/{segment}: label_available_count != "
                "buy + sell + no_trade"
            )
        out.setdefault(symbol, {}).setdefault(timeframe, {})[segment] = {
            **counts, "unavailable_count": unavailable,
        }
    return out


def totals(reconciliation_report: dict) -> dict:
    keys = (
        "source_candle_count", "feature_ready_count", "candidate_opportunities",
        "missing_next_entry_count", "invalid_barrier_count", "boundary_unavailable_count",
        "truncated_count", "ambiguous_count", "unavailable_count", "label_available_count",
        "buy_count", "sell_count", "no_trade_count",
    )
    total = dict.fromkeys(keys, 0)
    for by_timeframe in reconciliation_report.values():
        for by_segment in by_timeframe.values():
            for counts in by_segment.values():
                for k in keys:
                    total[k] += counts[k]
    return total
