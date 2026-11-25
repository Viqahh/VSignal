"""Local, offline MT5 snapshot validation. Real broker time has no approved UTC rule."""

import argparse
import json
import os
import re
import stat
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path


class InvalidInput(ValueError):
    pass


BAR_FIELDS = ("open", "high", "low", "close")
TIMEFRAMES = {"M15": timedelta(minutes=15), "H1": timedelta(hours=1)}
RETURNED_INTERVAL = {"M15": "15min", "H1": "1h"}
FIXED = {
    "account_mode": "DEMO",
    "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
    "quote_freshness": "UNVERIFIED",
    "session_time_basis": "raw broker session seconds; UTC offset UNVERIFIED",
}
SPEC_FIELDS = {
    "tick_time_server", "tick_time_msc_raw", "bid", "ask", "digits", "point",
    "tick_size", "tick_value", "contract_size", "volume_min", "volume_step",
    "spread_mode", "spread_points", "stops_level_points", "freeze_level_points",
    "chart_price_basis", "profit_currency",
}
BAR_KEYS = {f"{tf}.{field}" for tf in TIMEFRAMES for field in
            ("closed_open_server", *BAR_FIELDS, "running_open_server")}
# Present only when the owner's bridge issued a challenge for this run.
OPTIONAL_FIELDS = {"capture_challenge", "observed_timeframe"}
CHALLENGE = re.compile(r"[a-f0-9]{32}\Z")
SESSION = re.compile(r"session\.(SUNDAY|MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY)\.([0-9]|[12][0-9]|3[01])\Z")
DECIMAL = re.compile(r"[0-9]+(?:\.[0-9]+)?\Z")
POSITIVE_NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?\Z")


def _read(path: Path, limit: int) -> str:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise InvalidInput("unsafe or oversized file")
            raw = os.read(fd, limit + 1)
        finally:
            os.close(fd)
        if len(raw) > limit:
            raise InvalidInput("oversized file")
        value = raw.decode("utf-8-sig")
        if any(ord(c) < 32 and c not in "\r\n" for c in value):
            raise InvalidInput("control character")
        return value
    except (OSError, UnicodeError) as exc:
        raise InvalidInput("unreadable file") from exc


def _price(value: object) -> Decimal:
    if not isinstance(value, str) or not DECIMAL.fullmatch(value) or len(value) > 32:
        raise InvalidInput("invalid price")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise InvalidInput("invalid price") from exc
    if not result.is_finite() or result <= 0:
        raise InvalidInput("invalid price")
    return result


def _spec_number(value: str) -> Decimal:
    if not POSITIVE_NUMBER.fullmatch(value) or len(value) > 32:
        raise InvalidInput("invalid specification")
    result = Decimal(value)
    if not result.is_finite() or result <= 0:
        raise InvalidInput("invalid specification")
    return result


def _ohlc(values: dict) -> dict:
    row = {name: _price(values[name]) for name in BAR_FIELDS}
    if not (row["low"] <= row["open"] <= row["high"] and
            row["low"] <= row["close"] <= row["high"]):
        raise InvalidInput("invalid OHLC")
    return row


def _server_time(value: str) -> datetime:
    try:
        parsed = datetime.strptime(value, "%Y.%m.%d %H:%M:%S")  # noqa: DTZ007 - raw broker time
        if parsed.strftime("%Y.%m.%d %H:%M:%S") != value:
            raise ValueError
        return parsed
    except (ValueError, TypeError) as exc:
        raise InvalidInput("invalid broker time") from exc


# The accepted fixtures' identity. A host names its own terminal's instead; the
# engine's approval still decides which server and symbol are in scope.
IDENTITY = ("Monex-Demo", "XAUUSD.m")


def parse_snapshot(text: str, *, require_adjacent: bool = True,
                   identity: tuple[str, str] = IDENTITY) -> dict:
    fixed = {**FIXED, "server": identity[0], "symbol": identity[1]}
    lines = text.splitlines()
    if not lines or lines[0] != "VSignal MT5-2A local broker snapshot":
        raise InvalidInput("invalid snapshot header")
    fields = {}
    sessions = 0
    for line in lines[1:]:
        if "=" not in line:
            raise InvalidInput("invalid snapshot line")
        key, value = line.split("=", 1)
        if key in fields or not value or len(value) > 128:
            raise InvalidInput("duplicate or invalid field")
        if (key not in fixed and key not in SPEC_FIELDS and key not in BAR_KEYS
                and key not in OPTIONAL_FIELDS):
            if not SESSION.fullmatch(key):
                raise InvalidInput("unknown snapshot field")
            parts = value.split(",")
            if len(parts) != 2 or any(not p.isdigit() or int(p) > 172800 for p in parts):
                raise InvalidInput("invalid session")
            sessions += 1
        fields[key] = value
    if not sessions or any(fields.get(k) != v for k, v in fixed.items()) or any(k not in fields for k in SPEC_FIELDS | BAR_KEYS):
        raise InvalidInput("missing field or wrong broker identity")
    if fields["spread_mode"] not in ("FLOATING", "FIXED") or fields["chart_price_basis"] not in ("BID", "LAST"):
        raise InvalidInput("invalid specification")
    if fields.get("observed_timeframe", "M15") not in ("M15", "H1"):
        raise InvalidInput("invalid observed timeframe")
    if "capture_challenge" in fields and not CHALLENGE.fullmatch(fields["capture_challenge"]):
        raise InvalidInput("invalid capture challenge")
    if not re.fullmatch(r"[A-Z]{3}", fields["profit_currency"]):
        raise InvalidInput("invalid currency")
    for key in ("tick_time_msc_raw", "digits", "spread_points", "stops_level_points", "freeze_level_points"):
        if not fields[key].isdigit():
            raise InvalidInput("invalid integer")
    if int(fields["tick_time_msc_raw"]) <= 0 or int(fields["digits"]) > 12:
        raise InvalidInput("invalid tick metadata")
    for key in ("point", "tick_size", "tick_value", "contract_size", "volume_min", "volume_step"):
        _spec_number(fields[key])
    bid, ask = _price(fields["bid"]), _price(fields["ask"])
    if ask < bid:
        raise InvalidInput("invalid quote")
    tick_server = _server_time(fields["tick_time_server"])
    bars = {}
    for tf, duration in TIMEFRAMES.items():
        closed = _server_time(fields[f"{tf}.closed_open_server"])
        running = _server_time(fields[f"{tf}.running_open_server"])
        if not _on_boundary(closed, tf) or not _on_boundary(running, tf):
            raise InvalidInput("off-boundary broker bar")
        # VSigMonexSnapshot.mq5 reads the two newest chart-series bars and itself
        # allows closed + duration <= running, because the series skips non-trading
        # periods. Bridge evidence still demands the immediately adjacent bar, so a
        # stale closed bar cannot be bound to an unrelated running bar; the read-only
        # command, which never reports more than TIME_UNVERIFIED, tolerates the gap.
        if closed + duration > running or (require_adjacent and closed + duration != running):
            raise InvalidInput("running or incomplete bar")
        bars[tf] = {"closed": closed, "running": running,
                    "ohlc": _ohlc({name: fields[f"{tf}.{name}"] for name in BAR_FIELDS})}
    if not bars["M15"]["running"] <= tick_server < bars["M15"]["running"] + TIMEFRAMES["M15"]:
        raise InvalidInput("tick outside running M15 bar")
    return bars


def _utc_time(value: object) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        raise InvalidInput("invalid reference UTC time")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise InvalidInput("invalid reference UTC time") from exc


def _on_boundary(value: datetime, timeframe: str) -> bool:
    return value.second == 0 and (value.minute == 0 if timeframe == "H1" else value.minute % 15 == 0)


def parse_reference(text: str) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise InvalidInput("duplicate JSON key")
            result[key] = value
        return result

    try:
        data = json.loads(text, object_pairs_hook=unique)
    except (ValueError, TypeError) as exc:
        raise InvalidInput("invalid reference JSON") from exc
    if not isinstance(data, dict) or set(data) != {"provider", "symbol", "timezone", "candles"} or (data["provider"], data["symbol"], data["timezone"]) != ("TWELVE_DATA", "XAU/USD", "UTC"):
        raise InvalidInput("wrong reference identity")
    rows = data["candles"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
        raise InvalidInput("missing or oversized reference bars")
    result = {}
    previous = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"timeframe", "open_time", "completed", "returned_symbol", "returned_interval", "acquired_at_utc", "source_provenance", *BAR_FIELDS} or not isinstance(row["timeframe"], str) or row["timeframe"] not in TIMEFRAMES or row["completed"] is not True:
            raise InvalidInput("invalid or running reference bar")
        tf = row["timeframe"]
        if row["returned_symbol"] != "XAU/USD" or row["returned_interval"] != RETURNED_INTERVAL[tf] or row["source_provenance"] not in ("owner_api_response_copy", "owner_export", "owner_transcription"):
            raise InvalidInput("invalid owner-supplied provenance")
        opened = _utc_time(row["open_time"])
        acquired = _utc_time(row["acquired_at_utc"])
        if not _on_boundary(opened, tf) or acquired < opened + TIMEFRAMES[tf] or (tf in previous and opened <= previous[tf]):
            raise InvalidInput("off-boundary, unclosed, or nonascending reference bar")
        previous[tf] = opened
        key = (tf, opened)
        if key in result:
            raise InvalidInput("duplicate reference bar")
        result[key] = {**_ohlc(row), "owner_metadata_unverified": {
            "returned_symbol": row["returned_symbol"], "returned_interval": row["returned_interval"],
            "acquired_at_utc": row["acquired_at_utc"], "source_provenance": row["source_provenance"]}}
    return result


def _match_exact(tf: str, broker_utc_open: datetime, broker_ohlc: dict, references: dict) -> dict:
    """Pure exact matcher. Caller must establish trusted UTC; the CLI never calls this."""
    if tf not in TIMEFRAMES or broker_utc_open.tzinfo is None or broker_utc_open.utcoffset() != timedelta(0):
        raise InvalidInput("unverified UTC interval")
    reference = references.get((tf, broker_utc_open))
    if reference is None:
        return {"status": "MISSING_REFERENCE_BAR"}
    return {"status": "MATCHED_INTERVAL", "feed_equivalence": "UNASSESSED",
            "trade_readiness": "NOT_ASSESSED", "timeframe": tf,
            "utc_open": broker_utc_open.isoformat().replace("+00:00", "Z"),
            "broker_ohlc": {k: str(broker_ohlc[k]) for k in BAR_FIELDS},
            "reference_ohlc": {k: str(reference[k]) for k in BAR_FIELDS},
            "reference_metadata_unverified": reference["owner_metadata_unverified"],
            "signed_difference": {k: str(broker_ohlc[k] - reference[k]) for k in BAR_FIELDS}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("reference", type=Path)
    args = parser.parse_args()
    try:
        parse_snapshot(_read(args.snapshot, 32768), require_adjacent=False)
        references = parse_reference(_read(args.reference, 65536))
    except InvalidInput:
        print(json.dumps({"status": "INVALID_INPUT"}))
        return 2
    owner_metadata = [{"timeframe": tf, "claimed_utc_open": opened.isoformat().replace("+00:00", "Z"),
                       **row["owner_metadata_unverified"]}
                      for (tf, opened), row in sorted(references.items())]
    print(json.dumps({"status": "TIME_UNVERIFIED", "quote_freshness": "UNVERIFIED",
                      "broker": "Monex-Demo / XAUUSD.m", "reference": "TWELVE_DATA / XAU/USD",
                      "owner_reference_metadata_unverified": owner_metadata,
                      "feed_equivalence": "UNASSESSED", "trade_readiness": "NOT_ASSESSED"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
