"""Dataset validation and the deterministic dataset version hash.

Every supplied series is validated with the Phase 2 rules (reused, not
reimplemented) and a few backtest-specific key checks. Nothing is sorted,
filled, deduplicated, or repaired — malformed input is a ``BacktestInputError``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.errors import MarketDataError
from app.market_data.models import MARKET, PROVIDER, Candle
from app.market_data.symbols import (
    TIMEFRAME_SECONDS,
    validate_symbol,
    validate_timeframe,
)
from app.market_data.validation import validate_candle, validate_sequence

from .errors import BacktestInputError

DATASET_VERSION_PREFIX = "vsignal-dataset-v1"

DatasetKey = tuple[str, str]
Datasets = Mapping[DatasetKey, Sequence[Candle]]

# Candle fields included in the hash, in this exact order. `fetched_at` is
# deliberately excluded so re-fetching identical market data is stable.
_HASH_FIELDS = (
    "provider",
    "market",
    "symbol",
    "timeframe",
    "open_time",
    "close_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trade_count",
    "is_closed",
)


def _canonical_decimal(value: Decimal) -> str:
    normalized = value.normalize()
    if normalized == 0:
        return "0"
    return format(normalized, "f")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise BacktestInputError(message)


def validate_datasets(datasets: Datasets) -> None:
    """Validate every supplied ``(symbol, timeframe) -> [Candle]`` series."""
    _require(isinstance(datasets, Mapping), "datasets must be a mapping")
    _require(len(datasets) > 0, "datasets is empty")

    for key, series in datasets.items():
        _require(
            isinstance(key, tuple) and len(key) == 2,
            f"dataset key {key!r} must be a (symbol, timeframe) tuple",
        )
        raw_symbol, raw_timeframe = key
        try:
            symbol = validate_symbol(raw_symbol)
            timeframe = validate_timeframe(raw_timeframe)
        except MarketDataError as exc:
            raise BacktestInputError(str(exc)) from exc
        _require(
            raw_symbol == symbol and raw_timeframe == timeframe,
            f"dataset key {key!r} is not canonical ({symbol!r}, {timeframe!r})",
        )

        _require(
            isinstance(series, Sequence) and not isinstance(series, (str, bytes)),
            f"series for {key} must be a sequence of Candle",
        )
        _require(len(series) > 0, f"series for {key} is empty")

        for candle in series:
            _require(
                isinstance(candle, Candle),
                f"series for {key} contains a non-Candle element",
            )
            _require(
                candle.provider == PROVIDER and candle.market == MARKET,
                f"series for {key} has a non-BINANCE/CRYPTO candle",
            )
            _require(
                candle.symbol == symbol and candle.timeframe == timeframe,
                f"candle {candle.open_time.isoformat()} does not match series key {key}",
            )
            _require(candle.is_closed is True, f"series for {key} has an unclosed candle")
            _require_utc(candle.open_time, f"{key} open_time")
            _require_utc(candle.close_time, f"{key} close_time")
            try:
                validate_candle(candle)
            except MarketDataError as exc:
                raise BacktestInputError(str(exc)) from exc

        interval_ms = TIMEFRAME_SECONDS[timeframe] * 1000
        try:
            validate_sequence(series, interval_ms=interval_ms)
        except MarketDataError as exc:
            raise BacktestInputError(str(exc)) from exc


def _require_utc(value: object, label: str) -> None:
    ok = (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() == timedelta(0)
    )
    _require(ok, f"{label} must be a timezone-aware UTC datetime, got {value!r}")


def dataset_version(datasets: Datasets) -> str:
    """Deterministic ``vsignal-dataset-v1:<64 hex>`` over all supplied series.

    Input mapping insertion order does not matter (series are sorted by
    ``symbol, timeframe`` then candles by ``open_time``). Changing only
    ``fetched_at`` does not change the hash; changing any hashed market-data
    field does.
    """
    hasher = hashlib.sha256()
    hasher.update(f"{DATASET_VERSION_PREFIX}\n".encode())

    for key in sorted(datasets.keys()):
        symbol, timeframe = key
        hasher.update(f"SERIES\x1f{symbol}\x1f{timeframe}\n".encode())
        for candle in sorted(datasets[key], key=lambda c: c.open_time):
            hasher.update(_candle_hash_line(candle).encode())

    return f"{DATASET_VERSION_PREFIX}:{hasher.hexdigest()}"


def _candle_hash_line(candle: Candle) -> str:
    parts: list[str] = []
    for field in _HASH_FIELDS:
        value = getattr(candle, field)
        if field in ("open_time", "close_time"):
            parts.append(value.astimezone(UTC).isoformat())
        elif isinstance(value, Decimal):
            parts.append(_canonical_decimal(value))
        elif isinstance(value, bool):
            parts.append("1" if value else "0")
        else:
            parts.append(str(value))
    return "\x1f".join(parts) + "\n"
