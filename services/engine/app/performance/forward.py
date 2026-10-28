"""Forward analytics from immutable opportunities, signals and event replay.

This module never reads A10 evidence. Access stays restricted by app.main's
startup router gate, and every aggregate has an independent disclosure floor.
"""
from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.forward_tracking.domain import TERMINAL_TARGET_STATES, ForwardTargetState
from app.forward_tracking.models import (
    ForwardDecisionOpportunity,
    ForwardOutcomeEvent,
    ForwardSignal,
)
from app.forward_tracking.resolver import rebuild
from app.forward_tracking.schema import (
    forward_decision_opportunities as opportunities,
)
from app.forward_tracking.schema import (
    forward_outcome_events as events,
)
from app.forward_tracking.schema import (
    forward_signals as signals,
)
from app.persistence.db import get_engine

from .contracts import ForwardAnalyticsResponse
from .rates import AnalyticsError, rate, require_disclosable, target_metrics

ALLOWED_DIMENSIONS = frozenset({
    "asset_family", "instrument", "timeframe", "trading_style",
    "requested_strategy_family", "selected_strategy_family", "surface",
})
TARGETS = {
    "CRYPTO": ("1", "2", "3"),
    "CROSS_ASSET": ("PRIMARY",),
}
TARGET_LABELS = {"1": "TP1", "2": "TP2", "3": "TP3", "PRIMARY": "PRIMARY"}
BREAKDOWN_DIMENSIONS = frozenset({
    "asset_family", "instrument", "timeframe", "trading_style",
    "requested_strategy_family", "selected_strategy_family", "surface", "disposition",
    "direction", "lifecycle_state",
})
ORDERED_VALUES = {
    "timeframe": ("M1", "M5", "M15", "M30", "H1", "H4", "D1", None),
    "disposition": (
        "TRACKED_SIGNAL", "NO_TRADE", "ANALYSIS_UNAVAILABLE",
        "SURFACE_NOT_TRACKABLE", "PLAN_ALREADY_EXPIRED",
    ),
}


def _target_states(signal: dict[str, Any], stream: list[dict[str, Any]], now: datetime):
    """Validate persisted facts with the accepted A11 models and resolver."""
    return rebuild(
        ForwardSignal.model_validate(signal),
        [ForwardOutcomeEvent.model_validate(e) for e in stream],
        reference_time=now,
    )


def fold_forward(
    opportunities_rows: list[dict[str, Any]],
    signal_rows: list[dict[str, Any]],
    event_rows: list[dict[str, Any]],
    *,
    family: str,
    level: str,
    reference_time: datetime,
    filters: dict[str, str] | None = None,
    breakdown_by: str | None = None,
) -> ForwardAnalyticsResponse:
    """Pure fold, enabling safe numerical tests without a database.

    Do not return sub-floor counts. Never treat event counts as outcome counts.
    """
    if family not in TARGETS or level not in TARGETS[family]:
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    filters = filters or {}
    if set(filters) - ALLOWED_DIMENSIONS or any(not isinstance(v, str) for v in filters.values()):
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    if filters:
        # shortcut: narrow filters stay closed until A13 can prevent overlapping-query differencing.
        raise AnalyticsError("POPULATION_BELOW_DISCLOSURE_FLOOR", 403)
    if breakdown_by is not None and breakdown_by not in BREAKDOWN_DIMENSIONS:
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    if reference_time.utcoffset() != UTC.utcoffset(reference_time):
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    rows = [
        o for o in opportunities_rows
        if (o["asset_family"] == "CRYPTO" if family == "CRYPTO"
            else o["asset_family"] != "CRYPTO")
    ]
    # Each opportunity is a single accepted slot, never an HTTP request.
    try:
        unique = {}
        for row in rows:
            validated = ForwardDecisionOpportunity.model_validate(row)
            previous = unique.setdefault(validated.forward_opportunity_id, row)
            if previous != row:
                raise ValueError("conflicting duplicate opportunity")
        rows = list(unique.values())
    except (ValueError, KeyError, TypeError) as exc:
        raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE") from exc
    tracked = [o for o in rows if o["disposition"] == "TRACKED_SIGNAL"]
    require_disclosable(len(rows), len(tracked))
    signal_map = {s["forward_signal_id"]: s for s in signal_rows}
    if len(signal_map) != len(signal_rows):
        raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
    streams: dict[str, list[dict[str, Any]]] = {}
    for e in event_rows:
        streams.setdefault(e["forward_signal_id"], []).append(e)
    states: Counter[str] = Counter()
    no_terminal = 0
    providers: set[str] = set()
    used_signals: set[str] = set()
    lifecycle_by_signal: dict[str, str] = {}
    for o in tracked:
        sid = o.get("forward_signal_id")
        signal = signal_map.get(sid)
        if signal is None or sid in used_signals:
            raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
        used_signals.add(sid)
        # Do not let cross-family or nonmatching joins contaminate the slice.
        if any(o.get(k) != signal.get(k) for k in (
            "asset_family", "instrument", "timeframe", "surface",
            "trading_style", "requested_strategy_family", "selected_strategy_family",
            "direction",
        )):
            raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
        try:
            snapshot = _target_states(
                signal,
                sorted(streams.get(sid, []), key=lambda e: e["sequence"]),
                reference_time,
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE") from exc
        reconstructed = snapshot.target_states
        lifecycle_by_signal[sid] = snapshot.lifecycle_state.value
        if level not in reconstructed:
            raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
        state = reconstructed[level]
        if not isinstance(state, ForwardTargetState):
            raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
        states[state.value] += 1
        if not any(value in TERMINAL_TARGET_STATES for value in reconstructed.values()):
            no_terminal += 1
        providers.add(signal["source_provider"])
    # The population above is a read-only snapshot; each counted target
    # belongs to exactly one tracked signal. No global target averaging.
    counts = {
        k: states.get(v, 0) for k, v in {
            "tp_hit": "TP_HIT", "sl_hit": "SL_HIT", "expired": "EXPIRED",
            "ambiguous": "AMBIGUOUS", "insufficient_data": "INSUFFICIENT_DATA",
            "open": "OPEN",
        }.items()
    }
    settled = counts["tp_hit"] + counts["sl_hit"] + counts["expired"] + counts["ambiguous"]
    resolved = counts["tp_hit"] + counts["sl_hit"]
    trackable = sum(o["anchor_kind"] == "BAR_OPEN_UTC" for o in rows)
    result = {
        "evidence_class": "FORWARD_OBSERVED",
        "population": {
            "family": family,
            "target_level": level,
            "target_label": TARGET_LABELS[level],
        },
        "window": {
            "start": min(o["generated_at"] for o in rows).isoformat(),
            "end": max(o["generated_at"] for o in rows).isoformat(),
            "reference_time": reference_time.isoformat(),
        },
        "provenance": {
            "forward_outcome_policy_version": "forward-outcome-policy-v0.1",
            "forward_opportunity_identity_version": "forward-opportunity-v0.1",
            "providers": sorted(providers),
        },
        "metrics": {
            "signal_coverage": rate(len(tracked), len(rows), "candidates"),
            "trackable_surface_coverage": rate(len(tracked), trackable, "candidates"),
            **target_metrics(counts),
        },
        "context_counts": {
            "open": counts["open"], "expired": counts["expired"],
            "tp_hit": counts["tp_hit"], "sl_hit": counts["sl_hit"],
            "ambiguous": counts["ambiguous"], "insufficient_data": counts["insufficient_data"],
            "resolved": resolved, "settled": settled,
            "signals_with_no_terminal_target": no_terminal,
        },
        "disposition_counts": {
            value: sum(o["disposition"] == value for o in rows)
            for value in ORDERED_VALUES["disposition"]
        },
        "warnings": (
            ["FORWARD_RATE_SUPPRESSED"] if len(rows) < 30 or resolved < 30 or settled < 30
            else []
        ),
        "breakdown_by": breakdown_by,
        "breakdowns": [],
        "omitted_breakdown_rows": 0,
    }
    if breakdown_by is not None:
        if breakdown_by == "direction":
            result["metrics"]["signal_coverage"] = None
            result["metrics"]["trackable_surface_coverage"] = None
        keys = {
            lifecycle_by_signal[o["forward_signal_id"]]
            for o in tracked
        } if breakdown_by == "lifecycle_state" else {o[breakdown_by] for o in rows}
        order = ORDERED_VALUES.get(breakdown_by)
        for key in sorted(keys, key=lambda value: (
            order.index(value) if order and value in order else len(order or ()),
            "" if value is None else str(value),
        )):
            subrows = [
                o for o in rows
                if (lifecycle_by_signal.get(o["forward_signal_id"])
                    if breakdown_by == "lifecycle_state" else o[breakdown_by]) == key
            ]
            try:
                sub = fold_forward(
                    subrows, signal_rows, event_rows, family=family, level=level,
                    reference_time=reference_time,
                )
            except AnalyticsError as exc:
                if exc.code != "POPULATION_BELOW_DISCLOSURE_FLOOR":
                    raise
                result["omitted_breakdown_rows"] += 1
                continue
            tracked_count = sub.metrics.signal_coverage.numerator
            if breakdown_by in {"direction", "lifecycle_state"}:
                sub.metrics.signal_coverage = None
                sub.metrics.trackable_surface_coverage = None
            result["breakdowns"].append({
                "key": "DAILY_REFERENCE" if key is None else str(key),
                "candidate_count": len(subrows),
                "tracked_count": tracked_count,
                "metrics": sub.metrics,
                "context_counts": sub.context_counts,
            })
        if result["omitted_breakdown_rows"] or not result["breakdowns"]:
            # Parent and visible siblings would reveal an omitted child by subtraction.
            raise AnalyticsError("POPULATION_BELOW_DISCLOSURE_FLOOR", 403)
    return ForwardAnalyticsResponse.model_validate(result)


def forward_slice(
    *, family: str, level: str, filters: dict[str, str] | None = None,
    breakdown_by: str | None = None,
) -> ForwardAnalyticsResponse:
    """Read-only SQL snapshot; no changes, provider requests or migrations."""
    if family not in TARGETS or level not in TARGETS[family]:
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    filters = filters or {}
    if set(filters) - ALLOWED_DIMENSIONS or (
        breakdown_by is not None and breakdown_by not in BREAKDOWN_DIMENSIONS
    ):
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    if filters:
        raise AnalyticsError("POPULATION_BELOW_DISCLOSURE_FLOOR", 403)
    now = datetime.now(UTC)
    try:
        with get_engine().connect() as conn:
            with conn.begin():
                # Reader sees one consistent MVCC snapshot even during ingestion.
                conn.exec_driver_sql("SET TRANSACTION READ ONLY, ISOLATION LEVEL REPEATABLE READ")
                where = [
                    opportunities.c.asset_family == "CRYPTO"
                    if family == "CRYPTO" else opportunities.c.asset_family != "CRYPTO"
                ]
                rows = [dict(x) for x in conn.execute(
                    select(opportunities).where(*where)
                    .order_by(opportunities.c.forward_opportunity_id)
                ).mappings()]
                # Refuse before reading/exporting any outcome details.
                tracked_count = sum(
                    o["disposition"] == "TRACKED_SIGNAL" for o in rows
                )
                require_disclosable(len(rows), tracked_count)
                ids = [o["forward_signal_id"] for o in rows if o["forward_signal_id"]]
                sigs = []
                evs = []
                for start in range(0, len(ids), 500):
                    batch = ids[start:start + 500]
                    sigs.extend(dict(x) for x in conn.execute(
                        select(signals).where(signals.c.forward_signal_id.in_(batch))
                    ).mappings())
                    evs.extend(dict(x) for x in conn.execute(
                        select(events).where(events.c.forward_signal_id.in_(batch))
                        .order_by(events.c.forward_signal_id, events.c.sequence)
                    ).mappings())
        return fold_forward(rows, sigs, evs, family=family, level=level,
                            reference_time=now, filters=filters,
                            breakdown_by=breakdown_by)
    except AnalyticsError:
        raise
    except Exception as exc:
        # No sensitive SQL exception, URL or persisted evidence in HTTP body.
        raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE") from exc
