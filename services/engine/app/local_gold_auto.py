"""G6: automatic SIMULATED execution of completed-bar monitoring decisions.

Off by default. When the owner turns it on, one pass (`auto_tick`) does, in
order:

1. position management — the broker's own closes and the reconciliation of
   every unresolved intent, so cooldown, realized loss and live exposure are
   current before anything new is considered;
2. for each enabled timeframe, in a fixed order (M15, then H1), reads the
   monitoring journal's own latest cycle record and current view, and acts
   only on a decision that is:
   - the cycle of the timeframe's *current* completed bar (freshness),
   - recorded `VERIFIED` with a BUY or SELL direction by the cycle,
   - the same bar, direction and verification in the stored view the
     canonical `CrossAssetAnalysisService` produced, with its evidence nonce;
   - **still** `VERIFIED` now, re-judged by the monitoring engine's own
     read-only `offline_verdict` against the timeframe's current approval and
     latest broker evidence: approval window, policy fingerprint, evidence
     nonce, broker and reference freshness. A stored VERIFIED is history, not
     authority; nothing is acquired and no comparison is re-run;
3. claims one durable attempt per (timeframe, completed bar) and submits it
   through the existing `submit` lifecycle, which re-decides every gate under
   the reservation lock against one account-wide ledger.

What it never does: produce, flip or re-derive a direction; read market data;
apply the unapproved H1-filter-for-M15 veto (`local_gold_veto` stays unwired);
retry an attempt; or act through any adapter other than the simulator.
"""

from __future__ import annotations

from datetime import UTC, datetime

from decimal import Decimal

from app.local_gold import (
    ApprovedPolicy, Journal, broker_evidence_status, broker_freshness,
    completed_bar, policy_fingerprint, quote_eligibility,
)
from app.local_gold_broker import BrokerAdapter, BrokerUnavailable
from app.local_gold_cycle import offline_verdict
from app.local_gold_exec import (
    EXEC_TIMEFRAMES,
    ExecSignal,
    ExecStore,
    close_expired_positions,
    reconcile,
    settle_closures,
    submit,
)
from app.platform.demo_bridge import BrokerFirstExecutionApproval

AUTO_PROVENANCE = "SIMULATED"


def candidate(
    journal: Journal | None, timeframe: str, now: datetime, policy: ApprovedPolicy | None,
    *, broker_first: bool = False,
) -> tuple[ExecSignal | None, str, str]:
    """The decision a timeframe offers for automatic execution now, if any.

    Returns `(signal, state, detail)`. Read-only: nothing is written.
    """
    if journal is None:
        return None, "NO_JOURNAL", f"No {timeframe} monitoring journal is configured."
    if journal.timeframe != timeframe:
        return None, "NO_JOURNAL", f"The journal belongs to {journal.timeframe}."
    bar = completed_bar(now, timeframe)
    history = journal.cycle_history(1)
    if not history:
        return None, "NO_CYCLE", f"No {timeframe} cycle has been recorded."
    cycle = history[0]
    try:
        cycle_bar = datetime.fromisoformat(cycle["bar_open_utc"]).astimezone(UTC)
    except (TypeError, ValueError):
        return None, "NO_CYCLE", "The latest cycle record is unreadable."
    if cycle_bar != bar:
        return None, "NOT_CURRENT", (
            f"The latest {timeframe} cycle is for {cycle_bar.isoformat()}, not the current "
            f"completed bar {bar.isoformat()}. Only the current completed bar is executable."
        )
    required_verification = "BROKER_VERIFIED" if broker_first else "VERIFIED"
    if cycle["verification"] != required_verification:
        return None, "NOT_VERIFIED", (
            f"The {timeframe} cycle for {bar.isoformat()} is {cycle['verification']}: "
            f"{cycle['reason']}"
        )
    if cycle["direction"] not in ("BUY", "SELL"):
        return None, "NO_DIRECTION", (
            f"The {timeframe} cycle for {bar.isoformat()} carries {cycle['direction']}. "
            "NO_TRADE is never turned into an order."
        )
    view = journal.last_view() or {}
    decision = view.get("decision") or {}
    observed = str(decision.get("latest_observation") or "")
    nonce = view.get("evidence_nonce")
    if (
        observed.replace("Z", "+00:00") != bar.isoformat()
        or view.get("verification") != required_verification
        or (broker_first and view.get("market_data_provenance") != "MT5_BROKER")
        or decision.get("direction") != cycle["direction"]
        or not nonce
    ):
        return None, "VIEW_MISMATCH", (
            f"The stored {timeframe} decision is not the one the cycle verified for "
            f"{bar.isoformat()} (bar, direction, verification or evidence nonce differ). "
            "Nothing is executed on a decision the cycle did not verify."
        )
    if policy is None or policy.timeframe != timeframe:
        return None, "NOT_APPROVED", (
            f"No current {timeframe} approval. A decision verified under an approval that is "
            "no longer in force is not executable."
        )
    try:
        verdict, reason, direction = offline_verdict(journal, policy, bar, now)
    except Exception:  # noqa: BLE001 - a revalidation that cannot run fails closed
        verdict, reason, direction = "UNAVAILABLE", "Revalidation unavailable", "NONE"
    if verdict != required_verification or direction != cycle["direction"]:
        return None, "NOT_REVALIDATED", (
            f"The {timeframe} decision for {bar.isoformat()} no longer verifies against the "
            f"current approval and broker evidence ({verdict}: {reason})."
        )
    evidence = journal.latest()
    if evidence is None or broker_freshness(evidence, policy, now):
        return None, "QUOTE_STALE", "The captured broker quote is no longer fresh for entry."
    return (
        ExecSignal(
            direction=cycle["direction"],
            bar_open_utc=bar,
            entry=None,
            verification=required_verification,
            nonce=str(nonce),
            timeframe=timeframe,
        ),
        "ELIGIBLE",
        f"{timeframe} {cycle['direction']} on the completed bar {bar.isoformat()}.",
    )


def demo_uat_candidate(
    journal: Journal, timeframe: str, policy: ApprovedPolicy, broker: BrokerAdapter,
    now: datetime,
) -> tuple[ExecSignal | None, str]:
    """Price-divergent Demo evidence may reach only the separate one-order UAT gate."""
    if broker.provenance != "MT5_DEMO" or journal.timeframe != timeframe:
        return None, "Demo broker or timeframe mismatch"
    bar = completed_bar(now, timeframe)
    view = journal.last_view() or {}
    decision = journal.last_analysis()
    cycle = journal.cycle_history(1)
    evidence = journal.latest()
    if (not cycle or evidence is None or decision is None
        or cycle[0]["bar_open_utc"] != bar.isoformat()
        or cycle[0]["verification"] != "MISMATCH"
        or cycle[0]["reason"] != "Broker/reference price difference exceeds approved bound"
        or view.get("verification") != "MISMATCH"
        or view.get("reason") != cycle[0]["reason"]
        or view.get("reference_status") != "REFERENCE_MISMATCH"
        or view.get("market_data_provenance") != "LIVE"
        or view.get("evidence_nonce") != evidence.nonce
        or view.get("policy_fingerprint") != policy_fingerprint(policy)
        or (view.get("reference") or {}).get("open_utc") != bar.isoformat()
        or broker_evidence_status(evidence, policy, now) != "BROKER_EVIDENCE_VALID"
        or decision.latest_observation.replace("Z", "+00:00") != bar.isoformat()
        or decision.direction.value not in ("BUY", "SELL")
        or cycle[0]["direction"] != decision.direction.value
        or decision.entry is None
        or quote_eligibility(evidence, decision.entry, policy, now=now) != "ELIGIBLE"
        or abs(evidence.bid - decision.entry) > Decimal("0.50")
        or abs(evidence.ask - decision.entry) > Decimal("0.50")):
        return None, "Current bound price-mismatch decision is not UAT eligible"
    quote = broker.quote()
    if (not 0 <= (now - quote.at_utc).total_seconds() <= 5
        or abs(quote.bid - decision.entry) > Decimal("0.50")
        or abs(quote.ask - decision.entry) > Decimal("0.50")
        or policy.max_spread is None
        or not 0 <= quote.ask - quote.bid <= policy.max_spread):
        return None, "Current executable Demo quote is stale or outside approved bounds"
    return ExecSignal(
        direction=decision.direction.value, bar_open_utc=bar, entry=decision.entry,
        verification="MISMATCH", nonce=evidence.nonce, timeframe=timeframe,
    ), "DEMO_ONLY_UAT"


def preview(
    store: ExecStore, journal: Journal | None, timeframe: str, now: datetime,
    policy: ApprovedPolicy | None,
) -> dict:
    """What the next pass would do for one timeframe. Read-only."""
    signal, state, detail = candidate(journal, timeframe, now, policy)
    if signal is not None and signal.bar_open_utc is not None and store.auto_claimed(
        timeframe, signal.bar_open_utc
    ):
        state = "ALREADY_ATTEMPTED"
        detail = f"The {timeframe} bar {signal.bar_open_utc.isoformat()} already had its attempt."
    return {"state": state, "detail": detail}


def auto_tick(
    *,
    store: ExecStore,
    broker: BrokerAdapter | None,
    journals: dict[str, Journal | None],
    policies: dict[str, ApprovedPolicy | None],
    now: datetime,
    broker_first_approval: BrokerFirstExecutionApproval | None = None,
) -> dict:
    """One automatic pass. Safe to call any number of times, from any process."""
    settings = store.settings()
    result: dict = {"state": "DISABLED", "events": [], "timeframes": {}}
    if settings.mode not in ("SIMULATED", "MT5_DEMO"):
        result["detail"] = "Automatic execution is off."
        return result
    if store.killed():
        result["state"], result["detail"] = "KILLED", "The kill switch is engaged."
        return result
    if broker is None:
        result["state"], result["detail"] = "NO_BROKER", "No account is connected."
        return result
    if broker.provenance != settings.mode:
        result["state"], result["detail"] = "REFUSED", (
            f"Execution mode {settings.mode} does not match broker {broker.provenance}."
        )
        return result
    try:
        result["events"] = settle_closures(store=store, broker=broker)
        result["events"] += reconcile(store=store, broker=broker, now=now)
        result["events"] += close_expired_positions(
            store=store, broker=broker, now=now, settings=settings,
        )
    except BrokerUnavailable as exc:
        # Position management could not read the book, so nothing new is
        # considered against an exposure that is not known.
        result["state"], result["detail"] = "BROKER_UNAVAILABLE", str(exc)[:300]
        return result
    if any("timed close remains unresolved" in note for note in result["events"]):
        result["state"], result["detail"] = "TIME_CLOSE_PENDING", "Timed close awaits broker confirmation."
        return result
    if not settings.auto_execute:
        result["state"], result["detail"] = "PAUSED", "Existing positions reconciled; no new entry."
        return result
    result["state"] = "RAN"
    for timeframe in EXEC_TIMEFRAMES:
        if timeframe not in settings.auto_timeframes:
            result["timeframes"][timeframe] = {"state": "NOT_ENABLED"}
            continue
        broker_first = broker_first_approval is not None
        if broker_first and not broker_first_approval.current(
            now, mode=settings.mode, timeframe=timeframe
        ):
            result["timeframes"][timeframe] = {
                "state": "NO_EXECUTION_APPROVAL",
                "detail": "No current separate broker-first execution approval for this timeframe.",
            }
            continue
        signal, state, detail = candidate(
            journals.get(timeframe), timeframe, now, policies.get(timeframe),
            broker_first=broker_first,
        )
        entry: dict = {"state": state, "detail": detail}
        result["timeframes"][timeframe] = entry
        if signal is None:
            continue
        assert signal.bar_open_utc is not None and signal.nonce is not None
        if not store.claim_auto(
            timeframe=timeframe, bar_open=signal.bar_open_utc, nonce=signal.nonce,
            direction=signal.direction, now=now,
        ):
            entry["state"] = "ALREADY_ATTEMPTED"
            entry["detail"] = (
                f"The {timeframe} bar {signal.bar_open_utc.isoformat()} already had its one "
                "automatic attempt."
            )
            continue
        try:
            outcome = submit(
                store=store, broker=broker, settings=settings, signal=signal, now=now,
                origin="AUTO", broker_first_approval=broker_first_approval,
                exit_candles=(journals[timeframe].closed_candles(15)
                              if journals.get(timeframe) is not None else None),
            )
        except BrokerUnavailable as exc:
            outcome = {"status": "BROKER_UNAVAILABLE", "intent_id": None, "reason": str(exc)}
        except Exception as exc:  # noqa: BLE001 - recorded, never retried
            outcome = {"status": "FAILED", "intent_id": None, "reason": type(exc).__name__}
        refusals = (outcome.get("plan") or {}).get("gates") or []
        detail = outcome.get("reason") or "; ".join(
            gate["detail"] for gate in refusals if gate["state"] == "BLOCK"
        ) or outcome["status"]
        store.finish_auto(
            timeframe=timeframe, bar_open=signal.bar_open_utc, outcome=outcome["status"],
            intent_id=outcome.get("intent_id"), detail=detail,
        )
        entry["state"] = "ATTEMPTED"
        entry["outcome"] = outcome["status"]
        entry["intent_id"] = outcome.get("intent_id")
        entry["detail"] = detail
    return result
