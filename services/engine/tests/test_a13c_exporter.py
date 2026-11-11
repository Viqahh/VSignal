"""Offline exporter boundaries, using only controlled non-real source fixtures."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.performance import historical
from app.performance.contracts import HistoricalAnalyticsResponse
from scripts import export_historical_release as exporter


def response():
    tp = SimpleNamespace(
        value="0.123456789012", numerator=1, denominator=8, sample_size=8,
        suppressed=False, suppression_reason=None, private_extra="excluded",
    )
    resolution = SimpleNamespace(
        value="0.250000000000", numerator=8, denominator=32, sample_size=32,
        suppressed=False, suppression_reason=None,
    )
    window = SimpleNamespace(
        start=historical.WINDOW_START, end=historical.WINDOW_END,
        model_dump=lambda: {"start": historical.WINDOW_START, "end": historical.WINDOW_END},
    )
    return SimpleNamespace(
        evidence_class="HISTORICAL_SIMULATED", population="risk-v0.3/TP1",
        asset_class="CRYPTO", window=window,
        provenance=SimpleNamespace(
            aggregation_contract_version="a10b5-full-replay-aggregation-v0.1",
            outcome_policy_version="historical-outcome-policy-v0.2",
        ),
        breakdowns=[SimpleNamespace(
            key="CRYPTO", metrics=SimpleNamespace(tp_vs_sl=tp, resolution_rate=resolution),
            warnings=["LOW_SAMPLE", "COVERAGE_FUNNEL_NOTE"], private_count=999,
        )],
        private_payload="excluded",
    )


@pytest.fixture
def sealed_fixture(tmp_path, monkeypatch):
    core = {
        "evidence_class": "HISTORICAL_SIMULATED",
        "evaluation_window_start": historical.WINDOW_START,
        "evaluation_window_end": historical.WINDOW_END,
        "reconciliation": {"all_hold": True},
    }
    core_bytes = json.dumps(core, separators=(",", ":"), sort_keys=True).encode()
    core_hash = hashlib.sha256(core_bytes).hexdigest()
    raw = json.dumps({"status": "COMPLETE", "core": core, "report_hash": core_hash}).encode()
    source = tmp_path / "source.json"
    source.write_bytes(raw)
    file_hash = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(historical, "REPORT_SIZE_BYTES", len(raw))
    monkeypatch.setattr(historical, "REPORT_FILE_SHA256", file_hash)
    monkeypatch.setattr(historical, "REPORT_CORE_SHA256", core_hash)
    monkeypatch.setattr(exporter, "REPORT_FILE_SHA256", file_hash)
    monkeypatch.setattr(exporter, "REPORT_CORE_SHA256", core_hash)
    monkeypatch.setattr(exporter, "historical_slice", lambda *_args, **_kwargs: response())
    output = tmp_path / "private"
    output.mkdir(mode=0o700)
    return source, output


def export(monkeypatch, source: Path, output: Path) -> int:
    monkeypatch.setattr(
        sys, "argv", ["export", "--report", str(source), "--output-dir", str(output)]
    )
    return exporter.main()


def test_exact_projection_and_excluded_fields(monkeypatch):
    row = response()
    monkeypatch.setattr(exporter, "historical_slice", lambda *_args, **_kwargs: row)
    artifact = exporter.project({})
    assert artifact["metrics"]["tp_vs_sl"] == {
        "value": "0.123456789012", "numerator": 1, "denominator": 8, "sample_size": 8,
        "suppressed": False, "suppression_reason": None,
    }
    assert artifact["metrics"]["resolution_rate"]["value"] == "0.250000000000"
    assert artifact["metrics"]["resolution_rate"]["sample_size"] == 32
    assert artifact["warnings"] == ["LOW_SAMPLE"]
    assert set(artifact) == {
        "schema_version", "release_id", "evidence_class", "population", "asset_class",
        "window", "provenance", "metrics", "warnings",
    }
    assert "private_extra" not in str(artifact) and "private_count" not in str(artifact)


@pytest.mark.parametrize("change", ["population", "window", "warning"])
def test_wrong_cell_or_unexpected_warning_is_refused(monkeypatch, change):
    row = response()
    if change == "population":
        row.population = "risk-v0.3/TP2"
    elif change == "window":
        row.window.end = "2026-01-01T00:00:00+00:00"
    else:
        row.breakdowns[0].warnings.append("UNEXPECTED")
    monkeypatch.setattr(exporter, "historical_slice", lambda *_args, **_kwargs: row)
    with pytest.raises(ValueError):
        exporter.project({})


@pytest.mark.parametrize("change", ["missing", "corrupt", "file_hash", "core_hash", "contract"])
def test_invalid_sealed_source_writes_nothing(sealed_fixture, monkeypatch, capsys, change):
    source, output = sealed_fixture
    if change == "missing":
        source.unlink()
    elif change == "corrupt":
        source.write_bytes(b"{broken")
        monkeypatch.setattr(historical, "REPORT_SIZE_BYTES", len(b"{broken"))
        broken_hash = hashlib.sha256(b"{broken").hexdigest()
        monkeypatch.setattr(historical, "REPORT_FILE_SHA256", broken_hash)
    elif change == "file_hash":
        source.write_bytes(source.read_bytes() + b" ")
        monkeypatch.setattr(historical, "REPORT_SIZE_BYTES", source.stat().st_size)
    elif change == "core_hash":
        monkeypatch.setattr(historical, "REPORT_CORE_SHA256", "0" * 64)
    else:
        payload = json.loads(source.read_bytes())
        payload["status"] = "INCOMPLETE"
        raw = json.dumps(payload).encode()
        source.write_bytes(raw)
        monkeypatch.setattr(historical, "REPORT_SIZE_BYTES", len(raw))
        monkeypatch.setattr(historical, "REPORT_FILE_SHA256", hashlib.sha256(raw).hexdigest())
    assert export(monkeypatch, source, output) == 1
    assert list(output.iterdir()) == []
    assert capsys.readouterr().out == "BLOCKED historical release export\n"


def test_success_and_immutable_overwrite(sealed_fixture, monkeypatch, capsys):
    source, output = sealed_fixture
    assert export(monkeypatch, source, output) == 0
    artifact = output / exporter.ARTIFACT_NAME
    manifest = output / exporter.MANIFEST_NAME
    before = artifact.read_bytes(), manifest.read_bytes()
    assert hashlib.sha256(before[0]).hexdigest() == json.loads(before[1])["artifact_sha256"]
    assert exporter.project({}) == json.loads(before[0])
    assert export(monkeypatch, source, output) == 1
    assert (artifact.read_bytes(), manifest.read_bytes()) == before
    assert "BLOCKED" in capsys.readouterr().out


@pytest.mark.parametrize("failed_write", [1, 2])
def test_incomplete_write_leaves_no_artifact(sealed_fixture, monkeypatch, failed_write):
    source, output = sealed_fixture
    real_fsync = exporter.os.fsync
    calls = 0

    def fail_fsync(fd):
        nonlocal calls
        calls += 1
        if calls == failed_write:
            raise OSError("injected write failure")
        return real_fsync(fd)

    monkeypatch.setattr(exporter.os, "fsync", fail_fsync)
    assert export(monkeypatch, source, output) == 1
    assert list(output.iterdir()) == []


@pytest.mark.parametrize("location", ["repository", "world_readable"])
def test_private_output_location_required(sealed_fixture, monkeypatch, location):
    source, output = sealed_fixture
    if location == "repository":
        monkeypatch.setattr(exporter, "REPO_ROOT", output.parent)
    else:
        output.chmod(0o755)
    assert export(monkeypatch, source, output) == 1
    assert list(output.iterdir()) == []


def interactive_response(population: str, dimension: str):
    rate = {
        "value": "0.123456789012", "numerator": 1, "denominator": 8,
        "sample_size": 8, "suppressed": False,
        "suppression_reason": None, "min_required": None,
    }
    return HistoricalAnalyticsResponse.model_validate({
        "evidence_class": "HISTORICAL_SIMULATED",
        "population": population, "dimension": dimension, "asset_class": None,
        "window": {"start": historical.WINDOW_START, "end": historical.WINDOW_END},
        "provenance": {
            "report_hash": exporter.REPORT_CORE_SHA256,
            "report_file_sha256": exporter.REPORT_FILE_SHA256,
            "dataset_version": "fixture-only",
            "aggregation_contract_version": "a10b5-full-replay-aggregation-v0.1",
            "outcome_policy_version": "historical-outcome-policy-v0.2",
        },
        "metrics": None, "context_counts": None,
        "candidate_counts": None, "target_counts": None,
        "breakdowns": [{
            "key": "FIXTURE", "metrics": {
                "signal_coverage": rate if dimension == "instrument" else None,
                **{name: rate for name in (
                    "tp_vs_sl", "resolution_rate", "expired_rate", "ambiguous_rate",
                )},
            },
            "candidate_counts": {"private_extra": 99},
            "target_counts": {
                "tp_hit": 1, "sl_hit": 1, "expired": 1, "ambiguous": 1,
                "insufficient_data": 0, "open": 0,
            },
            "warnings": ["LOW_SAMPLE"],
        }],
        "warnings": ["LOW_SAMPLE"],
    })


def test_interactive_exact_eight_slices_and_private_manifest(sealed_fixture, monkeypatch):
    source, output = sealed_fixture
    monkeypatch.setattr(
        exporter, "historical_slice",
        lambda _core, *, population, dimension: interactive_response(population, dimension),
    )
    monkeypatch.setattr(sys, "argv", [
        "export", "--report", str(source), "--output-dir", str(output), "--interactive",
    ])
    assert exporter.main() == 0
    artifact = json.loads((output / exporter.INTERACTIVE_ARTIFACT_NAME).read_bytes())
    manifest = json.loads((output / exporter.INTERACTIVE_MANIFEST_NAME).read_bytes())
    assert len(artifact["slices"]) == 8
    assert [
        (item["population"], item["dimension"]) for item in artifact["slices"]
    ] == list(exporter.INTERACTIVE_SLICES)
    assert all(
        item["breakdowns"][0]["metrics"]["tp_vs_sl"]["value"] == "0.123456789012"
        for item in artifact["slices"]
    )
    assert all(item["breakdowns"][0]["candidate_counts"] is None for item in artifact["slices"])
    assert manifest["status"] == "ENGINEERING_PREVIEW"
    assert len(manifest["cells"]) == 8
    assert manifest["artifact_sha256"] == hashlib.sha256(
        (output / exporter.INTERACTIVE_ARTIFACT_NAME).read_bytes()
    ).hexdigest()
    assert exporter.main() == 1  # immutable overwrite refusal


def test_interactive_wrong_slice_refused(monkeypatch):
    monkeypatch.setattr(
        exporter, "historical_slice",
        lambda _core, *, population, dimension: interactive_response("wrong-population", dimension),
    )
    with pytest.raises(ValueError):
        exporter.project_interactive({})
