"""A10B5 operator CLI: the production surface must fail closed.

Offline and provider-free -- the script is imported by path and driven
through ``main()`` with fixture roots. What is proved is the *gating*: that
production verification cannot be run without the evidence it is supposed to
re-check, and that the sanitized surface reports a blocker instead of a
traceback.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ENGINE_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ENGINE_ROOT / "scripts" / "replay_a10b5_full.py"


def load_cli():
    spec = importlib.util.spec_from_file_location("a10b5_operator", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["a10b5_operator"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _invoke(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    cli = load_cli()
    monkeypatch.setattr(sys, "argv", ["replay_a10b5_full.py", *argv])
    return cli.main()


def test_verify_without_observations_is_blocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    report = tmp_path / "report.json"
    report.write_text("{}")
    code = _invoke(
        monkeypatch,
        "verify",
        "--report",
        str(report),
        "--checkpoints",
        str(tmp_path / "cp"),
    )
    assert code == 1
    assert "requires --observations" in capsys.readouterr().out


def test_verify_without_checkpoints_is_blocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    report = tmp_path / "report.json"
    report.write_text("{}")
    code = _invoke(
        monkeypatch,
        "verify",
        "--report",
        str(report),
        "--observations",
        str(tmp_path / "obs"),
    )
    assert code == 1
    assert "requires --checkpoints" in capsys.readouterr().out


def test_verify_without_a_report_is_blocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    code = _invoke(
        monkeypatch,
        "verify",
        "--observations",
        str(tmp_path / "obs"),
        "--checkpoints",
        str(tmp_path / "cp"),
    )
    assert code == 1
    assert "requires --report" in capsys.readouterr().out


def test_verify_with_every_evidence_root_reaches_real_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Past the gate: the failure is now about the report, not the arguments."""
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"status": "REHEARSAL", "core": {}, "report_hash": "x"}))
    code = _invoke(
        monkeypatch,
        "verify",
        "--report",
        str(report),
        "--observations",
        str(tmp_path / "obs"),
        "--checkpoints",
        str(tmp_path / "cp"),
    )
    assert code == 1
    out = capsys.readouterr().out
    assert "requires --" not in out
    assert "REHEARSAL" in out


def test_a_tampered_report_is_still_rejected_with_every_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps({"status": "COMPLETE", "core": {"a": 1}, "report_hash": "0" * 64})
    )
    code = _invoke(
        monkeypatch,
        "verify",
        "--report",
        str(report),
        "--observations",
        str(tmp_path / "obs"),
        "--checkpoints",
        str(tmp_path / "cp"),
    )
    assert code == 1
    assert "hash does not match" in capsys.readouterr().out


def test_preflight_still_requires_the_crypto_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    code = _invoke(monkeypatch, "preflight", "--root", str(tmp_path))
    assert code == 1
    assert "--crypto-root" in capsys.readouterr().out


def test_the_run_command_requires_every_production_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    code = _invoke(monkeypatch, "run", "--root", str(tmp_path))
    assert code == 1
    assert "a full replay requires" in capsys.readouterr().out


def test_the_operator_run_path_verifies_crypto_exactly_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The 8.3M-candle pass is `preflight_full_universe`'s, and only its.

    A second explicit verification before an already-multi-hour job would
    re-hash the whole dataset for an answer the preflight already has.
    """
    source = SCRIPT.read_text()
    body = source[source.index("def _run("):source.index("def _rehearse(")]
    assert "verify_persisted_dataset" not in body
    assert "preflight_full_universe" in body
    # And it is not imported for that purpose anywhere else in the script.
    assert "verify_persisted_dataset" not in source
