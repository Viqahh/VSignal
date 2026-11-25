"""Risk gates and restart safety, judged through the automatic pipeline.

The gates themselves are the accepted execution engine's, and are tested
exhaustively in `tests/local_gold/test_exec_engine.py` and
`tests/local_gold/test_auto_exec.py`. What is checked here is that the
automatic platform pass actually reaches them, and that a restart or a repeat
cannot produce a second entry for one candle.
"""

from __future__ import annotations

from app.platform import config


def _armed(account, **settings):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("EXECUTION_REJECTED", "EXECUTION_FILLED", "RISK_LIMIT_REACHED")
    account.arm_execution(**settings)
    return account


def _orders(account, status: str = "OPEN"):
    return [
        row for row in account.dashboard()["execution"]["orders"]
        if row["status"] == status
    ]


def test_a_direction_the_account_disallowed_is_refused_not_reversed(account):
    # The synthetic series trends up, so the canonical decision is BUY.
    _armed(account, direction="SELL_ONLY")
    result = account.observe().json()
    assert result["decision"]["direction"] == "BUY"
    frame = result["execution"]["timeframes"]["M15"]
    assert frame["state"] == "ATTEMPTED"
    assert frame["outcome"] == "BLOCKED"
    assert _orders(account, "OPEN") == []
    blocked = _orders(account, "BLOCKED")
    assert len(blocked) == 1
    # The decision is recorded as it was. Nothing flipped it to a SELL.
    assert blocked[0]["direction"] == "BUY"
    assert any("BUY" in str(reason) for reason in blocked[0]["refusals"])


def test_automatic_execution_off_still_monitors_and_decides(account):
    _armed(account, auto_execute=False)
    result = account.observe().json()
    assert result["cycle"]["verification"] == "VERIFIED"
    assert result["execution"]["state"] == "PAUSED"
    assert _orders(account) == []


def test_no_connected_account_blocks_entries_and_says_so(account):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    assert account.post("/exec/kill", {"engaged": False}).status_code == 200
    answer = account.post(
        "/exec/settings",
        {"mode": "SIMULATED", "auto_execute": True, "auto_timeframes": ["M15"]},
    )
    assert answer.status_code == 200, answer.text
    result = account.observe().json()
    assert result["cycle"]["verification"] == "VERIFIED"
    assert result["execution"]["state"] == "NO_BROKER"
    assert "No account is connected" in result["execution"]["detail"]


def test_disconnecting_a_broker_disarms_automatic_execution(account):
    _armed(account)
    assert account.post("/exec/disconnect").status_code == 200
    state = account.dashboard()["execution"]
    assert state["connection"] == {}
    assert state["settings"]["auto_execute"] is False


def test_a_decision_the_capture_does_not_corroborate_is_never_executed(account, monkeypatch):
    """A reference series that disagrees with the broker candle is a mismatch.

    `NO_TRADE` is never turned into an order either; that gate is the accepted
    executor's and is tested in `tests/local_gold/test_exec_engine.py`. What is
    checked here is the other half: the comparison, reached through the
    automatic pass, refuses a decision its own evidence does not support, and
    the refusal reaches the executor as a verdict it will not act on.
    """
    from decimal import Decimal

    from app.platform import pipeline

    _armed(account)

    class Shifted:
        """The same shape, at a different price. Nothing can corroborate it."""

        provenance = "SYNTHETIC"

        def fetch(self, capability=None, *_args, **_kwargs):
            from datetime import UTC, datetime

            from app.platform.synthetic import candles

            series = candles(
                datetime.now(UTC), getattr(capability, "timeframe", None) or "M15"
            )
            move = Decimal("25")
            return tuple(
                bar.model_copy(
                    update={
                        "open": bar.open + move,
                        "high": bar.high + move,
                        "low": bar.low + move,
                        "close": bar.close + move,
                    }
                )
                for bar in series
            )

    monkeypatch.setattr(
        pipeline, "market_data",
        lambda clock=None: pipeline.Source(gateway=Shifted(), provenance="SYNTHETIC"),
    )
    result = account.observe().json()
    assert result["decision"]["verification"] == "MISMATCH"
    assert result["cycle"]["verification"] != "VERIFIED"
    assert result["execution"]["timeframes"]["M15"]["state"] == "NOT_VERIFIED"
    assert _orders(account) == []


def test_reaching_the_daily_entry_cap_raises_a_risk_alert(account):
    """The cap itself is the executor's gate, decided under its reservation
    lock and tested there. What is checked here is that the automatic pass
    notices the account has reached it and says so.
    """
    _armed(account, max_trades_per_day=1, max_concurrent=2)
    result = account.observe().json()
    assert result["execution"]["timeframes"]["M15"]["outcome"] == "OPEN"
    kinds = {alert["kind"] for alert in result["alerts"]}
    assert "DAILY_TRADES_REACHED" in kinds
    alert = next(
        row for row in account.get("/alerts").json()["alerts"]
        if row["kind"] == "DAILY_TRADES_REACHED"
    )
    assert "1 of 1 entries" in alert["detail"]
    assert account.dashboard()["execution"]["day"]["entries"] == 1


def test_a_repeat_after_a_restart_reads_the_claim_and_opens_nothing_more(account):
    _armed(account)
    assert account.observe().json()["execution"]["timeframes"]["M15"]["outcome"] == "OPEN"
    # Every request already builds its own Store, Workspace, Journal and
    # ExecStore, so a repeat is exactly what a restarted process does: the
    # durable claim and the deduplication watermark are what remember.
    for _ in range(3):
        repeated = account.observe().json()
        assert repeated["cycle"]["cycle"] == "DUPLICATE"
        assert repeated["execution"]["timeframes"]["M15"]["state"] in (
            "ALREADY_ATTEMPTED", "NOT_CURRENT",
        )
    assert len(_orders(account)) == 1


def test_an_interrupted_attempt_is_never_retried(account):
    from datetime import UTC, datetime

    from app.local_gold import completed_bar
    from app.platform.identity import Store
    from app.platform.workspace import Workspace

    _armed(account)
    store = Store(config.database())
    principal = store.session_principal(account.session, datetime.now(UTC))
    assert principal is not None
    workspace = Workspace.of(principal)
    ledger = workspace.store()
    bar = completed_bar(datetime.now(UTC), "M15")
    # A claim written before an attempt that then died: the crash left no
    # outcome behind. A missed entry is safe; a doubled one is not.
    assert ledger.claim_auto(
        timeframe="M15", bar_open=bar, nonce="interrupted", direction="BUY",
        now=datetime.now(UTC),
    )
    result = account.observe().json()
    assert result["execution"]["timeframes"]["M15"]["state"] == "ALREADY_ATTEMPTED"
    assert _orders(account) == []


def test_the_market_data_source_must_be_named_by_the_deployment(account, monkeypatch):
    _armed(account)
    monkeypatch.delenv("VSIGNAL_PLATFORM_MARKET_DATA", raising=False)
    issued = account.challenge()
    assert issued.status_code == 200
    from datetime import UTC, datetime

    from app.platform import synthetic

    evidence = synthetic.capture(datetime.now(UTC), "M15", issued.json()["challenge"])
    answer = account.client.post(
        "/api/platform/agent/observation?timeframe=M15",
        content=evidence.model_dump_json(exclude_none=True),
        headers={**account.agent_headers(), "Content-Type": "application/json"},
    )
    assert answer.status_code == 503
    assert "no authorized market-data source" in answer.json()["detail"]
    assert _orders(account) == []


def test_synthetic_market_data_is_refused_on_a_deployment_that_is_not_synthetic(
    account, monkeypatch
):
    _armed(account)
    monkeypatch.delenv(config.SYNTHETIC_ENV, raising=False)
    from app.platform import pipeline

    try:
        pipeline.market_data()
    except pipeline.MarketDataUnavailable as refusal:
        assert "VSIGNAL_PLATFORM_SYNTHETIC=true" in str(refusal)
    else:  # pragma: no cover - the refusal is the behaviour under test
        raise AssertionError("synthetic market data was served without the declaration")


def test_an_approval_cannot_be_installed_on_a_deployment_that_is_not_synthetic(
    account, monkeypatch
):
    monkeypatch.delenv(config.SYNTHETIC_ENV, raising=False)
    refused = account.post("/approval/synthetic", {"timeframe": "M15"})
    assert refused.status_code == 403


def test_the_concurrency_limit_counts_positions_from_every_timeframe(account):
    """One account, one broker book: an H1 position occupies the same slot.

    The ledger is account-wide, so the position book has to be as well --
    otherwise each timeframe would get its own allowance and `max_concurrent`
    would mean nothing.
    """
    for timeframe in ("M15", "H1"):
        account.approve(timeframe)
        account.monitor(timeframe)
    account.enroll_agent()
    account.arm_execution(auto_timeframes=["M15", "H1"], max_concurrent=1)

    first = account.observe("M15").json()
    assert first["execution"]["timeframes"]["M15"]["outcome"] == "OPEN", first

    second = account.observe("H1").json()
    frame = second["execution"]["timeframes"].get("H1", {})
    assert frame.get("outcome") != "OPEN", second
    view = account.dashboard()["execution"]
    opened = [row for row in view["orders"] if row["status"] == "OPEN"]
    assert len(opened) == 1, opened
    # And the page shows that one position, whichever timeframe opened it.
    assert len(view["positions"]) == 1


def test_every_timeframe_opens_into_the_same_position_book(account):
    """A position is the account's, so the page shows it whoever opened it."""
    for timeframe in ("M15", "H1"):
        account.approve(timeframe)
        account.monitor(timeframe)
    account.enroll_agent()
    account.arm_execution(auto_timeframes=["M15", "H1"], max_concurrent=2)

    assert account.observe("M15").json()["execution"]["timeframes"]["M15"]["outcome"] == "OPEN"
    assert account.observe("H1").json()["execution"]["timeframes"]["H1"]["outcome"] == "OPEN"

    view = account.dashboard()["execution"]
    assert view["unavailable_detail"] is None, view["unavailable_detail"]
    assert len([row for row in view["orders"] if row["status"] == "OPEN"]) == 2
    # Both are in one book: the account's exposure is not split per timeframe.
    assert len(view["positions"]) == 2
    assert {item["intent_id"].split(":")[1] for item in view["positions"]} == {"M15", "H1"}
