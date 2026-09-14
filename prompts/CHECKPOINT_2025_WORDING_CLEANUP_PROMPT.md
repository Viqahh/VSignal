# VSignal — Research Decision Checkpoint Historical-Window Cleanup

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting HEAD:
`689aa39cc0eb88ba4e21c129ba1d0aa386af810d`

The Research Decision Checkpoint is structurally sound and CI is green, but
external review found two documentation-integrity issues that must be corrected
before the checkpoint is accepted as final.

This is a **docs-only correction**.

Do NOT:
- train any model;
- start any new predictive experiment;
- start R2C;
- access 2025 model-performance results;
- access 2026;
- modify accepted evidence;
- modify production code.

---

# 1. Critical historical-window wording correction

`docs/RESEARCH_DECISION_CHECKPOINT.md` currently says, in substance:

```text
Every step used the same 2022–2024 discovery window;
the 2025 internal test and 2026 external holdout have never been read by
any of these steps.
```

This is historically too broad and conflicts with accepted Phase 8 evidence.

Accepted Phase 8 `baseline-eval-v0.2` used:

```text
start = 2022-01-01T00:00:00Z
end   = 2026-01-01T00:00:00Z
```

i.e. calendar years 2022, 2023, 2024, and 2025 for the deterministic baseline.

The checkpoint itself also correctly states elsewhere that Phase 8 was negative
for every calendar year `2022–2025`.

Therefore, correct the document so it distinguishes:

```text
2025 deterministic-baseline evidence
```

from:

```text
2025 model-performance internal test
```

Use wording equivalent to:

```text
Phase 8/R1 observed deterministic-baseline evidence through 2025.
The 2025 model-performance internal test remains UNCONSUMED:
no 2025 predictive-model predictions, model metrics, hyperparameter selection,
policy selection, or model-selection evidence have been used.

The 2026 external holdout remains UNTOUCHED.
```

Do not claim that "2025 has never been read" globally.

Do not claim that every phase used the same 2022–2024 window.

For Phase 11/12/R2 predictive development, retain the correct distinction that
model development used 2022–2024 and 2025 model performance remained unconsumed.

---

# 2. Fix all over-broad 2025 wording inside the checkpoint

Review the entire:

```text
docs/RESEARCH_DECISION_CHECKPOINT.md
```

and correct statements such as:

```text
the 2025 internal test remains fully unconsumed
no evidence exists outside the 2022–2024 discovery window
2025 has never been read by any phase
```

where those statements imply that no 2025 deterministic baseline evidence was
ever observed.

Preferred precise wording:

```text
2025 MODEL PERFORMANCE = UNCONSUMED

Phase 8/R1 deterministic-baseline evidence includes 2025, so 2025 is not
globally pristine. What remains unconsumed is the predictive-model internal
test: no 2025 model predictions/evaluation metrics/model-selection evidence
have been used.
```

Keep:

```text
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

---

# 3. Phase 12R leakage-audit wording

The executive summary currently describes leakage audits as:

```text
15/15, 17/17, 23/23, 29/29, 30/30, 35/35, all PASS
```

That is not the accepted Phase 12R wording.

Accepted Phase 12R leakage result is:

```text
28 PASS
1 NOT_APPLICABLE
0 FAIL
0 critical FAIL
```

Therefore replace any `29/29 PASS` representation with the precise accepted
form.

A suitable summary is:

```text
Phase 8: 15/15 PASS
Phase 11: 17/17 PASS
Phase 12A: 23/23 PASS
Phase 12R: 28 PASS + 1 N/A, 0 FAIL
R2A: 30/30 PASS
R2B: 35/35 PASS
```

Do not modify the accepted Phase 12R leakage evidence artifact.

---

# 4. Reproducibility wording

Review any sentence like:

```text
all_ok=True in every phase
```

and avoid implying that every historical phase had an identical explicit
`all_ok=True` second-run artifact.

Prefer a narrower statement supported by accepted evidence:

```text
model/dataset phases with explicit reproducibility checks passed their frozen
reproducibility requirements.
```

Do not invent new evidence.

---

# 5. Preserve the research decision

Do not change the decision matrix or recommendation.

Keep:

```text
Primary recommendation:
Option A — product pivot toward AI-assisted decision support

Secondary:
Option C — pause predictive research

Option B:
only under a genuinely new, preregistered, externally reviewed hypothesis.
```

Do not activate Option A implementation in this cleanup.

Do not activate a new predictive phase.

---

# 6. Accepted project state remains

Keep:

```text
R2A = DONE / ACCEPTED

R2B = DONE / ACCEPTED
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

R2C = LOCKED / DO NOT RUN

Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

With the important clarification:

```text
Phase 8/R1 deterministic-baseline evidence already includes 2025.
```

---

# 7. Scope

Expected files changed:

```text
docs/RESEARCH_DECISION_CHECKPOINT.md
```

Optionally update the saved checkpoint prompt only if needed to prevent the same
historical-window wording from recurring:

```text
prompts/RESEARCH_DECISION_CHECKPOINT_PROMPT.md
```

Do not modify:

```text
services/engine/app/
services/engine/alembic/
services/engine/research/*/results/
```

No tests/research rerun is required for a docs-only correction unless repository
policy requires normal CI.

---

# 8. Git

Create a separate commit.

Preferred message:

```text
docs: correct VSignal checkpoint 2025 evidence wording
```

Push to:

```text
origin/main
```

No amend.
No force push.

Verify CI.

---

# 9. Required final report

Return:

# VSignal Research Decision Checkpoint Historical-Window Cleanup Report

## Status
PASS / FAIL

## 2025 correction
Confirm:
- Phase 8/R1 deterministic-baseline evidence includes 2025.
- 2025 predictive-model performance remains UNCONSUMED.
- No 2025 model predictions, model metrics, policy/model-selection evidence
  were used by Phase 12/R2 development.

## 2026
Confirm:
`2026 EXTERNAL HOLDOUT = UNTOUCHED`

## Phase 12R leakage wording
Confirm:
`28 PASS + 1 NOT_APPLICABLE + 0 FAIL`

and no `29/29 PASS` shorthand remains in the checkpoint.

## Reproducibility wording
Confirm any over-broad "all_ok=True in every phase" claim was narrowed to what
accepted evidence actually supports.

## Decision
Confirm Option A / B / C recommendation is unchanged.

## Evidence integrity
Confirm no accepted result artifact changed.

## Production integrity
Confirm no app/Alembic change.

## Git
- full SHA
- commit message
- working tree
- push

## CI
Exact result.

## Scope
Confirm:
- no model trained;
- no new prediction experiment;
- no R2C;
- no 2025 model-performance access;
- no 2026 access.

End exactly:

`Checkpoint historical-window cleanup complete. Phase 8/R1's 2025 deterministic-baseline evidence is now distinguished correctly from the still-unconsumed 2025 predictive-model internal test, and the 2026 external holdout remains untouched.`
