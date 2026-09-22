# D141 — Full Product UI Clarity & Consistency Pass

**Status: `DONE / ACCEPTED` (D144).** Frontend only.

The UI-refinement lineage — **D141** (full-product pass), **D142**
(navigation hardening), **D143** (legacy-analysis hardening) — is accepted
as one reviewed unit. **Final review result: PASS, P0 = 0 · P1 = 0 ·
P2 = 0.** Accepted head `dbc7aef9e8443fbec66108222a468e306d63faf6` with CI
run `35727342430` green on `engine` and `web`. Acceptance is presentation
only and changes no product semantics; the frozen accepted decisions and
the exact evidence behind the verdict are recorded in
`reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md`. No
engine, strategy, AUTO, risk, NEWS, scanner, history, chart-review,
historical-evaluation, API-contract or BFF-validation semantics changed.

Starting SHA `954963498e8a7d802ea44819391db29fd7be7dd5` (D140).

## 1. Design principles

VSignal is a professional trading decision-support workspace, so the
interface is **information-dense but organised** — not a minimal SaaS
landing page and not a data dump. Four rules governed every change:

1. **Hierarchy before decoration.** Every visual treatment had to improve
   hierarchy, comprehension, scanning, navigation, status recognition or
   action clarity. Nothing was added to make a page look livelier.
2. **Semantic colour only.** Colour marks direction and state (BUY/SELL/
   NO_TRADE, stop vs. target, error vs. unavailable) and never decorates
   ordinary metadata. Status is always readable as text too.
3. **Decision first, metadata last.** Version strings and provider
   identities stay visible and contract-sourced, but sit visibly below
   the decision they describe.
4. **One shape per job.** One page header, one state block, one metric
   treatment, one definition row — so six pages read as one application.

Explicitly avoided, per the no-AI-slop constraint: gradients, neon,
glassmorphism, backdrop blur, glows, blobs, sparkle icons, giant hero
headings, decorative animation, fake charts or metrics, marketing copy,
and card-inside-card layouts.

## 2. Pages covered

`/` (Analisis) · `/signal-ai` · `/scanner` · `/history` ·
`/history/[id]` · `/chart-review`, plus the shared AppShell, desktop and
mobile navigation, page containers, cards, buttons, form controls,
`Notice`, `Skeleton`, badges, and the loading / empty / error /
unavailable states.

## 3. Shared visual changes

**Tokens** (`app/globals.css`). Added a single spacing ramp
(`--s1`…`--s6` = 4/8/12/16/24/32), a small type scale (`--t-page`,
`--t-section`, `--t-metric`, `--t-label`, `--t-meta`), and `--success` /
`--unavailable` alongside the existing surface, border, text, accent,
BUY/SELL/neutral, warning and danger tokens. All three theme scopes
(dark, `prefers-color-scheme: light`, explicit `data-theme="light"`) are
kept in sync.

**Typography.** Nothing renders below 12px any more (`.vs-disclosure`
12.5→13px, `.vs-ai-tag` 11.5→12px). Trading values use
`font-variant-numeric: tabular-nums` so prices align down a column, and
`word-break: break-word` was replaced with `overflow-wrap: anywhere` so a
long number wraps at a boundary instead of splitting mid-digit.

**Three primitives**, each justified by five or more call sites:

| Component | Replaces |
| --- | --- |
| `PageHeader` | six hand-rolled `<h1 style={{ marginBottom: n }}>` with a different `n` per page |
| `StateCard` / `LoadingCard` | the idle / loading / empty / error block duplicated verbatim across five pages |
| `Stat` / `DefinitionRow` | a `Stat` re-declared inside Signal AI and re-typed as raw markup elsewhere |

`PrimaryMetric`, `StatusBadge` and `DataGrid` were **not** created:
the first is used in one file, and the other two are already covered by
`.vs-badge` and `.vs-grid`.

**Spacing.** `<div style={{ height: 16 }} />` spacer divs were replaced
by a `.vs-stack` rhythm rule. Card, header, grid and control-panel
spacing now read from the token ramp.

**Loading.** The 1.4s running shimmer became a calm 1.8s opacity pulse;
the global `prefers-reduced-motion` rule still neutralises it.

## 4. AppShell and navigation

Navigation semantics are unchanged: Analisis · Signal AI · Review Chart ·
Riwayat · Scanner (five items, within the bottom-nav limit). Header
padding moved onto tokens. The active state no longer depends on colour
alone — active links now carry `aria-current="page"`, bolder weight and
an inset rule, in both the desktop and mobile navs.

**D142** closed the one external-review P2: active state was computed by
exact pathname equality, so `/history/[id]` left no section marked
current. Both navs now share one rule — `/` matches only itself, and
every other destination owns its subtree:

```ts
isNavItemActive(pathname, href) =
  href === "/" ? pathname === "/"
               : pathname === href || pathname.startsWith(`${href}/`);
```

The trailing slash is load-bearing: a bare `startsWith` would let
`/history-other` activate `/history`. The mobile bottom nav
keeps its `env(safe-area-inset-bottom)` padding and remains sticky *in
flow*, so it reserves its own space and never covers content.

## 5. Per-page hierarchy decisions

**Analisis `/`** — inputs → Analyze → market → technical → risk → AI
explanation → save. Already correct; it gained the shared header, the
shared idle/loading states, and a real screen-reader-only result heading
(`.vs-sr-only` with `clip`, replacing `left: -9999px`).

**D143** then brought the three legacy result cards up to the same
hierarchy, after a production visual review found they still rendered the
old flat-stat presentation (see §11).

**Signal AI `/signal-ai`** — reordered to Market → Strategy → Signal →
Risk → NEWS → **Metadata Teknis**. The three version strings that used to
sit inside the Strategy card as peers of the strategy name now live in
the final metadata section, still sourced from `analysis.versions`.
Market timestamps and provider moved from equal-weight stats into a
demoted `.vs-meta` strip.

**Scanner `/scanner`** — nine stacked stats per market card became one
scannable record per market, so markets can be compared down a column.
Wide viewports get a record table (`<table>` with real column headers);
at ≤900px the same markup recomposes into stacked labelled records via
`data-label`, not a squeezed table. A wide table scrolls inside its own
card — the page itself never scrolls sideways. `.vs-notice` is no longer
misused as list-item chrome. Every market is still rendered in the exact
server-supplied canonical order, and a market with no detected conditions
still says so explicitly.

**History `/history`** — the session notice became the page header's
supporting line; loading, empty and error use the shared states. The
empty state now says what to do next. The list stays a summary.

**History detail `/history/[id]`** — shared header and states; the
existing per-artifact sections are unchanged.

**Chart Review `/chart-review`** — the workflow reads select → upload →
review → result, and an explicit idle state was added (previously the
page showed nothing before a run).

## 6. Signal AI Entry / SL / TP decision

The risk block used to present Entry, Stop Loss, TP1, TP2 and TP3 as five
identical stats. It now presents **three primary values — Entry, Stop
Loss (SL), Take Profit (TP)** — as a metric row on desktop, stacking on
mobile.

The displayed Take Profit is taken from the accepted contract as:

```ts
risk.decision.targets.find((target) => target.level === 1)
```

It is never recomputed, averaged, chosen by strategy, or taken from the
highest target. **TP2 and TP3 remain in the backend contract and are
simply not displayed.** When no `level === 1` target exists the metric
renders `—`; a Take Profit is never fabricated.

**Bias is separated from setup.** A strategy's directional read and an
actionable trade plan are two different claims, so the risk block states
both: `Arah rencana risiko` (the risk decision's own direction) and
`Trade Setup` (*Dapat digunakan* / *Tidak dapat digunakan*). When the risk
engine rejects the plan — a `BUY` bias with a `NO_TRADE` risk decision,
say — the three prominent values are **not** shown. The page instead
shows the unusable setup, the authoritative `riskReasonCopy(...)` reason,
and the Entry/Stop numbers demoted to quiet rows labelled *(diagnostik)*,
so the screen can never read as "BUY @ entry, SL, TP". An unavailable
risk scenario still shows its real stable status and never a price
derived from the candle close.

## 6b. D143 — legacy analysis result hierarchy

The external **visual** review of D141+D142 returned **P0 = 0, P1 = 1,
P2 = 0**: `/signal-ai` read clearly, but the `/` Analisis result still
used the older flat-stat presentation, most visibly in
`MarketOverviewCard`, `TechnicalAnalysisCard` and `RiskScenarioCard` —
including TP1/TP2/TP3 rendered as three separate target rows. D143 closes
it as a **presentation-only** change: the v1 contract, its field names and
its semantics are untouched, and nothing from v3 (`StrategyFamily`,
`AUTO`, `NEWS`) was ported across.

- **Market Overview** — was ten equal-weight stats. Now primary context
  (symbol, timeframe, trading style, latest close), then compact
  secondary candle data (open/high/low/volume/trade count) as definition
  rows, then a quiet `.vs-meta` provenance strip (candle open/close,
  market-data timestamp, provider). No contract field was dropped.
- **Technical Analysis** — the decision summary (Technical Bias, Signal
  Strength, Technical Score) now reads as one line before any indicator,
  via the shared `.vs-setup` row. Rule contributions and quality notes
  became plain lists instead of `.vs-notice` chrome. The Signal Strength
  disclosure is unchanged, and Signal Strength is still never presented
  as a probability.
- **Risk Scenario** — was twelve equal stats plus a TP1/TP2/TP3 list.
  Now `Bias Kandidat` and `Trade Setup` are stated as two different
  claims, followed by the primary trio **Entry / Stop Loss (SL) / Take
  Profit (TP)**, with analysis price, entry source, entry time, final
  direction, trading style, risk distance, structure reference, horizon
  and expiry demoted to definition rows.

**Sources, exactly:** Entry is the authoritative
`riskScenario.reference_entry`; SL is `decision.stop`; TP is
`decision.targets.find((target) => target.level === 1)`. `analysis_price`
is shown as diagnostic context and is **never** promoted into Entry, so a
candle close cannot masquerade as an authoritative entry. TP2 and TP3
remain in the contract — and in stored history artifacts — and are not
displayed; a missing level-1 target renders `—`.

**NO_TRADE:** when the final direction is `NO_TRADE` the primary trio is
withheld entirely. The card shows the unusable setup, the authoritative
`riskReasonCopy(...)` reason, and the levels as quiet rows labelled
*(diagnostik)*. When no reference entry exists at all, no Entry is
rendered in any form.

`/history/[id]` reuses these same components, so stored analysis
snapshots gained the same hierarchy with no data mutation and no change
to history persistence — the card renders the artifact it is handed and
never writes to it.

The only new shared piece was moving the existing `Metric` out of
`SignalAiResultView` into `components/ui/Stat.tsx`, now that two risk
views need it. No other component and no dependency was added.

## 7. Responsive audit

Every page was measured at **375 / 768 / 1024 / 1440**, and D143
re-measured Analisis at all four plus history detail at 375 and 1440
(including the NO_TRADE risk case) — no overflow, no clipped numbers, no
overlapping labels. At all twenty
combinations: `scrollWidth === clientWidth` (no horizontal page
overflow), no element extends past the viewport, exactly one `<h1>`, and
both navigation landmarks present. Populated result states for Signal AI
(usable and rejected risk) and Scanner were captured and reviewed at the
same widths. The scanner record table measures 1142px inside a 1174px
container at 1440, so no column is clipped on a desktop viewport.

Layouts were recomposed rather than merely shrunk: the scanner becomes
stacked records, the metric row collapses to one column, and the record
table's header labels move into `data-label` prefixes.

## 8. Accessibility

- Active navigation announced via `aria-current="page"`, plus weight and
  a rule — never colour alone.
- Status everywhere is readable as text (`BUY`, `SELL`, `NO_TRADE`,
  `AVAILABLE`, `UNAVAILABLE`, *Tidak dapat digunakan*); `NO_TRADE` is
  never relabelled "HOLD".
- Scanner uses a real `<table>` with `scope="col"` headers, row headers
  and a screen-reader caption, so a cell's meaning is properly associated
  rather than implied by position.
- Visually-hidden result headings use a proper `clip` utility instead of
  `left: -9999px`.
- `StateCard` announces only genuine errors as `role="alert"`; an
  unavailable provider or a `NO_TRADE` outcome is `role="status"` and is
  not styled as an application failure.
- Nothing renders below 12px; focus ring, 44px targets and the
  reduced-motion rule are preserved.

## 9. No backend change

`services/engine/app`, `services/engine/tests` and
`services/engine/research` are byte-identical to D140. No provider was
called — Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. A10B2A
remains `DONE / ACCEPTED` and A10B2B remains `UNLOCKED / NEXT`, not
started.

## 10. Verification

`pnpm lint` · `pnpm typecheck` · `pnpm build` · `pnpm test:e2e`
(**29 passed**) — all green. `pnpm test:run`: **323 passed** at D141,
**331** after D142, **343** after D143. D144 is an acceptance closeout and
changed no runtime, CSS or test file.
