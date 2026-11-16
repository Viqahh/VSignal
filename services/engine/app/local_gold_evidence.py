"""Accepting one broker capture: the single copy of the ingest contract.

Extracted unchanged from the owner-local `/evidence` route so the multi-user
platform submits evidence through exactly the same rules rather than a second,
divergent copy of them. Every refusal invalidates the source, in the same
order and for the same reasons as before, and nothing here reads the process
environment: the journal and the timeframe are given.
"""

from __future__ import annotations

import json
from datetime import datetime

from pydantic import ValidationError

from app.local_gold import BrokerEvidence, Journal

MAX_EVIDENCE_BYTES = 32768


class EvidenceRefused(RuntimeError):
    """A capture that was not accepted. Carries the owner-local HTTP status."""

    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def accept(
    journal: Journal, raw: bytes, timeframe: str, *, scope: tuple[str, str] | None = None
) -> tuple[BrokerEvidence, BrokerEvidence | None]:
    """Validate, bind and ingest one capture.

    Returns the accepted evidence and the evidence it replaced, so a caller can
    tell a new completed candle from a re-read of the same one. Raises
    `EvidenceRefused` for anything else, having already invalidated the source.

    `scope` is the approved (server, symbol) when the deployment has an
    approval to judge the capture against. It is the strongest statement of
    which terminal may write here, so it wins; with no approval the journal
    falls back to the scope its own first capture established.
    """
    if len(raw) > MAX_EVIDENCE_BYTES:
        journal.invalidate_source()
        raise EvidenceRefused(413, "oversized broker evidence")
    try:
        evidence = BrokerEvidence.model_validate(json.loads(raw, object_pairs_hook=_unique))
        if evidence.terminal_capture_utc is not None:
            raise ValueError("untrusted terminal capture claim")
        if evidence.capture_after_utc is not None:
            # Only this backend may state what its own challenge proves.
            raise ValueError("untrusted capture binding claim")
        if evidence.timeframe != timeframe:
            # Evidence for one timeframe never lands in another's journal.
            raise ValueError("evidence timeframe differs from route")
        if scope is not None and (evidence.server, evidence.symbol) != scope:
            raise ValueError("evidence names a broker or symbol outside the approved scope")
        conflict = journal.scope_conflict(evidence)
        if conflict:
            raise ValueError(conflict)
    except (ValidationError, ValueError, UnicodeError) as exc:
        journal.invalidate_source()
        raise EvidenceRefused(422, "invalid broker evidence") from exc
    accepted, issued_at = journal.consume_challenge(evidence.capture_challenge)
    if not accepted:
        journal.invalidate_source()
        raise EvidenceRefused(
            409, "capture challenge missing, unsolicited, wrong or already used"
        )
    if issued_at is not None:
        # Revalidate the whole model: the binding must satisfy every ordering
        # rule, and model_copy would otherwise install it unchecked.
        try:
            evidence = BrokerEvidence.model_validate(
                {**evidence.model_dump(mode="json"), "capture_after_utc": issued_at.isoformat()}
            )
        except (ValidationError, ValueError) as exc:
            journal.invalidate_source()
            raise EvidenceRefused(422, "invalid capture binding") from exc
    previous = journal.latest()
    if not journal.ingest(evidence):
        journal.invalidate_source()
        raise EvidenceRefused(409, "duplicate or out-of-order broker evidence")
    return evidence, previous


def capture_lower_bound(evidence: BrokerEvidence) -> datetime | None:
    """The earliest moment this capture can be shown to postdate."""
    return evidence.terminal_capture_utc or evidence.host_observed_before_utc
