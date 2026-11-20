"""Offline checks for expiring real-provider sessions; no provider is called."""

from datetime import UTC, datetime, timedelta

import pytest

from app.local_gold import ApprovedPolicy
from app.platform import config, pipeline, synthetic
from app.platform.identity import Store
from app.platform.workspace import Workspace


def test_live_observation_refuses_missing_or_spent_total_session(account):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    store = Store(config.database())
    principal = store.session_principal(account.session, datetime.now(UTC))
    workspace = Workspace.of(principal)

    def observe():
        challenge = account.challenge("M15").json()["challenge"]
        raw = synthetic.capture(datetime.now(UTC), "M15", challenge)
        return pipeline.observe(
            platform=store, workspace=workspace, timeframe="M15",
            raw_evidence=raw.model_dump_json(exclude_none=True).encode(),
            source=pipeline.Source(gateway=None, provenance=pipeline.LIVE),
        )

    assert observe()["state"] == "SESSION_NOT_APPROVED"
    policy = workspace.policy("M15")
    bounded = ApprovedPolicy.model_validate({
        **policy.model_dump(mode="python"),
        "valid_from_utc": datetime.now(UTC)-timedelta(minutes=1),
        "valid_until_utc": datetime.now(UTC)+timedelta(hours=1),
        "monitoring_session_id": "owner-test-session-01",
        "max_session_provider_requests": 1,
    })
    workspace.policy_path("M15").write_text(bounded.model_dump_json())
    account.approve("H1")
    account.monitor("H1")
    assert observe()["state"] == "SESSION_NOT_APPROVED"
    h1 = workspace.policy("H1")
    workspace.policy_path("H1").write_text(h1.model_copy(update={
        "monitoring_session_id": bounded.monitoring_session_id,
        "max_session_provider_requests": bounded.max_session_provider_requests,
    }).model_dump_json())
    assert store.spend(principal.user_id, "monitor-session:owner-test-session-01",
                       1, timedelta(hours=8), datetime.now(UTC))
    assert observe()["state"] == "SESSION_BUDGET_EXHAUSTED"
    with pytest.raises(ValueError):
        ApprovedPolicy.model_validate({**policy.model_dump(mode="python"),
                                       "monitoring_session_id": "owner-test-session-02"})
    with pytest.raises(ValueError):
        ApprovedPolicy.model_validate({**bounded.model_dump(mode="python"),
                                       "valid_until_utc": datetime.now(UTC)+timedelta(hours=9)})
