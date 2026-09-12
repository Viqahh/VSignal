# VSignal — R2A Acceptance Cleanup Prompt

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting HEAD:
`7d0ae94d1b003de23b93e9ce93804aa066047f5c`

External review has now accepted the hardened R2A dataset.

Accepted R2A dataset:

```text
dataset protocol:
r2-full-market-dataset-v0.1

feature schema:
r2-market-features-v0.1

label:
r2-first-touch-direction-v0.1

split:
r2-chronological-split-v0.1

dataset:
vsignal-r2-dataset-v1:
4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c
```

External-review verdict:

```text
R2A = DONE / ACCEPTED
R2B = NEXT / LOCKED pending explicit kickoff

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

This task is **documentation/acceptance cleanup only**.

Do **not** rebuild R2A.
Do **not** train any R2 model.
Do **not** begin R2B.
Do **not** compute/use 2025 model performance.
Do **not** access 2026.

---

# 1. Required phase-state cleanup

Update the project state consistently to:

```text
Phase 11  = DONE / ACCEPTED

Phase 12A = DONE / ACCEPTED
            NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12R = DONE / ACCEPTED
            NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12B = LOCKED / DO NOT RUN

R2A       = DONE / ACCEPTED

R2B       = NEXT / LOCKED
            pending explicit external kickoff

Phase 13+ = LOCKED / FUTURE

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

R2B must **not** be marked ACTIVE.

---

# 2. Freeze the accepted R2A dataset identity

Record the accepted R2A dataset hash everywhere relevant:

```text
vsignal-r2-dataset-v1:
4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c
```

This is the hardened dataset generated after the 2025 boundary-integrity fix.

Make clear that the earlier hash:

```text
vsignal-r2-dataset-v1:
38cd94a2ad85c26dd103b487dafcce2499b2f4f21d9c4237f20887781dfeecac
```

is **superseded / not accepted** because late-2024
`UNAVAILABLE_BOUNDARY` rows could contain audit values derived from a 2025
next-bar open before the hardening fix.

Do not delete historical documentation of the old hash if it is useful for
audit history; clearly label it as pre-fix / superseded.

---

# 3. Accepted R2A empirical facts

Keep these frozen accepted counts:

```text
candidate opportunities = 549840
label available         = 545937
unavailable             = 3903

BUY      = 259532
SELL     = 267327
NO_TRADE = 19078

UNAVAILABLE_BOUNDARY = 216
```

Accepted walk-forward counts:

```text
WF1 train      = 181128
WF1 validation = 180933

WF2 train      = 362277
WF2 validation = 183444
```

Do not recompute or alter them.

---

# 4. Accepted R2A methodological contract

Document R2A as accepted with these frozen principles:

```text
candidate universe:
every eligible closed feature-ready candle in 2022–2024

Phase 4 gating:
none

Phase 5 gating:
none

model input:
23 causal market-state features
+
symbol
timeframe

excluded from X:
side
raw_score
technical_score
signal_strength
all future/audit/label fields

label reference:
next-bar open

direction barriers:
entry ± 1.0 × ATR14(t)

horizon:
M15 -> 12 bars
H1  -> 12 bars
H4  -> 30 bars

labels:
BUY
SELL
NO_TRADE
UNAVAILABLE

ambiguity:
lower timeframe first;
unresolved -> UNAVAILABLE;
never SL-first direction assignment

2023 incident segmentation:
preserved

2025 boundary:
guard before any next-bar read

2026:
untouched
```

Do not change any of these contracts in this cleanup.

---

# 5. Important 2025 wording

Use precise research-integrity wording.

Correct:

```text
2025 MODEL PERFORMANCE = UNCONSUMED
```

Also state:

```text
No 2025 candle value enters any accepted R2A development
feature/label/audit row.

No 2025 target statistics, model predictions, model metrics,
threshold selection, filter-policy selection, or model selection
have been computed or used.
```

Do **not** make the broader claim that the source file itself can never be
parsed in any integrity/fold-filtering workflow.

For R2A specifically, the accepted hardened row generator must not use any
2025 candle value for late-2024 rows.

---

# 6. Leakage status

Document the final accepted R2A leakage result:

```text
30 / 30 PASS
0 FAIL
0 critical FAIL
```

Especially preserve the corrected item 23:

```text
the theoretical-expiry 2025 boundary guard executes before:
- series[index + 1]
- reference_entry
- entry-derived barriers
- future horizon scan
```

And:

```text
all 216 UNAVAILABLE_BOUNDARY rows contain null:
reference_entry
upper_barrier
lower_barrier
barrier_distance
occurred_at
```

Do not alter the accepted leakage evidence artifact.

---

# 7. Evidence immutability

Do not modify anything under:

```text
services/engine/research/r2_dataset/results/
```

The current R2A result artifacts are now accepted evidence.

Also preserve all prior accepted evidence under:

```text
services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
services/engine/research/ml_economic_target/results/
```

No evidence regeneration.

---

# 8. Production immutability

Expected no changes under:

```text
services/engine/app/
services/engine/alembic/
```

This should be a documentation-only acceptance cleanup.

Do not change R2A collector/resolver/schema/tests unless strictly necessary to
fix a documentation-status test.

Preferred outcome:

```text
no research-code changes
no test changes
```

---

# 9. Documentation to update

At minimum review and update:

```text
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/R2_CANDIDATE_UNIVERSE_SPEC.md
docs/TESTING_STRATEGY.md
```

Make the accepted state explicit:

```text
R2A = DONE / ACCEPTED
R2B = NEXT / LOCKED
```

Add a concise acceptance decision entry if the decisions log uses this pattern.

Do not define the R2B model protocol in this cleanup.

---

# 10. R2B wording

R2B may be described only at a high level:

```text
NEXT:
R2B predictive-model development over the accepted R2A full-market dataset
```

Do **not** decide yet:

```text
model family
multiclass vs decomposition
loss/objective
class weighting
probability thresholds
trade mapping
economic gate
hyperparameter grid
```

Those belong to a separate externally reviewed R2B prompt.

---

# 11. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Expected local count if no tests changed:

```text
1029 passed
89 skipped
```

Expected PostgreSQL CI total if no tests changed:

```text
1118 passed
```

Do not modify tests merely to force a count.

---

# 12. Frozen-code / evidence audit

Compare against starting HEAD:

```text
7d0ae94d1b003de23b93e9ce93804aa066047f5c
```

Expected empty diff under:

```text
services/engine/app/
services/engine/alembic/

services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
services/engine/research/ml_economic_target/results/
services/engine/research/r2_dataset/results/
```

Prefer also no diff under:

```text
services/engine/research/r2_dataset/*.py
services/engine/tests/r2_dataset/
```

---

# 13. Git

Create a separate acceptance-cleanup commit.

Preferred message:

```text
docs: accept VSignal R2A full-market dataset
```

Push to:

```text
origin/main
```

Do not amend `7d0ae94...`.
Do not force push.

Verify CI.

---

# 14. Required final report

Return:

# VSignal R2A Acceptance Cleanup Report

## Status
PASS / FAIL

## Phase state
Confirm:

```text
R2A = DONE / ACCEPTED
R2B = NEXT / LOCKED
Phase 12B = LOCKED / DO NOT RUN
2025 model performance = UNCONSUMED
2026 external holdout = UNTOUCHED
```

## Accepted dataset
Confirm:

```text
vsignal-r2-dataset-v1:
4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c
```

Also confirm the old `38cd94...` hash is explicitly superseded / not accepted.

## Accepted counts
Show:
- candidate opportunities
- available/unavailable
- BUY/SELL/NO_TRADE
- boundary-unavailable
- WF1/WF2 counts

## Accepted contract
Confirm:
- Phase 4 does not gate inclusion
- Phase 5 does not gate inclusion
- 23 + symbol/timeframe model-input contract
- ±1 ATR next-bar-open first-touch label
- lower-TF-then-UNAVAILABLE ambiguity
- 2025 boundary before next-bar read

## 2025
State:

`2025 MODEL PERFORMANCE: UNCONSUMED`

Confirm no 2025 candle value exists in accepted R2A development
feature/label/audit rows.

## 2026
State:

`EXTERNAL HOLDOUT: UNTOUCHED`

## Leakage
Confirm:

```text
30/30 PASS
0 FAIL
0 critical FAIL
```

## Evidence integrity
Confirm no accepted evidence artifact changed.

## Production audit
Confirm no app/Alembic drift.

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
Exact GitHub Actions result.

## Scope

`Did you rebuild/change the accepted R2A dataset?`
Expected: `No.`

`Did you train any R2 model?`
Expected: `No.`

`Did you compute/use 2025 model performance?`
Expected: `No.`

`Did you access 2026?`
Expected: `No.`

`Did you begin R2B?`
Expected: `No.`

End exactly:

`R2A acceptance cleanup is complete. The hardened full-market dataset is accepted and frozen, R2B is next but remains locked pending explicit external kickoff, 2025 model-performance remains unconsumed, and the 2026 external holdout remains untouched.`
