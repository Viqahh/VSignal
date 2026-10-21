"""A11B boundary proofs: provider-free, historical-free, scope-respecting.

These assert the slice's no-go list mechanically rather than trusting a
review to notice a stray import later.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

_PKG = Path(__file__).resolve().parents[2] / "app" / "forward_tracking"
_SOURCES = sorted(_PKG.glob("*.py"))


def _code_only(source: Path) -> str:
    """The module's executable code, with comments and docstrings removed.

    Scanning raw text would flag the prose that *explains* why a thing is
    absent -- the comment stating that `httpx` is deliberately not imported,
    or a sentence ending "rather than requests." These assertions are about
    code, so the prose is stripped rather than the assertion weakened.
    """
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list) or not body:
            continue
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
            if isinstance(first.value.value, str):
                body.pop(0)
    return ast.unparse(tree)


def _import_in_clean_process(statement: str) -> set[str]:
    """Import in a fresh interpreter and report the module graph.

    A same-process check is worthless here: pytest has already imported much
    of the app, so `sys.modules` would be polluted before the assertion ran.
    """
    code = (
        "import sys, json\n"
        "before = set(sys.modules)\n"
        f"{statement}\n"
        "print(json.dumps(sorted(set(sys.modules) - before)))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=str(_PKG.parents[1]),
        check=True,
    )
    import json

    return set(json.loads(out.stdout.strip().splitlines()[-1]))


def test_no_http_client_is_reachable_from_the_package() -> None:
    """Provider-free by structure, not merely by discipline.

    Importing `app.cross_asset.runtime` for a version string would pull in
    the provider adapters and `httpx` -- the A10B6 Caveat R2 defect. The
    contract versions are declared locally instead, pinned by
    `test_declared_contract_versions_match_the_runtime` below.
    """
    loaded = _import_in_clean_process("import app.forward_tracking")
    http = {m for m in loaded if m.split(".")[0] in {"httpx", "requests", "urllib3", "aiohttp"}}
    assert http == set(), f"A11B must not reach an HTTP client: {sorted(http)}"


def test_the_package_does_not_import_historical_evaluation() -> None:
    """Forward tracking must not depend on replay datasets or A10 evidence."""
    loaded = _import_in_clean_process("import app.forward_tracking")
    historical = {m for m in loaded if m.startswith("app.historical_evaluation")}
    assert historical == set(), sorted(historical)


def test_declared_contract_versions_match_the_runtime() -> None:
    """Pins the locally declared constants so they cannot drift.

    This test may import the runtime freely; production code may not.
    """
    from app.cross_asset.runtime import ANALYSIS_VERSION
    from app.forward_tracking.domain import (
        CROSS_ASSET_ANALYSIS_CONTRACT_VERSION,
        CRYPTO_V3_ANALYSIS_CONTRACT_VERSION,
    )
    from app.multi_strategy.analysis import DECISION_SUPPORT_ANALYSIS_VERSION_V3

    assert CRYPTO_V3_ANALYSIS_CONTRACT_VERSION == DECISION_SUPPORT_ANALYSIS_VERSION_V3
    assert CROSS_ASSET_ANALYSIS_CONTRACT_VERSION == ANALYSIS_VERSION


def test_historical_evidence_class_still_has_one_member() -> None:
    """A10 must never be able to emit a forward evidence class."""
    from app.historical_evaluation.domain import EvidenceClass

    assert [member.value for member in EvidenceClass] == ["HISTORICAL_SIMULATED"]


def test_forward_evidence_class_is_forward_only() -> None:
    from app.forward_tracking import ForwardEvidenceClass

    assert [m.value for m in ForwardEvidenceClass] == ["FORWARD_OBSERVED"]


@pytest.mark.parametrize("source", _SOURCES, ids=lambda p: p.name)
def test_no_resolver_provider_or_metric_logic_in_this_slice(source: Path) -> None:
    """A11B is identity and persistence only.

    Resolution, lifecycle transitions, session policy, provider calls and
    metrics belong to A11C/A11D/A12. Catching their vocabulary here keeps
    the slice's acceptance gate meaningful.
    """
    text = _code_only(source)
    forbidden = (
        "httpx",
        "requests.",
        "def resolve",
        "tp_vs_sl",
        "signal_coverage",
        "resolution_rate",
        "win_rate",
        "def evaluate_",
        "historical_session_expectation",
    )
    hits = [token for token in forbidden if token in text]
    assert hits == [], f"{source.name} contains {hits}"


def test_no_dataset_hash_anywhere_in_the_forward_schema() -> None:
    """Its absence is the structural discriminator from historical identity."""
    from app.forward_tracking.schema import (
        forward_decision_opportunities,
        forward_outcome_events,
        forward_signals,
    )

    for table in (forward_decision_opportunities, forward_signals, forward_outcome_events):
        assert "dataset_hash" not in table.c, table.name
    for source in _SOURCES:
        assert "dataset_hash" not in _code_only(source)


def test_forward_signal_state_is_not_created() -> None:
    """Deferred per OQ-4: events are the source of truth."""
    from app.forward_tracking.schema import metadata

    assert set(metadata.tables) == {
        "forward_decision_opportunities",
        "forward_signals",
        "forward_outcome_events",
    }
    assert "forward_signal_state" not in metadata.tables


def test_the_accepted_history_schema_is_untouched() -> None:
    """A11 is a sibling model, not an extension of the accepted A5 contract."""
    from app.history.schema import metadata as history_metadata

    assert set(history_metadata.tables) == {
        "history_entries",
        "history_note_revisions",
    }
