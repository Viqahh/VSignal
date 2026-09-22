# D141 — Full Product UI Refinement Review Checklist (D141 → D142 → D143, accepted D144)

**Status: `DONE / ACCEPTED` (D144).** The UI-refinement lineage is closed.

**Final review result: PASS · P0 = 0 · P1 = 0 · P2 = 0.**

Every earlier finding and its closure below is preserved verbatim — the
review history is the evidence, and D144 does not erase a finding merely
because it is now closed.

Reference: `docs/D141_PRODUCT_UI_REFINEMENT.md`. Accepted head:
`dbc7aef9e8443fbec66108222a468e306d63faf6` (D143), with CI run
`35727342430` `completed`/`success` on both `engine` and `web` for exactly
that SHA as the acceptance gate.

Acceptance is **presentation only**. It changes no engine, strategy, AUTO,
risk-calculation, NEWS, ReferenceQuote, scanner-backend, history
persistence, chart-review, API, BFF, historical-evaluation or research
semantics, and introduces no claim of guaranteed return, guaranteed TP,
validated probability, autonomous execution, global accuracy or
profitability.

## External VISUAL review of D141 + D142 — verdict

**P0 = 0 · P1 = 1 · P2 = 0** (the source review passed; this finding came
from independent production visual review)

- [x] **P1-1 CLOSED** *(D143)* — the `/` Analisis result still used the
      old flat-stat presentation, most visibly in `MarketOverviewCard`,
      `TechnicalAnalysisCard` and `RiskScenarioCard`, which rendered
      TP1/TP2/TP3 as three separate target rows. All three now follow the
      product hierarchy: primary context, compact secondary data, quiet
      provenance. Legacy risk leads with **Entry / Stop Loss (SL) / Take
      Profit (TP)** — Entry from `reference_entry`, SL from
      `decision.stop`, TP from the `level === 1` target — with
      `Bias Kandidat` separated from `Trade Setup`, diagnostics demoted,
      and TP2/TP3 kept in the contract but not displayed. Presentation
      only: the v1 contract is untouched and nothing from v3 was ported
      across.

*Closure claimed by the author; requires independent confirmation below.*

### External review of the D143 fixes

- [x] The Analisis result reads as the same product as `/signal-ai`
      without the two contracts having been merged.
- [x] Entry uses `reference_entry`; `analysis_price` is never promoted
      into Entry, and no Entry is shown when no reference entry exists.
- [x] Stop Loss uses `decision.stop`; Take Profit uses the `level === 1`
      target, renders `—` when absent, and never substitutes TP2/TP3.
- [x] TP2 and TP3 remain in the contract and in stored history artifacts,
      and appear nowhere in the interface.
- [x] A `NO_TRADE` final direction withholds the primary trio and keeps
      the candidate direction, final direction and risk reasons visible.
- [x] `/history/[id]` renders stored snapshots exactly, with no mutation
      and no change to persistence.
- [x] No contract field was dropped from Market Overview merely to
      simplify the card.

## External review of D141 — verdict

**P0 = 0 · P1 = 0 · P2 = 1**

- [x] **P2-1 CLOSED** *(D142)* — navigation active state used exact
      pathname equality, so `/history/[id]` marked no section current.
      Both navs now share one segment-safe rule: `/` matches only itself;
      every other destination matches its own path or anything under
      `${href}/`. `/history-other` therefore does not activate
      `/history`. Unit regressions cover `/`, each destination, a nested
      history id, a deeper history path, and the sibling-prefix case, on
      desktop and mobile.

*Closure claimed by the author; requires independent confirmation below.*

## D141 submission — author-completed

- [x] Hard start gate verified: clean tree, HEAD exactly
      `954963498e8a7d802ea44819391db29fd7be7dd5`, CI run `35717715213`
      `completed`/`success` on both `engine` and `web`.
- [x] UI audit performed before any code change; the shared visual
      language was established first, not page by page.
- [x] `pnpm lint`, `pnpm typecheck`, `pnpm build` clean;
      `pnpm test:run` **323 passed**; `pnpm test:e2e` **29 passed**.
- [x] `services/engine/app`, `services/engine/tests` and
      `services/engine/research` byte-identical to the starting SHA.
- [x] Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. No
      deployment, no historical acquisition.
- [x] A10B2A remains `DONE / ACCEPTED`; A10B2B remains
      `UNLOCKED / NEXT`, not started.
- [x] Three shared components created, each with five or more call
      sites; `PrimaryMetric`, `StatusBadge` and `DataGrid` deliberately
      not created.
- [x] No new dependency, no component library, no `!important`.
- [x] *(D142)* Nested-route active state fixed in the shared AppShell
      only; no design-system, CSS or page change, and no new routing
      abstraction.
- [x] *(D143)* Legacy analysis hierarchy aligned by reusing the existing
      D141 primitives; the only structural addition was moving `Metric`
      into `components/ui/Stat.tsx` once a second risk view needed it.
      No new dependency, no contract change.

## Required external review

### Visual direction and no-AI-slop
- [x] The result reads as a restrained trading decision-support
      workspace, not a marketing page or a generic AI dashboard.
      *(Evidence: external source review plus the user's production
      spot-check of Signal AI.)*
- [x] No decorative gradient, neon, glow, glassmorphism, backdrop blur,
      blob, sparkle icon, hero heading, fake chart or fake metric was
      introduced.
- [x] Every visual treatment serves hierarchy, comprehension, scanning,
      navigation, status recognition or action clarity.
- [x] Density is genuinely useful — neither a data dump nor a sparse
      SaaS layout.

### Design system
- [x] The spacing ramp and type scale are restrained and actually used,
      rather than sitting alongside surviving arbitrary values.
- [x] Semantic colour appears only where meaning is directional; ordinary
      metadata is not coloured decoratively.
- [x] All three theme scopes (dark, system light, explicit light) define
      every token consistently.

### Shared primitives
- [x] `PageHeader`, `StateCard`/`LoadingCard` and `Stat`/`DefinitionRow`
      each earn their existence; none is an abstraction over ten lines of
      JSX.
- [x] Improving shared primitives was preferred over per-page hacks.

### AppShell and navigation
- [x] Navigation semantics unchanged: Analisis, Signal AI, Review Chart,
      Riwayat, Scanner.
- [x] Active state is conveyed by `aria-current` plus weight and rule,
      never by colour alone.
- [x] *(D142)* The active-route rule is segment-safe, shared by both
      navs, and keeps Riwayat current on `/history/[id]` and deeper.
- [x] The mobile bottom nav reserves its own space and never covers
      content; the safe-area inset is preserved.
- [x] Branding stays restrained and is not a marketing navbar.

### Signal AI risk (mandatory)
- [x] Exactly three primary values are presented: Entry, Stop Loss (SL),
      Take Profit (TP).
- [x] The displayed TP comes from `targets.find((t) => t.level === 1)` —
      never recomputed, averaged, strategy-chosen, or the highest target.
- [x] TP2 and TP3 remain in the backend contract and are absent from the
      interface, including their prices.
- [x] A missing level-1 target renders `—` and never a fabricated price.
- [x] Strategy bias and actionable setup are visibly different claims; a
      `BUY` bias with a rejected risk plan cannot read as "BUY @ entry,
      SL, TP".
- [x] The authoritative `riskReasonCopy(...)` reason stays visible.
- [x] An unavailable risk scenario shows its real stable status and never
      a price derived from the candle close.

### Scanner
- [x] The record layout genuinely speeds up market comparison.
- [x] Mobile is a recomposed stacked record, not a squeezed table.
- [x] Every market is still rendered, in server-supplied canonical order,
      with no hiding or cherry-picking.
- [x] D104 Finding 2 is intact: breakout **and** breakdown states are
      each explicitly visible and labelled for every market.
- [x] A market with no detected conditions still says so explicitly.
- [x] A wide table scrolls within its card; the page never scrolls
      sideways.

### States and status language
- [x] Empty states say what the page does and what to do next.
- [x] Loading is stable and restrained.
- [x] Errors explain plainly and offer recovery where supported.
- [x] `UNAVAILABLE` and `NO_TRADE` are not styled as application
      failures, and only genuine errors are announced as alerts.
- [x] `NO_TRADE` is never renamed "HOLD"; BUY/SELL/NO_TRADE and
      AVAILABLE/UNAVAILABLE keep their exact distinctions.

### Disclosures and technical metadata
- [x] Accepted disclosures are intact, consistent across pages, and
      visually secondary to the workflow without being buried.
- [x] Nothing implies guaranteed returns, guaranteed TP, profitability,
      validated probability, autonomous execution or global accuracy.
- [x] Version strings are sourced from contract values, never hard-coded
      for display, and sit below the decision data.

### Responsive and accessibility
- [x] 375 / 768 / 1024 / 1440 all free of horizontal overflow, overlap,
      clipped headings or clipped values. *(Evidence: implementer
      measurement across all twenty page × width combinations, plus D143's
      Analisis and history-detail re-measurement — not an independent
      screenshot-by-screenshot review.)*
- [x] Layouts were recomposed, not merely shrunk by font size.
- [x] Heading order, landmarks, form labels, keyboard access, visible
      focus and contrast are preserved or improved.
- [x] Meaning is never conveyed by colour alone; ARIA is used only where
      necessary.

### Scope
- [x] Zero intentional change under `services/engine/app`,
      `services/engine/tests`, `services/engine/research`.
- [x] No engine, strategy, AUTO, risk, NEWS, scanner, history,
      chart-review, historical-evaluation, API-contract or BFF-validation
      semantics changed.
- [x] Tests verify user-observable behaviour and meaning, not CSS
      classes.

## Final acceptance gate — COMPLETE (D144)

### Evidence actually held

Stated precisely, because the distinction matters:

- [x] **Implementer responsive/visual QA** — the author measured all six
      pages at 375/768/1024/1440 (no horizontal overflow, nothing past the
      viewport, one `<h1>`, both nav landmarks at all twenty
      combinations), captured and reviewed populated Signal AI (usable and
      rejected risk) and Scanner states, and in D143 re-measured Analisis
      at all four widths plus history detail at 375 and 1440 including the
      NO_TRADE case. This QA was performed **by the implementer**, not by
      an independent reviewer.
- [x] **Independent external source/semantic review** — reviewed the
      implementation and its tests across three rounds, verifying the
      hierarchy implementation and the risk semantics. It returned P2=1 on
      D141 (closed by D142), P1=1 from a production visual review of the
      legacy Analisis result (closed by D143), and P0=0/P1=0/P2=0 on D143.
- [x] **User production visual spot-check** — the user manually inspected
      the updated Signal AI surface in production and explicitly accepted
      the resulting presentation. This was a **spot-check**; no
      independent reviewer stepped through all 24 page × viewport
      screenshots, and no such evidence is claimed here.
- [x] **Final product-owner decision** — **ACCEPTED**.

### Verdict

- [x] *(external review)* Confirmation of the Signal AI Entry/SL/TP
      behaviour, including the rejected-risk and missing-TP1 cases.
- [x] *(external review)* Confirmation of the legacy Analisis Entry/SL/TP
      behaviour, including `reference_entry` authority, the NO_TRADE case
      and unmutated history snapshots.
- [x] *(external review)* Confirmation that no product semantics changed.
- [x] *(external review)* **Final result: PASS — P0 = 0, P1 = 0, P2 = 0.**
- [x] *(product owner)* **D141 = `DONE / ACCEPTED`**, together with
      **D142** (navigation hardening) and **D143** (legacy-analysis visual
      hardening), as one reviewed UI lineage. The lineage is closed; no
      further UI implementation phase follows unless a concrete defect is
      reported.

## Frozen accepted UI decisions

These are now accepted presentation decisions, not open questions.

**Product direction** — a restrained trading decision-support workspace:
information-first hierarchy, useful density rather than a sparse SaaS
layout, restrained semantic colour, no generic AI-dashboard aesthetic, and
no decorative gradients, neon, glassmorphism or gratuitous animation.

**Shell** — navigation stays Analisis · Signal AI · Review Chart · Riwayat
· Scanner; active-route handling is segment-safe; `/history/[id]` belongs
to Riwayat; desktop and mobile share one route-ownership rule.

**Signal AI risk** — primary actionable values are Entry, Stop Loss (SL)
and Take Profit (TP); the displayed TP is the existing `level === 1`
target; TP2/TP3 stay in the backend contract and are not displayed; a
rejected setup stays explicitly non-actionable; strategy bias never
becomes an actionable recommendation by UI implication; a missing TP1
renders `—`; version values stay dynamically sourced.

**Legacy Analisis risk** — Entry is the authoritative
`riskScenario.reference_entry` and `analysis_price` stays diagnostic; SL is
`decision.stop`; TP is the `level === 1` target; TP2/TP3 remain in the
contract and in stored history and are not user-facing; `NO_TRADE`
withholds the actionable primary metrics; candidate and final direction
stay distinct; history snapshots are never mutated.

**Scanner** — a compact comparison-oriented layout: a semantic table on
wider viewports, stacked records on smaller ones, breakout and breakdown
kept explicitly separate, and no market cherry-picking.

**States** — unavailable is not automatically an application error,
`NO_TRADE` is not an error and is never renamed "HOLD", and only genuine
failures get error treatment.
