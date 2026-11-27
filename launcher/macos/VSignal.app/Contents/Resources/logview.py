"""A broker terminal's own log, shown with what identifies a person taken out.

MetaTrader writes the account login and the handset's MetaQuotes ID in plain text. Anything
VSignal or a developer displays from those logs goes through `redact` first.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PATTERNS = (
    (re.compile(r"(sent to ')[0-9A-Fa-f]{6,16}(')"), r"\1<ID>\2"),  # MetaQuotes ID
    (re.compile(r"(?i)(metaquotes id\W{0,3})[0-9A-Fa-f]{6,16}"), r"\1<ID>"),
    (re.compile(r"'[0-9]{5,16}'"), "'<login>'"),  # the login MT5 quotes in its journal
    (re.compile(r"(?i)(password|passwd|token|secret)\S*\s*[:=]\s*\S+"), r"\1=<hidden>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<IP>"),
    (re.compile(r"(?i)\b(deal|order)\s+#\d+"), r"\1 #<ID>"),
    (re.compile(r"\bVSG:[0-9a-fA-F]{16}\b"), "VSG:<ID>"),
)


def redact(text: str) -> str:
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def tail(terminal: Path, lines: int = 40, experts: bool = False) -> str:
    folder = terminal / ("MQL5/Logs" if experts else "logs")
    newest = max(folder.glob("*.log"), key=lambda path: path.stat().st_mtime, default=None)
    if newest is None:
        return ""
    text = newest.read_bytes().decode("utf-16-le", "ignore").lstrip("﻿")
    return redact("\n".join(text.splitlines()[-max(1, min(lines, 500)):]))


if __name__ == "__main__":  # logview.py TERMINAL_DIR [LINES] [experts]
    print(tail(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 40,
               "experts" in sys.argv[3:]))
