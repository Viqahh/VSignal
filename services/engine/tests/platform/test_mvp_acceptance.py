"""The MVP product contract, walked end to end on a synthetic deployment.

One pass, two accounts, both timeframes: a host observes, the backend decides,
the risk gates allow an entry, the broker's own close is settled, and the
website's dashboard, performance and alerts are read back from the rows that
were actually recorded. Nothing here presses Check Now, names a bar, submits
an order or writes a figure a journal did not produce.

Synthetic throughout, and labelled so: no real market was observed and no
order left the deployment.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from app.local_gold_broker import SimulatedBook
from app.platform.identity import Store
from app.platform.workspace import Workspace

KINDS = (
    "SIGNAL_ELIGIBLE", "EXECUTION_FILLED", "EXECUTION_REJECTED",
    "POSITION_CLOSED_TARGET", "POSITION_CLOSED_STOP", "MONITORING_DEGRADED",
    "RISK_LIMIT_REACHED", "KILL_SWITCH_ENGAGED",
)
TIMEFRAMES = ("M15", "H1")


def _onboard(account, timeframes=TIMEFRAMES):
    """Exactly what the website offers a new account holder, in order."""
    for timeframe in timeframes:
        account.approve(timeframe)
        account.monitor(timeframe)
    account.enroll_agent()
    account.opt_in(*KINDS)
    account.arm_execution(auto_timeframes=list(timeframes), max_concurrent=2)
    return account


def _workspace(account) -> Workspace:
    """The account's own workspace, resolved the way the routes resolve it."""
    store = Store(Path(os.environ["VSIGNAL_PLATFORM_DB"]))
    token = store.login(account.email, "correct-horse-battery", datetime.now(UTC))
    principal = store.session_principal(token, datetime.now(UTC))
    assert principal is not None
    return Workspace.of(principal)


def _walk_the_price_path(account, bars: int = 40) -> None:
    """Step the synthetic price path so the broker closes its own position.

    The close is the broker's: the engine learns of it by asking, and the
    ledger records what the broker reported. The engine never writes an exit
    it was not told about.
    """
    journal = _workspace(account).journal("M15")
    SimulatedBook(journal.open).step(bars)


def test_the_product_contract_holds_for_two_accounts_in_one_pass(account, second_account):
    first, second = _onboard(account), _onboard(second_account)

    # 1-3. Automatic monitoring, a canonical decision with no browser, and an
    # automatic entry under the risk gates -- for each timeframe separately.
    for owner in (first, second):
        for timeframe in TIMEFRAMES:
            result = owner.observe(timeframe).json()
            assert result["state"] == "OBSERVED", result
            assert result["provenance"] == "SYNTHETIC"
            assert result["decision"]["verification"] == "VERIFIED", result
            assert result["cycle"]["cycle"] == "RECORDED"
            assert result["execution"]["timeframes"][timeframe]["outcome"] == "OPEN", result

    # 5. The website sees the whole of it, and only its own.
    for owner in (first, second):
        view = owner.dashboard()
        assert view["email"] == owner.email
        assert view["synthetic_deployment"] is True
        assert view["market_data"]["provenance"] == "SYNTHETIC"
        assert view["execution"]["live_send"]["state"] == "DISABLED"
        for timeframe in TIMEFRAMES:
            monitoring = view["monitoring"][timeframe]
            assert monitoring["enabled"] is True
            assert monitoring["state"] == "RUNNING", monitoring
            assert monitoring["decision"]["verification"] == "VERIFIED"
            assert monitoring["counts"]["verified"] == 1
        opened = [row for row in view["execution"]["orders"] if row["status"] == "OPEN"]
        assert len(opened) == len(TIMEFRAMES), view["execution"]["orders"]
        assert {row["origin"] for row in opened} == {"AUTO"}
        assert {row["timeframe"] for row in opened} == set(TIMEFRAMES)
        assert all(row["sl"] and row["tp"] for row in opened)
        assert all(row["account_mode"] == "SIMULATED" for row in opened)

    # 6. Two accounts, one deployment, nothing shared: separate workspaces,
    # separate ledgers, and neither host reaches the other's account.
    assert _workspace(first).root != _workspace(second).root
    assert _workspace(first).journal_path("M15") != _workspace(second).journal_path("M15")
    # An intent id is deterministic by design -- mode, timeframe, direction and
    # bar -- so the two accounts' ids coincide and must not be what keeps them
    # apart. The ledgers are separate files, and each entry carries its own
    # account's nonce.
    first_nonces = {row["signal_nonce"] for row in first.dashboard()["execution"]["orders"]}
    second_nonces = {row["signal_nonce"] for row in second.dashboard()["execution"]["orders"]}
    assert first_nonces and second_nonces and first_nonces.isdisjoint(second_nonces)
    crossed = first.client.post(
        "/api/platform/agent/heartbeat",
        json={"status": "RUNNING", "scheduler": None},
        headers={
            "Authorization": f"Bearer {first.agent_token}",
            "X-VSignal-Device": second.device,
        },
    )
    assert crossed.status_code == 401

    # 4 + 7. The broker closes its own position; the ledger records that close
    # and performance is computed from those rows, not from an assumption.
    _walk_the_price_path(first)
    closure = first.observe("M15").json()
    assert closure["cycle"]["cycle"] == "DUPLICATE", closure  # same candle, one claim
    closed = [
        row for row in first.dashboard()["execution"]["orders"] if row["status"] == "CLOSED"
    ]
    # Both entries are in one book -- the account's -- so the broker closed
    # both against the same price path, and each is settled under its own
    # timeframe in the ledger.
    assert len(closed) == 2, closed
    assert {row["timeframe"] for row in closed} == set(TIMEFRAMES)
    assert all(row["exit_reason"] in ("TP", "SL", "AMBIGUOUS_SL_ASSUMED") for row in closed)
    assert all(row["net"] for row in closed)
    by_timeframe = {row["timeframe"]: row for row in closed}

    figures = first.get("/performance").json()
    simulated = figures["analytics"]["SIMULATED:ALL:ALL"]
    assert simulated["closed_trades"] == 2
    assert Decimal(simulated["net"]) == sum((Decimal(row["net"]) for row in closed), Decimal(0))
    assert Decimal(simulated["curve"][-1]["net"]) == Decimal(simulated["net"])
    assert figures["analytics"]["MT5_DEMO:ALL:ALL"]["closed_trades"] == 0
    assert all(row["account_mode"] == "SIMULATED" for row in figures["history"])
    for timeframe in TIMEFRAMES:
        row = figures["by_timeframe"][timeframe]
        assert row["intents"] == 1
        assert row["closed_trades"] == 1
        assert row["wins"] + row["losses"] == 1
        assert Decimal(row["net"]) == Decimal(by_timeframe[timeframe]["net"])
        assert row["coverage"]["cycles_recorded"] == 1
        assert row["coverage"]["verified"] == 1
    assert set(figures["by_account_mode"]) <= {"SIMULATED"}
    assert "backtest" in figures["boundary"].lower()

    # The second account's figures know nothing about the first's trades, and
    # a timeframe with no closed trade reports no win rate at all rather than
    # a flattering one.
    other = second.get("/performance").json()["by_timeframe"]["M15"]
    assert other["closed_trades"] == 0
    assert other["win_rate"] is None

    # 7. Every alert is a recorded event, and nothing was sent anywhere.
    alerts = first.get("/alerts").json()["alerts"]
    kinds = {alert["kind"] for alert in alerts}
    assert "SIGNAL_ELIGIBLE" in kinds
    assert "EXECUTION_FILLED" in kinds
    assert kinds & {"POSITION_CLOSED_TARGET", "POSITION_CLOSED_STOP"}, kinds
    assert {alert["channel"] for alert in alerts} == {"OUTBOX"}
    assert {alert["delivery"] for alert in alerts} == {"RECORDED"}
    delivery = first.dashboard()["alerts"]["delivery"]
    assert (delivery["channel"], delivery["state"]) == ("OUTBOX", "RECORD_ONLY")


def test_the_kill_switch_ends_automatic_entry_for_that_account_alone(
    account, second_account
):
    first, second = _onboard(account, ("M15",)), _onboard(second_account, ("M15",))
    assert first.post("/exec/kill", {"engaged": True}).status_code == 200

    blocked = first.observe("M15").json()
    assert blocked["decision"]["verification"] == "VERIFIED", blocked
    # Engaging the switch disarmed automatic entry, so the pass does not even
    # reach a timeframe to attempt.
    assert blocked["execution"]["state"] != "RAN", blocked
    assert blocked["execution"]["timeframes"] == {}, blocked
    assert not [
        row for row in first.dashboard()["execution"]["orders"] if row["status"] == "OPEN"
    ]
    # A verified candle is still observed and recorded while entry is stopped.
    assert first.dashboard()["monitoring"]["M15"]["counts"]["verified"] == 1

    allowed = second.observe("M15").json()
    assert allowed["execution"]["timeframes"]["M15"]["outcome"] == "OPEN", allowed
