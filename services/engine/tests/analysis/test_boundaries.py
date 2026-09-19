"""A3A boundary discipline: no research import, no FastAPI/DB dependency,
no google-genai import, and no network-capable import anywhere in
`app.analysis` — this package has no HTTP endpoint and makes no live
Binance/Gemini request."""

from __future__ import annotations

import ast
from pathlib import Path

import app.analysis as analysis_pkg

_PACKAGE_DIR = Path(analysis_pkg.__file__).parent

_FORBIDDEN_ROOTS = {
    "research",
    "ml_model",
    "ml_economic_target",
    "r2_dataset",
    "r2_model",
    "fastapi",
    "starlette",
    "google",  # google-genai
    "httpx",
    "requests",
    "aiohttp",
    "socket",
    "urllib",
    "sqlalchemy",
    "alembic",
    "asyncpg",
    "psycopg",
    "psycopg2",
}


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_no_forbidden_imports_anywhere_in_app_analysis():
    for path in _PACKAGE_DIR.glob("*.py"):
        roots = _imported_roots(path)
        offending = roots & _FORBIDDEN_ROOTS
        assert not offending, f"{path.name} imports forbidden root(s): {offending}"


def test_no_persistence_package_imported():
    for path in _PACKAGE_DIR.glob("*.py"):
        roots = _imported_roots(path)
        assert "persistence" not in roots, f"{path.name} imports app.persistence"


def test_app_analysis_has_no_network_calls_by_construction():
    """A structural proxy for "no network access": no module in the
    package imports any transport-capable library (see
    `_FORBIDDEN_ROOTS`), and none defines an `async def` name that reads
    as a live network call (e.g. `fetch_klines`)."""
    forbidden_fn_fragments = ("fetch", "download", "http_get", "http_post")
    for path in _PACKAGE_DIR.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                lowered = node.name.lower()
                assert not any(frag in lowered for frag in forbidden_fn_fragments), (
                    f"{path.name} defines {node.name!r}, which looks like a "
                    "network call A3A must not make"
                )
