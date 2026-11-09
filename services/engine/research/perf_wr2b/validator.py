"""Fail-closed, offline structural checks for owner-supplied execution evidence."""

import bisect
import hashlib
import json
import os
import re
import stat
import sys
from contextlib import ExitStack
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from itertools import pairwise
from pathlib import Path

SCHEMA = "perf-wr2b-attestation-v0.1"
ROLES = {"quotes", "coverage", "specifications", "costs", "cohort"}
APPROVALS = {"source_rights", "execution_policy", "cohort_window", "independent_review"}
MAX_FILE_BYTES = 16 * 1024 * 1024
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


class Blocked(Exception):
    def __init__(self, code: str):
        self.code = code


def _pairs(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise Blocked("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def _bounded_json_depth(data: bytes) -> None:
    depth = 0
    quoted = escaped = False
    for byte in data:
        if quoted:
            if escaped:
                escaped = False
            elif byte == 92:
                escaped = True
            elif byte == 34:
                quoted = False
        elif byte == 34:
            quoted = True
        elif byte in (91, 123):
            depth += 1
            if depth > 64:
                raise Blocked("INVALID_JSON")
        elif byte in (93, 125):
            depth -= 1


def _read(path: Path, limit: int) -> tuple[dict, str]:
    if not NAME.fullmatch(path.name) or ".." in path.parts:
        raise Blocked("UNSAFE_FILE_NAME")
    try:
        parts = path.absolute().parts
        with ExitStack() as resources:
            directory = os.open(parts[0], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            resources.callback(os.close, directory)
            for part in parts[1:-1]:
                directory = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=directory,
                )
                resources.callback(os.close, directory)
            fd = os.open(
                parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
            )
            stream = resources.enter_context(os.fdopen(fd, "rb"))
            size = os.fstat(stream.fileno())
            if not stat.S_ISREG(size.st_mode) or size.st_size > limit:
                raise Blocked("INVALID_FILE")
            data = stream.read(limit + 1)
    except (OSError, ValueError) as exc:
        raise Blocked("FILE_UNAVAILABLE") from exc
    if len(data) > limit:
        raise Blocked("INVALID_FILE")
    digest = hashlib.sha256(data).hexdigest()
    _bounded_json_depth(data)
    try:
        value = json.loads(
            data, object_pairs_hook=_pairs, parse_constant=lambda _: _reject_constant()
        )
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise Blocked("INVALID_JSON") from exc
    if not isinstance(value, dict):
        raise Blocked("INVALID_JSON")
    return value, digest


def _reject_constant():
    raise Blocked("INVALID_JSON")


def _time(value: object) -> datetime:
    if not isinstance(value, str):
        raise Blocked("INVALID_UTC_TIME")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise Blocked("INVALID_UTC_TIME") from exc
    if (parsed.tzinfo is None or parsed.utcoffset() is None
            or parsed.utcoffset().total_seconds() != 0):
        raise Blocked("INVALID_UTC_TIME")
    return parsed.astimezone(UTC)


def _number(value: object, *, positive: bool = False, signed: bool = False) -> Decimal:
    if not isinstance(value, str) or len(value) > 64:
        raise Blocked("INVALID_NUMBER")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise Blocked("INVALID_NUMBER") from exc
    if not number.is_finite() or (positive and number <= 0) or (not signed and number < 0):
        raise Blocked("INVALID_NUMBER")
    return number


def _identity(data: dict, manifest: dict, source_id: str, role: str) -> list:
    if any(data.get(key) != manifest.get(key) for key in ("instrument", "timeframe")):
        raise Blocked("SOURCE_IDENTITY_MISMATCH")
    venue, symbol = (
        (manifest["reference_source"], manifest["reference_symbol"])
        if role == "cohort" else (manifest["venue"], manifest["execution_symbol"])
    )
    if data.get("venue") != venue or data.get("symbol") != symbol:
        raise Blocked("SOURCE_IDENTITY_MISMATCH")
    if data.get("source_id") != source_id or not isinstance(data.get("rows"), list):
        raise Blocked("SOURCE_IDENTITY_MISMATCH")
    return data["rows"]


def _intervals(rows: list, start: datetime, end: datetime, kind: str) -> None:
    cursor = start
    if not rows:
        raise Blocked(f"{kind}_INCOMPLETE")
    for row in rows:
        if not isinstance(row, dict):
            raise Blocked(f"{kind}_INVALID")
        first, last = _time(row.get("start")), _time(row.get("end"))
        if first != cursor or last <= first or last > end:
            raise Blocked(f"{kind}_GAP_OR_OVERLAP")
        cursor = last
    if cursor != end:
        raise Blocked(f"{kind}_INCOMPLETE")


def _validate(manifest: dict, root: Path) -> dict:
    if manifest.get("schema") != SCHEMA:
        raise Blocked("SCHEMA_UNSUPPORTED")
    for key in ("instrument", "timeframe", "venue", "execution_symbol", "reference_source",
                "reference_symbol", "policy_version", "reporting_currency"):
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            raise Blocked("IDENTITY_OR_POLICY_MISSING")
    if manifest.get("evidence_class") not in {"SYNTHETIC_TEST_ONLY", "RESTRICTED_REAL"}:
        raise Blocked("EVIDENCE_CLASS_MISSING")
    window = manifest.get("window")
    if not isinstance(window, dict):
        raise Blocked("WINDOW_MISSING")
    start, end = _time(window.get("start")), _time(window.get("end"))
    if start >= end:
        raise Blocked("WINDOW_INVALID")
    age = manifest.get("max_quote_age_seconds")
    if type(age) is not int or not 0 < age <= 86400:
        raise Blocked("QUOTE_AGE_POLICY_MISSING")
    approvals = manifest.get("approvals")
    if not isinstance(approvals, dict) or any(
        not isinstance(approvals.get(key), dict)
        or approvals[key].get("status") != "APPROVED"
        or not isinstance(approvals[key].get("reference"), str)
        or not approvals[key]["reference"].strip()
        for key in APPROVALS
    ):
        raise Blocked("APPROVAL_MISSING_OR_UNVERIFIED")
    sources = manifest.get("sources")
    if (not isinstance(sources, list) or len(sources) != len(ROLES)
            or any(not isinstance(s, dict) or not isinstance(s.get("role"), str)
                   for s in sources)
            or {s["role"] for s in sources} != ROLES):
        raise Blocked("SOURCE_SET_INCOMPLETE")
    inputs = {}
    acquired = {}
    names = set()
    for source in sources:
        filename, digest, source_id = (source.get(key) for key in ("file", "sha256", "source_id"))
        if not isinstance(filename, str) or not NAME.fullmatch(filename) or filename in names:
            raise Blocked("UNSAFE_OR_DUPLICATE_FILE")
        names.add(filename)
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise Blocked("SOURCE_HASH_MISSING")
        if not isinstance(source_id, str) or not source_id.strip():
            raise Blocked("SOURCE_IDENTITY_MISSING")
        acquired[source["role"]] = _time(source.get("acquired_at"))
        data, actual = _read(root / filename, MAX_FILE_BYTES)
        if actual != digest:
            raise Blocked("SOURCE_HASH_MISMATCH")
        inputs[source["role"]] = _identity(data, manifest, source_id, source["role"])

    coverage = inputs["coverage"]
    _intervals(coverage, start, end, "COVERAGE")
    if any(row.get("status") != "OBSERVED" for row in coverage):
        raise Blocked("COVERAGE_GAP_OR_CONFLICT")

    quotes = inputs["quotes"]
    if not quotes:
        raise Blocked("QUOTES_MISSING")
    times = []
    for row in quotes:
        if not isinstance(row, dict):
            raise Blocked("QUOTE_INVALID")
        at = _time(row.get("at"))
        bid, ask = _number(row.get("bid"), positive=True), _number(row.get("ask"), positive=True)
        if ask < bid:
            raise Blocked("BID_ASK_CONFLICT")
        if not start <= at < end or (times and at <= times[-1]):
            raise Blocked("QUOTE_CHRONOLOGY_INVALID")
        times.append(at)
    if acquired["quotes"] < times[-1]:
        raise Blocked("QUOTE_ACQUISITION_BEFORE_OBSERVATION")
    seconds = [start, *times, end]
    if any((b - a).total_seconds() > age for a, b in pairwise(seconds)):
        raise Blocked("QUOTE_COVERAGE_STALE")

    specs = inputs["specifications"]
    costs = inputs["costs"]
    for rows, kind in ((specs, "SPECIFICATIONS"), (costs, "COSTS")):
        _intervals(rows, start, end, kind)
    for row in specs:
        for key in ("contract_size", "tick_size", "tick_value"):
            _number(row.get(key), positive=True)
        if any(not isinstance(row.get(key), str) or not row[key].strip()
               for key in ("contract_unit", "calculation_mode")):
            raise Blocked("SPECIFICATION_UNITS_MISSING")
        if (row.get("profit_currency") != manifest["reporting_currency"]
                or row.get("tick_value_currency") != manifest["reporting_currency"]):
            raise Blocked("CURRENCY_CONVERSION_MISSING")
    for row in costs:
        for key in ("commission_per_side", "slippage", "fees"):
            _number(row.get(key))
        _number(row.get("swap"), signed=True)
        units = row.get("units")
        if not isinstance(units, dict) or any(
            not isinstance(units.get(key), str) or not units[key].strip()
            for key in ("commission_per_side", "slippage", "swap", "fees")
        ):
            raise Blocked("COST_UNITS_MISSING")
        if row.get("currency") != manifest["reporting_currency"]:
            raise Blocked("COST_CURRENCY_MISMATCH")

    cohort = inputs["cohort"]
    declared = manifest.get("cohort_counts")
    if not isinstance(declared, dict) or any(
        type(declared.get(k)) is not int or declared[k] < 0
        for k in ("eligible", "included", "excluded")
    ):
        raise Blocked("COHORT_COUNTS_MISSING")
    counts = {"eligible": len(cohort), "included": 0, "excluded": 0, "quotes": len(quotes)}
    seen = set()
    previous = None
    for row in cohort:
        if (not isinstance(row, dict) or not isinstance(row.get("decision_id"), str)
                or not row["decision_id"].strip()):
            raise Blocked("COHORT_INVALID")
        if row["decision_id"] in seen:
            raise Blocked("COHORT_DUPLICATE")
        seen.add(row["decision_id"])
        at = _time(row.get("decision_at"))
        if not start <= at < end or (previous is not None and at < previous):
            raise Blocked("COHORT_CHRONOLOGY_INVALID")
        previous = at
        status = row.get("status")
        if status not in {"INCLUDED", "EXCLUDED"}:
            raise Blocked("COHORT_INVALID")
        counts[status.lower()] += 1
        if status == "EXCLUDED":
            if not isinstance(row.get("reason"), str) or not row["reason"].strip():
                raise Blocked("COHORT_EXCLUSION_REASON_MISSING")
        else:
            next_quote = bisect.bisect_right(times, at)
            if next_quote == len(times) or (times[next_quote] - at).total_seconds() > age:
                raise Blocked("POST_DECISION_QUOTE_MISSING_OR_STALE")
    if (any(counts[key] != declared[key] for key in ("eligible", "included", "excluded"))
            or counts["eligible"] != counts["included"] + counts["excluded"]):
        raise Blocked("COHORT_RECONCILIATION_FAILED")
    return counts


def validate(manifest_path: Path, *, expected_identity: dict[str, str] | None = None) -> dict:
    """Return only sanitized structural status; approval references remain owner assertions."""
    report = {"schema": SCHEMA, "status": "BLOCKED", "scope": "STRUCTURAL_ONLY",
              "label": None, "reasons": [], "counts": None, "manifest_sha256": None}
    try:
        manifest, digest = _read(manifest_path, 256 * 1024)
        report["manifest_sha256"] = digest
        if manifest.get("evidence_class") in {"SYNTHETIC_TEST_ONLY", "RESTRICTED_REAL"}:
            report["label"] = manifest["evidence_class"]
        if expected_identity and any(manifest.get(key) != value
                                     for key, value in expected_identity.items()):
            raise Blocked("PILOT_SCOPE_MISMATCH")
        report["counts"] = _validate(manifest, manifest_path.parent)
        if report["counts"]["included"] == 0:
            raise Blocked("COHORT_NON_EVALUABLE")
        report["status"] = "PASS"
    except Blocked as exc:
        report["reasons"] = [exc.code]
    return report


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m research.perf_wr2b.validator MANIFEST.json")
    result = validate(Path(sys.argv[1]), expected_identity={
        "instrument": "XAUUSD", "timeframe": "M5", "venue": "Monex-Demo",
        "execution_symbol": "XAUUSD.m", "reference_source": "Twelve Data",
        "reference_symbol": "XAU/USD",
    })
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
