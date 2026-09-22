# D141 — Full Product UI Clarity & Consistency Pass (verbatim prompt)

Recorded verbatim, including §0 "Required Skill Usage" with the Ponytail and UI UX Pro Max instructions. Executed on 2026-09-22 against HEAD `954963498e8a7d802ea44819391db29fd7be7dd5`.

```text
VSignal — D141 / FULL PRODUCT UI CLARITY & CONSISTENCY PASS
Professional Trading Decision-Support Interface
Ponytail + UI UX Pro Max Required

This task is a FRONTEND UX/UI refinement across ALL current user-facing
VSignal pages.

This is NOT a decorative redesign.

The objective is to make VSignal:

- clearer;
- easier to scan;
- more professional;
- visually coherent;
- responsive;
- accessible;
- information-dense without feeling cluttered;
- credible as a serious trading decision-support product;
- intentionally designed by a product designer, not generated from a
  generic AI dashboard template.

Do NOT change product semantics.
Do NOT change engine logic.
Do NOT change API contracts.
Do NOT start A10B2B.

============================================================
0. REQUIRED SKILL USAGE
============================================================

Use BOTH installed skills for this task:

/anthropic-skills:ponytail
/anthropic-skills:ui-ux-pro-max

Their roles are different.

PONYTAIL
========

Use Ponytail throughout the entire task to:

- minimize unnecessary context usage;
- inspect only files relevant to the current decision;
- avoid repeatedly reading large files;
- avoid unnecessary abstractions;
- avoid unnecessary components;
- avoid unnecessary dependencies;
- avoid broad refactors unrelated to the UI task;
- reuse existing architecture where appropriate;
- keep code changes focused;
- keep implementation and tests proportional to the actual requirement.

Before opening a file, ask whether it is actually necessary.

Do not recursively inspect unrelated engine/research code.

Do not over-engineer a design system.

UI UX PRO MAX
=============

Use UI UX Pro Max during the DESIGN / AUDIT stage before coding.

Use it to evaluate:

- information hierarchy;
- typography;
- spacing;
- layout;
- navigation;
- trading/financial information presentation;
- responsive behavior;
- forms;
- status communication;
- accessibility;
- visual consistency;
- interaction clarity.

UI UX Pro Max is ADVISORY.

It is NOT the source of truth.

Priority order:

1. this D141 specification;
2. accepted VSignal product semantics/contracts;
3. existing application behavior;
4. UI UX Pro Max recommendations.

If UI UX Pro Max recommends something that conflicts with this prompt,
reject that recommendation.

In particular, DO NOT blindly apply design trends suggested by the skill.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

954963498e8a7d802ea44819391db29fd7be7dd5

Expected D140 CI:

35717715213

Require ALL:

- clean working tree;
- exact expected HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails:

STOP.

Do not edit.

============================================================
2. FIRST STEP — UI AUDIT BEFORE IMPLEMENTATION
============================================================

Before changing code:

1. Use Ponytail to identify only the relevant frontend structure.
2. Use UI UX Pro Max to audit the existing VSignal interface.
3. Review all current user-facing pages.
4. Identify:
   - hierarchy problems;
   - inconsistent spacing;
   - inconsistent typography;
   - excessive card usage;
   - weak primary/secondary information distinction;
   - unclear actions;
   - responsive problems;
   - duplicate information;
   - technical metadata receiving too much emphasis;
   - inconsistent empty/loading/error states.
5. Produce a short internal implementation plan.
6. Then implement.

Do NOT redesign blindly page-by-page.

Establish the shared visual language first.

============================================================
3. COMPLETE USER-FACING SCOPE
============================================================

Audit and refine ALL current user-facing surfaces:

/
Analisis

/signal-ai
Signal AI

/chart-review
Review Chart

/scanner
Scanner

/history
Riwayat

/history/[id]
Detail Riwayat

Also audit/refine shared frontend infrastructure:

AppShell
desktop navigation
mobile bottom navigation
page containers
shared cards
buttons
forms
selects/inputs
Notice
Skeleton
badges/statuses
loading states
empty states
error states
disclosures

Do NOT treat API routes as UI pages.

Do NOT create the future Performance page in D141.

============================================================
4. PRODUCT VISUAL DIRECTION
============================================================

VSignal should feel like a:

PROFESSIONAL TRADING DECISION-SUPPORT WORKSPACE

The visual character should be:

- restrained;
- precise;
- information-first;
- mature;
- structured;
- confident;
- modern;
- compact;
- easy to scan;
- serious enough for financial/trading use.

Think conceptually:

financial terminal clarity
+
modern application usability
+
clean human-designed hierarchy.

Do NOT copy another product.

============================================================
5. STRICT NO-AI-SLOP POLICY
============================================================

The final UI must NOT look like a stereotypical AI-generated dashboard.

DO NOT introduce decorative:

- purple/blue gradients;
- random gradients;
- neon;
- glowing borders;
- glassmorphism;
- backdrop-blur cards everywhere;
- floating blobs;
- decorative waves;
- fake 3D objects;
- AI sparkle icons;
- random illustrations;
- random emojis;
- giant hero headings;
- giant empty whitespace;
- unnecessary animation;
- animated gradients;
- excessive shadows;
- excessive pills;
- excessive badges;
- excessive rounded cards;
- card-inside-card-inside-card layouts;
- fake charts;
- fake metrics;
- fake market data;
- “AI powered” marketing copy;
- decorative icons with no functional meaning.

Do NOT use color just to make the page look more exciting.

Every visual treatment must improve at least one of:

- hierarchy;
- comprehension;
- scanning;
- navigation;
- status recognition;
- action clarity.

Otherwise do not add it.

============================================================
6. INFORMATION DENSITY
============================================================

Do NOT make VSignal ultra-minimal.

This is a trading product and needs useful information density.

The target is:

INFORMATION-DENSE
BUT
ORGANIZED.

Avoid both extremes:

- cluttered data dump;
- giant empty minimalist SaaS layout.

Users should be able to scan important numbers quickly.

============================================================
7. DESIGN SYSTEM
============================================================

Create/refine one restrained shared system.

Prefer existing CSS/component architecture.

Do not install a large component library.

Define/reuse consistent tokens for:

- page background;
- primary surface;
- subtle surface;
- border;
- primary text;
- secondary text;
- accent;
- BUY state;
- SELL state;
- NO_TRADE / neutral state;
- success;
- warning;
- danger;
- unavailable state;
- spacing;
- radius;
- focus ring.

Use semantic color only where meaningful.

Do not color ordinary metadata decoratively.

============================================================
8. TYPOGRAPHY
============================================================

Typography must feel substantial.

Avoid thin/skinny typography.

Create a clear hierarchy:

PAGE TITLE

SECTION TITLE

PRIMARY TRADING VALUE

BODY

METADATA LABEL

HELPER / DISCLOSURE TEXT

Avoid:

- giant marketing titles;
- tiny grey labels;
- low-contrast metadata;
- excessive font-size variations.

Trading numbers should be easy to compare.

Use tabular number behavior where the existing stack supports it cleanly.

============================================================
9. SPACING
============================================================

Replace arbitrary spacing patterns with a restrained reusable scale.

Conceptually something similar to:

4
8
12
16
24
32

Use whichever exact values best fit the existing app.

Standardize:

- page padding;
- section spacing;
- card padding;
- grid gaps;
- form spacing;
- header spacing;
- metadata spacing.

Do not create huge empty gaps.

============================================================
10. CARD RULES
============================================================

Do NOT turn every item into a card.

Cards are for meaningful groups.

Inside sections prefer:

- rows;
- grids;
- dividers;
- definition-list style presentation;
- aligned metrics.

Avoid nested cards unless there is a strong information-architecture
reason.

============================================================
11. APPLICATION SHELL
============================================================

Refine the shared AppShell.

Navigation semantics remain:

Analisis
Signal AI
Review Chart
Riwayat
Scanner

Improve:

- header density;
- alignment;
- active state;
- spacing;
- visual hierarchy;
- responsive behavior;
- mobile bottom navigation;
- content padding;
- bottom-nav safe area.

Brand remains:

VSignal

Secondary identity:

Trading Decision Support

Keep branding restrained.

Do not turn it into a marketing navbar.

============================================================
12. PAGE HEADER PATTERN
============================================================

Create a consistent page-header language.

Each page should generally have:

- concise page title;
- brief supporting sentence only when useful;
- relevant primary action or control where appropriate.

Avoid repeating large explanatory blocks at the top of every page.

Disclosures remain present but should be visually secondary to workflow.

============================================================
13. FORM CONTROLS
============================================================

Standardize:

- label position;
- label typography;
- select/input height;
- button height;
- border;
- hover;
- focus;
- disabled;
- loading;
- spacing.

Controls across different pages must feel like one application.

Primary CTA must be clear.

Do not make every button equally prominent.

Preserve mobile-friendly touch targets.

============================================================
14. ANALISIS `/`
============================================================

Audit the entire page.

A user should understand this hierarchy quickly:

1. analysis inputs;
2. primary Analyze action;
3. market/technical result;
4. risk result;
5. supporting AI explanation/content;
6. technical/version metadata.

Important result information should appear before low-level implementation
metadata.

Do not merge v1 and v3 semantics.

Do not delete accepted disclosures.

============================================================
15. SIGNAL AI `/signal-ai`
============================================================

Audit the entire page.

Recommended result hierarchy:

1. Market Context
2. Strategy / Routing
3. Signal
4. Risk Scenario
5. NEWS evidence when relevant
6. supporting technical/version metadata

Do not simply make every current backend field a visually equal Stat.

Primary information must dominate.

Secondary diagnostic data must remain available but quieter.

============================================================
16. SIGNAL AI — MANDATORY RISK REDESIGN
============================================================

This requirement is mandatory.

Current risk presentation is too flat.

The UI currently presents:

Entry
Stop Loss
TP1
TP2
TP3

as similar stats.

Replace the primary risk presentation with:

ENTRY

STOP LOSS (SL)

TAKE PROFIT (TP)

Only ONE Take Profit is displayed.

The displayed TP MUST come from:

risk.decision.targets.find((target) => target.level === 1)

Therefore:

displayed TP = existing TP1 contract value.

DO NOT:

- calculate a new TP;
- average targets;
- choose the highest target;
- choose based on strategy;
- change risk engine logic;
- alter API payloads.

TP2 and TP3 remain in the backend contract.

They simply are NOT displayed on /signal-ai.

============================================================
17. RISK VISUAL HIERARCHY
============================================================

Desktop primary layout:

┌─────────────────┬─────────────────┬─────────────────┐
│ Entry           │ Stop Loss (SL)  │ Take Profit (TP)│
│ primary value   │ primary value   │ primary value   │
└─────────────────┴─────────────────┴─────────────────┘

Mobile:

stack cleanly.

Primary values should be visually prominent.

Do NOT use massive typography.

Secondary information underneath:

- Sumber Entry
- Waktu Entry
- Kedaluwarsa
- Arah rencana risiko
- relevant risk reason
- useful supporting metadata

Do not give secondary metadata equal visual weight.

============================================================
18. RISK ACTIONABILITY
============================================================

The UI MUST distinguish:

STRATEGY BIAS

from:

ACTIONABLE RISK SETUP.

Example:

strategy direction:
BUY

risk result:
NO_TRADE / STOP_TOO_WIDE

Must NOT look like:

BUY @ Entry
SL ...
TP ...

as though it is an actionable recommendation.

Show something equivalent to:

Signal Bias
BUY

Trade Setup
Tidak dapat digunakan

Reason
Stop terlalu jauh ...

Use existing authoritative riskReasonCopy(...) semantics.

If diagnostic Entry / Stop values exist they may remain visible.

If TP1 does not exist:

display:

—

Never fabricate TP.

Do not turn BUY/SELL strategy bias into final actionable direction.

============================================================
19. SCANNER `/scanner`
============================================================

Make Scanner feel like a market scanning workspace.

Optimize comparison speed.

Prioritize:

- symbol;
- timeframe/context;
- directional/status information;
- relevant market state;
- trigger/state;
- timestamp/freshness.

Desktop:

prefer compact structured records or table-like hierarchy where
appropriate.

Do not make each result a huge decorative card.

Mobile:

recompose records into readable stacked structures.

Do not merely squeeze a desktop table.

============================================================
20. HISTORY `/history`
============================================================

Make history easy to scan.

List view should emphasize:

- date/time;
- symbol;
- relevant analysis type;
- direction/status;
- concise identifying metadata.

Do not dump the complete stored artifact into each list item.

List = summary.

Detail = detail.

Provide clear:

loading;
empty;
error states.

============================================================
21. HISTORY DETAIL `/history/[id]`
============================================================

Structure detail consistently.

Where supported by the actual artifact:

Summary

Market

Decision / Signal

Risk

Supporting Analysis

Notes

Technical Metadata

Technical IDs/version information should be visually secondary.

Do not invent fields that are absent.

============================================================
22. CHART REVIEW `/chart-review`
============================================================

Make workflow obvious:

1. select context;
2. provide/upload chart;
3. start review;
4. inspect result.

Chart/image should receive enough space once available.

Controls should not dominate the result state.

Improve:

- empty state;
- loading;
- invalid upload;
- provider unavailable/error;
- result presentation.

Do not fabricate analysis.

============================================================
23. EMPTY / LOADING / ERROR / UNAVAILABLE
============================================================

Standardize these across VSignal.

EMPTY:

what this page does
+
what to do next

LOADING:

stable and restrained;
avoid excessive animation.

ERROR:

plain explanation
+
recovery action where available.

UNAVAILABLE:

do not automatically style it like an application failure.

NO_TRADE:

do not style it as an error.

============================================================
24. STATUS LANGUAGE
============================================================

Status must be readable through:

text
+
visual treatment.

Never rely only on color.

Keep exact semantic distinctions such as:

BUY
SELL
NO_TRADE
AVAILABLE
UNAVAILABLE

Do not rename:

NO_TRADE

to:

HOLD.

============================================================
25. DISCLOSURES
============================================================

Preserve accepted product claim boundaries.

VSignal remains decision support.

Never imply:

- guaranteed returns;
- guaranteed TP;
- profitability;
- validated probability;
- autonomous execution;
- financial certainty;
- global accuracy.

Disclosures should look consistent across pages.

They must remain visible without overwhelming the primary workflow.

============================================================
26. TECHNICAL METADATA
============================================================

Preserve dynamic technical metadata where required:

strategy version
risk version
contract version
router version
provider identity
timestamps

But visually demote these below the actual decision data.

Never hard-code current version strings just for display.

Use contract values.

============================================================
27. RESPONSIVE AUDIT
============================================================

Audit every current page at:

375px
768px
1024px
1440px

Must have:

- no horizontal page overflow;
- no overlapping content;
- no clipped headings;
- no clipped values;
- no controls leaving viewport;
- mobile-friendly targets;
- readable lists;
- readable trading numbers;
- bottom navigation not covering content;
- reasonable density.

Do not solve responsive design by only shrinking font sizes.

Recompose layouts where necessary.

============================================================
28. ACCESSIBILITY
============================================================

Preserve/improve:

- proper heading order;
- navigation landmarks;
- form labels;
- keyboard access;
- visible focus;
- contrast;
- native elements;
- semantic sections;
- meaningful text states.

Use ARIA only when necessary.

Do not convey meaning by color only.

============================================================
29. REUSABLE COMPONENTS
============================================================

Use Ponytail discipline here.

Before creating a component ask:

Will multiple pages genuinely benefit from it?

Potentially justified components include:

PageHeader
SectionHeader
StatusBadge
PrimaryMetric
DefinitionRow
DataGrid

But DO NOT create all of these automatically.

Only create components with actual reuse.

Avoid generic abstraction layers whose only purpose is reducing ten lines
of JSX.

============================================================
30. EXISTING PRIMITIVES
============================================================

Audit and improve existing:

AppShell
Button
Notice
Skeleton
card styles
grid/stat styles
form controls

Prefer improving shared primitives rather than adding per-page hacks.

============================================================
31. CSS QUALITY
============================================================

Reduce repeated inline style constants when they represent shared visual
rules.

Prefer CSS variables for repeated:

spacing
surface
border
radius
typography
semantic states

Do not introduce:

\!important

unless unavoidable.

Do not create deep brittle selectors.

Do not add JavaScript viewport logic for layouts CSS can handle.

============================================================
32. ZERO PRODUCT-LOGIC CHANGE
============================================================

No intentional semantic changes to:

engine
strategy evaluation
AUTO
risk
NEWS
scanner backend
history persistence
chart-review backend
API contracts
BFF validation
historical evaluation
research

Do not modify backend data merely because a different frontend shape
would be easier.

============================================================
33. ENGINE / A10 LOCK
============================================================

Keep:

A10A = DONE / ACCEPTED

A10B1 = DONE / ACCEPTED

A10B2A = DONE / ACCEPTED

A10B2B =
UNLOCKED / NEXT
NOT STARTED

A10 =
ACTIVE / NOT COMPLETE

Do NOT start acquisition.

Do NOT download historical data.

Do NOT touch protected research.

============================================================
34. TESTS
============================================================

Update frontend tests to verify USER-OBSERVABLE SEMANTICS.

At minimum prove:

- main navigation remains correct;
- active navigation is clear;
- page headings exist;
- loading states remain functional;
- empty states remain functional;
- errors remain recoverable where currently supported;
- BUY remains BUY;
- SELL remains SELL;
- NO_TRADE remains NO_TRADE;
- Signal AI Stop Loss label is exactly clear;
- Signal AI Take Profit is displayed;
- displayed TP comes from target level === 1;
- TP2 is not displayed as a user-facing target;
- TP3 is not displayed as a user-facing target;
- missing TP1 displays “—”;
- risk rejection remains visibly non-actionable;
- risk reason remains visible;
- unavailable risk never fabricates prices;
- NEWS semantics remain unchanged;
- versions are still dynamically sourced;
- Scanner semantics remain unchanged;
- History links/detail remain functional.

Do not primarily test CSS classes.

Test behavior and visible meaning.

============================================================
35. E2E
============================================================

Use the EXISTING Playwright setup.

Do not add a new framework.

Cover representative user flows for:

/
 /signal-ai
 /scanner
 /history
 /chart-review

and history detail if an existing deterministic fixture supports it.

Check desktop and mobile representative layouts.

For /signal-ai verify user-visible:

Entry

Stop Loss (SL)

Take Profit (TP)

and verify TP2 / TP3 are absent from the primary displayed risk targets.

============================================================
36. VISUAL QA
============================================================

Tests passing is NOT sufficient.

After implementation, use browser/Playwright tooling to inspect:

375
768
1024
1440

for each current page.

Review manually for:

- visual hierarchy;
- density;
- alignment;
- spacing;
- readability;
- responsive behavior;
- duplicated content;
- excessive decoration;
- unnecessary cards;
- confusing color;
- inconsistent components.

Use UI UX Pro Max again during this QA pass.

Treat it as a reviewer:

“Does this look intentionally designed, restrained, and suitable for a
financial decision-support tool?”

Reject recommendations that violate the no-AI-slop constraints.

Do not commit temporary screenshots unless repo convention requires them.

============================================================
37. PONYTAIL FINAL CLEANUP PASS
============================================================

Before finalizing:

Use Ponytail to review the diff specifically for:

- unnecessary files;
- duplicate CSS;
- unnecessary components;
- over-abstraction;
- unused code;
- unnecessary dependencies;
- repetitive implementation;
- unrelated changes.

Simplify where possible without weakening clarity/tests.

This cleanup must NOT redesign the UI again.

============================================================
38. EXPECTED FILE SCOPE
============================================================

Expected changes primarily under:

apps/web/app/
apps/web/components/
apps/web/lib/
apps/web/tests/

Shared CSS changes are expected.

ZERO intentional changes under:

services/engine/app/
services/engine/tests/
services/engine/research/

Do not modify protected research.

============================================================
39. DOCUMENTATION
============================================================

Create:

docs/D141_PRODUCT_UI_REFINEMENT.md

Keep it concise.

Document:

- design principles;
- pages covered;
- shared visual changes;
- major hierarchy decisions;
- Signal AI Entry/SL/TP decision;
- responsive audit;
- accessibility;
- no semantic backend changes.

Create:

reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md

Do NOT mark final external acceptance.

Expected:

IMPLEMENTED / EXTERNAL_REVIEW_PENDING

Create:

prompts/OPTION_A_D141_FULL_PRODUCT_UI_REFINEMENT_PROMPT.md

Save THIS prompt verbatim including the required Ponytail and
UI UX Pro Max instructions.

Append a concise D141 decision entry to:

docs/DECISIONS.md

Do not rewrite A10 design documentation.

============================================================
40. VALIDATION
============================================================

From apps/web run:

pnpm lint
pnpm typecheck
pnpm test:run
pnpm build
pnpm test:e2e

Then repo root:

git diff --check
git status --short
git diff --name-only

Prove:

git diff 954963498e8a7d802ea44819391db29fd7be7dd5 -- \
  services/engine/app \
  services/engine/tests \
  services/engine/research

is empty.

============================================================
41. IMPLEMENTATION STATUS
============================================================

D141 is an implementation submission.

Do NOT self-accept it.

After implementation:

D141 =
IMPLEMENTED / EXTERNAL_REVIEW_PENDING

A10B2B =
UNLOCKED / NEXT
NOT STARTED

============================================================
42. COMMIT / PUSH
============================================================

Suggested commit:

ui: refine VSignal product experience

Push to origin/main.

Inspect resulting CI exactly once.

Do not repeatedly poll.

============================================================
43. FINAL REPORT
============================================================

Return:

- starting SHA;
- implementation SHA;
- confirmation Ponytail was used;
- confirmation UI UX Pro Max was used;
- changed files;
- pages audited;
- shared design-system changes;
- AppShell/navigation changes;
- Analisis changes;
- Signal AI changes;
- Scanner changes;
- History changes;
- History-detail changes;
- Chart Review changes;
- Signal AI risk before/after;
- exact TP source;
- confirmation TP2/TP3 backend contract remains unchanged;
- risk rejected behavior;
- unavailable behavior;
- responsive QA results at 375/768/1024/1440;
- accessibility changes;
- empty/loading/error-state changes;
- UI UX Pro Max recommendations intentionally rejected because they
  violated this spec, if any;
- Ponytail simplifications made;
- frontend unit test result;
- lint result;
- typecheck result;
- build result;
- E2E result;
- proof engine unchanged;
- provider calls;
- confirmation A10B2B not started;
- CI state after one check.

End exactly:

"VSignal full-product UI refinement is implemented and submitted for
external review.
Ponytail was used to keep the implementation focused and avoid unnecessary
code/context usage.
UI UX Pro Max was used for UI/UX audit and review under the VSignal design
constraints.
All current user-facing pages were audited for clarity, consistency,
responsive behavior, and accessibility.
The interface remains a restrained trading decision-support workspace,
not a marketing or generic AI dashboard.
Signal AI now prioritizes Entry, Stop Loss (SL), and one Take Profit (TP).
The displayed Take Profit uses the existing TP1 contract value; TP2 and
TP3 remain in the backend contract but are not displayed.
No engine, strategy, risk, NEWS, historical-evaluation, or API semantics
were changed.
A10B2A remains DONE / ACCEPTED.
A10B2B remains UNLOCKED / NEXT and has not started."```
