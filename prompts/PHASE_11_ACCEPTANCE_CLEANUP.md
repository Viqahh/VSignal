# VSignal — Phase 11 Acceptance Cleanup Prompt

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting HEAD:
`a8d8a240ca6a5fc205aeaf86a3dd2b182a081e68`

Phase 11 has passed external leakage/schema review.

Do **not** start Phase 12 yet.

This task is a **small acceptance-cleanup commit only**.

## External review findings

Phase 11 is accepted, with two documentation/contract cleanups required:

1. The PostgreSQL CI total in the report/docs is stale.
   Actual GitHub Actions result for commit `a8d8a240...` is:

```text
946 passed
```

   not `944`.

   The Phase 8 test subtotal should be `69` where totals are being derived
   from the two post-acceptance leakage-audit regression tests.

2. Clarify the future model-input contract.

The frozen model input for Phase 12 is:

```text
26 MODEL_FEATURE_COLUMNS_V0_1
+
3 categorical context fields:
symbol
timeframe
side
```

The three categorical context fields are known at prediction time.

They are **not** to be discarded merely because they live in `identity`
instead of `features`.

Categorical encoding belongs to Phase 12 and must be fit on TRAIN data only.

---

# Required changes

## 1. Correct test-count documentation

Update all relevant documentation that currently states:

```text
944 tests
```

to the actual PostgreSQL CI result:

```text
946 tests
```

Where Phase-level totals are enumerated, use the corrected Phase 8 subtotal:

```text
Phase 8 = 69 tests
```

Do not change real tests merely to match documentation.

Do not modify CI behavior.

---

## 2. Clarify the model-input contract

Update:

```text
docs/ML_DATASET_SPEC.md
docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md
```

and any directly related Phase 11 docs so the contract is explicit:

```text
Phase 12 model input consists of:

A. 26 numeric/boolean causal feature fields
   from MODEL_FEATURE_COLUMNS_V0_1

B. 3 categorical causal context fields:
   symbol
   timeframe
   side
```

Clarify:

- only the 26 fields live in `row.features`;
- categorical context lives in row identity;
- both are valid model inputs;
- no future/audit/label field may enter X;
- categorical encoders are fit on TRAIN only in Phase 12;
- Phase 11 itself performs no encoding.

Do not change the dataset schema version or dataset hash for this clarification.

---

## 3. Make the loader contract unambiguous

Add the smallest clear API/helper necessary so Phase 12 cannot accidentally
drop `symbol`, `timeframe`, and `side`.

Preferred approach:

```python
load_labeled_model_rows(...)
```

or equivalent, returning an explicit structure like:

```text
numeric_features
categorical_context
label
row
```

Requirements:

- numeric/boolean features must still come from exactly
  `MODEL_FEATURE_COLUMNS_V0_1`;
- categorical context must be exactly:
  `symbol`, `timeframe`, `side`;
- no audit/future field may be included;
- preserve chronological ordering;
- preserve fold eligibility/purging;
- preserve holdout rejection.

Do not remove the existing loader unless necessary.

Do not add pandas/NumPy/scikit-learn/XGBoost yet.

---

## 4. Tests

Add focused tests proving:

```text
model numeric feature keys
==
MODEL_FEATURE_COLUMNS_V0_1

categorical context keys
==
{"symbol", "timeframe", "side"}

future/audit/label fields
not present in either model-input component
```

Also verify:

- fold eligibility unchanged;
- 2026 holdout row still rejected;
- no Phase 11 dataset artifact changes;
- dataset hash remains exactly:

vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78

---

## 5. Phase status

After cleanup succeeds, update:

```text
Phase 11 = DONE / ACCEPTED
Phase 12 = LOCKED / NEXT
```

Keep:

```text
Phase 9 = DEFERRED
Phase 10 = DEFERRED
2026 holdout = UNTOUCHED
```

Do not mark Phase 12 ACTIVE yet.

---

# Strict scope

Do NOT:

- rebuild the real ML dataset;
- change `ML_DATASET_SCHEMA.json`;
- change `ML_DATASET_MANIFEST.json`;
- change `SPLIT_MANIFEST.json`;
- change `LABEL_DISTRIBUTION.json`;
- change dataset version/hash;
- access 2026 data;
- train Logistic Regression;
- install scikit-learn;
- install XGBoost;
- choose thresholds;
- begin Phase 12;
- modify Phase 3/4/5/7 production behavior;
- modify Phase 8 or R1 evidence.

Expected new dependency:

```text
None
```

---

# Frozen evidence audit

Before commit, verify that these accepted evidence artifacts are unchanged:

```text
services/engine/research/ml_dataset/results/ML_DATASET_SCHEMA.json
services/engine/research/ml_dataset/results/ML_DATASET_MANIFEST.json
services/engine/research/ml_dataset/results/SPLIT_MANIFEST.json
services/engine/research/ml_dataset/results/LABEL_DISTRIBUTION.json
services/engine/research/ml_dataset/results/RECONCILIATION.json
services/engine/research/ml_dataset/results/LEAKAGE_AUDIT.md
services/engine/research/ml_dataset/results/DATASET_BUILD_REPORT.md
```

Also verify no production drift under:

```text
services/engine/app/
services/engine/alembic/
services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
```

---

# Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

With PostgreSQL, all tests must remain green.

Do not run the long real Phase 11 dataset build unless a test explicitly
requires it; this cleanup must not regenerate evidence.

---

# Git

Create a separate cleanup commit.

Preferred message:

```text
docs: finalize VSignal phase 11 acceptance
```

Push to:

```text
origin/main
```

Do not amend `a8d8a240...`.
Do not force push.

Verify CI.

---

# Final report

Return:

# VSignal Phase 11 Acceptance Cleanup Report

## Status
PASS / FAIL

## Test-count correction
Show old and corrected counts.

## Model-input contract
Confirm:
- 26 numeric/boolean features
- symbol/timeframe/side categorical context
- TRAIN-only encoding in Phase 12

## Loader/API clarification
Describe the exact helper/return contract.

## Dataset evidence
Confirm all Phase 11 result artifacts unchanged.

## Dataset hash
Must remain:

`vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`

## 2026 holdout
Expected: untouched.

## Tests
- ruff
- pytest
- PostgreSQL CI total

## Dependencies
Expected: None.

## Phase state
Expected:

```text
Phase 11 = DONE / ACCEPTED
Phase 12 = LOCKED / NEXT
Phase 9/10 = DEFERRED
```

## Git
- full SHA
- message
- push
- working tree

## CI
Exact result.

## Scope

`Did you rebuild/change the Phase 11 dataset?`
Expected: `No.`

`Did you train any ML model?`
Expected: `No.`

`Did you access 2026?`
Expected: `No.`

`Did you begin Phase 12?`
Expected: `No.`

End exactly:

`Phase 11 acceptance cleanup is complete. Dataset evidence is unchanged, Phase 11 is accepted, and Phase 12 remains locked pending external kickoff.`
