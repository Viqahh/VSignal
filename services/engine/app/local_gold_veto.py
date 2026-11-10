"""H1-filter-for-M15: a veto contract, prepared and deliberately not wired.

MVP2-E forbids an H1 verdict from influencing an M15 one, and any
cross-timeframe rule is new decision authority that needs its own approval.
So this module is the contract only: nothing in the engine imports it, and
`ENABLED` stays False until that approval exists.

What the contract guarantees whenever it is used:

- It can only **withhold** an M15 BUY/SELL. It never creates a direction,
  never flips one and never turns NO_TRADE into a trade, so
  `CrossAssetAnalysisService` stays the only decision authority.
- It reads the H1 cycle **record** (the audit row an H1 journal already
  wrote), never H1 market data.
- No lookahead: only the H1 candle that had fully closed when the M15 candle
  closed may be used. A later H1 candle is refused as a mismatch.
- Fail closed: a missing, unverified or mismatched H1 record vetoes.
"""

from __future__ import annotations

from datetime import datetime

from app.local_gold import completed_bar, period, utc

ENABLED = False

PASS_REASON = "H1 filter agrees with the M15 direction"
NOT_DIRECTIONAL = "No M15 trade to filter"
MISSING_REASON = "H1 filter unavailable: no H1 cycle record"
MISMATCH_REASON = "H1 filter unavailable: record is not the H1 candle closed at M15 close"
UNVERIFIED_REASON = "H1 filter unavailable: H1 cycle not verified"
DISAGREE_REASON = "H1 filter vetoed: H1 direction does not confirm M15"


def h1_veto(
    m15_direction: str, m15_bar_open: datetime, h1_record: dict | None
) -> tuple[bool, str]:
    """Whether an M15 direction may stand, given the H1 cycle record.

    Returns `(allowed, reason)`. `allowed` is False only to withhold a BUY or
    SELL; a non-directional M15 verdict passes through untouched because there
    is nothing to withhold and nothing may be added.
    """
    if m15_direction not in ("BUY", "SELL"):
        return True, NOT_DIRECTIONAL
    if not h1_record:
        return False, MISSING_REASON
    try:
        h1_open = utc(datetime.fromisoformat(str(h1_record["bar_open_utc"])))
    except (KeyError, TypeError, ValueError):
        return False, MISMATCH_REASON
    if h1_open != completed_bar(utc(m15_bar_open) + period("M15"), "H1"):
        return False, MISMATCH_REASON
    if h1_record.get("verification") != "VERIFIED":
        return False, UNVERIFIED_REASON
    if h1_record.get("direction") != m15_direction:
        return False, DISAGREE_REASON
    return True, PASS_REASON
