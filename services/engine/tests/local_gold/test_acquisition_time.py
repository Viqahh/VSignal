"""Synthetic provider delays must not extend broker or candle eligibility.

Three clocks, three different questions, and they are not interchangeable:

* capture time  — was the broker capture valid when it was taken?  This governs
  `verification`.  A completed candle is a true record of its own interval no
  matter how long the reference provider takes afterwards, so provider latency
  must not retroactively invalidate it.
* completion time — is the reference the latest completed candle?  This is the
  M15-rollover case below.
* acting clock — is the bid/ask still current enough to act on?  This governs
  `quote_eligibility`, and it is the only one that may let a slow provider
  cost us the alert.

So a 31-second provider delay leaves the comparison VERIFIED and marks the
quote STALE: the candle evidence is still sound, the quote is simply too old
to alert or enter on.  Both must be true at once, which is why every case
below asserts the pair.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.api import local_gold as gold_api
from app.local_gold import Journal, quote_age_stale, quote_eligibility
from tests.local_gold.test_local_gold import NOW, Gateway, alert_policy, evidence


@pytest.mark.parametrize(
    "started_seconds,finished_seconds,expected,expected_quote",
    [
        (0, 0, "VERIFIED", "ELIGIBLE"),
        (0, 5, "VERIFIED", "ELIGIBLE"),
        (0, 30, "VERIFIED", "ELIGIBLE"),
        (0, 31, "VERIFIED", "STALE"),
        (0, 900, "STALE", "STALE"),
        (5, 4, "UNAVAILABLE", "UNVERIFIED"),
        (0, 86401, "UNAVAILABLE", "UNVERIFIED"),
    ],
    ids=["unchanged", "fresh-delay", "quote-deadline", "quote-expired",
         "M15-rollover", "clock-backwards", "clock-jump-past-policy"],
)
def test_provider_delay_uses_completion_time(
    monkeypatch,
    tmp_path: Path,
    started_seconds: int,
    finished_seconds: int,
    expected: str,
    expected_quote: str,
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
    assert result["quote_eligibility"] == expected_quote
    assert result["delivery"] == "DISABLED"
    actionable = expected == "VERIFIED" and expected_quote == "ELIGIBLE"
    if expected == "VERIFIED":
        assert result["checked_at_utc"] == finished.isoformat()
        assert result["decision"]["generated_at"] == started.isoformat()
        assert result["broker"]["chart_price_basis"] == "BID"
        # The approved policy declares the reference basis; the
        # comparison reports what it compared against.
        assert result["reference"]["price_basis"] == "BID"
        assert journal.last_view()["checked_at_utc"] == finished.isoformat()
        # Capture-time validity does not keep monitoring from running on; a
        # stale quote costs this bar its alert, not the session.
        assert result["running"] is True
    else:
        assert result["running"] is False
        if expected == "STALE":
            assert result["checked_at_utc"] == finished.isoformat()
        if finished_seconds == 900:
            assert result["reason"] == "Reference is not the latest completed M15 candle"

    if actionable:
        assert result["alert"] == "RESERVED_DISABLED"
    else:
        # Fail-closed: anything short of a verified comparison *and* a quote
        # that is still fresh at the acting clock reserves nothing.
        assert result["alert"] == "SUPPRESSED"
        with journal.open() as db:
            assert db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0


@pytest.mark.parametrize(
    "elapsed_seconds,expected",
    [(0, "ELIGIBLE"), (30, "ELIGIBLE"), (31, "STALE"), (86400, "STALE")],
    ids=["now", "at-deadline", "past-deadline", "long-abandoned"],
)
def test_quote_eligibility_is_judged_at_the_acting_clock(
    elapsed_seconds: int, expected: str
):
    """The same evidence is eligible or stale depending only on *when* we ask.

    `now` is a required keyword argument so this question cannot be asked
    without naming the clock, which is what let a quote verified at capture
    time look actionable minutes later.
    """
    assert quote_eligibility(
        evidence(),
        Decimal("2560.5"),
        alert_policy(),
        now=NOW + timedelta(seconds=elapsed_seconds),
    ) == expected


def test_an_unbound_capture_has_no_actionable_quote():
    """Fail-closed: with no provable observation time, nothing is fresh."""
    unbound = evidence().model_copy(update={"terminal_capture_utc": None})
    assert quote_age_stale(unbound, alert_policy(), NOW)
    assert quote_eligibility(unbound, Decimal("2560.5"), alert_policy(), now=NOW) != "ELIGIBLE"
