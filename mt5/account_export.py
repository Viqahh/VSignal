"""Offline validation of one Monex-Demo read-only account export.

Input is the terminal-local file written by `VSigMonexAccount.mq5`. Nothing is
sent anywhere: this module opens no socket and imports no HTTP client. It is a
parser and a validator, not a broker adapter.

Freshness is host-observed only. The broker's own timestamps carry no approved
UTC offset or DST rule (G3 is NOT GRANTED), so `tick_time_server` and
`tick_time_msc_raw` are reported raw and never converted. The age this module
bounds is the age of the export file against the host's UTC clock, which is the
same basis MVP2-B2 W2 host-observed evidence uses.

That bound is a staleness guard, not a proof of recency: the mtime it reads is
settable by anything that can write the terminal's Files directory. Binding a
capture to an issued nonce, as the MT5-2A challenge does, is what would make it
evidence, and that is out of scope here.
"""

import argparse
import json
import os
import re
import stat
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.platform.host_fs import open_private, restrict

from mt5.offline_compare import InvalidInput

HEADER = "VSignal MT5 account read-only snapshot"
MAX_AGE_SECONDS = 120
SIZE_LIMIT = 8192

FIXED = {
    "account_mode": "DEMO",
    "credentials": "NONE",
    "trading_capability": "NONE; read-only observation",
    "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
    "quote_freshness": "UNVERIFIED",
}
# Signed because equity, free margin and floating profit can all go negative.
MONEY = ("balance", "equity", "free_margin", "used_margin", "margin_level_percent",
         "floating_profit")
VOLUMES = ("positions_symbol_long_volume", "positions_symbol_short_volume")
COUNTS = ("leverage", "positions_total", "positions_symbol_count", "digits",
          "spread_points", "stops_level_points", "freeze_level_points", "tick_time_msc_raw")
SPEC = ("point", "tick_size", "tick_value", "contract_size", "volume_min", "volume_step",
        "volume_max")
PRICES = ("bid", "ask")
TEXT = ("server", "symbol", "masked_login", "account_currency", "spread_mode", "chart_price_basis",
        "profit_currency", "tick_time_server")
SPEC_REPORTED = (*SPEC, "digits", "spread_mode", "spread_points", "stops_level_points",
                 "freeze_level_points", "chart_price_basis", "profit_currency")
ALLOWED = set(FIXED) | set(MONEY) | set(VOLUMES) | set(COUNTS) | set(SPEC) | set(PRICES) | set(TEXT)

MASKED_LOGIN = re.compile(r"\*+[0-9]{3}\Z")
CURRENCY = re.compile(r"[A-Z]{3}\Z")
SIGNED = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z")
POSITIVE_NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?\Z")
SERVER_TIME = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}\Z")
# A rounding allowance in account currency: each written money field is already
# rounded to two decimals, so two of them can disagree by one cent each.
CENT = Decimal("0.01")


def read_export(path: Path, limit: int = SIZE_LIMIT) -> tuple[str, datetime]:
    """Return the file's text and its mtime, read through one fd (no symlink follow)."""
    try:
        fd = open_private(path, os.O_RDONLY)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise InvalidInput("unsafe or oversized file")
            raw = os.read(fd, limit + 1)
        finally:
            os.close(fd)
        if len(raw) > limit:
            raise InvalidInput("oversized file")
        text = raw.decode("utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise InvalidInput("unreadable file") from exc
    if any(ord(c) < 32 and c not in "\r\n" for c in text):
        raise InvalidInput("control character")
    return text, datetime.fromtimestamp(info.st_mtime, UTC)


def _decimal(value: str, pattern: re.Pattern[str]) -> Decimal:
    if not pattern.fullmatch(value) or len(value) > 32:
        raise InvalidInput("invalid number")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise InvalidInput("invalid number") from exc
    if not result.is_finite():
        raise InvalidInput("invalid number")
    return result


def parse_export(text: str) -> dict:
    """Parse and integrity-check the export. Raises InvalidInput on any defect."""
    lines = text.splitlines()
    if not lines or lines[0] != HEADER:
        raise InvalidInput("invalid export header")
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if "=" not in line:
            raise InvalidInput("invalid export line")
        key, value = line.split("=", 1)
        if key in fields or not value or len(value) > 128:
            raise InvalidInput("duplicate or invalid field")
        # Allowlist, so a field this contract never defined - a login, a
        # password, a token, an order ticket - is a refusal, not a passthrough.
        if key not in ALLOWED:
            raise InvalidInput("unknown export field")
        fields[key] = value
    if ALLOWED - set(fields):
        raise InvalidInput("missing export field")
    if any(fields[key] != value for key, value in FIXED.items()):
        raise InvalidInput("wrong broker identity or capability claim")
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{1,63}", fields["server"])
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,31}", fields["symbol"])):
        raise InvalidInput("invalid broker or symbol")

    if not MASKED_LOGIN.fullmatch(fields["masked_login"]):
        raise InvalidInput("unmasked or malformed login")
    if not CURRENCY.fullmatch(fields["account_currency"]) or not CURRENCY.fullmatch(
            fields["profit_currency"]):
        raise InvalidInput("invalid currency")
    if fields["spread_mode"] not in ("FLOATING", "FIXED") or fields["chart_price_basis"] not in (
            "BID", "LAST"):
        raise InvalidInput("invalid specification")
    if not SERVER_TIME.fullmatch(fields["tick_time_server"]):
        raise InvalidInput("invalid broker time")

    counts = {key: int(fields[key]) for key in COUNTS if fields[key].isdigit()}
    if len(counts) != len(COUNTS):
        raise InvalidInput("invalid integer")
    if counts["tick_time_msc_raw"] <= 0 or counts["digits"] > 12 or counts["leverage"] <= 0:
        raise InvalidInput("invalid account or tick metadata")

    money = {key: _decimal(fields[key], SIGNED) for key in MONEY}
    volumes = {key: _decimal(fields[key], SIGNED) for key in VOLUMES}
    spec = {key: _decimal(fields[key], POSITIVE_NUMBER) for key in SPEC}
    if any(value <= 0 for value in spec.values()) or spec["volume_max"] < spec["volume_min"]:
        raise InvalidInput("invalid specification")
    prices = {key: _decimal(fields[key], POSITIVE_NUMBER) for key in PRICES}
    if prices["bid"] <= 0 or prices["ask"] < prices["bid"]:
        raise InvalidInput("invalid quote")

    if money["balance"] < 0 or money["equity"] < 0 or money["used_margin"] < 0 or money[
            "margin_level_percent"] < 0 or any(volume < 0 for volume in volumes.values()):
        raise InvalidInput("negative account field")
    if abs(money["equity"] - (money["balance"] + money["floating_profit"])) > CENT:
        raise InvalidInput("equity does not reconcile with balance and floating profit")
    if abs(money["free_margin"] - (money["equity"] - money["used_margin"])) > CENT:
        raise InvalidInput("free margin does not reconcile with equity and used margin")
    _check_margin_level(money)
    _check_positions(counts, money, volumes)
    return {"fields": fields, "money": money, "volumes": volumes, "counts": counts,
            "prices": prices, "spec": spec}


def _check_margin_level(money: dict) -> None:
    margin, level = money["used_margin"], money["margin_level_percent"]
    if margin == 0:
        if level != 0:
            raise InvalidInput("margin level reported without used margin")
        return
    # level = 100 * equity / margin. Equity and margin are each rounded to a
    # cent, so propagate half a cent of each through that quotient.
    half = CENT / 2
    tolerance = CENT + (Decimal(100) * half + level * half) / margin
    if abs(level - Decimal(100) * money["equity"] / margin) > tolerance:
        raise InvalidInput("margin level does not reconcile with equity and used margin")


def _check_positions(counts: dict, money: dict, volumes: dict) -> None:
    total, symbol = counts["positions_total"], counts["positions_symbol_count"]
    if symbol > total:
        raise InvalidInput("more symbol positions than open positions")
    volume = volumes["positions_symbol_long_volume"] + volumes["positions_symbol_short_volume"]
    if (symbol == 0) != (volume == 0):
        raise InvalidInput("position count and volume disagree")
    if total == 0 and (money["used_margin"] != 0 or money["floating_profit"] != 0):
        raise InvalidInput("margin or floating profit without any open position")


def observe(path: Path, *, now: datetime, max_age_seconds: int = MAX_AGE_SECONDS) -> dict:
    """Validate the export and bound its age against the host's UTC clock."""
    if now.tzinfo is None or now.utcoffset().total_seconds() != 0:
        raise InvalidInput("host clock must be UTC-aware")
    text, written_at = read_export(path)
    parsed = parse_export(text)
    age = (now - written_at).total_seconds()
    if age < -1:
        raise InvalidInput("export is newer than the host clock")
    if age > max_age_seconds:
        raise InvalidInput("export is older than the host-observed freshness bound")
    fields, money = parsed["fields"], parsed["money"]
    return {
        "status": "ACCOUNT_OBSERVED",
        "account_mode": "DEMO",
        "server": fields["server"],
        "symbol": fields["symbol"],
        "masked_login": fields["masked_login"],
        "credentials": "NONE",
        "account_currency": fields["account_currency"],
        "leverage": parsed["counts"]["leverage"],
        "account": {key: str(money[key]) for key in MONEY},
        "quote": {key: str(parsed["prices"][key]) for key in PRICES},
        "symbol_specification": {key: fields[key] for key in SPEC_REPORTED},
        "positions": {"total": parsed["counts"]["positions_total"],
                      "symbol_count": parsed["counts"]["positions_symbol_count"],
                      **{key.removeprefix("positions_"): str(value)
                         for key, value in parsed["volumes"].items()},
                      "detail": "AGGREGATE_ONLY"},
        "broker_timestamps_raw": {"tick_time_server": fields["tick_time_server"],
                                  "tick_time_msc_raw": parsed["counts"]["tick_time_msc_raw"]},
        "broker_time_utc_rule": "UNVERIFIED",
        "quote_freshness": "UNVERIFIED",
        "host_observed_age_seconds": round(age, 3),
        "host_observed_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "feed_equivalence": "UNASSESSED",
        "trade_readiness": "NOT_ASSESSED",
        "execution_authorization": "NONE",
    }


# --- bridge to the engine's existing read-only broker adapter ----------------
#
# `app.local_gold_broker.Mt5LocalReadOnlyBroker` reads JSON; this exporter
# writes key=value, because that is what an MQL5 Script can emit safely. The
# conversion below is the whole bridge. It adds no field the terminal did not
# report and it is deliberately not total: what this export cannot establish is
# marked unavailable so the adapter fails closed rather than reading a default
# as a fact.
#
# Not exported, and why:
#   * candle series - the adapter already returns none for this provenance.
#   * commission per lot - no MQL5 `SymbolInfo` property carries it, so the
#     adapter's documented "0" default applies. `trade_allowed` is false, so
#     every entry gate blocks and that default can never price a trade.
#   * per-position detail (ticket, entry, stop, target, open time) - this
#     export reads aggregates only, by design. See `positions_unavailable`.
NO_POSITION_DETAIL = (
    "This MT5 export reads open positions as aggregates only (counts and summed "
    "volume), so individual positions cannot be enumerated. {count} open position(s) "
    "are reported on the account, {symbol_count} on {symbol}. Exposure is unknown, "
    "not zero."
)


def broker_snapshot(observation: dict) -> dict:
    """Convert one `observe()` result into the adapter's JSON snapshot.

    `read_at_utc` is the host clock at read time, which is what `observe`
    witnessed. It is never a broker UTC claim: the broker's own offset and DST
    rule stay unverified, so `tick_time_server` is not converted and is carried
    through unchanged under `mt5_export_unverified`.
    """
    if observation.get("status") != "ACCOUNT_OBSERVED":
        raise InvalidInput("only a validated observation may be converted")
    account, spec = observation["account"], observation["symbol_specification"]
    positions = observation["positions"]
    snapshot = {
        "is_demo": True,
        "login_masked": observation["masked_login"],
        "server": observation["server"],
        "currency": observation["account_currency"],
        "balance": account["balance"],
        "equity": account["equity"],
        "free_margin": account["free_margin"],
        "leverage": observation["leverage"],
        "read_at_utc": observation["host_observed_at_utc"],
        "bid": observation["quote"]["bid"],
        "ask": observation["quote"]["ask"],
        "symbol_spec": {
            "symbol": observation["symbol"],
            "volume_min": spec["volume_min"],
            "volume_step": spec["volume_step"],
            "volume_max": spec["volume_max"],
            "contract_size": spec["contract_size"],
            "digits": int(spec["digits"]),
            # Read-only observation. The engine's "Symbol tradable" gate blocks
            # on this, which is the intended state: no MT5 send is authorized.
            "trade_allowed": False,
        },
        # Carried for the owner, never read by the adapter. Everything here is
        # explicitly unverified or explicitly unsupported.
        "mt5_export_unverified": {
            "broker_time_utc_rule": observation["broker_time_utc_rule"],
            "quote_freshness": observation["quote_freshness"],
            "tick_time_server": observation["broker_timestamps_raw"]["tick_time_server"],
            "host_observed_age_seconds": observation["host_observed_age_seconds"],
            "used_margin": account["used_margin"],
            "margin_level_percent": account["margin_level_percent"],
            "floating_profit": account["floating_profit"],
            "positions_symbol_long_volume": positions["symbol_long_volume"],
            "positions_symbol_short_volume": positions["symbol_short_volume"],
            "commission_per_lot": "NOT_EXPORTED",
            "candles": "NOT_EXPORTED",
            "order_history": "NOT_EXPORTED",
            "trade_readiness": observation["trade_readiness"],
            "execution_authorization": observation["execution_authorization"],
        },
    }
    if positions["total"] == 0:
        # The terminal's own count, not an assumption: an empty book is a
        # positive statement here, so the adapter may enumerate it.
        snapshot["positions"] = []
    else:
        snapshot["positions_unavailable"] = NO_POSITION_DETAIL.format(
            count=positions["total"], symbol_count=positions["symbol_count"],
            symbol=observation["symbol"])
    return snapshot


def write_owner_only(path: Path, payload: dict) -> None:
    """Create `path` with mode 0600 and write `payload` as JSON.

    This file carries account financials, so it is owner-only from the moment
    it exists: the mode is set in the create call, before any byte is written,
    rather than relaxed and tightened afterwards. The create stays exclusive,
    so a snapshot the engine may already be reading is never overwritten, and
    `O_NOFOLLOW` means a symlink planted at the target is a refusal rather than
    a write through it.
    """
    if not path.is_absolute():
        raise InvalidInput("broker JSON path must be absolute")
    parent = path.parent
    if parent.is_symlink() or not parent.is_dir():
        raise InvalidInput("broker JSON parent directory is missing or a symlink")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = open_private(path, flags, 0o600)
    try:
        # The umask can only clear bits from the create mode, never add them, so
        # this is what makes the mode exactly 0600 rather than at most 0600.
        if hasattr(os, "fchmod"):
            restrict(fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise InvalidInput("broker JSON target is not a fresh regular file")
        os.write(fd, json.dumps(payload, indent=2, sort_keys=True).encode())
    finally:
        os.close(fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--max-age-seconds", type=int, default=MAX_AGE_SECONDS)
    parser.add_argument("--broker-json", type=Path, default=None,
                        help="also write the engine adapter's JSON snapshot to this path")
    args = parser.parse_args(argv)
    if args.max_age_seconds <= 0:
        parser.error("--max-age-seconds must be positive")
    try:
        result = observe(args.export, now=datetime.now(UTC),
                         max_age_seconds=args.max_age_seconds)
        snapshot = broker_snapshot(result) if args.broker_json else None
    except InvalidInput as exc:
        print(json.dumps({"status": "INVALID_EXPORT", "reason": str(exc)}))
        return 2
    if snapshot is not None:
        try:
            write_owner_only(args.broker_json, snapshot)
        except (OSError, InvalidInput) as exc:
            print(json.dumps({"status": "BROKER_JSON_NOT_WRITTEN", "reason": str(exc)}))
            return 2
        result = {**result, "broker_json_written": str(args.broker_json),
                  "broker_json_mode": "0600"}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
