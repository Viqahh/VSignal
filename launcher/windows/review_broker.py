"""Print unapproved broker export facts for the operator's evidence review."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

FIELDS = ("description", "currency_base", "currency_profit", "contract_size",
          "tick_size", "digits", "trade_calc_mode", "quote_basis")


def observe(files: Path, instrument: str, timeframe: str) -> dict:
    if not re.fullmatch(r"[A-Z0-9]{2,16}", instrument) or timeframe not in {
        "M1", "M5", "M15", "M30", "H1", "H4"
    }:
        raise ValueError("invalid market or timeframe")
    path = files / f"VSignalReference_{instrument}_{timeframe}.json"
    if path.is_symlink() or path.stat().st_size > 131072:
        raise ValueError("unsafe or oversized export")
    page = json.loads(path.read_text(encoding="utf-8"))
    if page.get("schema") != 1 or page.get("instrument") != instrument or page.get("timeframe") != timeframe:
        raise ValueError("export identity differs from request")
    bars = page.get("bars")
    if not isinstance(bars, list) or not bars:
        raise ValueError("export has no closed bars")
    if (type(page.get("read_utc_epoch")) is not int or
        type(page.get("broker_epoch")) is not int or
        any(not isinstance(row, dict) or type(row.get("time")) is not int for row in bars)):
        raise ValueError("export clock or bar time is invalid")
    return {
        "approved": False,
        "login": page.get("login"), "server": page.get("server"),
        "instrument": instrument, "symbol": page.get("symbol"),
        "read_utc_epoch": page.get("read_utc_epoch"),
        "observed_utc_offset_seconds": page.get("broker_epoch") - page.get("read_utc_epoch"),
        "product": {key: page.get(key) for key in FIELDS},
        "trading_sessions": page.get("sessions"),
        "quote_sessions": page.get("quote_sessions"),
        "bars": len(bars), "oldest_server_bar": bars[0].get("time"),
        "newest_server_bar": bars[-1].get("time"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", type=Path)
    parser.add_argument("instrument")
    parser.add_argument("timeframe")
    args = parser.parse_args()
    print(json.dumps(observe(args.files, args.instrument, args.timeframe), indent=2))


if __name__ == "__main__":
    main()
