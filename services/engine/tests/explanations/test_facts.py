"""Fact catalog: explicit allowlist, deterministic ordering, and exclusion of
research/future/backtest data and risk facts when unavailable."""

from __future__ import annotations

from app.explanations.facts import build_fact_catalog
from app.signals.models import Direction

from .conftest import make_context


def test_fact_catalog_deterministic_ordering():
    context = make_context()
    first = build_fact_catalog(context)
    second = build_fact_catalog(context)
    assert first == second
    assert [f.fact_id for f in first] == [f.fact_id for f in second]


def test_fact_catalog_explicit_allowlist_only():
    context = make_context()
    fact_ids = {f.fact_id for f in build_fact_catalog(context)}
    expected_prefixes = ("market.", "feature.", "technical.", "risk.")
    assert fact_ids
    assert all(fid.startswith(expected_prefixes) for fid in fact_ids)


def test_fact_catalog_contains_expected_core_facts():
    context = make_context()
    fact_ids = {f.fact_id for f in build_fact_catalog(context)}
    for expected in (
        "market.symbol",
        "market.timeframe",
        "market.close",
        "feature.rsi14",
        "feature.atr14",
        "technical.bias",
        "technical.score",
        "technical.signal_strength",
        "risk.status",
        "risk.reference_entry",
        "risk.target.1",
    ):
        assert expected in fact_ids


def test_no_research_or_backtest_facts():
    context = make_context()
    fact_ids = {f.fact_id for f in build_fact_catalog(context)}
    forbidden_markers = ("research", "r2b", "wilson", "hit_rate", "backtest", "future_candle")
    for fact_id in fact_ids:
        lowered = fact_id.lower()
        assert not any(marker in lowered for marker in forbidden_markers)


def test_risk_unavailable_excludes_stop_and_target_facts():
    context = make_context(direction=Direction.BUY, with_risk=False)
    fact_ids = {f.fact_id for f in build_fact_catalog(context)}
    assert "risk.status" in fact_ids
    assert not any(fid.startswith("risk.reference_entry") for fid in fact_ids)
    assert not any(fid.startswith("risk.stop") for fid in fact_ids)
    assert not any(fid.startswith("risk.target.") for fid in fact_ids)


def test_no_trade_excludes_risk_facts_beyond_status():
    context = make_context(direction=Direction.NO_TRADE)
    fact_ids = {f.fact_id for f in build_fact_catalog(context)}
    assert fact_ids & {"risk.status"} == {"risk.status"}
    assert not any(fid.startswith("risk.reference_entry") for fid in fact_ids)


def test_contribution_and_quality_note_facts_present():
    context = make_context(direction=Direction.BUY)
    fact_ids = {f.fact_id for f in build_fact_catalog(context)}
    assert "technical.contribution.TREND_FULL_BULL" in fact_ids

    no_trade_context = make_context(direction=Direction.NO_TRADE)
    no_trade_fact_ids = {f.fact_id for f in build_fact_catalog(no_trade_context)}
    assert "technical.quality_note.0" in no_trade_fact_ids
