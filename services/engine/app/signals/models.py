"""Canonical Phase 4 signal-decision model and its audit primitives."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, field_validator


class Direction(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    NO_TRADE = "NO_TRADE"


# Machine-readable quality-reason codes (stable identifiers).
FEATURES_NOT_READY = "FEATURES_NOT_READY"
SCORE_BELOW_BUY_SELL_THRESHOLD = "SCORE_BELOW_BUY_SELL_THRESHOLD"
RSI_EXTREME_REDUCED_CANDIDATE = "RSI_EXTREME_REDUCED_CANDIDATE"


class Contribution(BaseModel):
    """One scoring rule that actually fired. Never emitted with score 0."""

    model_config = {"frozen": True}

    rule_id: str
    score: int


class SignalDecision(BaseModel):
    model_config = {"frozen": True}

    strategy_version: str
    feature_version: str

    symbol: str
    timeframe: str
    analysis_open_time: datetime

    direction: Direction

    # int for a fully evaluated ready row; None when the FeatureRow was not ready.
    raw_score: int | None
    technical_score: int | None
    signal_strength: int | None
    # Phase 4 has no calibrated probability. Typed so a float can never be set.
    confidence: None = None

    contributions: tuple[Contribution, ...]
    quality_reasons: tuple[str, ...]

    @field_validator("signal_strength")
    @classmethod
    def _strength_in_range(cls, value: int | None) -> int | None:
        if value is not None and not (0 <= value <= 100):
            raise ValueError("signal_strength must be within 0..100")
        return value
