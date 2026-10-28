"""Forward analytics from immutable opportunities, signals and event replay.

This module never reads A10 evidence. Access stays restricted by app.main's
startup router gate, and every aggregate has an independent disclosure floor.
"""
from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.forward_tracking.domain import ForwardTargetState
from app.forward_tracking.models import ForwardOutcomeEvent, ForwardSignal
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


def _target_states(signal: dict[str, Any], stream: list[dict[str, Any]], now: datetime):
    """Validate persisted facts with the accepted A11 models and resolver."""
    return rebuild(
        ForwardSignal.model_validate(signal),
        [ForwardOutcomeEvent.model_validate(e) for e in stream],
        reference_time=now,
    ).target_states


def fold_forward(
    opportunities_rows: list[dict[str, Any]],
    signal_rows: list[dict[str, Any]],
    event_rows: list[dict[str, Any]],
    *,
    family: str,
    level: str,
    reference_time: datetime,
    filters: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Pure fold, enabling safe numerical tests without a database.

    Do not return sub-floor counts. Never treat event counts as outcome counts.
    """
    if family not in TARGETS or level not in TARGETS[family]:
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    filters = filters or {}
    if set(filters) - ALLOWED_DIMENSIONS or any(not isinstance(v, str) for v in filters.values()):
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    if reference_time.utcoffset() != UTC.utcoffset(reference_time):
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    rows = [
        o for o in opportunities_rows
        if (o["asset_family"] == "CRYPTO" if family == "CRYPTO"
            else o["asset_family"] != "CRYPTO")
        and all(o.get(k) == v for k, v in filters.items())
    ]
    # Each opportunity is a single accepted slot, never an HTTP request.
    ids = [o["forward_opportunity_id"] for o in rows]
    if len(ids) != len(set(ids)):
        raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
    tracked = [o for o in rows if o["disposition"] == "TRACKED_SIGNAL"]
    require_disclosable(len(rows), len(tracked))
    signal_map = {s["forward_signal_id"]: s for s in signal_rows}
    streams: dict[str, list[dict[str, Any]]] = {}
    for e in event_rows:
        streams.setdefault(e["forward_signal_id"], []).append(e)
    counts: Counter[str] = Counter()
    states: Counter[str] = Counter()
    providers: set[str] = set()
    for o in tracked:
        sid = o.get("forward_signal_id")
        signal = signal_map.get(sid)
        if signal is None:
            raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
        # Do not let cross-family or nonmatching joins contaminate the slice.
        if any(o.get(k) != signal.get(k) for k in ("asset_family", "instrument", "timeframe")):
            raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
        reconstructed = _target_states(
            signal,
            sorted(streams.get(sid, []), key=lambda e: e["sequence"]),
            reference_time,
        )
        if level not in reconstructed:
            raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
        state = reconstructed[level]
        states[state.value if isinstance(state, ForwardTargetState) else str(state)] += 1
        providers.add(signal["source_provider"])
    # The population above is a read-only snapshot; each counted target
    # belongs to exactly one tracked signal. No global target averaging.
    counts.update({
        k: states.get(v, 0) for k, v in {
            "tp_hit": "TP_HIT", "sl_hit": "SL_HIT", "expired": "EXPIRED",
            "ambiguous": "AMBIGUOUS", "insufficient_data": "INSUFFICIENT_DATA",
            "open": "OPEN",
        }.items()
    })
    settled = counts["tp_hit"] + counts["sl_hit"] + counts["expired"] + counts["ambiguous"]
    resolved = counts["tp_hit"] + counts["sl_hit"]
    return {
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
            "policy": "forward-outcome-policy-v0.1",
            "identity": "forward-opportunity-v0.1",
            "providers": sorted(providers),
        },
        "metrics": {
            "signal_coverage": rate(len(tracked), len(rows), "candidates"),
            **target_metrics(counts),
        },
        "context_counts": {
            "open": counts["open"], "expired": counts["expired"],
            "ambiguous": counts["ambiguous"], "insufficient_data": counts["insufficient_data"],
            "resolved": resolved, "settled": settled,
        },
        "warnings": (
            ["FORWARD_RATE_SUPPRESSED"] if resolved < 30 or settled < 30
            else []
        ),
    }


def forward_slice(
    *, family: str, level: str, filters: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Read-only SQL snapshot; no changes, provider requests or migrations."""
    if family not in TARGETS or level not in TARGETS[family]:
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    filters = filters or {}
    if set(filters) - ALLOWED_DIMENSIONS:
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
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
                where.extend(getattr(opportunities.c, k) == v for k, v in filters.items())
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
                sigs = [dict(x) for x in conn.execute(
                    select(signals).where(signals.c.forward_signal_id.in_(ids))
                ).mappings()]
                evs = [dict(x) for x in conn.execute(
                    select(events).where(events.c.forward_signal_id.in_(ids))
                    .order_by(events.c.forward_signal_id, events.c.sequence)
                ).mappings()]
        return fold_forward(rows, sigs, evs, family=family, level=level,
                            reference_time=now, filters=filters)
    except AnalyticsError:
        raise
    except Exception as exc:
        # No sensitive SQL exception, URL or persisted evidence in HTTP body.
        raise AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE") from exc
