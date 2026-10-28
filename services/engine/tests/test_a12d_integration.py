"""A12D: the published HTTP surface, driven against the **authentic**
sealed A10B5 report rather than a fixture.

A12B proved the aggregation functions. These proofs go one layer out: the
mounted router, the real artifact, and the exact response a client would
receive. The distinction matters because every claim A12 makes rests on
the artifact's identity, and a fixture can satisfy a pure function while
saying nothing about whether the deployed path reads the sealed file,
verifies it and refuses when it cannot.

The report lives outside the repository and is **never copied into it**:
these tests read it where the operator mounted it, read-only, and skip
with a named blocker when it is absent. A skip is reported as
`NOT_RUN`, never as a pass -- fixture coverage does not prove authentic
integration.

No provider request, no database write, no report regeneration.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.performance import router
from app.performance import historical as history

#: Where the accepted A10B5 artifact is mounted for this environment.
#: Overridable so a reviewer on another machine can point at their own
#: read-only copy without editing the test.
REPORT_PATH = Path(
    os.environ.get(
        "VSIGNAL_A10B5_REPORT_PATH",
        "/Users/viqahhh/VSignal-data/a10b5-production-v04/report.json",
    )
)

requires_sealed_report = pytest.mark.skipif(
    not REPORT_PATH.is_file(),
    reason=(
        "NOT_RUN: the accepted A10B5 report is not mounted at "
        f"{REPORT_PATH}. Authentic historical integration is unproven in "
        "this environment; fixture coverage does not substitute."
    ),
)


@pytest.fixture()
def client(monkeypatch) -> TestClient:
    """The analytics router, mounted exactly as an enabled process mounts it."""
    monkeypatch.setenv("VSIGNAL_A10B5_REPORT_PATH", str(REPORT_PATH))
    local = FastAPI()
    local.include_router(router)
    return TestClient(local)


@requires_sealed_report
def test_the_mounted_endpoint_serves_the_sealed_artifacts_own_identity(client):
    """The response's provenance is the artifact's, not a constant we chose.

    Both digests are recomputed from the bytes on disk and compared with
    what the endpoint published, so a swapped file cannot keep serving
    the accepted identity.
    """
    import hashlib
    import json

    contents = REPORT_PATH.read_bytes()
    file_digest = hashlib.sha256(contents).hexdigest()
    core = json.loads(contents)["core"]
    core_digest = hashlib.sha256(
        json.dumps(core, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()

    response = client.get(
        "/api/v1/performance/historical",
        params={"population": "risk-v0.3/TP1", "asset_class": "CRYPTO"},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["provenance"]["report_file_sha256"] == file_digest
    assert body["provenance"]["report_hash"] == core_digest
    # ...and those are the accepted identities, not merely self-consistent.
    assert file_digest == history.REPORT_FILE_SHA256
    assert core_digest == history.REPORT_CORE_SHA256
    assert len(contents) == history.REPORT_SIZE_BYTES


@requires_sealed_report
def test_the_published_window_and_policy_versions_come_from_the_artifact(client):
    """`[2022-01-01, 2025-01-01)` and the three versions are the report's."""
    import json

    core = json.loads(REPORT_PATH.read_bytes())["core"]
    body = client.get(
        "/api/v1/performance/historical",
        params={"population": "risk-v0.3/TP1", "asset_class": "CRYPTO"},
    ).json()

    assert body["evidence_class"] == "HISTORICAL_SIMULATED"
    assert body["window"] == {
        "start": "2022-01-01T00:00:00+00:00",
        "end": "2025-01-01T00:00:00+00:00",
    }
    assert body["window"]["start"] == core["evaluation_window_start"]
    assert body["window"]["end"] == core["evaluation_window_end"]
    for field in (
        "dataset_version",
        "aggregation_contract_version",
        "outcome_policy_version",
    ):
        assert body["provenance"][field] == core[field]


@requires_sealed_report
@pytest.mark.parametrize(
    "population,level_label",
    [
        ("risk-v0.3/TP1", "TP1"),
        ("risk-v0.3/TP2", "TP2"),
        ("risk-v0.3/TP3", "TP3"),
        ("CROSS_ASSET_PRIMARY_TARGET/PRIMARY", "PRIMARY"),
    ],
)
def test_each_target_population_publishes_the_reports_own_metrics(
    client, population, level_label
):
    """Every published rate equals the report's, to the last digit.

    The response may add transport metadata, but it may never restate a
    value: the endpoint's job is to carry A10's numbers, not to compute
    its own.
    """
    import json

    core = json.loads(REPORT_PATH.read_bytes())["core"]
    asset_class = "CRYPTO" if population.startswith("risk-v0.3/") else "FOREX"
    body = client.get(
        "/api/v1/performance/historical",
        params={"population": population, "asset_class": asset_class},
    ).json()

    published = core["target_breakdowns"]["asset_class"][asset_class][population]
    assert published["target_level"] == level_label
    for name in ("tp_vs_sl", "resolution_rate", "expired_rate", "ambiguous_rate"):
        assert body["metrics"][name]["value"] == published["metrics"][name]["value"]
        assert body["metrics"][name]["numerator"] == published["metrics"][name]["numerator"]
        assert body["metrics"][name]["denominator"] == published["metrics"][name][
            "denominator"
        ]
    assert body["target_counts"] == published["counts"]


@requires_sealed_report
def test_tp_vs_sl_is_never_published_without_its_resolution_rate(client):
    """§13.1's pairing, enforced on the wire and not only in the page.

    The response model already refuses a partial target group; this walks
    the real report's own dimensions to show the invariant holds for
    every published cell rather than for a chosen one.
    """
    for dimension in (
        "asset_class",
        "instrument",
        "timeframe",
        "trading_style",
        "requested_strategy",
        "direction",
        "year",
    ):
        body = client.get(
            "/api/v1/performance/historical",
            params={"population": "risk-v0.3/TP1", "dimension": dimension},
        ).json()
        assert body["breakdowns"], f"{dimension} published no rows"
        for row in body["breakdowns"]:
            metrics = row["metrics"]
            if "tp_vs_sl" in metrics:
                assert "resolution_rate" in metrics
                assert metrics["tp_vs_sl"]["sample_size"] == metrics["tp_vs_sl"][
                    "denominator"
                ]
            # A withheld value never carries a number, on any cell.
            for rate in metrics.values():
                assert rate["suppressed"] == (rate["value"] is None)


@requires_sealed_report
def test_an_unpublished_slice_is_refused_rather_than_assembled(client):
    """Only dimensions and keys the report actually publishes are served."""
    for params in (
        {"population": "risk-v0.3/TP4"},
        {"population": "risk-v0.3/TP1", "dimension": "instrument_and_year"},
        {"population": "risk-v0.3/TP1", "asset_class": "FOREX"},
        {"population": "CROSS_ASSET_PRIMARY_TARGET/PRIMARY", "asset_class": "CRYPTO"},
        {"population": "risk-v0.3/TP1", "dimension": "timeframe", "key": "M3"},
        # An asset-class filter may not be combined with another
        # dimension: that would be an intersection the report never
        # published.
        {"population": "risk-v0.3/TP1", "asset_class": "CRYPTO", "dimension": "year"},
    ):
        response = client.get("/api/v1/performance/historical", params=params)
        assert response.status_code == 400, params
        assert response.json()["detail"]["code"] == "INVALID_PERFORMANCE_FILTER"


@requires_sealed_report
def test_a_tampered_artifact_takes_the_surface_down_rather_than_serving_it(
    client, tmp_path, monkeypatch
):
    """One flipped byte is enough. Availability is not worth a wrong claim."""
    contents = bytearray(REPORT_PATH.read_bytes())
    # Flip a byte deep inside the payload, keeping the length identical so
    # only the digest can catch it.
    contents[len(contents) // 2] ^= 0x01
    tampered = tmp_path / "report.json"
    tampered.write_bytes(bytes(contents))
    assert tampered.stat().st_size == history.REPORT_SIZE_BYTES

    monkeypatch.setenv("VSIGNAL_A10B5_REPORT_PATH", str(tampered))
    response = client.get(
        "/api/v1/performance/historical",
        params={"population": "risk-v0.3/TP1", "asset_class": "CRYPTO"},
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "HISTORICAL_EVIDENCE_UNAVAILABLE"
    # The refusal names no path, byte offset or report content.
    assert str(tampered) not in response.text
    assert "report" not in response.json()["detail"]["message"]


def test_an_unmounted_report_refuses_without_naming_the_path(monkeypatch):
    """Runs everywhere: the absent-artifact path needs no artifact."""
    local = FastAPI()
    local.include_router(router)
    client = TestClient(local)
    monkeypatch.setenv(
        "VSIGNAL_A10B5_REPORT_PATH", "/nonexistent/a12d/report.json"
    )
    response = client.get(
        "/api/v1/performance/historical",
        params={"population": "risk-v0.3/TP1", "asset_class": "CRYPTO"},
    )
    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "HISTORICAL_EVIDENCE_UNAVAILABLE",
            "message": "performance evidence not available",
        }
    }
    assert "/nonexistent" not in response.text

    # An unset variable is the deployment default, and fails the same way.
    monkeypatch.delenv("VSIGNAL_A10B5_REPORT_PATH", raising=False)
    assert client.get(
        "/api/v1/performance/historical",
        params={"population": "risk-v0.3/TP1", "asset_class": "CRYPTO"},
    ).status_code == 503


def test_a_remote_url_is_not_accepted_as_a_report_path(monkeypatch):
    """The artifact is mounted, never fetched: no URL provisioning path."""
    local = FastAPI()
    local.include_router(router)
    client = TestClient(local)
    for value in (
        "https://example.test/report.json",
        "file:///tmp/report.json",
        "s3://bucket/report.json",
    ):
        monkeypatch.setenv("VSIGNAL_A10B5_REPORT_PATH", value)
        response = client.get(
            "/api/v1/performance/historical",
            params={"population": "risk-v0.3/TP1", "asset_class": "CRYPTO"},
        )
        assert response.status_code == 503
        assert response.json()["detail"]["code"] == "HISTORICAL_EVIDENCE_UNAVAILABLE"
