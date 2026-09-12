# VSignal — R2A Boundary-Leakage Hardening Prompt

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting HEAD:
`98e2c81e0cd5e3221d620b9d52dc4e4b5c4d6dee`

External review found one **critical R2A boundary-integrity bug**.

Do **not** start R2B.
Do **not** train a model.
Do **not** access 2026.

## Critical finding

`research/r2_dataset/collector.py::_build_row()` currently calls:

```python
_reference_entry_and_atr(...)
```

before it computes/checks:

```python
label_expires_at >= DEVELOPMENT_END
```

Therefore a late-2024 row can read:

```text
series[index + 1].open
```

from a 2025 candle before being marked `UNAVAILABLE_BOUNDARY`.

The current boundary row then stores audit values derived from that future
2025 open:

```text
reference_entry
upper_barrier
lower_barrier
barrier_distance
```

This contradicts the frozen R2A contract:

```text
R2A must not use 2025 candles to label late-2024 rows.
```

It also makes current leakage-audit item 23 and the report claim
"No 2025 candle is ever read to resolve a label" too strong.

The current R2A dataset/evidence is therefore **not externally accepted yet**.

---

# Required fix

## 1. Guard before any next-bar read

In `_build_row()`:

1. identify the analysis candle / causal FeatureRow;
2. compute deterministic `label_expires_at` from:
   - analysis candle close;
   - timeframe;
   - frozen horizon;
3. if:

```python
label_expires_at >= DEVELOPMENT_END
```

return immediately as:

```text
direction_class = UNAVAILABLE
resolution = UNAVAILABLE_BOUNDARY
label_available = false
```

**before**:

```text
series[index + 1]
entry_candle.open
_reference_entry_and_atr(...)
resolve_direction(...)
```

is accessed/called.

No 2025 price may be read for this row.

---

## 2. Boundary-row audit contract

For `UNAVAILABLE_BOUNDARY` rows, future-derived audit fields must be absent/null:

```text
reference_entry = null
barrier_distance = null
upper_barrier = null
lower_barrier = null
occurred_at = null
```

`atr14(t)` may be retained only if already available causally from the
analysis FeatureRow.

Do not read candle `t+1`.

---

## 3. Do not change the frozen R2 label protocol

Keep unchanged:

```text
r2-full-market-dataset-v0.1
r2-market-features-v0.1
r2-first-touch-direction-v0.1
r2-chronological-split-v0.1
±1.0 ATR
M15/H1 12 bars
H4 30 bars
LOWER_TIMEFRAME_THEN_UNAVAILABLE
```

This is an implementation/integrity correction, not a new label experiment.

---

# Mandatory regression tests

Add tests that would fail on commit `98e2c81...`.

## A. Boundary guard runs before entry helper

Construct a late-2024 row whose theoretical expiry reaches/crosses
`2025-01-01`.

Monkeypatch:

```python
_reference_entry_and_atr
```

to raise if called.

Call `_build_row(...)`.

Expected:

```text
UNAVAILABLE_BOUNDARY
```

and the patched entry helper is never called.

## B. Boundary audit contains no future entry/barriers

For a boundary-unavailable row assert:

```text
audit.reference_entry is None
audit.upper_barrier is None
audit.lower_barrier is None
audit.barrier_distance is None
audit.occurred_at is None
```

## C. Sentinel 2025 candle test

Create a synthetic late-2024 series with a next candle at/after
`2025-01-01`.

Prove `_build_row()` completes without touching the next candle's `open`.

Expected: `UNAVAILABLE_BOUNDARY`.

## D. Existing strict-boundary tests remain

Preserve:

```text
label_expires_at == DEVELOPMENT_END
-> unavailable
```

and strict `<` eligibility semantics.

---

# Leakage audit correction

Update item 23 so it is supported by actual control flow:

```text
2025 boundary guard executes before any next-bar entry read and before any
future horizon scan.
```

Point to the new regression test.

All 30 leakage items must PASS after the fix.

---

# Real dataset regeneration is mandatory

Because the current 216 `UNAVAILABLE_BOUNDARY` rows can contain audit fields
derived from 2025 next-bar opens, the current canonical row bytes/hash are
contaminated by forbidden future data.

Therefore:

1. regenerate the full real R2A 2022–2024 dataset;
2. regenerate all R2A result artifacts;
3. run a second full build with reversed source-symbol order;
4. verify deterministic equality.

The dataset hash is expected to change.

Do **not** preserve the old hash artificially.

Candidate/class counts may remain the same, but report actual regenerated
values.

---

# Evidence to regenerate

Regenerate:

```text
services/engine/research/r2_dataset/results/
├── R2_DATASET_PROTOCOL.json
├── R2_DATASET_SCHEMA.json
├── R2_DATASET_MANIFEST.json
├── R2_SPLIT_MANIFEST.json
├── R2_CLASS_DISTRIBUTION.json
├── R2_UNAVAILABLE_REASONS.json
├── R2_RECONCILIATION.json
├── R2_LEAKAGE_AUDIT.md
└── R2_DATASET_BUILD_REPORT.md
```

Only R2A evidence may change.

Prior accepted evidence must remain untouched.

---

# Frozen-code/evidence audit

Compare against the original R2A starting accepted-parent SHA:

```text
715d0bc5008de9ffc1b5b7c5ac2544119203de5d
```

Expected no changes under:

```text
services/engine/app/
services/engine/alembic/

services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
services/engine/research/ml_economic_target/results/
```

R2A research code/results/tests/docs may change.

---

# Documentation

Correct any statement that currently claims the old dataset is accepted.

Keep:

```text
R2A = REVIEW_PENDING
R2B = LOCKED
```

After the hardening commit, R2A remains pending external review.

Update documentation with the regenerated dataset hash.

Do not start R2B.

---

# Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Then run the real R2A build twice.

Verify:

```text
source identity exact
30/30 leakage audit PASS
boundary rows contain no 2025-derived audit values
second build deterministic
prior accepted evidence unchanged
production code unchanged
```

No live Binance in CI.

---

# Git

Create a separate hardening commit.

Preferred:

```text
fix: harden R2A 2025 boundary before next-bar read
```

Push to:

```text
origin/main
```

Do not amend `98e2c81...`.
Do not force push.

Verify CI.

---

# Required final report

Return:

# VSignal R2A Boundary Hardening Report

## Status
PASS / FAIL / BLOCKED

## Critical bug
Explain the pre-fix ordering bug:
next-bar entry was read before the 2025 theoretical-expiry boundary check.

## Fix
Confirm the boundary check now executes before any `series[index+1]` /
`reference_entry` access.

## Boundary audit
Confirm boundary-unavailable rows contain no future-derived entry/barrier
audit values.

## Regression tests
List the new tests proving the entry helper / next-bar open cannot be touched.

## Regenerated real dataset
- candidate count
- available/unavailable counts
- class counts
- boundary-unavailable count
- new dataset version/hash

## Hash change
Show old:

`vsignal-r2-dataset-v1:38cd94a2ad85c26dd103b487dafcce2499b2f4f21d9c4237f20887781dfeecac`

and new regenerated hash.

Explain that the change is expected because forbidden 2025-derived audit
values were removed from boundary rows.

## Leakage audit
Expected:
`30/30 PASS`.

Item 23 must explicitly prove:
boundary guard runs before next-bar read and horizon scan.

## 2025
State:

`2025 MODEL PERFORMANCE: UNCONSUMED`

and:

`No 2025 candle value is used in any R2A development row, including audit
metadata for late-2024 boundary-unavailable rows.`

## 2026
`EXTERNAL HOLDOUT: UNTOUCHED`

## Determinism
Second full build equality.

## Prior evidence / production audit
Confirm unchanged.

## Tests
- ruff
- local pytest
- PostgreSQL CI

## Git
- full SHA
- message
- push
- working tree

## CI
Exact result.

## Scope
`Did you train any R2 model?` -> No.
`Did you begin R2B?` -> No.
`Did you use any 2025 candle value in regenerated R2A rows?` -> No.
`Did you access 2026?` -> No.

End exactly:

`R2A boundary hardening is ready for external review. The regenerated dataset no longer reads or records 2025 candle values for late-2024 boundary rows, no R2 model has been trained, and R2B remains locked.`
