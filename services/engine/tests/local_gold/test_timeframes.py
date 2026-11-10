"""G3/G4: independently validated M15 and H1 monitoring, offline and synthetic.

Covers only what G3/G4 added: H1 completed-bar detection, a per-timeframe
journal identity, per-timeframe policy, missed-bar audit and the unwired
H1-filter veto contract. Everything else is the accepted MVP2 suite.
"""

from __future__ import annotations

import ast
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import local_gold_veto as veto
from app.api import local_gold as gold_api
from app.api.cross_asset_analysis_service import CrossAssetAnalysisService
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.local_gold import (
    MISSED_REASON,
    MISSED_ROW_LIMIT,
    TIMEFRAME_REASON,
    BrokerEvidence,
    Journal,
    broker_freshness,
    completed_bar,
    policy_fingerprint,
)
from app.local_gold_cycle import POLICY_TIMEFRAME_REASON, CandleMismatch, run_cycle
from app.main import app
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle
from tests.local_gold.test_local_gold import NOW, alert_policy, evidence
from tests.local_gold.test_monitor_cycle import (  # noqa: F401 - autouse fixture
    BAR,
    alerts,
    armed,
    checked,
    cycles,
    no_acquisition,
)

H1_BAR = datetime(2026, 9, 23, 11, tzinfo=UTC)  # the H1 candle completed at NOW


def h1_evidence(**updates) -> BrokerEvidence:
    row = dict(
        timeframe="H1",
        closed_open_server=H1_BAR.replace(tzinfo=None),
        running_open_server=NOW.replace(tzinfo=None),
    )
    row.update(updates)
    return evidence(**row)


def h1_policy(**updates):
    return alert_policy(timeframe="H1", approval_id="synthetic-h1-approval", **updates)


class H1Gateway:
    def fetch(self, *_args, **_kwargs):
        start = H1_BAR - timedelta(hours=59)
        return tuple(
            CrossAssetCandle(
                provider=CrossAssetProviderId.TWELVE_DATA,
                instrument="XAUUSD",
                asset_class="METAL",
                timeframe="H1",
                open_time=start + timedelta(hours=index),
                open=Decimal("2500") + index,
                high=Decimal("2503") + index,
                low=Decimal("2499") + index,
                close=Decimal("2502") + index,
                volume=None,
                is_closed=True,
            )
            for index in range(60)
        )


def h1_armed(tmp_path: Path) -> Journal:
    journal = Journal(tmp_path / "gold-h1.db", "H1")
    assert journal.ingest(h1_evidence())
    journal.set_running(True, NOW, 3600)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    return journal


def h1_checked(journal: Journal, policy=None) -> None:
    """The view an H1 Check Now leaves behind, from the real canonical service."""
    analysis = CrossAssetAnalysisService(H1Gateway(), clock=lambda: NOW).build(
        instrument="XAUUSD",
        timeframe="H1",
        style=TradingStyle.DAY_TRADE,
        strategy=StrategyFamily.TREND_FOLLOWING,
    ).analysis
    assert analysis.timeframe == "H1"
    assert analysis.direction.value == "BUY"
    broker = journal.latest()
    assert broker is not None
    journal.save_checked(
        {
            "verification": "VERIFIED",
            "reason": "Approved H1 broker comparison passed",
            "decision": {
                "direction": "BUY",
                "generated_at": analysis.generated_at.isoformat(),
                "latest_observation": analysis.latest_observation,
            },
            "checked_at_utc": NOW.isoformat(),
            "evidence_nonce": broker.nonce,
            "policy_fingerprint": policy_fingerprint(policy or h1_policy()),
        },
        analysis,
    )


# ------------------------------------------------------- completed-bar detection


@pytest.mark.parametrize(
    ("now", "m15", "h1"),
    [
        (NOW, "11:45", "11:00"),
        (NOW + timedelta(minutes=14, seconds=59), "11:45", "11:00"),
        (NOW + timedelta(minutes=15), "12:00", "11:00"),
        (NOW + timedelta(minutes=59, seconds=59), "12:30", "11:00"),
        (NOW + timedelta(hours=1), "12:45", "12:00"),
        (datetime(2026, 9, 24, 0, 5, tzinfo=UTC), "23:45", "23:00"),
    ],
)
def test_each_timeframe_detects_its_own_completed_bar(now, m15, h1):
    assert completed_bar(now).strftime("%H:%M") == m15
    assert completed_bar(now, "M15") == completed_bar(now)
    assert completed_bar(now, "H1").strftime("%H:%M") == h1


def test_an_unmonitored_timeframe_is_refused():
    with pytest.raises(ValueError):
        completed_bar(NOW, "D1")
    with pytest.raises(ValueError):
        Journal(Path("/nonexistent/never-created.db"), "M5")


def test_h1_evidence_must_sit_on_h1_boundaries():
    assert h1_evidence().timeframe == "H1"
    with pytest.raises(ValueError):  # an M15 boundary is not an H1 one
        h1_evidence(closed_open_server=(NOW - timedelta(minutes=15)).replace(tzinfo=None))
    with pytest.raises(ValueError):
        evidence(timeframe="D1")


# ----------------------------------------------------------- identity and policy


def test_a_journal_keeps_the_timeframe_it_was_created_with(tmp_path: Path):
    Journal(tmp_path / "h1.db", "H1")
    Journal(tmp_path / "m15.db")
    with pytest.raises(ValueError):
        Journal(tmp_path / "h1.db")
    with pytest.raises(ValueError):
        Journal(tmp_path / "m15.db", "H1")
    # A journal from before G3/G4 holds M15 history: it is never adopted as H1.
    legacy = armed(tmp_path, name="legacy.db")
    with legacy.open() as db:
        db.execute("DELETE FROM state WHERE key='timeframe'")
    with pytest.raises(ValueError):
        Journal(tmp_path / "legacy.db", "H1")
    assert Journal(tmp_path / "legacy.db").timeframe == "M15"


def test_evidence_never_lands_in_another_timeframes_journal(tmp_path: Path):
    assert not Journal(tmp_path / "h1.db", "H1").ingest(evidence())
    assert not Journal(tmp_path / "m15.db").ingest(h1_evidence())


def test_an_m15_approval_never_authorizes_h1(tmp_path: Path):
    journal = h1_armed(tmp_path)
    h1_checked(journal)
    assert broker_freshness(h1_evidence(), alert_policy(), NOW) == TIMEFRAME_REASON

    outcome = run_cycle(journal, alert_policy, clock=lambda: NOW)

    assert (outcome["verification"], outcome["reason"]) == (
        "UNAVAILABLE",
        POLICY_TIMEFRAME_REASON,
    )
    assert outcome["direction"] == "NONE"
    assert alerts(journal) == []


# ------------------------------------------------------- independent monitoring


def test_an_h1_cycle_verifies_and_reserves_on_its_own_ledger(tmp_path: Path):
    journal = h1_armed(tmp_path)
    h1_checked(journal)

    outcome = run_cycle(journal, h1_policy, clock=lambda: NOW)

    assert outcome["bar_open_utc"] == H1_BAR.isoformat()
    assert (outcome["verification"], outcome["reason"], outcome["direction"]) == (
        "VERIFIED",
        "Approved H1 broker comparison passed",
        "BUY",
    )
    assert outcome["alert"] == "RESERVED_DISABLED"
    assert outcome["delivery"] == "DISABLED"
    # A second H1 cycle in the same hour is a duplicate, never a second alert.
    later = NOW + timedelta(minutes=30)
    assert run_cycle(journal, h1_policy, clock=lambda: later)["cycle"] == "DUPLICATE"
    assert len(alerts(journal)) == 1


def test_m15_and_h1_never_suppress_or_deduplicate_each_other(tmp_path: Path):
    m15 = armed(tmp_path)
    checked(m15)
    h1 = h1_armed(tmp_path)
    # An H1 cooldown that would refuse anything reserved on a shared ledger
    # within the last day — including the M15 alert reserved just before it.
    long_cooldown = lambda: h1_policy(cooldown_seconds=86400)  # noqa: E731
    h1_checked(h1, long_cooldown())

    assert run_cycle(m15, alert_policy, clock=lambda: NOW)["alert"] == "RESERVED_DISABLED"
    assert run_cycle(h1, long_cooldown, clock=lambda: NOW)["alert"] == "RESERVED_DISABLED"
    # Stopping M15 cancels M15's pending alert and nothing of H1's.
    m15.set_running(False)
    assert [row[1] for row in alerts(m15)] == ["CANCELLED"]
    assert [row[1] for row in alerts(h1)] == ["DISABLED"]
    assert h1.running(NOW) and not m15.running(NOW)
    # Distinct bar identities, so neither alert can collide with the other.
    assert alerts(m15)[0][0] != alerts(h1)[0][0]
    assert m15.last_processed_bar() == BAR
    assert h1.last_processed_bar() == H1_BAR


def test_a_named_candle_must_be_the_journal_timeframes_candle(tmp_path: Path):
    journal = Journal(tmp_path / "h1.db", "H1")
    with pytest.raises(CandleMismatch):
        run_cycle(journal, lambda: None, clock=lambda: NOW, bar_open_utc=BAR)
    assert cycles(journal) == []


# ------------------------------------------------------------------ missed bars


def test_missed_bars_are_audited_never_caught_up(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    run_cycle(journal, lambda: None, clock=lambda: NOW)
    later = NOW + timedelta(minutes=45)

    outcome = run_cycle(journal, lambda: None, clock=lambda: later)

    assert outcome["bar_open_utc"] == completed_bar(later).isoformat()
    rows = cycles(journal)
    assert [row[1] for row in rows] == ["UNAVAILABLE", "MISSED", "MISSED", "UNAVAILABLE"]
    assert [row[0] for row in rows[1:3]] == [
        (BAR + timedelta(minutes=15)).isoformat(),
        (BAR + timedelta(minutes=30)).isoformat(),
    ]
    assert all(row[2:5] == (MISSED_REASON, "NONE", "NONE") for row in rows[1:3])


def test_h1_missed_bars_count_hours_and_a_long_outage_is_capped(tmp_path: Path):
    h1 = Journal(tmp_path / "h1.db", "H1")
    run_cycle(h1, lambda: None, clock=lambda: NOW)
    run_cycle(h1, lambda: None, clock=lambda: NOW + timedelta(hours=3))
    assert [row[1] for row in cycles(h1)].count("MISSED") == 2

    m15 = Journal(tmp_path / "m15.db")
    run_cycle(m15, lambda: None, clock=lambda: NOW)
    run_cycle(m15, lambda: None, clock=lambda: NOW + timedelta(days=4))
    missed = [row for row in cycles(m15) if row[1] == "MISSED"]
    assert len(missed) == MISSED_ROW_LIMIT
    # The most recent candles are the ones kept.
    last_missed = completed_bar(NOW + timedelta(days=4)) - timedelta(minutes=15)
    assert missed[-1][0] == last_missed.isoformat()


# ------------------------------------------------------------------ HTTP routing


def client(monkeypatch, tmp_path: Path, *, h1_db: str | None = "gold-h1.db") -> TestClient:
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_ENABLED", "true")
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_DB", str(tmp_path / "gold.db"))
    if h1_db is None:
        monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_H1_DB", raising=False)
    else:
        monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_H1_DB", str(tmp_path / h1_db))
    monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_APPROVED_POLICY", raising=False)
    monkeypatch.delenv("VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY", raising=False)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", "o" * 32)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))


OWNER = {"authorization": f"Bearer {'o' * 32}"}
BRIDGE = {"authorization": f"Bearer {'b' * 32}"}


def test_h1_routes_use_their_own_journal(monkeypatch, tmp_path: Path):
    http = client(monkeypatch, tmp_path)

    body = http.post("/api/local/gold/cycle?timeframe=H1", headers=OWNER).json()

    assert body["timeframe"] == "H1"
    assert body["bar_open_utc"] == completed_bar(datetime.now(UTC), "H1").isoformat()
    assert body["verification"] == "UNAVAILABLE"
    assert http.get("/api/local/gold", headers=OWNER).json()["cycles"] == []
    assert Journal(tmp_path / "gold-h1.db", "H1").last_processed_bar() is not None


def test_h1_is_unavailable_until_configured_and_never_shares_m15(monkeypatch, tmp_path):
    http = client(monkeypatch, tmp_path, h1_db=None)
    assert http.get("/api/local/gold?timeframe=H1", headers=OWNER).status_code == 503
    assert http.get("/api/local/gold?timeframe=D1", headers=OWNER).status_code == 422

    http = client(monkeypatch, tmp_path, h1_db="gold.db")
    assert http.get("/api/local/gold?timeframe=H1", headers=OWNER).status_code == 503
    assert http.get("/api/local/gold", headers=OWNER).status_code == 503


def test_an_m15_approval_file_is_not_read_as_h1(monkeypatch, tmp_path: Path):
    approval = tmp_path / "m15-policy.json"
    approval.write_text(alert_policy().model_dump_json())
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_APPROVED_POLICY", str(approval))
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY", str(approval))

    assert gold_api._read_policy("M15") == alert_policy()
    assert gold_api._h1_policy() is None


def test_h1_evidence_on_the_m15_route_invalidates_only_m15(monkeypatch, tmp_path: Path):
    http = client(monkeypatch, tmp_path)
    h1 = Journal(tmp_path / "gold-h1.db", "H1")
    assert h1.ingest(h1_evidence())

    answer = http.post(
        "/api/local/gold/evidence",
        headers=BRIDGE,
        content=h1_evidence(nonce="f" * 32, terminal_capture_utc=None).model_dump_json(),
    )

    assert answer.status_code == 422
    assert Journal(tmp_path / "gold.db").source_invalid()
    assert not h1.source_invalid()


# -------------------------------------------------------- H1 veto contract


def test_the_veto_contract_only_ever_withholds():
    m15_open = datetime(2026, 9, 23, 11, 45, tzinfo=UTC)  # closes 12:00
    agreeing = {"bar_open_utc": H1_BAR.isoformat(), "verification": "VERIFIED", "direction": "BUY"}

    assert veto.h1_veto("BUY", m15_open, agreeing) == (True, veto.PASS_REASON)
    assert veto.h1_veto("SELL", m15_open, agreeing) == (False, veto.DISAGREE_REASON)
    # Nothing to withhold and nothing is ever added.
    for direction in ("NO_TRADE", "NONE"):
        assert veto.h1_veto(direction, m15_open, agreeing) == (True, veto.NOT_DIRECTIONAL)
    # Fail closed.
    assert veto.h1_veto("BUY", m15_open, None) == (False, veto.MISSING_REASON)
    assert veto.h1_veto("BUY", m15_open, {**agreeing, "verification": "STALE"}) == (
        False,
        veto.UNVERIFIED_REASON,
    )
    assert veto.h1_veto("BUY", m15_open, {**agreeing, "bar_open_utc": "garbage"})[0] is False
    # No lookahead: at 11:30 close the 11:00 H1 candle is still running.
    early = datetime(2026, 9, 23, 11, 15, tzinfo=UTC)
    assert veto.h1_veto("BUY", early, agreeing) == (False, veto.MISMATCH_REASON)


def test_the_veto_contract_is_disabled_and_wired_nowhere():
    assert veto.ENABLED is False
    root = Path(gold_api.__file__).resolve().parents[1]
    for source in root.rglob("*.py"):
        if source.name == "local_gold_veto.py":
            continue
        for node in ast.walk(ast.parse(source.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert "local_gold_veto" not in (node.module or ""), source
                assert all(alias.name != "local_gold_veto" for alias in node.names), source
            if isinstance(node, ast.Import):
                assert all("local_gold_veto" not in alias.name for alias in node.names), source
