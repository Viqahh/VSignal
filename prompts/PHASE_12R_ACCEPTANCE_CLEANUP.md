# VSignal — Phase 12R Acceptance Cleanup Prompt

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting HEAD:
`6e9ea30e3cab1f6dcfbf215a59430fe229652987`

Phase 12R has passed external review and is accepted as a valid negative research result:

```text
Phase 12R disposition = NOT_SUPPORTED_FOR_INTERNAL_TEST
```

This task is a **small acceptance-cleanup commit only**.

Do **not** start R2 yet.
Do **not** start Phase 12B.
Do **not** inspect 2025 model performance.
Do **not** access 2026.

---

# 1. External review corrections

External review found three documentation wording issues that do **not** change
the Phase 12R evidence, model selection, gate, or disposition.

## Correction A — naive comparator wording

Current documentation says both winning configs beat the naive comparator MAE in
both folds.

That is not strictly correct.

Actual accepted Phase 12R evidence:

```text
RIDGE_A_0_1
WF1 MAE = 0.8338676984627009
WF2 MAE = 0.8235720496501854

naive
WF1 MAE = 0.84532408593366
WF2 MAE = 0.8224822601376502
```

Therefore:

```text
Ridge beats naive MAE in WF1,
but is slightly worse than naive in WF2.
```

For XGBoost Regression:

```text
XGBR_D3_LR005
WF1 MAE = 0.8025224778221743
WF2 MAE = 0.8216786019523423
```

Therefore:

```text
XGBoost Regression beats naive MAE in both folds.
```

Fix all wording that incorrectly states both winners beat naive in both folds.

Do not alter any evidence JSON.

---

## Correction B — 2025 wording

Some docs still say:

```text
2025/2026 not accessed
```

or equivalent absolute wording.

That is too broad.

The frozen Phase 11 dataset file may be parsed for integrity/fold filtering.

The correct research-integrity wording is:

```text
2025 MODEL PERFORMANCE = UNCONSUMED

No 2025 target statistics, model predictions, regression/classification
metrics, economic metrics, threshold/filter-policy selection, or model
selection were computed or used.

The frozen dataset file may be parsed only for integrity / fold filtering.
```

For 2026, the stronger wording remains valid:

```text
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

Fix this wording consistently in:

```text
CURRENT_PHASE.md
README.md
docs/ML_ECONOMIC_TARGET_RESEARCH.md
docs/ROADMAP.md
docs/DECISIONS.md
```

and any other directly related Phase 12R documentation.

Do not change the underlying guards or evidence.

---

## Correction C — old-negative explanation

Current documentation includes wording suggesting old TP1-negative rows may
still be positive due to:

```text
TP2/TP3/partial paths and stop slippage
```

That explanation is not supported by the accepted evidence.

Accepted Phase 12R target-alignment evidence says:

```text
WIN:
positive_net_r_rate ≈ 99.676%

LOSS:
positive_net_r_rate = 0%

EXPIRED:
positive_net_r_rate ≈ 39.581%
```

Therefore, the defensible explanation is:

```text
A substantial share of TP1-negative rows are still BASE-net-positive because
EXPIRED outcomes can finish with positive net R even though TP1 was not hit.
LOSS outcomes do not show positive net R in the accepted development sample.
```

Replace unsupported TP2/TP3/stop-slippage speculation with this evidence-based
wording.

Do not infer additional path explanations.

---

# 2. Phase status

After cleanup succeeds, update project state to:

```text
Phase 11  = DONE / ACCEPTED

Phase 12A = DONE / ACCEPTED
            NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12R = DONE / ACCEPTED
            NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12B = LOCKED / DO NOT RUN

R2 Candidate Universe Redesign = NEXT / LOCKED pending external kickoff

Phase 13+ = LOCKED / FUTURE

Phase 9  = DEFERRED
Phase 10 = DEFERRED

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

Do not mark R2 ACTIVE yet.

---

# 3. Evidence must remain unchanged

Do not modify any Phase 12R accepted result artifact:

```text
services/engine/research/ml_economic_target/results/
```

Specifically all of:

```text
ECONOMIC_TARGET_PROTOCOL.json
TARGET_DISTRIBUTION.json
TARGET_ALIGNMENT_DIAGNOSIS.json
REGRESSION_RESULTS.json
HYPERPARAMETER_SELECTION.json
FILTER_POLICY_RESULTS.json
MODEL_FAMILY_SELECTION.json
PREFERRED_ECONOMIC_MODEL_SPEC.json
LEAKAGE_AUDIT.md
DEVELOPMENT_REPORT.md
```

remain byte-identical.

Do not rerun or rewrite the real Phase 12R experiment.

---

# 4. Frozen-code / prior-evidence scope

Expected no change under:

```text
services/engine/app/
services/engine/alembic/

services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
services/engine/research/ml_economic_target/results/
```

This cleanup should normally touch documentation only, plus optional tiny
documentation-focused tests if genuinely necessary.

Do not modify research selection/model code.

---

# 5. Leakage-audit wording

Current Phase 12R leakage audit contains:

```text
28 PASS
1 NOT_APPLICABLE (calibration)
```

Do not describe that as literal `29/29 PASS`.

Preferred wording:

```text
Phase 12R leakage audit:
- 28 PASS
- 1 NOT_APPLICABLE (probability calibration does not apply to regression)
- 0 FAIL
- 0 critical FAIL
```

Update documentation summaries accordingly.

Do not alter the accepted `LEAKAGE_AUDIT.md` evidence file itself.

---

# 6. Test-count wording

Keep the actual accepted CI result:

```text
1058 passed
33 warnings
```

Do not change tests merely to preserve a round number.

If this cleanup adds no tests, current total should remain unchanged.

If you add a focused documentation-status test, report the new actual count
honestly.

---

# 7. R2 next-step wording

Record only the external review direction:

```text
NEXT RESEARCH DIRECTION:
R2 — Candidate Universe Redesign
```

Purpose:

```text
move beyond meta-labeling/filtering of trend-baseline-v0.1 candidates and
design an independent full-market prediction candidate universe
```

But do not define or implement the R2 protocol in this cleanup.

Do not decide:
- labels;
- horizons;
- model family;
- direction encoding;
- class construction;
- sampling;
- target;
- dataset version.

Those belong to a separate externally reviewed R2 prompt.

---

# 8. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

With PostgreSQL and ML extras, preserve all existing tests.

No real research run is required.

No live Binance.

---

# 9. Git

After:

```text
documentation corrections complete
Phase 12R marked DONE / ACCEPTED
Phase 12B still locked
R2 NEXT but not ACTIVE
all accepted evidence byte-identical
production diff empty
tests green
```

create a separate cleanup commit.

Preferred message:

```text
docs: finalize VSignal phase 12R acceptance
```

Push to:

```text
origin/main
```

Do not amend `6e9ea30...`.
Do not force push.

Verify CI.

---

# 10. Required final report

Return:

# VSignal Phase 12R Acceptance Cleanup Report

## Status
PASS / FAIL

## Documentation corrections

### Naive comparator
Confirm:

```text
Ridge:
- beats naive MAE in WF1
- slightly worse than naive MAE in WF2

XGBoost Regression:
- beats naive MAE in both folds
```

### 2025 wording
Confirm:

```text
2025 MODEL PERFORMANCE = UNCONSUMED
```

and disclose that the frozen dataset file may be parsed only for
integrity/fold filtering.

### Target-alignment explanation
Confirm old-negative positive-net-R rows are explained only by accepted
evidence:

```text
LOSS positive-net-R rate = 0
EXPIRED positive-net-R rate ≈ 39.58%
```

No unsupported TP2/TP3/slippage explanation remains.

## Leakage wording
Confirm:

```text
28 PASS
1 NOT_APPLICABLE
0 FAIL
0 critical FAIL
```

## Phase state
Confirm:

```text
Phase 12A = DONE / ACCEPTED
Phase 12R = DONE / ACCEPTED
Phase 12B = LOCKED
R2 = NEXT / LOCKED
2025 model performance = UNCONSUMED
2026 external holdout = UNTOUCHED
```

## Evidence integrity
Confirm Phase 12R result artifacts are byte-identical and no prior accepted
evidence changed.

## Frozen-code audit
Confirm no production/Alembic drift.

## Tests
- ruff
- local pytest
- PostgreSQL CI

## Git
- full SHA
- message
- working tree
- push

## CI
Exact GitHub Actions result.

## Scope

`Did you rerun/change the Phase 12R experiment?`
Expected: `No.`

`Did you compute/use 2025 model performance?`
Expected: `No.`

`Did you access 2026?`
Expected: `No.`

`Did you begin Phase 12B?`
Expected: `No.`

`Did you begin R2?`
Expected: `No.`

End exactly:

`Phase 12R acceptance cleanup is complete. Phase 12R is accepted as a valid NOT_SUPPORTED_FOR_INTERNAL_TEST result, Phase 12B remains locked, and R2 remains locked pending external kickoff.`
