"""Synthetic Phase 12R fixtures — hand-built ``ModelInputRow`` objects
carrying a real ``audit["tp1_net_r_base"]``, no real multi-year candle
pipeline needed for unit-level coverage. No live Binance."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from research.ml_dataset.loader import ModelInputRow
from research.ml_dataset.protocol import MODEL_FEATURE_COLUMNS_V0_1
from research.ml_economic_target.develop import FoldData

_SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
_TIMEFRAMES = ("M15", "H1", "H4")
_SIDES = ("BUY", "SELL")


def make_features(rng: random.Random) -> dict:
    out = {}
    for name in MODEL_FEATURE_COLUMNS_V0_1:
        if name in ("breakout_high20", "breakdown_low20"):
            out[name] = rng.random() < 0.1
        elif name in ("raw_score", "technical_score"):
            out[name] = rng.choice([-8, -6, -5, -4, 4, 5, 6, 8])
        elif name == "signal_strength":
            out[name] = rng.choice([50, 62, 75, 87, 100])
        else:
            out[name] = rng.uniform(-2.0, 2.0)
    return out


def make_model_row(
    *,
    open_time: datetime,
    symbol: str | None = None,
    timeframe: str | None = None,
    side: str | None = None,
    label: int,
    rng: random.Random,
    risk_distance: Decimal = Decimal("2"),
    reference_entry: Decimal = Decimal("100"),
    net_r_bias: float = 0.0,
) -> ModelInputRow:
    from research.ml_dataset.schema import MLDatasetRow

    symbol = symbol or rng.choice(_SYMBOLS)
    timeframe = timeframe or rng.choice(_TIMEFRAMES)
    side = side or rng.choice(_SIDES)
    features = make_features(rng)

    # a deterministic gross_r roughly consistent with the label, with mild
    # noise, plus an optional bias so tests can shift the realized BASE net
    # R distribution to exercise positive/negative economic outcomes.
    raw = rng.uniform(0.5, 3.0) if label == 1 else rng.uniform(-1.0, 0.3)
    gross_r = Decimal(str(round(raw, 6)))
    net_r_base = gross_r - Decimal("0.15") + Decimal(str(net_r_bias))

    row = MLDatasetRow(
        row_id=f"vsignal-ml-row-v1:{open_time.isoformat()}-{symbol}-{timeframe}-{side}",
        analysis_open_time=open_time,
        analysis_close_time=open_time + timedelta(minutes=14),
        symbol=symbol,
        timeframe=timeframe,
        side=side,
        segment="SEGMENT_A" if open_time.year < 2023 else "SEGMENT_B",
        features=features,
        label_available=True,
        label_tp1_success=label,
        tp1_outcome="WIN" if label == 1 else rng.choice(["LOSS", "EXPIRED"]),
        audit={
            "tp1_resolution": "TARGET_INTRABAR" if label == 1 else "TIME_EXPIRED",
            "tp1_gross_r": str(gross_r),
            "tp1_net_r_base": str(net_r_base),
            "tp2_outcome": "WIN" if label == 1 else "LOSS",
            "tp2_gross_r": str(gross_r),
            "tp2_net_r_base": str(net_r_base),
            "tp3_outcome": "WIN" if label == 1 else "LOSS",
            "tp3_gross_r": str(gross_r),
            "tp3_net_r_base": str(net_r_base),
            "reference_entry": str(reference_entry),
            "stop": str(
                reference_entry - risk_distance if side == "BUY"
                else reference_entry + risk_distance
            ),
            "risk_distance": str(risk_distance),
            "expires_at": (open_time + timedelta(hours=3)).astimezone(UTC).isoformat(),
        },
    )
    return ModelInputRow(
        numeric_features=dict(features),
        categorical_context={"symbol": symbol, "timeframe": timeframe, "side": side},
        label=label,
        row=row,
    )


def make_fold_rows(
    n: int, *, start: datetime, positive_rate: float = 0.15, seed: int = 0,
    net_r_bias: float = 0.0,
) -> list[ModelInputRow]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        open_time = start + timedelta(hours=i)
        label = 1 if rng.random() < positive_rate else 0
        out.append(
            make_model_row(open_time=open_time, label=label, rng=rng, net_r_bias=net_r_bias)
        )
    return out


def make_synthetic_folds(seed: int = 0) -> dict[str, FoldData]:
    """Small, fast, hand-built WF1/WF2 fold data spanning the real calendar
    windows, with both classes present so sklearn/xgboost can fit."""
    wf1_train = make_fold_rows(400, start=datetime(2022, 2, 1, tzinfo=UTC), seed=seed)
    wf1_val = make_fold_rows(200, start=datetime(2023, 2, 1, tzinfo=UTC), seed=seed + 1)
    wf2_train = make_fold_rows(600, start=datetime(2022, 3, 1, tzinfo=UTC), seed=seed + 2)
    wf2_val = make_fold_rows(200, start=datetime(2024, 2, 1, tzinfo=UTC), seed=seed + 3)
    return {
        "WF1": FoldData(train_rows=wf1_train, val_rows=wf1_val),
        "WF2": FoldData(train_rows=wf2_train, val_rows=wf2_val),
    }
