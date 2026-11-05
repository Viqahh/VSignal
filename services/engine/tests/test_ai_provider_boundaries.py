"""Structural/security guards for the multi-provider AI layer.

The existing per-package guards name the Gemini modules explicitly, so a
newly added adapter file would land outside their reach. These guards are
deliberately written as *globs over the whole package*: any future
provider module is covered the moment it is created, rather than when
someone remembers to add it to a list.

What is pinned here:

* no AI module imports a research/ML runtime package,
* each vendor SDK is confined to that vendor's own adapter modules —
  `openai` and `google.genai` can never leak into the provider-neutral
  domain, into the API layer, or into each other's adapters,
* the two AI packages stay independent of one another, and
* the shared provider-neutral helpers import no SDK at all.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import app as app_pkg
import app.chart_review as chart_review_pkg
import app.explanations as explanations_pkg

_FORBIDDEN_RUNTIME_ROOTS = frozenset(
    {"research", "ml_model", "ml_economic_target", "r2_dataset", "r2_model"}
)

#: The only modules permitted to import each vendor's SDK, as
#: `<package>/<file>` paths relative to `app/`.
_OPENAI_SDK_OWNERS = frozenset(
    {
        "explanations/openai_provider.py",
        "chart_review/openai_vision.py",
    }
)
_GEMINI_SDK_OWNERS = frozenset(
    {
        "explanations/gemini.py",
        "chart_review/gemini.py",
    }
)

_AI_PACKAGE_DIRS = (
    Path(explanations_pkg.__file__).parent,
    Path(chart_review_pkg.__file__).parent,
)

_APP_DIR = Path(app_pkg.__file__).parent


def _imported_roots(source_path: Path) -> set[str]:
    tree = ast.parse(source_path.read_text())
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def _imported_dotted(source_path: Path) -> set[str]:
    """Fully qualified absolute import targets, so `app.explanations.x`
    is distinguishable from a same-package relative import."""
    tree = ast.parse(source_path.read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def _ai_modules() -> list[Path]:
    return sorted(path for directory in _AI_PACKAGE_DIRS for path in directory.glob("*.py"))


def _all_app_modules() -> list[Path]:
    return sorted(_APP_DIR.rglob("*.py"))


def _relative(path: Path) -> str:
    return path.relative_to(_APP_DIR).as_posix()


# --- the glob actually sees the new modules ---------------------------


def test_the_guard_covers_every_new_provider_module():
    """Guards the guard: if the glob stopped matching, every assertion
    below would pass vacuously."""
    covered = {_relative(path) for path in _ai_modules()}
    assert _OPENAI_SDK_OWNERS <= covered
    assert _GEMINI_SDK_OWNERS <= covered
    assert "chart_review/openai_prompt.py" in covered
    assert "explanations/openai_config.py" in covered
    assert "chart_review/openai_config.py" in covered


# --- no research/ML runtime in any AI module --------------------------


@pytest.mark.parametrize("path", _ai_modules(), ids=_relative)
def test_no_ai_module_imports_a_research_runtime(path):
    assert not _imported_roots(path) & _FORBIDDEN_RUNTIME_ROOTS


@pytest.mark.parametrize("path", ["ai_schema.py", "ai_provider_config.py"])
def test_shared_helpers_import_no_research_runtime(path):
    assert not _imported_roots(_APP_DIR / path) & _FORBIDDEN_RUNTIME_ROOTS


# --- vendor SDK containment -------------------------------------------


@pytest.mark.parametrize("path", _all_app_modules(), ids=_relative)
def test_openai_sdk_is_confined_to_its_own_adapters(path):
    if "openai" in _imported_roots(path):
        assert _relative(path) in _OPENAI_SDK_OWNERS


@pytest.mark.parametrize("path", _all_app_modules(), ids=_relative)
def test_gemini_sdk_is_confined_to_its_own_adapters(path):
    if "google" in _imported_roots(path):
        assert _relative(path) in _GEMINI_SDK_OWNERS


@pytest.mark.parametrize("path", sorted(_GEMINI_SDK_OWNERS))
def test_a_gemini_adapter_never_imports_the_openai_sdk(path):
    """Gemini stays intact and unaware of the migration."""
    assert "openai" not in _imported_roots(_APP_DIR / path)


@pytest.mark.parametrize("path", sorted(_OPENAI_SDK_OWNERS))
def test_an_openai_adapter_never_imports_the_gemini_sdk(path):
    assert "google" not in _imported_roots(_APP_DIR / path)


def test_the_provider_neutral_domain_imports_no_sdk():
    """The modules the services and routes actually depend on must stay
    vendor-free, which is what keeps a provider swap a configuration
    change rather than a redesign."""
    neutral = [
        "explanations/provider.py",
        "explanations/models.py",
        "explanations/service.py",
        "explanations/grounding.py",
        "explanations/claims.py",
        "chart_review/provider.py",
        "chart_review/models.py",
        "chart_review/service.py",
        "chart_review/image.py",
        "chart_review/reconciliation.py",
        "ai_failures.py",
        "ai_schema.py",
        "ai_provider_config.py",
    ]
    for relative in neutral:
        path = _APP_DIR / relative
        if not path.exists():  # pragma: no cover - layout drift guard
            raise AssertionError(f"expected provider-neutral module missing: {relative}")
        roots = _imported_roots(path)
        assert "openai" not in roots, relative
        assert "google" not in roots, relative


# --- the two AI packages stay independent -----------------------------


@pytest.mark.parametrize(
    "path", sorted(Path(chart_review_pkg.__file__).parent.glob("*.py")), ids=_relative
)
def test_no_chart_review_module_imports_the_explanations_package(path):
    assert not any(name.startswith("app.explanations") for name in _imported_dotted(path))


@pytest.mark.parametrize(
    "path", sorted(Path(explanations_pkg.__file__).parent.glob("*.py")), ids=_relative
)
def test_no_explanations_module_imports_the_chart_review_package(path):
    assert not any(name.startswith("app.chart_review") for name in _imported_dotted(path))


def test_the_shared_schema_helper_depends_on_neither_ai_package():
    """`app/ai_schema.py` exists so one correctness-critical transform is
    not duplicated across two packages that may not import each other.
    It must therefore depend on neither."""
    dotted = _imported_dotted(_APP_DIR / "ai_schema.py")
    assert not any(name.startswith("app.explanations") for name in dotted)
    assert not any(name.startswith("app.chart_review") for name in dotted)
