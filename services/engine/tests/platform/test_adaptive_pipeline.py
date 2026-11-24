"""UI payload -> HTTP -> canonical decision -> risk engine -> simulated fill -> performance."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from test_automatic_pipeline import _armed
from test_mvp_acceptance import _walk_the_price_path, _workspace

from app.local_gold_broker import SimulatedBook


@pytest.mark.parametrize("profile", ["CONSERVATIVE", "BALANCED", "CUSTOM"])
def test_a_profile_travels_from_the_settings_form_to_performance(account, profile):
    _armed(account)
    # 10,000 simulated USD: at 1,000 the preset risk is below one minimum lot and is refused.
    SimulatedBook(_workspace(account).ledger_journal().open).reset(Decimal("10000"))
    saved = account.dashboard()["execution"]["settings"]
    body = {**saved, "strategy_profile": profile, "lot_mode": "RISK_PCT",
            "daily_limit_unit": "USD", "daily_loss_limit_usd": "500",
            "daily_profit_target_usd": "900",
            "m15": {"sl_distance": "5", "tp_distance": "10"}}
    assert account.post("/exec/settings", body).status_code == 200
    again = account.dashboard()["execution"]["settings"]
    assert again["strategy_profile"] == profile and again["m15"]["sl_distance"] == "5"

    result = account.observe().json()
    assert result["execution"]["timeframes"]["M15"]["outcome"] == "OPEN", result["execution"]
    board = account.dashboard()
    order = next(r for r in board["execution"]["orders"] if r["status"] == "OPEN")
    assert order["profile"] == profile and order["origin"] == "AUTO"
    gap = abs(float(order["sl"]) - float(order["tp"]))
    assert gap == pytest.approx(15 if profile == "CUSTOM" else 20)
    frame = board["execution"]["limits"]["timeframes"]["M15"]
    assert float(frame["daily_risk_used"]) > 0 and frame["daily_loss_limit"] == "500"
    if profile == "CONSERVATIVE":
        assert {"Concurrent positions", "Trades today"} <= {b["gate"] for b in frame["blocks"]}

    _walk_the_price_path(account, 400)
    account.observe()  # the next pass settles the broker's own close
    rows = account.dashboard()["performance"]["by_profile"]
    assert [(r["profile"], r["timeframe"], r["account_mode"], r["closed_trades"])
            for r in rows] == [(profile, "M15", "SIMULATED", 1)]


def test_new_controls_default_off_and_research_claims_no_winner(account):
    board = account.dashboard()
    s = board["execution"]["settings"]
    assert s["mode"] == "DISABLED" and s["auto_execute"] is False
    assert (s["strategy_profile"], s["reentry_mode"], s["daily_limit_unit"], s["m15"],
            s["h1"]) == ("CUSTOM", "LIMITED", "PCT", None, None)
    research = board["performance"]["research"]
    assert research["verdict"] == "NO_STRATEGY_PASSED"
    assert all(f["best_rejected"]["status"] == "REJECTED" and f["best_rejected"]["failed_gates"]
               for f in research["timeframes"].values())
    assert "MTF" not in json.dumps(s)


def test_a_settings_post_from_an_older_page_is_still_accepted(account):
    s = account.dashboard()["execution"]["settings"]
    for key in ("strategy_profile", "risk_per_trade_pct", "reentry_mode", "daily_limit_unit",
                "daily_profit_target_usd", "daily_loss_limit_usd", "m15", "h1"):
        s.pop(key)
    assert account.post("/exec/settings", s).status_code == 200


def test_simulated_and_demo_results_are_never_added_together(account):
    from app.api.platform import _performance

    workspace = _workspace(account)
    with workspace.store()._connect() as db:
        for mode, net in (("MT5_DEMO", "-9.05"), ("SIMULATED", "4.00")):
            db.execute(
                "INSERT INTO exec_orders (intent_id,created,trade_day,account_mode,direction,lot,"
                "status,exit_reason,net) VALUES (?,'2026','2026-01-01',?,'BUY','0.01','CLOSED',"
                "'SL',?)", (mode, mode, net))
    row = _performance(workspace)["by_timeframe"]["M15"]
    for key in ("intents", "blocked", "closed_trades", "wins", "losses", "targets", "stops",
                "net", "win_rate", "account_mode"):
        assert row[key] is None, key
    assert [(f["closed_trades"], f["wins"], f["losses"], f["stops"])
            for f in row["by_account_mode"].values()] == [(1, 0, 1, 1), (1, 1, 0, 1)]
    h1 = _performance(workspace)["by_timeframe"]["H1"]
    assert h1["closed_trades"] == 0 and h1["by_account_mode"] == {}
    assert {m: f["net"] for m, f in row["by_account_mode"].items()} == {
        "MT5_DEMO": "-9.05", "SIMULATED": "4.00"}


def test_the_day_is_reported_per_class_while_risk_stays_account_wide(account):
    from datetime import UTC, datetime

    from app.local_gold_exec import day_summary, trading_day

    now = datetime.now(UTC)
    store = _workspace(account).store()
    with store._connect() as db:
        for mode, net in (("MT5_DEMO", "-9.05"), ("SIMULATED", "4.00")):
            db.execute(
                "INSERT INTO exec_orders (intent_id,created,trade_day,account_mode,direction,lot,"
                "status,exit_reason,net) VALUES (?,?,?,?,'BUY','0.01','CLOSED','SL',?)",
                (mode, now.isoformat(), trading_day(now).isoformat(), mode, net))
    day = day_summary(store, now)
    assert {m: (d["entries"], d["stops"], d["realized"])
            for m, d in day["by_account_mode"].items()} == {
        "MT5_DEMO": (1, 1, "-9.05"), "SIMULATED": (1, 1, "4.00")}
    assert day["entries"] == 2 and day["realized"] == "-5.05"  # the gates' ledger, unchanged
