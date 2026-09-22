# D143 — D141 External-Visual-Review Hardening: Legacy Analysis Presentation Consistency (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `05e60f5340041a8ee02e38de9a5e123838771119`.

```text
VSignal — D143 / D141 EXTERNAL-VISUAL-REVIEW HARDENING
Legacy Analysis Presentation Consistency

Use Ponytail throughout implementation to keep the change narrow and
token-efficient.

Use UI UX Pro Max only for the UI/UX audit of the affected legacy analysis
components and final visual QA.

Do NOT repeat the full D141 product audit.
Do NOT redesign unrelated pages.
Do NOT start A10B2B.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

05e60f5340041a8ee02e38de9a5e123838771119

Expected CI run:

35724585803

Require:

- clean working tree;
- exact HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails:

STOP.

============================================================
2. EXTERNAL VISUAL REVIEW FINDING
============================================================

D141 + D142 source review passed, but independent production visual review
found one remaining P1.

Verdict:

P0 = 0
P1 = 1
P2 = 0

Finding:

/signal-ai now has a clear, restrained hierarchy, but the main `/`
Analisis result still visibly uses the older flat-stat presentation.

The inconsistency is especially visible in:

MarketOverviewCard
TechnicalAnalysisCard
RiskScenarioCard

The current legacy risk presentation still shows many values at the same
visual priority and renders TP1 / TP2 / TP3 as separate target rows.

This contradicts the D141 product-wide goal of a coherent, clear trading
decision-support workspace.

This is a PRESENTATION problem only.

Do not change contracts or engine semantics.

============================================================
3. TARGET EXPERIENCE
============================================================

The `/` Analisis result should feel like it belongs to the SAME PRODUCT as
/signal-ai.

Do NOT make the two pages identical.

They use different accepted contracts and must retain their semantic
differences.

But they must share the same visual principles:

- strong information hierarchy;
- restrained cards;
- clear primary vs secondary data;
- compact trading information;
- quiet implementation metadata;
- no flat wall of equal-weight stats;
- no AI-dashboard decoration;
- no unnecessary cards.

============================================================
4. SCOPE
============================================================

Primary components to audit/refine:

apps/web/components/analysis/MarketOverviewCard.tsx
apps/web/components/analysis/TechnicalAnalysisCard.tsx
apps/web/components/analysis/RiskScenarioCard.tsx

Also inspect only when necessary:

apps/web/components/analysis/IndicatorContext.tsx
apps/web/components/analysis/ExplanationPanel.tsx

Shared CSS may be extended minimally.

Because `/history/[id]` legitimately reuses these accepted historical
analysis components, verify that their refined presentation also remains
correct there.

Do NOT rewrite:

/signal-ai
/scanner
/history list
/chart-review

unless a tiny shared-style adjustment is mechanically necessary.

============================================================
5. MARKET OVERVIEW
============================================================

Current problem:

MarketOverview presents nearly every field as an equal-weight stat.

Refine hierarchy.

Primary context should make these easy to scan:

- symbol;
- timeframe;
- style/context;
- latest closed price.

OHLC information may remain visible but should be secondary.

Volume, trade count, candle timestamps, provider, and market-data timestamp
must remain available but visually quieter.

Do not delete contract information solely to simplify the card.

Prefer:

primary market context
+
compact secondary market data
+
quiet provenance/timestamp metadata.

Do not make ten equal cards.

============================================================
6. TECHNICAL ANALYSIS
============================================================

Prioritize:

Technical Bias
Signal Strength
Technical Score

as the decision-support summary.

Then show:

- rule contributions;
- quality notes;
- key indicators.

The user should not need to inspect a dense wall of numbers before
understanding the technical result.

Indicator values remain factual and exact.

Do not invent interpretation.

Do not turn Signal Strength into probability.

Keep:

Signal Strength \!= win probability.

Preserve existing disclosure.

============================================================
7. LEGACY RISK SCENARIO — MANDATORY
============================================================

This is the main visual-review finding.

The current RiskScenarioCard exposes a flat collection including:

Harga Analisis
Reference Entry
Sumber Entry
Waktu Entry
Kandidat Arah
Arah Final
Gaya Trading
Stop
Jarak Risiko
Referensi Struktur
Horizon
Expiry
TP1
TP2
TP3

Do NOT present all of these at equal priority.

For an actionable directional risk decision, create the SAME high-level
risk language established by D141:

ENTRY

STOP LOSS (SL)

TAKE PROFIT (TP)

Only ONE Take Profit should be visible in the user-facing primary
presentation.

For this accepted legacy contract:

displayed TP = target where level === 1.

Conceptually:

decision.targets.find((target) => target.level === 1)

Do NOT:

- recompute a target;
- average targets;
- display highest target instead;
- remove TP2/TP3 from the backend contract;
- mutate saved history data.

TP2 and TP3 remain contract data but are not displayed as user-facing
targets.

============================================================
8. ANALYSIS PRICE VS ENTRY
============================================================

Do not conflate:

analysis_price

with:

reference_entry.

Primary Entry must use the authoritative:

riskScenario.reference_entry

when available.

`analysis_price` may remain as secondary diagnostic/context information.

Do not promote candle close into Entry.

Preserve the accepted authoritative-entry boundary.

============================================================
9. RISK ACTIONABILITY
============================================================

For a directional accepted risk plan:

show the primary trio:

Entry
Stop Loss (SL)
Take Profit (TP)

For a risk decision whose final direction is:

NO_TRADE

do NOT display the diagnostic levels as though they were an actionable
trade plan.

Clearly separate:

Candidate Direction

from:

Final Risk Decision / Trade Setup.

Use equivalent Indonesian copy such as:

Bias Kandidat
BUY

Trade Setup
Tidak dapat digunakan

Keep authoritative risk reasons visible.

Diagnostic values may remain available at lower visual priority.

If TP1 is absent:

show `—`.

Never substitute TP2 or TP3.

============================================================
10. SECONDARY RISK DETAILS
============================================================

Keep relevant details visible but demoted:

- analysis price;
- source entry;
- entry timestamp;
- candidate direction;
- final direction;
- trading style;
- risk distance;
- structure reference;
- horizon;
- expiry.

Do not give these the same prominence as Entry / SL / TP.

Use existing shared D141 patterns where appropriate:

DefinitionRow
Stat
vs-meta
vs-defs
vs-metrics

Reuse before inventing another abstraction.

============================================================
11. HISTORY DETAIL
============================================================

`/history/[id]` reuses the legacy analysis components.

Therefore verify:

- historical analysis snapshots remain exact;
- no data mutation;
- no semantic rewriting;
- revised visual hierarchy works there too;
- one visible TP uses the stored level-1 target;
- TP2/TP3 remain in the stored artifact but are not displayed.

Do not change history persistence.

============================================================
12. DO NOT MERGE CONTRACTS
============================================================

Very important:

Do NOT make the legacy `/` analysis contract pretend to be v3.

Do NOT port StrategyFamily/AUTO/NEWS semantics into the legacy page.

Do NOT merge v1/v2/v3 models.

Visual consistency does NOT mean contract unification.

Keep each accepted API boundary intact.

============================================================
13. NO AI SLOP
============================================================

Continue D141 rules.

Do NOT add:

- gradients;
- neon;
- glow;
- glassmorphism;
- giant typography;
- decorative icons;
- random badges;
- excessive pills;
- nested cards;
- unnecessary animation;
- fake charts;
- fake values;
- marketing copy.

This hardening is about hierarchy, not decoration.

============================================================
14. SHARED COMPONENT DISCIPLINE
============================================================

Use Ponytail.

Before creating a new component, check whether the D141 primitives already
solve it.

Prefer reusing:

Stat
DefinitionRow
existing metric styling
existing badges
existing disclosure styling

A small shared risk metric component is acceptable ONLY if it genuinely
reduces duplication without creating an abstraction layer.

No new dependency.

============================================================
15. TEST REQUIREMENTS
============================================================

Add/update frontend tests proving the actual semantics.

At minimum prove for legacy RiskScenarioCard:

1. authoritative reference_entry is displayed as Entry;
2. Stop Loss (SL) uses decision.stop;
3. Take Profit (TP) uses target level === 1;
4. TP2 label is not displayed;
5. TP3 label is not displayed;
6. TP2 and TP3 prices are not user-facing;
7. missing level-1 target renders `—`;
8. NO_TRADE risk result does not present an actionable primary trio;
9. candidate direction remains distinct from final direction;
10. risk reasons remain visible;
11. unavailable reference-entry state never fabricates Entry;
12. analysis_price is not substituted for reference_entry.

Preserve all existing tests.

Also verify historical detail rendering does not break.

============================================================
16. VISUAL QA
============================================================

Perform visual QA of the AFFECTED surfaces only.

Required:

Analisis `/`
at:
375
768
1024
1440

History detail containing an analysis artifact:
375
1440

Also compare `/` side-by-side conceptually against `/signal-ai` at 1440
for consistency of:

- spacing;
- card hierarchy;
- typography;
- risk-level emphasis;
- metadata treatment.

Do NOT make them identical.

Confirm:

- no overflow;
- no clipped numbers;
- no overlapping labels;
- no giant equal-weight stat wall;
- Entry/SL/TP immediately scannable;
- secondary diagnostics visually quieter.

============================================================
17. UI UX PRO MAX USAGE
============================================================

Use UI UX Pro Max as an advisory reviewer for:

- hierarchy;
- financial-data density;
- typography;
- responsive composition;
- accessibility.

The D141/D143 constraints remain authoritative.

Do not fabricate design-database results if the installed skill still lacks
its optional database/reference files.

============================================================
18. ACCESSIBILITY
============================================================

Preserve:

- semantic section headings;
- readable labels;
- text status in addition to color;
- keyboard behavior;
- visible focus;
- adequate contrast.

NO_TRADE must remain explicit text.

BUY/SELL meaning must not rely solely on color.

============================================================
19. ZERO ENGINE / PRODUCT CHANGE
============================================================

No intentional changes to:

services/engine/
API contracts
BFF contracts
risk calculation
target calculation
strategy logic
NEWS
AUTO
history persistence
chart-review semantics
A10

No provider calls.

============================================================
20. A10 STATUS
============================================================

Keep:

A10A = DONE / ACCEPTED
A10B1 = DONE / ACCEPTED
A10B2A = DONE / ACCEPTED
A10B2B = UNLOCKED / NEXT, NOT STARTED
A10 = ACTIVE / NOT COMPLETE

============================================================
21. VALIDATION
============================================================

From apps/web:

pnpm lint
pnpm typecheck
pnpm test:run
pnpm build
pnpm test:e2e

Then:

git diff --check

Prove zero diff under:

services/engine/app
services/engine/tests
services/engine/research

against:

05e60f5340041a8ee02e38de9a5e123838771119

============================================================
22. DOCUMENTATION
============================================================

Update:

docs/D141_PRODUCT_UI_REFINEMENT.md
reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md
docs/DECISIONS.md

Record this external visual-review P1 and its implementation closure.

Create:

prompts/OPTION_A_D143_ANALYSIS_UI_HARDENING_PROMPT.md

Save this prompt verbatim.

Do NOT mark D141 accepted yet.

Status after implementation:

D141 =
EXTERNAL_VISUAL_REVIEW_HARDENED / REVIEW_PENDING

============================================================
23. COMMIT / PUSH
============================================================

Suggested commit:

ui: align legacy analysis result hierarchy

Push to origin/main.

Inspect CI exactly once.

Do not repeatedly poll.

============================================================
24. FINAL REPORT
============================================================

Return:

- starting SHA;
- D143 implementation SHA;
- Ponytail usage;
- UI UX Pro Max usage;
- changed files;
- Market Overview before/after;
- Technical Analysis before/after;
- Risk Scenario before/after;
- exact Entry source;
- exact SL source;
- exact TP source;
- proof TP2/TP3 remain contract data but are hidden;
- NO_TRADE behavior;
- unavailable-entry behavior;
- history-detail behavior;
- visual QA 375/768/1024/1440;
- accessibility;
- unit tests;
- lint/typecheck/build/E2E;
- engine-diff proof;
- provider calls;
- A10B2B confirmation;
- CI after one check.

End exactly:

"D143 legacy-analysis visual hardening is implemented and submitted for
external review.
The Analisis page now follows the same restrained information hierarchy as
the rest of VSignal without merging product contracts.
Legacy risk presentation now prioritizes authoritative Entry, Stop Loss
(SL), and one Take Profit (TP) sourced from the existing level-1 target.
TP2 and TP3 remain in the accepted backend/history contract but are not
displayed as user-facing targets.
Diagnostic and provenance information remains available at lower visual
priority.
No engine, API, strategy, risk-calculation, NEWS, history-storage,
chart-review, or A10 semantics were changed.
A10B2A remains DONE / ACCEPTED.
A10B2B remains UNLOCKED / NEXT and has not started."```
