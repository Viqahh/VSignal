"""Read the *actual* sealed A10B5 report; never reconstruct historical results.

No provider network call, local developer path fallback, synthetic report,
or markdown-excerpt substitution. A mismatch makes the surface unavailable.
"""

from __future__ import annotations

import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

from .contracts import HistoricalAnalyticsResponse
from .rates import AnalyticsError

REPORT_FILE_SHA256 = "6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c"
REPORT_CORE_SHA256 = "bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973"
REPORT_SIZE_BYTES = 7_372_048
WINDOW_START = "2022-01-01T00:00:00+00:00"
WINDOW_END = "2025-01-01T00:00:00+00:00"
POPULATIONS = {
    "risk-v0.3/TP1": "CRYPTO",
    "risk-v0.3/TP2": "CRYPTO",
    "risk-v0.3/TP3": "CRYPTO",
    "CROSS_ASSET_PRIMARY_TARGET/PRIMARY": "CROSS_ASSET",
}
CROSS_ASSET_CLASSES = frozenset({"FOREX", "METAL", "ENERGY", "INDEX"})
DIMENSIONS = frozenset({
    "asset_class", "instrument", "timeframe", "trading_style",
    "requested_strategy", "selected_strategy", "direction", "year",
})
ORDERED_VALUES = {"timeframe": ("M1", "M5", "M15", "M30", "H1", "H4", "D1")}
WARNING_ORDER = (
    "LOW_SAMPLE", "INSUFFICIENT_RESOLUTION", "BY_DESIGN_ZERO_ELIGIBLE",
    "COVERAGE_FUNNEL_NOTE",
)


def verified_report(path: str | None = None) -> dict[str, Any]:
    """Dual-hash verify *on every load*. Cannot be redirected by a request."""
    path = path if path is not None else os.environ.get("VSIGNAL_A10B5_REPORT_PATH")
    if not path:
        raise AnalyticsError("HISTORICAL_EVIDENCE_UNAVAILABLE")
    # URL provisioning is deliberately not silently supported as a path.
    # The operator must mount the immutable object at a local read-only path.
    if "://" in path:
        raise AnalyticsError("HISTORICAL_EVIDENCE_UNAVAILABLE")
    try:
        contents = Path(path).read_bytes()
        if len(contents) != REPORT_SIZE_BYTES:
            raise ValueError("sealed report byte length mismatch")
        if hashlib.sha256(contents).hexdigest() != REPORT_FILE_SHA256:
            raise ValueError("sealed report file hash mismatch")
        payload = json.loads(contents)
        if not isinstance(payload, dict) or set(payload) != {
            "status", "core", "report_hash"
        }:
            raise ValueError("unexpected report shape")
        core = payload["core"]
        if not isinstance(core, dict):
            raise ValueError("invalid report core")
        digest = hashlib.sha256(
            json.dumps(core, separators=(",", ":"), sort_keys=True).encode()
        ).hexdigest()
        if (
            payload["status"] != "COMPLETE"
            or payload["report_hash"] != REPORT_CORE_SHA256
            or digest != REPORT_CORE_SHA256
            or core.get("evidence_class") != "HISTORICAL_SIMULATED"
            or core.get("evaluation_window_start") != WINDOW_START
            or core.get("evaluation_window_end") != WINDOW_END
            or core.get("reconciliation", {}).get("all_hold") is not True
        ):
            raise ValueError("sealed report identity/contract mismatch")
        return core
    except (OSError, UnicodeError, ValueError, TypeError, AttributeError) as exc:
        raise AnalyticsError("HISTORICAL_EVIDENCE_UNAVAILABLE") from exc


def historical_slice(
    core: dict[str, Any], *, population: str, dimension: str = "asset_class",
    key: str | None = None,
) -> HistoricalAnalyticsResponse:
    """Expose one published A10 dimension at a time; never infer intersections."""
    family = POPULATIONS.get(population)
    if family is None or dimension not in DIMENSIONS:
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    if dimension == "asset_class" and key is not None and (
        (family == "CRYPTO" and key != "CRYPTO")
        or (family == "CROSS_ASSET" and key not in CROSS_ASSET_CLASSES)
    ):
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    try:
        candidates = core["breakdowns"][dimension]
        targets = core["target_breakdowns"][dimension]
        news = (
            {"NEWS"} if family == "CRYPTO"
            and dimension in {"requested_strategy", "selected_strategy"}
            and "NEWS" in candidates else set()
        )
        if key is not None and population not in targets.get(key, {}) and key not in news:
            raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
        keys = [key] if key is not None else [
            value for value, groups in targets.items() if population in groups
        ]
        if key is None:
            keys.extend(sorted(news - set(keys)))
        order = ORDERED_VALUES.get(dimension)
        keys.sort(key=lambda value: (
            order.index(value) if order and value in order else len(order or ()), value
        ))
        rows = []
        for value in keys:
            target = targets.get(value, {}).get(population)
            if target is not None and (
                target["target_policy"] + "/" + target["target_level"] != population
            ):
                raise ValueError("target policy mismatch")
            # Coverage's candidate denominator mixes families on shared
            # dimensions. Only an asset class or instrument isolates it.
            candidate = (
                candidates.get(value)
                if dimension in {"asset_class", "instrument"} or value in news else None
            )
            if target is None and (
                value not in news or candidate["counts"]["outcome_eligible"] != 0
                or candidate["counts"]["historical_news_unsupported"]
                != candidate["counts"]["total_candidate_opportunities"]
            ):
                raise ValueError("candidate-only historical cell is not accepted NEWS")
            metrics = {
                "signal_coverage": _published_rate(candidate["metrics"]["signal_coverage"])
                if candidate is not None else None,
            }
            if target is not None:
                metrics.update({
                    name: _published_rate(target["metrics"][name]) for name in (
                        "tp_vs_sl", "resolution_rate", "expired_rate", "ambiguous_rate"
                    )
                })
            rows.append({
                "key": value,
                "metrics": metrics,
                "candidate_counts": candidate["counts"] if candidate else None,
                "target_counts": target["counts"] if target else None,
                "warnings": _warnings(metrics, value, dimension, population),
            })
        selected = rows[0] if key is not None else None
        return HistoricalAnalyticsResponse.model_validate({
            "evidence_class": "HISTORICAL_SIMULATED",
            "population": population,
            "dimension": dimension,
            "asset_class": key if dimension == "asset_class" else None,
            "window": {"start": WINDOW_START, "end": WINDOW_END},
            "provenance": {
                "report_hash": REPORT_CORE_SHA256,
                "report_file_sha256": REPORT_FILE_SHA256,
                "dataset_version": core["dataset_version"],
                "aggregation_contract_version": core["aggregation_contract_version"],
                "outcome_policy_version": core["outcome_policy_version"],
            },
            "metrics": selected["metrics"] if selected else None,
            "context_counts": {
                name: selected["target_counts"][name]
                for name in ("expired", "ambiguous", "insufficient_data", "open")
            } if selected and selected["target_counts"] else None,
            "candidate_counts": selected["candidate_counts"] if selected else None,
            "target_counts": selected["target_counts"] if selected else None,
            "breakdowns": rows,
            "warnings": selected["warnings"] if selected else [
                warning for warning in WARNING_ORDER
                if any(warning in row["warnings"] for row in rows)
            ],
        })
    except AnalyticsError:
        raise
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise AnalyticsError("HISTORICAL_EVIDENCE_UNAVAILABLE") from exc


def _published_rate(source: dict[str, Any]) -> dict[str, Any]:
    """Keep A10's published value; add only transport suppression metadata."""
    missing = source["value"] is None
    return {
        **source,
        "suppressed": missing,
        "suppression_reason": "ZERO_DENOMINATOR" if missing else None,
        "min_required": None,
    }


def _warnings(metrics: dict, key: str, dimension: str, population: str) -> list[str]:
    warnings = []
    if metrics.get("tp_vs_sl") and metrics["tp_vs_sl"]["denominator"] < 10_000:
        warnings.append("LOW_SAMPLE")
    res = metrics.get("resolution_rate", {}).get("value")
    if res is not None and Decimal(res) < Decimal("0.9"):
        warnings.append("INSUFFICIENT_RESOLUTION")
    if key == "NEWS" and dimension in {"requested_strategy", "selected_strategy"}:
        warnings.append("BY_DESIGN_ZERO_ELIGIBLE")
    if population.startswith("risk-v0.3/") and metrics["signal_coverage"] is not None:
        warnings.append("COVERAGE_FUNNEL_NOTE")
    return warnings
