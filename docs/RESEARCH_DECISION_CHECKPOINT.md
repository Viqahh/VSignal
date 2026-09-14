# VSignal Research Decision Checkpoint

**Type:** research decision checkpoint only — no new implementation activated.
**As of HEAD:** `18c0658d3203bb932fd7e9732fd7b6fdf0d1464a`.
**2025 MODEL PERFORMANCE = UNCONSUMED. 2026 EXTERNAL HOLDOUT = UNTOUCHED.**

This document does not train a model, retune a feature/label/threshold/ATR
barrier/horizon/policy, open 2025, access 2026, or begin R2C. It synthesizes
already-accepted repository evidence into a decision basis for an external
reviewer.

---

## 1. Executive summary

Across five independent, externally reviewed research efforts — a
deterministic rule baseline, a meta-label classifier, an economic-target
regressor, and a full-market classifier trained on an independent candidate
universe — VSignal has consistently found **weak-to-real but economically
insufficient predictive signal** in its frozen 23–26 causal feature set.
The deterministic-baseline evidence (Phase 8/R1) spans 2022–2025; the
predictive-model development (Phase 11/12A/12R/R2A/R2B) trains only on
2022–2024, with the 2025 predictive-model internal test kept unconsumed (see
§8). Every one of these efforts cleared some form of statistical naive
comparator (PR AUC, log loss, or Spearman correlation above chance), yet
none reached positive after-cost expectancy, and the one effort with a
preregistered *statistical* gate (R2B) failed it on a walk-forward
confidence-interval criterion, not merely a point estimate.

This is not a data-pipeline failure, a leakage failure, or an
under-tuned-model failure — the leakage audits (Phase 8: 15/15; Phase 11:
17/17; Phase 12A: 23/23; Phase 12R: 28 PASS + 1 `NOT_APPLICABLE`, 0 FAIL;
R2A: 30/30; R2B: 35/35 — all PASS or `NOT_APPLICABLE`, none FAIL) rule those
out, and each model/dataset phase with an explicit reproducibility check
passed its own frozen reproducibility requirement on an independent second
run. It is evidence that, within the frozen feature/label/candidate-universe
design space explored so far, the market-state features available to
VSignal do not carry enough economically exploitable directional
information to clear a preregistered statistical bar — on the discovery
data already observed.

Continuing to iterate model families, thresholds, or label definitions on
the same 2022–2024 predictive-development history without a genuinely new
hypothesis would consume researcher degrees of freedom and produce an
apparent improvement that is more likely a discovery-data artifact than a
real result. This checkpoint recommends pivoting the product toward
AI-assisted decision support (Option A) as the primary direction, with a
full pause of predictive research (Option C) as an acceptable secondary
path, while leaving open — under a strict, separately reviewed protocol —
the possibility of a genuinely new predictive hypothesis (Option B).

---

## 2. Research timeline

| Step | Protocol | Candidate universe | Target | Disposition |
|---|---|---|---|---|
| Phase 8 | `baseline-eval-v0.2` | `trend-baseline-v0.1` signals | Rule-based BUY/SELL, fixed TP/SL | `NOT_SUPPORTED` |
| R1 | `baseline-diagnosis-v0.1` | Same (diagnostic replay) | n/a — diagnosis only | `ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH` |
| Phase 11 | `ml-dataset-v0.1` | `trend-baseline-v0.1` signals (meta-label) | TP1-success dataset (no model) | n/a — dataset only |
| Phase 12A | `ml-model-development-v0.1` | Same meta-label candidates | Binary TP1-success classifier | `NOT_SUPPORTED_FOR_INTERNAL_TEST` |
| Phase 12R | `ml-economic-target-v0.1` | Same meta-label candidates | Realized TP1 BASE net-R regressor | `NOT_SUPPORTED_FOR_INTERNAL_TEST` |
| R2A | `r2-full-market-dataset-v0.1` | Independent full-market candidates (no baseline gate) | First-touch ±1.0 ATR direction dataset (no model) | `DONE / ACCEPTED` |
| R2B | `r2-multiclass-model-v0.1` | Same R2A full-market candidates | Multiclass BUY/SELL/NO_TRADE classifier + directional-margin policy | `DONE / ACCEPTED`, `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` |

Not every step used the same window. Phase 8/R1's deterministic-baseline
evidence spans the full accepted outer window
`2022-01-01T00:00:00Z .. 2026-01-01T00:00:00Z` — i.e. calendar years 2022,
2023, 2024, **and 2025** — with Phase 8's documented 2023-03-24 exchange-halt
exclusion. Phase 11/Phase 12A/Phase 12R/R2A/R2B predictive-model development
trains only on the 2022–2024 development folds; the separate **2025
predictive-model internal test** (model predictions, model metrics,
hyperparameter/threshold/policy selection, model selection) has never been
read by any of these steps, and the 2026 external holdout has never been
read by any step, predictive or deterministic. See §8 for the precise
distinction.

---

## 3. What was learned

- **The deterministic rule baseline has a real but tiny gross edge that
  costs consume entirely.** `baseline-eval-v0.2`: BASE net expectancy is
  negative for TP1/TP2/TP3, for every symbol, timeframe, side, and calendar
  year (2022–2025). Not a data problem — Phase 8's cost model, execution
  assumptions, and gap/ambiguity handling are frozen and were not
  re-litigated after the fact.
- **The baseline's edge is concentrated in the highest-cost regime.** R1's
  diagnosis: cost-to-risk verdict is `YES` for all three TP policies, and
  M15 (the most cost-sensitive timeframe) supplies ≈76% of accepted signals
  at the smallest median R. Score monotonicity is `MIXED` — a higher
  deterministic score does not cleanly predict better net expectancy. Three
  predeclared tightening candidates (score ≥6, risk-distance ≥100bps,
  H1/H4-only) all improve discovery net expectancy but remain net-negative
  and improve 0/4 calendar years — ranked `SECONDARY`, none `PRIMARY`.
- **A classifier can rank the baseline's own candidates better than
  chance, but not into profitability.** Phase 12A: PR AUC (~0.16–0.19)
  clears the prevalence-based naive comparator in both WF1/WF2 folds; the
  best filtered subset reduces the net-expectancy deficit relative to the
  unfiltered baseline (e.g. WF1 −0.241 vs. −0.362) but never turns it
  positive at any eligible threshold.
- **Training directly on the economic target instead of a proxy label does
  not change the outcome.** Phase 12R: XGBoost regression beats a
  naive-mean MAE comparator in both folds and shows real positive Spearman
  rank correlation with realized net R (≈0.21) — genuine, if modest, signal
  — yet the best eligible retention policy (`TOP_20`) stays net-negative
  with profit factor <1 in both folds. Two independently motivated
  objectives (binary success, realized net R) on the *same* development
  data converge on the same negative conclusion.
- **Removing the baseline's own candidate-selection gate does not surface
  a better opportunity set.** R2A independently re-derives a full-market
  candidate universe (every feature-ready candle, not just
  `trend-baseline-v0.1` picks) and a new, symmetric ±1.0 ATR first-touch
  label — deliberately testing whether Phase 12A/12R were bottlenecked by
  the old baseline's candidate gate rather than by the feature set itself.
- **A model over that independent, full-market universe still lands just
  short of the preregistered statistical bar.** R2B's preferred model
  (`XGBOOST_MULTICLASS`/`R2_XGB_D3_LR005`/`TOP_10`) reaches directional hit
  rates of ≈50.51% (WF1) and ≈51.38% (WF2) — nominally above chance in both
  folds — but WF1's Wilson 95% lower bound (≈49.78%) does not clear 50%,
  failing gate criterion C. This is the closest any VSignal predictive
  effort has come to a supported result, and it still fails on statistical
  rigor, not by a wide margin on a point estimate.
- **None of these negative results are leakage or reproducibility
  artifacts.** Every phase's independent leakage audit passed in full:
  Phase 8: 15/15 PASS; R1: 86/86 reconciliation checks OK; Phase 11: 17/17
  PASS; Phase 12A: 23/23 PASS; Phase 12R: 28 PASS + 1 `NOT_APPLICABLE`, 0
  FAIL; R2A: 30/30 PASS; R2B: 35/35 PASS. Each model/dataset phase with an
  explicit reproducibility check reproduced identical selections/metrics on
  an independent second run.

---

## 4. Rejected hypotheses

1. **H1 (Phase 8):** the frozen deterministic `trend-baseline-v0.1` +
   `risk-v0.1` strategy has positive net expectancy after realistic costs
   over 2022–2025. **Rejected** — `NOT_SUPPORTED` in all three TP policies,
   every symbol/timeframe/side/year.
2. **H2 (Phase 12A):** a supervised classifier can filter the baseline's
   own candidates into a profitable subset. **Rejected** — real ranking
   signal (PR AUC > prevalence) but no threshold reaches positive BASE net
   expectancy or PF > 1 in both folds (`NOT_SUPPORTED_FOR_INTERNAL_TEST`).
3. **H3 (Phase 12R):** training directly on the realized economic target
   (rather than a proxy classification label) surfaces a profitable
   subset the classifier missed. **Rejected** — real Spearman correlation,
   but the best eligible policy stays net-negative with PF < 1 in both
   folds (`NOT_SUPPORTED_FOR_INTERNAL_TEST`).
4. **H4 (R2B):** an independent, full-market candidate universe (removing
   the economically unsupported baseline's candidate-selection gate)
   contains a directionally predictable structure strong enough to justify
   economic strategy research. **Rejected** — gate criterion C (Wilson 95%
   lower bound > 50% in both folds) fails in WF1
   (`NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`), despite point estimates above
   50% in both folds and every other gate criterion (A, B, D, E, F) passing.

No hypothesis was rejected due to a leakage failure, a reproducibility
failure, or an implementation defect — each rejection is a genuine
statistical/economic negative result under a preregistered gate.

---

## 5. Remaining uncertainty

- **R2B is close to its statistical bar, not far from it.** WF1's Wilson
  lower bound (≈49.78%) is within roughly 0.2 percentage points of the 50%
  threshold, and WF2 clears it (≈50.58%). Whether this reflects a real,
  small directional edge that a larger/cleaner sample would confirm, or is
  itself already the product of a somewhat favorable feature/label/horizon
  choice among the many defensible variants that could have been chosen, is
  not resolvable from the current evidence — resolving it by trying nearby
  variants now would be p-hacking (see §7), not diagnosis.
- **The 2025 predictive-model internal test and the 2026 external holdout
  remain fully unconsumed.** No evidence exists yet on whether any accepted
  or near-accepted predictive model/policy combination would perform
  consistently outside its 2022–2024 development folds — this is distinct
  from the deterministic baseline, whose own accepted evidence already
  covers 2025 (see §8). This is by design (per each predictive phase's
  preregistered stop rule) but means true predictive-model out-of-sample
  performance is still completely unknown.
- **`NO_TRADE` recall is 0 in every classifier evaluated across Phase 12A
  and R2B.** No model has ever successfully identified a genuine
  no-opportunity condition; every prediction is directional. Whether this
  is a fundamental limit of the feature set or an artifact of `NO_TRADE`'s
  low prevalence (≈3–4% in R2B) is unresolved.
- **Whether a genuinely different problem formulation (cross-sectional
  ranking, regime-conditional modeling, a different economically-motivated
  target, new data sources) would perform differently is unknown and
  untested** — every effort so far has used the same causal feature family
  (moving-average/RSI/ATR/ADX/volume/structure-distance style features) and
  independent-candle formulation.

---

## 6. Decision matrix

### Option A — Product pivot: AI-assisted decision support

Keep VSignal as an analytical assistant rather than a validated autonomous
predictor. Candidate product capabilities (none implemented by this
checkpoint): market data dashboard, technical indicator engine, rule-based
signal explanation, chart interpretation, risk calculator, scenario
analysis, daily scanner, historical context, signal journaling,
performance tracking, LLM explanation.

**Constraint:** must not claim proven profitability or a statistically
validated predictive edge — every accepted research result to date is
negative or (for R2B) inconclusive on that exact question. Framing must be
"decision support using established technical/statistical context," never
"signal generation" or "prediction."

This path may unlock the previously deferred Phase 9 (LLM Explanation) and
Phase 10 (Chart Vision) work, but only if externally approved as a
separate implementation phase — this checkpoint does not activate them.

### Option B — New predictive research hypothesis

Only defensible if there is a **genuinely new, pre-specified hypothesis**
proposed, preregistered, and externally reviewed *before* any results are
seen. A hypothesis does **not** qualify merely by being:

```text
another model family (LightGBM, CatBoost, ...)
another hyperparameter grid or tree depth
another class-weighting scheme
another ATR multiple or barrier definition
another horizon (bar count)
another retention/threshold policy
another feature subset added or removed after seeing validation results
```

Examples of what *could* count as a genuinely new research question
(illustrative only — none is chosen or implemented here):

```text
a different prediction target with economic meaning defined before seeing results
cross-sectional / relative-strength prediction across symbols
regime-conditional modeling with a predeclared regime definition
market-microstructure features from a new, separately approved data source
a portfolio/ranking formulation instead of independent candle classification
```

Any such hypothesis requires its own protocol document, its own frozen
feature/label/split contract, and independent external review before any
code is written — it cannot be bootstrapped from R2B's existing
infrastructure by swapping one component.

### Option C — Pause predictive research

Freeze the quantitative predictive track as a valid, cross-checked negative
research program. Preserve all seven accepted evidence sets untouched, keep
the 2025 predictive-model internal test unconsumed and the 2026 holdout
untouched indefinitely, and redirect engineering/product effort toward
infrastructure, UX, explainability, testing, and monitoring — the same
capability list as Option A, but without necessarily committing to a
product narrative change yet.

### Comparison

| Dimension | Option A | Option B | Option C |
|---|---|---|---|
| Uses existing negative evidence honestly | Yes | Yes (as motivation only) | Yes |
| Risk of p-hacking on 2022–2024 predictive-development data | None | Only if protocol discipline lapses | None |
| Delivers near-term product value | Yes | No (research-only until proven) | No |
| Preserves the 2025 predictive-model internal test and 2026 holdout for a future real test | Yes | Yes (new protocol would define its own use) | Yes |
| Requires new external review before starting | For Phase 9/10 unlock only | Yes, mandatory | No |

---

## 7. Anti-p-hacking constraints

The following are **not** valid immediate next steps against the same
2022–2024 predictive-development history, because each would consume
researcher degrees of freedom after already observing R2B's (or any prior
predictive phase's) validation results, turning a preregistered test into
an uncontrolled search:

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

Each of these is a small, seemingly reasonable tweak — that is exactly what
makes it dangerous. R2B's WF1 Wilson lower bound sits close enough to 50%
(≈49.78%) that repeated small perturbations of this kind would very likely
eventually produce a combination that clears the gate by chance alone, with
no genuine improvement in predictive validity. Any such result would be
indistinguishable from noise and would not constitute evidence of a real
edge. This is precisely the scenario Option B's "genuinely new hypothesis"
requirement, and the frozen stop rule already recorded for R2B, exist to
prevent.

Inspecting the 2025 predictive-model internal test to see whether a
modified configuration "actually works" would additionally destroy its
value as a one-shot internal test — once read, it can never again serve as
unbiased evidence for any future model built on the same development
history.

---

## 8. 2025/2026 preservation

**Precise distinction (do not conflate these two):**

- **Phase 8/R1 deterministic-baseline evidence already includes 2025.** The
  accepted `baseline-eval-v0.2` outer window is
  `2022-01-01T00:00:00Z .. 2026-01-01T00:00:00Z`, so the committed,
  externally reviewed baseline evidence (and R1's diagnosis over it) already
  covers calendar year 2025 — this is not new information disclosed by this
  checkpoint; it has been accepted evidence since Phase 8/R1. 2025 is
  therefore **not** a globally pristine, never-observed period.
- **2025 MODEL PERFORMANCE = UNCONSUMED** refers specifically to the
  separate **predictive-model internal test**: no 2025 predictive-model
  predictions, evaluation metrics, hyperparameter selection, threshold/
  policy selection, or model-selection evidence have been computed or used
  by Phase 11, Phase 12A, Phase 12R, R2A, or R2B. Every fold-loading call in
  that predictive-development code re-verifies
  `analysis_open_time < 2025-01-01T00:00:00Z` in addition to each phase's
  own guards.
- **2026 EXTERNAL HOLDOUT = UNTOUCHED.** No 2026 data was acquired, read,
  inspected, hashed, summarized, or labeled by any phase, deterministic or
  predictive.

Neither the 2025 predictive-model internal test nor the 2026 external
holdout was accessed in the course of producing this checkpoint. No 2025
predictive-model target statistic, prediction, or metric was computed. This
checkpoint synthesizes only already-committed, externally reviewed
evidence: the deterministic-baseline evidence (Phase 8/R1, which spans
2022–2025) and the predictive-model development evidence (Phase 11/12A/
12R/R2A/R2B, which spans 2022–2024 only).

---

## 9. Recommendation for external reviewer

**Primary recommendation: Option A** — pivot VSignal's product framing
toward AI-assisted decision support rather than a validated autonomous
predictor. The accepted evidence base is now large and consistent enough
(five independent modeling/diagnostic efforts, all leakage-audited and
reproducible) to conclude that further iteration on the same
feature/candidate-universe family is unlikely to be productive without a
genuinely new hypothesis, while there is clear, immediately deliverable
product value in exposing VSignal's existing technical/statistical
machinery as transparent decision-support tooling.

**Secondary: Option C** — pausing predictive research outright is an
equally defensible and lower-risk choice if the reviewer prefers not to
commit engineering effort to a product pivot yet; it costs nothing and
forecloses nothing.

**Option B** remains available, but only as a separately proposed,
preregistered, and externally reviewed new protocol — not as a continuation
of R2B's existing infrastructure, grid, or development history. It should
not be started opportunistically alongside A or C.

This recommendation follows directly from the evidence in §3–§5 and is not
contradicted by any accepted repository evidence reviewed for this
checkpoint.

---

## 10. No new implementation phase is activated

This checkpoint is a documentation artifact only. It does not:

- train, retrain, or fine-tune any model;
- retune any feature, label, ATR barrier, horizon, or policy;
- open, access, or compute any statistic over the 2025 predictive-model
  internal-test period (distinct from the already-accepted 2025
  deterministic-baseline evidence in Phase 8/R1, see §8);
- access, acquire, or inspect the 2026 external holdout;
- begin R2C or any economic trade/execution mapping;
- modify any accepted research evidence file;
- modify any production code (`services/engine/app/`,
  `services/engine/alembic/`), API endpoint, or database migration.

Phase 9 (LLM Explanation) and Phase 10 (Chart Vision) remain **deferred**;
Option A's mention of them is a pointer to a possible future unlock, not an
activation. Phase 12B and R2C remain **LOCKED / DO NOT RUN**. No option
selection (A, B, or C) is finalized by this document — that decision
belongs to external review.
