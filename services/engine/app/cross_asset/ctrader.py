"""Read-only cTrader Open API adapter (FP Markets demo, JSON protocol).

Three things make this different from the REST adapters in this package
and are the reason it exists at all.

**It is a session, not a request.** The Open API refuses every message
until ``ProtoOAApplicationAuthReq`` succeeds, so one usable market-data
call is really four: application auth, account discovery, account auth,
then the trendbar request. The session is established per adapter
instance and reused for every fetch on it, which is why ``fetch_candles``
and ``fetch_daily`` are cheap after the first call.

**It is demo-only, structurally.** ``ProtoOACtidTraderAccount.isLive``
is the authoritative discriminator, and any account reporting ``isLive``
is discarded before selection rather than filtered later. Ambiguity is
refused too: more than one authorized demo account raises instead of
picking one, because guessing which account an operator meant is not a
recoverable error. The host itself can only be the demo proxy -- see
``CrossAssetSettings.ctrader_host``.

**It never trades.** Only five payload types are ever sent, all
read-only, and they are the complete vocabulary of this module. No
order, position, or amend payload type appears anywhere in it.

The JSON protocol (port 5036) is used deliberately in preference to the
protobuf protocol (5035): it needs no generated stubs and no protobuf
runtime, so the whole transport is a dict and ``json.dumps``.

Prices arrive as a low price plus three unsigned deltas in 1/100000
units, which is why a bar is reconstructed rather than read. ``volume``
on a trendbar is a **tick count**, not consolidated exchange volume, so
it is dropped: every instrument this adapter serves is
``NO_EXCHANGE_VOLUME``, and ``CrossAssetCandle`` would reject a non-null
volume for them anyway.
"""

from __future__ import annotations

import json
import ssl
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import certifi
from websockets.sync.client import connect

from .capability import CTRADER_CANDIDATES, DataKind, verified_capabilities_for
from .domain import (
    CANONICAL_INSTRUMENTS,
    interval_seconds,
    validate_cross_asset_timeframe,
    validate_instrument,
)
from .errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetEntitlementUnavailable,
    CrossAssetProviderNotConfigured,
    CrossAssetRateLimited,
    ProviderTimeframeUnsupported,
)
from .providers import CrossAssetCandle, CrossAssetProviderId, ensure_ascending_unique
from .quotes import DailyOhlcBar
from .settings import CrossAssetSettings, cross_asset_settings

#: Read-only payload types. This module sends nothing else, ever.
_APP_AUTH_REQ = 2100
_ACCOUNT_AUTH_REQ = 2102
_SYMBOLS_LIST_REQ = 2114
_TRENDBARS_REQ = 2137
_ACCOUNT_LIST_REQ = 2149
_ERROR_RES = 2142

#: ``ProtoOATrendbarPeriod``. Only VSignal's seven canonical timeframes are
#: mapped; the vendor's M2/M3/M4/M10/H12/W1/MN1 are deliberately absent
#: because VSignal has no canonical identity for them.
TIMEFRAME_TO_CTRADER: dict[str, int] = {
    "M1": 1,
    "M5": 5,
    "M15": 7,
    "M30": 8,
    "H1": 9,
    "H4": 10,
    "D1": 12,
}

#: Trendbar prices are integers in 1/100000 of a price unit, independent of
#: the symbol's display ``digits``.
_PRICE_SCALE = Decimal(100000)

#: Vendor error codes that mean "this request will not be served", as
#: distinct from a transport failure worth surfacing as unavailable.
_ENTITLEMENT_CODES = frozenset(
    {
        "CH_CLIENT_AUTH_FAILURE",
        "CH_CTID_TRADER_ACCOUNT_NOT_FOUND",
        "ACCOUNT_NOT_AUTHORIZED",
        "NOT_SUBSCRIBED",
        "PERMISSION_DENIED",
    }
)
_RATE_LIMIT_CODES = frozenset({"BLOCKED_PAYLOAD_TYPE", "REQUEST_FREQUENCY_EXCEEDED"})


def _utc_now() -> datetime:
    return datetime.now(UTC)


class CtraderError(RuntimeError):
    """A vendor ``ProtoOAErrorRes``, carrying only its code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class CtraderCrossAssetProvider:
    """One authenticated demo session over the closed candidate registry."""

    provider_id = CrossAssetProviderId.CTRADER

    #: Requested bars per trendbar call. Comfortably above
    #: ``runtime.MINIMUM_OBSERVATIONS`` so a partial vendor page still
    #: leaves a usable series, and far below any vendor chunk limit.
    REQUEST_COUNT = 300

    def __init__(
        self,
        settings: CrossAssetSettings | None = None,
        *,
        connection: object | None = None,
        timeout: float = 30.0,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._settings = settings or cross_asset_settings
        self._timeout = timeout
        # Injected so bar-closure is decided against a stated instant rather
        # than the wall clock, exactly as the sibling Massive adapter does.
        # The default is the real clock, so production behaviour is unchanged.
        self._clock = clock
        self._owns_connection = connection is None
        self._connection = connection
        self._message_id = 0
        self._account_id: int | None = None
        self._symbols: dict[str, int] | None = None

    # -- lifecycle ----------------------------------------------------------

    def close(self) -> None:
        if self._owns_connection and self._connection is not None:
            try:
                self._connection.close()  # type: ignore[attr-defined]
            finally:
                self._connection = None

    def __enter__(self) -> CtraderCrossAssetProvider:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # -- fetch --------------------------------------------------------------

    def fetch_candles(
        self, *, instrument: str, timeframe: str, limit: int = 120
    ) -> Sequence[CrossAssetCandle]:
        canonical = validate_instrument(instrument)
        canonical_timeframe = validate_cross_asset_timeframe(timeframe)
        if canonical_timeframe == "D1":
            raise ProviderTimeframeUnsupported(
                "D1 is session-keyed; use fetch_daily rather than inventing an open_time"
            )
        self._require_evidence(
            canonical, canonical_timeframe, DataKind.INTRADAY_CANDLES
        )
        rows = self._trendbars(canonical, canonical_timeframe)
        spec = CANONICAL_INSTRUMENTS[canonical]
        # The DTO owns the OHLC invariants, and its refusal is a vendor-data
        # fault, not a programming error: it is re-typed into this boundary's
        # vocabulary so callers see one error family rather than a pydantic
        # `ValidationError` escaping as an unhandled 500.
        try:
            candles = tuple(
                CrossAssetCandle(
                    provider=self.provider_id,
                    instrument=canonical,
                    asset_class=spec.asset_class,
                    timeframe=canonical_timeframe,
                    open_time=row["open_time"],
                    open=row["open"],
                    high=row["high"],
                    low=row["low"],
                    close=row["close"],
                    # Tick count, not consolidated exchange volume. Dropped.
                    volume=None,
                    is_closed=True,
                )
                for row in rows
            )
        except (TypeError, ValueError) as exc:
            raise CrossAssetDataInvalid(
                f"cTrader bar failed validation: {type(exc).__name__}"
            ) from exc
        ensure_ascending_unique(candles)
        return candles[-max(1, int(limit)) :]

    def fetch_daily(
        self, *, instrument: str, limit: int = 120
    ) -> Sequence[DailyOhlcBar]:
        canonical = validate_instrument(instrument)
        self._require_evidence(canonical, "D1", DataKind.D1_CANDLES)
        rows = self._trendbars(canonical, "D1")
        try:
            bars = tuple(
                DailyOhlcBar(
                    provider=self.provider_id.value,
                    instrument=canonical,
                    session_date=_session_date(row["open_time"]),
                    open=row["open"],
                    high=row["high"],
                    low=row["low"],
                    close=row["close"],
                    volume=None,
                )
                for row in rows
            )
        except (TypeError, ValueError) as exc:
            raise CrossAssetDataInvalid(
                f"cTrader daily bar failed validation: {type(exc).__name__}"
            ) from exc
        sessions = [bar.session_date for bar in bars]
        if sessions != sorted(sessions) or len(sessions) != len(set(sessions)):
            raise CrossAssetDataInvalid(
                "cTrader returned non-ascending or duplicate daily sessions"
            )
        return bars[-max(1, int(limit)) :]

    # -- capability gate ----------------------------------------------------

    @staticmethod
    def _require_evidence(
        instrument: str, timeframe: str, data_kind: DataKind
    ) -> None:
        """No accepted evidence, no request. Same gate as the Massive adapter."""
        if not any(
            evidence.provider == "CTRADER"
            and evidence.data_kind is data_kind
            and evidence.timeframe == timeframe
            for evidence in verified_capabilities_for(instrument)
        ):
            raise ProviderTimeframeUnsupported(
                f"cTrader {timeframe} is not a verified capability for '{instrument}'"
            )

    # -- session ------------------------------------------------------------

    def _secret(self, name: str) -> str:
        secret = getattr(self._settings, name)
        if secret is None or not secret.get_secret_value().strip():
            raise CrossAssetProviderNotConfigured(
                "cTrader credentials are not fully configured"
            )
        return secret.get_secret_value().strip()

    def _open(self) -> object:
        if self._connection is not None:
            return self._connection
        if not self._settings.has_ctrader_credentials():
            raise CrossAssetProviderNotConfigured(
                "cTrader credentials are not fully configured"
            )
        # certifi's bundle, not the interpreter's: a framework Python
        # build may carry no system CA store, and the REST adapters only
        # avoid this because httpx uses certifi for them already.
        context = ssl.create_default_context(cafile=certifi.where())
        try:
            self._connection = connect(
                self._settings.ctrader_host,
                ssl=context,
                max_size=None,
                open_timeout=self._timeout,
            )
        except OSError as exc:
            raise CrossAssetDataUnavailable(
                f"cTrader connection failed: {type(exc).__name__}"
            ) from exc
        return self._connection

    def _call(self, payload_type: int, payload: dict) -> dict:
        connection = self._open()
        self._message_id += 1
        envelope = {
            "clientMsgId": f"vsignal-{self._message_id}",
            "payloadType": payload_type,
            "payload": payload,
        }
        try:
            connection.send(json.dumps(envelope))  # type: ignore[attr-defined]
            while True:
                raw = connection.recv(timeout=self._timeout)  # type: ignore[attr-defined]
                message = json.loads(raw)
                kind = message.get("payloadType")
                if kind == _ERROR_RES:
                    raise CtraderError(
                        str(message.get("payload", {}).get("errorCode", "UNKNOWN"))
                    )
                # Heartbeats and unsolicited pushes share the socket, so an
                # unrelated frame is skipped rather than parsed as the answer.
                if kind in (payload_type, payload_type + 1):
                    # A successful application-auth response carries no
                    # fields at all, so an absent payload is a valid answer
                    # rather than a malformed one.
                    body = message.get("payload", {})
                    if body is None:
                        body = {}
                    if not isinstance(body, dict):
                        raise CrossAssetDataInvalid("cTrader payload is not an object")
                    return body
        except CtraderError as exc:
            if exc.code in _RATE_LIMIT_CODES:
                raise CrossAssetRateLimited("cTrader request limit reached") from exc
            if exc.code in _ENTITLEMENT_CODES:
                raise CrossAssetEntitlementUnavailable(
                    "cTrader refused the request on the authorized account"
                ) from exc
            raise CrossAssetDataUnavailable("cTrader returned an error") from exc
        except json.JSONDecodeError as exc:
            raise CrossAssetDataInvalid("cTrader returned a non-JSON frame") from exc
        except (OSError, TimeoutError) as exc:
            raise CrossAssetDataUnavailable(
                f"cTrader request failed: {type(exc).__name__}"
            ) from exc

    def _account(self) -> int:
        if self._account_id is not None:
            return self._account_id
        self._call(
            _APP_AUTH_REQ,
            {
                "clientId": self._secret("ctrader_client_id"),
                "clientSecret": self._secret("ctrader_client_secret"),
            },
        )
        token = self._secret("ctrader_access_token")
        accounts = self._call(_ACCOUNT_LIST_REQ, {"accessToken": token}).get(
            "ctidTraderAccount"
        )
        if not isinstance(accounts, list):
            raise CrossAssetDataInvalid("cTrader returned no account list")
        # `isLive` missing is treated as live: an unknown environment must
        # never be assumed to be the safe one.
        demo = [
            account
            for account in accounts
            if isinstance(account, dict) and account.get("isLive") is False
        ]
        if not demo:
            raise CrossAssetEntitlementUnavailable(
                "no demo cTrader account is authorized for this token"
            )
        if len(demo) > 1:
            raise CrossAssetProviderNotConfigured(
                f"{len(demo)} demo cTrader accounts are authorized; "
                "account selection is ambiguous and is not guessed"
            )
        account_id = int(demo[0]["ctidTraderAccountId"])
        self._call(
            _ACCOUNT_AUTH_REQ,
            {"ctidTraderAccountId": account_id, "accessToken": token},
        )
        self._account_id = account_id
        return account_id

    def _symbol_id(self, instrument: str) -> int:
        candidate = CTRADER_CANDIDATES.get(instrument)
        if candidate is None:
            raise CrossAssetProviderNotConfigured(
                f"no cTrader candidate is registered for '{instrument}'"
            )
        if self._symbols is None:
            account_id = self._account()
            entries = self._call(
                _SYMBOLS_LIST_REQ,
                {"ctidTraderAccountId": account_id, "includeArchivedSymbols": False},
            ).get("symbol")
            if not isinstance(entries, list):
                raise CrossAssetDataInvalid("cTrader returned no symbol list")
            # Only the closed candidate spellings are retained. The rest of
            # the broker catalog is not VSignal's business and is dropped.
            wanted = set(CTRADER_CANDIDATES.values())
            resolved: dict[str, int] = {}
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                name = str(entry.get("symbolName", "")).strip()
                if name not in wanted:
                    continue
                if name in resolved:
                    raise CrossAssetDataInvalid(
                        f"cTrader returned more than one symbol named '{name}'"
                    )
                resolved[name] = int(entry["symbolId"])
            self._symbols = resolved
        symbol_id = self._symbols.get(candidate)
        if symbol_id is None:
            raise CrossAssetEntitlementUnavailable(
                f"cTrader does not offer '{candidate}' on the authorized account"
            )
        return symbol_id

    # -- trendbars ----------------------------------------------------------

    def _trendbars(self, instrument: str, timeframe: str) -> tuple[dict, ...]:
        symbol_id = self._symbol_id(instrument)
        account_id = self._account()
        period = TIMEFRAME_TO_CTRADER[timeframe]
        now = self._clock()
        to_ms = int(now.timestamp() * 1000)
        seconds = interval_seconds(timeframe)
        body = self._call(
            _TRENDBARS_REQ,
            {
                "ctidTraderAccountId": account_id,
                "symbolId": symbol_id,
                "period": period,
                # Widened so weekends and holidays cannot starve the window
                # below the minimum-observation requirement.
                "fromTimestamp": to_ms - seconds * self.REQUEST_COUNT * 4 * 1000,
                "toTimestamp": to_ms,
                "count": self.REQUEST_COUNT,
            },
        )
        # Identity, per response: a vendor-side substitution of another
        # symbol or another period must never pass as the one requested.
        if int(body.get("symbolId", -1)) != symbol_id:
            raise CrossAssetDataInvalid(
                "cTrader returned a different symbol than the one requested"
            )
        if int(body.get("period", -1)) != period:
            raise CrossAssetDataInvalid(
                "cTrader returned a different period than the one requested"
            )
        rows = body.get("trendbar")
        if not isinstance(rows, list):
            raise CrossAssetDataInvalid("cTrader body has no trendbar list")

        bars: list[dict] = []
        for row in rows:
            if not isinstance(row, dict):
                raise CrossAssetDataInvalid("cTrader trendbar is not an object")
            bar = _decode(row)
            # The newest bar of the current period is still forming. Its
            # close is not yet a close, so it is excluded rather than used.
            if bar["open_time"] + timedelta(seconds=seconds) > now:
                continue
            bars.append(bar)
        if not bars:
            raise CrossAssetDataUnavailable(
                f"cTrader returned no closed {timeframe} bars"
            )
        return tuple(bars)


def _decode(row: dict) -> dict:
    """Reconstruct one bar from ``low`` plus three unsigned deltas."""
    try:
        low_raw = int(row["low"])
        minutes = int(row["utcTimestampInMinutes"])
        delta_open = int(row.get("deltaOpen", 0))
        delta_close = int(row.get("deltaClose", 0))
        delta_high = int(row.get("deltaHigh", 0))
    except (KeyError, TypeError, ValueError) as exc:
        raise CrossAssetDataInvalid(
            f"cTrader trendbar field failed validation: {type(exc).__name__}"
        ) from exc
    if min(delta_open, delta_close, delta_high) < 0:
        raise CrossAssetDataInvalid("cTrader trendbar delta is negative")
    low = Decimal(low_raw) / _PRICE_SCALE
    if low <= 0:
        raise CrossAssetDataInvalid("cTrader trendbar low is not positive")
    return {
        "open_time": datetime.fromtimestamp(minutes * 60, UTC),
        "low": low,
        "open": low + Decimal(delta_open) / _PRICE_SCALE,
        "close": low + Decimal(delta_close) / _PRICE_SCALE,
        "high": low + Decimal(delta_high) / _PRICE_SCALE,
    }


def _session_date(open_time: datetime) -> date:
    """The trading session a broker daily bar belongs to.

    FP Markets opens its daily bar at 21:00 UTC (22:00 outside European
    DST), so the bar opening 28 Sep 21:00 UTC *is* the 29 September
    session. Keying it by its open date would label every daily bar one
    day early. The close instant's date is the session day and stays
    correct across the DST shift, so it is derived rather than offset by a
    hardcoded number of hours.
    """
    return (open_time + timedelta(days=1)).date()
