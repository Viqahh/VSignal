# A12 — Final review checklist

Surface-by-surface compliance against `docs/PRODUCT_DECISION_SUPPORT_SPEC.md`
§13.1 and the A12A acceptance rules (`docs/A12_PERFORMANCE_ANALYTICS_DESIGN.md`).

Author-side evidence only. **The external acceptance boxes are
deliberately unchecked** — A12D does not self-accept, and A12 is not
complete until an independent reviewer marks them.

Legend: `[x]` verified by the author with the evidence named ·
`[ ]` not verified / not applicable to the author · `NOT_RUN` could not
execute in this environment, which is not a pass.

---

## 1. §13.1 — the A10B5 historical evidence boundary

### 1.1 Only the permitted metrics are surfaced

- [x] **Signal Coverage** — published as the report publishes it; absent where the report publishes no candidate denominator · *engine `test_a12d_integration`, web `performancePage.test.tsx`*
- [x] **TP-vs-SL** — `tp_hit / (tp_hit + sl_hit)`, carried verbatim from the artifact · *A12D authentic-metric test*
- [x] **Resolution Rate** — `(tp_hit + sl_hit) / settled`, carried verbatim
- [x] **Sample size** — shown as a number on every card and cell
- [x] **Expiry, ambiguity and insufficient-data context** — present as counts, with the two rates the report publishes
- [x] **No other metric is computed anywhere.** The browser derives no value; the endpoint restates none · *contract parity over 26 real rows*

### 1.2 Required whenever any of the above is shown

- [x] `HISTORICAL_SIMULATED` label on **every** surface — badge, evidence-status card and provenance
- [x] The 2022–2024 window stated explicitly — header line and provenance, equal to the artifact's own values
- [x] Target population named explicitly, never a default aggregate — on the header, the status card and the table caption
- [x] Crypto `risk-v0.3` TP1 / TP2 / TP3 kept separate from each other — separate requests, never averaged
- [x] Cross-asset `CROSS_ASSET_PRIMARY_TARGET` PRIMARY kept separate from the crypto levels — separate population, rejected if paired with a crypto level
- [x] **TP-vs-SL never displayed alone** — rendered only by the group that also renders Resolution Rate and sample size; no component renders it by itself · *asserted in both suites, and walked over every real published row*

### 1.3 Forbidden — none present

- [x] No global "VSignal Accuracy" number, and no cross-population average
- [x] No win rate — the term appears only inside a required denial, which the forbidden-word scans assert is present and then exclude
- [x] No profitability claim
- [x] No predictive accuracy or future-performance claim
- [x] No PnL, Sharpe, expectancy or profit factor
- [x] **No candidate-weighted pooled figure presented as representative of each timeframe** — every dimension but `timeframe` carries a note that a row may combine timeframes, that availability and weighting vary by instrument and strategy, and that the timeframe breakdown *replaces* this one rather than filtering the selected row *(gap found in A12D; wording corrected at D206 after independent review — it asserts no timeframe count, no dominant timeframe and no share, and quotes no research figure)*
- [x] The note stays true for an instrument whose accepted evidence is a single timeframe — SPX and DJI are `D1` only, the forex cells exclude `H4`, the XAUUSD cells exclude `H4` and `D1`; §13.1's finest-timeframe dominance describes the **global candidate population**, not every subgroup · *regression covers a `D1`-only instrument row*
- [x] No surface implies that changing the breakdown dimension filters the selected row · *asserted on the note's own wording*

### 1.4 Research-boundary separation

- [x] No Phase 8 / R1 / 12A / 12R / R2A / R2B figure appears on the surface
- [x] A10B5 evidence is never blended with forward evidence · *a forward body contains no `HISTORICAL_SIMULATED`, `report_hash`, `dataset_version` or A10 window*

---

## 2. A12A §A — evidence and metric contracts

- [x] §A.1 Two populations, never blended — no combined option is offered, and the two are separate requests, sections, tables and provenance blocks
- [x] §A.2 Only the four permitted metrics, plus context
- [x] §A.2.1 One rate semantic — the engine's forward implementation is pinned to A10's by test; the browser computes none
- [x] §A.3 / §A.4 Denominators — coverage over candidate opportunities; TP-vs-SL over resolved; Resolution Rate over settled · *verified against real persisted facts*
- [x] §A.4.1 Coverage eligibility is geometry, not outcome
- [x] §A.4.2 `OPEN` and `INSUFFICIENT_DATA` are in no denominator, and the UI says so rather than leaving a blank
- [x] §A.4.3 Per-family target geometry kept apart — a crypto level is refused for cross-asset and vice versa
- [x] §A.6 Suppression — `value: null` below threshold, truthful counts, typed reason, `min_required` null exactly for `ZERO_DENOMINATOR`
- [x] §A.6 *Insufficient*, *zero* and *pending* have three distinct presentations · *a genuine zero renders `0E-12` from the engine and `0.0%` in the page*
- [x] §A.7 Worked examples hold against the real artifact

---

## 3. A12A §B.0 — exposure boundary

- [x] Implementation authorized; **public exposure is not**
- [x] Default-off, failing closed, in both the engine and the web app
- [x] Enforcement is route mounting, not UI hiding — the engine does not register the router; the page is a framework 404
- [x] Process-environment activation only, with the D201 correction: `.env*` cannot enable the web gate, proved against Next's real loader
- [x] No `NEXT_PUBLIC_` form of any gate
- [x] No public `/api/performance/**` proxy — structurally asserted, and no browser request reaches the engine
- [x] No alternate route — 12 guessed paths 404 with the surface enabled; `/performance/` is a 308 canonicalisation, not a handler
- [x] Historical gated identically to forward — one router, one gate
- [x] §B.0.2 Disclosure floor — refuses **instead of** counts, enforced in the aggregation layer, narrowing filters refused, sub-floor breakdown rows omitted and the whole breakdown refused rather than leaving a reconstructable gap
- [x] §B.0.3 Boundary tests present and green
- [ ] **Access and publication policy approved** — *outstanding; A13 owns it*
- [ ] **Reachability of an enabled deployment restricted** — *outstanding; outside what the application can verify*

## 4. A12A §B — backend

- [x] §B.1 Read-only; no new storage; row counts unchanged across reads
- [x] §B.1.1 The sealed artifact is **mounted**, never fetched; a URL path is refused
- [x] §B.2 Two endpoints, never one
- [x] §B.2.1 Forward target states come from replay, not from SQL or event-type counts
- [x] §B.2.2 Signal-detail endpoint deferred — none exists
- [x] §B.3 / §B.5 Response contract — typed suppression triple; no serialized response carries a numeric value alongside `suppressed: true`
- [x] §B.4 Dimensions, filters and ordering — allowlisted, deterministic, and the page preserves the server's order
- [x] Dual-hash verification on every load, with a same-length tampered file taking the surface down

## 5. A12A §C — UI

- [x] §C.2 One page, one nav entry, two never-merged sections
- [x] Metric cards carry value-or-state, numerator/denominator, sample size, evidence badge and window
- [x] §C.3 Analyze-page strip deferred — not implemented
- [x] §C.4 Loading (skeletons, no digits), error, withheld and insufficient states all usable
- [x] §C.4 **Deviation recorded:** *empty* and *insufficient* share one presentation for forward evidence, because the backend refuses both identically and must — distinguishing them would disclose which case applies
- [x] §C.5 Responsive at 320–1440px with no horizontal page scroll; tables scroll inside named, keyboard-reachable regions
- [x] §C.5 Charts accessible or absent — **absent**, because a share of a total is a rate the engine never published
- [x] §C.5 Real `<table>` semantics, scope'd headers, captions naming population, window and evidence class
- [x] §C.5 Labelled controls, keyboard operable, visible focus
- [x] axe-core over six states: zero WCAG 2.1 A/AA violations, no rule disabled

## 6. A12A §D — scope

- [x] §D.1 A12A design, A12B backend, A12C UI, A12D hardening and closeout — all delivered
- [x] §D.2 Boundaries held across all four slices
- [x] §D.3 Non-goals respected — no new metric, no unsupported filter, no fabricated chart, no second page, no authentication system, and no per-signal disclosure channel of any shape

---

## 7. Evidence quality

- [x] Historical integration run against the **authentic** artifact, with both digests recomputed from its bytes
- [x] Forward integration run against **real persisted A11 rows** in a disposable PostgreSQL
- [x] Backend↔frontend contract parity verified on six real responses covering 26 published rows
- [x] No historical or forward metric value is committed to Git
- [x] Zero provider requests; no production database, retained smoke evidence or unverified instance touched
- [x] `NOT_RUN` items named with their blockers rather than reported as passes

---

## 8. External acceptance — to be completed by the reviewer

- [ ] Independent review of the A12D branch
- [ ] Confirmation that no §13.1 obligation is unmet on any surface
- [ ] Confirmation that both gates remain default-off and unexposed
- [ ] Confirmation that the `NOT_RUN` and open items are accurately stated
- [ ] A12D accepted
- [ ] **A12 accepted overall** — *not to be marked by the author*
