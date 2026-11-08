"""One owner-local monitoring cycle per completed M15 candle (MVP2-A).

Engine-only, offline and synthetic. A cycle **acquires nothing and decides
nothing**: it records, for one completed candle, the verdict the engine has
already established for that very candle, re-checked against the approved
policy with the comparison helpers MVP 1 uses. The direction is the one
`CrossAssetAnalysisService` produced during a manual Check Now and counts only
for the candle it was produced for.

What a cycle therefore never does: construct a market-data gateway or reach a
provider (nothing in this module's import graph can), reserve or cancel an
export, send, pair a handset, touch MT5, start or stop a session, or write
the status view. It may reserve one alert (MVP2-C) and only through MVP 1's
own `reserve_alert`, so every approval, suppression, cooldown and
deduplication gate is the one already in force.

Its only durable effect is its own audit row and the deduplication watermark:
claimed in one transaction before any evaluation, resolved in one transaction
after it, with no lock held in between.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.local_gold import (
    UNAVAILABLE_BROKER_REASONS,
    ApprovedPolicy,
    Journal,
    alert_bar_key,
    broker_freshness,
    completed_bar,
    policy_fingerprint,
    reference_freshness,
)

Clock = Callable[[], datetime]
PolicySource = Callable[[], ApprovedPolicy | None]
Verdict = tuple[str, str, str]

DUPLICATE_REASON = "Bar already processed: at or below the deduplication watermark"
CORRUPT_REASON = "Deduplication watermark unreadable: no candle may be processed"
LOST_CLAIM_REASON = "Cycle claim no longer held"
BOUNDARY_REASON = "Candle boundary crossed during the cycle"
EVALUATION_FAILED_REASON = "Offline cycle evaluation unavailable"
UNEVALUATED_REASON = "No offline comparison recorded for this candle"
# The string `compare` uses when the broker candle is not the reference candle.
CANDLE_MISMATCH_REASON = "Completed candle interval differs"


def run_cycle(
    journal: Journal, policy_source: PolicySource, *, clock: Clock | None = None
) -> dict:
    """Run at most one cycle for the latest completed M15 candle.

    `clock` exists for offline tests of bar boundaries, gaps, expiry and
    restart. It is a keyword-only argument of this function alone: no HTTP
    request can reach it.
    """
    tick = clock or (lambda: datetime.now(UTC))
    now = tick()
    bar_open = completed_bar(now)
    claim, row_id = journal.claim_cycle(bar_open, now)
    if claim != "CLAIMED" or row_id is None:
        # Refused before any evaluation and with nothing else written.
        return _outcome(
            bar_open,
            claim,
            "UNAVAILABLE",
            DUPLICATE_REASON if claim == "DUPLICATE" else CORRUPT_REASON,
            "NONE",
        )
    policy = None
    try:
        # Inside the handler: a policy that cannot be read after the claim must
        # resolve the claimed row as UNAVAILABLE, never leave it CLAIMED.
        policy = policy_source()
        verification, reason, direction = offline_verdict(journal, policy, bar_open, now)
        if completed_bar(tick()) != bar_open:
            # The candle rolled over while this cycle ran, so the verdict is
            # about a candle that is no longer the one being claimed.
            verification, reason, direction = "UNAVAILABLE", BOUNDARY_REASON, "NONE"
    except Exception:  # noqa: BLE001 - a failed cycle must still fail closed
        verification, reason, direction = "UNAVAILABLE", EVALUATION_FAILED_REASON, "NONE"
    alert, reserved = "SUPPRESSED", None
    try:
        # The claim is confirmed first and the reservation re-reads the clock,
        # so expiry, freshness and the cooldown are judged at reservation time.
        if journal.holds_claim(row_id):
            alert, reserved = reserve(
                journal, policy, verification, direction, bar_open, tick()
            )
    except Exception:  # noqa: BLE001 - a reservation that fails stays silent
        alert, reserved = "SUPPRESSED", None
    if not journal.resolve_cycle(row_id, verification, reason, direction, alert):
        # The ledger never keeps an alert whose cycle could not be recorded.
        if reserved is not None:
            journal.withdraw_bar(reserved)
        return _outcome(bar_open, "INTERRUPTED", "UNAVAILABLE", LOST_CLAIM_REASON, "NONE")
    return _outcome(bar_open, "RECORDED", verification, reason, direction, alert)


def reserve(
    journal: Journal,
    policy: ApprovedPolicy | None,
    verification: str,
    direction: str,
    bar_open: datetime,
    now: datetime,
) -> tuple[str, str | None]:
    """Attempt this candle's automatic reservation under every existing gate.

    Returns the alert state and, when a row was written, its candle key, so a
    cycle that cannot be recorded can take its own reservation back.

    Nothing new decides anything: the reservation is MVP 1's `reserve_alert`,
    which enforces the live session (named here so a stopped monitor reads as
    suppressed rather than as a duplicate), the owner-attested device binding,
    consent, policy scope and window, broker and reference freshness, candle
    identity, quote eligibility, the expiry window, the cooldown and the one
    alert per candle key. A direction that is not BUY/SELL stays silent, an
    unverified candle reserves nothing, and a saved decision for any other
    candle is never reused.
    """
    if direction not in ("BUY", "SELL"):
        return "NONE", None
    analysis = journal.last_analysis()
    evidence = journal.latest()
    if (
        verification != "VERIFIED"
        or policy is None
        or analysis is None
        or evidence is None
        or analysis.latest_observation != bar_open.isoformat().replace("+00:00", "Z")
        or analysis.direction.value != direction
        or not journal.running(now)
        or not journal.device_bound()
        or not journal.consent()
    ):
        return "SUPPRESSED", None
    if journal.reserve_alert(analysis, evidence, policy, now):
        return "RESERVED_DISABLED", alert_bar_key(analysis)
    return "DUPLICATE_OR_COOLDOWN", None


def offline_verdict(
    journal: Journal, policy: ApprovedPolicy | None, bar_open: datetime, now: datetime
) -> Verdict:
    """What the engine can conclude about this candle without acquiring anything.

    Every refusal carries the engine's own reason string, and nothing is
    inferred: with no approved policy, no evidence, evidence for a different
    candle, stale evidence, or no comparison recorded for this candle, the
    verdict is fail-closed and the direction is `NONE`. `VERIFIED` requires a
    comparison this engine already passed, for this candle, under this policy,
    on this evidence, still fresh now.
    """
    if policy is None:
        return (
            "UNAVAILABLE",
            "UTC/DST, source rights, freshness and price policy unapproved",
            "NONE",
        )
    evidence = journal.latest()
    if evidence is None:
        return (
            "UNAVAILABLE",
            "Broker source invalid or unavailable"
            if journal.source_invalid()
            else "No broker evidence",
            "NONE",
        )
    broker_bar = (
        evidence.closed_open_server - timedelta(seconds=policy.broker_utc_offset_seconds)
    ).replace(tzinfo=UTC)
    if broker_bar != bar_open:
        return "UNAVAILABLE", CANDLE_MISMATCH_REASON, "NONE"
    stale = broker_freshness(evidence, policy, now)
    if stale:
        state = "UNAVAILABLE" if stale in UNAVAILABLE_BROKER_REASONS else "STALE"
        return state, stale, "NONE"
    view = journal.last_view() or {}
    decision = view.get("decision") or {}
    if (
        view.get("evidence_nonce") != evidence.nonce
        or view.get("policy_fingerprint") != policy_fingerprint(policy)
        or decision.get("latest_observation") != bar_open.isoformat().replace("+00:00", "Z")
    ):
        return "UNAVAILABLE", UNEVALUATED_REASON, "NONE"
    try:
        generated = datetime.fromisoformat(str(decision["generated_at"]))
    except (KeyError, TypeError, ValueError):
        return "UNAVAILABLE", UNEVALUATED_REASON, "NONE"
    # The direction is never re-derived here: it is the one the canonical
    # analysis service produced for this candle.
    direction = str(decision.get("direction") or "NONE")
    reference_stale = reference_freshness(generated, bar_open, policy, now)
    if reference_stale:
        return "STALE", reference_stale, direction
    if view.get("verification") != "VERIFIED":
        return (
            str(view.get("verification") or "UNAVAILABLE"),
            str(view.get("reason") or UNEVALUATED_REASON),
            direction,
        )
    return "VERIFIED", "Approved M15 broker comparison passed", direction


def _outcome(
    bar_open: datetime,
    cycle: str,
    verification: str,
    reason: str,
    direction: str,
    alert: str | None = None,
) -> dict:
    return {
        "cycle": cycle,
        "bar_open_utc": bar_open.isoformat(),
        "verification": verification,
        "reason": reason,
        "direction": direction,
        "alert": alert
        if alert is not None
        else ("SUPPRESSED" if direction in ("BUY", "SELL") else "NONE"),
        "delivery": "DISABLED",
    }
