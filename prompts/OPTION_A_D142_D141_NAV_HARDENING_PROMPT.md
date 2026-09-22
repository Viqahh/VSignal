# D142 — D141 External-Review Micro-Hardening: Nested Navigation Active State (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `5912ed78b52ab0fdc0dbd1f3aae74fcb21f18483`.

```text
VSignal — D142 / D141 EXTERNAL-REVIEW MICRO-HARDENING
Nested Navigation Active State

Use Ponytail throughout this task.

This is a VERY SMALL frontend UX/accessibility hardening.

Do NOT repeat the D141 UI audit.
Do NOT redesign anything.
Do NOT reopen the design system.
Do NOT start A10B2B.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

5912ed78b52ab0fdc0dbd1f3aae74fcb21f18483

Expected D141 CI:

35721859840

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
2. EXTERNAL REVIEW VERDICT
============================================================

D141 external review:

P0 = 0
P1 = 0
P2 = 1

Finding:

The shared AppShell determines navigation active state using exact pathname
equality.

This works for:

/history

but fails for the current user-facing nested route:

/history/[id]

Therefore, when viewing a history detail page, neither desktop nor mobile
navigation identifies “Riwayat” as the current section.

D141 explicitly includes /history/[id], and its navigation/accessibility
contract requires the current product section to remain clear.

============================================================
3. REQUIRED FIX
============================================================

Introduce the smallest route-aware active-state rule.

Required semantics:

For root:

href === "/"

is active ONLY when:

pathname === "/"

For any non-root navigation item:

active when:

pathname === href

OR

pathname starts with:

`${href}/`

Conceptually:

function isNavItemActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

Exact implementation is your choice.

Do NOT use an unsafe rule such as:

pathname.startsWith(href)

without the slash boundary, because:

/history-other

must NOT activate:

/history

============================================================
4. APPLY CONSISTENTLY
============================================================

Use the same active calculation for:

desktop navigation

and

mobile bottom navigation.

Both must continue to expose:

aria-current="page"

for the active navigation destination.

Do not duplicate two slightly different active algorithms.

============================================================
5. REQUIRED REGRESSIONS
============================================================

Extend the existing AppShell unit tests.

Prove:

A. pathname "/"
   → Analisis active
   → exactly one active item per nav.

B. pathname "/signal-ai"
   → Signal AI active.

C. pathname "/history"
   → Riwayat active.

D. pathname "/history/abc-123"
   → Riwayat active on BOTH desktop and mobile.

E. pathname "/history/some/deeper/path"
   → Riwayat remains active.

F. pathname "/history-other"
   → Riwayat NOT active.

G. no unrelated navigation item receives aria-current.

Preserve the existing five navigation destinations exactly.

============================================================
6. SCOPE
============================================================

Expected runtime change:

apps/web/components/app-shell/AppShell.tsx

Expected test change:

apps/web/tests/unit/appShell.test.tsx

Minimal D141 review/docs update is allowed:

reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md
docs/D141_PRODUCT_UI_REFINEMENT.md
docs/DECISIONS.md

Create:

prompts/OPTION_A_D142_D141_NAV_HARDENING_PROMPT.md

Save this prompt verbatim.

Do NOT modify unrelated page CSS/components.

============================================================
7. PONYTAIL DISCIPLINE
============================================================

This is a tiny fix.

Use Ponytail to avoid:

- rereading unrelated pages;
- reopening engine code;
- new dependencies;
- generic routing abstractions;
- new navigation frameworks;
- unrelated cleanup;
- design-system churn.

No UI UX Pro Max invocation is necessary for this narrow fix.

============================================================
8. ZERO SEMANTIC CHANGE
============================================================

Do NOT change:

engine
API contracts
strategy
AUTO
risk
NEWS
scanner semantics
history persistence
chart review
historical evaluation
A10

No provider calls.

============================================================
9. A10 STATUS
============================================================

Keep:

A10A = DONE / ACCEPTED
A10B1 = DONE / ACCEPTED
A10B2A = DONE / ACCEPTED
A10B2B = UNLOCKED / NEXT, NOT STARTED
A10 = ACTIVE / NOT COMPLETE

============================================================
10. VALIDATION
============================================================

Run from apps/web:

pnpm lint
pnpm typecheck
pnpm test:run
pnpm build

Run the existing E2E suite if normal project validation requires it:

pnpm test:e2e

Then:

git diff --check

Prove zero diff against D141 under:

services/engine/app
services/engine/tests
services/engine/research

============================================================
11. REVIEW STATUS
============================================================

After implementation:

D141 UI implementation remains the same accepted candidate.

D142 closes the single external-review P2.

Status:

D141 =
EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING

Do NOT self-accept D141 yet.

============================================================
12. COMMIT / PUSH
============================================================

Suggested commit:

fix: preserve active nav on nested pages

Push to origin/main.

Inspect resulting CI exactly once.

Do not repeatedly poll.

============================================================
13. FINAL REPORT
============================================================

Return:

- starting SHA;
- D142 SHA;
- confirmation Ponytail used;
- changed files;
- exact active-route rule;
- root-route behavior;
- nested history behavior;
- segment-boundary protection;
- desktop aria-current behavior;
- mobile aria-current behavior;
- unit tests;
- lint/typecheck/build;
- E2E if run;
- proof engine unchanged;
- provider calls = 0;
- confirmation A10B2B not started;
- CI state after one check.

End exactly:

"D141 external-review navigation hardening is complete and submitted for
final acceptance.
The Riwayat navigation state now remains active on /history/[id] and deeper
history routes on both desktop and mobile.
Route matching is segment-safe and does not activate /history for unrelated
paths such as /history-other.
No product, engine, API, strategy, risk, NEWS, scanner, history-storage, or
A10 semantics were changed.
A10B2A remains DONE / ACCEPTED.
A10B2B remains UNLOCKED / NEXT and has not started."```
