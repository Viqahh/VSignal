"""Stable uppercase string enums persisted as TEXT + CHECK constraints."""

from __future__ import annotations

from enum import StrEnum

SIGNAL_SCHEMA_VERSION = "vsignal-signal-v1"
MARKET = "CRYPTO"
PROVIDER = "BINANCE"


class SignalSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class SignalStatus(StrEnum):
    ACTIVE = "ACTIVE"
    TP1_HIT = "TP1_HIT"
    TP2_HIT = "TP2_HIT"
    TP3_HIT = "TP3_HIT"
    SL_HIT = "SL_HIT"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"
    CANCELLED = "CANCELLED"


class SignalEventType(StrEnum):
    SIGNAL_CREATED = "SIGNAL_CREATED"
    TP1_HIT = "TP1_HIT"
    TP2_HIT = "TP2_HIT"
    TP3_HIT = "TP3_HIT"
    SL_HIT = "SL_HIT"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"
    CANCELLED = "CANCELLED"


class GenerationResult(StrEnum):
    SIGNAL = "SIGNAL"
    NO_TRADE = "NO_TRADE"
    ERROR = "ERROR"
