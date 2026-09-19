"""A3A boundary discipline: no research import, no FastAPI/DB dependency,
no google-genai import, and no network-capable import anywhere in
`app.analysis` — this package has no HTTP endpoint and makes no live
Binance/Gemini request.

External review (Finding 4) found the original persistence guard
ineffective: it reduced every import to its first dotted component
("root"), so `from app.persistence import X` reduced to `"app"` — the
check `"persistence" not in roots` could never fail regardless of what
`app/analysis/` actually imported. This version checks full dotted
module paths for `app.persistence` specifically, and includes a
self-test of the inspection helper (`test_persistence_guard_helper_
actually_detects_persistence_imports`) so the guard cannot silently
regress again.
"""

from __future__ import annotations

import ast
from pathlib import Path

import app.analysis as analysis_pkg

_PACKAGE_DIR = Path(analysis_pkg.__file__).parent

#: Root-level packages that ARE genuinely top-level when imported (each is
#: either a real top-level package — `research` sits beside `app` — or a
#: third-party distribution whose import root is the package name itself).
#: `app.persistence` is deliberately NOT listed here — its root is `app`,
#: not `persistence` — see `_imports_app_persistence()` below instead.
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
    """Full dotted module paths actually imported — never collapsed to a
    root. `import app.persistence` and `from app.persistence import X`
    both yield `"app.persistence"`; `from app.persistence.foo import Y`
    yields `"app.persistence.foo"`."""
    tree = ast.parse(source)
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def _imports_app_persistence(source: str) -> bool:
    """True iff `source` imports `app.persistence` itself or anything
    nested under it (`app.persistence.foo`, `app.persistence.foo.bar`,
    ...) — by full module path, never by root."""
    for module in _imported_modules(source):
        if module == "app.persistence" or module.startswith("app.persistence."):
            return True
    return False


def test_no_forbidden_root_imports_anywhere_in_app_analysis():
    for path in _PACKAGE_DIR.glob("*.py"):
        roots = _imported_roots(path.read_text())
        offending = roots & _FORBIDDEN_ROOTS
        assert not offending, f"{path.name} imports forbidden root(s): {offending}"


def test_no_persistence_package_imported():
    """Finding 4 fix: checked by full module path, not by root — this
    would correctly fail if any file in `app/analysis/` ever imported
    `app.persistence` in any form."""
    for path in _PACKAGE_DIR.glob("*.py"):
        assert not _imports_app_persistence(path.read_text()), (
            f"{path.name} imports app.persistence"
        )


def test_persistence_guard_helper_actually_detects_persistence_imports():
    """A direct test of the inspection helper itself, so this guard
    cannot silently regress back into the Finding-4 shape (checking only
    a collapsed 'root' that can never match a nested import)."""
    assert _imports_app_persistence("import app.persistence\n")
    assert _imports_app_persistence("from app.persistence import get_session\n")
    assert _imports_app_persistence("from app.persistence.migrations import run\n")
    assert _imports_app_persistence("import app.persistence as db\n")

    # Must NOT flag unrelated imports, including other "app.*" packages
    # and the bare word "persistence" appearing only as an identifier.
    assert not _imports_app_persistence("from app.features import calculate_features\n")
    assert not _imports_app_persistence("from app.risk import evaluate_risk\n")
    assert not _imports_app_persistence("persistence = 'not a real import'\n")
    assert not _imports_app_persistence("import app\n")

    # The old, ineffective root-based check would have missed this entirely
    # (root of "app.persistence" is "app", not "persistence").
    old_broken_check_roots = _imported_roots("from app.persistence import get_session\n")
    assert "persistence" not in old_broken_check_roots  # proves the old guard was blind
    assert "app" in old_broken_check_roots


def test_app_analysis_has_no_network_calls_by_construction():
    """A structural proxy for "no network access": no module in the
    package imports any transport-capable library (see
    `_FORBIDDEN_ROOTS`), and none defines an `async def`/`def` name that
    reads as a live network call (e.g. `fetch_klines`)."""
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
