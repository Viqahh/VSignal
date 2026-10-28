"""A12D: the forward endpoint, over real persisted A11 facts.

A12B proved `fold_forward` over in-memory rows and `forward_slice`
over a disposable instance. These proofs drive the **mounted HTTP
endpoint** against a real PostgreSQL holding real A11 rows, which is the
path a client actually takes: SQL snapshot, model validation, resolver
replay, disclosure floor, response model, JSON.

The database is the disposable instance named by
`VSIGNAL_TEST_DATABASE_URL`; without it these are reported `NOT_RUN`.
Nothing here writes outside that instance, contacts a provider, or
reads A10 evidence.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.performance import router
from app.forward_tracking import repository as repo
from app.forward_tracking.models import (
    ForwardDecisionOpportunity,
    ForwardOutcomeEvent,
    ForwardSignal,
)
from app.persistence.db import get_engine
from tests.test_a12b_performance import _batch

from .conftest import requires_db

pytestmark = requires_db


def _persist(rows, signals, events) -> None:
    with get_engine().begin() as conn:
        for signal in signals:
            repo.seal_signal(conn, ForwardSignal.model_validate(signal))
        for row in rows:
            repo.record_opportunity(conn, ForwardDecisionOpportunity.model_validate(row))
        for event in events:
            repo.append_event(conn, ForwardOutcomeEvent.model_validate(event))


@pytest.fixture()
def client() -> TestClient:
    local = FastAPI()
    local.include_router(router)
    return TestClient(local)


def _get(client: TestClient, **params):
    return client.get("/api/v1/performance/forward", params=params)


def test_a_disclosable_population_publishes_its_own_counts(client):
    """Resolved, settled and pending come from replay, not from row counts."""
    rows, signals, events = _batch(outcome="TP_HIT")
    _persist(rows, signals, events)
    persisted_providers = sorted({signal["source_provider"] for signal in signals})
    body = _get(client, family="CRYPTO", level="1").json()

    assert body["evidence_class"] == "FORWARD_OBSERVED"
    assert body["population"] == {
        "family": "CRYPTO", "target_level": "1", "target_label": "TP1",
    }
    counts = body["context_counts"]
    assert counts["tp_hit"] == 30
    assert counts["resolved"] == 30
    assert counts["settled"] == 30
    assert counts["open"] == 0
    # The coverage denominator is candidate opportunities, not signals.
    assert body["metrics"]["signal_coverage"]["denominator"] == 30
    assert body["disposition_counts"]["TRACKED_SIGNAL"] == 30

    # `reference_time` is the read's own clock and is published as such.
    reference = datetime.fromisoformat(body["window"]["reference_time"])
    assert reference.tzinfo is not None
    assert abs((datetime.now(UTC) - reference).total_seconds()) < 300
    assert body["provenance"]["forward_outcome_policy_version"] == (
        "forward-outcome-policy-v0.1"
    )
    assert body["provenance"]["forward_opportunity_identity_version"] == (
        "forward-opportunity-v0.1"
    )
    # The providers published are the ones the persisted signals name,
    # not a constant this test chose.
    assert body["provenance"]["providers"] == persisted_providers


def test_pending_targets_are_counted_and_never_rated(client):
    """`OPEN` is in no denominator, and produces no percentage anywhere."""
    _persist(*_batch(outcome="OPEN"))
    body = _get(client, family="CRYPTO", level="1").json()

    assert body["context_counts"]["open"] == 30
    assert body["context_counts"]["resolved"] == 0
    assert body["context_counts"]["settled"] == 0
    assert body["context_counts"]["signals_with_no_terminal_target"] == 30
    for name in ("tp_vs_sl", "resolution_rate", "expired_rate", "ambiguous_rate"):
        rate = body["metrics"][name]
        assert rate["value"] is None
        assert rate["suppressed"] is True
        assert rate["suppression_reason"] == "ZERO_DENOMINATOR"
        assert rate["min_required"] is None
    # Coverage still has a real denominator, so it is a genuine figure.
    assert body["metrics"]["signal_coverage"]["value"] == "1.000000000000"


def test_a_genuine_zero_is_distinguishable_from_a_withheld_rate(client):
    """30 settled with no TP is `0E-12`, not `null`, and says so."""
    _persist(*_batch(outcome="SL_HIT"))
    body = _get(client, family="CRYPTO", level="1").json()

    tp_vs_sl = body["metrics"]["tp_vs_sl"]
    assert tp_vs_sl["numerator"] == 0
    assert tp_vs_sl["denominator"] == 30
    assert tp_vs_sl["suppressed"] is False
    assert tp_vs_sl["value"] is not None
    assert float(tp_vs_sl["value"]) == 0.0


def test_each_crypto_target_level_is_its_own_population(client):
    """TP1, TP2 and TP3 are answered separately and never averaged."""
    _persist(*_batch(outcome="TP_HIT"))
    bodies = {
        level: _get(client, family="CRYPTO", level=level).json()
        for level in ("1", "2", "3")
    }
    assert [bodies[level]["population"]["target_label"] for level in ("1", "2", "3")] == [
        "TP1", "TP2", "TP3",
    ]
    # The same evidence resolves differently per level: TP1 was hit,
    # the higher targets were not.
    assert bodies["1"]["context_counts"]["tp_hit"] == 30
    assert bodies["2"]["context_counts"]["tp_hit"] == 0
    assert bodies["3"]["context_counts"]["tp_hit"] == 0
    assert bodies["2"]["context_counts"]["open"] == 30

    # A crypto level is not a cross-asset level, and vice versa.
    assert _get(client, family="CRYPTO", level="PRIMARY").status_code == 400
    assert _get(client, family="CROSS_ASSET", level="1").status_code == 400


def test_a_population_below_the_floor_leaks_no_counts(client):
    """Refused before any outcome detail is read, with nothing in the body."""
    _persist(*_batch(count=29, outcome="TP_HIT"))
    response = _get(client, family="CRYPTO", level="1")

    assert response.status_code == 403
    assert response.json() == {
        "detail": {
            "code": "POPULATION_BELOW_DISCLOSURE_FLOOR",
            "message": "performance evidence not available",
        }
    }
    body = response.text
    for leak in ("29", "BTCUSDT", "TP_HIT", "tp_hit", "forward_signal"):
        assert leak not in body


def test_an_empty_population_is_refused_rather_than_reported_as_zero(client):
    """No evidence is not evidence of zero."""
    response = _get(client, family="CRYPTO", level="1")
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "POPULATION_BELOW_DISCLOSURE_FLOOR"
    assert "0" not in response.json()["detail"]["message"]


def test_narrowing_filters_stay_closed_whatever_the_population(client):
    """Closed for a disclosable population too: this is not a size check."""
    _persist(*_batch(outcome="TP_HIT"))
    for narrowing in (
        {"instrument": "BTCUSDT"},
        {"timeframe": "M5"},
        {"trading_style": "SCALPING"},
        {"requested_strategy_family": "TREND_FOLLOWING"},
        {"selected_strategy_family": "TREND_FOLLOWING"},
        {"asset_family": "CRYPTO"},
        {"surface": "CRYPTO_V3"},
    ):
        response = _get(client, family="CRYPTO", level="1", **narrowing)
        assert response.status_code == 403, narrowing
        assert response.json()["detail"]["code"] == "POPULATION_BELOW_DISCLOSURE_FLOOR"


def test_a_breakdown_with_a_hidden_row_is_refused_whole(client):
    """Parent minus visible siblings must not reconstruct the hidden one."""
    _persist(*_batch(outcome="TP_HIT", instrument="BTCUSDT"))
    _persist(*_batch(count=3, outcome="SL_HIT", instrument="ETHUSDT"))

    # The population as a whole is disclosable...
    whole = _get(client, family="CRYPTO", level="1")
    assert whole.status_code == 200
    assert whole.json()["context_counts"]["settled"] == 33

    # ...but a breakdown that would omit the 3-row ETHUSDT slice is
    # refused entirely rather than published with a gap.
    narrowed = _get(client, family="CRYPTO", level="1", breakdown_by="instrument")
    assert narrowed.status_code == 403
    assert "ETHUSDT" not in narrowed.text
    assert "3" not in narrowed.json()["detail"]["message"]


def test_the_read_mutates_nothing(client):
    """A reporting surface is read-only, proven by counting rows."""
    from sqlalchemy import text

    _persist(*_batch(outcome="TP_HIT"))

    def snapshot():
        with get_engine().connect() as conn:
            return {
                name: conn.execute(text(f"select count(*) from {name}")).scalar()
                for name in (
                    "forward_decision_opportunities",
                    "forward_signals",
                    "forward_outcome_events",
                )
            }

    before = snapshot()
    for level in ("1", "2", "3"):
        _get(client, family="CRYPTO", level=level)
    _get(client, family="CRYPTO", level="1", breakdown_by="direction")
    assert snapshot() == before


def test_a_forward_response_never_carries_historical_evidence(client):
    """The two populations share no field, total or provenance."""
    _persist(*_batch(outcome="TP_HIT"))
    body = _get(client, family="CRYPTO", level="1").json()
    serialized = json.dumps(body)

    assert body["evidence_class"] == "FORWARD_OBSERVED"
    assert "HISTORICAL_SIMULATED" not in serialized
    assert "report_hash" not in serialized
    assert "dataset_version" not in serialized
    # ...and no A10 window leaks into a forward observation window.
    assert "2022-01-01" not in serialized
