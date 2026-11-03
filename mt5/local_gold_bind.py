"""Record owner-attested native MT5 Test receipt after separate authorization.

This binds the expected handset ID to the local terminal configuration by
owner observation. It does not prove VSignal end-to-end delivery.
"""

import argparse
import hashlib
import secrets
from datetime import UTC, datetime
from getpass import getpass
from pathlib import Path

from app.local_gold import Journal


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("existing owner-local journal required")
    handset = getpass("MetaQuotes ID shown on owner handset: ")
    terminal = getpass("MetaQuotes ID configured in owner MT5 terminal: ")
    if not handset or handset != terminal:
        parser.error("device IDs differ")
    receipt = input("Type I SAW THE MT5 TEST ON THIS HANDSET after actual receipt: ")
    if receipt != "I SAW THE MT5 TEST ON THIS HANDSET":
        parser.error("native receipt not owner-confirmed")
    fingerprint = hashlib.sha256(secrets.token_bytes(16) + handset.encode()).hexdigest()
    Journal(args.database).record_owner_attested_binding(fingerprint, datetime.now(UTC))
    print("owner-attested native MT5 pairing recorded; VSignal delivery unverified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
