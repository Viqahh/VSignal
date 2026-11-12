"""Synthetic provider delays must not extend broker or candle eligibility."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.api import local_gold as gold_api
from app.local_gold import Journal
from tests.local_gold.test_local_gold import NOW, Gateway, alert_policy, evidence


@pytest.mark.parametrize(
    "started_seconds,finished_seconds,expected",
    [
        (0, 0, "VERIFIED"),
        (0, 5, "VERIFIED"),
        (0, 30, "VERIFIED"),
        (0, 31, "STALE"),
        (0, 900, "STALE"),
        (5, 4, "UNAVAILABLE"),
        (0, 86401, "UNAVAILABLE"),
    ],
    ids=["unchanged", "fresh-delay", "quote-deadline", "quote-expired",
         "M15-rollover", "clock-backwards", "clock-jump-past-policy"],
)
def test_provider_delay_uses_completion_time(
    monkeypatch, tmp_path: Path, started_seconds: int, finished_seconds: int, expected: str
):
    started = NOW + timedelta(seconds=started_seconds)
    finished = NOW + timedelta(seconds=finished_seconds)

    class Clock(datetime):
        current = started

        @classmethod
        def now(cls, tz=None):
            return cls.current

    class DelayedGateway(Gateway):
        def fetch(self, *_args, **_kwargs):
            bars = super().fetch()
            Clock.current = finished
            return bars

    # Generous ages isolate rollover from ordinary quote/bar expiration.
    approved = alert_policy(**({
        "max_quote_age_seconds": 3600,
        "max_bar_age_seconds": 3600,
        "max_reference_age_seconds": 3600,
    } if finished_seconds == 900 else {}))
    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", DelayedGateway)
    monkeypatch.setattr(gold_api, "_policy", lambda: approved)
    journal = Journal(tmp_path / "gold.db")
    assert journal.ingest(evidence())
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)

    result = gold_api.check(journal, new_candle_event=True)
    assert result["verification"] == expected
    assert result["delivery"] == "DISABLED"
    if expected == "VERIFIED":
        assert result["checked_at_utc"] == finished.isoformat()
        assert result["decision"]["generated_at"] == started.isoformat()
        assert result["broker"]["chart_price_basis"] == "BID"
        assert result["reference"]["price_basis"] == "UNSPECIFIED"
        assert result["alert"] == "RESERVED_DISABLED"
        assert journal.last_view()["checked_at_utc"] == finished.isoformat()
    else:
        assert result["running"] is False
        assert result["alert"] == "SUPPRESSED"
        if expected == "STALE":
            assert result["checked_at_utc"] == finished.isoformat()
        if finished_seconds == 900:
            assert result["reason"] == "Reference is not the latest completed M15 candle"
        with journal.open() as db:
            assert db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0
