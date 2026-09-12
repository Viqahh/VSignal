# VSignal — R2B Predicted-Side Concentration Hardening + Acceptance Cleanup

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting HEAD:
`8980ac3516fc64ea58b7a6e9085e91a5b542e223`

External review accepts the substantive R2B negative result:

```text
R2B_DEVELOPMENT_DISPOSITION =
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
```

The preferred frozen result remains:

```text
XGBOOST_MULTICLASS
R2_XGB_D3_LR005
TOP_10
```

with:

```text
WF1 selected = 18388
WF1 directional hit rate ≈ 0.5051
WF1 Wilson 95% lower bound ≈ 0.4978

WF2 selected = 14956
WF2 directional hit rate ≈ 0.5138
WF2 Wilson 95% lower bound ≈ 0.5058
```

Gate remains:

```text
A PASS
B PASS
C FAIL
D PASS
E PASS
F PASS
```

Therefore:

```text
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
```

This task fixes one non-blocking protocol-compliance omission found in
external review, then finalizes R2B acceptance.

Do not change the model grid, policy grid, feature schema, label, accepted
R2A dataset, or gate.

Do not open 2025.
Do not access 2026.
Do not begin R2C.
Do not tune another model.

---

# 1. External-review finding

The R2B prompt required concentration diagnostics for the preferred selected
validation subsets by:

```text
symbol
timeframe
predicted BUY/SELL
```

with warnings when:

```text
>70% one symbol
>85% one timeframe
>70% one predicted direction
```

The current action-policy evidence already records predicted-side counts:

```text
WF1:
predicted BUY  = 6938
predicted SELL = 11450
selected       = 18388

WF2:
predicted BUY  = 5573
predicted SELL = 9383
selected       = 14956
```

Therefore the preferred predicted-side shares are approximately:

```text
WF1 BUY  ≈ 37.73%
WF1 SELL ≈ 62.27%

WF2 BUY  ≈ 37.26%
WF2 SELL ≈ 62.74%
```

So the >70% predicted-direction warning should not fire.

However, `build_concentration_report()` currently computes only
`by_symbol` and `by_timeframe`. It imports/stores
`CONCENTRATION_WARN_SIDE = 0.70`, but does not actually compute
predicted-side shares or apply that threshold.

This omission does not change the negative R2B disposition, but it must be
fixed before R2B is marked DONE / ACCEPTED.

---

# 2. Required correction

Update R2B concentration diagnostics so the preferred-model concentration
evidence explicitly contains:

```text
by_symbol
by_timeframe
by_predicted_side
warnings
```

`by_predicted_side` must be derived from the frozen preferred validation
predictions / selected metrics, not from true labels.

Expected preferred TOP_10 counts must reconcile exactly to:

```text
WF1 BUY=6938, SELL=11450, total=18388
WF2 BUY=5573, SELL=9383, total=14956
```

Apply:

```text
CONCENTRATION_WARN_SIDE = 0.70
```

and warn only if a predicted side has share strictly greater than 0.70.

For the accepted preferred result, expected:

```text
predicted-side concentration warnings = none
```

Do not alter selection or gate logic.

---

# 3. Recommended implementation shape

Prefer reusing the already-computed preferred fold policy metrics, which
contain:

```text
predicted_BUY_count
predicted_SELL_count
selected_count
by_predicted_side
```

A clean approach is to extend `build_concentration_report(...)` so it accepts
the preferred fold-policy results or an explicit predicted-side count mapping,
then computes:

```python
by_predicted_side = {
    "BUY": predicted_BUY_count / selected_count,
    "SELL": predicted_SELL_count / selected_count,
}
```

and applies the frozen threshold.

No new research choice is introduced.

---

# 4. Mandatory regression tests

Add focused tests that would fail on `8980ac3516...`.

## A. Predicted-side shares emitted

For BUY=30, SELL=70, total=100, expect 0.30 / 0.70.

## B. Strict warning boundary

Exactly SELL share == 0.70 must NOT warn because the protocol says `> 70%`.

## C. Above-threshold warning

SELL share = 0.71 must warn.

## D. Real-count reconciliation

Regenerated evidence must show exactly:

```text
WF1 6938 + 11450 = 18388
WF2 5573 + 9383 = 14956
```

---

# 5. Evidence regeneration

Regenerate R2B evidence after the fix.

Expected research results remain unchanged:

```text
BEST_R2_LR_CONFIG = R2_LR_C_10
BEST_R2_XGB_CONFIG = R2_XGB_D3_LR005

BEST_R2_LR_POLICY = TOP_10
BEST_R2_XGB_POLICY = TOP_10

PREFERRED =
XGBOOST_MULTICLASS / R2_XGB_D3_LR005 / TOP_10

DISPOSITION =
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
```

Do not rewrite accepted R2A evidence.

---

# 6. Real-run verification

Run the real R2B development after the diagnostic fix.

Verify unchanged:

```text
preferred model/config/policy
TRAIN-derived cutoffs
selected counts
hit rates
Wilson bounds
gate
disposition
```

and verify the predicted-side shares exactly.

Keep the existing reproducibility check enabled if the normal report command
already runs it.

---

# 7. Statistical interpretation

Keep the interpretation unchanged:

```text
The preferred model has point-estimate directional hit rates slightly above
50% in both folds, but WF1's Wilson 95% lower bound remains below 50%.

Therefore R2B is NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH.
```

Also keep visible:

```text
NO_TRADE recall = 0 for the preferred model
```

Do not claim a validated edge or profitability.

---

# 8. Phase state after cleanup

Set:

```text
R2A = DONE / ACCEPTED

R2B = DONE / ACCEPTED
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

R2C = LOCKED / DO NOT RUN

Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

Because the preregistered R2B gate failed, R2C is NOT NEXT.

---

# 9. Stop-rule documentation

Record clearly:

```text
R2B's negative result is accepted.

Per the frozen stop rule:
- do not open 2025;
- do not start R2C;
- do not add another model family;
- do not retune the label/features/policies on the same development history
  merely to search for a passing result.
```

Any future predictive redesign requires a separate research decision and new
externally reviewed protocol.

---

# 10. Frozen accepted inputs/evidence

Do not change:

```text
services/engine/research/r2_dataset/results/
services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
services/engine/research/ml_economic_target/results/
```

Do not change:

```text
services/engine/app/
services/engine/alembic/
```

Do not change accepted R2A hash:

```text
vsignal-r2-dataset-v1:
4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c
```

---

# 11. Leakage audit

Existing R2B leakage audit remains 35/35 PASS if all controls remain
unchanged.

Do not invent a new leakage item just to increase the count.

Add a separate protocol-compliance note:

```text
predicted-side concentration diagnostic completed
```

---

# 12. Documentation

Update at minimum:

```text
CURRENT_PHASE.md
README.md
docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
```

Document:

```text
R2B = DONE / ACCEPTED
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

R2C = LOCKED / DO NOT RUN
```

Do not mark R2C next.

---

# 13. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Then regenerate/verify R2B evidence.

No 2025.
No 2026.
No live Binance in CI.

---

# 14. Frozen-code / prior-evidence audit

Compare against:

```text
8980ac3516fc64ea58b7a6e9085e91a5b542e223
```

Expected no change under production and all accepted pre-R2B evidence
directories.

R2B code/tests/results/docs may change only for this diagnostic hardening and
acceptance cleanup.

---

# 15. Git

Create a separate commit.

Preferred message:

```text
fix: complete R2B predicted-side concentration audit
```

Push to `origin/main`.

No amend.
No force push.

Verify CI.

---

# 16. Required final report

Return:

# VSignal R2B Concentration Hardening + Acceptance Report

## Status
PASS / FAIL

## External-review correction
Explain the original R2B run omitted predicted-side concentration from the
concentration report even though action-policy evidence already contained the
required predicted BUY/SELL counts.

## Predicted-side concentration
Show exact WF1/WF2 BUY/SELL counts and shares and confirm neither exceeds 70%.

## R2B frozen result
Confirm unchanged:
- best LR config
- best XGB config
- best policies
- preferred family/config/policy
- gate A–F
- NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

## NO_TRADE
Confirm preferred model NO_TRADE recall remains 0 and is documented.

## Phase state
Confirm:

```text
R2B = DONE / ACCEPTED
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

R2C = LOCKED / DO NOT RUN
2025 model performance = UNCONSUMED
2026 holdout = UNTOUCHED
```

## Evidence
Confirm only R2B evidence was regenerated for the diagnostic fix and all prior
accepted evidence remains unchanged.

## Leakage
Expected: `35/35 PASS`.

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

`Did you use 2025 model performance?` -> No.
`Did you access 2026?` -> No.
`Did you alter accepted R2A?` -> No.
`Did you change R2B model/feature/label/policy grids?` -> No.
`Did you optimize P&L?` -> No.
`Did you begin R2C?` -> No.

End exactly:

`R2B acceptance cleanup is complete. The NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH result is accepted, the predicted-side concentration diagnostic is complete, R2C remains locked, 2025 model-performance remains unconsumed, and the 2026 external holdout remains untouched.`
