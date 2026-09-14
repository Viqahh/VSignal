"""Structural guards: no research-runtime import, and no public FastAPI
explanation route was added by A1A."""

from __future__ import annotations

import ast
from pathlib import Path

import app.explanations as explanations_pkg
import app.main as main_module

_FORBIDDEN_IMPORT_ROOTS = ("research", "ml_model", "ml_economic_target", "r2_dataset", "r2_model")


def _imported_module_roots(source_path: Path) -> set[str]:
    tree = ast.parse(source_path.read_text())
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_no_explanations_module_imports_research_packages():
    package_dir = Path(explanations_pkg.__file__).parent
    for path in package_dir.glob("*.py"):
        roots = _imported_module_roots(path)
        assert not roots & set(_FORBIDDEN_IMPORT_ROOTS), f"{path} imports a forbidden root: {roots}"


def test_main_app_has_no_explanation_route():
    routes = {getattr(route, "path", "") for route in main_module.app.routes}
    assert not any("explanation" in route.lower() for route in routes)


def test_explanations_package_registers_no_router():
    # A1A must not export a FastAPI router/app object.
    assert not hasattr(explanations_pkg, "router")
    assert not hasattr(explanations_pkg, "app")
