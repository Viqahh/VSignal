"""A11B forward identity: deterministic, immutable, provider-free.

Two digests over the accepted newline-joined full-SHA-256 style used by
`historical_evaluation.aggregation.opportunity_id`:

* `forward_signal_id` binds the sealed plan **including its geometry**, so a
  re-analysis with different prices can never collide with a tracked signal;
* `tracking_slot_key` binds the decision slot only, so one slot can be
  sealed exactly once.

`generated_at`/`sealed_at` are deliberately **not** hashed. Hashing a
wall-clock instant would make every retry a new signal, which is the
opposite of the idempotency this module exists to provide.

Forward identity carries **no `dataset_hash`**. Its absence is a structural
discriminator from every historical identity, which requires one.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal

from .domain import (
    ABSENT_VERSION,
    CROSS_ASSET_ANALYSIS_CONTRACT_VERSION,
    CROSS_ASSET_TARGET_LEVEL,
    CRYPTO_TARGET_LEVELS,
    CRYPTO_V3_ANALYSIS_CONTRACT_VERSION,
    FORWARD_OPPORTUNITY_IDENTITY_VERSION,
    FORWARD_SIGNAL_IDENTITY_VERSION,
    AnchorKind,
    ForwardEvidenceClass,
    ForwardSurface,
    ForwardTrackingError,
)

_FORWARD = ForwardEvidenceClass.FORWARD_OBSERVED.value


def canonical_decimal(value: Decimal) -> str:
    """One deterministic, **context-independent** representation.

    Scale-equivalent values serialise identically, so `Decimal("1")`,
    `Decimal("1.0")` and `Decimal("1.00")` all give `"1"` and therefore one
    identity. `str(Decimal)` is not used: its output carries whichever scale
    the constructing model produced, so one price arriving from two code
    paths would otherwise mint two identities.

    **No context-sensitive operation is used.** `normalize()`, `quantize()`
    and unary plus all apply the active `decimal` context and will silently
    round a value whose significant digits exceed its precision -- with the
    default precision of 28, a 34-digit price lost six digits. Rendering the
    original object with positional `f` and stripping only insignificant
    fractional zeros is exact at any precision, and raising the global
    context would be a workaround rather than a fix.

    No exponent, no insignificant trailing zeros, no trailing point, no
    rounding. Non-finite values are rejected rather than encoded.
    """
    if not isinstance(value, Decimal):
        raise ForwardTrackingError("an identity price must be a Decimal")
    if not value.is_finite():
        raise ForwardTrackingError("an identity price must be finite")
    if value == 0:
        # -0, 0.00 and 0E-8 all collapse to one canonical zero.
        return "0"
    # `:f` renders the *original* object positionally: no context, no
    # rounding, exponents expanded.
    text = f"{value:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _utc_seconds(value: datetime, field: str) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ForwardTrackingError(f"{field} must be timezone-aware")
    if value.utcoffset() != UTC.utcoffset(value):
        raise ForwardTrackingError(f"{field} must be UTC")
    return value.isoformat(timespec="seconds")


def canonical_target_levels(
    levels: Sequence[tuple[str, Decimal]],
) -> tuple[tuple[str, Decimal], ...]:
    """Reorder one plan's targets into the frozen canonical order.

    Caller order must not affect identity: `2=110;1=105;3=115` and
    `1=105;2=110;3=115` are the same geometry and must mint the same signal
    id, or a retry that happened to enumerate targets differently would
    look like a different plan. Canonicalising is preferred over failing
    closed precisely because it preserves retry idempotency.

    The level set must be exactly one accepted family shape: crypto
    `("1","2","3")` or cross-asset `("PRIMARY",)`. An unknown or duplicated
    level is refused rather than silently ordered.
    """
    if not levels:
        raise ForwardTrackingError("a tracked plan must declare at least one target")
    seen = [level for level, _ in levels]
    if len(set(seen)) != len(seen):
        raise ForwardTrackingError(f"duplicate target level in {seen}")
    by_level = dict(levels)
    for accepted in (CRYPTO_TARGET_LEVELS, (CROSS_ASSET_TARGET_LEVEL,)):
        if set(seen) == set(accepted):
            return tuple((level, by_level[level]) for level in accepted)
    raise ForwardTrackingError(
        f"target levels {sorted(seen)} are not an accepted family shape: "
        f"{list(CRYPTO_TARGET_LEVELS)} or [{CROSS_ASSET_TARGET_LEVEL!r}]"
    )


def target_geometry(levels: Sequence[tuple[str, Decimal]]) -> str:
    """Canonical `level=price` pairs in the frozen level order.

    Binding the prices and not merely the labels is what stops two
    materially different plans over one slot -- same entry and stop,
    different targets -- from colliding on a single identity.
    """
    ordered = canonical_target_levels(levels)
    return ";".join(f"{level}={canonical_decimal(price)}" for level, price in ordered)


def _digest(parts: Sequence[str]) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def forward_signal_id(
    *,
    asset_family: str,
    instrument: str,
    timeframe: str,
    trading_style: str,
    requested_strategy_family: str,
    selected_strategy_family: str,
    direction: str,
    analysis_bar_open_time: datetime,
    analysis_bar_close_time: datetime,
    entry: Decimal,
    stop: Decimal,
    target_policy_version: str,
    targets: Sequence[tuple[str, Decimal]],
    analysis_contract_version: str,
    feature_version: str,
    strategy_version: str,
    router_version: str,
    risk_version: str,
) -> str:
    """The frozen A11A signal identity, in the accepted field order."""
    if direction not in {"BUY", "SELL"}:
        raise ForwardTrackingError("a tracked signal must be BUY or SELL")
    return _digest(
        (
            FORWARD_SIGNAL_IDENTITY_VERSION,
            _FORWARD,
            asset_family,
            instrument,
            timeframe,
            trading_style,
            requested_strategy_family,
            selected_strategy_family,
            direction,
            _utc_seconds(analysis_bar_open_time, "analysis_bar_open_time"),
            _utc_seconds(analysis_bar_close_time, "analysis_bar_close_time"),
            canonical_decimal(entry),
            canonical_decimal(stop),
            target_policy_version,
            target_geometry(targets),
            analysis_contract_version,
            feature_version,
            strategy_version,
            router_version,
            risk_version,
        )
    )


def tracking_slot_key(
    *,
    asset_family: str,
    instrument: str,
    timeframe: str,
    trading_style: str,
    requested_strategy_family: str,
    analysis_bar_open_time: datetime,
) -> str:
    """The decision slot, independent of plan geometry.

    Carries a UNIQUE constraint in storage: a second, materially different
    analysis of the same slot is refused for tracking rather than silently
    tracked twice. The first sealed plan wins; there is no re-seal.
    """
    return _digest(
        (
            FORWARD_SIGNAL_IDENTITY_VERSION,
            _FORWARD,
            asset_family,
            instrument,
            timeframe,
            trading_style,
            requested_strategy_family,
            _utc_seconds(analysis_bar_open_time, "analysis_bar_open_time"),
        )
    )


def anchor_value(kind: AnchorKind, value: datetime | date) -> str:
    """Render a source-native anchor without inventing precision.

    A `SESSION_DATE`/`OBSERVED_DATE` anchor stays an ISO date. Promoting it
    to midnight UTC would assert an observation instant the runtime never
    published.
    """
    if kind is AnchorKind.BAR_OPEN_UTC:
        if not isinstance(value, datetime):
            raise ForwardTrackingError("BAR_OPEN_UTC requires an aware-UTC datetime")
        return _utc_seconds(value, "anchor_value")
    if isinstance(value, datetime):
        raise ForwardTrackingError(f"{kind.value} requires a date, not a datetime")
    if not isinstance(value, date):
        raise ForwardTrackingError(f"{kind.value} requires a date")
    return value.isoformat()


def forward_opportunity_id(
    *,
    surface: ForwardSurface,
    analysis_contract_version: str,
    asset_family: str,
    instrument: str,
    timeframe: str | None,
    data_shape: str | None,
    trading_style: str,
    requested_strategy_family: str,
    anchor_kind: AnchorKind,
    anchor: datetime | date,
) -> str:
    """The frozen A11A opportunity identity.

    One row per unique accepted decision slot: retries and concurrent
    duplicates over the identical preimage collapse to one identity, so the
    decision population A12 will later read is never inflated by HTTP
    behaviour.
    """
    return _digest(
        (
            FORWARD_OPPORTUNITY_IDENTITY_VERSION,
            _FORWARD,
            surface.value,
            analysis_contract_version,
            asset_family,
            instrument,
            timeframe or ABSENT_VERSION,
            data_shape or ABSENT_VERSION,
            trading_style,
            requested_strategy_family,
            anchor_kind.value,
            anchor_value(anchor_kind, anchor),
        )
    )


def crypto_versions(
    *,
    feature_version: str,
    strategy_version: str,
    risk_version: str,
    router_version: str | None,
) -> Mapping[str, str]:
    """Crypto v3's real runtime version fields.

    `router_version` is present only for an AUTO request; a manual request
    genuinely has none, so it becomes the literal absent marker.
    """
    return {
        "analysis_contract_version": CRYPTO_V3_ANALYSIS_CONTRACT_VERSION,
        "feature_version": feature_version,
        "strategy_version": strategy_version,
        "router_version": router_version or ABSENT_VERSION,
        "risk_version": risk_version,
    }


def cross_asset_versions(
    *, feature_version: str, risk_version: str
) -> Mapping[str, str]:
    """Cross-asset's real runtime version fields.

    `CrossAssetAnalysis` exposes `contract_version`, `feature_version` and
    `risk_version` and **nothing else** -- it has no `strategy_version` and
    no `router_version`. Both are therefore the literal absent marker rather
    than an invented value.
    """
    return {
        "analysis_contract_version": CROSS_ASSET_ANALYSIS_CONTRACT_VERSION,
        "feature_version": feature_version,
        "strategy_version": ABSENT_VERSION,
        "router_version": ABSENT_VERSION,
        "risk_version": risk_version,
    }


def first_admissible_market_key(
    *,
    sealed_at: datetime,
    analysis_bar_close_time: datetime,
    timeframe_seconds: int,
) -> datetime:
    """The only live admissibility threshold (A11A §3.2).

    ``causal_cut = max(sealed_at, analysis_bar_close_time)`` and the result
    is the first canonical bar-open key at or after it. A whole bar is
    admissible only when its interval *starts* at or after the cut, so a bar
    straddling T0 -- which aggregates activity from before the signal
    existed -- is never evidence. The deprecated
    ``first_admissible_close_time`` threshold does not exist here: any
    close-time rule admits exactly that straddling bar.

    A11B provides the derivation and stores the result. Evaluating outcome
    bars against it is A11C's.
    """
    if timeframe_seconds <= 0:
        raise ForwardTrackingError("timeframe_seconds must be positive")
    _utc_seconds(sealed_at, "sealed_at")
    _utc_seconds(analysis_bar_close_time, "analysis_bar_close_time")
    causal_cut = max(sealed_at, analysis_bar_close_time)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    elapsed = (causal_cut - epoch).total_seconds()
    bars, remainder = divmod(elapsed, timeframe_seconds)
    if remainder > 0:
        bars += 1
    return epoch.fromtimestamp(bars * timeframe_seconds, tz=UTC)
