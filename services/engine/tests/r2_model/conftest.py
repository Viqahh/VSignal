"""Synthetic Phase R2B fixtures — hand-built ``R2DatasetRow`` objects, no
real multi-year candle pipeline needed for unit-level coverage. No live
Binance."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

from research.r2_dataset.protocol import R2_FEATURE_COLUMNS_V0_1
from research.r2_dataset.schema import R2DatasetRow
from research.r2_model.develop import FoldData

_SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
_TIMEFRAMES = ("M15", "H1", "H4")
_CLASSES = ("BUY", "SELL", "NO_TRADE")
_RESOLUTION_FOR_CLASS = {
    "BUY": "UPPER_GAP", "SELL": "LOWER_GAP", "NO_TRADE": "TIME_EXPIRED",
}


def make_features(rng: random.Random) -> dict:
    out = {}
    for name in R2_FEATURE_COLUMNS_V0_1:
        if name in ("breakout_high20", "breakdown_low20"):
            out[name] = rng.random() < 0.1
        else:
            out[name] = rng.uniform(-2.0, 2.0)
    return out


def make_row(
    *, open_time: datetime, direction_class: str, rng: random.Random,
    symbol: str | None = None, timeframe: str | None = None,
) -> R2DatasetRow:
    symbol = symbol or rng.choice(_SYMBOLS)
    timeframe = timeframe or rng.choice(_TIMEFRAMES)
    features = make_features(rng)
    return R2DatasetRow(
        row_id=f"vsignal-r2-row-v1:{open_time.isoformat()}-{symbol}-{timeframe}",
        analysis_open_time=open_time,
        analysis_close_time=open_time + timedelta(minutes=14),
        symbol=symbol, timeframe=timeframe, segment="SEGMENT_A" if open_time.year < 2023
        else "SEGMENT_B",
        features=features,
        label_available=True, direction_class=direction_class,
        resolution=_RESOLUTION_FOR_CLASS[direction_class],
        label_expires_at=open_time + timedelta(hours=3),
        audit={
            "reference_entry": "100", "atr14": "1.5", "barrier_distance": "1.5",
            "upper_barrier": "101.5", "lower_barrier": "98.5",
            "occurred_at": open_time.isoformat(),
        },
    )


def make_fold_rows(
    n: int, *, start: datetime, buy_rate: float = 0.47, sell_rate: float = 0.48, seed: int = 0,
) -> list[R2DatasetRow]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        open_time = start + timedelta(hours=i)
        u = rng.random()
        cls = "BUY" if u < buy_rate else ("SELL" if u < buy_rate + sell_rate else "NO_TRADE")
        out.append(make_row(open_time=open_time, direction_class=cls, rng=rng))
    return out


def make_synthetic_folds(seed: int = 0) -> dict[str, FoldData]:
    """Small, fast, hand-built WF1/WF2 fold data spanning the real calendar
    windows, with all three classes present so sklearn/xgboost can fit."""
    wf1_train = make_fold_rows(400, start=datetime(2022, 2, 1, tzinfo=UTC), seed=seed)
    wf1_val = make_fold_rows(200, start=datetime(2023, 2, 1, tzinfo=UTC), seed=seed + 1)
    wf2_train = make_fold_rows(600, start=datetime(2022, 3, 1, tzinfo=UTC), seed=seed + 2)
    wf2_val = make_fold_rows(200, start=datetime(2024, 2, 1, tzinfo=UTC), seed=seed + 3)
    return {
        "WF1": FoldData(train_rows=wf1_train, val_rows=wf1_val),
        "WF2": FoldData(train_rows=wf2_train, val_rows=wf2_val),
    }
