from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import local_gold as gold_api
from app.api.cross_asset_analysis_service import CrossAssetAnalysisService
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.local_gold import ApprovedPolicy, BrokerEvidence, Journal, broker_evidence_status, compare, completed_bar, policy_fingerprint, quote_eligibility
from app.local_gold_auto import candidate, demo_uat_candidate
from app.local_gold_broker import Quote
from app.signals.models import Direction
from app.local_gold_cycle import offline_verdict, run_cycle
from app.main import app
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

NOW = datetime(2026, 9, 23, 12, tzinfo=UTC)
OPEN = NOW - timedelta(minutes=15)


class Gateway:
    def fetch(self, *_args, **_kwargs):
        start = OPEN - timedelta(minutes=15 * 59)
        return tuple(
            CrossAssetCandle(
                provider=CrossAssetProviderId.TWELVE_DATA,
                instrument="XAUUSD",
                asset_class="METAL",
                timeframe="M15",
                open_time=start + timedelta(minutes=15 * index),
                open=Decimal("2500") + index,
                high=Decimal("2503") + index,
                low=Decimal("2499") + index,
                close=Decimal("2502") + index,
                volume=None,
                is_closed=True,
            )
            for index in range(60)
        )


def build():
    result = CrossAssetAnalysisService(Gateway(), clock=lambda: NOW).build(
        instrument="XAUUSD",
        timeframe="M15",
        style=TradingStyle.DAY_TRADE,
        strategy=StrategyFamily.TREND_FOLLOWING,
    )
    return result.analysis, result.observations[-1]


def policy(**updates):
    values = dict(
        approval_id="synthetic-approval",
        chart_price_basis="BID",
        source_rights_id="synthetic-rights",
        utc_dst_proof_id="synthetic-time-proof",
        broker_utc_offset_seconds=0,
        valid_from_utc=NOW - timedelta(days=1),
        valid_until_utc=NOW + timedelta(days=1),
        max_bridge_lag_seconds=10,
        max_quote_age_seconds=30,
        max_bar_age_seconds=60,
        max_reference_age_seconds=60,
        max_price_delta=Decimal("0"),
        alert_expiry_seconds=60,
        cooldown_seconds=0,
        max_monitor_gap_seconds=1200,
    )
    values.update(updates)
    values.setdefault("reference_price_basis", values["chart_price_basis"])
    values.setdefault("reference_basis_proof_id", "synthetic-reference-basis-proof")
    return ApprovedPolicy(**values)


def alert_policy(**updates):
    return policy(
        quote_policy_id="synthetic-quote-proof",
        max_quote_entry_delta=Decimal("2"),
        max_spread=Decimal("2"),
        **updates,
    )


def evidence(**updates):
    row = dict(
        nonce="0123456789abcdef0123456789abcdef",
        chart_price_basis="BID",
        tick_time_msc_raw=int(NOW.timestamp() * 1000),
        snapshot_sha256=f"{int(NOW.timestamp() * 1000):064x}",
        bridge_read_before_utc=NOW - timedelta(seconds=2),
        bridge_read_after_utc=NOW,
        file_modified_utc=NOW - timedelta(seconds=2),
        tick_time_server=NOW.replace(tzinfo=None),
        closed_open_server=OPEN.replace(tzinfo=None),
        running_open_server=NOW.replace(tzinfo=None),
        bid="2560",
        ask="2561",
        open="2559",
        high="2562",
        low="2558",
        close="2561",
    )
    row.update(updates)
    if "tick_time_server" in updates and "tick_time_msc_raw" not in updates:
        row["tick_time_msc_raw"] = int(
            updates["tick_time_server"].replace(tzinfo=UTC).timestamp() * 1000
        )
        row["snapshot_sha256"] = f"{row['tick_time_msc_raw']:064x}"
    row.setdefault("terminal_capture_utc", row["bridge_read_after_utc"])
    return BrokerEvidence(**row)


def test_synthetic_verified_requires_explicit_policy_and_matching_candle():
    analysis, reference = build()
    broker = evidence(
        open=reference.open, high=reference.high, low=reference.low, close=reference.close
    )
    assert compare(None, analysis, reference, policy(), NOW)[0] == "UNAVAILABLE"
    assert compare(broker, analysis, reference, None, NOW)[0] == "UNAVAILABLE"
    verified = compare(broker, analysis, reference, policy(), NOW)
    assert verified[0] == "VERIFIED"
    assert verified[2]["broker"]["bridge_read_at_utc"] == NOW.isoformat()
    assert verified[2]["broker"]["terminal_capture_utc"] == NOW.isoformat()
    assert verified[2]["broker"]["chart_price_basis"] == "BID"
    assert verified[2]["reference"]["price_basis"] == "BID"
    assert verified[2]["broker_evidence_status"] == "BROKER_EVIDENCE_VALID"
    assert verified[2]["reference_status"] == "REFERENCE_AGREEMENT"
    wrong_offset = compare(broker, analysis, reference, policy(broker_utc_offset_seconds=3600), NOW)
    assert wrong_offset[0] != "VERIFIED"
    assert "broker_evidence_status" not in wrong_offset[2]
    assert (
        compare(
            broker,
            analysis,
            reference,
            policy(max_price_delta=Decimal("0")),
            NOW + timedelta(seconds=61),
        )[0]
        == "STALE"
    )
    mismatch = compare(
        broker.model_copy(update={"close": broker.close + 1}),
        analysis, reference, policy(), NOW,
    )
    assert mismatch[0] == "MISMATCH"
    assert mismatch[2]["broker_evidence_status"] == "BROKER_EVIDENCE_VALID"
    assert mismatch[2]["reference_status"] == "REFERENCE_MISMATCH"
    # An older broker candle is never matched to the latest reference: with no broker
    # session schedule to explain the skipped candle it is not valid evidence at all.
    older = {"closed_open_server": OPEN.replace(tzinfo=None) - timedelta(minutes=15)}
    with pytest.raises(ValueError):
        BrokerEvidence.model_validate({**broker.model_dump(), **older})
    assert (
        compare(
            broker.model_copy(update=older),
            analysis,
            reference,
            policy(max_bar_age_seconds=3600),
            NOW,
        )[0]
        == "UNAVAILABLE"
    )


def test_price_mismatch_reports_valid_broker_evidence_without_trade_eligibility(
    monkeypatch, tmp_path: Path
):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", Gateway)
    monkeypatch.setattr(gold_api, "_policy", policy)
    journal = Journal(tmp_path / "mismatch.db")
    assert journal.ingest(evidence(close="2562"))
    checked = gold_api.check(journal)
    assert checked["verification"] == "MISMATCH"
    assert checked["broker_evidence_status"] == "BROKER_EVIDENCE_VALID"
    assert checked["reference_status"] == "REFERENCE_MISMATCH"
    assert checked["trade_eligible"] is False
    assert checked["alert"] == "SUPPRESSED"
    assert gold_api._status(journal, NOW)["trade_eligible"] is False


def test_broker_status_does_not_depend_on_reference_availability():
    broker = evidence()
    assert broker_evidence_status(broker, policy(), NOW) == "BROKER_EVIDENCE_VALID"
    assert broker_evidence_status(broker, None, NOW) == "UNVERIFIED"
    assert broker_evidence_status(broker, policy(broker_utc_offset_seconds=3600), NOW) == "UNVERIFIED"
    assert broker_evidence_status(broker, policy(), NOW + timedelta(seconds=31)) == "UNVERIFIED"


def test_demo_only_candidate_keeps_reference_mismatch_and_requires_fresh_quote(tmp_path: Path):
    journal = Journal(tmp_path / "uat.db")
    analysis, reference = build()
    analysis = analysis.model_copy(update={"direction": Direction.BUY,
                                           "entry": Decimal("2560.10")})
    broker_bar = evidence(close="2562", ask="2560.20")
    approved = policy(quote_policy_id="uat-test", max_quote_entry_delta=Decimal("0.50"),
                      max_spread=Decimal("0.30"))
    verdict, reason, details = compare(broker_bar, analysis, reference, approved, NOW)
    assert verdict == "MISMATCH"
    assert journal.ingest(broker_bar)
    journal.save_checked({
        "verification": verdict, "reason": reason,
        "broker_evidence_status": "BROKER_EVIDENCE_VALID",
        "reference_status": details["reference_status"],
        "market_data_provenance": "LIVE",
        "reference": details["reference"],
        "evidence_nonce": broker_bar.nonce,
        "policy_fingerprint": policy_fingerprint(approved),
        "decision": {"direction": "BUY", "latest_observation": OPEN.isoformat(),
                     "generated_at": NOW.isoformat(), "entry": "2560.10"},
        "checked_at_utc": NOW.isoformat(), "capture_checked_at_utc": NOW.isoformat(),
    }, analysis)
    with journal.open() as db:
        db.execute("INSERT INTO cycles VALUES (?,?,?,?,?,?,?,?)", (
            1, OPEN.isoformat(), NOW.isoformat(), verdict, reason, "BUY", "SUPPRESSED", "STOPPED"
        ))

    class DemoQuote:
        provenance = "MT5_DEMO"

        def quote(self):
            return Quote(Decimal("2560.00"), Decimal("2560.20"), NOW)

    signal, state = demo_uat_candidate(journal, "M15", approved, DemoQuote(), NOW)
    assert state == "DEMO_ONLY_UAT" and signal.verification == "MISMATCH"
    journal.save_checked({**journal.last_view(), "market_data_provenance": "SYNTHETIC"}, analysis)
    assert demo_uat_candidate(journal, "M15", approved, DemoQuote(), NOW)[0] is None
    journal.save_checked({**journal.last_view(), "market_data_provenance": "LIVE"}, analysis)
    assert demo_uat_candidate(journal, "M15", approved, DemoQuote(),
                              NOW + timedelta(seconds=6))[0] is None


def test_invalid_identity_time_quote_and_raw_broker_time():
    for change in (
        dict(server="Real-Broker"),
        dict(symbol="XAUUSD"),
        dict(timeframe="H1"),
        dict(ask="1"),
        dict(closed_open_server=NOW.replace(tzinfo=None)),
        dict(closed_open_server=OPEN.replace(tzinfo=None) - timedelta(minutes=15)),
        dict(tick_time_server=OPEN.replace(tzinfo=None) - timedelta(seconds=1)),
        dict(bridge_read_after_utc=NOW.replace(tzinfo=None)),
    ):
        with pytest.raises(ValueError):
            evidence(**change)


@pytest.mark.parametrize("basis", ["BID", "LAST"])
def test_basis_survives_journal_and_requires_matching_explicit_policy(tmp_path: Path, basis: str):
    analysis, reference = build()
    broker = evidence(chart_price_basis=basis)
    journal = Journal(tmp_path / "basis.db")
    assert journal.ingest(broker)
    assert Journal(journal.path).latest() == broker
    approved = policy(chart_price_basis=basis)
    assert compare(broker, analysis, reference, approved, NOW)[0] == "VERIFIED"
    rejected = policy(chart_price_basis="LAST" if basis == "BID" else "BID")
    assert compare(broker, analysis, reference, rejected, NOW)[0] == "UNAVAILABLE"
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    assert not journal.reserve_alert(analysis, broker, rejected, NOW)
    with pytest.raises(ValueError):
        ApprovedPolicy.model_validate(policy().model_dump(exclude={"chart_price_basis"}))
    for invalid in ("MID", "bid", "", None):
        with pytest.raises(ValueError):
            policy(chart_price_basis=invalid)
    for invalid in ("MID", "bid", ""):
        with pytest.raises(ValueError):
            evidence(chart_price_basis=invalid)


@pytest.mark.parametrize("basis", [None, "LAST"])
def test_missing_or_conflicting_basis_blocks_check_start_reservation_and_export(
    monkeypatch, tmp_path: Path, basis: str | None
):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "_policy", alert_policy)
    calls = []
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", lambda: calls.append(True))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    journal = Journal(tmp_path / "gold.db")
    broker = evidence(chart_price_basis=basis)
    assert journal.ingest(broker)
    assert gold_api.check(journal)["verification"] == "UNAVAILABLE"
    assert calls == []  # basis rejected before any reference acquisition
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    assert client.post("/api/local/gold/start", headers={
        "Authorization": "Bearer " + "o" * 32,
    }).status_code == 409
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    analysis, _ = build()
    assert not journal.reserve_alert(analysis, broker, alert_policy(), NOW)
    # Existing queued payloads must also be checked, even with the same policy fingerprint.
    accepted = evidence()
    with journal.open() as db:
        db.execute("UPDATE evidence SET payload=?", (accepted.model_dump_json(),))
    assert journal.reserve_alert(analysis, accepted, alert_policy(), NOW)
    with journal.open() as db:
        db.execute("UPDATE alerts SET broker_payload=?", (broker.model_dump_json(),))
    outbox = tmp_path / "rejected.txt"
    assert not journal.export_one(outbox, alert_policy(), NOW)
    assert not outbox.exists()


def test_signed_residuals_preserve_bid_mid_prices_without_spread_conversion():
    analysis, reference = build()
    broker = evidence(open="2558.90", high="2562.20", low="2557.70", close="2560.60")
    original = broker.model_dump()
    state, _, details = compare(broker, analysis, reference, policy(max_price_delta=1), NOW)
    assert state == "VERIFIED"
    assert details["signed_price_differences"] == {
        "open": "-0.10", "high": "0.20", "low": "-0.30", "close": "-0.40",
    }
    assert details["price_differences"] == {
        "open": "0.10", "high": "0.20", "low": "0.30", "close": "0.40",
    }
    assert details["broker"]["ohlc"] == {
        "open": "2558.90", "high": "2562.20", "low": "2557.70", "close": "2560.60",
    }
    assert details["reference"]["ohlc"] == {
        key: str(getattr(reference, key)) for key in ("open", "high", "low", "close")
    }
    assert broker.model_dump() == original
    assert analysis == build()[0]


def test_latest_canonical_bar_is_not_replaced_to_match_older_broker(monkeypatch, tmp_path: Path):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", Gateway)
    approved = alert_policy(max_quote_age_seconds=3600, max_bar_age_seconds=3600,
                            max_reference_age_seconds=3600)
    monkeypatch.setattr(gold_api, "_policy", lambda: approved)
    broker = evidence(tick_time_server=(OPEN + timedelta(seconds=1)).replace(tzinfo=None),
                      closed_open_server=(OPEN - timedelta(minutes=15)).replace(tzinfo=None),
                      running_open_server=OPEN.replace(tzinfo=None))
    journal = Journal(tmp_path / "gold.db")
    assert journal.ingest(broker)
    result = gold_api.check(journal)
    assert result["verification"] == "MISMATCH"
    assert result["reference"]["open_utc"] == OPEN.isoformat()
    assert result["decision"]["latest_observation"] == OPEN.isoformat().replace("+00:00", "Z")
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    assert not journal.reserve_alert(build()[0], broker, approved, NOW)


def test_candle_rollover_invalidates_cached_comparison_and_export(monkeypatch, tmp_path: Path):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", Gateway)
    approved = alert_policy(max_quote_age_seconds=3600, max_bar_age_seconds=3600,
                            max_reference_age_seconds=3600, alert_expiry_seconds=3600)
    monkeypatch.setattr(gold_api, "_policy", lambda: approved)
    journal = Journal(tmp_path / "gold.db")
    broker = evidence()
    assert journal.ingest(broker)
    assert gold_api.check(journal)["verification"] == "VERIFIED"
    journal.set_running(True, NOW, 3600)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    assert journal.reserve_alert(build()[0], broker, approved, NOW)
    boundary = NOW + timedelta(minutes=15)
    before = boundary - timedelta(microseconds=1)
    assert gold_api._status(journal, before)["verification"] == "VERIFIED"
    assert gold_api._status(journal, boundary)["verification"] == "STALE"
    assert not journal.reserve_alert(build()[0], broker, approved, boundary)
    assert not journal.export_one(tmp_path / "old.txt", approved, boundary)


@pytest.mark.parametrize("timeframe", ["M15", "H1"])
def test_delayed_reference_verifies_capture_but_cannot_authorize_entry(
    monkeypatch, tmp_path: Path, timeframe: str
):
    capture_checked_at = NOW + timedelta(seconds=2)
    decision_at = NOW + timedelta(seconds=8)
    bar = completed_bar(capture_checked_at, timeframe)

    class Clock(datetime):
        calls = 0

        @classmethod
        def now(cls, tz=None):
            cls.calls += 1
            return capture_checked_at if cls.calls == 1 else decision_at

    class DelayedGateway:
        def fetch(self, *_args, **_kwargs):
            step = timedelta(minutes=15) if timeframe == "M15" else timedelta(hours=1)
            start = bar - step * 59
            return tuple(
                CrossAssetCandle(
                    provider=CrossAssetProviderId.TWELVE_DATA,
                    instrument="XAUUSD", asset_class="METAL", timeframe=timeframe,
                    open_time=start + step * index,
                    open=Decimal("2500") + index,
                    high=Decimal("2503") + index,
                    low=Decimal("2499") + index,
                    close=Decimal("2502") + index,
                    volume=None, is_closed=True,
                ) for index in range(60)
            )

    monkeypatch.setattr(gold_api, "datetime", Clock)
    approved = alert_policy(
        timeframe=timeframe, max_quote_age_seconds=5, max_bar_age_seconds=120,
        max_reference_age_seconds=120,
    )
    broker = evidence(
        timeframe=timeframe,
        tick_time_server=(NOW + timedelta(seconds=1)).replace(tzinfo=None),
        terminal_capture_utc=NOW + timedelta(seconds=1),
        bridge_read_before_utc=NOW + timedelta(milliseconds=900),
        bridge_read_after_utc=NOW + timedelta(seconds=1),
        file_modified_utc=NOW + timedelta(milliseconds=900),
        closed_open_server=bar.replace(tzinfo=None),
        running_open_server=NOW.replace(tzinfo=None),
    )
    journal = Journal(tmp_path / f"{timeframe}.db", timeframe)
    assert journal.ingest(broker)
    view = gold_api.check(journal, policy_source=lambda: approved, gateway=DelayedGateway())
    assert view["verification"] == "VERIFIED", view
    assert view["quote_eligibility"] == "STALE"
    assert view["capture_checked_at_utc"] == capture_checked_at.isoformat()
    assert set(view["latency_ms"]) == {
        "broker_capture", "agent_relay", "provider", "analysis", "verification"
    }
    restarted = Journal(journal.path, timeframe)
    assert offline_verdict(restarted, approved, bar, decision_at)[0] == "VERIFIED"
    expired = approved.model_copy(update={"valid_until_utc": decision_at - timedelta(seconds=1)})
    assert offline_verdict(restarted, expired, bar, decision_at) == (
        "UNAVAILABLE", "Broker approval window inactive", "NONE"
    )
    assert run_cycle(restarted, lambda: approved, clock=lambda: decision_at)["verification"] == "VERIFIED"
    assert candidate(restarted, timeframe, decision_at, approved)[1] == "QUOTE_STALE"


def test_quote_is_separate_from_bar_verification_and_requires_approval(
    monkeypatch, tmp_path: Path
):
    analysis, reference = build()
    absurd = evidence(
        bid="1000000",
        ask="1000001",
        open=reference.open,
        high=reference.high,
        low=reference.low,
        close=reference.close,
    )
    assert compare(absurd, analysis, reference, policy(), NOW)[0] == "VERIFIED"
    assert quote_eligibility(absurd, analysis.entry, policy(), now=NOW) == "UNAPPROVED"
    assert quote_eligibility(absurd, analysis.entry, alert_policy(), now=NOW) == "MISMATCH"
    with pytest.raises(ValueError):
        policy(quote_policy_id="incomplete")
    journal = Journal(tmp_path / "gold.db")
    assert journal.ingest(absurd)
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    assert not journal.reserve_alert(analysis, absurd, alert_policy(), NOW)
    assert not journal.reserve_alert(analysis, absurd, policy(), NOW)
    with journal.open() as db:
        assert db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", Gateway)
    monkeypatch.setattr(gold_api, "_policy", alert_policy)
    view = gold_api.check(journal)
    assert view["verification"] == "VERIFIED"  # completed bars only
    assert view["quote_eligibility"] == "MISMATCH"
    assert view["alert"] == "SUPPRESSED"


def test_later_bridge_read_and_mutable_mtime_cannot_verify_real_snapshot(
    monkeypatch, tmp_path: Path
):
    analysis, reference = build()
    later = NOW + timedelta(minutes=1)
    raw = evidence(
        terminal_capture_utc=None,
        host_observed_before_utc=later - timedelta(seconds=1),
        host_observed_after_utc=later + timedelta(seconds=1),
        host_monotonic_elapsed_ns=2_000_000_000,
        bridge_read_before_utc=later,
        bridge_read_after_utc=later,
        file_modified_utc=later,  # even a rewritten mtime is not capture proof
        tick_time_server=NOW.replace(tzinfo=None),
        open=reference.open,
        high=reference.high,
        low=reference.low,
        close=reference.close,
    )
    assert compare(raw, analysis, reference, alert_policy(), later)[0] == "UNAVAILABLE"
    with pytest.raises(ValueError):
        BrokerEvidence.model_validate({
            **raw.model_dump(),
            "host_observed_after_utc": later - timedelta(seconds=2),
        })
    assert compare(
        raw, analysis, reference, alert_policy(broker_utc_offset_seconds=3600), later
    )[0] == "UNAVAILABLE"
    assert quote_eligibility(raw, analysis.entry, alert_policy(), now=NOW) == "UNVERIFIED"
    with pytest.raises(ValueError):
        BrokerEvidence.model_validate({
            **raw.model_dump(),
            "captured_before_utc": later,
        })

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return later

    class NoProvider:
        def __init__(self):
            raise AssertionError("unverified broker evidence must not spend provider budget")

    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", NoProvider)
    monkeypatch.setattr(gold_api, "_policy", alert_policy)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    journal = Journal(tmp_path / "gold.db")
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    owner = {"Authorization": "Bearer " + "o" * 32}
    bridge = {"Authorization": "Bearer " + "b" * 32}
    forged = raw.model_copy(update={"terminal_capture_utc": later})
    assert client.post(
        "/api/local/gold/evidence", headers=bridge, json=forged.model_dump(mode="json")
    ).status_code == 422
    assert client.post(
        "/api/local/gold/evidence", headers=bridge,
        json=raw.model_copy(update={"snapshot_sha256": "not-a-digest"}).model_dump(mode="json")
    ).status_code == 422
    assert client.post(
        "/api/local/gold/evidence", headers=bridge, json=raw.model_dump(mode="json")
    ).status_code == 200
    checked = client.post("/api/local/gold/check", headers=owner).json()
    assert checked["verification"] == "UNAVAILABLE"
    assert checked["broker"]["host_observed_before_utc"] == (
        later - timedelta(seconds=1)
    ).isoformat()
    assert client.post("/api/local/gold/start", headers=owner).status_code == 409
    journal.set_running(True, later, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    assert not journal.reserve_alert(analysis, raw, alert_policy(), later)
    assert not journal.export_one(tmp_path / "blocked.txt", alert_policy(), later)
    replay = raw.model_copy(update={
        "nonce": "abcdef0123456789abcdef0123456789",
        "bridge_read_before_utc": later + timedelta(seconds=1),
        "bridge_read_after_utc": later + timedelta(seconds=1),
        "file_modified_utc": later + timedelta(seconds=1),
    })
    assert not journal.ingest(replay)  # new read and nonce do not make an old tick new
    assert not journal.ingest(replay.model_copy(update={
        "tick_time_server": later.replace(tzinfo=None) + timedelta(seconds=1),
        "tick_time_msc_raw": raw.tick_time_msc_raw + 1,
    }))  # an altered tick ID cannot make the identical file new


def test_witnessed_file_uses_only_explicit_clock_and_broker_approvals(
    monkeypatch, tmp_path: Path
):
    analysis, reference = build()
    broker = evidence(
        terminal_capture_utc=None,
        host_observed_before_utc=NOW,
        host_observed_after_utc=NOW + timedelta(seconds=1),
        host_monotonic_elapsed_ns=1_000_000_000,
        bridge_read_before_utc=NOW + timedelta(milliseconds=100),
        bridge_read_after_utc=NOW + timedelta(milliseconds=200),
        file_modified_utc=NOW,
        capture_challenge="c" * 32,
        capture_after_utc=NOW,
        open=reference.open, high=reference.high,
        low=reference.low, close=reference.close,
    )
    now = NOW + timedelta(seconds=2)
    approved = policy(
        host_clock_proof_id="synthetic-host-clock-proof",
        max_host_observation_seconds=2,
        max_host_clock_drift_seconds=Decimal("0.1"),
    )
    assert compare(broker, analysis, reference, policy(), now)[0] == "UNAVAILABLE"
    assert compare(broker, analysis, reference, approved, now)[0] == "VERIFIED"
    unbound = broker.model_copy(update={"capture_challenge": None, "capture_after_utc": None})
    assert compare(unbound, analysis, reference, approved, now)[0] == "UNAVAILABLE"
    assert not Journal(tmp_path / "unbound.db").reserve_alert(
        analysis, unbound, alert_policy(
            host_clock_proof_id="synthetic-host-clock-proof",
            max_host_observation_seconds=2,
            max_host_clock_drift_seconds=Decimal("0.1"),
        ), now
    )
    assert quote_eligibility(broker, analysis.entry, approved, now=now) == "UNAPPROVED"
    assert compare(broker, analysis, reference, approved.model_copy(update={
        "broker_utc_offset_seconds": 3600,
    }), now)[0] != "VERIFIED"
    assert compare(broker.model_copy(update={
        "host_monotonic_elapsed_ns": 5_000_000_000,
    }), analysis, reference, approved, now)[0] == "UNAVAILABLE"
    assert compare(broker, analysis, reference, approved, NOW + timedelta(seconds=31))[0] == "STALE"
    journal = Journal(tmp_path / "witness.db")
    assert journal.ingest(broker)
    monkeypatch.setattr(gold_api, "_policy", lambda: approved)
    assert gold_api._status(journal, NOW + timedelta(seconds=31))["verification"] == "STALE"
    alert_approved = alert_policy(
        host_clock_proof_id="synthetic-host-clock-proof",
        max_host_observation_seconds=2,
        max_host_clock_drift_seconds=Decimal("0.1"),
    )
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    assert journal.reserve_alert(analysis, broker, alert_approved, now)
    assert not journal.reserve_alert(analysis, broker, alert_approved, now)
    outbox = tmp_path / "synthetic-handoff.txt"
    assert journal.export_one(outbox, alert_approved, now)
    assert "obs=" in outbox.read_text()
    assert not journal.export_one(tmp_path / "duplicate.txt", alert_approved, now)
    with pytest.raises(ValueError):
        policy(host_clock_proof_id="incomplete")


@pytest.mark.parametrize("basis", ["BID", "LAST"])
def test_witnessed_bridge_to_web_check_uses_mock_reference_and_disabled_delivery(
    monkeypatch, tmp_path: Path, basis: str
):
    now = NOW + timedelta(seconds=2)

    class Clock(datetime):
        current = NOW

        @classmethod
        def now(cls, tz=None):
            return cls.current

    _, reference = build()
    broker = evidence(
        chart_price_basis=basis,
        terminal_capture_utc=None,
        host_observed_before_utc=NOW,
        host_observed_after_utc=NOW + timedelta(seconds=1),
        host_monotonic_elapsed_ns=1_000_000_000,
        bridge_read_before_utc=NOW + timedelta(milliseconds=100),
        bridge_read_after_utc=NOW + timedelta(milliseconds=200),
        file_modified_utc=NOW,
        open=reference.open, high=reference.high,
        low=reference.low, close=reference.close,
    )
    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", Gateway)
    monkeypatch.setattr(gold_api, "_policy", lambda: alert_policy(
        chart_price_basis=basis,
        host_clock_proof_id="synthetic-host-clock-proof",
        max_host_observation_seconds=2,
        max_host_clock_drift_seconds=Decimal("0.1"),
    ))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    owner = {"Authorization": "Bearer " + "o" * 32}
    bridge = {"Authorization": "Bearer " + "b" * 32}
    issued = client.post("/api/local/gold/challenge", headers=bridge).json()
    Clock.current = now
    bound = broker.model_copy(update={"capture_challenge": issued["challenge"]})
    assert client.post("/api/local/gold/evidence", headers=bridge,
                       json=bound.model_dump(mode="json")).status_code == 200
    checked = client.post("/api/local/gold/check", headers=owner).json()
    assert checked["verification"] == "VERIFIED"
    assert checked["broker"]["capture_after_utc"] == NOW.isoformat()
    assert checked["broker"]["terminal_capture_utc"] is None
    assert checked["broker"]["chart_price_basis"] == basis
    assert Journal(tmp_path / "gold.db").latest().chart_price_basis == basis
    assert checked["reference"]["price_basis"] == basis
    assert checked["broker_evidence_status"] == "BROKER_EVIDENCE_VALID"
    assert checked["reference_status"] == "REFERENCE_AGREEMENT"
    assert checked["trade_eligible"] is False
    assert checked["signed_differences"] == {key: "0" for key in ("open", "high", "low", "close")}
    assert checked["broker"]["host_observed_before_utc"] == NOW.isoformat()
    assert checked["alert"] == "SUPPRESSED"
    assert checked["delivery"] == "DISABLED"
    assert client.post("/api/local/gold/start", headers=owner).json()["running"] is True
    assert client.post("/api/local/gold/stop", headers=owner).json()["running"] is False
    assert client.post("/api/local/gold/failure", headers=bridge,
                       json={"reason": "INVALID_SNAPSHOT"}).status_code == 200
    assert client.get("/api/local/gold", headers=owner).json()["broker"] is None


def test_cached_verified_and_export_expire_at_tick_boundary(monkeypatch, tmp_path: Path):
    observed = NOW + timedelta(seconds=30)

    class Clock(datetime):
        current = observed

        @classmethod
        def now(cls, tz=None):
            return cls.current

    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", Gateway)
    monkeypatch.setattr(gold_api, "_policy", lambda: alert_policy())
    journal = Journal(tmp_path / "gold.db")
    analysis, reference = build()
    broker = evidence(
        tick_time_server=(NOW + timedelta(seconds=1)).replace(tzinfo=None),
        bridge_read_before_utc=observed - timedelta(seconds=2),
        bridge_read_after_utc=observed,
        file_modified_utc=observed - timedelta(seconds=2),
        open=reference.open,
        high=reference.high,
        low=reference.low,
        close=reference.close,
    )
    assert journal.ingest(broker)
    assert gold_api.check(journal)["verification"] == "VERIFIED"
    assert gold_api._status(journal, observed + timedelta(seconds=1))["verification"] == "VERIFIED"
    expired = gold_api._status(journal, observed + timedelta(seconds=2))
    assert expired["verification"] == "STALE"
    assert expired["quote_eligibility"] == "STALE"
    journal.set_running(True, observed, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, observed)
    assert journal.reserve_alert(analysis, broker, alert_policy(), observed)
    assert not journal.export_one(
        tmp_path / "too-late.txt", alert_policy(), observed + timedelta(seconds=2)
    )
    assert not (tmp_path / "too-late.txt").exists()
    Clock.current = observed + timedelta(seconds=2)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    owner = {"Authorization": "Bearer " + "o" * 32}
    journal.set_running(False)
    assert client.post("/api/local/gold/start", headers=owner).status_code == 409


def test_replay_out_of_order_cooldown_and_durable_dedup(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    first = evidence()
    assert journal.ingest(first)
    assert not journal.ingest(first)
    assert not journal.ingest(
        evidence(
            nonce="abcdef0123456789abcdef0123456789",
            bridge_read_after_utc=NOW - timedelta(seconds=1),
        )
    )
    assert Journal(tmp_path / "gold.db").latest() == first
    analysis, _ = build()
    assert analysis.direction.value == "BUY"
    journal.set_running(True, NOW, 1200)
    assert not journal.reserve_alert(analysis, first, alert_policy(), NOW)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)  # synthetic binding only
    assert journal.reserve_alert(analysis, first, alert_policy(), NOW)
    assert not Journal(tmp_path / "gold.db").reserve_alert(analysis, first, alert_policy(), NOW)
    with journal.open() as db:
        assert db.execute("SELECT delivery FROM alerts").fetchone()[0] == "DISABLED"
    journal.set_consent(False)
    assert not journal.export_one(tmp_path / "terminal.txt", alert_policy(), NOW)
    journal.set_consent(True)
    assert not journal.export_one(tmp_path / "terminal.txt", alert_policy(), NOW)
    export_journal = Journal(tmp_path / "export.db")
    assert export_journal.ingest(first)
    export_journal.set_running(True, NOW, 1200)
    export_journal.set_consent(True)
    export_journal.record_owner_attested_binding("a" * 64, NOW)
    assert export_journal.reserve_alert(analysis, first, alert_policy(), NOW)
    assert export_journal.export_one(tmp_path / "terminal.txt", alert_policy(), NOW)
    assert "decision support BUY" in (tmp_path / "terminal.txt").read_text()
    assert "TWELVE_DATA" in (tmp_path / "terminal.txt").read_text()
    assert "bid=" in (tmp_path / "terminal.txt").read_text()
    assert not export_journal.export_one(tmp_path / "other.txt", alert_policy(), NOW)


def test_no_trade_cooldown_and_expired_outbox(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    first = evidence()
    assert journal.ingest(first)
    journal.set_running(True, NOW, 1200)
    journal.record_owner_attested_binding("a" * 64, NOW)
    analysis, _ = build()
    assert not journal.reserve_alert(analysis, first, alert_policy(), NOW)  # opt-in OFF
    journal.set_consent(True)
    no_trade = analysis.model_copy(update={"direction": type(analysis.direction).NO_TRADE})
    assert not journal.reserve_alert(no_trade, first, alert_policy(), NOW)
    assert journal.reserve_alert(analysis, first, alert_policy(cooldown_seconds=1200), NOW)
    next_bar = analysis.model_copy(
        update={
            "latest_observation": NOW.isoformat().replace("+00:00", "Z"),
            "generated_at": NOW + timedelta(minutes=15),
        }
    )
    later = NOW + timedelta(minutes=15)
    second = evidence(
        nonce="abcdef0123456789abcdef0123456789",
        bridge_read_before_utc=later - timedelta(seconds=2),
        bridge_read_after_utc=later,
        file_modified_utc=later - timedelta(seconds=2),
        tick_time_server=later.replace(tzinfo=None),
        closed_open_server=NOW.replace(tzinfo=None),
        running_open_server=later.replace(tzinfo=None),
    )
    assert journal.ingest(second)
    journal.set_running(True, later, 1200)
    assert not journal.reserve_alert(
        next_bar, second, alert_policy(cooldown_seconds=1200), later
    )
    assert not journal.export_one(tmp_path / "expired.txt", alert_policy(), later)


def test_manual_session_expires_and_stop_cancels_pending(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    first = evidence()
    assert journal.ingest(first)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    journal.set_running(True, NOW, 20)
    assert journal.running(NOW + timedelta(seconds=19))
    assert not journal.running(NOW + timedelta(seconds=21))
    analysis, _ = build()
    assert journal.reserve_alert(analysis, first, alert_policy(), NOW)
    journal.set_running(False)
    assert not journal.export_one(tmp_path / "terminal.txt", alert_policy(), NOW)


def test_completed_candle_event_expiry_blocks_reservation(tmp_path: Path):
    later = NOW + timedelta(seconds=61)
    broker = evidence(
        bridge_read_before_utc=later - timedelta(seconds=2),
        bridge_read_after_utc=later,
        file_modified_utc=later - timedelta(seconds=2),
        tick_time_server=later.replace(tzinfo=None),
    )
    analysis, _ = build()
    fresh_decision = analysis.model_copy(update={"generated_at": later})
    approved = alert_policy(
        max_quote_age_seconds=120,
        max_bar_age_seconds=120,
        max_reference_age_seconds=120,
    )
    journal = Journal(tmp_path / "gold.db")
    assert journal.ingest(broker)
    journal.set_running(True, later, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    assert not journal.reserve_alert(fresh_decision, broker, approved, later)


def test_local_api_disabled_auth_and_consent(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    owner = {"Authorization": "Bearer " + "o" * 32}
    bridge = {"Authorization": "Bearer " + "b" * 32}
    assert client.get("/api/local/gold", headers=owner).status_code == 404
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    remote = TestClient(app, base_url="http://127.0.0.1", client=("192.0.2.1", 12345))
    assert remote.get("/api/local/gold", headers=owner).status_code == 403
    assert client.get("/api/local/gold", headers=bridge).status_code == 401
    assert (
        client.post(
            "/api/local/gold/evidence", headers=owner, json=evidence().model_dump(mode="json")
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/local/gold/evidence", headers=bridge,
            json=evidence(terminal_capture_utc=None).model_dump(mode="json")
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/local/gold/evidence", headers=bridge,
            json=evidence(terminal_capture_utc=None).model_dump(mode="json")
        ).status_code
        == 409
    )
    assert client.get("/api/local/gold", headers=owner).json()["broker"] is None
    raw = (
        evidence()
        .model_dump_json()
        .replace('"server":"Monex-Demo"', '"server":"Other","server":"Monex-Demo"')
    )
    assert client.post("/api/local/gold/evidence", headers=bridge, content=raw).status_code == 422
    invalid_basis = evidence(terminal_capture_utc=None).model_dump(mode="json")
    invalid_basis["chart_price_basis"] = "MID"
    assert client.post("/api/local/gold/evidence", headers=bridge,
                       json=invalid_basis).status_code == 422
    assert client.get("/api/local/gold", headers=owner).json()["broker"] is None
    assert client.post("/api/local/gold/start", headers=owner).status_code == 409
    assert (
        client.post("/api/local/gold/consent", headers=owner, json={"enabled": True}).json()[
            "consent"
        ]
        is True
    )
    assert client.post("/api/local/gold/stop", headers=owner).json()["running"] is False
    assert client.get("/api/local/gold", headers=owner).json()["device_bound"] is False


def test_offline_http_check_alert_is_silent_durable_and_requires_binding(
    monkeypatch, tmp_path: Path
):
    class Clock(datetime):
        current = NOW

        @classmethod
        def now(cls, tz=None):
            return cls.current

    class MovingGateway(Gateway):
        def fetch(self, *_args, **_kwargs):
            shift = Clock.current - NOW
            return tuple(
                bar.model_copy(update={"open_time": bar.open_time + shift})
                for bar in super().fetch()
            )

    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", MovingGateway)
    monkeypatch.setattr(gold_api, "_policy", alert_policy)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    journal = Journal(tmp_path / "gold.db")
    _, reference = build()
    assert journal.ingest(
        evidence(open=reference.open, high=reference.high, low=reference.low, close=reference.close)
    )
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    headers = {"Authorization": "Bearer " + "o" * 32}
    first = client.post("/api/local/gold/check", headers=headers).json()
    assert first["verification"] == "VERIFIED"
    assert first["alert"] == "SUPPRESSED"  # opt-in and pairing absent
    assert client.get("/api/local/gold", headers=headers).json()["verification"] == "VERIFIED"
    assert client.post("/api/local/gold/start", headers=headers).json()["running"] is True
    assert client.post("/api/local/gold/start", headers=headers).status_code == 409
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)  # synthetic pairing only
    assert client.post("/api/local/gold/check", headers=headers).json()["alert"] == "SUPPRESSED"
    with journal.open() as db:
        assert db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0
    Clock.current = NOW + timedelta(minutes=15)
    new_bar = evidence(
        nonce="abcdef0123456789abcdef0123456789",
        bridge_read_before_utc=Clock.current - timedelta(seconds=2),
        bridge_read_after_utc=Clock.current,
        file_modified_utc=Clock.current - timedelta(seconds=2),
        tick_time_server=Clock.current.replace(tzinfo=None),
        closed_open_server=NOW.replace(tzinfo=None),
        running_open_server=Clock.current.replace(tzinfo=None),
        open=reference.open,
        high=reference.high,
        low=reference.low,
        close=reference.close,
    )
    assert journal.ingest(new_bar)
    assert journal.refresh_running(
        Clock.current, alert_policy().max_monitor_gap_seconds, new_bar.bridge_read_after_utc
    )
    eligible = gold_api.check(journal, new_candle_event=True)
    assert eligible["alert"] == "RESERVED_DISABLED"
    assert eligible["delivery"] == "DISABLED"
    assert client.post("/api/local/gold/check", headers=headers).json()["alert"] == "SUPPRESSED"
    with journal.open() as db:
        assert db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 1
    stopped = client.post("/api/local/gold/stop", headers=headers).json()
    assert stopped["running"] is False
    assert stopped["verification"] == "VERIFIED"
    assert stopped["alert"] == "SUPPRESSED"
    assert not journal.export_one(tmp_path / "stopped.txt", alert_policy(), Clock.current)
    assert client.post("/api/local/gold/start", headers=headers).json()["running"] is True
    Clock.current += timedelta(seconds=1)
    same_bar = new_bar.model_copy(
        update={
            "nonce": "fedcba9876543210fedcba9876543210",
            "bridge_read_before_utc": Clock.current - timedelta(seconds=1),
            "bridge_read_after_utc": Clock.current,
            "file_modified_utc": Clock.current - timedelta(seconds=1),
            "tick_time_server": Clock.current.replace(tzinfo=None),
            "terminal_capture_utc": Clock.current,
            "tick_time_msc_raw": new_bar.tick_time_msc_raw + 1000,
            "snapshot_sha256": f"{new_bar.tick_time_msc_raw + 1000:064x}",
        }
    )
    assert journal.ingest(same_bar)
    assert journal.refresh_running(
        Clock.current, alert_policy().max_monitor_gap_seconds, same_bar.bridge_read_after_utc
    )
    refreshed = gold_api.check(journal, new_candle_event=False)
    assert refreshed["alert"] == "SUPPRESSED"
    assert not journal.export_one(tmp_path / "refreshed.txt", alert_policy(), Clock.current)
    assert not journal.ingest(same_bar)

    class FailingGateway:
        def fetch(self, *_args, **_kwargs):
            raise RuntimeError("synthetic provider failure")

    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", FailingGateway)
    failed = client.post("/api/local/gold/check", headers=headers).json()
    assert failed["verification"] == "UNAVAILABLE"
    assert failed["running"] is False
    assert not journal.export_one(tmp_path / "terminal.txt", alert_policy(), Clock.current)
    journal.set_consent(False)
    assert client.get("/api/local/gold", headers=headers).json()["alert"] == "NONE"
    monkeypatch.setattr(gold_api, "_policy", lambda: None)
    assert client.get("/api/local/gold", headers=headers).json()["verification"] == "UNAVAILABLE"
