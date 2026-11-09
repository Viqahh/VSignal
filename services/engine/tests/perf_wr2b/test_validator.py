"""Invented offline evidence only; no market data or broker assumptions."""

import hashlib
import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.perf_wr2b.validator import validate

START = "2030-01-01T00:00:00Z"
END = "2030-01-01T00:01:00Z"


def fixture(tmp_path: Path) -> tuple[dict, dict]:
    manifest = {
        "schema": "perf-wr2b-attestation-v0.1",
        "evidence_class": "SYNTHETIC_TEST_ONLY",
        "instrument": "TESTPAIR", "timeframe": "M5", "venue": "Fixture-Venue",
        "execution_symbol": "TESTPAIR.x", "reference_source": "Fixture-Reference",
        "reference_symbol": "TEST/PAIR", "policy_version": "fixture-policy-v1",
        "reporting_currency": "USD", "window": {"start": START, "end": END},
        "max_quote_age_seconds": 30,
        "approvals": {key: {"status": "APPROVED", "reference": "synthetic-fixture"}
                      for key in ("source_rights", "execution_policy", "cohort_window",
                                  "independent_review")},
        "cohort_counts": {"eligible": 2, "included": 1, "excluded": 1},
        "sources": [],
    }
    rows = {
        "quotes": [
            {"at": "2030-01-01T00:00:10Z", "bid": "100", "ask": "101"},
            {"at": "2030-01-01T00:00:30Z", "bid": "101", "ask": "102"},
            {"at": "2030-01-01T00:00:50Z", "bid": "102", "ask": "103"},
        ],
        "coverage": [{"start": START, "end": END, "status": "OBSERVED"}],
        "specifications": [{"start": START, "end": END, "contract_size": "1",
                            "tick_size": "0.01", "tick_value": "0.01",
                            "profit_currency": "USD", "tick_value_currency": "USD",
                            "contract_unit": "invented-unit", "calculation_mode": "fixture"}],
        "costs": [{"start": START, "end": END, "commission_per_side": "0",
                   "slippage": "0", "swap": "0", "fees": "0", "currency": "USD",
                   "units": {key: "invented-unit" for key in
                             ("commission_per_side", "slippage", "swap", "fees")}}],
        "cohort": [
            {"decision_id": "a", "decision_at": "2030-01-01T00:00:05Z",
             "status": "INCLUDED"},
            {"decision_id": "b", "decision_at": "2030-01-01T00:00:25Z",
             "status": "EXCLUDED", "reason": "fixture-exclusion"},
        ],
    }
    return manifest, rows


def write(tmp_path: Path, manifest: dict, rows: dict) -> Path:
    manifest = deepcopy(manifest)
    manifest["sources"] = []
    for role, values in rows.items():
        venue, symbol = ((manifest["reference_source"], manifest["reference_symbol"])
                         if role == "cohort" else
                         (manifest["venue"], manifest["execution_symbol"]))
        content = {"instrument": manifest["instrument"], "timeframe": manifest["timeframe"],
                   "venue": venue, "symbol": symbol, "source_id": f"fixture-{role}",
                   "rows": values}
        data = json.dumps(content, sort_keys=True).encode()
        filename = f"{role}.json"
        (tmp_path / filename).write_bytes(data)
        manifest["sources"].append({"role": role, "file": filename,
                                    "sha256": hashlib.sha256(data).hexdigest(),
                                    "source_id": f"fixture-{role}", "acquired_at": END})
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest, sort_keys=True))
    return path


BAD_CASES = [
    (lambda m, r: m["approvals"].pop("source_rights"), "APPROVAL_MISSING_OR_UNVERIFIED"),
    (lambda m, r: r.pop("costs"), "SOURCE_SET_INCOMPLETE"),
    (lambda m, r: r["quotes"][0].update(ask="99"), "BID_ASK_CONFLICT"),
    (lambda m, r: r["quotes"][1].update(at="2030-01-01T00:00:05Z"),
     "QUOTE_CHRONOLOGY_INVALID"),
    (lambda m, r: r["quotes"].pop(1), "QUOTE_COVERAGE_STALE"),
    (lambda m, r: r["coverage"][0].update(status="GAP"), "COVERAGE_GAP_OR_CONFLICT"),
    (lambda m, r: r["coverage"].append({"start": START, "end": END, "status": "OBSERVED"}),
     "COVERAGE_GAP_OR_OVERLAP"),
    (lambda m, r: r["specifications"][0].update(end="2030-01-01T00:00:50Z"),
     "SPECIFICATIONS_INCOMPLETE"),
    (lambda m, r: r["costs"][0].update(start="2030-01-01T00:00:10Z"),
     "COSTS_GAP_OR_OVERLAP"),
    (lambda m, r: r["costs"][0].pop("units"), "COST_UNITS_MISSING"),
    (lambda m, r: m["cohort_counts"].update(eligible=3), "COHORT_RECONCILIATION_FAILED"),
    (lambda m, r: r["cohort"][1].update(decision_id="a"), "COHORT_DUPLICATE"),
    (lambda m, r: r["cohort"][1].update(decision_at="2030-01-01T00:00:01Z"),
     "COHORT_CHRONOLOGY_INVALID"),
    (lambda m, r: r["cohort"][0].update(decision_at="2030-01-01T00:00:50Z"),
     "POST_DECISION_QUOTE_MISSING_OR_STALE"),
]


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.scratch = TemporaryDirectory()
        self.root = Path(self.scratch.name)

    def tearDown(self):
        self.scratch.cleanup()

    def test_synthetic_structural_pass_is_deterministic(self):
        manifest, rows = fixture(self.root)
        path = write(self.root, manifest, rows)
        first = validate(path)
        self.assertEqual(first, validate(path))
        self.assertEqual(first["status"], "PASS")
        self.assertEqual(first["scope"], "STRUCTURAL_ONLY")
        self.assertEqual(first["label"], "SYNTHETIC_TEST_ONLY")
        self.assertEqual(first["counts"],
                         {"eligible": 2, "included": 1, "excluded": 1, "quotes": 3})
        self.assertNotIn("fixture-", json.dumps(first))

    def test_missing_conflicting_stale_or_incomplete_evidence_blocks(self):
        for change, reason in BAD_CASES:
            with self.subTest(reason=reason):
                manifest, rows = fixture(self.root)
                change(manifest, rows)
                result = validate(write(self.root, manifest, rows))
                self.assertEqual(result["status"], "BLOCKED")
                self.assertEqual(result["reasons"], [reason])
                self.assertIsNone(result["counts"])

    def test_hash_mismatch_and_source_identity_block(self):
        manifest, rows = fixture(self.root)
        path = write(self.root, manifest, rows)
        (self.root / "quotes.json").write_text("{}")
        self.assertEqual(validate(path)["reasons"], ["SOURCE_HASH_MISMATCH"])
        manifest, rows = fixture(self.root)
        path = write(self.root, manifest, rows)
        data = json.loads((self.root / "quotes.json").read_text())
        data["symbol"] = "OTHER"
        bytes_ = json.dumps(data, sort_keys=True).encode()
        (self.root / "quotes.json").write_bytes(bytes_)
        manifest = json.loads(path.read_text())
        quote_source = next(s for s in manifest["sources"] if s["role"] == "quotes")
        quote_source["sha256"] = hashlib.sha256(bytes_).hexdigest()
        path.write_text(json.dumps(manifest))
        self.assertEqual(validate(path)["reasons"], ["SOURCE_IDENTITY_MISMATCH"])

    def test_symlink_input_and_duplicate_json_key_block(self):
        manifest, rows = fixture(self.root)
        path = write(self.root, manifest, rows)
        (self.root / "quotes.json").rename(self.root / "original.json")
        (self.root / "quotes.json").symlink_to(self.root / "original.json")
        self.assertEqual(validate(path)["status"], "BLOCKED")
        path.write_text('{"schema":"x","schema":"y"}')
        self.assertEqual(validate(path)["reasons"], ["DUPLICATE_JSON_KEY"])

    def test_xau_pilot_retains_replay_restrictions(self):
        for timeframe in ("M30", "H1"):
            with self.subTest(timeframe=timeframe):
                manifest, rows = fixture(self.root)
                manifest.update(instrument="XAUUSD", timeframe=timeframe, venue="Monex-Demo",
                                execution_symbol="XAUUSD.m", reference_source="Twelve Data",
                                reference_symbol="XAU/USD")
                path = write(self.root, manifest, rows)
                result = validate(path, expected_identity={"instrument": "XAUUSD",
                                                           "timeframe": "M5"})
                self.assertEqual(result["reasons"], ["PILOT_SCOPE_MISMATCH"])


if __name__ == "__main__":
    unittest.main()
