"""A12B rate, evidence, replay and default-off boundary regressions."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import performance as performance_api
from app.api.performance import router
from app.forward_tracking.resolver import resolve
from app.main import app
from app.performance import historical as history
from app.performance.forward import fold_forward
from app.performance.rates import AnalyticsError, rate, require_disclosable, target_metrics
from tests.forward_tracking import _a11c, _factories


def test_default_unmounted():
    client = TestClient(app)
    assert not any(
        getattr(getattr(route, "original_router", route), "prefix", "")
        == "/api/v1/performance"
        for route in app.routes
    )
    for suffix in (
        "/api/v1/performance/forward",
        "/api/v1/performance/historical",
        "/api/v1/performance/forward/",
        "/api/v1/performance/forward/signals/test",
        "/api/v1/PERFORMANCE/forward",
        "/api/v1/performance/historical/",
        "/api/v1/performance/forward?family=CRYPTO&level=1&instrument=BTCUSDT",
    ):
        assert client.get(suffix).status_code == 404


def test_rate_semantics_and_suppression():
    from app.historical_evaluation.aggregation import _rate

    assert rate(0, 0, "resolved")["suppression_reason"] == "ZERO_DENOMINATOR"
    assert rate(0, 1, "resolved")["value"] is None
    assert rate(0, 30, "resolved")["value"] == "0E-12"
    assert rate(1, 30, "resolved")["value"] == str(
        (Decimal(1) / Decimal(30)).quantize(Decimal("1E-12"))
    )
    assert Decimal(rate(1, 30, "resolved")["value"]) == _rate(1, 30).value
    assert target_metrics({
        "tp_hit": 1, "sl_hit": 0, "expired": 20, "ambiguous": 9
    })["tp_vs_sl"]["suppression_reason"] == "BELOW_MIN_RESOLVED"
    assert target_metrics({
        "tp_hit": 1, "sl_hit": 0, "expired": 20, "ambiguous": 9
    })["resolution_rate"]["denominator"] == 30


def test_small_group_refusal():
    for a, b in [(1, 1), (31, 1), (29, 29)]:
        try:
            require_disclosable(a, b)
        except AnalyticsError as exc:
            assert exc.code == "POPULATION_BELOW_DISCLOSURE_FLOOR"
        else:
            raise AssertionError("subfloor slice was exposed")
    require_disclosable(30, 30)


def test_dotenv_cannot_mount_route(tmp_path):
    (tmp_path / ".env").write_text("VSIGNAL_FORWARD_ANALYTICS_EXPOSED=true\n")
    env = {
        **os.environ,
        "VSIGNAL_FORWARD_ANALYTICS_EXPOSED": "false",
        "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
    }
    code = (
        "from app.main import app; "
        "assert not any(getattr(getattr(r, 'original_router', r), 'prefix', '') "
        "== '/api/v1/performance' for r in app.routes)"
    )
    subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, check=True)
    env.pop("VSIGNAL_FORWARD_ANALYTICS_EXPOSED")
    subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, check=True)
    env["VSIGNAL_FORWARD_ANALYTICS_EXPOSED"] = "true"
    enabled = (
        "from app.main import app; "
        "assert {x.path for r in app.routes if "
        "getattr(getattr(r, 'original_router', r), 'prefix', '') "
        "== '/api/v1/performance' for x in r.original_router.routes} == "
        "{'/api/v1/performance/forward', '/api/v1/performance/historical'}"
    )
    subprocess.run([sys.executable, "-c", enabled], cwd=tmp_path, env=env, check=True)


def _batch(count: int = 30, *, outcome: str = "OPEN", instrument: str = "BTCUSDT"):
    opportunities = []
    signals = []
    events = []
    for index in range(count):
        key = _factories.OPEN + timedelta(minutes=5 * index)
        signal = _factories.signal(
            instrument=instrument,
            analysis_bar_open_time=key,
            analysis_bar_close_time=key + timedelta(minutes=5),
            sealed_at=key + timedelta(minutes=6),
        )
        if outcome in {"EXPIRED", "INSUFFICIENT_DATA"}:
            signal = _factories.signal(
                instrument=instrument,
                analysis_bar_open_time=key,
                analysis_bar_close_time=key + timedelta(minutes=5),
                sealed_at=key + timedelta(minutes=6),
                expires_at=datetime(2026, 10, 21, 13, tzinfo=UTC),
            )
        opportunity = _factories.opportunity(
            instrument=instrument,
            anchor=key,
            analysis_bar_open_time=key,
            analysis_bar_close_time=key + timedelta(minutes=5),
            generated_at=key + timedelta(minutes=6),
            disposition="TRACKED_SIGNAL",
            forward_signal_id=signal.forward_signal_id,
            direction="BUY",
        )
        bars = []
        if outcome in {"TP_HIT", "SL_HIT", "AMBIGUOUS"}:
            bar = {
                "TP_HIT": _a11c.tp1,
                "SL_HIT": _a11c.sl,
                "AMBIGUOUS": _a11c.both,
            }[outcome]
            bars = [bar(signal.first_admissible_market_key)]
        elif outcome == "EXPIRED":
            bars = [
                _a11c.quiet(signal.first_admissible_market_key + timedelta(minutes=5 * i))
                for i in range(int(
                    (signal.expires_at - signal.first_admissible_market_key)
                    / timedelta(minutes=5)
                ))
            ]
        result = resolve(
            signal, bars,
            reference_time=(signal.expires_at + timedelta(minutes=1))
            if outcome in {"EXPIRED", "INSUFFICIENT_DATA"}
            else signal.first_admissible_market_key + timedelta(minutes=5),
        )
        opportunities.append(opportunity.model_dump())
        signals.append(signal.model_dump())
        events.extend(item.model_dump() for item in result.events)
    return opportunities, signals, events


def _fold(rows, signals, events, **kwargs):
    return fold_forward(
        rows, signals, events, family="CRYPTO", level="1",
        reference_time=datetime(2026, 10, 21, 13, 1, tzinfo=UTC), **kwargs,
    )


@pytest.mark.parametrize("outcome", [
    "OPEN", "TP_HIT", "SL_HIT", "EXPIRED", "AMBIGUOUS", "INSUFFICIENT_DATA",
])
def test_forward_replays_sealed_events_not_event_type_counts(outcome):
    rows, signals, events = _batch(outcome=outcome)
    result = _fold(rows, signals, events)
    counts = result.context_counts
    assert result.metrics.signal_coverage.numerator == 30
    assert result.metrics.trackable_surface_coverage.denominator == 30
    expected_field = {
        "OPEN": "open", "TP_HIT": "resolved", "SL_HIT": "resolved",
        "EXPIRED": "expired", "AMBIGUOUS": "ambiguous",
        "INSUFFICIENT_DATA": "insufficient_data",
    }[outcome]
    assert getattr(counts, expected_field) == 30
    if outcome == "TP_HIT":
        assert (counts.tp_hit, counts.sl_hit) == (30, 0)
    if outcome == "SL_HIT":
        assert (counts.tp_hit, counts.sl_hit) == (0, 30)
    assert result.metrics.tp_vs_sl.denominator == (
        30 if outcome in {"TP_HIT", "SL_HIT"} else 0
    )
    if outcome in {"OPEN", "AMBIGUOUS", "EXPIRED", "INSUFFICIENT_DATA"}:
        assert result.metrics.tp_vs_sl.value is None
    assert all(
        item["value"] is None for item in result.model_dump()["metrics"].values()
        if item["suppressed"]
    )
    if outcome == "OPEN":
        assert counts.signals_with_no_terminal_target == 30
    else:
        assert counts.signals_with_no_terminal_target == 0


def test_forward_duplicates_and_malformed_events_fail_closed():
    rows, signals, events = _batch(outcome="TP_HIT")
    assert _fold(rows + [rows[0]], signals, events).metrics.signal_coverage.denominator == 30
    conflict = {**rows[0], "generated_at": rows[0]["generated_at"] + timedelta(seconds=1)}
    with pytest.raises(AnalyticsError, match="FORWARD_EVIDENCE_UNAVAILABLE"):
        _fold(rows + [conflict], signals, events)
    broken = [{**event} for event in events]
    broken[0]["sequence"] = 0
    with pytest.raises(AnalyticsError, match="FORWARD_EVIDENCE_UNAVAILABLE"):
        _fold(rows, signals, broken)


def test_crypto_target_levels_are_separate_and_filters_enforce_floor():
    rows, signals, events = _batch(outcome="TP_HIT")
    tp1 = _fold(rows, signals, events)
    tp2 = fold_forward(
        rows, signals, events, family="CRYPTO", level="2",
        reference_time=datetime(2026, 10, 21, 13, 1, tzinfo=UTC),
    )
    assert tp1.context_counts.resolved == 30
    assert tp2.context_counts.resolved == 0
    assert tp2.context_counts.open == 30
    with pytest.raises(AnalyticsError, match="POPULATION_BELOW_DISCLOSURE_FLOOR"):
        _fold(rows, signals, events, filters={"instrument": "ETHUSDT"})


def test_forward_breakdowns_are_ordered_and_hide_small_rows():
    rows, signals, events = _batch(35, outcome="SL_HIT")
    result = _fold(rows, signals, events, breakdown_by="timeframe")
    assert [row.key for row in result.breakdowns] == ["M5"]
    assert result.omitted_breakdown_rows == 0
    result = _fold(rows, signals, events, breakdown_by="direction")
    payload = result.model_dump()
    assert "signal_coverage" not in payload["metrics"]
    assert "trackable_surface_coverage" not in payload["metrics"]
    assert "signal_coverage" not in payload["breakdowns"][0]["metrics"]
    assert "trackable_surface_coverage" not in payload["breakdowns"][0]["metrics"]
    assert "signal_coverage" in _fold(rows, signals, events).model_dump()["metrics"]
    rows[0] = {**rows[0], "direction": "SELL"}
    with pytest.raises(AnalyticsError, match="FORWARD_EVIDENCE_UNAVAILABLE"):
        _fold(rows, signals, events)


def test_complementary_disclosure_and_overlapping_filters_fail_closed(monkeypatch):
    rows, signals, events = _batch(30, outcome="TP_HIT")
    more_rows, more_signals, more_events = _batch(
        1, outcome="SL_HIT", instrument="ETHUSDT"
    )
    rows += more_rows
    signals += more_signals
    events += more_events
    parent = _fold(rows, signals, events)
    assert parent.metrics.signal_coverage.denominator == 31
    assert (parent.context_counts.tp_hit, parent.context_counts.sl_hit) == (30, 1)
    with pytest.raises(AnalyticsError, match="POPULATION_BELOW_DISCLOSURE_FLOOR"):
        _fold(rows, signals, events, breakdown_by="instrument")
    for filters in (
        {"instrument": "BTCUSDT"}, {"instrument": "ETHUSDT"},
        {"timeframe": "M5"}, {"instrument": "BTCUSDT", "timeframe": "M5"},
    ):
        with pytest.raises(AnalyticsError, match="POPULATION_BELOW_DISCLOSURE_FLOOR"):
            _fold(rows, signals, events, filters=filters)
    from app.performance.forward import forward_slice

    with pytest.raises(AnalyticsError, match="POPULATION_BELOW_DISCLOSURE_FLOOR"):
        forward_slice(family="CRYPTO", level="1", filters={"instrument": "BTCUSDT"})
    local = FastAPI()
    local.include_router(router)
    monkeypatch.setattr(
        performance_api, "forward_slice",
        lambda **kwargs: fold_forward(
            rows, signals, events, reference_time=datetime(2026, 10, 21, 13, 1, tzinfo=UTC),
            **kwargs,
        ),
    )
    client = TestClient(local)
    for query in ("breakdown_by=instrument", "instrument=BTCUSDT", "timeframe=M5"):
        response = client.get(f"/api/v1/performance/forward?family=CRYPTO&level=1&{query}")
        assert response.status_code == 403
        assert response.json() == {"detail": {
            "code": "POPULATION_BELOW_DISCLOSURE_FLOOR",
            "message": "performance evidence not available",
        }}
        assert "30" not in response.text and "ETHUSDT" not in response.text


def test_forward_complete_breakdown_keeps_true_counts():
    rows, signals, events = _batch(30, outcome="TP_HIT")
    more_rows, more_signals, more_events = _batch(
        30, outcome="SL_HIT", instrument="ETHUSDT"
    )
    result = _fold(
        rows + more_rows, signals + more_signals, events + more_events,
        breakdown_by="instrument",
    )
    assert [(row.key, row.context_counts.tp_hit, row.context_counts.sl_hit)
            for row in result.breakdowns] == [("BTCUSDT", 30, 0), ("ETHUSDT", 0, 30)]
    assert (result.context_counts.tp_hit, result.context_counts.sl_hit) == (30, 30)


def test_mounted_routes_return_typed_sanitized_refusals(monkeypatch):
    local = FastAPI()
    local.include_router(router)
    client = TestClient(local)
    monkeypatch.setattr(
        performance_api, "forward_slice", lambda **_: (_ for _ in ()).throw(
            AnalyticsError("POPULATION_BELOW_DISCLOSURE_FLOOR", 403)
        ),
    )
    response = client.get("/api/v1/performance/forward?family=CRYPTO&level=1")
    assert response.status_code == 403
    assert response.json() == {"detail": {
        "code": "POPULATION_BELOW_DISCLOSURE_FLOOR",
        "message": "performance evidence not available",
    }}
    monkeypatch.setattr(
        performance_api, "forward_slice", lambda **_: (_ for _ in ()).throw(
            AnalyticsError("FORWARD_EVIDENCE_UNAVAILABLE")
        ),
    )
    response = client.get("/api/v1/performance/forward?family=CRYPTO&level=1")
    assert response.status_code == 503
    assert "DATABASE_URL" not in response.text
    rows, signals, events = _batch(outcome="OPEN")
    monkeypatch.setattr(
        performance_api, "forward_slice",
        lambda **_: _fold(rows, signals, events),
    )
    response = client.get("/api/v1/performance/forward?family=CRYPTO&level=1")
    assert response.status_code == 200
    assert response.json()["metrics"]["tp_vs_sl"] == {
        "value": None, "numerator": 0, "denominator": 0, "sample_size": 0,
        "suppressed": True, "suppression_reason": "ZERO_DENOMINATOR",
        "min_required": None,
    }


def test_historical_report_hash_rejects_missing_corrupt_truncated_and_core_mismatch(
    tmp_path, monkeypatch
):
    missing = tmp_path / "missing.json"
    with pytest.raises(AnalyticsError, match="HISTORICAL_EVIDENCE_UNAVAILABLE"):
        history.verified_report(str(missing))
    report = tmp_path / "report.json"
    report.write_bytes(b"short")
    with pytest.raises(AnalyticsError, match="HISTORICAL_EVIDENCE_UNAVAILABLE"):
        history.verified_report(str(report))
    report.write_bytes(b"x" * history.REPORT_SIZE_BYTES)
    with pytest.raises(AnalyticsError, match="HISTORICAL_EVIDENCE_UNAVAILABLE"):
        history.verified_report(str(report))
    core = {
        "evidence_class": "HISTORICAL_SIMULATED",
        "evaluation_window_start": history.WINDOW_START,
        "evaluation_window_end": history.WINDOW_END,
        "reconciliation": {"all_hold": True},
    }
    sealed = {"status": "COMPLETE", "core": core, "report_hash": "wrong"}
    content = json.dumps(sealed).encode()
    report.write_bytes(content)
    monkeypatch.setattr(history, "REPORT_SIZE_BYTES", len(content))
    monkeypatch.setattr(history, "REPORT_FILE_SHA256", hashlib.sha256(content).hexdigest())
    with pytest.raises(AnalyticsError, match="HISTORICAL_EVIDENCE_UNAVAILABLE"):
        history.verified_report(str(report))
    sealed["report_hash"] = hashlib.sha256(
        json.dumps(core, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    content = json.dumps(sealed).encode()
    report.write_bytes(content)
    monkeypatch.setattr(history, "REPORT_SIZE_BYTES", len(content))
    monkeypatch.setattr(history, "REPORT_FILE_SHA256", hashlib.sha256(content).hexdigest())
    monkeypatch.setattr(history, "REPORT_CORE_SHA256", sealed["report_hash"])
    assert history.verified_report(str(report)) == core


@pytest.mark.parametrize("dimension", ["requested_strategy", "selected_strategy"])
def test_historical_warnings_follow_each_published_cell_without_news_targets(dimension):
    def published(numerator, denominator, value):
        return {
            "value": value, "numerator": numerator, "denominator": denominator,
            "sample_size": denominator,
        }

    trend = {
        "target_policy": "risk-v0.3", "target_level": "TP1",
        "metrics": {
            "tp_vs_sl": published(4, 4, "1"),
            "resolution_rate": published(4, 5, "0.8"),
            "expired_rate": published(1, 5, "0.2"),
            "ambiguous_rate": published(0, 5, "0"),
        },
        "counts": {"expired": 1, "ambiguous": 0, "insufficient_data": 0, "open": 0},
    }
    news = {
        "metrics": {"signal_coverage": published(0, 40, "0")},
        "counts": {
            "outcome_eligible": 0, "historical_news_unsupported": 40,
            "total_candidate_opportunities": 40,
        },
    }
    core = {
        "dataset_version": "historical-dataset-v0.4",
        "aggregation_contract_version": "historical-aggregation-v0.1",
        "outcome_policy_version": "outcome-policy-v0.1",
        "breakdowns": {dimension: {"NEWS": news}},
        "target_breakdowns": {dimension: {
            "TREND_FOLLOWING": {"risk-v0.3/TP1": trend},
        }},
    }
    full = history.historical_slice(
        core, population="risk-v0.3/TP1", dimension=dimension
    ).model_dump()
    assert full["warnings"] == [
        "LOW_SAMPLE", "INSUFFICIENT_RESOLUTION", "BY_DESIGN_ZERO_ELIGIBLE",
        "COVERAGE_FUNNEL_NOTE",
    ]
    rows = {row["key"]: row for row in full["breakdowns"]}
    assert rows["TREND_FOLLOWING"]["warnings"] == [
        "LOW_SAMPLE", "INSUFFICIENT_RESOLUTION",
    ]
    assert rows["NEWS"]["warnings"] == [
        "BY_DESIGN_ZERO_ELIGIBLE", "COVERAGE_FUNNEL_NOTE",
    ]
    assert rows["NEWS"]["metrics"]["signal_coverage"]["value"] == "0"
    assert "tp_vs_sl" not in rows["NEWS"]["metrics"]
    assert rows["NEWS"]["target_counts"] is None
    selected = history.historical_slice(
        core, population="risk-v0.3/TP1", dimension=dimension, key="NEWS"
    ).model_dump()
    assert selected["warnings"] == rows["NEWS"]["warnings"]
    assert selected["context_counts"] is None
    assert "tp_vs_sl" not in selected["metrics"]
    selected_trend = history.historical_slice(
        core, population="risk-v0.3/TP1", dimension=dimension,
        key="TREND_FOLLOWING",
    ).model_dump()
    assert selected_trend["warnings"] == rows["TREND_FOLLOWING"]["warnings"]
    assert selected_trend["metrics"]["resolution_rate"]["value"] == "0.8"


def test_actual_sealed_a10_report_and_breakdowns_when_available():
    path = Path("/Users/viqahhh/VSignal-data/a10b5-production-v04/report.json")
    if not path.is_file():
        pytest.skip("accepted external A10B5 report is not mounted")
    core = history.verified_report(str(path))
    result = history.historical_slice(
        core, population="risk-v0.3/TP1", dimension="asset_class", key="CRYPTO"
    )
    assert result.provenance.report_hash == history.REPORT_CORE_SHA256
    published = core["target_breakdowns"]["asset_class"]["CRYPTO"]
    expected = published["risk-v0.3/TP1"]["metrics"]["tp_vs_sl"]["value"]
    assert result.metrics.tp_vs_sl.value == expected
    assert "COVERAGE_FUNNEL_NOTE" in result.warnings
    direction = history.historical_slice(
        core, population="risk-v0.3/TP1", dimension="direction"
    )
    assert [row.key for row in direction.breakdowns] == ["BUY", "SELL"]
    assert all("signal_coverage" not in row.metrics.model_dump() for row in direction.breakdowns)
    assert all(row.warnings == [] for row in direction.breakdowns)
    news = history.historical_slice(
        core, population="risk-v0.3/TP1", dimension="requested_strategy", key="NEWS"
    )
    assert "BY_DESIGN_ZERO_ELIGIBLE" in news.warnings
    assert news.metrics.tp_vs_sl is None
    assert news.candidate_counts["historical_news_unsupported"] > 0
    cross = history.historical_slice(
        core, population="CROSS_ASSET_PRIMARY_TARGET/PRIMARY",
        dimension="asset_class", key="FOREX",
    )
    assert "COVERAGE_FUNNEL_NOTE" not in cross.warnings
    requested = history.historical_slice(
        core, population="risk-v0.3/TP1", dimension="requested_strategy"
    )
    assert "BY_DESIGN_ZERO_ELIGIBLE" in requested.warnings
    assert "NEWS" in {row.key for row in requested.breakdowns}
    timeframe = history.historical_slice(
        core, population="risk-v0.3/TP1", dimension="timeframe"
    )
    assert "LOW_SAMPLE" in next(row.warnings for row in timeframe.breakdowns if row.key == "D1")
    assert [row.key for row in history.historical_slice(
        core, population="risk-v0.3/TP1", dimension="timeframe"
    ).breakdowns] == ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]
