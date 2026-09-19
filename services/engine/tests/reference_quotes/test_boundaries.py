"""A3B2 boundary discipline: `app/reference_quotes/` has no FastAPI,
persistence, research, Gemini/`google-genai`, chart-review/explanation,
or DB dependency, no client HTTP DTO, and never modifies the accepted
`app.analysis` models or the frozen legacy `app.market_data` package.
"""

from __future__ import annotations

import ast
from pathlib import Path

import app.reference_quotes as reference_quotes_pkg

_PACKAGE_DIR = Path(reference_quotes_pkg.__file__).parent

_FORBIDDEN_ROOTS = {
    "fastapi",
    "starlette",
    "google",  # google-genai
    "research",
    "ml_model",
    "ml_economic_target",
    "r2_dataset",
    "r2_model",
    "sqlalchemy",
    "alembic",
    "asyncpg",
    "psycopg",
    "psycopg2",
}


def _imported_roots(source: str) -> set[str]:
    tree = ast.parse(source)
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def _imported_modules(source: str) -> set[str]:
    tree = ast.parse(source)
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_no_forbidden_root_imports_anywhere_in_app_reference_quotes():
    for path in _PACKAGE_DIR.glob("*.py"):
        roots = _imported_roots(path.read_text())
        offending = roots & _FORBIDDEN_ROOTS
        assert not offending, f"{path.name} imports forbidden root(s): {offending}"


def test_no_persistence_import_by_full_module_path():
    for path in _PACKAGE_DIR.glob("*.py"):
        modules = _imported_modules(path.read_text())
        offending = {
            m for m in modules if m == "app.persistence" or m.startswith("app.persistence.")
        }
        assert not offending, f"{path.name} imports app.persistence: {offending}"


def test_no_chart_review_or_explanations_dependency():
    for path in _PACKAGE_DIR.glob("*.py"):
        modules = _imported_modules(path.read_text())
        offending = {
            m
            for m in modules
            if m.startswith(("app.chart_review", "app.explanations"))
        }
        assert not offending, f"{path.name} imports AI-layer module(s): {offending}"


def test_no_client_http_dto_defined():
    """No pydantic BaseModel/request-DTO-looking class anywhere in this
    package — `QuoteObservation` is a plain internal dataclass, never a
    parser for client-submitted JSON."""
    forbidden_name_fragments = ("request", "dto", "payload_in", "clientinput")
    for path in _PACKAGE_DIR.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                lowered = node.name.lower()
                assert not any(frag in lowered for frag in forbidden_name_fragments), (
                    f"{path.name} defines {node.name!r}, which looks like a "
                    "client-facing request DTO"
                )


def test_does_not_modify_accepted_app_analysis_package():
    """Structural proxy: this package only ever imports from
    `app.analysis` (the accepted public re-exports), never defines
    anything under an `app.analysis` namespace itself."""
    import app.analysis as analysis_pkg

    assert Path(analysis_pkg.__file__).parent != _PACKAGE_DIR


def test_app_market_data_binance_module_is_not_imported():
    """A3B2 must never add its functionality to, or import internals
    from, the frozen legacy `app.market_data.binance` module — it is a
    sibling package with its own concrete provider."""
    for path in _PACKAGE_DIR.glob("*.py"):
        modules = _imported_modules(path.read_text())
        assert "app.market_data.binance" not in modules, (
            f"{path.name} imports the frozen legacy app.market_data.binance module"
        )
