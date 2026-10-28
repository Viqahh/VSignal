# A12 — Performance Analytics + Product UI: design

**Status: `A12A DESIGN / EXTERNAL REVIEW PENDING`. Nothing here is
implemented.** This document is the A12A deliverable. It proposes; it
decides nothing that the frozen contracts already decide, and where a
genuine contract question is open it is raised in §D.4 with a
recommendation rather than settled quietly.

Authoritative inputs read before proposing: `docs/PRODUCT_DECISION_SUPPORT_SPEC.md`
§13.1; `docs/A11_FORWARD_SIGNAL_LIFECYCLE_DESIGN.md` §§7–9;
`docs/A10B5_PRODUCTION_RESULTS.md`; `docs/A10B6_EXTERNAL_REVIEW_PACKET.md`;
`docs/ROADMAP.md`; `services/engine/app/historical_evaluation/aggregation.py`;
`apps/web/app` and `apps/web/components`.

A12 **presents** evidence A10 and A11 already produced. It computes rates
from durable facts and adds no new evidence, no provider request, no model
retraining, no strategy or risk change, no trading, no scheduler and no
production activation.

---

## A. Evidence and metric contracts

### A.1 Two populations, never blended

| | `HISTORICAL_SIMULATED` | `FORWARD_OBSERVED` |
|---|---|---|
| Owner | A10 | A11 |
| Window | **explicit `[2022-01-01Z, 2025-01-01Z)`** | open-ended, from first sealed signal |
| Source | sealed `report.json` + NDJSON shards, **outside the database** | `forward_decision_opportunities`, `forward_signals`, `forward_outcome_events` in PostgreSQL |
| Policy | `historical-outcome-policy-v0.2` | `forward-outcome-policy-v0.1` |
| Identity | `historical-opportunity-v0.1`, requires `dataset_hash` | `forward-opportunity-v0.1` / `forward-signal-v0.1`, **no** `dataset_hash` |

A11 §9 makes the discriminator structural at four layers. A12 adds a
fifth: **separate read paths, separate response types and separate
endpoints**, so there is no function in which both populations are in
scope at once and therefore nothing that *could* sum them.

**Hard rules.** No automatic combined aggregate. No average across
classes. No relabeling in either direction. No arithmetic whose operands
come from both. The evidence-class label appears on **every** surface
without exception, and the historical window is stated wherever historical
figures appear.

### A.2 The four permitted metrics

Definitions are taken verbatim from §13.1 and reused, not restated in new
words:

```
Signal Coverage  = outcome_eligible / total_candidate_opportunities
TP-vs-SL         = tp_hit / (tp_hit + sl_hit)
Resolution Rate  = (tp_hit + sl_hit) / settled
sample size      = the resolved denominator, shown as a number
```

plus supporting **expiry**, **ambiguity** and **insufficient-data**
context. Nothing else.

`aggregation.Rate` already encodes the required numeric semantics — a
zero denominator is `None`, never `0`, never `100%`, never `NaN`, and the
rate cannot be transported without its sample size. **A12 reuses that
type and its `payload()` shape for both populations** rather than
inventing a parallel one.

### A.3 Source population, filters and denominators — historical

Read-only from the sealed A10B5 artifact. **A12 does not recompute
historical metrics**; it reads `core.metrics`, `core.breakdowns` and
`core.counts` as published, so the numbers on screen are the numbers in
the sealed report and the `report_hash` can be shown alongside them.

- **Denominator eligibility** is already frozen in the artifact
  (`outcome_eligible_by_target_policy`, `counts`). A12 adds no filter that
  would change a denominator.
- **Terminal-state treatment** is likewise already resolved in the
  artifact.
- **NULL / insufficient evidence**: a breakdown cell whose denominator is
  zero is rendered as *insufficient evidence*, never as `0%`.

### A.4 Source population, filters and denominators — forward

This is the part A12 must define, because A11 deliberately recorded facts
and left the denominator decision to A12 (§8).

**Signal Coverage, forward.**

- **Denominator — `total_candidate_opportunities`:** **every row in
  `forward_decision_opportunities`**, across **all five** dispositions:
  `TRACKED_SIGNAL`, `NO_TRADE`, `ANALYSIS_UNAVAILABLE`,
  `SURFACE_NOT_TRACKABLE`, `PLAN_ALREADY_EXPIRED`. One row per accepted
  decision slot, which the store already guarantees by its own idempotency
  key, so retries and concurrent duplicates cannot inflate it.
  **The denominator is never derived from successfully tracked signals.**
  That is the whole reason §7.0 exists, and a coverage figure computed over
  `TRACKED_SIGNAL` rows alone would be close to 1 by construction and
  would mean nothing.
- **Numerator — `outcome_eligible`:** a `TRACKED_SIGNAL` opportunity whose
  sealed signal has **at least one target in a terminal `ForwardTargetState`**
  (`TP_HIT`, `SL_HIT`, `EXPIRED`, `AMBIGUOUS`, `INSUFFICIENT_DATA`). A
  signal all of whose targets are still `OPEN` is **not** eligible yet and
  is **not** a failure — it is pending, and §C.4 gives it its own display
  state.
- Forward coverage is **candidate-level**, exactly as historical coverage
  is: it is never computed per target.

**TP-vs-SL and Resolution Rate, forward.** Both are **per target
population**, computed over target rows, never over candidates:

- **`settled`** = target rows in a terminal `ForwardTargetState`. `OPEN`
  targets are excluded from `settled` entirely — not counted as failures,
  not counted at all.
- **Resolution Rate** = `(TP_HIT + SL_HIT) / settled`. `EXPIRED`,
  `AMBIGUOUS` and `INSUFFICIENT_DATA` are settled but **not resolved**, so
  they sit in the denominator and are additionally surfaced as explicit
  context counts.
- **TP-vs-SL** = `TP_HIT / (TP_HIT + SL_HIT)`. Nothing else enters either
  side.
- **TP-vs-SL is never displayed without its Resolution Rate and sample
  size** — §13.1, unchanged.

**Per-family target geometry, kept apart.**

| Family | Policy | Target populations |
|---|---|---|
| Crypto | `risk-v0.3` | **TP1, TP2, TP3 — three separate populations** |
| Cross-asset | `cross-asset-risk-v0.1` | **PRIMARY — its own population** |

There is **no "all targets" option** anywhere in the API or the UI. A
crypto candidate carries three target outcomes, so a candidate-tier win
rate has no single meaning, which is exactly why
`aggregation.target_metrics_for()` reports `tp_vs_sl` per target
population and only there.

**Supported dimensions.** `surface` / `asset_family`, `instrument`,
`timeframe`, `trading_style`, `strategy_family`, `target_level`,
`direction`, `disposition`, `lifecycle_state`.

**The `direction` dimension must not display Signal Coverage** — §13.1:
it is populated over directional decisions and has no candidate
denominator. The API omits the field for that dimension rather than
returning a misleading zero.

### A.5 Forbidden, carried forward verbatim

- a global **"VSignal Accuracy"** number, or any cross-population average;
- **win rate** — TP-vs-SL is denominated on *resolved* outcomes and is not
  a win rate;
- any **profitability** claim; **PnL, Sharpe, expectancy, profit factor**;
- **predictive accuracy** or any **future-performance** claim;
- candidate-weighted global figures presented as representative of each
  timeframe;
- **any rate derived from the Run #2 smoke observation.** With one settled
  target, TP-vs-SL would evaluate to `0/(0+1) = 0.000`. Rendering that as
  a rate would be the single most misleading number this product could
  show, and §A.6 forbids it structurally rather than by convention.

### A.6 Low sample, weak resolution, and "insufficient" ≠ "zero"

Historical thresholds are unchanged: **low-sample warning below 10,000
resolved outcomes** (a conservative display threshold, *not* a claim of
statistical significance), **insufficient-resolution warning below a 90%
Resolution Rate**, a **by-design note** on any NEWS slice (0 eligible by
contract, not a failure), and a **funnel note** wherever crypto Signal
Coverage appears.

Forward evidence will be small for a long time, so it needs a stronger
rule than a warning:

> **Below `FORWARD_MIN_RESOLVED_FOR_RATE` settled targets in a population,
> A12 renders no rate value at all** — only the counts, the sample size
> and an explicit *insufficient evidence* state. Recommended value: **30**
> (see §D.4 Q2).

This is a display suppression, not a computation change: the API still
returns the honest `Rate` object, with a machine-readable
`insufficient_evidence: true` so a client cannot accidentally render it.

**Insufficient evidence and zero performance are different states and must
never share a presentation.** Three distinct renderings, everywhere:

| State | Meaning | Rendering |
|---|---|---|
| *insufficient evidence* | denominator is 0, or below the forward threshold | "Insufficient evidence — N settled" · no value, no bar, no colour |
| *zero* | denominator adequate, numerator genuinely 0 | `0.0%` with sample size |
| *pending* | targets still `OPEN` | "Pending — not yet settled", with the count |

---

## B. Analytics backend and API design

### B.1 Read-only, and no new storage

Every metric in §A is derivable from facts that already exist:
historical from the sealed report, forward by SQL over the three A11
tables. Therefore:

- **No migration. No new table. No new column. No materialized view. No
  cache.** If a later slice shows a measured need, that need is documented
  and reviewed first — the necessity test, not the convenience test.
- Database access is **read-only** on the forward stores; the A11 tables
  are append-only by trigger and A12 holds no write path to them at all.
- The historical artifact is opened **read-only** and never rewritten;
  `report.json` and its `report_hash` are immutable A10 evidence.

### B.2 Two endpoints, deliberately never one

```
GET /api/v1/performance/historical
GET /api/v1/performance/forward
```

Separate endpoints, separate response models, separate service objects.
**There is no combined endpoint and no `evidence_class` request
parameter**, because a parameter is an invitation to a client that wants
one chart, and the moment both populations can be requested through one
shape, someone will average them. The response types do not share a base
class carrying numbers.

A signal-level read for the Analyze page (§C.3):

```
GET /api/v1/performance/forward/signals/{forward_signal_id}
```

returning the sealed plan's lifecycle, per-target states and the ordered
event stream for one signal. No rates. (Whether this ships in A12B or
A12C is §D.4 Q6.)

### B.3 Response contract

Typed Pydantic models, in the accepted style. Every response body carries,
non-optionally:

- `evidence_class` — `HISTORICAL_SIMULATED` or `FORWARD_OBSERVED`;
- `population` — the named target population, never a default aggregate;
- `window` — `{start, end}`; for historical the frozen
  `[2022-01-01Z, 2025-01-01Z)`, for forward the observed first/last
  decision instants;
- `provenance` — historical: `dataset_version`,
  `aggregation_contract_version`, `report_hash`; forward:
  `forward_outcome_policy_version`, `forward_opportunity_identity_version`,
  and the distinct `provider` values actually present in the evidence;
- `metrics` — each a `Rate` payload (`value`, `numerator`, `denominator`,
  `sample_size`) plus `insufficient_evidence: bool`;
- `context_counts` — `expired`, `ambiguous`, `insufficient_data`, `open`;
- `warnings` — a typed list (`LOW_SAMPLE`, `INSUFFICIENT_RESOLUTION`,
  `BY_DESIGN_ZERO_ELIGIBLE`, `COVERAGE_FUNNEL_NOTE`,
  `FORWARD_RATE_SUPPRESSED`), so the UI cannot forget one and a reviewer
  can assert on them.

`value: null` with `sample_size: 0` is the **only** representation of a
zero denominator. An unknown or unsettled outcome is never coerced to a
number.

### B.4 Dimensions, filters, ordering, pagination

- Filters are an **allow-list** of the §A.4 dimensions; an unknown
  dimension is a 400, never silently ignored.
- `direction` cannot be combined with Signal Coverage (§A.4) — the field is
  absent from that response rather than zero.
- Breakdown rows are ordered **deterministically**: by the dimension's
  frozen vocabulary order where one exists (timeframes, target levels,
  dispositions, lifecycle states), otherwise lexicographically by key.
  Ties never depend on database row order.
- The signal-level list endpoint, if built, paginates with a stable
  `(sealed_at, forward_signal_id)` cursor — not offset, which drifts as
  new signals are sealed.

### B.5 Tests the slice must carry

- **Correctness** — each metric against hand-computed fixtures, including
  a zero denominator, a single settled target, all-`OPEN`, and an
  `AMBIGUOUS`-only population.
- **Identity** — historical figures match the sealed report byte-for-byte
  where quoted; `report_hash` is surfaced and verified; no recomputation
  drift.
- **Duplicate handling** — repeated opportunities with the same
  idempotency key appear **once** in the denominator; a retried ingestion
  does not double-count a target.
- **Historical/forward separation** — a boundary test asserting the
  forward service imports nothing from `app/historical_evaluation` and the
  historical service nothing from `app/forward_tracking`; a test asserting
  no response type can hold both classes; and the existing A10 guard
  ("A10 produces `HISTORICAL_SIMULATED` evidence only") left untouched.
- **Forbidden-metric guard** — a test asserting no endpoint, response
  field or UI string exposes a win rate, a global accuracy number, PnL,
  Sharpe, expectancy or a cross-class aggregate.
- **Suppression** — below the forward threshold, `value` is present in the
  payload but `insufficient_evidence` is `true` and the UI renders no
  number.

---

## C. Performance UI design

### C.1 What already exists

The Next.js app router carries five pages — `/` (Analysis),
`/signal-ai`, `/scanner`, `/history`, `/history/[id]`, `/chart-review` —
with API routes under `apps/web/app/api/**` proxying the engine, and
components grouped per feature (`analysis`, `scanner`, `history`,
`chart-review`, `signal-ai`, `markets`) over a shared `ui` primitive set
and `app-shell/AppShell.tsx` holding the nav.

A12 therefore adds **one** nav entry and reuses the existing shell,
primitives, typography and dark palette. No new design system, no second
chart library if one is already in use, no parallel layout.

### C.2 One Performance page

`/performance`, a single page with two **clearly separated, never merged**
sections. Separation is visual and structural: distinct section headers,
distinct evidence-class badges, and no chart axis, table or total shared
between them.

```
Performance
├─ Evidence class selector — Historical (2022–2024) | Forward (live)
│   (a selector between two sections, never a blend; no "both" option)
├─ Section: HISTORICAL_SIMULATED  [badge] [window 2022-01-01 → 2025-01-01]
│   ├─ Target population selector — crypto TP1 | TP2 | TP3 | cross-asset PRIMARY
│   ├─ Metric cards: Signal Coverage · TP-vs-SL · Resolution Rate · sample size
│   ├─ Context: expired · ambiguous · insufficient-data
│   ├─ Warnings: low-sample · insufficient-resolution · funnel · by-design NEWS
│   └─ Breakdown table by dimension (coverage hidden on `direction`)
└─ Section: FORWARD_OBSERVED  [badge] [window first → last observed]
    ├─ Target population selector (same geometry, separate data)
    ├─ Metric cards — value, or "insufficient evidence" below threshold
    ├─ Context: open (pending) · expired · ambiguous · insufficient-data
    ├─ Provenance: providers actually present, policy versions
    └─ Breakdown table by dimension
```

Every metric card shows the **value or the insufficient-evidence state**,
the **numerator / denominator**, the **sample size as a number**, the
**evidence-class badge** and, for historical, the **window**. TP-vs-SL is
rendered only in a card group that also renders its Resolution Rate and
sample size, so the §13.1 pairing cannot be broken by a layout change.

### C.3 Modest Analyze-page enhancement

One addition to the existing Analysis page: a **forward-signal status
strip** for the decision currently displayed, when that decision produced
a sealed signal. It shows the lifecycle state, the per-target
`ForwardTargetState` with its target level, the first admissible market
key and the expiry — all raw A11 facts.

**No rate appears on the Analyze page.** No coverage, no TP-vs-SL, no
resolution rate, nothing aggregated. A single decision has no sample size,
and a per-decision rate is the error §13.1 exists to prevent.

### C.4 States

| State | Trigger | Treatment |
|---|---|---|
| Loading | request in flight | skeletons matching final layout; no spinner-over-stale-numbers |
| Empty | no decisions observed yet | "No forward observations yet" + what would create one |
| Insufficient data | denominator 0 or below threshold | explicit copy + counts; **no value, no bar, no colour** |
| Pending | targets still `OPEN` | "Pending — not yet settled" + count; never shown as 0% |
| Error | engine unavailable | sanitized message + retry; never a partial number presented as complete |

**No mock, placeholder or illustrative performance value is rendered at
any time, in any state, including loading.** Skeletons are shapes, not
sample numbers.

### C.5 Responsive, visual language, accessibility

- **Desktop** — two-column metric grid, breakdown table full width.
  **Tablet** — single-column cards, table horizontally scrollable with a
  sticky first column. **Mobile** — stacked cards, breakdown collapsed to
  an accordion per dimension value; no horizontal page scroll.
- Dark professional VSignal language: existing palette, type scale and
  spacing tokens. Evidence-class badges are visually distinct but
  **never the only carrier of meaning** — the class is also written out.
- Charts are **accessible or absent**: every chart has an equivalent data
  table, series are distinguished by shape or label as well as colour,
  axes and units are labelled, and no information is colour-only. Tables
  use real `<table>` semantics with scope'd headers and a caption naming
  the population, window and evidence class. Interactive controls are
  keyboard reachable with visible focus, and the selectors are labelled
  radio groups rather than unlabelled toggles.
- Numbers are rendered at a fixed precision with the sample size adjacent,
  so a rate can never be read without its denominator.

---

## D. Work breakdown

### D.1 Slices

| Slice | Scope | Deliverables | Non-goals | Acceptance gate |
|---|---|---|---|---|
| **A12A** | this design | `docs/A12_PERFORMANCE_ANALYTICS_DESIGN.md`; metric contracts; open questions answered | no code of any kind | external review `PASS`; every §D.4 question decided by the reviewer, not the implementer |
| **A12B** | engine aggregation + API | read-only historical reader; forward SQL aggregation; typed responses; the two endpoints; the §B.5 test suite | no UI; no migration, table or cache; no combined endpoint; no signal list if deferred | all §B.5 tests green; full engine suite green; a test proving no cross-class arithmetic exists; no schema diff |
| **A12C** | Performance page + Analyze strip | `/performance`; one nav entry; metric cards, breakdowns, warnings, all five states; Analyze status strip | no new page beyond `/performance`; no rate on Analyze; no mock values; no new design system | web unit + Playwright green; axe/a11y pass on the page; visual check at the three breakpoints; a test asserting no forbidden metric string ships |
| **A12D** | hardening + closeout | accessibility and empty/error polish; evidence report; review checklist; decision record | no new metric; no new surface; no scheduler; no production activation | external acceptance; `§13.1` compliance audited surface by surface |

### D.2 Boundaries that hold across all four

No model retraining. No feature, strategy, router or risk change. No
provider request from A12 code. No trading. No scheduler, worker or
polling. No production activation and no change to
`VSIGNAL_FORWARD_TRACKING_ENABLED`. No A13 operational work. The A10
sealed report and the A11 tables, identities and policies are untouched;
A12 reads them and nothing more.

### D.3 Explicit non-goals for A12 as a whole

A global accuracy figure; a win rate; profitability, PnL, Sharpe,
expectancy or profit factor; any predictive or future-performance claim;
any cross-population aggregate; a public performance API for third
parties; alerting or notification; export of raw evidence to a
third-party analytics tool.

### D.4 Unresolved contract questions — recommendations, not decisions

1. **Does `SURFACE_NOT_TRACKABLE` belong in the forward coverage
   denominator?** It is a genuine candidate the system observed, but
   cross-asset `D1` and `DAILY_REFERENCE` are structurally untrackable, so
   including it depresses coverage for a by-design reason.
   *Recommendation:* **include** it — a denominator that excludes
   inconvenient candidates is not a denominator — and require a
   by-design note, exactly as §13.1 already does for the NEWS slice's
   zero-eligible case, plus a secondary "trackable-surface coverage"
   breakdown that states its own narrower denominator. **Decision needed.**
2. **`FORWARD_MIN_RESOLVED_FOR_RATE`.** *Recommendation:* **30** settled
   targets per population before any rate value is rendered, with counts
   shown below that. 30 is a display convention, not a significance claim,
   and should be stated as such wherever it appears. **Decision needed.**
3. **Is `EXPIRED` "settled"?** *Recommendation:* **yes** — it is a
   terminal state reached on complete evidence, so it belongs in
   `settled` and therefore in the Resolution Rate denominator, while
   entering neither side of TP-vs-SL. **Decision needed.**
4. **`AMBIGUOUS` and `INSUFFICIENT_DATA`.** *Recommendation:* settled but
   **not resolved** — in the Resolution Rate denominator, excluded from
   TP-vs-SL, and surfaced as named context counts rather than folded into
   an "other" bucket, since they mean different things (same-bar conflict
   versus incomplete evidence). **Decision needed.**
5. **Forward coverage numerator.** *Recommendation:* **at least one target
   terminal**, as in §A.4. The alternative — *all* targets terminal —
   would make a crypto candidate ineligible until TP3 resolves, which for
   a POSITION-style plan could be a month. **Decision needed.**
6. **Does the signal-level endpoint ship in A12B or A12C?**
   *Recommendation:* **A12C**, with the page that consumes it, so A12B
   stays a pure aggregation slice and the endpoint is not built
   speculatively. **Decision needed.**
7. **Should forward metrics be shown at all while only one observation
   exists?** *Recommendation:* **yes, as counts and context with every
   rate suppressed**, because hiding the section entirely would make the
   forward population invisible and tempt a future reader to fill the gap
   with the historical one. The page should say plainly that forward
   evidence is early. **Decision needed.**
8. **Historical recomputation.** *Recommendation:* **never recompute** —
   read the sealed artifact and display `report_hash` beside the figures,
   so the published numbers and the displayed numbers are provably the
   same. **Decision needed** only if the reviewer wants a recomputation
   path for cross-checking.

### D.5 A12A acceptance checklist

- [ ] Both evidence classes defined, with window, source, policy and
      identity, and the five-layer separation stated.
- [ ] Only the four §13.1 metrics defined; definitions match the spec
      verbatim.
- [ ] Source population, filters, denominator eligibility, terminal-state
      treatment and NULL behaviour specified for **each** metric, in
      **both** populations.
- [ ] The forward denominator is explicitly **not** derived from
      successfully tracked signals.
- [ ] Per-family target geometry kept separate; no "all targets" option
      anywhere.
- [ ] Every forbidden metric restated and no design element implies one.
- [ ] No rate derived from the Run #2 observation; suppression rule
      specified.
- [ ] Low-sample, insufficient-resolution, by-design and funnel warnings
      carried forward; *insufficient* distinguished from *zero* and from
      *pending*.
- [ ] Read-only access; no migration, table or cache proposed without a
      documented necessity.
- [ ] Dimensions, filters, deterministic ordering and pagination
      specified; `direction` excluded from Signal Coverage.
- [ ] Provenance and evidence-class labelling mandatory in every response.
- [ ] Test obligations named: correctness, identity, duplicates,
      separation, forbidden-metric, suppression.
- [ ] Exactly one new page; existing UI inspected; no redundant or
      overlapping page; Analyze enhancement carries no rate.
- [ ] All five UI states defined; no mock values in any state.
- [ ] Responsive, dark-professional and accessibility requirements stated.
- [ ] A12A–A12D boundaries, deliverables, non-goals and gates given.
- [ ] Open questions raised with recommendations rather than decided.
- [ ] A10 and A11 contracts protected; no retraining, provider request,
      trading, scheduler, production activation or A13 work.
