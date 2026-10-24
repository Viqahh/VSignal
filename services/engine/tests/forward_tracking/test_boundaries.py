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
def test_no_provider_ingestion_or_metric_logic_in_this_package(source: Path) -> None:
    """A11B+A11C are identity, persistence, resolution and policy only.

    A11C legitimately owns `resolve`, so that token left this list when the
    slice landed. Provider acquisition stays A11D's, analytics stay A12's,
    and the historical session authority may never become the forward one --
    those are what this still catches.
    """
    text = _code_only(source)
    forbidden = (
        "httpx",
        "requests.",
        "tp_vs_sl",
        "signal_coverage",
        "resolution_rate",
        "win_rate",
        "historical_session_expectation",
        # A11C resolves on the signal's own timeframe only (P1-11): no
        # finer-timeframe acquisition contract exists to reach for.
        "lower_evidence",
        "finer_timeframe",
        "def fetch",
        "def acquire",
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


# -- A11C boundaries ------------------------------------------------------


def test_the_resolver_reaches_no_provider_and_no_historical_module() -> None:
    """A11C is pure: importing it must not pull a client or A10 in.

    `forward-session-policy-v0.1` needs the generic session primitives, and
    they live in the provider-neutral `app.market_sessions` extracted under
    OQ-2 -- not in `app.historical_evaluation`, whose frozen 2022-2024
    calendars may never become the forward authority.
    """
    loaded = _import_in_clean_process(
        "import app.forward_tracking.resolver, app.forward_tracking.policy, "
        "app.forward_tracking.lifecycle"
    )
    http = {
        m
        for m in loaded
        if m.split(".")[0] in {"httpx", "requests", "urllib3", "aiohttp"}
    }
    assert http == set(), sorted(http)
    historical = {m for m in loaded if m.startswith("app.historical_evaluation")}
    assert historical == set(), sorted(historical)
    assert "app.market_sessions" in loaded


def test_the_resolver_reruns_no_stage_a_analysis() -> None:
    """No strategy, risk, feature or router evaluation inside A11C."""
    loaded = _import_in_clean_process("import app.forward_tracking")
    forbidden = {
        m
        for m in loaded
        if m.startswith(
            (
                "app.multi_strategy",
                "app.analysis",
                "app.strategies",
                "app.news",
                "app.ml_model",
                "app.scanner",
            )
        )
    }
    assert forbidden == set(), sorted(forbidden)


def test_the_forward_session_policy_is_its_own_version() -> None:
    from app.forward_tracking import FORWARD_SESSION_POLICY_VERSION
    from app.historical_evaluation.sessions import HISTORICAL_SESSION_POLICY_VERSION

    assert FORWARD_SESSION_POLICY_VERSION == "forward-session-policy-v0.1"
    # A10's accepted version is neither reused nor bumped.
    assert HISTORICAL_SESSION_POLICY_VERSION == "a10-cross-asset-session-policy-v0.2"
    assert FORWARD_SESSION_POLICY_VERSION != HISTORICAL_SESSION_POLICY_VERSION


def test_the_session_extraction_left_a10_behaviour_identical() -> None:
    """OQ-2 allows the extraction only as a pure move.

    A10 keeps importing every primitive from its own module, and the object
    identities prove there is exactly one implementation rather than a copy
    free to drift.
    """
    from app import market_sessions
    from app.historical_evaluation import sessions as historical

    for name in (
        "SessionFamily",
        "SessionExpectation",
        "VerifiedCalendarState",
        "classify_session_time",
    ):
        assert getattr(historical, name) is getattr(market_sessions, name), name
    # The frozen historical calendars did NOT move.
    assert hasattr(historical, "NYSE_EARLY_CLOSES_2022_2024")
    assert not hasattr(market_sessions, "NYSE_EARLY_CLOSES_2022_2024")
    assert not hasattr(market_sessions, "historical_session_expectation")


def test_no_lower_timeframe_path_exists_in_the_resolver() -> None:
    """`forward-outcome-policy-v0.1` is base-timeframe only (P1-11).

    `AMBIGUOUS` is the honest answer, so there must be no machinery that
    could quietly reach for finer evidence instead.
    """
    from app.forward_tracking import resolver

    text = _code_only(Path(resolver.__file__))
    for token in (
        "M1",
        "lower",
        "finer",
        "interval_ms",
        "binance",
        "Candle",
    ):
        assert token not in text, token


def test_the_resolver_computes_no_metric() -> None:
    from app.forward_tracking import lifecycle, policy, resolver

    for module in (resolver, lifecycle, policy):
        text = _code_only(Path(module.__file__))
        for token in (
            "rate",
            "accuracy",
            "pnl",
            "expectancy",
            "sharpe",
            "profit",
            "coverage_denominator",
        ):
            assert token not in text.lower(), (module.__name__, token)


def test_the_session_family_is_not_a_resolver_argument() -> None:
    """P1-31: session semantics must not be caller-controlled.

    A crypto plan handed `OTC_WEEKDAY` would read a missing Saturday bar as
    an expected closure, changing progression, gaps, expiry completeness and
    the final verdict -- and letting one signal and one stream rebuild two
    ways.
    """
    import inspect

    from app.forward_tracking import rebuild, resolve

    for function in (resolve, rebuild):
        assert "session_family" not in inspect.signature(function).parameters, (
            function.__name__
        )


def test_the_forward_session_mapping_covers_every_tracked_surface() -> None:
    from app.forward_tracking import (
        CROSS_ASSET_ASSET_FAMILIES,
        TRACKED_SURFACE_MATRIX,
        ForwardSurface,
        SessionFamily,
        session_family_for_signal,
    )

    assert set(TRACKED_SURFACE_MATRIX) == set(ForwardSurface)
    from . import _factories as fac

    assert session_family_for_signal(fac.signal()) is SessionFamily.CRYPTO_24_7
    for family in CROSS_ASSET_ASSET_FAMILIES:
        signal = fac.cross_signal(asset_family=family)
        assert session_family_for_signal(signal) in SessionFamily
        assert signal.instrument == fac.CROSS_INSTRUMENTS[family]


def test_the_accepted_symbol_universe_pulls_no_provider_client() -> None:
    """Reusing `SUPPORTED_SYMBOLS` is not the Caveat R2 case.

    `app.market_data.__init__` is inert and `app.market_data.symbols`
    imports only its own errors, so no Binance client and no HTTP library
    comes with it -- unlike `app.cross_asset.domain`, whose package
    `__init__` pulls the provider protocol in.
    """
    loaded = _import_in_clean_process("import app.forward_tracking")
    assert "app.market_data.symbols" in loaded
    assert "app.market_data.binance" not in loaded
    assert {
        m
        for m in loaded
        if m.split(".")[0] in {"httpx", "requests", "urllib3", "aiohttp"}
    } == set()
