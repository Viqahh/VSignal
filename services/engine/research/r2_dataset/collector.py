"""R2A row collector.

Reuses only the accepted Phase 8 v0.2 segmented snapshots (raw candles) and
the accepted, unmodified ``features-v0.1`` engine. It deliberately never
calls Phase 4 (``evaluate_signal``) or Phase 5 (``evaluate_risk``) — that is
the defining R2 change (§8): every closed, feature-ready candle in the
approved 2022-2024 development window is a candidate opportunity, full stop.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app.features import calculate_features
from app.features.models import FeatureRow
from app.market_data.models import Candle
from research.phase8 import protocol_v0_2 as V2
from research.phase8.acquire import DATA_DIR, seg_snapshot_path
from research.phase8.dataset_io import read_snapshot

from .protocol import (
    DEVELOPMENT_END,
    DEVELOPMENT_START,
    LOWER_TIMEFRAME_PREFERENCE,
    R2_DIRECTION_BARRIER_ATR,
    R2_FEATURE_COLUMNS_V0_1,
    R2_FEATURE_SCHEMA_VERSION,
    R2_HORIZON_BARS,
    R2_LABEL_VERSION,
    ROW_ID_PREFIX,
    reject_holdout_timestamp,
)
from .resolver import resolve_direction
from .schema import R2DatasetRow


class CollectorError(RuntimeError):
    """A structural invariant of R2A row generation was violated."""


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def compute_row_id(
    *, symbol: str, timeframe: str, analysis_open_time: datetime, feature_version: str,
) -> str:
    lines = (
        ROW_ID_PREFIX,
        symbol,
        timeframe,
        _iso(analysis_open_time),
        feature_version,
        R2_FEATURE_SCHEMA_VERSION,
        R2_LABEL_VERSION,
    )
    body = ("\n".join(lines) + "\n").encode("utf-8")
    return f"{ROW_ID_PREFIX}:{hashlib.sha256(body).hexdigest()}"


def _features_dict(row: FeatureRow) -> dict:
    return {name: getattr(row, name) for name in R2_FEATURE_COLUMNS_V0_1}


class _SegmentData:
    """One segment's candle series + causal ``FeatureRow`` series for every
    timeframe, loaded once and reused as both the base-timeframe analysis
    series and a lower-timeframe resolution candidate for a coarser one."""

    def __init__(self, symbol: str, seg_name: str, data_dir: Path) -> None:
        self.series: dict[str, list[Candle]] = {}
        self.features: dict[str, list[FeatureRow]] = {}
        for timeframe in V2.TIMEFRAMES:
            path = seg_snapshot_path(symbol, timeframe, seg_name, data_dir)
            series = read_snapshot(path)
            self.series[timeframe] = series
            self.features[timeframe] = calculate_features(series)


def _causal_atr14(row: FeatureRow) -> Decimal | None:
    """``ATR14(t)`` from the causal analysis ``FeatureRow`` only — never
    reads any future candle. Safe to call before the 2025-boundary check."""
    if row.atr14 is None:  # pragma: no cover - implied false by is_ready gating upstream
        return None
    return Decimal(str(row.atr14))


def _reference_entry_and_atr(
    *, series: list[Candle], features: list[FeatureRow], index: int,
) -> tuple[Decimal | None, Decimal | None, Candle | None, int]:
    """Returns (reference_entry, atr14_decimal, entry_candle, entry_index).

    Reads ``series[index + 1]`` — the next-bar entry candle — which is
    future information relative to analysis candle ``t``. Callers MUST NOT
    invoke this before confirming ``label_expires_at < DEVELOPMENT_END``:
    for a late-2024 row, ``series[index + 1]`` can already be a 2025
    candle, and reading it before the boundary check would leak forbidden
    2025 data into a row this function has no way to mark UNAVAILABLE_BOUNDARY
    for."""
    entry_index = index + 1
    if entry_index >= len(series):
        return None, None, None, entry_index
    entry_candle = series[entry_index]
    atr14 = _causal_atr14(features[index])
    if atr14 is None:  # pragma: no cover - implied false by is_ready gating upstream
        return None, None, entry_candle, entry_index
    return entry_candle.open, atr14, entry_candle, entry_index


def _label_expires_at(analysis_close_time: datetime, timeframe: str) -> datetime:
    horizon_bars = R2_HORIZON_BARS[timeframe]
    from app.market_data.symbols import TIMEFRAME_SECONDS

    return analysis_close_time + timedelta(seconds=TIMEFRAME_SECONDS[timeframe] * horizon_bars)


def _build_row(
    *,
    symbol: str,
    timeframe: str,
    seg_name: str,
    index: int,
    seg_data: _SegmentData,
) -> R2DatasetRow:
    series = seg_data.series[timeframe]
    features = seg_data.features[timeframe]
    candle = series[index]
    row: FeatureRow = features[index]

    reject_holdout_timestamp(candle.open_time)

    row_id = compute_row_id(
        symbol=symbol, timeframe=timeframe, analysis_open_time=candle.open_time,
        feature_version=row.feature_version,
    )
    base_identity = {
        "analysis_open_time": candle.open_time,
        "analysis_close_time": candle.close_time,
        "symbol": symbol,
        "timeframe": timeframe,
        "segment": seg_name,
    }

    # §19 / boundary hardening: the 2025 boundary guard is deterministic from
    # analysis candle `t` alone (close_time + frozen horizon) and MUST run
    # before series[index + 1] / reference_entry / _reference_entry_and_atr()
    # / resolve_direction() are ever touched — otherwise a late-2024 row
    # could read a 2025 candle's open before being marked UNAVAILABLE_BOUNDARY.
    # No 2025 price is read for a row that fails this check. `atr14(t)` is
    # retained in the audit only because it is already causally available
    # from the analysis FeatureRow itself — never from a future candle.
    label_expires_at = _label_expires_at(candle.close_time, timeframe)
    if label_expires_at >= DEVELOPMENT_END:
        causal_atr14 = _causal_atr14(row)
        return R2DatasetRow(
            row_id=row_id, **base_identity, features=_features_dict(row),
            label_available=False, direction_class="UNAVAILABLE",
            resolution="UNAVAILABLE_BOUNDARY", label_expires_at=None,
            audit={
                "reference_entry": None,
                "atr14": None if causal_atr14 is None else str(causal_atr14),
                "barrier_distance": None, "upper_barrier": None,
                "lower_barrier": None, "occurred_at": None,
            },
        )

    reference_entry, atr14, entry_candle, entry_index = _reference_entry_and_atr(
        series=series, features=features, index=index
    )

    if reference_entry is None:
        return R2DatasetRow(
            row_id=row_id, **base_identity, features=_features_dict(row),
            label_available=False, direction_class="UNAVAILABLE",
            resolution="UNAVAILABLE_NO_ENTRY", label_expires_at=None,
            audit={
                "reference_entry": None, "atr14": None, "barrier_distance": None,
                "upper_barrier": None, "lower_barrier": None, "occurred_at": None,
            },
        )

    upper_barrier = reference_entry + atr14 * Decimal(str(R2_DIRECTION_BARRIER_ATR))
    lower_barrier = reference_entry - atr14 * Decimal(str(R2_DIRECTION_BARRIER_ATR))

    if not (atr14 > 0 and reference_entry > 0 and lower_barrier > 0):
        return R2DatasetRow(
            row_id=row_id, **base_identity, features=_features_dict(row),
            label_available=False, direction_class="UNAVAILABLE",
            resolution="UNAVAILABLE_INVALID_BARRIER", label_expires_at=None,
            audit={
                "reference_entry": str(reference_entry), "atr14": str(atr14),
                "barrier_distance": str(atr14), "upper_barrier": str(upper_barrier),
                "lower_barrier": str(lower_barrier), "occurred_at": None,
            },
        )

    audit_base = {
        "reference_entry": str(reference_entry), "atr14": str(atr14),
        "barrier_distance": str(atr14), "upper_barrier": str(upper_barrier),
        "lower_barrier": str(lower_barrier),
    }

    lower_candidates: list[tuple[str, list[Candle]]] = [
        (lower_tf, seg_data.series[lower_tf])
        for lower_tf in LOWER_TIMEFRAME_PREFERENCE.get(timeframe, ())
    ]

    result = resolve_direction(
        upper_barrier=upper_barrier, lower_barrier=lower_barrier, series=series,
        entry_index=entry_index, label_expires_at=label_expires_at,
        base_timeframe=timeframe, lower_candidates=lower_candidates,
    )

    return R2DatasetRow(
        row_id=row_id, **base_identity, features=_features_dict(row),
        label_available=result.direction_class != "UNAVAILABLE",
        direction_class=result.direction_class, resolution=result.resolution,
        label_expires_at=label_expires_at,
        audit={
            **audit_base,
            "occurred_at": None if result.occurred_at is None else _iso(result.occurred_at),
        },
    )


def _feature_ready_indices(
    features: list[FeatureRow], series: list[Candle]
) -> list[int]:
    return [
        i
        for i, (row, candle) in enumerate(zip(features, series, strict=True))
        if row.is_ready and DEVELOPMENT_START <= candle.open_time < DEVELOPMENT_END
    ]


def _collect_symbol(symbol: str, data_dir: Path) -> tuple[list[R2DatasetRow], dict]:
    rows: list[R2DatasetRow] = []
    reconciliation: dict[tuple[str, str, str], dict] = {}

    for seg_name, _lo, _hi in V2.SEGMENTS:
        seg_data = _SegmentData(symbol, seg_name, data_dir)
        for timeframe in V2.TIMEFRAMES:
            series = seg_data.series[timeframe]
            features = seg_data.features[timeframe]
            source_count = sum(
                1 for c in series if DEVELOPMENT_START <= c.open_time < DEVELOPMENT_END
            )
            indices = _feature_ready_indices(features, series)
            symbol_rows = [
                _build_row(symbol=symbol, timeframe=timeframe, seg_name=seg_name, index=i,
                           seg_data=seg_data)
                for i in indices
            ]
            rows.extend(symbol_rows)
            reconciliation[(symbol, timeframe, seg_name)] = {
                "source_candle_count": source_count,
                "feature_ready_count": len(indices),
                "candidate_opportunities": len(symbol_rows),
                "missing_next_entry_count": sum(
                    1 for r in symbol_rows if r.resolution == "UNAVAILABLE_NO_ENTRY"
                ),
                "invalid_barrier_count": sum(
                    1 for r in symbol_rows if r.resolution == "UNAVAILABLE_INVALID_BARRIER"
                ),
                "boundary_unavailable_count": sum(
                    1 for r in symbol_rows if r.resolution == "UNAVAILABLE_BOUNDARY"
                ),
                "truncated_count": sum(
                    1 for r in symbol_rows if r.resolution == "UNAVAILABLE_TRUNCATED"
                ),
                "ambiguous_count": sum(
                    1 for r in symbol_rows if r.resolution == "UNAVAILABLE_AMBIGUOUS"
                ),
                "label_available_count": sum(1 for r in symbol_rows if r.label_available),
                "buy_count": sum(1 for r in symbol_rows if r.direction_class == "BUY"),
                "sell_count": sum(1 for r in symbol_rows if r.direction_class == "SELL"),
                "no_trade_count": sum(1 for r in symbol_rows if r.direction_class == "NO_TRADE"),
            }
        del seg_data

    return rows, reconciliation


def _sort_key(r: R2DatasetRow) -> tuple:
    return (r.analysis_open_time, r.symbol, r.timeframe)


def collect(data_dir: Path = DATA_DIR, *, symbols: tuple[str, ...] | None = None) -> tuple[
    list[R2DatasetRow], dict
]:
    """Build every R2A candidate row from the accepted Phase 8 v0.2 segmented
    snapshots. Never calls Phase 4/5. Rows are returned sorted by the frozen
    canonical ``(analysis_open_time, symbol, timeframe)`` order — important
    for deterministic hashing and for any Decimal-sensitive aggregation."""
    from .protocol import SYMBOLS

    rows: list[R2DatasetRow] = []
    reconciliation: dict = {}
    for symbol in symbols or SYMBOLS:
        symbol_rows, symbol_recon = _collect_symbol(symbol, data_dir)
        rows.extend(symbol_rows)
        reconciliation.update(symbol_recon)

    rows.sort(key=_sort_key)

    ids = [r.row_id for r in rows]
    if len(set(ids)) != len(ids):  # pragma: no cover - would indicate a hash collision or bug
        raise CollectorError("duplicate row_id detected across the candidate universe")

    return rows, reconciliation
