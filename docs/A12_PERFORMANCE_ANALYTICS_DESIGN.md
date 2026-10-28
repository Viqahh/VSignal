# A12 — Performance Analytics + Product UI: design

**Status: `A12A DESIGN / FINAL REVIEW PENDING` (revised at D198 and
D199). Nothing here is implemented, and nothing here authorizes publishing
analytics — see §B.0.** This document is the A12A deliverable. It proposes;
it decides nothing that the frozen contracts already decide.

**Revision history.** D197 published the first draft. External review
returned `CHANGES REQUIRED` with five P1 findings and one P2, and decided
the eight open questions; **D198 applies all of them**. A second review
then found that the aggregate endpoints were still proposed against an
application with no authorization layer, where narrow filters make an
aggregate a per-signal disclosure; **D199 adds the §B.0 exposure boundary
and reconciles §B.3/§B.5 with §A.6**. Where a decision
overturned the first draft — notably the coverage numerator (Q5) and
`INSUFFICIENT_DATA`'s exclusion from `settled` (Q4) — **the superseded
wording is marked in place rather than silently replaced**, so the change
is auditable. §D.4 is now a decision table, not a list of open questions.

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

#### A.2.1 One rate semantic, two implementations (P1-3)

> **Corrected at D198.** The first draft said A12 would "reuse
> `aggregation.Rate`" for **both** populations while also forbidding a
> forward production import from `app/historical_evaluation`. Those two
> statements cannot both hold. The contradiction is resolved in favour of
> the separation, because the separation is the accepted contract and the
> code reuse was only a convenience.

`app.historical_evaluation.aggregation.Rate` already encodes exactly the
semantics both populations need: a zero denominator is `None` — never
`0`, never `100%`, never `NaN` — and a rate cannot be transported without
its sample size.

**Resolution:**

- the **historical** read path uses `aggregation.Rate` as it already does.
  **The A10 module is not modified, moved, generalized or re-exported**;
- the **forward** path declares its own minimal rate type in
  `app/forward_tracking/` (or an A12 forward module beside it) with
  **identical** semantics: `Decimal` arithmetic, `ROUND_HALF_EVEN`, the
  same quantization exponent, `None` on a zero denominator, and the same
  `value / numerator / denominator / sample_size` payload shape, extended
  with the `suppressed` / `suppression_reason` / `min_required` fields from
  §A.6;
- **production imports stay separate in both directions.** A boundary
  test asserts no module under `app/forward_tracking/` imports
  `app/historical_evaluation`, and A10's existing converse guard stays;
- **tests may compare their math, and must.** A **test-only parity pin**
  asserts the two implementations agree over a shared table of
  `(numerator, denominator)` cases — including `0/0`, `1/3` (a
  round-half-even boundary), `2/3`, `1/1` and large values — so the
  forward copy cannot silently drift from the accepted definition. This is
  the pattern already accepted in D169 for the cross-asset contract
  versions: declare locally, pin by test.

The duplication is ~20 lines and is the smaller cost. Importing the
historical module into a forward production path would breach the §9
separation and the A10B6 Caveat R2 provider boundary for the sake of
avoiding a dataclass, and generalizing `Rate` into a shared module would
mean editing accepted A10 code to serve A12 — both worse.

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
and left the denominator decision to A12 (§8). **Revised at D198** after
external review; the superseded wording is noted inline so the change is
visible rather than silent.

#### A.4.1 Signal Coverage — eligibility is geometry, not outcome

> **Corrected at D198 (P1-1).** The first draft defined
> `outcome_eligible` as a `TRACKED_SIGNAL` with **at least one terminal
> target**. That was wrong: it made *eligibility* depend on later outcome
> completion, so a perfectly well-formed signal that had not yet resolved
> counted against coverage. A10's meaning is the opposite — **complete,
> actionable signal geometry is eligible at seal time**, before any
> resolution. Coverage measures how many candidate decisions produced a
> trackable plan; it is not a resolution metric.

- **Denominator — `total_candidate_opportunities`:** **every row in
  `forward_decision_opportunities`** within the explicitly selected
  candidate population, across **all five** observed dispositions:
  `TRACKED_SIGNAL`, `NO_TRADE`, `ANALYSIS_UNAVAILABLE`,
  `SURFACE_NOT_TRACKABLE`, `PLAN_ALREADY_EXPIRED`. One row per accepted
  decision slot, which the store guarantees by its own idempotency key, so
  retries and concurrent duplicates cannot inflate it.
  **The denominator is never replaced by tracked signals alone.** That is
  the whole reason §7.0 exists; coverage computed over `TRACKED_SIGNAL`
  rows would be ≈1 by construction and would mean nothing.
- **Numerator — `outcome_eligible`:** a **valid `TRACKED_SIGNAL`
  opportunity that references its sealed signal**, with the complete
  target geometry its family requires. **`OPEN` signals are included.**
  Eligibility is settled at seal and never revised by what the market
  later does.
- **Pending and open counts are reported separately**, never folded into
  or subtracted from coverage: `open_targets`, and
  `signals_with_no_terminal_target`. A reader can see how much of an
  eligible population is still unresolved without that fact distorting the
  coverage ratio.
- Coverage is **candidate-level**, exactly as historical coverage is, and
  is never computed per target.
- `SURFACE_NOT_TRACKABLE` **is included** in the denominator (D198 Q1),
  with mandatory by-design context naming it: cross-asset `D1` and
  `DAILY_REFERENCE` are structurally untrackable, so their presence
  depresses coverage for a reason that is a contract, not a failure —
  the same treatment §13.1 already gives the NEWS slice's zero-eligible
  case. A secondary **trackable-surface coverage** breakdown states its
  own narrower denominator explicitly.

#### A.4.2 Resolved, settled, and what is neither

> **Corrected at D198 (P1-2).** The first draft put
> `INSUFFICIENT_DATA` inside `settled`. It is not settled: it is an
> explicit statement that the evidence was never complete enough to
> decide, and counting it in a Resolution Rate denominator would make
> missing evidence look like a weak result.

Over target rows, per target population:

```
resolved          = TP_HIT + SL_HIT
settled           = resolved + EXPIRED + AMBIGUOUS
Resolution Rate   = resolved / settled
TP-vs-SL          = TP_HIT / resolved
```

- **`EXPIRED` is settled but not resolved** (Q3) — a terminal state
  reached on complete evidence through the horizon.
- **`AMBIGUOUS` is settled but not resolved** (Q4) — one bar held both
  barriers on the signal's own timeframe, which is a real, decided
  outcome under `forward-outcome-policy-v0.1`.
- **`INSUFFICIENT_DATA` is not settled** (Q4) and **`OPEN` is not
  settled**. Both are reported as named context counts, never in a
  denominator, never in an "other" bucket, and never as zero performance.
- **TP-vs-SL is never displayed without its Resolution Rate and sample
  size** — §13.1, unchanged.

**These are not a parallel definition: they are the accepted historical
one.** `app.historical_evaluation.aggregation.target_metrics_for()` already
computes exactly this:

```python
resolved = counts["tp_hit"] + counts["sl_hit"]
settled  = resolved + counts["expired"] + counts["ambiguous"]
"tp_vs_sl":        _rate(counts["tp_hit"], resolved)
"resolution_rate": _rate(resolved, settled)
```

`insufficient_data` appears nowhere in that `settled`, which is how the
first draft was shown to have diverged from the accepted meaning. The
forward definitions above now match it term for term, and the §A.2.1
parity pin tests that they agree numerically.

A10 additionally computes `expired_rate` and `ambiguous_rate`, both over
`settled`. A12 surfaces both as **context rates** under §13.1's
"supporting expiry, ambiguity and insufficient-data context", subject to
the same Resolution-Rate threshold, since they share its denominator.
`insufficient_data` has no rate — it is a count, because it has no
honest denominator.

#### A.4.3 Per-family target geometry, kept apart

| Family | Policy | Stored `target_level` | Presented as |
|---|---|---|---|
| Crypto | `risk-v0.3` | `"1"`, `"2"`, `"3"` | **TP1, TP2, TP3** — three separate populations |
| Cross-asset | `cross-asset-risk-v0.1` | `"PRIMARY"` | **PRIMARY** — its own population |

> **P2 (D198): the stored identifier and the presented label are not the
> same string.** A11's forward stores use `"1"`, `"2"`, `"3"`; the
> historical UI vocabulary is `TP1`/`TP2`/`TP3`. A12 therefore carries one
> explicit, total presentation mapping — `{"1": "TP1", "2": "TP2",
> "3": "TP3"}` for crypto and identity for cross-asset `PRIMARY` — applied
> **only at the presentation boundary**. Every stored identifier is
> preserved unchanged in the database, in the API payload's
> `target_level`, and in any export; the label travels beside it as
> `target_label`, never instead of it. A test asserts the mapping is total
> over `CRYPTO_TARGET_LEVELS`, that it never maps a cross-asset level, and
> that no crypto label can appear in a cross-asset population or vice
> versa.

There is **no "all targets" option** anywhere in the API or the UI.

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
- **any rate derived from the Run #2 smoke observation.** With one
  resolved target, TP-vs-SL would evaluate to `0/1 = 0.000`. Rendering
  that as a rate would be the single most misleading number this product
  could show, and §A.6 forbids it **in the response body**, not merely in
  the UI.

### A.6 Display thresholds, and "insufficient" ≠ "zero" ≠ "pending"

Historical thresholds are unchanged: **low-sample warning below 10,000
resolved outcomes** (a conservative display threshold, *not* a claim of
statistical significance), **insufficient-resolution warning below a 90%
Resolution Rate**, a **by-design note** on any NEWS slice, and a **funnel
note** wherever crypto Signal Coverage appears.

Forward evidence is small and needs a harder rule. **Each rate is
suppressed against its own denominator** (D198 Q2), at a recommended
threshold of **30**:

| Metric | Threshold applies to | Suppressed below |
|---|---|---|
| TP-vs-SL | **resolved** targets | 30 resolved |
| Resolution Rate | **settled** targets | 30 settled |
| Signal Coverage | **candidate opportunities** | 30 candidates |

**30 is a display convention. It is not statistical significance**, and
every surface that mentions it says so.

> **Corrected at D198 (P1-2).** The first draft returned the computed
> percentage in the response and relied on the UI to hide it. That is not
> a safeguard: any other client, a copied payload or a future chart would
> render it. **Below threshold the public response carries no computed
> percentage at all** — `value` is `null`, the honest counts are present,
> and a machine-readable reason says why:
>
> ```json
> {"value": null, "numerator": 0, "denominator": 1, "sample_size": 1,
>  "suppressed": true, "suppression_reason": "BELOW_MIN_RESOLVED",
>  "min_required": 30}
> ```
>
> `value: null` therefore means *either* a zero denominator *or*
> suppression, and `suppression_reason` distinguishes them
> (`ZERO_DENOMINATOR`, `BELOW_MIN_RESOLVED`, `BELOW_MIN_SETTLED`,
> `BELOW_MIN_CANDIDATES`). No code path computes a displayable percentage
> that the response then withholds.

**Insufficient, zero and pending are three distinct states and never share
a presentation:**

| State | Meaning | Rendering |
|---|---|---|
| *insufficient evidence* | zero denominator, or below its threshold | "Insufficient evidence — N of 30" · no value, no bar, no colour |
| *zero* | denominator at or above threshold, numerator genuinely 0 | `0.0%` with sample size |
| *pending* | targets still `OPEN`, or signal has no terminal target | "Pending — not yet settled", with the count |

### A.7 Resolved metric contracts, with worked examples

One table, so no reader has to reassemble the rules from prose. All
figures are **illustrative arithmetic over the definitions above**, not
observations.

| Metric | Numerator | Denominator | Excluded entirely | Threshold |
|---|---|---|---|---|
| Signal Coverage | valid `TRACKED_SIGNAL` opportunities referencing sealed signals, **including `OPEN`** | all five dispositions in the selected candidate population | nothing — the population is the denominator | ≥30 candidates |
| Resolution Rate | `TP_HIT + SL_HIT` | `resolved + EXPIRED + AMBIGUOUS` | `INSUFFICIENT_DATA`, `OPEN` | ≥30 settled |
| TP-vs-SL | `TP_HIT` | `resolved` | `EXPIRED`, `AMBIGUOUS`, `INSUFFICIENT_DATA`, `OPEN` | ≥30 resolved |

**Worked cases.** `SC` = Signal Coverage, `RR` = Resolution Rate,
`TvS` = TP-vs-SL.

| # | Population | SC | RR | TvS | Context reported |
|---|---|---|---|---|---|
| 1 | **1 OPEN eligible plan** — 1 `TRACKED_SIGNAL`, target `OPEN`; 0 other dispositions | numerator 1, denominator 1 → **suppressed**, `BELOW_MIN_CANDIDATES`, `1 of 30` | settled 0 → **`ZERO_DENOMINATOR`** | resolved 0 → **`ZERO_DENOMINATOR`** | `open_targets: 1`, `signals_with_no_terminal_target: 1`, state **pending** |
| 2 | **1 SL_HIT** — the Run #2 shape: 1 `TRACKED_SIGNAL`, `PRIMARY: SL_HIT` | 1/1 → **suppressed** | resolved 1, settled 1 → **suppressed**, `BELOW_MIN_SETTLED` | `TP_HIT 0 / resolved 1` → **suppressed**, `BELOW_MIN_RESOLVED`; **`0.000` is never emitted** | `resolved: 1`, `tp_hit: 0`, `sl_hit: 1` |
| 3 | **30 settled, only 1 resolved** — 1 `TP_HIT`, 0 `SL_HIT`, 20 `EXPIRED`, 9 `AMBIGUOUS` | per its own candidate count | resolved 1 / settled 30 → **`0.033` displayed**, with the **insufficient-resolution warning** (far below 90%) | resolved 1 → **suppressed**, `BELOW_MIN_RESOLVED` | `expired: 20`, `ambiguous: 9` |
| 4 | **EXPIRED and AMBIGUOUS only** — 18 `EXPIRED`, 14 `AMBIGUOUS`, no `TP_HIT`/`SL_HIT` | per its own candidate count | resolved 0 / settled 32 → **`0.000` displayed** — a true zero, 32 ≥ 30 | resolved 0 → **`ZERO_DENOMINATOR`**, not `0%` | `expired: 18`, `ambiguous: 14` |
| 5 | **INSUFFICIENT_DATA only** — 40 targets, all `INSUFFICIENT_DATA` | per its own candidate count | settled **0** → **`ZERO_DENOMINATOR`** — 40 incomplete outcomes are *not* 40 settled ones | resolved 0 → **`ZERO_DENOMINATOR`** | `insufficient_data: 40`, state **insufficient evidence**, explicitly *not* zero performance |
| 6 | **Zero candidate denominator** — no opportunities in the selected population | 0/0 → **`ZERO_DENOMINATOR`**, `value: null` | `ZERO_DENOMINATOR` | `ZERO_DENOMINATOR` | all context counts 0; **empty**, not zero |

Case 4 against case 5 is the point of the correction: both have no
resolved outcomes, but case 4 has 32 decided outcomes and a genuine `0%`
resolution rate, while case 5 has nothing decided at all and must not
produce a rate.

---

## B. Analytics backend and API design

### B.0 Exposure boundary and publication authorization (P1, D199)

> **Added at D199.** The design proposed two aggregate endpoints while the
> application has **no authentication or authorization layer at all**
> (§B.2.2). Suppressing a percentage does **not** suppress the counts
> underneath it, and an aggregate narrowed by filters stops being an
> aggregate: with the current population of one signal, a forward response
> filtered to `EURUSD` / `M5` / `PRIMARY` **is that signal** — its
> instrument, timeframe, direction and outcome — no matter that the rate is
> withheld. Deferring the per-signal endpoint (§B.2.2) does not close that
> channel, because the aggregate route is the channel.

**Implementation is authorized; publication is not.**

1. **Building the aggregate API is in scope for A12B.** This section
   constrains where it may be *reachable*, not whether it may be written.
2. **Public exposure of forward analytics is not authorized by this
   design and is not implied by implementing it.** Authorization is a
   separate, explicit access-and-publication decision.
3. **Default-off, failing closed in any publicly reachable deployment**,
   until that decision is approved and recorded.
4. **A12 adds no authentication system.** A13 owns that. The control below
   is an availability gate, deliberately not an identity system, because
   building half an auth layer here would be worse than building none.

#### B.0.1 The enforcement boundary — route mounting, not UI hiding

A UI that declines to render, or an environment variable that only a
handler consults, is a convention. The boundary must be structural:

- **The forward analytics router is not mounted** unless an explicit,
  process-environment-only setting
  (`VSIGNAL_FORWARD_ANALYTICS_EXPOSED`, default **false**) is on at
  application startup. Not mounted means **every** path under it is a
  plain `404` from the framework — there is no handler to reach, so there
  is nothing to bypass by a trailing slash, a case variant, an alternate
  spelling, a differently-ordered query string or a future route added
  beside it.
- The setting is read from the **process environment only, never from a
  `.env` file** — the A11D P1-4 lesson (D182), where a shared local `.env`
  could otherwise turn an ordinary run into a production write. Here it
  would otherwise turn a developer's convenience into a public
  disclosure.
- **No web proxy route is created** under `apps/web/app/api/performance/**`
  for forward analytics until exposure is authorized. The browser then has
  no path to the engine for it even if the engine were reachable.
- **Historical analytics is gated the same way** and is *also* not
  automatically authorized (finding 7): its publication must satisfy the
  existing A10 evidence and claim restrictions in full — §13.1's
  `HISTORICAL_SIMULATED` label on every surface, the 2022–2024 window
  stated, the target population named, families kept separate, TP-vs-SL
  never without its Resolution Rate and sample size, and the warning set.
  Today **no product surface displays A10B5 metrics**, and this design
  does not change that by itself.
- **Development and testing may use a genuinely access-restricted
  environment** — a local instance, or a deployment that is not publicly
  reachable. "Not yet indexed" or "an unguessable path" is not access
  restriction.

#### B.0.2 Small slices must not become a per-signal channel (finding 8)

Default-off protects an unauthorized reader. It does nothing about an
authorized one, so the aggregation layer carries a second, server-side
control:

- a **minimum observed population per response**: a forward slice whose
  candidate population is below `FORWARD_MIN_POPULATION_FOR_DISCLOSURE`
  (recommend **the same 30**) returns a typed
  `POPULATION_BELOW_DISCLOSURE_FLOOR` refusal **instead of counts** —
  not zeroed counts, not rounded counts, no counts;
- the refusal is produced in the **aggregation layer**, so every caller of
  it inherits the floor and no endpoint, export or future breakdown can
  opt out;
- **filter combinations are bounded**: the API accepts filters from the
  §A.4.3 allow-list but refuses a combination that narrows below the
  floor, rather than answering it and trusting the caller;
- **breakdown rows below the floor are omitted with a count of omitted
  rows**, so a reader knows the table is incomplete without being handed
  the small cells. A dimension whose every row is below the floor returns
  the refusal rather than an empty table implying no data.

This is the distinction that matters: §A.6's suppression protects against
a *misleading rate*; §B.0.2 protects against *disclosure*. They are
different risks and neither substitutes for the other, which is why the
suppression rule alone was not enough.

#### B.0.3 Tests the boundary must carry

- **Default-off** — with the setting unset and with it explicitly
  `false`, every forward analytics path returns `404`, asserted over a
  table of path variants: exact, trailing slash, case variants, a
  nonexistent sub-path, and with query filters attached.
- **No alternate route** — a test enumerates the mounted routes and
  asserts **no route outside the gated router** returns forward analytics
  data, so a future endpoint cannot become a side door.
- **Process-environment only** — a subprocess test with a `.env`
  containing `VSIGNAL_FORWARD_ANALYTICS_EXPOSED=true` asserts the router
  stays unmounted, mirroring the accepted D182 regression.
- **Disclosure floor** — a slice below the floor returns the typed refusal
  and **no counts appear in the serialized body**; breakdown rows below
  the floor are absent and the omitted-row count is present.
- **Historical gating** — the historical surface is likewise unmounted by
  default, and when mounted every §13.1 requirement is present in the
  response.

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

#### B.1.1 Where the sealed historical artifact actually lives (P1-4)

> **Corrected at D198.** The first draft cited the sealed report at
> `/Users/viqahhh/VSignal-data/a10b5-production-v04/report.json` and said
> no more. That is a path on one developer's Mac. It does not exist on
> Vercel, in CI, or in any container, and a design that assumes it is a
> design that fails in deployment or — far worse — tempts someone to
> substitute an excerpt.

The artifact is **outside the repository and must stay outside it**:
**7,372,048 bytes**, file sha256
`6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`,
internal `report_hash`
`bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973`,
`status: COMPLETE`, `evidence_class: HISTORICAL_SIMULATED`.

**Provisioning.** The engine resolves the artifact from an explicit,
required setting — `VSIGNAL_A10B5_REPORT_PATH` (a readable local path) or
`VSIGNAL_A10B5_REPORT_URL` (a read-only object-store URL). There is **no
default and no fallback**: unset means the historical surface is
unavailable, which is a correct answer. In deployment the artifact is
mounted or fetched once at startup into a read-only location; the
developer path becomes one possible value of that setting rather than an
assumption baked into code.

**Identity verification, on every load.** The loader computes the file's
SHA-256 and compares it to the expected value, *and* re-derives the
internal `report_hash` by the accepted A10 rule and compares that too, and
checks `status == "COMPLETE"` and
`evidence_class == "HISTORICAL_SIMULATED"`. Both hashes are surfaced in
the API response and displayed beside the figures, so the numbers on
screen are provably the numbers in the sealed report.

**Fail closed, with no substitute.** If the artifact is **absent**,
unreadable, truncated, or either hash **mismatches**, the historical
endpoint returns a typed unavailable response —
`HISTORICAL_EVIDENCE_UNAVAILABLE` with the reason — and the UI shows the
historical section as unavailable. Specifically forbidden:
**no recomputation** from shards or anywhere else (Q8); **no mutation or
re-sealing**; **no synthetic, sample or partial stand-in**; and **no use
of the markdown excerpts in `docs/A10B5_PRODUCTION_RESULTS.md` or
`docs/A10B6_EXTERNAL_REVIEW_PACKET.md` as though they were the report** —
those are prose about the evidence, not the evidence, and a figure read
from them would carry no `report_hash` at all.

A degraded historical section is acceptable. A fabricated one is not.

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

#### B.2.1 Forward target states come from replay, not from SQL (P1-5)

> **Corrected at D198.** The first draft spoke of "target rows" as though
> a target-state table existed. **It does not.** A11's stores are
> event-sourced: `forward_outcome_events` is append-only, and
> `forward_signal_state` was deliberately **not** created (OQ-4) precisely
> because derived state must be reconstructible from the stream.

Aggregation therefore works like this, and only like this:

1. page over `forward_signals` joined to their `forward_decision_opportunities`
   row, in a deterministic `(sealed_at, forward_signal_id)` order;
2. load each signal's events in `sequence` order;
3. call the **accepted** `resolver.rebuild(signal, events,
   reference_time=…)` — unchanged, unforked, no reimplementation;
4. fold the resulting `ForwardTrackingSnapshot.target_states` into the
   counters of §A.4.2.

**Counting event rows is forbidden**, and this is the substance of the
finding, not a style preference. A `TARGET_RESOLVED` count would be wrong:
`LATE_EVIDENCE_IGNORED` events exist precisely because evidence arrives
after a terminal state; `EVIDENCE_CONFLICT` can supersede an earlier
fact; `STATE_CHANGED` is emitted more than once per signal; and only the
replay applies the frozen market-time ordering and gap-blocking rules that
decide which bar actually resolved a target. **The snapshot is the only
authority on a target state**, and `rebuild()` is the only way to get it.
A12 adds no second resolution path, so A12 cannot disagree with A11.

`reference_time` is the request instant, passed explicitly, so a run is
reproducible from `(stream, reference_time)` and two readers at the same
instant get the same answer. Responses state the `reference_time` they
used.

**Cost, stated honestly rather than cached away.** This is
O(signals × events) per request. At the current population — one signal,
27 events — it is trivial, and it stays comfortable for thousands of
signals. If the population ever outgrows a per-request replay, the answer
is **not** a quiet cache: it is the deferred `forward_signal_state`
derived store from A11 OQ-4, proposed with measurements, reviewed on its
own, and required to be rebuildable from the stream. §B.1's no-new-storage
rule holds until that review happens.

#### B.2.2 The signal-detail endpoint is deferred (P1-5, Q6)

```
GET /api/v1/performance/forward/signals/{forward_signal_id}   — DEFERRED
```

This would return one sealed plan's lifecycle, per-target states and
ordered event stream. **It is deferred, and on inspection the
recommendation is firmer than "A12C if convenient".**

Two blockers, both real:

1. **No authorization boundary exists to put it behind.** Inspecting the
   engine API and the web API routes found **no authentication or
   authorization layer at all** — the History routes carry an anonymous
   session header, which scopes data but authenticates nobody. A forward
   signal's event stream is a sealed trading plan with its entry, stop and
   target prices plus the evidence that resolved it. Exposing that
   unauthenticated, on a public deployment, would be a disclosure decision
   taken by omission.
2. **Analyze cannot identify the signal without one** — §C.3.

**Recommendation: do not build this endpoint in A12B or A12C.** Defer it,
and with it the Analyze strip, until an access-control boundary exists —
which is A13's operational scope. Aggregate metrics need no per-signal
endpoint, so A12's actual deliverable is unaffected.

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
  `sample_size`) plus the typed suppression triple from §A.6 —
  `suppressed: bool`, `suppression_reason: SuppressionReason | null`,
  `min_required: int | null`. **When `suppressed` is true, `value` is
  `null`** and the counts remain truthful. `suppression_reason`
  distinguishes `ZERO_DENOMINATOR` from `BELOW_MIN_RESOLVED`,
  `BELOW_MIN_SETTLED` and `BELOW_MIN_CANDIDATES`, so a zero denominator and
  a below-threshold denominator are never conflated; `min_required` is
  `null` for `ZERO_DENOMINATOR`, since no threshold applies;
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
- **Suppression, as a response contract** — asserted on the payload, not
  on the rendering:
  * below any threshold, `value` **is `null`** and `suppressed` is `true`
    (the earlier obligation said `value` was *present*; that was the §B.3
    inconsistency D199 fixes);
  * the counts — `numerator`, `denominator`, `sample_size` and every
    context count — remain **truthful** in an authorized response; nothing
    is zeroed or rounded to conceal a small population;
  * `ZERO_DENOMINATOR` and the three below-threshold reasons are
    **distinguishable** in the payload, and `min_required` is `null`
    exactly when the reason is `ZERO_DENOMINATOR`;
  * a **serialization test** asserts no serialized forward or historical
    response contains a numeric `value` alongside `suppressed: true`, over
    the §A.7 worked cases — so the guarantee survives a future field
    rename or a model refactor.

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

### C.3 Analyze-page enhancement — deferred, with the reason (P1-5)

> **Corrected at D198.** The first draft proposed a forward-signal status
> strip on the Analysis page without saying how that page would know
> *which* signal to show. On inspection there is no safe answer available
> inside A12, so the strip is **deferred** rather than specified
> optimistically.

**Why Analyze cannot currently identify its signal.** A11D's accepted
contract is that the v3 and cross-asset analysis **response bodies are
byte-identical with forward tracking on and off** — proven by test. So the
response carries **no `forward_signal_id`, and must not start carrying
one**: adding it would break the accepted contract and leak tracking state
into a public artifact.

Three ways to bridge that, and why two are rejected:

- **Recompute the identity in the browser** — *rejected.* It would
  duplicate `forward-opportunity-v0.1` / `forward-signal-v0.1` digest
  logic client-side, where it would drift from the server's and where the
  sealed preimage (including real target prices) is not available anyway.
  Identity logic lives in one place.
- **Add the id to the analysis response** — *rejected.* It breaks the
  byte-identical guarantee A11D was accepted on.
- **A server-side resolve step** — *the only sound shape.* The browser
  sends the decision coordinates it already legitimately has (surface,
  instrument, timeframe, trading style, requested strategy family, and the
  analysis anchor the response already contains), the **server** derives
  the frozen opportunity identity with the accepted function, looks up the
  opportunity and returns its `forward_signal_id` if one was sealed.
  Nothing is fabricated and no identity logic reaches the client.

That resolve step is still a read of tracking state, so it needs the same
authorization boundary as §B.2.2 — and none exists today.

**Recommendation: defer the Analyze strip to A13-gated work**, not A12C.
A12's Performance page delivers the analytics value without it, and
shipping an unauthenticated read of sealed plans to meet a design sketch
would be the wrong trade. If a reviewer wants the strip inside A12, the
prerequisite is an explicit access-control decision, taken first and
separately.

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
| **A12B** | engine aggregation + API | read-only historical reader; forward replay aggregation; typed responses; the two endpoints **behind the §B.0 default-off gate**; the disclosure floor; the §B.5 and §B.0.3 test suites | no UI; no migration, table or cache; no combined endpoint; no signal-detail endpoint; **no public exposure and no authentication system** | all §B.5 and §B.0.3 tests green; full engine suite green; tests proving no cross-class arithmetic, default-off unbypassable, and the disclosure floor enforced in the aggregation layer; no schema diff |
| **A12C** | Performance page (behind the gate) | `/performance`; one nav entry; metric cards, breakdowns, warnings, all five states; the target-label mapping | no new page beyond `/performance`; **no Analyze strip and no signal-detail endpoint** (deferred, §B.2.2/§C.3); no mock values; no new design system | web unit + Playwright green; axe/a11y pass on the page; visual check at the three breakpoints; a test asserting no forbidden metric string ships; a test asserting no suppressed percentage reaches the client |
| **A12D** | hardening + closeout | accessibility and empty/error polish; evidence report; review checklist; decision record | no new metric; no new surface; no scheduler; no production activation | external acceptance; `§13.1` compliance audited surface by surface |

### D.2 Boundaries that hold across all four

No model retraining. No feature, strategy, router or risk change. No
provider request from A12 code. No trading. No scheduler, worker or
polling. No production activation and no change to
`VSIGNAL_FORWARD_TRACKING_ENABLED`. **No authentication or authorization
system — A13 owns that — and no public exposure of forward or historical
analytics**, which stays default-off and failing closed until an explicit
access-and-publication policy is approved and recorded (§B.0). No A13 operational work. The A10
sealed report and the A11 tables, identities and policies are untouched;
A12 reads them and nothing more.

### D.3 Explicit non-goals for A12 as a whole

A global accuracy figure; a win rate; profitability, PnL, Sharpe,
expectancy or profit factor; any predictive or future-performance claim;
any cross-population aggregate; a public performance API for third
parties; alerting or notification; export of raw evidence to a
third-party analytics tool; **a per-signal disclosure channel of any
shape — endpoint, narrow filter, breakdown cell or export**.

### D.4 Contract questions — decided by the external reviewer at D198

All eight are now **decided**. They are recorded with the decision, not as
open items, and §A/§B/§C above have been reconciled to them. Where the
decision overturned the first draft, the superseded wording is marked in
place so the change is auditable.

| Q | Question | **Decision (D198)** | Effect on this design |
|---|---|---|---|
| 1 | Does `SURFACE_NOT_TRACKABLE` belong in the forward coverage denominator? | **Include it**, with explicit by-design context | §A.4.1 — included, by-design note mandatory, plus a secondary trackable-surface breakdown naming its own denominator |
| 2 | Forward display threshold | **30, applied to each rate's own denominator** — resolved for TP-vs-SL, settled for Resolution Rate, candidates for Signal Coverage; a display convention, **not** significance | §A.6 — per-metric thresholds; suppressed values absent from the response body |
| 3 | Is `EXPIRED` settled? | **Settled but not resolved** | §A.4.2 — in the Resolution Rate denominator, in neither side of TP-vs-SL |
| 4 | `AMBIGUOUS` and `INSUFFICIENT_DATA` | **`AMBIGUOUS` settled; `INSUFFICIENT_DATA` separately incomplete** | §A.4.2 — `INSUFFICIENT_DATA` removed from `settled`, reported as named context. **This overturned the first draft.** |
| 5 | Forward coverage numerator | **`TRACKED_SIGNAL` sealed plans are eligible regardless of terminal outcome** | §A.4.1 — eligibility is seal-time geometry; `OPEN` included; pending reported separately. **This overturned the first draft.** |
| 6 | Where does the signal-detail endpoint ship? | **A12C, conditional on safe identity lookup and access control** | §B.2.2 / §C.3 — no such boundary exists today, so it is **deferred** along with the Analyze strip, with the blocker named |
| 7 | Show forward metrics at tiny sample? | **Truthful counts and insufficient-evidence states, no rates** | §A.6, §C.4 — counts always, rates suppressed, three distinct states |
| 8 | Historical recomputation | **Read verified sealed artifacts only; never recompute** | §A.3, §B.1.1 — dual-hash verification, fail-closed, no excerpt substitution |

**Remaining judgement calls for A12B/A12C, flagged rather than assumed:**
whether the trackable-surface breakdown is a separate response block or a
filter (recommend a separate block, so its narrower denominator cannot be
mistaken for the headline one); and whether the forward window shown is
first/last *decision* or first/last *settled* instant (recommend decision
instants, since the coverage denominator is decision-scoped).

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
      overlapping page; the Analyze strip and signal-detail endpoint are
      deferred with their reason, not sketched.
- [ ] All five UI states defined; no mock values in any state.
- [ ] Responsive, dark-professional and accessibility requirements stated.
- [ ] A12A–A12D boundaries, deliverables, non-goals and gates given.
- [ ] Eight reviewer decisions (Q1-Q8) applied, with every superseded
      statement marked rather than silently replaced.
- [ ] Eligibility is seal-time geometry, not later outcome; `OPEN`
      signals counted; pending reported separately.
- [ ] `resolved` / `settled` / neither defined exactly; `INSUFFICIENT_DATA`
      and `OPEN` outside every denominator.
- [ ] Each rate suppressed against **its own** denominator at 30, stated
      as a display convention and not significance.
- [ ] **No suppressed percentage appears in the response body**; machine-
      readable suppression reasons distinguish zero-denominator from
      below-threshold.
- [ ] The `Rate` dependency contradiction resolved: forward-local type,
      A10 untouched, production imports separate, **test-only parity pin**.
- [ ] Sealed artifact provisioning, dual-hash verification and fail-closed
      unavailability specified; markdown excerpts explicitly not evidence.
- [ ] Forward target states obtained via the accepted `rebuild()` replay;
      event-row counting forbidden with the reason; cost stated rather
      than cached away.
- [ ] Signal-detail endpoint and Analyze strip deferred, with the missing
      authorization boundary named as the blocker.
- [ ] Aggregate API authorized for **implementation** in A12B while
      **public exposure is not authorized**; forward and historical
      analytics default-off and failing closed in any publicly reachable
      deployment.
- [ ] The boundary is **route mounting**, not UI hiding or an unenforced
      convention; process-environment-only; no web proxy route until
      authorized; no new authentication system (A13 owns it).
- [ ] A **disclosure floor** in the aggregation layer prevents small
      slices, selective filters, breakdown cells or exports from becoming a
      per-signal channel — a typed refusal instead of counts.
- [ ] Boundary tests named: default-off over path variants, no alternate
      route, process-environment-only, floor enforcement, historical
      gating with §13.1 fully present.
- [ ] §B.3 and §B.5 reconciled with §A.6: suppressed `value` is **null**,
      counts truthful, typed `suppressed` / `suppression_reason` /
      `min_required`, zero-denominator distinguishable from
      below-threshold, with a serialization test.
- [ ] Crypto `"1"/"2"/"3"` → `TP1/TP2/TP3` presentation mapping specified,
      stored identifiers preserved, mapping tested as total and
      family-scoped.
- [ ] A10 and A11 contracts protected; no retraining, provider request,
      trading, scheduler, production activation or A13 work.
