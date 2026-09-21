VSignal — D116 / A8C + A8 FINAL ACCEPTANCE CLOSEOUT

This is a docs/status-only acceptance closeout.

DO NOT implement A9.

============================================================
1. HARD GATES
============================================================

Expected HEAD exactly:

93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022

Expected CI run:

35572221413

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- HEAD exactly equals the SHA above;
- CI run 35572221413 belongs to that exact SHA;
- web = completed / success;
- engine = completed / success;
- overall CI conclusion = success.

If CI is still running, failed, cancelled, or belongs to another SHA:

STOP.
Do not edit.
Do not commit.
Report status only.

Do not rerun tests or CI.

============================================================
2. ACCEPTANCE BASIS
============================================================

Accepted A8A design:

D109 — technical design freeze
D110 — external-review hardening
D111 — A8A final acceptance

Accepted A8B foundation:

D112 — implementation
D113 — A8B final acceptance

A8C implementation:

D114
833e0cff897aacdba9b15d78f1a582d336ea864d

A8C external-review hardening:

D115
93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022

Final external review result after D115:

PASS

P0 = 0
P1 = 0
P2 = 0

No remaining A8C implementation blocker.

============================================================
3. ACCEPT A8C
============================================================

Record A8C as DONE / ACCEPTED.

Accepted A8C head:

93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022

Accepted A8C runtime contract includes:

- trend-baseline-v0.2 compatibility evaluator;
- exact M15/H1/H4 scoring parity with v0.1;
- risk-v0.2;
- RiskDecisionV2;
- explicit TradingStyle independent from Timeframe;
- all 28 Style × Timeframe combinations valid;
- exact canonical risk parity against v0.1;
- immutable style-horizon runtime policy;
- decision-support-analysis-v0.2;
- authoritative ReferenceQuoteService reuse;
- GET /api/v2/analysis/{symbol};
- no History v2;
- no Gemini v2;
- no Scanner expansion;
- no StrategyFamily/AUTO;
- accepted v1 surfaces remain unchanged.

============================================================
4. ACCEPTED STYLE-HORIZON POLICY
============================================================

Record D115's final immutable policy:

STYLE_HORIZON_SECONDS is a read-only
MappingProxyType-backed Mapping.

Exact values:

SCALPING   = 10800
DAY_TRADE  = 43200
SWING      = 432000
POSITION   = 2592000

The policy cannot be mutated at runtime without changing code/version.

For actionable plans:

expires_at =
analysis_candle.close_time
+ holding_horizon_seconds

For non-actionable / NO_TRADE plans:

holding_horizon_seconds = None
expires_at = None

trading_style remains present.

============================================================
5. ACCEPTED VERSION IDENTITIES
============================================================

contract_version =
decision-support-analysis-v0.2

feature_version =
features-v0.2

strategy_version =
trend-baseline-v0.2

risk_version =
risk-v0.2

Do not introduce baseline_strategy_version.

============================================================
6. ACCEPTED V2 DOMAIN
============================================================

Timeframes:

M1
M5
M15
M30
H1
H4
D1

TradingStyles:

SCALPING
DAY_TRADE
SWING
POSITION

All 28 combinations remain valid.

No compatibility matrix.

Symbols remain:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

============================================================
7. ACCEPTED HTTP / TRUST BOUNDARY
============================================================

Accepted route:

GET /api/v2/analysis/{symbol}

Required inputs:

timeframe
trading_style

No strategy selector exists in A8.

Authoritative reference entry comes only from the accepted server-owned:

ReferenceQuoteService
-> BinanceReferenceQuoteProvider

Never from:

- client input;
- candle.close fallback;
- Gemini;
- chart image;
- next-candle open;
- arbitrary user price.

No usable quote:

deterministic analysis remains available;
risk_scenario =
UNAVAILABLE_NO_REFERENCE_ENTRY.

============================================================
8. ACCEPTED A8C TEST EVIDENCE
============================================================

Record D114 local evidence:

focused A8C:
186 passed

accepted v1 regression set:
399 passed

full engine:
2094 passed, 151 skipped

ruff:
PASS

Record D115 hardening evidence:

focused hardening:
92 passed

full engine:
2095 passed, 151 skipped

ruff:
PASS

Record CI run 35572221413 as pushed-head regression evidence once both
jobs are confirmed completed/success.

Do not rerun these tests in D116.

============================================================
9. CLOSE A8 AS A WHOLE
============================================================

Because:

A8A = DONE / ACCEPTED
A8B = DONE / ACCEPTED
A8C = DONE / ACCEPTED

record:

A8 — Expanded-Timeframe + Trading-Style Engine v2
= DONE / ACCEPTED

This acceptance means A8 delivered:

- seven canonical primary timeframes;
- independent TradingStyle;
- all 28 Style × Timeframe configurations;
- v2 history acquisition;
- features-v0.2;
- trend-baseline-v0.2 compatibility evaluator;
- risk-v0.2;
- style-driven absolute holding horizons;
- decision-support-analysis-v0.2;
- GET /api/v2/analysis/{symbol};
- v0.1 compatibility/parity evidence;
- preserved legacy/research boundaries.

Do NOT claim A8 delivered:

- multiple StrategyFamily implementations;
- AUTO;
- historical accuracy/win-rate evaluation v2;
- forward outcome tracking;
- Performance UI;
- production hardening.

Those remain future phases.

============================================================
10. STATUS AFTER D116
============================================================

A0-A8 = DONE / ACCEPTED

A9 = UNLOCKED / NEXT

A10-A14 = LOCKED / FUTURE

Do NOT implement A9 in this task.

Do NOT unlock A10.

============================================================
11. A9 IDENTITY
============================================================

Record the next phase exactly as:

A9 — Multi-Strategy Engine + Deterministic Auto Router

A9 owns future implementation of:

TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT
AUTO

Do not implement any of them during this closeout.

============================================================
12. PROTECTED RESEARCH STATE
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

No protected research artifact may be read, changed, regenerated,
reinterpreted, or consumed.

============================================================
13. DOCUMENTATION / STATUS
============================================================

Update only minimum living acceptance/status documentation.

Expected:

docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md
reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md
docs/DECISIONS.md
docs/ROADMAP.md
CURRENT_PHASE.md

README.md only if required to remove a direct current-state
contradiction.

Create:

prompts/OPTION_A_A8C_A8_ACCEPTANCE_CLOSEOUT_PROMPT.md

Append:

D116 — A8C final acceptance / A8 complete / A9 unlocked

to:

docs/DECISIONS.md

Do not rewrite D109-D115 history.

============================================================
14. REVIEW CHECKLIST CLOSEOUT
============================================================

Close the genuine external-review boxes in:

reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md

Record:

- D114 implementation evidence;
- D115 hardening evidence;
- final external review PASS;
- P0 = 0 / P1 = 0 / P2 = 0;
- accepted A8C head =
  93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022;
- CI run 35572221413 green;
- A8C accepted;
- A8 complete.

============================================================
15. FORBIDDEN CHANGES
============================================================

No runtime code.

No test change.

No pyproject change.

No API change.

No app/main.py change.

No frontend.

No migration.

No CI/workflow.

No research change.

No A9 implementation.

No Binance call.

No Gemini call.

============================================================
16. MECHANICAL VALIDATION
============================================================

Run only:

git diff --check
git diff --name-only
git status --short

Prove zero diff under:

services/engine/app/
services/engine/tests/
services/engine/pyproject.toml
services/engine/research/
services/engine/alembic/
apps/web/
.github/

The green D115 CI is the executable regression evidence.

============================================================
17. COMMIT / PUSH
============================================================

Commit directly on the D115 head.

Suggested commit:

docs: accept A8 trading-style engine v2

Push to origin/main.

Do not amend D114/D115.

Do not repeatedly poll CI.

============================================================
18. FINAL REPORT
============================================================

Return:

- starting SHA;
- accepted A8C head;
- D116 closeout SHA;
- CI run 35572221413 engine/web conclusions;
- changed files;
- D114 + D115 acceptance basis;
- final P0/P1/P2 result;
- zero runtime/test/pyproject/research/frontend diff;
- A8C = DONE / ACCEPTED;
- A8 = DONE / ACCEPTED;
- A9 = UNLOCKED / NEXT;
- A10-A14 = LOCKED / FUTURE;
- protected research state unchanged;
- Binance = 0;
- Gemini = 0.

End exactly:

"A8C Trading-Style Risk + Analysis v2 is DONE / ACCEPTED.
A8 Expanded-Timeframe + Trading-Style Engine v2 is DONE / ACCEPTED.
A9 Multi-Strategy Engine + Deterministic Auto Router is UNLOCKED / NEXT.
No A9 runtime implementation was started during this closeout."
