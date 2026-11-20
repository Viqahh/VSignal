"""The engine names no broker: the approval and the journal do.

Monex-Demo / XAUUSD.m is the initial test fixture, not a constant compiled
into monitoring. What replaces the old literal is a binding, which is stricter
than the literal was: before, `compare` never checked a capture's server or
symbol against the approval at all.
"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.local_gold import SCOPE_MISMATCH, Journal, compare
from app.local_gold_evidence import EvidenceRefused
from app.local_gold_evidence import accept as accept_evidence
from tests.local_gold.test_local_gold import NOW, build, evidence, policy


def agreeing(**broker):
    analysis, reference = build()
    return (
        evidence(open=reference.open, high=reference.high,
                 low=reference.low, close=reference.close, **broker),
        analysis,
        reference,
    )


def test_another_mt5_server_may_be_approved_and_then_verifies():
    """Broker-agnostic: nothing about the engine prefers one MT5 server."""
    broker, analysis, reference = agreeing(server="Other-Demo", symbol="XAUUSD")
    approved = policy(server="Other-Demo", symbol="XAUUSD")
    assert compare(broker, analysis, reference, approved, NOW)[0] == "VERIFIED"


@pytest.mark.parametrize(
    "mismatch",
    [{"server": "Other-Demo"}, {"symbol": "XAUUSD"}],
)
def test_a_capture_outside_the_approved_scope_never_verifies(mismatch: dict):
    broker, analysis, reference = agreeing(**mismatch)
    status, reason, _ = compare(broker, analysis, reference, policy(), NOW)
    assert status == "MISMATCH"
    assert reason == SCOPE_MISMATCH


def test_the_canonical_instrument_comes_from_the_approval():
    broker, analysis, reference = agreeing()
    wrong = policy(instrument="EURUSD")
    assert compare(broker, analysis, reference, wrong, NOW)[0] == "MISMATCH"


def test_a_journal_adopts_its_first_captures_scope_and_refuses_another(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    assert journal.ingest(evidence())
    foreign = evidence(server="Other-Demo", tick_time_msc_raw=1790000009999,
                       snapshot_sha256="b" * 64)
    assert journal.scope_conflict(foreign) is not None
    assert not journal.ingest(foreign)
    assert journal.latest() is not None
    assert journal.latest().server == "Monex-Demo"


def test_an_approved_scope_refuses_a_foreign_capture_at_ingest(tmp_path: Path):
    """With an approval, the approval decides -- before the journal has a scope."""
    journal = Journal(tmp_path / "gold.db")
    raw = evidence(capture_challenge=None).model_dump_json().encode()
    with pytest.raises(EvidenceRefused) as refused:
        accept_evidence(journal, raw, "M15", scope=("Other-Demo", "XAUUSD.m"))
    assert refused.value.status == 422
    assert journal.source_invalid()
    assert journal.latest() is None


def test_a_live_account_is_never_monitored():
    """Not broker identity -- a safety restriction, and it stays pinned."""
    with pytest.raises(ValidationError):
        evidence(account_mode="LIVE")
