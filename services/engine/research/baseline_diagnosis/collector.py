"""R1 diagnostic collector.

Reuses the accepted, unchanged Phase 3 -> 4 -> 5 -> 7 pipeline and the already
accepted Phase 8 ``baseline-eval-v0.2`` segmented snapshots. It never
recomputes Phase 7's own outcome/resolution logic — every ``TargetOutcome`` is
taken verbatim from the ``BacktestTrade`` the accepted Phase 7 ``run_backtest``
produced. It only *re-derives* the ``FeatureRow`` / ``SignalDecision`` /
``RiskDecision`` context that ``BacktestTrade`` intentionally does not persist,
by replaying the exact same pure functions on the exact same inputs at the
exact same index — and asserts the replay reproduces the accepted trade
identity exactly (raw_score / technical_score / stop / risk_distance /
reference_entry), so a diagnostic record can never silently drift from the
accepted Phase 8 evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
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

from .protocol import reject_holdout_timestamp

_BPS = Decimal(10000)


class CollectorError(RuntimeError):
    """The replay failed to reproduce an accepted Phase 8 trade exactly."""


@dataclass(frozen=True)
class TargetDiagnostic:
    outcome: Outcome
    resolution: str
    gross_r: Decimal | None
    net_r: Decimal | None
    cost_drag_r: Decimal | None


@dataclass(frozen=True)
class TradeDiagnostic:
    symbol: str
    timeframe: str
    side: str
    analysis_open_time: datetime
    segment: str

    raw_score: int
    technical_score: int
    signal_strength: int
    contribution_ids: tuple[str, ...]
    quality_reasons: tuple[str, ...]

    ema20: float
    ema50: float
    ema100: float
    ema20_slope: float
    ema50_slope: float
    close_vs_ema100: float
    rsi14: float
    adx14: float
    volume_zscore20: float
    breakout_high20: bool
    breakdown_low20: bool
    atr14: float
    structure_high20: float
    structure_low20: float

    reference_entry: Decimal
    risk_distance: Decimal
    risk_distance_bps: Decimal
    atr_bps: Decimal
    risk_distance_over_atr: Decimal
    structure_reference: Decimal
    structure_stop: Decimal
    minimum_stop: Decimal
    max_allowed_risk_distance: Decimal

    #: index 0/1/2 -> TP1/TP2/TP3
    targets: tuple[TargetDiagnostic, ...]


def _cost_drag(gross_r: Decimal | None, net_r: Decimal | None) -> Decimal | None:
    if gross_r is None or net_r is None:
        return None
    return gross_r - net_r


def _enrich_symbol(
    symbol: str, trades: tuple[BacktestTrade, ...], data_dir: Path
) -> list[TradeDiagnostic]:
    # index the accepted trades by (timeframe, segment, analysis_open_time)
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
    out: list[TradeDiagnostic] = []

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
                if idx + 1 >= len(series):  # pragma: no cover - trade would not have been accepted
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
                ):
                    raise CollectorError(
                        f"{symbol} {timeframe} {seg_name} {open_time.isoformat()}: "
                        "replayed RiskDecision disagrees with the accepted BacktestTrade"
                    )

                targets: list[TargetDiagnostic] = []
                for to in trade.target_outcomes:
                    targets.append(
                        TargetDiagnostic(
                            outcome=to.outcome,
                            resolution=str(to.resolution),
                            gross_r=to.gross_r,
                            net_r=to.net_r,
                            cost_drag_r=_cost_drag(to.gross_r, to.net_r),
                        )
                    )

                reference_entry = trade.reference_entry
                risk_distance = trade.risk_distance
                atr14_dec = Decimal(str(risk.atr14))
                out.append(
                    TradeDiagnostic(
                        symbol=symbol,
                        timeframe=timeframe,
                        side=trade.side,
                        analysis_open_time=open_time,
                        segment=seg_name,
                        raw_score=signal.raw_score,
                        technical_score=signal.technical_score,
                        signal_strength=signal.signal_strength,
                        contribution_ids=tuple(c.rule_id for c in signal.contributions),
                        quality_reasons=signal.quality_reasons,
                        ema20=row.ema20,
                        ema50=row.ema50,
                        ema100=row.ema100,
                        ema20_slope=row.ema20_slope,
                        ema50_slope=row.ema50_slope,
                        close_vs_ema100=row.close_vs_ema100,
                        rsi14=row.rsi14,
                        adx14=row.adx14,
                        volume_zscore20=row.volume_zscore20,
                        breakout_high20=row.breakout_high20,
                        breakdown_low20=row.breakdown_low20,
                        atr14=row.atr14,
                        structure_high20=row.structure_high20,
                        structure_low20=row.structure_low20,
                        reference_entry=reference_entry,
                        risk_distance=risk_distance,
                        risk_distance_bps=(risk_distance / reference_entry) * _BPS,
                        atr_bps=(atr14_dec / reference_entry) * _BPS,
                        risk_distance_over_atr=risk_distance / atr14_dec,
                        structure_reference=risk.structure_reference,
                        structure_stop=risk.structure_stop,
                        minimum_stop=risk.minimum_stop,
                        max_allowed_risk_distance=risk.max_allowed_risk_distance,
                        targets=tuple(targets),
                    )
                )
                matched.add((symbol, timeframe, open_time))
            del series, features

    if len(matched) != len(trades):
        raise CollectorError(
            f"{symbol}: matched {len(matched)} diagnostic records for {len(trades)} "
            "accepted Phase 8 trades"
        )
    return out


def collect(data_dir: Path = DATA_DIR) -> tuple[list[TradeDiagnostic], list[SymbolRun]]:
    """Replay every official symbol's segmented Phase 7 run and return the
    enriched per-trade diagnostic records plus the underlying ``SymbolRun``s
    (identical to what Phase 8's ``run_evaluation_v0_2`` computes).

    Records are returned sorted by Phase 8's own canonical
    ``(analysis_open_time, symbol, timeframe, side)`` order. This matters
    numerically, not just cosmetically: ``Decimal`` addition rounds to the
    ambient context precision (28 significant digits) on every step, so a
    sequential mean over ~186k trades is summation-order-dependent at that
    boundary. Returning a different order than Phase 8's own
    ``evaluate_from_runs`` would silently reproduce a *different*, merely
    very-close, rounded aggregate instead of an exact match.
    """
    runs = [run_symbol_segmented(symbol, data_dir) for symbol in V2.SYMBOLS]
    records: list[TradeDiagnostic] = []
    for run in runs:
        records.extend(_enrich_symbol(run.symbol, run.trades, data_dir))
    records.sort(key=lambda r: (r.analysis_open_time, r.symbol, r.timeframe, r.side))
    return records, runs
