"""The broker's own weekly trading sessions, as its terminal published them.

Nothing here invents a calendar. The weekly sessions and the offset come from the
terminal book; a holiday or an early close is not in them, so a moment they call
open may still have no prices. Unknown stays unknown (None).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
_ENTRY = re.compile(r"([A-Z]{3}):(\d{1,5})-(\d{1,5})\Z")


def open_at(sessions: object, offset_seconds: object, moment: datetime) -> bool | None:
    """Is the broker's regular session open at this instant? None when it is not known."""
    if not isinstance(sessions, str) or not sessions or type(offset_seconds) is not int:
        return None
    parsed = []
    for item in filter(None, sessions.split(";")):
        match = _ENTRY.match(item)
        if match is None or match[1] not in DAYS or not 0 <= int(match[2]) < int(match[3]) <= 86400:
            return None
        parsed.append((DAYS.index(match[1]), int(match[2]), int(match[3])))
    if not parsed:
        return None
    server = moment + timedelta(seconds=offset_seconds)
    second = server.hour * 3600 + server.minute * 60 + server.second
    return any(day == server.weekday() and start <= second < end for day, start, end in parsed)


def calendar(path: Path) -> tuple[object, object]:
    """(sessions, offset) from a terminal book file, or (None, None)."""
    try:
        book = json.loads(Path(path).read_text())
        return book["symbol_spec"].get("sessions"), book.get("broker_utc_offset_seconds")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, None


def closed(path: Path, moment: datetime) -> bool:
    """Known to be closed. An unknown calendar is never reported as closed."""
    return open_at(*calendar(path), moment) is False
