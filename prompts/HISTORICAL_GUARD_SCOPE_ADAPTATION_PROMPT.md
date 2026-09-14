# VSignal — Historical Research Guard Scope Adaptation
## Allow New Product Packages Without Weakening Frozen Legacy Production Checks

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting HEAD:
`9b45a57ce2ec303bf3c925c32cdd8408671f1321`

Context:
A1A implementation is already committed at the starting HEAD.

CI run:
`34821096044`

Current CI state:
- web = PASS
- ruff = PASS
- engine pytest = FAIL
- 11 tests fail because historical research "production unchanged" guards
  diff the entire `services/engine/app` tree and therefore treat the newly
  authorized `services/engine/app/explanations/` product package as a
  historical research-integrity violation.

This is a structural compatibility fix for historical guards.

Do NOT modify A1A implementation logic in this task unless a separate,
independent test failure appears after the guard fix.

Do NOT regenerate accepted research evidence.
Do NOT change any historical research result/disposition.
Do NOT update any historical baseline SHA.
Do NOT access 2025 model performance.
Do NOT access 2026.
Do NOT start A1B.

---

# 1. External-review authorization

You are explicitly authorized to modify the historical guard/test code listed
below only to narrow the meaning of "production unchanged" from the entire
future `app/` namespace to the frozen legacy production surface that existed
when those research protocols were executed.

The scientific invariant that remains protected is:

```text
The production engines and infrastructure that the accepted research depended
on remain byte-for-byte unchanged relative to each phase's frozen baseline.
```

The invariant is NOT:

```text
No new production package may ever be added after research acceptance.
```

---

# 2. Files authorized for this compatibility fix

Review and, if necessary, edit exactly these guard locations:

```text
services/engine/tests/baseline_diagnosis/test_no_production_change.py
services/engine/tests/ml_dataset/test_no_production_change.py
services/engine/research/ml_model/verify.py
services/engine/research/ml_economic_target/verify.py
services/engine/research/r2_dataset/leakage.py
services/engine/research/r2_model/verify.py
```

Do not edit accepted result artifacts under any `results/` directory.

Do not edit model/data/research methodology code unrelated to the path guard.

---

# 3. Do NOT move baseline SHAs

Every historical starting SHA must remain exactly unchanged.

Examples include:

```text
a6382c16cd06b774bffed1e06beaa08b77bbd8b1
0fb40e4c14ad156c9e27caa885deed12b1dab005
1978a2f4518118db2ab987f393870d174486c072
98da38317bac1147b4c8da206c2a024b9001b52f
715d0bc5008de9ffc1b5b7c5ac2544119203de5d
0226a2225bfb4e2a313ba83881ecb78b27029d10
```

Do not "fix" CI by rebasing these guards onto the A1A commit.

---

# 4. Freeze the legacy production surface explicitly

Replace broad guards equivalent to:

```python
_PRODUCTION_PATHS = (
    "services/engine/app",
    "services/engine/alembic",
)
```

with an explicit frozen legacy surface equivalent to:

```python
_FROZEN_LEGACY_PRODUCTION_PATHS = (
    "services/engine/app/__init__.py",
    "services/engine/app/api",
    "services/engine/app/backtest",
    "services/engine/app/config.py",
    "services/engine/app/features",
    "services/engine/app/main.py",
    "services/engine/app/market_data",
    "services/engine/app/persistence",
    "services/engine/app/risk",
    "services/engine/app/signals",
    "services/engine/alembic",
)
```

This list reflects the legacy production surface that existed at the earliest
accepted Phase 8 baseline and remained frozen through the predictive research
program.

Before editing, verify these paths against the relevant historical commits.

If any listed path did not exist at a specific historical baseline, use the
correct historical set for that guard rather than inventing a diff target.

Do not narrow the guard merely to the modules that one research phase imported.
Protect the full legacy production surface that existed at that phase.

---

# 5. New product packages are intentionally outside historical guards

A newly authorized top-level product package such as:

```text
services/engine/app/explanations/
```

must not make historical research guards fail merely because it did not exist
at the old baseline.

The same principle should naturally allow future separately reviewed product
packages added beside the frozen legacy modules.

Do not hardcode an exclusion only for `app/explanations`.

Prefer the explicit allowlist of frozen historical paths.

---

# 6. Preserve Alembic protection

`services/engine/alembic` remains protected exactly as before.

Do not remove it from the historical guard.

No DB migration is part of A1A.

---

# 7. Guard semantics / wording

Where practical, rename internal constants or runtime evidence wording from
ambiguous:

```text
production code unchanged
```

to precise wording such as:

```text
frozen legacy production surface unchanged
```

Do not rewrite committed historical evidence artifacts just to update wording.

---

# 8. Mandatory regression tests

Add focused coverage proving both sides of the new rule.

At minimum prove:

### A. Legacy surface remains protected

A modification/addition under a frozen legacy path such as:

```text
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/alembic/
```

is still detected as a non-empty historical diff / failure.

### B. New sibling product package does not invalidate old research

The existence of:

```text
services/engine/app/explanations/
```

does not by itself fail the historical frozen-production guard.

### C. Historical baseline SHAs unchanged

Add an assertion or review check ensuring starting SHAs are not moved as part of
this compatibility patch.

### D. Accepted evidence untouched

Verify no files under:

```text
services/engine/research/*/results/
```

changed.

---

# 9. Important R2A/R2B behavior

R2A's leakage item currently reports the new package as:

```text
Production code unchanged = FAIL
```

causing several integration tests to cascade into `R2A = BLOCKED`.

After the guard adaptation:

- the same accepted R2A build/test fixture must pass again;
- item count must remain unchanged;
- the guard must still fail if any frozen legacy production path changed;
- do not regenerate or overwrite accepted R2A evidence.

Likewise Phase 12A, Phase 12R, and R2B verifier semantics must remain otherwise
unchanged.

---

# 10. A1A implementation scope remains frozen for this task

Do not use this compatibility fix as an excuse to change:

```text
services/engine/app/explanations/
```

unless a separate real defect is revealed after CI is restored.

A1A remains:

```text
REVIEW_PENDING
```

A1B remains locked.

---

# 11. Validation

After the patch, run from `services/engine`:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Previous committed CI result:

```text
11 failed
1242 passed
33 warnings
```

All 11 failures traced to the broad historical production-tree guards.

Investigate any remaining failure independently.
Do not simply loosen another guard.

Also run targeted tests for:

```text
baseline_diagnosis no-production-change guard
ml_dataset no-production-change guard
ml_model verifier
ml_economic_target verifier
r2_dataset leakage/build integration
r2_model verifier
A1A explanation tests
```

---

# 12. Scope audit

Expected changes for this compatibility commit:

```text
the six authorized historical guard/verifier files
focused tests/documentation for the compatibility decision
```

Potential docs:

```text
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
CURRENT_PHASE.md
```

only if needed.

Expected unchanged:

```text
services/engine/research/*/results/
services/engine/alembic/
apps/web/
services/engine/app/explanations/
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/persistence/
services/engine/app/backtest/
```

No research evidence regeneration.

---

# 13. Git

Create a separate commit on top of A1A.

Preferred message:

```text
test: scope historical production guards to frozen legacy surface
```

Do not amend A1A.
Do not force push.

Push to:

```text
origin/main
```

Verify CI.

---

# 14. Required final report

Return:

# VSignal Historical Research Guard Compatibility Report

## Status
PASS / FAIL

## Root cause
Explain why legitimate `app/explanations/` additions tripped historical
whole-tree production guards.

## Guard semantics
Explain the new explicit frozen legacy production surface.

## Baseline SHAs
List every historical SHA involved and confirm none changed.

## Frozen paths
List the exact paths still protected.

## New product-package behavior
Confirm `app/explanations/` no longer invalidates prior research by existence
alone.

## Legacy mutation test
Confirm a mutation under a frozen legacy path still fails the guard.

## Accepted evidence
Confirm no `results/` artifact changed or was regenerated.

## A1A
Confirm A1A code was not changed by this compatibility task unless a separately
documented real defect was found.

## Tests
Report:
- targeted historical guard tests
- A1A focused tests
- full engine pytest
- ruff
- PostgreSQL CI

## Git
- full SHA
- commit message
- push
- working tree

## CI
Exact workflow run/result.

## Project state
Keep:

```text
A0 = DONE / ACCEPTED
A1 = ACTIVE
A1A = REVIEW_PENDING
A1B = LOCKED
```

Research state unchanged:

```text
R2B = DONE / ACCEPTED
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

End exactly:

`Historical research guards now protect the frozen legacy production surface without blocking separately reviewed product-track packages; accepted research evidence and baseline SHAs remain unchanged, and A1A remains review-pending.`
