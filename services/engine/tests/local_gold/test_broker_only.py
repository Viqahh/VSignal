"""GOLD is broker-first: the monitored MT5 terminal is sufficient on its own.

A broker-only pass decides from the terminal's own completed bars and reaches
no provider. Its verdict is `BROKER_VERIFIED`, never `VERIFIED` -- nothing
corroborated the broker, so nothing may claim corroboration -- and because the
execution gate admits only `VERIFIED`, a broker-only decision can monitor and
report but can never become an order.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.api import local_gold as gold_api
from app.local_gold import (
    BROKER_CANDLE_DISAGREES,
    SCOPE_MISMATCH,
    BrokerEvidence,
    Journal,
    verify_broker_only,
)
from app.local_gold_auto import candidate
from app.local_gold_broker_data import (
    MINIMUM_BROKER_CANDLES,
    BrokerCandleGateway,
    InsufficientBrokerHistory,
)
from tests.local_gold.test_local_gold import NOW, alert_policy, evidence

STEP = timedelta(minutes=15)
#: The completed bar the newest capture is about.
LAST_BAR = NOW - STEP


def bar_price(moment: datetime, base: Decimal = Decimal("2500")) -> Decimal:
    """A bar's price from its own time, so a capture and an export of the
    same bar agree whatever order or count they were generated in."""
    return base + 100 - int((LAST_BAR - moment) / STEP)


def seed(journal: Journal, bars: int, *, base: Decimal = Decimal("2500")) -> BrokerEvidence:
    """`bars` consecutive completed M15 candles, captured one per bar.

    Each capture carries the bar that closed just before it, exactly as the EA
    exports it: `CopyRates(..., 0, 2, ...)`, the running bar and the one before.
    """
    last = None
    for index in range(bars):
        bar = LAST_BAR - STEP * (bars - 1 - index)
        # The bar closes and the next one opens at `at`; the tick that carries
        # the capture is the first of the new, running bar.
        at = bar + STEP
        tick = int(at.timestamp() * 1000)
        last = evidence(
            closed_open_server=bar.replace(tzinfo=None),
            running_open_server=at.replace(tzinfo=None),
            tick_time_server=at.replace(tzinfo=None),
            tick_time_msc_raw=tick,
            snapshot_sha256=f"{tick:064x}",
            nonce=f"{tick:032x}"[-32:],
            bridge_read_before_utc=at - timedelta(seconds=2),
            bridge_read_after_utc=at,
            file_modified_utc=at - timedelta(seconds=2),
            terminal_capture_utc=at,
            open=bar_price(bar, base), high=bar_price(bar, base) + 3,
            low=bar_price(bar, base) - 1, close=bar_price(bar, base) + 2,
        )
        assert journal.ingest(last)
    assert last is not None
    return last


def decide(journal: Journal, policy, *, at: datetime):
    """The broker-only analysis, built from the journal's own candles."""
    from app.api.cross_asset_analysis_service import CrossAssetAnalysisService
    from app.multi_strategy.domain import StrategyFamily
    from app.trading_modes.domain import TradingStyle

    build = CrossAssetAnalysisService(
        BrokerCandleGateway(journal, policy), clock=lambda: at
    ).build(
        instrument=policy.instrument, timeframe=policy.timeframe,
        style=TradingStyle.DAY_TRADE, strategy=StrategyFamily.TREND_FOLLOWING,
    )
    newest = next(bar for bar in reversed(build.observations) if bar.is_closed)
    return build, newest


def test_the_broker_is_its_own_market_data(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    capture = seed(journal, MINIMUM_BROKER_CANDLES)
    build, newest = decide(journal, policy, at=NOW)
    assert build.analysis.provider == "MT5_BROKER"
    assert newest.provider.value == "MT5_BROKER"
    assert newest.open_time == LAST_BAR
    status, reason, details = verify_broker_only(
        capture, build.analysis, newest, policy, NOW
    )
    assert status == "BROKER_VERIFIED"
    assert details["broker_evidence_status"] == "BROKER_EVIDENCE_VALID"
    # Nothing corroborated anything, and the view says exactly that.
    assert details["reference_status"] == "NOT_COMPARED"
    assert details["decision_source"]["provider"] == "MT5_BROKER"
    assert details["decision_source"]["price_basis"] == "BID"
    assert "price_differences" not in details
    assert reason


def test_too_little_history_refuses_to_decide_rather_than_deciding_badly(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    seed(journal, MINIMUM_BROKER_CANDLES - 1)
    with pytest.raises(InsufficientBrokerHistory) as shortfall:
        decide(journal, alert_policy(), at=NOW)
    assert str(MINIMUM_BROKER_CANDLES) in str(shortfall.value)


def test_a_gap_in_the_series_is_not_papered_over(tmp_path: Path):
    """Indicators read bars as consecutive periods; a hole is not a bar."""
    journal = Journal(tmp_path / "gold.db")
    seed(journal, MINIMUM_BROKER_CANDLES)
    policy = alert_policy()
    # Remove one bar from the middle: the newest unbroken run is now short.
    with journal.open() as db:
        cut = (LAST_BAR - STEP * 10).replace(tzinfo=None).isoformat()
        db.execute("DELETE FROM candles WHERE bar_open_server=?", (cut,))
    with pytest.raises(InsufficientBrokerHistory):
        decide(journal, policy, at=NOW)


def test_a_broker_only_decision_is_never_executable(tmp_path: Path):
    """The whole point: monitoring authorization is not trading authorization."""
    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    seed(journal, MINIMUM_BROKER_CANDLES)
    with journal.open() as db:
        db.execute(
            "INSERT INTO cycles (bar_open,recorded,verification,reason,direction,alert,session)"
            " VALUES (?,?,?,?,?,?,?)",
            (LAST_BAR.isoformat(), NOW.isoformat(), "BROKER_VERIFIED", "broker only",
             "BUY", "SUPPRESSED", "RUNNING"),
        )
    signal, state, detail = candidate(journal, "M15", NOW, policy)
    assert signal is None
    assert state == "NOT_VERIFIED"
    assert "BROKER_VERIFIED" in detail


@pytest.mark.parametrize(
    "mismatch,expected",
    [({"server": "Other-Demo"}, SCOPE_MISMATCH),
     ({"symbol": "XAUUSD"}, SCOPE_MISMATCH)],
)
def test_the_approved_scope_still_binds_a_broker_only_pass(
    tmp_path: Path, mismatch: dict, expected: str
):
    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    capture = seed(journal, MINIMUM_BROKER_CANDLES)
    build, newest = decide(journal, policy, at=NOW)
    status, reason, _ = verify_broker_only(
        capture.model_copy(update=mismatch), build.analysis, newest, policy, NOW
    )
    assert status == "MISMATCH" and reason == expected


def test_the_decision_candle_must_be_the_captured_candle(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    capture = seed(journal, MINIMUM_BROKER_CANDLES)
    build, newest = decide(journal, policy, at=NOW)
    moved = capture.model_copy(update={"close": capture.close + Decimal("1")})
    status, reason, _ = verify_broker_only(moved, build.analysis, newest, policy, NOW)
    assert status == "MISMATCH" and reason == BROKER_CANDLE_DISAGREES


def test_a_stale_capture_is_stale_on_the_broker_only_path_too(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    capture = seed(journal, MINIMUM_BROKER_CANDLES)
    build, newest = decide(journal, policy, at=NOW)
    late = NOW + timedelta(seconds=policy.max_quote_age_seconds + 1)
    status, _, _ = verify_broker_only(capture, build.analysis, newest, policy, late)
    assert status != "BROKER_VERIFIED"


def test_broker_candles_can_never_satisfy_the_provider_comparison(tmp_path: Path):
    """`compare` demands a Twelve Data reference, so broker bars cannot pass it."""
    from app.local_gold import compare

    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    capture = seed(journal, MINIMUM_BROKER_CANDLES)
    build, newest = decide(journal, policy, at=NOW)
    status, reason, _ = compare(capture, build.analysis, newest, policy, NOW)
    assert status == "MISMATCH"
    assert reason == "Wrong final decision source"


def test_check_runs_broker_only_end_to_end_without_a_provider(monkeypatch, tmp_path: Path):
    """M15 produces a decision and a /gold view with no provider in reach."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    class NoProvider:
        def __init__(self):
            raise AssertionError("broker-only monitoring must not reach a provider")

    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    seed(journal, MINIMUM_BROKER_CANDLES)
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", NoProvider)
    monkeypatch.setenv(gold_api.MARKET_DATA_ENV, gold_api.BROKER_FIRST)

    view = gold_api.check(journal, new_candle_event=True, policy_source=lambda: policy)
    assert view["verification"] == "BROKER_VERIFIED"
    assert view["market_data_provenance"] == "MT5_BROKER"
    assert view["reference_status"] == "NOT_COMPARED"
    assert view["decision"]["direction"] in ("BUY", "SELL", "NO_TRADE")
    assert view["decision"]["latest_observation"] == LAST_BAR.isoformat().replace("+00:00", "Z")
    assert view["reference"]["provider"] == "MT5_BROKER"
    # Monitoring runs; alerting and delivery stay off.
    assert view["running"] is True
    assert view["alert"] == "SUPPRESSED"


def test_broker_first_demo_approval_drives_one_paper_entry_and_owned_timed_close(
    monkeypatch, tmp_path: Path,
):
    from app.local_gold_auto import auto_tick
    from app.local_gold_broker import SimulatedBook, SimulatedBroker
    from app.local_gold_cycle import run_cycle
    from app.local_gold_exec import ExecSettings, ExecStore, close_expired_positions
    from app.platform.demo_bridge import BrokerFirstExecutionApproval

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    seed(journal, MINIMUM_BROKER_CANDLES)
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "_broker_first", lambda: True)
    view = gold_api.check(journal, new_candle_event=True, policy_source=lambda: policy)
    assert view["verification"] == "BROKER_VERIFIED"
    assert run_cycle(journal, lambda: policy, clock=lambda: NOW)["direction"] == "BUY"

    store = ExecStore(journal.open)
    store.set_killed(False)
    settings = ExecSettings(mode="SIMULATED", auto_execute=True, exit_mode="DYNAMIC",
                            close_after_24h=True, max_concurrent=2)
    store.save_settings(settings)
    book = SimulatedBook(journal.open)
    book.reset(Decimal("10000"))
    broker = SimulatedBroker(book, now=NOW)
    args = dict(store=store, broker=broker, journals={"M15": journal, "H1": None},
                policies={"M15": policy, "H1": None}, now=NOW)
    assert auto_tick(**args)["timeframes"]["M15"]["state"] == "NOT_VERIFIED"
    # The proposed observation reads this same decision and authorizes nothing.
    from app.platform.alert_events import broker_signal

    offered, _, _ = candidate(journal, "M15", NOW, policy, broker_first=True)
    seen: list[dict] = []
    broker_signal(offered, policy, "M15", NOW, lambda **event: seen.append(event))
    assert [event["kind"] for event in seen] == ["BROKER_SIGNAL_OBSERVED"]
    assert seen[0]["context"]["execution_authorized"] is False
    assert store.orders() == []
    assert auto_tick(**args)["timeframes"]["M15"]["state"] == "NOT_VERIFIED"
    approval = BrokerFirstExecutionApproval(
        user_id="a" * 32, device_id="device-0123456789", account_masked="****123",
        server="Monex-Demo", symbol="XAUUSD.m", timeframes=("M15", "H1"),
        target="SIMULATED", review_id="phase3-offline-review",
        valid_from_utc=NOW-timedelta(minutes=1), valid_until_utc=NOW+timedelta(hours=2),
        max_lot=Decimal("0.10"), max_concurrent=2,
    )
    result = auto_tick(**args, broker_first_approval=approval)
    assert result["timeframes"]["M15"]["outcome"] == "OPEN", result
    opened = [row for row in store.orders() if row["status"] == "OPEN"]
    assert len(opened) == 1 and opened[0]["sl"] and opened[0]["tp"]
    assert auto_tick(**args, broker_first_approval=approval)["timeframes"]["M15"]["state"] == "ALREADY_ATTEMPTED"
    store.save_settings(settings.model_copy(update={"auto_execute": False}))
    later = NOW + timedelta(hours=25)
    events = close_expired_positions(
        store=store, broker=SimulatedBroker(book, now=later), now=later,
        settings=store.settings(),
    )
    assert len(events) == 1 and "closed after 24 hours" in events[0]
    assert store.orders()[0]["exit_reason"] == "TIME_LIMIT"
    assert view["delivery"] == "DISABLED"
    # And nothing it leaves behind is executable: see
    # `test_a_broker_only_decision_is_never_executable`.
    assert candidate(journal, "M15", NOW, policy)[0] is None


def test_an_unset_market_data_choice_keeps_the_provider_contract(monkeypatch):
    monkeypatch.delenv(gold_api.MARKET_DATA_ENV, raising=False)
    assert gold_api._broker_first() is False
    monkeypatch.setenv(gold_api.MARKET_DATA_ENV, "TWELVE_DATA")
    assert gold_api._broker_first() is False
    monkeypatch.setenv(gold_api.MARKET_DATA_ENV, "BROKER")
    assert gold_api._broker_first() is True
