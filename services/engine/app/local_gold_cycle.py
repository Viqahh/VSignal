"""One owner-local monitoring cycle per completed candle, per timeframe (MVP2-A, G3/G4).

The timeframe is the journal's own: an M15 journal runs M15 cycles and an H1
journal runs H1 cycles, each with its own watermark, claim and alert ledger.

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
    broker_freshness,
    completed_bar,
    period,
    policy_fingerprint,
    reference_freshness,
    utc,
)

Clock = Callable[[], datetime]
PolicySource = Callable[[], ApprovedPolicy | None]
Verdict = tuple[str, str, str]

DUPLICATE_REASON = "Bar already processed: at or below the deduplication watermark"
CORRUPT_REASON = "Deduplication watermark unreadable: no candle may be processed"
LOST_CLAIM_REASON = "Cycle claim no longer held"
BOUNDARY_REASON = "Candle boundary crossed during the cycle"
EVALUATION_FAILED_REASON = "Offline cycle evaluation unavailable"
POLICY_TIMEFRAME_REASON = "Approved policy is for another timeframe"
UNEVALUATED_REASON = "No offline comparison recorded for this candle"
# The string `compare` uses when the broker candle is not the reference candle.
CANDLE_MISMATCH_REASON = "Completed candle interval differs"
# A caller may name the candle it means. These refusals happen before the claim,
# so a request about any other candle writes nothing and evaluates nothing.
UNALIGNED_REASON = "Requested candle is not a UTC boundary of this timeframe"
STALE_REQUEST_REASON = "Requested candle is not the completed candle: already past"
FUTURE_REQUEST_REASON = "Requested candle is not the completed candle: not complete yet"


class CandleMismatch(ValueError):
    """A cycle request that names a candle this engine is not completing now.

    Refused before the claim, so nothing is written, nothing is evaluated and
    no retry can be mistaken for a cycle of the requested candle.
    """

    def __init__(self, reason: str, requested: datetime, completed: datetime):
        super().__init__(reason)
        self.reason = reason
        self.requested = requested
        self.completed = completed


def run_cycle(
    journal: Journal,
    policy_source: PolicySource,
    *,
    clock: Clock | None = None,
    bar_open_utc: datetime | None = None,
    unavailable_reason: str | None = None,
) -> dict:
    """Run at most one cycle for the journal timeframe's latest completed candle.

    `clock` exists for offline tests of bar boundaries, gaps, expiry and
    restart. It is a keyword-only argument of this function alone: no HTTP
    request can reach it.

    `bar_open_utc` is the candle the caller means. The bar is still the
    engine's own — it is derived from the engine's clock and never from the
    request — but a caller that names a different candle is refused here,
    before the claim, instead of discovering afterwards that the cycle was
    about another bar. Omitting it keeps the original contract.
    """
    tick = clock or (lambda: datetime.now(UTC))
    timeframe = journal.timeframe
    now = tick()
    bar_open = completed_bar(now, timeframe)
    if bar_open_utc is not None and bar_open_utc != bar_open:
        # Before the claim: no row, no watermark move, no evaluation.
        raise CandleMismatch(
            UNALIGNED_REASON
            if bar_open_utc != completed_bar(bar_open_utc + period(timeframe), timeframe)
            else STALE_REQUEST_REASON
            if bar_open_utc < bar_open
            else FUTURE_REQUEST_REASON,
            bar_open_utc,
            bar_open,
        )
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
        if policy is not None and policy.timeframe != timeframe:
            # An approval for another timeframe authorizes nothing here, and
            # it must not reach the alert gates either.
            policy = None
            verification, reason, direction = "UNAVAILABLE", POLICY_TIMEFRAME_REASON, "NONE"
        else:
            verification, reason, direction = offline_verdict(journal, policy, bar_open, now)
            if reason == UNEVALUATED_REASON and unavailable_reason:
                reason = unavailable_reason
        if completed_bar(tick(), timeframe) != bar_open:
            # The candle rolled over while this cycle ran, so the verdict is
            # about a candle that is no longer the one being claimed.
            verification, reason, direction = "UNAVAILABLE", BOUNDARY_REASON, "NONE"
    except Exception:  # noqa: BLE001 - a failed cycle must still fail closed
        verification, reason, direction = "UNAVAILABLE", EVALUATION_FAILED_REASON, "NONE"
    try:
        # The verdict, the revalidation and the reservation in one transaction,
        # against the clock as it is now: expiry, freshness and the cooldown are
        # judged at reservation time, and a crash leaves neither half behind.
        resolved, alert = journal.finalize_cycle(
            row_id,
            verification,
            reason,
            direction,
            policy=policy,
            bar_open=bar_open,
            now=tick(),
        )
    except Exception:  # noqa: BLE001 - an unfinished cycle reserves nothing
        resolved, alert = False, "NONE"
    if not resolved:
        return _outcome(bar_open, "INTERRUPTED", "UNAVAILABLE", LOST_CLAIM_REASON, "NONE")
    return _outcome(bar_open, "RECORDED", verification, reason, direction, alert)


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
    if not policy.valid_from_utc <= now <= policy.valid_until_utc:
        return "UNAVAILABLE", "Broker approval window inactive", "NONE"
    view = journal.last_view() or {}
    try:
        capture_checked_at = utc(datetime.fromisoformat(view["capture_checked_at_utc"]))
        checked_at = utc(datetime.fromisoformat(view["checked_at_utc"]))
        if capture_checked_at > checked_at or checked_at > now:
            return "STALE", "Comparison timing invalid", "NONE"
    except KeyError:
        # Views from before capture-time separation keep their stricter rule.
        capture_checked_at = now
    except (TypeError, ValueError):
        return "UNAVAILABLE", "Comparison timing invalid", "NONE"
    stale = broker_freshness(evidence, policy, capture_checked_at)
    if stale:
        state = "UNAVAILABLE" if stale in UNAVAILABLE_BROKER_REASONS else "STALE"
        return state, stale, "NONE"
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
    if view.get("verification") == "BROKER_VERIFIED" and view.get("market_data_provenance") == "MT5_BROKER":
        return "BROKER_VERIFIED", str(view.get("reason")), direction
    if view.get("verification") != "VERIFIED":
        return (
            str(view.get("verification") or "UNAVAILABLE"),
            str(view.get("reason") or UNEVALUATED_REASON),
            direction,
        )
    return "VERIFIED", f"Approved {policy.timeframe} broker comparison passed", direction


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
