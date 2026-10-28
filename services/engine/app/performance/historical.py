"""Read the *actual* sealed A10B5 report; never reconstruct historical results.

No provider network call, local developer path fallback, synthetic report,
or markdown-excerpt substitution. A mismatch makes the surface unavailable.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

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


def historical_slice(core: dict[str, Any], *, population: str, asset_class: str) -> dict:
    """Only published A10 counters/rates, for an explicit family and target.

    We intentionally scope v0.1 to asset_class groups. Cross-family global
    candidate coverage and arbitrary intersection of breakdowns would need
    unrecorded intersections and silently invent denominators.
    """
    family = POPULATIONS.get(population)
    if family is None:
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    if family == "CRYPTO" and asset_class != "CRYPTO":
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    if family == "CROSS_ASSET" and asset_class not in CROSS_ASSET_CLASSES:
        raise AnalyticsError("INVALID_PERFORMANCE_FILTER", 400)
    try:
        candidate = core["breakdowns"]["asset_class"][asset_class]
        target = core["target_breakdowns"]["asset_class"][asset_class][population]
        if target["target_policy"] + "/" + target["target_level"] != population:
            raise ValueError("target policy mismatch")
        metrics = {
            "signal_coverage": candidate["metrics"]["signal_coverage"],
            "tp_vs_sl": target["metrics"]["tp_vs_sl"],
            "resolution_rate": target["metrics"]["resolution_rate"],
            "expired_rate": target["metrics"]["expired_rate"],
            "ambiguous_rate": target["metrics"]["ambiguous_rate"],
        }
        # Published counts and published rates only; no recomputation.
        return {
            "evidence_class": "HISTORICAL_SIMULATED",
            "population": population,
            "asset_class": asset_class,
            "window": {"start": WINDOW_START, "end": WINDOW_END},
            "provenance": {
                "report_hash": REPORT_CORE_SHA256,
                "report_file_sha256": REPORT_FILE_SHA256,
                "dataset_version": core["dataset_version"],
                "aggregation_contract_version": core["aggregation_contract_version"],
                "outcome_policy_version": core["outcome_policy_version"],
            },
            "metrics": metrics,
            "context_counts": {
                key: target["counts"][key]
                for key in ("expired", "ambiguous", "insufficient_data", "open")
            },
            "warnings": _warnings(metrics, asset_class, population),
            "candidate_counts": candidate["counts"],
            "target_counts": target["counts"],
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise AnalyticsError("HISTORICAL_EVIDENCE_UNAVAILABLE") from exc


def _warnings(metrics: dict, asset_class: str, population: str) -> list[str]:
    warnings = []
    if metrics["tp_vs_sl"]["denominator"] < 10_000:
        warnings.append("LOW_SAMPLE")
    res = metrics["resolution_rate"]["value"]
    if res is not None and float(res) < 0.9:
        warnings.append("INSUFFICIENT_RESOLUTION")
    if asset_class == "CRYPTO":
        warnings.append("COVERAGE_FUNNEL_NOTE")
    if population.startswith("CROSS_ASSET") and asset_class == "INDEX":
        warnings.append("LOW_SAMPLE_CONTEXT")
    return warnings
