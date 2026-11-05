"""The `AI_PROVIDER` switch: default unchanged, OpenAI opt-in, and a
misconfiguration that fails closed without touching deterministic
analysis.

Fully offline. Resolving a factory dependency must never construct a
client or make a request, so these tests assert on the *builder function
identity* the dependency returns, not on a constructed provider.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from app.ai_provider_config import (
    DEFAULT_AI_PROVIDER,
    AiProvider,
    AiProviderSettings,
    resolve_ai_provider,
)
from app.api.ai_dependencies import (
    get_chart_vision_provider_factory,
    get_explanation_provider_factory,
)
from app.chart_review.gemini import build_gemini_chart_vision_provider
from app.chart_review.openai_vision import build_openai_chart_vision_provider
from app.explanations.gemini import build_gemini_provider
from app.explanations.openai_provider import build_openai_provider


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch, tmp_path):
    """`AiProviderSettings` reads a `.env` file as well as the
    environment; `chdir` to an empty directory so the switch under test
    is decided only by what each test sets."""
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.chdir(tmp_path)


# --- the default is unchanged -----------------------------------------


def test_default_provider_is_gemini():
    assert DEFAULT_AI_PROVIDER is AiProvider.GEMINI


def test_unset_resolves_to_gemini():
    assert resolve_ai_provider() is AiProvider.GEMINI


def test_unset_keeps_both_surfaces_on_the_accepted_gemini_builders():
    """The migration must be invisible until explicitly switched on."""
    assert get_explanation_provider_factory() is build_gemini_provider
    assert get_chart_vision_provider_factory() is build_gemini_chart_vision_provider


def test_blank_value_is_treated_as_unset():
    assert resolve_ai_provider(AiProviderSettings(ai_provider="   ")) is AiProvider.GEMINI


# --- OpenAI is opt-in -------------------------------------------------


def test_openai_switches_both_surfaces(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "OPENAI")
    assert get_explanation_provider_factory() is build_openai_provider
    assert get_chart_vision_provider_factory() is build_openai_chart_vision_provider


@pytest.mark.parametrize("value", ["openai", "OpenAI", " openai "])
def test_value_matching_is_case_and_whitespace_tolerant(monkeypatch, value):
    monkeypatch.setenv("AI_PROVIDER", value)
    assert get_explanation_provider_factory() is build_openai_provider


def test_gemini_can_be_selected_explicitly(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "GEMINI")
    assert get_explanation_provider_factory() is build_gemini_provider
    assert get_chart_vision_provider_factory() is build_gemini_chart_vision_provider


def test_both_surfaces_always_agree_on_the_vendor(monkeypatch):
    """Running the two surfaces on different vendors at once would make
    production evidence about either uninterpretable, so one variable
    switches both."""
    for value, expect_openai in (("OPENAI", True), ("GEMINI", False)):
        monkeypatch.setenv("AI_PROVIDER", value)
        explanation_is_openai = get_explanation_provider_factory() is build_openai_provider
        chart_is_openai = get_chart_vision_provider_factory() is build_openai_chart_vision_provider
        assert explanation_is_openai is chart_is_openai is expect_openai


# --- misconfiguration fails closed ------------------------------------


@pytest.mark.parametrize("value", ["ANTHROPIC", "gpt-6-luna", "gemeni", "none", "0"])
def test_an_unknown_provider_resolves_to_no_provider(value):
    assert resolve_ai_provider(AiProviderSettings(ai_provider=value)) is None


def test_an_unknown_provider_disables_ai_rather_than_guessing(monkeypatch):
    """A typo must not silently select a vendor the operator did not ask
    for. The surfaces already model a `None` provider as `UNAVAILABLE`."""
    monkeypatch.setenv("AI_PROVIDER", "GEMENI")
    explanation_factory = get_explanation_provider_factory()
    chart_factory = get_chart_vision_provider_factory()
    assert explanation_factory not in (build_gemini_provider, build_openai_provider)
    assert chart_factory not in (
        build_gemini_chart_vision_provider,
        build_openai_chart_vision_provider,
    )
    assert explanation_factory() is None
    assert chart_factory() is None


def test_a_misconfiguration_never_raises_from_the_dependency(monkeypatch):
    """Raising here would turn a provider typo into a failed analysis
    request, destroying deterministic output over an AI misconfiguration."""
    monkeypatch.setenv("AI_PROVIDER", "!!!")
    assert get_explanation_provider_factory()() is None
    assert get_chart_vision_provider_factory()() is None


# --- resolution stays inert -------------------------------------------


@pytest.mark.parametrize("value", ["GEMINI", "OPENAI", "nonsense"])
def test_resolving_a_factory_constructs_no_client_and_sends_no_request(monkeypatch, value):
    """The dependency returns a *builder*; nothing is constructed until
    `ai_service.py` calls it after deterministic analysis has already
    succeeded. Any network attempt here would fail loudly because no key
    is configured and no transport is faked."""
    monkeypatch.setenv("AI_PROVIDER", value)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    explanation_factory = get_explanation_provider_factory()
    chart_factory = get_chart_vision_provider_factory()
    assert callable(explanation_factory)
    assert callable(chart_factory)
    # Only now, explicitly, is a build attempted — and with no key it
    # yields `None` for every provider rather than a client.
    assert explanation_factory() is None
    assert chart_factory() is None


# --- the default costs nothing at startup -----------------------------


def _subprocess_probe(script: str, provider: str | None) -> str:
    """Run `script` in a fresh interpreter, so `sys.modules` reflects only
    what that process actually imported."""
    import app as app_pkg

    engine_root = Path(app_pkg.__file__).parent.parent
    env = {
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": str(engine_root),
        "HOME": "/nonexistent-home-for-this-probe",
    }
    if provider is not None:
        env["AI_PROVIDER"] = provider
    completed = subprocess.run(
        [sys.executable, "-P", "-c", script],
        capture_output=True,
        text=True,
        check=True,
        cwd=engine_root,
        env=env,
    )
    return completed.stdout.strip()


_PROBE = """
import sys
import app.main  # noqa: F401
from app.api.ai_dependencies import (
    get_chart_vision_provider_factory,
    get_explanation_provider_factory,
)

print("after_startup", "openai" in sys.modules)
get_explanation_provider_factory()
get_chart_vision_provider_factory()
print("after_resolve", "openai" in sys.modules)
"""


def test_the_default_never_imports_the_openai_sdk():
    """`import openai` costs a sizeable slice of this application's whole
    import time. While Gemini is the default, a cold start must not pay
    it for a provider nobody selected."""
    output = _subprocess_probe(_PROBE, None)
    assert "after_startup False" in output
    assert "after_resolve False" in output


def test_selecting_openai_does_import_the_sdk_before_any_request():
    """The other half of the claim: the cost is real, paid once per
    process, and paid at factory resolution rather than mid-request."""
    output = _subprocess_probe(_PROBE, "OPENAI")
    assert "after_startup False" in output
    assert "after_resolve True" in output


def test_the_switch_is_re_read_per_resolution(monkeypatch):
    """No module-level caching: flipping the variable must take effect
    without a rebuild."""
    monkeypatch.setenv("AI_PROVIDER", "GEMINI")
    assert get_explanation_provider_factory() is build_gemini_provider
    monkeypatch.setenv("AI_PROVIDER", "OPENAI")
    assert get_explanation_provider_factory() is build_openai_provider
