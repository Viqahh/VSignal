"""Phase 11 row collector.

Reuses the accepted, unchanged Phase 3->4->5->7 pipeline and the already
accepted Phase 8 ``baseline-eval-v0.2`` segmented snapshots — the exact
technique Research Interlude R1 used. It never writes a second barrier
resolver: every TP1/TP2/TP3 outcome is taken verbatim from the accepted
``BacktestTrade``. It only *re-derives* the full causal ``FeatureRow`` that
``BacktestTrade`` does not persist, by replaying the exact same pure
functions on the exact same inputs at the exact same index, and asserts the
replay reproduces the accepted trade identity exactly.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path

from app.backtest.models import BacktestTrade, Outcome
from app.features import calculate_features
from app.features.models import FeatureRow
from app.risk import evaluate_risk
from app.signals import evaluate_signal
from research.phase8 import protocol_v0_2 as V2
from research.phase8.acquire import DATA_DIR, seg_snapshot_path
from research.phase8.dataset_io import read_snapshot
from research.phase8.evaluate import SymbolRun, run_symbol_segmented

from .protocol import MODEL_FEATURE_COLUMNS_V0_1, ROW_ID_PREFIX, reject_holdout_timestamp
from .schema import MLDatasetRow


class CollectorError(RuntimeError):
    """The replay failed to reproduce an accepted Phase 8 trade exactly."""


def _iso(dt: datetime) -> str:
    from datetime import UTC

    return dt.astimezone(UTC).isoformat()


def compute_row_id(
    *, symbol: str, timeframe: str, side: str, analysis_open_time: datetime,
    feature_version: str, strategy_version: str, risk_version: str,
) -> str:
    lines = (
        ROW_ID_PREFIX,
        symbol,
        timeframe,
        side,
        _iso(analysis_open_time),
        feature_version,
        strategy_version,
        risk_version,
    )
    body = ("\n".join(lines) + "\n").encode("utf-8")
    return f"{ROW_ID_PREFIX}:{hashlib.sha256(body).hexdigest()}"


def _label_for_tp1(outcome: Outcome) -> tuple[bool, int | None]:
    if outcome is Outcome.WIN:
        return True, 1
    if outcome in (Outcome.LOSS, Outcome.EXPIRED):
        return True, 0
    if outcome is Outcome.INSUFFICIENT_DATA:
        return False, None
    raise CollectorError(f"unexpected TP1 outcome {outcome!r}")  # pragma: no cover


#: raw_score/technical_score/signal_strength live on the Phase 4 SignalDecision,
#: not on FeatureRow.
_SIGNAL_DERIVED_COLUMNS = ("raw_score", "technical_score", "signal_strength")


def _features_dict(row: FeatureRow, signal) -> dict:
    out: dict = {}
    for name in MODEL_FEATURE_COLUMNS_V0_1:
        out[name] = getattr(signal, name) if name in _SIGNAL_DERIVED_COLUMNS else getattr(row, name)
    return out


def _audit_dict(trade: BacktestTrade) -> dict:
    t1, t2, t3 = trade.target_outcomes
    return {
        "tp1_resolution": str(t1.resolution),
        "tp1_gross_r": None if t1.gross_r is None else str(t1.gross_r),
        "tp1_net_r_base": None if t1.net_r is None else str(t1.net_r),
        "tp2_outcome": str(t2.outcome),
        "tp2_gross_r": None if t2.gross_r is None else str(t2.gross_r),
        "tp2_net_r_base": None if t2.net_r is None else str(t2.net_r),
        "tp3_outcome": str(t3.outcome),
        "tp3_gross_r": None if t3.gross_r is None else str(t3.gross_r),
        "tp3_net_r_base": None if t3.net_r is None else str(t3.net_r),
        "reference_entry": str(trade.reference_entry),
        "stop": str(trade.stop),
        "risk_distance": str(trade.risk_distance),
        "expires_at": _iso(trade.expires_at),
    }


def _enrich_symbol(
    symbol: str, trades: tuple[BacktestTrade, ...], data_dir: Path
) -> list[MLDatasetRow]:
    by_seg_tf: dict[tuple[str, str], dict[datetime, BacktestTrade]] = {}
    for t in trades:
        seg = V2.segment_of(t.analysis_open_time)
        if seg is None:  # pragma: no cover - would mean a trade inside the excluded incident
            raise CollectorError(
                f"{symbol} {t.timeframe} trade at {t.analysis_open_time.isoformat()} "
                "does not belong to either official segment"
            )
        by_seg_tf.setdefault((seg, t.timeframe), {})[t.analysis_open_time] = t

    matched: set[tuple[str, str, datetime]] = set()
    out: list[MLDatasetRow] = []

    for seg_name, _lo, _hi in V2.SEGMENTS:
        for timeframe in V2.TIMEFRAMES:
            wanted = by_seg_tf.get((seg_name, timeframe), {})
            if not wanted:
                continue
            series = read_snapshot(seg_snapshot_path(symbol, timeframe, seg_name, data_dir))
            features = calculate_features(series)
            open_to_index = {c.open_time: i for i, c in enumerate(series)}

            for open_time, trade in wanted.items():
                reject_holdout_timestamp(open_time)
                idx = open_to_index.get(open_time)
                if idx is None:  # pragma: no cover - defensive
                    raise CollectorError(
                        f"{symbol} {timeframe} {seg_name}: accepted trade at "
                        f"{open_time.isoformat()} not found in the segment series"
                    )
                row: FeatureRow = features[idx]
                candle = series[idx]
                if idx + 1 >= len(series):  # pragma: no cover
                    raise CollectorError(
                        f"{symbol} {timeframe} {seg_name}: accepted trade at "
                        f"{open_time.isoformat()} has no next-bar entry candle in the replay"
                    )
                entry_candle = series[idx + 1]

                signal = evaluate_signal(row)
                if (
                    signal.raw_score != trade.raw_score
                    or signal.technical_score != trade.technical_score
                    or signal.signal_strength != trade.signal_strength
                ):
                    raise CollectorError(
                        f"{symbol} {timeframe} {seg_name} {open_time.isoformat()}: "
                        "replayed SignalDecision disagrees with the accepted BacktestTrade"
                    )

                risk = evaluate_risk(signal, row, candle, entry_candle.open)
                if (
                    risk.stop != trade.stop
                    or risk.risk_distance != trade.risk_distance
                    or entry_candle.open != trade.reference_entry
                    or risk.expires_at != trade.expires_at
                ):
                    raise CollectorError(
                        f"{symbol} {timeframe} {seg_name} {open_time.isoformat()}: "
                        "replayed RiskDecision disagrees with the accepted BacktestTrade"
                    )
                if str(trade.side) != str(signal.direction):
                    raise CollectorError(  # pragma: no cover - defensive
                        f"{symbol} {timeframe} {seg_name} {open_time.isoformat()}: side mismatch"
                    )

                tp1 = trade.target_outcomes[0]
                label_available, label_value = _label_for_tp1(tp1.outcome)
                row_id = compute_row_id(
                    symbol=symbol,
                    timeframe=timeframe,
                    side=trade.side,
                    analysis_open_time=open_time,
                    feature_version=signal.feature_version,
                    strategy_version=signal.strategy_version,
                    risk_version=risk.risk_version,
                )

                out.append(
                    MLDatasetRow(
                        row_id=row_id,
                        analysis_open_time=open_time,
                        analysis_close_time=candle.close_time,
                        symbol=symbol,
                        timeframe=timeframe,
                        side=trade.side,
                        segment=seg_name,
                        features=_features_dict(row, signal),
                        label_available=label_available,
                        label_tp1_success=label_value,
                        tp1_outcome=str(tp1.outcome),
                        audit=_audit_dict(trade),
                    )
                )
                matched.add((symbol, timeframe, open_time))
            del series, features

    if len(matched) != len(trades):
        raise CollectorError(
            f"{symbol}: matched {len(matched)} ML rows for {len(trades)} accepted Phase 8 trades"
        )
    return out


def _sort_key(r: MLDatasetRow) -> tuple:
    return (r.analysis_open_time, r.symbol, r.timeframe, r.side)


def collect(data_dir: Path = DATA_DIR) -> tuple[list[MLDatasetRow], list[SymbolRun]]:
    """Replay every official symbol's segmented Phase 7 run and return the ML
    rows plus the underlying ``SymbolRun``s (identical to what Phase 8's
    ``run_evaluation_v0_2`` computes).

    Rows are returned sorted by the frozen canonical
    ``(analysis_open_time, symbol, timeframe, side)`` order (§18) — also
    important for any Decimal-sensitive downstream aggregation, mirroring the
    lesson learned in Research Interlude R1.
    """
    runs = [run_symbol_segmented(symbol, data_dir) for symbol in V2.SYMBOLS]
    rows: list[MLDatasetRow] = []
    for run in runs:
        rows.extend(_enrich_symbol(run.symbol, run.trades, data_dir))
    rows.sort(key=_sort_key)

    ids = [r.row_id for r in rows]
    if len(set(ids)) != len(ids):  # pragma: no cover - would indicate a hash collision or bug
        raise CollectorError("duplicate row_id detected across the candidate universe")

    return rows, runs
