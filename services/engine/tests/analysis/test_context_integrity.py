"""A3A context integrity: A1's `AnalysisContext` and A2's `ChartReviewContext`
are built by the canonical accepted builders from the exact same
candle/features/signal A3A itself used — never a hand-shaped, client-facing
lookalike dictionary."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.analysis import ReferenceQuote, build_analysis_snapshot
from app.chart_review.context import ChartReviewContext
from app.explanations.context import AnalysisContext, RiskContextStatus

from .conftest import make_candles, wavy_closes

AS_OF = datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=3650)


def test_a1_analysis_context_accepted_by_canonical_builder():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    ctx = result.build_analysis_context()
    assert isinstance(ctx, AnalysisContext)
    assert ctx.risk.status == RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY


def test_a2_chart_review_context_accepted_by_canonical_builder():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    ctx = result.build_chart_review_context()
    assert isinstance(ctx, ChartReviewContext)


def test_both_contexts_use_the_exact_same_latest_candle_features_signal():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    ctx1 = result.build_analysis_context()
    ctx2 = result.build_chart_review_context()

    assert ctx1.candle == ctx2.candle == result.candle
    assert ctx1.features == ctx2.features == result.features
    assert ctx1.signal == ctx2.signal == result.signal


def test_a1_context_reflects_available_risk_with_quote():
    candles = make_candles(wavy_closes(140))
    quote = ReferenceQuote(symbol="BTCUSDT", price=Decimal("123.45"), source="TEST", as_of=AS_OF)
    result = build_analysis_snapshot(candles, reference_quote=quote)
    ctx = result.build_analysis_context()
    assert ctx.risk.status == RiskContextStatus.AVAILABLE
    assert ctx.risk.entry_source == "TEST"
    assert ctx.risk.entry_as_of == AS_OF


def test_chart_review_context_recent_candles_derived_from_trusted_input():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    ctx = result.build_chart_review_context()
    assert set(ctx.recent_candles) <= set(candles)
    assert len(ctx.recent_candles) == len(candles)


def test_chart_review_context_accepts_explicit_recent_candles_override():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    window = tuple(candles[-5:])
    ctx = result.build_chart_review_context(recent_candles=window)
    assert ctx.recent_candles == window


def test_no_client_shaped_authoritative_request_model_exists():
    """A3A has no HTTP parser and defines no pydantic model shaped like a
    public request DTO (candles/features/technical_score/risk fields a
    client could submit and have trusted). Every model field on
    `DecisionSupportAnalysis`'s tree is either a nested trusted domain
    object or a scalar derived from one — there is no flat "submit this
    JSON back" shape."""
    import ast
    from pathlib import Path

    import app.analysis as analysis_pkg

    package_dir = Path(analysis_pkg.__file__).parent
    forbidden_name_fragments = ("request", "dto", "payload_in", "clientinput")
    for path in package_dir.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                lowered = node.name.lower()
                assert not any(frag in lowered for frag in forbidden_name_fragments), (
                    f"{path.name} defines {node.name!r}, which looks like a "
                    "client-facing request DTO"
                )
