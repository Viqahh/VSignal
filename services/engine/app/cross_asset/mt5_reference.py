"""Read-only broker reference pages exported by the dedicated MT5 EA.

The terminal writes atomic files in MQL5/Files. This works with Wine and
native Windows without a Python MT5 binding or a chart per market.
"""

from __future__ import annotations

import hashlib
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
_MAX_EXPORT_AGE = 60
_WEEK = 7 * 86400
_EVIDENCE_ID = r"[A-Za-z0-9._-]{8,80}"
_MAX_CLOSURES = 64
_KINDS = {
    "EURUSD": "SPOT_FX", "GBPUSD": "SPOT_FX", "USDJPY": "SPOT_FX",
    "AUDUSD": "SPOT_FX", "XAUUSD": "SPOT_METAL", "XAGUSD": "SPOT_METAL",
    "WTIUSD": "ENERGY_CFD", "BRENTUSD": "ENERGY_CFD",
    "SPX": "CASH_INDEX", "NDX": "CASH_INDEX", "DJI": "CASH_INDEX",
    "DAX40": "CASH_INDEX", "US100": "CASH_INDEX_CFD",
}
_PRODUCT_FIELDS = (
    "description", "currency_base", "currency_profit", "contract_size",
    "tick_size", "digits", "trade_calc_mode", "quote_basis",
)


def _proof(name: str):
    try:
        return json.loads(os.environ[name])
    except (KeyError, ValueError) as exc:
        raise CrossAssetProviderNotConfigured(f"{name} needs verified broker evidence") from exc


def _clock_proof(read_utc: int, broker_epoch: int):
    proof = _proof("VSIGNAL_MT5_REFERENCE_CLOCK_PROOF")
    if not isinstance(proof, list) or not proof:
        raise CrossAssetProviderNotConfigured("invalid broker UTC/DST proof")
    prior = None
    for item in proof:
        if (not isinstance(item, dict) or type(item.get("utc_start")) is not int
            or type(item.get("offset_seconds")) is not int
            or not isinstance(item.get("evidence_id"), str)
            or not re.fullmatch(_EVIDENCE_ID, item["evidence_id"])
            or not -14 * 3600 <= item["offset_seconds"] <= 14 * 3600
            or item["offset_seconds"] % 900
            or (prior is not None and item["utc_start"] <= prior)):
            raise CrossAssetProviderNotConfigured("invalid broker UTC/DST proof")
        prior = item["utc_start"]
    def offset_at(epoch: int) -> int:
        matches = [item["offset_seconds"] for item in proof if item["utc_start"] <= epoch]
        if not matches:
            raise CrossAssetDataInvalid("broker UTC/DST history is unverified")
        return matches[-1]
    if abs(broker_epoch - read_utc - offset_at(read_utc)) > 5:
        raise CrossAssetDataInvalid("broker UTC/DST observation conflicts with proof")
    def utc_of(server_epoch: int) -> int:
        matches = []
        for index, item in enumerate(proof):
            candidate = server_epoch - item["offset_seconds"]
            if item["utc_start"] <= candidate and (
                index + 1 == len(proof) or candidate < proof[index + 1]["utc_start"]
            ):
                matches.append(candidate)
        if len(matches) != 1:
            raise CrossAssetDataInvalid("broker UTC/DST candle time is ambiguous")
        return matches[0]
    return offset_at, utc_of


def _session_proof(symbol: str, exported: str, quote_exported: str, read_utc: int):
    proof = _proof("VSIGNAL_MT5_REFERENCE_SESSION_PROOF")
    item = proof.get(symbol) if isinstance(proof, dict) else None
    if (not isinstance(item, dict) or not isinstance(exported, str)
        or not isinstance(quote_exported, str)
        or len(exported) > 4096 or len(quote_exported) > 4096
        or item.get("sessions") != exported
        or item.get("quote_sessions") != quote_exported
        or type(item.get("valid_from")) is not int
        or type(item.get("valid_until")) is not int
        or not item["valid_from"] < read_utc < item["valid_until"]
        or not isinstance(item.get("evidence_id"), str)
        or not re.fullmatch(_EVIDENCE_ID, item["evidence_id"])):
        raise CrossAssetProviderNotConfigured("broker session evidence is missing or changed")
    closures = item.get("closures", [])
    if not isinstance(closures, list) or len(closures) > _MAX_CLOSURES:
        raise CrossAssetProviderNotConfigured("invalid broker exceptional closure evidence")
    prior_end = item["valid_from"]
    for closure in closures:
        # Exact UTC bounds (no broker-local ambiguity), one notice per entry,
        # ordered, non-overlapping, at most one week, inside the proof's validity.
        if (not isinstance(closure, dict)
            or set(closure) != {"utc_start", "utc_end", "evidence_id"}
            or type(closure["utc_start"]) is not int or type(closure["utc_end"]) is not int
            or not prior_end <= closure["utc_start"] < closure["utc_end"] <= item["valid_until"]
            or closure["utc_end"] - closure["utc_start"] > _WEEK
            or not isinstance(closure["evidence_id"], str)
            or not re.fullmatch(_EVIDENCE_ID, closure["evidence_id"])):
            raise CrossAssetProviderNotConfigured("invalid broker exceptional closure evidence")
        prior_end = closure["utc_end"]
    sessions = []
    for part in (exported + quote_exported).split(";"):
        if not part:
            continue
        match = re.fullmatch(r"([0-6]):([0-9]+)-([0-9]+)", part)
        if match is None:
            raise CrossAssetDataInvalid("invalid broker trading session")
        day, start, end = map(int, match.groups())
        if start >= 86400 or end > 86400 or start == end:
            raise CrossAssetDataInvalid("invalid broker trading session")
        sessions.append((day * 86400 + start, day * 86400 + end + (86400 if end < start else 0)))
    if not quote_exported or not sessions:
        raise CrossAssetDataInvalid("broker trading sessions are unavailable")
    return item, sessions


def _check_continuity(candles, session_proof, offset_at):
    evidence, sessions = session_proof
    interval = interval_seconds(candles[0].timeframe)
    for previous, current in zip(candles, candles[1:], strict=False):
        start = int(previous.open_time.timestamp()) + interval
        end = int(current.open_time.timestamp())
        if end < start or (end - start) % interval or end - start > _WEEK:
            raise CrossAssetDataInvalid("MT5 history has an unverified gap")
        for missing in range(start, end, interval):
            if not (
                evidence["valid_from"] <= missing
                and missing + interval <= evidence["valid_until"]
            ):
                raise CrossAssetDataInvalid("broker closure lies outside session evidence")
            if any(
                closure["utc_start"] <= missing and missing + interval <= closure["utc_end"]
                for closure in evidence.get("closures", ())
            ):
                continue
            if offset_at(missing) != offset_at(missing + interval - 1):
                raise CrossAssetDataInvalid("broker closure crosses an unverified DST change")
            broker = missing + offset_at(missing)
            week = ((datetime.fromtimestamp(broker, UTC).weekday() + 1) % 7) * 86400
            week += broker % 86400
            if any(
                left + shift < week + interval and week < right + shift
                for left, right in sessions for shift in (-_WEEK, 0, _WEEK)
            ):
                raise CrossAssetDataInvalid("MT5 history has an unexpected trading-session gap")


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
    products = _proof("VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF")
    if not isinstance(products, dict) or set(products) != set(symbols):
        raise CrossAssetProviderNotConfigured("broker product proof must cover each symbol")
    for instrument, symbol in symbols.items():
        item = products[instrument]
        expected_kind = _KINDS[instrument]
        if (instrument == "XAUUSD" and isinstance(item, dict)
            and item.get("product_kind") == "GOLD_CFD"):
            expected_kind = "GOLD_CFD"
        if (not isinstance(item, dict) or item.get("symbol") != symbol
            or item.get("product_kind") != expected_kind
            or not isinstance(item.get("evidence_id"), str)
            or not re.fullmatch(_EVIDENCE_ID, item["evidence_id"])
            or any(key not in item for key in _PRODUCT_FIELDS)):
            raise CrossAssetProviderNotConfigured("broker product identity is unverified")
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
        product = _proof("VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF")[instrument]
        if any(page.get(key) != product[key] for key in _PRODUCT_FIELDS):
            raise CrossAssetDataInvalid("MT5 broker product specifications changed")
        read_utc = page.get("read_utc_epoch")
        broker_epoch = page.get("broker_epoch")
        if (type(read_utc) is not int or type(broker_epoch) is not int
            or abs(now - read_utc) > _MAX_EXPORT_AGE
            or abs(stat.st_mtime - read_utc) > 15):
            raise CrossAssetDataUnavailable("MT5 reference clock or export is stale")
        offset_at, utc_of = _clock_proof(read_utc, broker_epoch)
        session_proof = _session_proof(
            symbol, page.get("sessions"), page.get("quote_sessions"), read_utc,
        )
        basis = page.get("quote_basis")
        if basis not in ("BID", "LAST"):
            raise CrossAssetDataInvalid("MT5 chart price basis is unknown")
        spec = CANONICAL_INSTRUMENTS[instrument]
        gold_cfd = instrument == "XAUUSD" and product["product_kind"] == "GOLD_CFD"
        if gold_cfd and (page.get("trade_calc_mode") != 4
                         or page.get("currency_base") != "USD"
                         or page.get("currency_profit") != "USD"
                         or "gold" not in page.get("description", "").lower()):
            raise CrossAssetDataInvalid("MT5 gold CFD identity mismatch")
        if (spec.asset_class in {AssetClass.FOREX, AssetClass.METAL} and not gold_cfd
            and (page.get("currency_base") != instrument[:3]
                 or page.get("currency_profit") != instrument[3:])):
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
                    open_time=datetime.fromtimestamp(utc_of(row["time"]), UTC),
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
            _check_continuity(candles, session_proof, offset_at)
            interval = interval_seconds(timeframe)
            expected = utc_of((broker_epoch // interval - 1) * interval)
            if expected >= int(candles[-1].open_time.timestamp()) + interval:
                boundary = candles[-1].model_copy(update={
                    "open_time": datetime.fromtimestamp(expected + interval, UTC),
                })
                _check_continuity((candles[-1], boundary), session_proof, offset_at)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise CrossAssetDataInvalid("MT5 returned invalid candle history") from exc
        return self._remember(
            candles, login=page["login"], server=page["server"], limit=limit,
            session_proof=session_proof, offset_at=offset_at,
        )

    @staticmethod
    def _remember(candles, *, login: str, server: str, limit: int, session_proof, offset_at):
        """Keep bounded history and reject a broker revision to an observed bar."""
        configured = os.environ.get("VSIGNAL_MT5_REFERENCE_CACHE")
        cache = (Path(configured) if configured else
                 Path(os.environ["VSIGNAL_MT5_REFERENCE_TERMINAL"]).parent
                 / "reference-cache.sqlite3")
        if not cache.is_absolute():
            raise CrossAssetProviderNotConfigured("MT5 reference cache must be absolute")
        if cache.is_symlink():
            raise CrossAssetDataInvalid("MT5 reference cache is a symlink")
        first = candles[0]
        key = (login, server, first.instrument, first.timeframe)
        def digest(*names):
            return hashlib.sha256(json.dumps(
                {name: _proof(name) for name in names},
                sort_keys=True, separators=(",", ":"),
            ).encode()).hexdigest()
        clock, session, product = (
            "VSIGNAL_MT5_REFERENCE_CLOCK_PROOF", "VSIGNAL_MT5_REFERENCE_SESSION_PROOF",
            "VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF",
        )
        # Clock and product proofs fix each cached bar's UTC time and identity;
        # the calendar only explains gaps, so a calendar-only update keeps the
        # cache and the whole retained history is re-checked under it below.
        identity = digest(clock, product)
        proof = f"{identity}.{digest(session)}"
        legacy = digest(clock, session, product)
        try:
            with closing(sqlite3.connect(cache, timeout=5)) as db, db:
                db.execute("""CREATE TABLE IF NOT EXISTS candles (
                    login TEXT NOT NULL, server TEXT NOT NULL, instrument TEXT NOT NULL,
                    timeframe TEXT NOT NULL, open_epoch INTEGER NOT NULL,
                    symbol TEXT NOT NULL, basis TEXT NOT NULL,
                    open TEXT NOT NULL, high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL,
                    PRIMARY KEY (login, server, instrument, timeframe, open_epoch))""")
                db.execute("""CREATE TABLE IF NOT EXISTS proofs (
                    login TEXT NOT NULL, server TEXT NOT NULL, instrument TEXT NOT NULL,
                    timeframe TEXT NOT NULL, digest TEXT NOT NULL,
                    PRIMARY KEY (login, server, instrument, timeframe))""")
                prior_proof = db.execute(
                    """SELECT digest FROM proofs WHERE login=? AND server=?
                    AND instrument=? AND timeframe=?""",
                    key,
                ).fetchone()
                if prior_proof is None:
                    if db.execute(
                        """SELECT 1 FROM candles WHERE login=? AND server=?
                        AND instrument=? AND timeframe=? LIMIT 1""", key,
                    ).fetchone():
                        raise CrossAssetDataInvalid("MT5 legacy cache lacks broker proof")
                    db.execute("INSERT INTO proofs VALUES (?,?,?,?,?)", (*key, proof))
                elif prior_proof[0] != proof:
                    if prior_proof[0] != legacy and not prior_proof[0].startswith(identity + "."):
                        raise CrossAssetDataInvalid("MT5 broker proof changed; recover cache")
                    db.execute(
                        """UPDATE proofs SET digest=? WHERE login=? AND server=?
                        AND instrument=? AND timeframe=?""", (proof, *key),
                    )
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
                    AND open_epoch < (SELECT open_epoch FROM candles
                    WHERE login=? AND server=? AND instrument=? AND timeframe=?
                    ORDER BY open_epoch DESC LIMIT 1 OFFSET 499)""",
                    (*key, *key),
                )
                rows = db.execute(
                    """SELECT open_epoch,symbol,basis,open,high,low,close FROM candles
                    WHERE login=? AND server=? AND instrument=? AND timeframe=?
                    ORDER BY open_epoch DESC LIMIT 500""",
                    key,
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
                _check_continuity(history, session_proof, offset_at)
                return history[-limit:]
        except sqlite3.Error as exc:
            raise CrossAssetDataUnavailable("MT5 reference cache is unavailable") from exc
