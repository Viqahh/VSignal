# D141 — Full Product UI Refinement Review Checklist

**D141 is an implementation submission, NOT acceptance.** Status:
`EXTERNAL_VISUAL_REVIEW_HARDENED / REVIEW_PENDING`. The final acceptance
gate at the end is deliberately left unchecked.

Reference: `docs/D141_PRODUCT_UI_REFINEMENT.md`.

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

- [ ] The Analisis result reads as the same product as `/signal-ai`
      without the two contracts having been merged.
- [ ] Entry uses `reference_entry`; `analysis_price` is never promoted
      into Entry, and no Entry is shown when no reference entry exists.
- [ ] Stop Loss uses `decision.stop`; Take Profit uses the `level === 1`
      target, renders `—` when absent, and never substitutes TP2/TP3.
- [ ] TP2 and TP3 remain in the contract and in stored history artifacts,
      and appear nowhere in the interface.
- [ ] A `NO_TRADE` final direction withholds the primary trio and keeps
      the candidate direction, final direction and risk reasons visible.
- [ ] `/history/[id]` renders stored snapshots exactly, with no mutation
      and no change to persistence.
- [ ] No contract field was dropped from Market Overview merely to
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
- [ ] The result reads as a restrained trading decision-support
      workspace, not a marketing page or a generic AI dashboard.
- [ ] No decorative gradient, neon, glow, glassmorphism, backdrop blur,
      blob, sparkle icon, hero heading, fake chart or fake metric was
      introduced.
- [ ] Every visual treatment serves hierarchy, comprehension, scanning,
      navigation, status recognition or action clarity.
- [ ] Density is genuinely useful — neither a data dump nor a sparse
      SaaS layout.

### Design system
- [ ] The spacing ramp and type scale are restrained and actually used,
      rather than sitting alongside surviving arbitrary values.
- [ ] Semantic colour appears only where meaning is directional; ordinary
      metadata is not coloured decoratively.
- [ ] All three theme scopes (dark, system light, explicit light) define
      every token consistently.

### Shared primitives
- [ ] `PageHeader`, `StateCard`/`LoadingCard` and `Stat`/`DefinitionRow`
      each earn their existence; none is an abstraction over ten lines of
      JSX.
- [ ] Improving shared primitives was preferred over per-page hacks.

### AppShell and navigation
- [ ] Navigation semantics unchanged: Analisis, Signal AI, Review Chart,
      Riwayat, Scanner.
- [ ] Active state is conveyed by `aria-current` plus weight and rule,
      never by colour alone.
- [ ] *(D142)* The active-route rule is segment-safe, shared by both
      navs, and keeps Riwayat current on `/history/[id]` and deeper.
- [ ] The mobile bottom nav reserves its own space and never covers
      content; the safe-area inset is preserved.
- [ ] Branding stays restrained and is not a marketing navbar.

### Signal AI risk (mandatory)
- [ ] Exactly three primary values are presented: Entry, Stop Loss (SL),
      Take Profit (TP).
- [ ] The displayed TP comes from `targets.find((t) => t.level === 1)` —
      never recomputed, averaged, strategy-chosen, or the highest target.
- [ ] TP2 and TP3 remain in the backend contract and are absent from the
      interface, including their prices.
- [ ] A missing level-1 target renders `—` and never a fabricated price.
- [ ] Strategy bias and actionable setup are visibly different claims; a
      `BUY` bias with a rejected risk plan cannot read as "BUY @ entry,
      SL, TP".
- [ ] The authoritative `riskReasonCopy(...)` reason stays visible.
- [ ] An unavailable risk scenario shows its real stable status and never
      a price derived from the candle close.

### Scanner
- [ ] The record layout genuinely speeds up market comparison.
- [ ] Mobile is a recomposed stacked record, not a squeezed table.
- [ ] Every market is still rendered, in server-supplied canonical order,
      with no hiding or cherry-picking.
- [ ] D104 Finding 2 is intact: breakout **and** breakdown states are
      each explicitly visible and labelled for every market.
- [ ] A market with no detected conditions still says so explicitly.
- [ ] A wide table scrolls within its card; the page never scrolls
      sideways.

### States and status language
- [ ] Empty states say what the page does and what to do next.
- [ ] Loading is stable and restrained.
- [ ] Errors explain plainly and offer recovery where supported.
- [ ] `UNAVAILABLE` and `NO_TRADE` are not styled as application
      failures, and only genuine errors are announced as alerts.
- [ ] `NO_TRADE` is never renamed "HOLD"; BUY/SELL/NO_TRADE and
      AVAILABLE/UNAVAILABLE keep their exact distinctions.

### Disclosures and technical metadata
- [ ] Accepted disclosures are intact, consistent across pages, and
      visually secondary to the workflow without being buried.
- [ ] Nothing implies guaranteed returns, guaranteed TP, profitability,
      validated probability, autonomous execution or global accuracy.
- [ ] Version strings are sourced from contract values, never hard-coded
      for display, and sit below the decision data.

### Responsive and accessibility
- [ ] 375 / 768 / 1024 / 1440 all free of horizontal overflow, overlap,
      clipped headings or clipped values.
- [ ] Layouts were recomposed, not merely shrunk by font size.
- [ ] Heading order, landmarks, form labels, keyboard access, visible
      focus and contrast are preserved or improved.
- [ ] Meaning is never conveyed by colour alone; ARIA is used only where
      necessary.

### Scope
- [ ] Zero intentional change under `services/engine/app`,
      `services/engine/tests`, `services/engine/research`.
- [ ] No engine, strategy, AUTO, risk, NEWS, scanner, history,
      chart-review, historical-evaluation, API-contract or BFF-validation
      semantics changed.
- [ ] Tests verify user-observable behaviour and meaning, not CSS
      classes.

## Final acceptance gate — do NOT check until a genuine external review
## of this implementation has been performed

- [ ] *(external review)* Independent visual review of all six pages at
      all four widths.
- [ ] *(external review)* Independent confirmation of the Signal AI
      Entry/SL/TP behaviour, including the rejected-risk and missing-TP1
      cases.
- [ ] *(external review)* Independent confirmation that no product
      semantics changed.
- [ ] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
