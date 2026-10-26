"""The internal tracking side effect at the accepted analysis boundaries.

**The public response body and schema are unchanged.** Nothing about
forward tracking is added to either artifact: A11 is machine-owned
persistence, and A12 owns the product surface. The only observable
difference is a durable row.

Fails closed. A successfully computed A11-observed decision must not
silently escape the decision population because a write failed, so a
tracking failure becomes a sanitized internal error rather than a 200 with
the decision dropped. Raw database text is never surfaced.

Tracking runs only when `VSIGNAL_FORWARD_TRACKING_ENABLED` is explicitly
on. It is deliberately **not** inferred from the presence of
`DATABASE_URL`: that would enable durable writes in every environment that
happens to have one, including a test run or a developer machine whose
`.env` points at production. Enabling forward tracking is an explicit
server-owned act, and until it is enabled the accepted v3 and cross-asset
contracts behave exactly as accepted. The switch lives in this package's
own settings object: `app.config` is frozen legacy production code and is
not modified.

Once enabled, a configured database is required and a write failure fails
closed -- the switch is what makes "no store configured" and "the store
rejected the write" two different things instead of one silent one.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..domain import ForwardTrackingError
from .capture import ForwardCapture, cross_asset_capture, crypto_capture
from .settings import ForwardTrackingSettings
from .tracking import capture_forward_decision

__all__ = [
    "ForwardTrackingUnavailable",
    "sealed_now",
    "tracking_enabled",
    "track_cross_asset_analysis",
    "track_crypto_analysis_v3",
]


class ForwardTrackingUnavailable(RuntimeError):
    """A stable, sanitized internal failure for the HTTP boundary."""

    code = "FORWARD_TRACKING_UNAVAILABLE"
    message = "the forward decision could not be recorded"


def sealed_now() -> datetime:
    """The server-owned seal instant.

    Never the client's, and never `generated_at`: the causal cut is
    `max(sealed_at, analysis_bar_close_time)`, so substituting generation
    time would let an ingestion delay admit a bar that closed before the
    tracking record existed.
    """
    return datetime.now(tz=UTC)


def _commit(capture: ForwardCapture) -> dict[str, Any] | None:
    from app.persistence.db import get_engine

    with get_engine().begin() as conn:
        return capture_forward_decision(conn, capture)


def tracking_enabled() -> bool:
    """Read the switch per call, so a test or an operator toggle is seen
    without a process restart and without a module-level cache."""
    return ForwardTrackingSettings().enabled


def _track(build, artifact, *, sealed_at: datetime | None) -> dict[str, Any] | None:
    if not tracking_enabled():
        return None
    try:
        capture = build(artifact, sealed_at=sealed_at or sealed_now())
        return _commit(capture)
    except ForwardTrackingError:
        raise
    except Exception as exc:
        raise ForwardTrackingUnavailable(
            ForwardTrackingUnavailable.message
        ) from exc


def track_crypto_analysis_v3(
    analysis, *, sealed_at: datetime | None = None
) -> dict[str, Any] | None:
    """Record exactly one durable opportunity for this v3 decision."""
    return _track(crypto_capture, analysis, sealed_at=sealed_at)


def track_cross_asset_analysis(
    analysis, *, sealed_at: datetime | None = None
) -> dict[str, Any] | None:
    """Record exactly one durable opportunity for this cross-asset decision."""
    return _track(cross_asset_capture, analysis, sealed_at=sealed_at)
