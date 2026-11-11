"""Export one private A13C engineering preview from the verified A10B5 report."""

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
        artifact_path = output_dir / ARTIFACT_NAME
        manifest_path = output_dir / MANIFEST_NAME
        if artifact_path.exists() or manifest_path.exists():
            raise ValueError("release already exists")
        artifact = canonical_bytes(project(verified_report(args.report)))
        artifact_sha = hashlib.sha256(artifact).hexdigest()
        manifest = canonical_bytes({
            "schema_version": "a13c-local-preview-manifest-v1",
            "status": "ENGINEERING_PREVIEW",
            "artifact_sha256": artifact_sha,
            "source_file_sha256": REPORT_FILE_SHA256,
            "source_core_sha256": REPORT_CORE_SHA256,
        })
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
