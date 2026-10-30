"""Manual, approval-only export of one eligible alert into terminal Files.

This does not send a notification. Do not run before owner authorization,
verified terminal path, device pairing and approved broker policy.
"""

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("terminal_files", type=Path)
    parser.add_argument("approved_policy", type=Path)
    args = parser.parse_args()
    if not args.database.is_file() or not args.terminal_files.is_dir():
        parser.error("verified local database and terminal Files directory required")
    from app.local_gold import ApprovedPolicy, Journal

    target = args.terminal_files / "VSignalGoldAlert.txt"
    policy = ApprovedPolicy.model_validate_json(args.approved_policy.read_bytes())
    if Journal(args.database).export_one(target, policy, datetime.now(UTC)):
        print("one alert exported; handset receipt remains unverified")
        return 0
    print("no eligible unexported alert")
    return 1


if __name__ == "__main__":
    sys.exit(main())
