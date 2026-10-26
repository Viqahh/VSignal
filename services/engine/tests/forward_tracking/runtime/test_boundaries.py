"""A11D scope and boundary proofs, asserted mechanically."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

_PKG = Path(__file__).resolve().parents[3] / "app" / "forward_tracking"
_PURE = ("identity.py", "models.py", "lifecycle.py", "resolver.py", "policy.py", "domain.py")
_RUNTIME = sorted((_PKG / "runtime").glob("*.py"))


def _code_only(source: Path) -> str:
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list) or not body:
            continue
        if not isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
            if isinstance(first.value.value, str):
                body.pop(0)
    return ast.unparse(tree)


def _modules(statement: str) -> set[str]:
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
    return set(json.loads(out.stdout.strip().splitlines()[-1]))


# -- the pure core stays pure --------------------------------------------


def test_the_accepted_pure_core_is_still_provider_free() -> None:
    """A11D must not weaken the accepted A11C boundary.

    The runtime subpackage is deliberately not imported by
    `app.forward_tracking.__init__`, so this keeps holding mechanically.
    """
    loaded = _modules("import app.forward_tracking")
    assert {
        m
        for m in loaded
        if m.split(".")[0] in {"httpx", "requests", "urllib3", "aiohttp"}
    } == set()
    assert {m for m in loaded if m.startswith("app.historical_evaluation")} == set()
    assert "app.forward_tracking.runtime" not in loaded


@pytest.mark.parametrize("name", _PURE)
def test_no_provider_orchestration_leaked_into_a_pure_module(name) -> None:
    text = _code_only(_PKG / name)
    for token in (
        "httpx",
        "requests.",
        "BinanceSpotProvider",
        "LiveCrossAssetMarketDataGateway",
        "get_engine",
        "APIRouter",
        "fetch_klines",
    ):
        assert token not in text, (name, token)


def test_a_provider_is_not_reachable_from_the_resolver_or_rebuild() -> None:
    """`rebuild()` and `resolve()` must stay pure functions."""
    import inspect

    from app.forward_tracking import rebuild, resolve

    for function in (resolve, rebuild):
        source = inspect.getsource(function)
        for token in ("acquire", "fetch", "provider_client", "get_engine"):
            assert token not in source, (function.__name__, token)


# -- A11D's own scope ----------------------------------------------------


@pytest.mark.parametrize("source", _RUNTIME, ids=lambda p: p.name)
def test_a11d_adds_no_scheduler_worker_or_metric(source) -> None:
    text = _code_only(source)
    for token in (
        "while True",
        "asyncio.sleep",
        "time.sleep",
        "APScheduler",
        "BackgroundTasks",
        "celery",
        "APIRouter",
        "win_rate",
        "signal_coverage",
        "resolution_rate",
        "tp_vs_sl",
        "expectancy",
        "sharpe",
    ):
        assert token not in text, (source.name, token)


@pytest.mark.parametrize("source", _RUNTIME, ids=lambda p: p.name)
def test_a11d_adds_no_new_provider_adapter(source) -> None:
    """Only accepted stacks are reused; no transport is constructed here."""
    text = _code_only(source)
    for token in (
        "httpx.Client",
        "httpx.AsyncClient",
        "requests.get",
        "TwelveDataCrossAssetProvider(",
        "AlphaVantageCrossAssetProvider(",
        "FmpIndexProvider(",
        "MassiveCrossAssetProvider(",
        "CtraderCrossAssetProvider(",
        "BinanceSpotProvider(",
    ):
        assert token not in text, (source.name, token)


@pytest.mark.parametrize("source", _RUNTIME, ids=lambda p: p.name)
def test_a11d_has_no_lower_timeframe_path(source) -> None:
    text = _code_only(source)
    for token in ("lower_timeframe", "finer", "lower_evidence", "disambiguate"):
        assert token not in text, (source.name, token)


@pytest.mark.parametrize("source", _RUNTIME, ids=lambda p: p.name)
def test_a11d_never_reaches_historical_or_research(source) -> None:
    text = _code_only(source)
    for token in ("historical_evaluation", "research/", "holdout", "dataset_hash"):
        assert token not in text, (source.name, token)


def test_a11d_reruns_no_stage_a(source=None) -> None:
    """The tracker consumes the artifact that already exists."""
    for name in (p.name for p in _RUNTIME):
        text = _code_only(_PKG / "runtime" / name)
        for token in (
            "build_analysis_snapshot",
            "calculate_features",
            "evaluate_risk",
            "route_auto",
            "score_",
        ):
            assert token not in text, (name, token)


def test_no_migration_was_added_for_a11d() -> None:
    versions = _PKG.parents[1] / "alembic" / "versions"
    revisions = sorted(p.name for p in versions.glob("*.py"))
    assert not any(name.startswith("0007") for name in revisions), revisions
    assert "0006_a11b_forward_tracking.py" in revisions


def test_the_three_stores_are_still_the_only_stores() -> None:
    from app.forward_tracking.schema import metadata

    assert set(metadata.tables) == {
        "forward_decision_opportunities",
        "forward_signals",
        "forward_outcome_events",
    }


def test_tracking_is_off_unless_explicitly_enabled() -> None:
    """Never inferred from a configured DATABASE_URL.

    Treating a connection string as consent would start durable writes in
    any environment that happens to have one -- including a test run or a
    developer machine whose `.env` points at production.
    """
    from app.forward_tracking.runtime.settings import ForwardTrackingSettings

    assert ForwardTrackingSettings().enabled is False
    source = _code_only(_PKG / "runtime" / "hook.py")
    assert "tracking_enabled()" in source
    assert "database_url" not in source
    # `app.config` is frozen legacy production code and stays untouched.
    config = (_PKG.parents[1] / "app" / "config.py").read_text()
    assert "forward_tracking" not in config


def test_the_v1_and_v2_analysis_routes_are_untouched() -> None:
    api = _PKG.parents[1] / "app" / "api"
    for name in sorted(p.name for p in api.glob("analysis*.py")):
        if name in ("analysis_v3.py", "analysis_v3_service.py"):
            continue
        text = (api / name).read_text()
        assert "forward_tracking" not in text, name


def test_the_scanner_and_chart_review_are_untouched() -> None:
    root = _PKG.parents[1] / "app"
    for module in ("scanner", "chart_review", "explanations"):
        for source in (root / module).rglob("*.py"):
            assert "forward_tracking" not in source.read_text(), source.name


def test_only_the_two_observed_surfaces_are_integrated() -> None:
    from app.forward_tracking import ForwardSurface
    from app.forward_tracking.runtime import capture

    assert {s.value for s in ForwardSurface} == {"CRYPTO_V3", "CROSS_ASSET"}
    assert hasattr(capture, "crypto_capture")
    assert hasattr(capture, "cross_asset_capture")
    text = _code_only(_PKG / "runtime" / "capture.py")
    # No legacy v1/v2 artifact is read.
    for token in ("DecisionSupportAnalysis(", "AnalysisSnapshotV2", "TechnicalAnalysis"):
        assert token not in text, token
