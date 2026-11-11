"""Export a private A13C engineering preview from the verified A10B5 report."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from pathlib import Path

from app.performance.historical import (
    REPORT_CORE_SHA256,
    REPORT_FILE_SHA256,
    WINDOW_END,
    WINDOW_START,
    historical_slice,
    verified_report,
)

RELEASE_ID = "a10b5-crypto-tp1-2022-2024-v1"
ARTIFACT_NAME = "historical-release-v1.json"
MANIFEST_NAME = "preview-manifest-v1.json"
INTERACTIVE_ARTIFACT_NAME = "historical-interactive-v2.json"
INTERACTIVE_MANIFEST_NAME = "preview-interactive-manifest-v2.json"
INTERACTIVE_RELEASE_ID = "a10b5-historical-interactive-2022-2024-v2"
INTERACTIVE_SLICES = tuple(
    (population, dimension)
    for population in (
        "risk-v0.3/TP1", "risk-v0.3/TP2", "risk-v0.3/TP3",
        "CROSS_ASSET_PRIMARY_TARGET/PRIMARY",
    )
    for dimension in ("instrument", "timeframe")
)
REPO_ROOT = Path(__file__).resolve().parents[3]


def canonical_bytes(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def project(core: dict) -> dict:
    response = historical_slice(
        core, population="risk-v0.3/TP1", dimension="asset_class", key="CRYPTO"
    )
    if (
        response.evidence_class != "HISTORICAL_SIMULATED"
        or response.population != "risk-v0.3/TP1"
        or response.asset_class != "CRYPTO"
        or response.window.start != WINDOW_START
        or response.window.end != WINDOW_END
        or response.provenance.aggregation_contract_version
        != "a10b5-full-replay-aggregation-v0.1"
        or response.provenance.outcome_policy_version
        != "historical-outcome-policy-v0.2"
    ):
        raise ValueError("unexpected historical release identity")
    if len(response.breakdowns) != 1 or response.breakdowns[0].key != "CRYPTO":
        raise ValueError("unexpected historical cell")
    row = response.breakdowns[0]
    if set(row.warnings) - {
        "LOW_SAMPLE", "INSUFFICIENT_RESOLUTION", "COVERAGE_FUNNEL_NOTE"
    }:
        raise ValueError("unexpected historical warning")
    metrics = row.metrics
    if metrics.tp_vs_sl is None or metrics.resolution_rate is None:
        raise ValueError("paired historical rates unavailable")

    def rate_payload(rate):
        return {
            name: getattr(rate, name)
            for name in (
                "value", "numerator", "denominator", "sample_size",
                "suppressed", "suppression_reason",
            )
        }

    return {
        "schema_version": "a13c-historical-release-v1",
        "release_id": RELEASE_ID,
        "evidence_class": "HISTORICAL_SIMULATED",
        "population": response.population,
        "asset_class": "CRYPTO",
        "window": response.window.model_dump(),
        "provenance": {
            "aggregation_contract_version": response.provenance.aggregation_contract_version,
            "outcome_policy_version": response.provenance.outcome_policy_version,
        },
        "metrics": {
            "tp_vs_sl": rate_payload(metrics.tp_vs_sl),
            "resolution_rate": rate_payload(metrics.resolution_rate),
        },
        # Coverage is excluded from this release, so its funnel note is too.
        "warnings": [
            warning for warning in row.warnings
            if warning != "COVERAGE_FUNNEL_NOTE"
        ],
    }


def project_interactive(core: dict) -> dict:
    """Copy only the eight A12-published slices needed by the private UI."""
    slices = []
    for population, dimension in INTERACTIVE_SLICES:
        response = historical_slice(core, population=population, dimension=dimension)
        if (
            response.evidence_class != "HISTORICAL_SIMULATED"
            or response.population != population or response.dimension != dimension
            or response.window.start != WINDOW_START or response.window.end != WINDOW_END
            or response.provenance.report_file_sha256 != REPORT_FILE_SHA256
            or response.provenance.report_hash != REPORT_CORE_SHA256
            or response.provenance.aggregation_contract_version
            != "a10b5-full-replay-aggregation-v0.1"
            or response.provenance.outcome_policy_version
            != "historical-outcome-policy-v0.2"
            or not response.breakdowns
        ):
            raise ValueError("unexpected interactive historical identity")
        keys = [row.key for row in response.breakdowns]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate historical cell")
        slices.append({
            "evidence_class": response.evidence_class,
            "population": population,
            "dimension": dimension,
            "asset_class": None,
            "window": response.window.model_dump(),
            "provenance": response.provenance.model_dump(),
            "metrics": None,
            "context_counts": None,
            "candidate_counts": None,
            "target_counts": None,
            "breakdowns": [{
                "key": row.key,
                "metrics": {
                    name: getattr(row.metrics, name).model_dump()
                    for name in (
                        "signal_coverage", "tp_vs_sl", "resolution_rate",
                        "expired_rate", "ambiguous_rate",
                    ) if getattr(row.metrics, name) is not None
                },
                "candidate_counts": None,
                "target_counts": row.target_counts,
                "warnings": row.warnings,
            } for row in response.breakdowns],
            "warnings": response.warnings,
        })
    return {
        "schema_version": "a13c-historical-interactive-v2",
        "release_id": INTERACTIVE_RELEASE_ID,
        "slices": slices,
    }


def write_new(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        path.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument(
        "--interactive", action="store_true",
        help="export the finite private instrument/timeframe preview",
    )
    args = parser.parse_args()
    try:
        output_dir = Path(args.output_dir).resolve(strict=True)
        info = output_dir.stat()
        if (
            not output_dir.is_dir()
            or output_dir.is_relative_to(REPO_ROOT)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) & 0o077
        ):
            raise ValueError("private output directory required")
        artifact_name = INTERACTIVE_ARTIFACT_NAME if args.interactive else ARTIFACT_NAME
        manifest_name = INTERACTIVE_MANIFEST_NAME if args.interactive else MANIFEST_NAME
        artifact_path = output_dir / artifact_name
        manifest_path = output_dir / manifest_name
        if artifact_path.exists() or manifest_path.exists():
            raise ValueError("release already exists")
        projector = project_interactive if args.interactive else project
        projected = projector(verified_report(args.report))
        artifact = canonical_bytes(projected)
        artifact_sha = hashlib.sha256(artifact).hexdigest()
        manifest_data = {
            "schema_version": (
                "a13c-interactive-preview-manifest-v2" if args.interactive
                else "a13c-local-preview-manifest-v1"
            ),
            "status": "ENGINEERING_PREVIEW",
            "artifact_sha256": artifact_sha,
            "source_file_sha256": REPORT_FILE_SHA256,
            "source_core_sha256": REPORT_CORE_SHA256,
        }
        if args.interactive:
            manifest_data["cells"] = [
                {
                    "population": slice_["population"],
                    "dimension": slice_["dimension"], "key": row["key"],
                }
                for slice_ in projected["slices"] for row in slice_["breakdowns"]
            ]
        manifest = canonical_bytes(manifest_data)
        write_new(artifact_path, artifact)
        try:
            write_new(manifest_path, manifest)
        except Exception:
            artifact_path.unlink()
            raise
    except Exception:
        print("BLOCKED historical release export")
        return 1
    print("PASS private preview artifact and manifest written; SHA-256 verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
