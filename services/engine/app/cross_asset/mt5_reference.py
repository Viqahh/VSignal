"""Read-only broker reference pages exported by the dedicated MT5 EA.

The terminal writes atomic files in MQL5/Files. This works with Wine and
native Windows without a Python MT5 binding or a chart per market.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from .domain import CANONICAL_INSTRUMENTS, CROSS_ASSET_TIMEFRAMES, AssetClass, interval_seconds
from .errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetProviderNotConfigured,
)
from .providers import CrossAssetCandle, CrossAssetProviderId, ensure_ascending_unique

_MAX_BARS = 121
_MAX_BYTES = 131_072
_MAX_EXPORT_AGE = 30


def selected_cross_asset_source() -> str:
    selected = os.environ.get("VSIGNAL_CROSS_ASSET_SOURCE", "VENDOR")
    if selected not in ("VENDOR", "MT5_REFERENCE"):
        raise CrossAssetProviderNotConfigured("unknown cross-asset source selection")
    return selected


def _reference_files() -> Path:
    terminal = Path(os.environ.get("VSIGNAL_MT5_REFERENCE_TERMINAL", ""))
    files = Path(os.environ.get("VSIGNAL_MT5_REFERENCE_FILES", ""))
    if (
        not terminal.is_absolute() or not terminal.is_file()
        or not files.is_absolute() or not files.is_dir()
        or files.resolve() != (terminal.parent / "MQL5" / "Files").resolve()
        or not (files / "VSignalReferenceOnly.marker").is_file()
    ):
        raise CrossAssetProviderNotConfigured("dedicated MT5 reference terminal is not configured")
    return files


def configured_reference_symbols() -> dict[str, str]:
    """Exact operator-approved canonical-to-broker mapping, never inferred."""
    _reference_files()
    server = os.environ.get("VSIGNAL_MT5_REFERENCE_SERVER", "")
    login = os.environ.get("VSIGNAL_MT5_REFERENCE_LOGIN", "")
    if not re.fullmatch(r"[A-Za-z0-9._#-]{1,64}", server) or not re.fullmatch(
        r"[0-9]{4,16}", login
    ):
        raise CrossAssetProviderNotConfigured("MT5 reference account is not configured")
    try:
        symbols = json.loads(os.environ.get("VSIGNAL_MT5_REFERENCE_SYMBOLS", ""))
    except ValueError as exc:
        raise CrossAssetProviderNotConfigured("invalid MT5 reference symbol mapping") from exc
    if not isinstance(symbols, dict) or not symbols or any(
        key not in CANONICAL_INSTRUMENTS or not isinstance(value, str)
        or not re.fullmatch(r"[A-Za-z0-9._#-]{1,32}", value)
        for key, value in symbols.items()
    ):
        raise CrossAssetProviderNotConfigured("invalid MT5 reference symbol mapping")
    return symbols


class Mt5ReferenceProvider:
    provider_id = CrossAssetProviderId.MT5_REFERENCE

    def __init__(self, *, clock=None) -> None:
        self._clock = clock or (lambda: datetime.now(UTC))

    def fetch_candles(self, *, instrument: str, timeframe: str, limit: int):
        if instrument not in CANONICAL_INSTRUMENTS or timeframe not in CROSS_ASSET_TIMEFRAMES:
            raise CrossAssetProviderNotConfigured("instrument or timeframe is not canonical")
        if timeframe == "D1":
            raise CrossAssetProviderNotConfigured(
                "MT5 daily session dates require broker calendar verification"
            )
        if not 1 <= limit <= 120:
            raise ValueError("MT5 history limit must be between 1 and 120")
        symbols = configured_reference_symbols()
        symbol = symbols.get(instrument)
        if symbol is None:
            raise CrossAssetProviderNotConfigured(
                f"'{instrument}' has no approved MT5 reference symbol"
            )
        if instrument in {"SPX", "NDX", "DJI", "DAX40"} and symbol != instrument:
            raise CrossAssetProviderNotConfigured(
                "cash-index identity is not verified for this broker symbol"
            )
        path = _reference_files() / f"VSignalReference_{instrument}_{timeframe}.json"
        now = self._clock().timestamp()
        try:
            if path.is_symlink():
                raise CrossAssetDataInvalid("MT5 reference export is a symlink")
            stat = path.stat()
            if not 0 <= now - stat.st_mtime <= _MAX_EXPORT_AGE:
                raise CrossAssetDataUnavailable("MT5 reference export is stale")
            with path.open("rb") as source:
                raw = source.read(_MAX_BYTES + 1)
            if len(raw) > _MAX_BYTES:
                raise CrossAssetDataInvalid("MT5 reference export is oversized")
            page = json.loads(raw)
        except FileNotFoundError as exc:
            raise CrossAssetDataUnavailable("MT5 reference export is unavailable") from exc
        except (OSError, UnicodeError, ValueError) as exc:
            raise CrossAssetDataInvalid("MT5 reference export is unreadable") from exc
        if not isinstance(page, dict) or any(
            page.get(key) != value for key, value in (
                ("schema", 1), ("login", os.environ["VSIGNAL_MT5_REFERENCE_LOGIN"]),
                ("server", os.environ["VSIGNAL_MT5_REFERENCE_SERVER"]),
                ("instrument", instrument), ("symbol", symbol), ("timeframe", timeframe),
            )
        ):
            raise CrossAssetDataInvalid("MT5 reference export identity mismatch")
        read_utc = page.get("read_utc_epoch")
        broker_epoch = page.get("broker_epoch")
        if (type(read_utc) is not int or type(broker_epoch) is not int
            or abs(now - read_utc) > _MAX_EXPORT_AGE
            or abs(stat.st_mtime - read_utc) > 15):
            raise CrossAssetDataUnavailable("MT5 reference clock or export is stale")
        observed_offset = broker_epoch - read_utc
        offset = round(observed_offset / 900) * 900
        if not -14 * 3600 <= offset <= 14 * 3600 or abs(observed_offset - offset) > 5:
            raise CrossAssetDataInvalid("MT5 broker UTC offset is unverified")
        basis = page.get("quote_basis")
        if basis not in ("BID", "LAST"):
            raise CrossAssetDataInvalid("MT5 chart price basis is unknown")
        spec = CANONICAL_INSTRUMENTS[instrument]
        if spec.asset_class in {AssetClass.FOREX, AssetClass.METAL} and (
            page.get("currency_base") != instrument[:3]
            or page.get("currency_profit") != instrument[3:]
        ):
            raise CrossAssetDataInvalid("MT5 broker symbol currency identity mismatch")
        rows = page.get("bars")
        if not isinstance(rows, list) or not 1 <= len(rows) <= _MAX_BARS:
            raise CrossAssetDataInvalid("MT5 reference history is missing or oversized")
        try:
            candles = tuple(
                CrossAssetCandle(
                    provider=self.provider_id,
                    instrument=instrument,
                    asset_class=spec.asset_class,
                    timeframe=timeframe,
                    open_time=datetime.fromtimestamp(row["time"] - offset, UTC),
                    open=row["open"], high=row["high"], low=row["low"],
                    close=row["close"], volume=None, is_closed=True,
                    source_symbol=symbol, quote_basis=basis,
                )
                for row in rows
                if type(row["time"]) is int and all(
                    isinstance(row[field], str) for field in ("open", "high", "low", "close")
                )
            )
            if len(candles) != len(rows):
                raise ValueError("invalid MT5 row types")
            ensure_ascending_unique(candles)
            if candles[-1].open_time.timestamp() + interval_seconds(timeframe) > read_utc + 5:
                raise CrossAssetDataInvalid("MT5 reference export contains an unfinished bar")
            if any(
                (current.open_time - previous.open_time).total_seconds()
                != interval_seconds(timeframe)
                for previous, current in zip(candles, candles[1:], strict=False)
            ):
                raise CrossAssetDataInvalid("MT5 history has an unverified session gap")
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise CrossAssetDataInvalid("MT5 returned invalid candle history") from exc
        return self._remember(candles, login=page["login"], server=page["server"], limit=limit)

    @staticmethod
    def _remember(candles, *, login: str, server: str, limit: int):
        """Keep bounded history and reject a broker revision to an observed bar."""
        cache = (
            Path(os.environ["VSIGNAL_MT5_REFERENCE_TERMINAL"]).parent
            / "reference-cache.sqlite3"
        )
        if cache.is_symlink():
            raise CrossAssetDataInvalid("MT5 reference cache is a symlink")
        first = candles[0]
        key = (login, server, first.instrument, first.timeframe)
        try:
            with closing(sqlite3.connect(cache, timeout=5)) as db, db:
                db.execute("""CREATE TABLE IF NOT EXISTS candles (
                    login TEXT NOT NULL, server TEXT NOT NULL, instrument TEXT NOT NULL,
                    timeframe TEXT NOT NULL, open_epoch INTEGER NOT NULL,
                    symbol TEXT NOT NULL, basis TEXT NOT NULL,
                    open TEXT NOT NULL, high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL,
                    PRIMARY KEY (login, server, instrument, timeframe, open_epoch))""")
                for candle in candles:
                    epoch = int(candle.open_time.timestamp())
                    values = (
                        candle.source_symbol, candle.quote_basis, str(candle.open),
                        str(candle.high), str(candle.low), str(candle.close),
                    )
                    prior = db.execute(
                        """SELECT symbol,basis,open,high,low,close FROM candles
                        WHERE login=? AND server=? AND instrument=? AND timeframe=?
                        AND open_epoch=?""",
                        (*key, epoch),
                    ).fetchone()
                    if prior is not None and prior != values:
                        raise CrossAssetDataInvalid("MT5 reference overlap conflict")
                    if prior is None:
                        db.execute(
                            "INSERT INTO candles VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (*key, epoch, *values),
                        )
                latest = db.execute(
                    """SELECT MAX(open_epoch) FROM candles
                    WHERE login=? AND server=? AND instrument=? AND timeframe=?""", key,
                ).fetchone()[0]
                if latest != int(candles[-1].open_time.timestamp()):
                    raise CrossAssetDataInvalid("MT5 reference export regressed")
                db.execute(
                    """DELETE FROM candles WHERE login=? AND server=?
                    AND instrument=? AND timeframe=?
                    AND open_epoch < ?""",
                    (*key, latest - 500 * interval_seconds(first.timeframe)),
                )
                rows = db.execute(
                    """SELECT open_epoch,symbol,basis,open,high,low,close FROM candles
                    WHERE login=? AND server=? AND instrument=? AND timeframe=?
                    ORDER BY open_epoch DESC LIMIT ?""",
                    (*key, limit),
                ).fetchall()
                history = tuple(
                    CrossAssetCandle(
                        provider=CrossAssetProviderId.MT5_REFERENCE,
                        instrument=first.instrument, asset_class=first.asset_class,
                        timeframe=first.timeframe, open_time=datetime.fromtimestamp(row[0], UTC),
                        source_symbol=row[1], quote_basis=row[2],
                        open=row[3], high=row[4], low=row[5], close=row[6],
                        volume=None, is_closed=True,
                    ) for row in reversed(rows)
                )
                if any(
                    item.source_symbol != first.source_symbol
                    or item.quote_basis != first.quote_basis
                    for item in history
                ):
                    raise CrossAssetDataInvalid("MT5 cached history mixes broker sources")
                if any(
                    (current.open_time - previous.open_time).total_seconds()
                    != interval_seconds(first.timeframe)
                    for previous, current in zip(history, history[1:], strict=False)
                ):
                    raise CrossAssetDataInvalid("MT5 cached history has an unverified gap")
                return history
        except sqlite3.Error as exc:
            raise CrossAssetDataUnavailable("MT5 reference cache is unavailable") from exc
