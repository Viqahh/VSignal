"""Stage 1D negative paths: every way an eligible BUY/SELL must not alert.

Synthetic fixtures only. Nothing here sends, pairs a handset or touches MT5.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from app.local_gold import Journal
from tests.local_gold.test_local_gold import NOW, alert_policy, build, evidence


def armed(tmp_path: Path, name: str = "gold.db") -> tuple[Journal, object, object]:
    """A journal in the one state where an alert is legitimate."""
    journal = Journal(tmp_path / name)
    broker = evidence()
    assert journal.ingest(broker)
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)  # synthetic attestation only
    analysis, _ = build()
    assert analysis.direction.value == "BUY"
    return journal, analysis, broker


def test_an_unpaired_handset_blocks_the_alert_until_the_owner_attests(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    broker = evidence()
    assert journal.ingest(broker)
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    analysis, _ = build()
    assert not journal.device_bound()
    assert not journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    assert not journal.export_one(tmp_path / "unbound.txt", alert_policy(), NOW)
    assert not (tmp_path / "unbound.txt").exists()
    journal.record_owner_attested_binding("a" * 64, NOW)
    assert journal.reserve_alert(analysis, broker, alert_policy(), NOW)


def test_stale_evidence_never_reserves_or_exports(tmp_path: Path):
    journal, analysis, broker = armed(tmp_path)
    late = NOW + timedelta(seconds=alert_policy().max_quote_age_seconds + 1)
    assert not journal.reserve_alert(analysis, broker, alert_policy(), late)
    # Still refused once a reservation exists but the evidence has aged out.
    assert journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    assert not journal.export_one(tmp_path / "stale.txt", alert_policy(), late)
    assert not (tmp_path / "stale.txt").exists()


def test_evidence_from_another_source_cannot_alert(tmp_path: Path):
    journal, analysis, broker = armed(tmp_path)
    for mismatch in ({"server": "Other-Demo"}, {"symbol": "XAUUSD"}, {"timeframe": "M5"}):
        foreign = broker.model_copy(update=mismatch)
        assert not journal.reserve_alert(analysis, foreign, alert_policy(), NOW)
    # A policy may name another MT5 server -- the engine is broker-agnostic --
    # but then the capture is the thing out of scope, not the approval.
    other = alert_policy(server="Other-Demo")
    assert not journal.reserve_alert(analysis, broker, other, NOW)
    # An invalidated source blocks the alert even with impeccable evidence.
    journal.invalidate_source()
    assert not journal.reserve_alert(analysis, broker, alert_policy(), NOW)


def test_one_alert_per_candle_however_the_event_is_rebuilt(tmp_path: Path):
    journal, analysis, broker = armed(tmp_path)
    assert journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    assert not journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    # A different event key for the same candle is still the same candle.
    restyled = analysis.model_copy(update={"style": type(analysis.style).SCALPING})
    assert not journal.reserve_alert(restyled, broker, alert_policy(), NOW)
    # And the bar is the key, not the process: a fresh journal agrees.
    assert not Journal(tmp_path / "gold.db").reserve_alert(
        analysis, broker, alert_policy(), NOW
    )
    with journal.open() as db:
        assert db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 1


def test_revoking_consent_cancels_the_alert_and_takes_back_the_handoff(tmp_path: Path):
    journal, analysis, broker = armed(tmp_path)
    assert journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    handoff = tmp_path / "VSignalGoldAlert.txt"
    assert journal.export_one(handoff, alert_policy(), NOW)
    assert handoff.exists()
    with journal.open() as db:
        assert db.execute("SELECT delivery FROM alerts").fetchone()[0] == "EXPORTED"
    # Revocation must reach the file the manual sender would otherwise find.
    journal.set_consent(False)
    assert not handoff.exists()
    with journal.open() as db:
        assert db.execute("SELECT delivery FROM alerts").fetchone()[0] == "CANCELLED"
    # Re-consenting does not resurrect the cancelled handoff.
    journal.set_consent(True)
    assert not journal.export_one(tmp_path / "again.txt", alert_policy(), NOW)
    assert not (tmp_path / "again.txt").exists()


def test_revocation_is_safe_when_the_sender_already_consumed_the_file(tmp_path: Path):
    journal, analysis, broker = armed(tmp_path)
    assert journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    handoff = tmp_path / "VSignalGoldAlert.txt"
    assert journal.export_one(handoff, alert_policy(), NOW)
    handoff.unlink()  # the sender consumes before it sends
    journal.set_consent(False)
    with journal.open() as db:
        assert db.execute("SELECT delivery FROM alerts").fetchone()[0] == "CANCELLED"


def exported(tmp_path: Path, name: str) -> tuple[Journal, Path]:
    """A journal whose handoff file is sitting in the terminal folder."""
    journal, analysis, broker = armed(tmp_path, name=f"{name}.db")
    assert journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    folder = tmp_path / name  # the stand-in terminal folder, separate from the journal
    folder.mkdir()
    handoff = folder / "VSignalGoldAlert.txt"
    assert journal.export_one(handoff, alert_policy(), NOW)
    assert handoff.exists()
    return journal, handoff


def test_stop_takes_back_the_handoff_like_revocation(tmp_path: Path):
    journal, handoff = exported(tmp_path, "stopped")
    journal.set_running(False)
    assert not handoff.exists()
    with journal.open() as db:
        assert db.execute("SELECT delivery FROM alerts").fetchone()[0] == "CANCELLED"
    assert journal.withdrawal_failure() is None


def test_an_invalidated_source_takes_back_the_handoff(tmp_path: Path):
    journal, handoff = exported(tmp_path, "invalid")
    journal.invalidate_source()
    assert not handoff.exists()
    with journal.open() as db:
        assert db.execute("SELECT delivery FROM alerts").fetchone()[0] == "CANCELLED"
    assert journal.withdrawal_failure() is None


def test_nothing_to_withdraw_is_not_a_failure(tmp_path: Path):
    journal, analysis, broker = armed(tmp_path)
    assert journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    journal.set_running(False)  # no export ever happened
    assert journal.withdrawal_failure() is None
    # A file the sender already consumed cannot be recalled, and is not a failure.
    journal_two, handoff = exported(tmp_path, "consumed")
    handoff.unlink()
    journal_two.set_running(False)
    assert journal_two.withdrawal_failure() is None


def test_a_handoff_that_will_not_delete_is_reported_not_swallowed(tmp_path: Path):
    journal, handoff = exported(tmp_path, "stuck")
    # A read-only terminal folder is the realistic way unlink fails: the file
    # stays where the manual sender would find it.
    handoff.parent.chmod(0o500)
    try:
        journal.set_running(False)
    finally:
        handoff.parent.chmod(0o700)
    assert handoff.exists()
    failure = journal.withdrawal_failure()
    assert failure is not None and str(handoff) in failure
    with journal.open() as db:
        # Revocation still stands: the alert is cancelled whatever the file does.
        assert db.execute("SELECT delivery FROM alerts").fetchone()[0] == "CANCELLED"
    # A later clean withdrawal clears the warning.
    journal_two, second = exported(tmp_path, "clean")
    journal_two.set_consent(False)
    assert not second.exists()
    assert journal_two.withdrawal_failure() is None


def test_delivery_is_disabled_on_every_reserved_alert(tmp_path: Path):
    journal, analysis, broker = armed(tmp_path)
    assert journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    with journal.open() as db:
        assert db.execute("SELECT DISTINCT delivery FROM alerts").fetchall() == [("DISABLED",)]
