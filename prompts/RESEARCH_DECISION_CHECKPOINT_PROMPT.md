# VSignal — Research Decision Checkpoint Prompt

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Verified current HEAD:
`18c0658d3203bb932fd7e9732fd7b6fdf0d1464a`

Current accepted state:

```text
R2A = DONE / ACCEPTED

R2B = DONE / ACCEPTED
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

R2C = LOCKED / DO NOT RUN

Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

This is a **research decision checkpoint only**.

Do NOT start a new predictive experiment.
Do NOT train another model.
Do NOT retune features, labels, ATR barriers, horizons, thresholds, or policies.
Do NOT open 2025.
Do NOT access 2026.
Do NOT begin R2C.

---

# Objective

Create a concise, technically rigorous checkpoint that answers:

1. What has VSignal empirically established so far?
2. Which research hypotheses have been rejected?
3. Which evidence remains unresolved?
4. What product/research paths are still defensible?
5. What should NOT be done next because it would amount to post-hoc tuning?

Use only accepted repository evidence.

---

# Mandatory evidence to review

Read:

```text
CURRENT_PHASE.md
README.md
docs/BASELINE_EVALUATION.md
docs/BASELINE_DIAGNOSIS.md
docs/ML_DATASET_SPEC.md
docs/ML_MODEL_DEVELOPMENT_RESULTS.md
docs/ML_ECONOMIC_TARGET_RESEARCH.md
docs/R2_CANDIDATE_UNIVERSE_SPEC.md
docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md
docs/DECISIONS.md
docs/ROADMAP.md
```

And accepted result evidence under:

```text
services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
services/engine/research/ml_economic_target/results/
services/engine/research/r2_dataset/results/
services/engine/research/r2_model/results/
```

---

# Required conclusions to preserve

## Deterministic baseline

Accepted conclusion:

```text
NOT_SUPPORTED
```

Tiny gross edge existed, but after costs the deterministic baseline was
strongly negative.

## Meta-label ML — Phase 12A

Accepted conclusion:

```text
NOT_SUPPORTED_FOR_INTERNAL_TEST
```

Classification improved ranking but retained subsets remained economically
negative.

## Economic-target regression — Phase 12R

Accepted conclusion:

```text
NOT_SUPPORTED_FOR_INTERNAL_TEST
```

Changing the target from TP1-success to realized BASE net-R improved alignment,
but retained subsets remained economically negative.

## Full-market candidate redesign — R2A

Accepted:

```text
DONE / ACCEPTED
```

Independent full-market directional dataset removed Phase 4/Phase 5 gating.

## Full-market predictive model — R2B

Accepted conclusion:

```text
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
```

Preferred:
`XGBOOST_MULTICLASS / R2_XGB_D3_LR005 / TOP_10`

Point estimates:
- WF1 directional hit ≈ 50.51%
- WF2 directional hit ≈ 51.38%

But:
- WF1 Wilson 95% lower bound ≈ 49.78%
- gate C failed
- NO_TRADE recall = 0

Therefore the predictive evidence is not strong enough to justify economic
strategy research.

---

# Required strategic options

Create a decision matrix with exactly these three high-level options.

## Option A — Product pivot: AI-assisted decision support

Keep VSignal as an analytical assistant rather than a validated autonomous
predictor.

Possible product capabilities:

```text
market data dashboard
technical indicator engine
rule-based signal explanation
chart interpretation
risk calculator
scenario analysis
daily scanner
historical context
signal journaling
performance tracking
LLM explanation
```

Important:

Do not claim proven profitability or statistically validated predictive edge.

This path may unlock previously deferred Phase 9 / Phase 10 work if externally
approved.

## Option B — New predictive research hypothesis

Only allowed if there is a genuinely new, pre-specified hypothesis that is
not just:

```text
another model
another threshold
another ATR multiple
another class weight
another label tweak
another feature subset
```

Examples of what would count as a genuinely new research question may include:

```text
different prediction target with economic meaning defined before seeing results
cross-sectional / relative-strength prediction
regime-conditional modeling with a predeclared regime definition
market-microstructure features from a new approved data source
portfolio/ranking formulation instead of independent candle classification
```

Do not choose or implement one in this checkpoint.

Just define what standard a future hypothesis must meet before it is allowed.

## Option C — Pause predictive research

Freeze the quantitative predictive track as a valid negative research outcome.

Keep:
- all accepted evidence
- 2025 internal test unconsumed
- 2026 untouched

Shift internship/product effort toward engineering, UX, explainability,
testing, monitoring, and product delivery.

---

# Required anti-p-hacking section

Explicitly state that the following are NOT valid immediate next steps on the
same 2022–2024 development history:

```text
try LightGBM
try CatBoost
increase XGBoost depth
change class_weight
drop NO_TRADE
change ±1.0 ATR to 0.8 / 1.2
change 12/30-bar horizons
change TOP_10 to another ad-hoc threshold
add/remove indicators based on current validation results
inspect 2025 to see if it "actually works"
```

Explain that these would consume researcher degrees of freedom after repeated
development feedback and would weaken scientific validity.

---

# 2025 / 2026 preservation

State exactly:

```text
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

Do not access either period.

---

# Required output

Create:

```text
docs/RESEARCH_DECISION_CHECKPOINT.md
```

The document must include:

1. Executive summary
2. Research timeline
3. What was learned
4. Rejected hypotheses
5. Remaining uncertainty
6. Decision matrix: Option A / B / C
7. Anti-p-hacking constraints
8. 2025/2026 preservation
9. Recommendation for external reviewer
10. Explicit statement that no new implementation phase is activated

Do not modify accepted research evidence.

Do not modify production code.

Do not train anything.

---

# Recommended external-review recommendation

Unless repository evidence contradicts it, the checkpoint should recommend:

```text
Primary recommendation:
Option A — product pivot toward AI-assisted decision support

Secondary:
Option C — pause predictive research

Option B:
allowed only if a genuinely new hypothesis is separately proposed,
pre-registered, and externally reviewed before implementation.
```

Do not start Option A implementation yet.

This checkpoint only records the decision basis.

---

# Validation

Run:

```bash
git diff -- services/engine/app services/engine/alembic
git diff -- services/engine/research/*/results
```

Expected:
no accepted evidence or production changes.

No tests are required if only documentation is added/updated, but if project
policy requires full validation, run the normal ruff/pytest suite.

---

# Git

If documentation is complete and no evidence/code changed:

Preferred commit:

```text
docs: add VSignal research decision checkpoint
```

Push to:

```text
origin/main
```

No amend.
No force push.

Verify CI if a commit is created.

---

# Final report

Return:

# VSignal Research Decision Checkpoint Report

## Status
PASS / FAIL

## Evidence summary
Summarize Phase 8, R1, 12A, 12R, R2A, R2B.

## Rejected hypotheses
List clearly.

## Decision matrix
Option A / B / C.

## Recommendation
State the recommended next direction, but do not implement it.

## Anti-p-hacking controls
Confirm no post-hoc model/threshold/label tuning started.

## 2025
`2025 MODEL PERFORMANCE = UNCONSUMED`

## 2026
`2026 EXTERNAL HOLDOUT = UNTOUCHED`

## Scope
Confirm:
- no model trained
- no new prediction experiment
- no R2C
- no 2025 access
- no 2026 access
- no accepted evidence modified
- no production code modified

End exactly:

`Research decision checkpoint complete. No new predictive experiment has been activated; 2025 model-performance remains unconsumed and the 2026 external holdout remains untouched.`
