"""The synthetic environment the platform is accepted against.

Everything here is labelled `SYNTHETIC-ONLY` and is refused unless the
deployment declares itself synthetic in its own environment
(`VSIGNAL_PLATFORM_SYNTHETIC=true`). It exists so the whole automatic
pipeline — capture, verification, decision, cycle, execution, alerts — can be
exercised and accepted without a provider request, a broker connection or a
real approval, and so that no part of it has to be stubbed out to run.

A decision made from this data is still a real decision of the canonical
analysis service; what is synthetic is the market data and the approval. Every
surface that reports such a decision labels its provenance `SYNTHETIC`, so a
reader can never mistake it for an observation of a real market.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.local_gold import ApprovedPolicy, BrokerEvidence, completed_bar, period
from app.platform import config

PROVENANCE = "SYNTHETIC"
APPROVAL_PREFIX = "SYNTHETIC-ONLY"
BARS = 60


class NotSynthetic(RuntimeError):
    """Asked for synthetic data on a deployment that has not declared itself one."""


def _require_synthetic() -> None:
    if not config.synthetic():
        raise NotSynthetic(
            "synthetic market data and approvals are refused unless "
            "VSIGNAL_PLATFORM_SYNTHETIC=true"
        )


def _bar_index(open_time: datetime, timeframe: str) -> int:
    """Which bar this is, counted in whole periods since the epoch."""
    return int(open_time.timestamp()) // int(period(timeframe).total_seconds())


def _level(open_time: datetime, timeframe: str, position: int, seed: str) -> Decimal:
    """A deterministic price path: same seed, bar and position, same price.

    It rises across the window, so the canonical analysis service has a
    direction to find, and it shifts from one bar to the next, so consecutive
    windows are not identical. Nothing random is involved: an acceptance run
    can be repeated exactly.
    """
    window = _bar_index(open_time, timeframe) % 20
    wobble = int(hashlib.sha256(f"{seed}:{position}".encode()).hexdigest()[:4], 16) % 7
    return Decimal("2500") + Decimal(window) + Decimal(position) + Decimal(wobble) / Decimal(10)


def candles(now: datetime, timeframe: str, seed: str = "vsignal") -> tuple[CrossAssetCandle, ...]:
    _require_synthetic()
    step = period(timeframe)
    latest = completed_bar(now, timeframe)
    start = latest - step * (BARS - 1)
    series = []
    for position in range(BARS):
        base = _level(latest, timeframe, position, seed)
        series.append(
            CrossAssetCandle(
                provider=CrossAssetProviderId.TWELVE_DATA,
                instrument="XAUUSD",
                asset_class="METAL",
                timeframe=timeframe,
                open_time=start + step * position,
                open=base,
                high=base + Decimal("3"),
                low=base - Decimal("1"),
                close=base + Decimal("2"),
                volume=None,
                is_closed=True,
            )
        )
    return tuple(series)


class SyntheticMarketData:
    """A gateway shaped like the live one, serving the deterministic path above."""

    provenance = PROVENANCE

    def __init__(self, clock=None, seed: str = "vsignal") -> None:
        self._clock = clock or (lambda: datetime.now(UTC))
        self._seed = seed

    def fetch(self, capability=None, *_args, **_kwargs):
        timeframe = getattr(capability, "timeframe", None) or "M15"
        return candles(self._clock(), str(timeframe), self._seed)


def approval(now: datetime, timeframe: str) -> ApprovedPolicy:
    """A synthetic approval. It names no real approval, rights or proof.

    Every bound is complete, because the accepted freshness and quote gates
    refuse a partial policy outright. The host-clock and quote policies are
    present for the same reason: a synthetic run must pass the *real* gates,
    not a relaxed set of them.
    """
    _require_synthetic()
    seconds = int(period(timeframe).total_seconds())
    suffix = "" if timeframe == "M15" else f"-{timeframe}"
    return ApprovedPolicy(
        approval_id=f"{APPROVAL_PREFIX}{suffix}",
        timeframe=timeframe,
        chart_price_basis="BID",
        reference_price_basis="BID",
        reference_basis_proof_id=APPROVAL_PREFIX,
        source_rights_id=APPROVAL_PREFIX,
        utc_dst_proof_id=APPROVAL_PREFIX,
        host_clock_proof_id=APPROVAL_PREFIX,
        max_host_observation_seconds=10,
        max_host_clock_drift_seconds=Decimal("1"),
        broker_utc_offset_seconds=0,
        valid_from_utc=now - timedelta(hours=1),
        valid_until_utc=now + timedelta(hours=12),
        max_bridge_lag_seconds=10,
        max_quote_age_seconds=600,
        max_bar_age_seconds=seconds,
        max_reference_age_seconds=seconds,
        max_price_delta=Decimal("0"),
        quote_policy_id=APPROVAL_PREFIX,
        max_quote_entry_delta=Decimal("50"),
        max_spread=Decimal("1"),
        alert_expiry_seconds=120,
        cooldown_seconds=0,
        max_monitor_gap_seconds=max(600, seconds),
    )


def capture(
    now: datetime, timeframe: str, challenge: str, seed: str = "vsignal"
) -> BrokerEvidence:
    """One synthetic capture of the timeframe's completed candle.

    Shaped exactly like a real host-witnessed terminal capture and bound to the
    backend's own challenge, so it goes through the accepted ingest path rather
    than a relaxed copy of it. `terminal_capture_utc` is deliberately unset:
    only a real terminal may claim that, and the ingest route refuses the
    claim. `capture_after_utc` is likewise unset, because only the backend may
    state what its own challenge proves.
    """
    _require_synthetic()
    step = period(timeframe)
    closed_open = completed_bar(now, timeframe)
    running_open = closed_open + step
    latest = candles(now, timeframe, seed)[-1]
    if latest.open_time != closed_open:  # pragma: no cover - guarded invariant
        raise NotSynthetic("synthetic series does not end on the completed candle")
    reference = latest.close
    return BrokerEvidence(
        nonce=secrets.token_hex(16),
        timeframe=timeframe,
        chart_price_basis="BID",
        capture_challenge=challenge,
        tick_time_msc_raw=int(now.timestamp() * 1000),
        snapshot_sha256=hashlib.sha256(
            f"{seed}:{timeframe}:{closed_open.isoformat()}:{now.timestamp()}".encode()
        ).hexdigest(),
        # The witnessing order the evidence contract requires:
        # host_before <= bridge_before <= bridge_after <= host_after.
        # The read ends at `now` rather than before it, because the backend
        # binds the capture to the challenge it issued just beforehand and a
        # read that ended before issuance would be refused as future dated.
        host_observed_before_utc=now - timedelta(seconds=2),
        bridge_read_before_utc=now - timedelta(seconds=1),
        file_modified_utc=now - timedelta(seconds=1),
        bridge_read_after_utc=now,
        host_observed_after_utc=now,
        # Exactly the wall interval above, so the approved drift bound is met
        # rather than approximated.
        host_monotonic_elapsed_ns=2_000_000_000,
        # Broker time stays raw and naive. The synthetic offset is zero, so the
        # tick sits at the witnessing upper bound and inside the running candle.
        tick_time_server=now.replace(tzinfo=None),
        closed_open_server=closed_open.replace(tzinfo=None),
        running_open_server=running_open.replace(tzinfo=None),
        bid=reference,
        ask=reference + Decimal("0.1"),
        open=latest.open,
        high=latest.high,
        low=latest.low,
        close=latest.close,
    )
