"""Read-only reference candles from one explicitly selected MT5 terminal.

The Python MT5 module is Windows-only. Import it only after the operator opts
in, so the existing Binance and vendor deployments keep working on macOS and
Vercel. This connection never calls an order or account mutation API.
"""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import UTC, datetime
from pathlib import Path

from .domain import CANONICAL_INSTRUMENTS, CROSS_ASSET_TIMEFRAMES, AssetClass, interval_seconds
from .errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetProviderNotConfigured,
)
from .providers import CrossAssetCandle, CrossAssetProviderId, ensure_ascending_unique

_LOCK = threading.Lock()  # MetaTrader5's process connection is global.
_MAX_BARS = 500


def selected_cross_asset_source() -> str:
    selected = os.environ.get("VSIGNAL_CROSS_ASSET_SOURCE", "VENDOR")
    if selected not in ("VENDOR", "MT5_REFERENCE"):
        raise CrossAssetProviderNotConfigured("unknown cross-asset source selection")
    return selected


def configured_reference_symbols() -> dict[str, str]:
    """Return explicit, structurally valid mappings; never infer an alias."""
    terminal = os.environ.get("VSIGNAL_MT5_REFERENCE_TERMINAL", "")
    server = os.environ.get("VSIGNAL_MT5_REFERENCE_SERVER", "")
    login = os.environ.get("VSIGNAL_MT5_REFERENCE_LOGIN", "")
    if (
        not terminal
        or not Path(terminal).is_absolute()
        or not Path(terminal).is_file()
        or not (Path(terminal).parent / "vsignal-reference-only.marker").is_file()
        or not server
        or server != server.strip()
        or not re.fullmatch(r"[0-9]{4,16}", login)
    ):
        raise CrossAssetProviderNotConfigured(
            "MT5 reference terminal, account or symbols not configured"
        )
    raw = os.environ.get("VSIGNAL_MT5_REFERENCE_SYMBOLS", "")
    try:
        symbols = json.loads(raw)
    except ValueError as exc:
        raise CrossAssetProviderNotConfigured("invalid MT5 reference symbol mapping") from exc
    if not isinstance(symbols, dict) or any(
        key not in CANONICAL_INSTRUMENTS or not isinstance(value, str)
        or not re.fullmatch(r"[A-Za-z0-9._#-]{1,32}", value)
        for key, value in symbols.items()
    ):
        raise CrossAssetProviderNotConfigured("invalid MT5 reference symbol mapping")
    return symbols


class Mt5ReferenceProvider:
    """One bounded MT5 request against a terminal dedicated to reference data."""

    provider_id = CrossAssetProviderId.MT5_REFERENCE

    def __init__(self, api=None) -> None:
        self._api = api

    def fetch_candles(self, *, instrument: str, timeframe: str, limit: int):
        if instrument not in CANONICAL_INSTRUMENTS or timeframe not in CROSS_ASSET_TIMEFRAMES:
            raise CrossAssetProviderNotConfigured("instrument or timeframe is not canonical")
        if timeframe == "D1":
            raise CrossAssetProviderNotConfigured(
                "MT5 daily session dates require broker calendar verification"
            )
        if not 1 <= limit <= _MAX_BARS:
            raise ValueError("MT5 history limit must be between 1 and 500")
        terminal = os.environ.get("VSIGNAL_MT5_REFERENCE_TERMINAL", "")
        server = os.environ.get("VSIGNAL_MT5_REFERENCE_SERVER", "")
        login = os.environ.get("VSIGNAL_MT5_REFERENCE_LOGIN", "")
        symbols = configured_reference_symbols()
        symbol = symbols.get(instrument)
        if symbol is None:
            raise CrossAssetProviderNotConfigured(
                f"'{instrument}' has no approved MT5 reference symbol"
            )
        # Cash indices and CFDs are distinct products. A broker alias cannot
        # silently turn an official index level into a CFD price.
        if instrument in {"SPX", "NDX", "DJI", "DAX40"} and symbol != instrument:
            raise CrossAssetProviderNotConfigured(
                "cash-index identity is not verified for this broker symbol"
            )
        spec = CANONICAL_INSTRUMENTS[instrument]
        try:
            api = self._api or __import__("MetaTrader5")
        except ImportError as exc:
            raise CrossAssetProviderNotConfigured(
                "MetaTrader5 Windows package is not installed"
            ) from exc
        period = getattr(api, f"TIMEFRAME_{timeframe}", None)
        if period is None:
            raise CrossAssetProviderNotConfigured(f"MT5 does not support '{timeframe}'")
        with _LOCK:
            if not api.initialize(terminal, timeout=5000, portable=True):
                raise CrossAssetDataUnavailable("MT5 reference terminal did not connect")
            try:
                account = api.account_info()
                info = api.terminal_info()
                if (account is None or info is None or str(account.login) != login
                        or account.server != server or not info.connected):
                    raise CrossAssetDataUnavailable(
                        "MT5 reference terminal account is not the configured account"
                    )
                if os.path.normcase(os.path.realpath(info.path)) != os.path.normcase(
                    os.path.realpath(str(Path(terminal).parent))
                ):
                    raise CrossAssetDataUnavailable("MT5 connected to another terminal")
                discovered = api.symbols_get()
                if discovered is None or symbol not in {item.name for item in discovered}:
                    raise CrossAssetProviderNotConfigured(
                        f"approved MT5 symbol for '{instrument}' is unavailable"
                    )
                specification = api.symbol_info(symbol)
                if specification is None or (
                    not specification.visible and not api.symbol_select(symbol, True)
                ):
                    raise CrossAssetDataUnavailable("MT5 symbol could not be selected")
                if specification.custom:
                    raise CrossAssetDataInvalid("custom MT5 symbols are not accepted")
                if spec.asset_class in {AssetClass.FOREX, AssetClass.METAL} and (
                    getattr(specification, "currency_base", None) != instrument[:3]
                    or getattr(specification, "currency_profit", None) != instrument[3:]
                ):
                    raise CrossAssetDataInvalid("MT5 broker symbol currency identity mismatch")
                chart_modes = {
                    api.SYMBOL_CHART_MODE_BID: "BID",
                    api.SYMBOL_CHART_MODE_LAST: "LAST",
                }
                quote_basis = chart_modes.get(specification.chart_mode)
                if quote_basis is None:
                    raise CrossAssetDataInvalid("MT5 chart price basis is unknown")
                # Position zero is the forming bar. Never give it to strategy code.
                rows = api.copy_rates_from_pos(symbol, period, 1, limit)
                if rows is None:
                    raise CrossAssetDataUnavailable("MT5 candle history is unavailable")
            finally:
                api.shutdown()
        try:
            candles = tuple(
                CrossAssetCandle(
                    provider=self.provider_id,
                    instrument=instrument,
                    asset_class=spec.asset_class,
                    timeframe=timeframe,
                    open_time=datetime.fromtimestamp(int(row["time"]), UTC),
                    open=str(row["open"]), high=str(row["high"]),
                    low=str(row["low"]), close=str(row["close"]),
                    volume=None,
                    is_closed=True,
                    source_symbol=symbol,
                    quote_basis=quote_basis,
                )
                for row in rows
            )
            ensure_ascending_unique(candles)
            if any(
                (current.open_time - previous.open_time).total_seconds()
                != interval_seconds(timeframe)
                for previous, current in zip(candles, candles[1:], strict=False)
            ):
                raise CrossAssetDataInvalid("MT5 history has an unverified session gap")
        except (KeyError, TypeError, ValueError) as exc:
            raise CrossAssetDataInvalid("MT5 returned invalid candle history") from exc
        if not candles:
            raise CrossAssetDataUnavailable("MT5 returned no closed candles")
        return candles
