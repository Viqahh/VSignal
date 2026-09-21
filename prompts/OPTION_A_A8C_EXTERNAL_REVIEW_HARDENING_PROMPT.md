VSignal — D115 / A8C EXTERNAL-REVIEW HARDENING

This is a SMALL targeted A8C hardening task.

Do NOT restart A8C.
Do NOT rewrite D114.
Do NOT start A9.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

833e0cff897aacdba9b15d78f1a582d336ea864d

Expected CI run:

35570414189

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35570414189 belongs to that SHA;
- web = completed / success;
- engine = completed / success;
- overall conclusion = success.

If CI is still running, failed, cancelled, or belongs to another SHA:

STOP.
Do not edit.
Do not commit.
Report status only.

Do not rerun old CI.

============================================================
2. EXTERNAL REVIEW RESULT
============================================================

D114 external implementation review found:

P0 = 0
P1 = 1
P2 = 0

One contract-integrity finding must be closed before A8C acceptance.

Everything else in D114 remains authoritative.

============================================================
3. FINDING P1 — STYLE HORIZON POLICY MUST BE
   MECHANICALLY IMMUTABLE
============================================================

Current D114 code defines:

STYLE_HORIZON_SECONDS

as a normal mutable dict.

That violates the accepted A8 contract that the v0.2 TradingStyle
holding-horizon values are a frozen runtime policy.

A caller could currently mutate the mapping after import and change
`holding_horizon_seconds` / `expires_at` while:

risk_version == "risk-v0.2"

remains unchanged.

That breaks reproducibility/version integrity.

Harden this.

In:

services/engine/app/trading_modes/risk.py

replace the mutable runtime mapping with an immutable mapping following
the already-accepted risk-v0.1 precedent.

Use:

collections.abc.Mapping
types.MappingProxyType

Expected semantic shape:

STYLE_HORIZON_SECONDS: Mapping[TradingStyle, int] = MappingProxyType(
    {
        TradingStyle.SCALPING: 10_800,
        TradingStyle.DAY_TRADE: 43_200,
        TradingStyle.SWING: 432_000,
        TradingStyle.POSITION: 2_592_000,
    }
)

Do not expose a reachable mutable backing dictionary.

Do NOT alter the four values.

Do NOT alter:
- RiskDecisionV2 fields;
- expiry formula;
- risk geometry;
- TradingStyle semantics;
- timeframe semantics;
- risk version;
- analysis version;
- signal version;
- feature version.

============================================================
4. REQUIRED MUTATION-PROOF REGRESSION
============================================================

Add a focused regression under the existing A8C risk test surface.

It must prove callers cannot mutate the production policy.

For example:

with pytest.raises(TypeError):
    STYLE_HORIZON_SECONDS[TradingStyle.SCALPING] = ...

Also prove after the attempted mutation:

STYLE_HORIZON_SECONDS[TradingStyle.SCALPING] == 10800

and evaluate a normal SCALPING plan to prove:

holding_horizon_seconds == 10800

No production policy value may be restored manually in test teardown;
the mutation must have been impossible in the first place.

Keep all existing exact-value and all-28 tests.

============================================================
5. DOCUMENTATION / REVIEW EVIDENCE
============================================================

Update:

docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md

so the horizon section truthfully records that the policy is a
read-only MappingProxyType-backed Mapping, not a mutable dict.

Update:

reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md

with a D115 external-review hardening section recording:

- external finding P1;
- mutable dict problem;
- MappingProxyType fix;
- mutation-proof regression;
- values unchanged;
- no semantic change beyond enforcing the already-accepted frozen
  contract.

Append:

D115 — A8C external-review hardening: immutable style-horizon policy

to:

docs/DECISIONS.md

Create:

prompts/OPTION_A_A8C_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Do not modify the original D114 implementation prompt.

CURRENT_PHASE.md / docs/ROADMAP.md need change only if needed to record
D115 evidence while keeping:

A8C = REVIEW_PENDING
A8 = ACTIVE
A9 = LOCKED

README.md should not change unless there would otherwise be a direct
current-state contradiction.

============================================================
6. FORBIDDEN
============================================================

Do NOT change:

services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/app/persistence/
services/engine/app/config.py
services/engine/app/__init__.py

services/engine/app/api/analysis.py
services/engine/app/api/analysis_service.py
services/engine/app/api/__init__.py
services/engine/app/api/market_data.py

services/engine/app/trading_modes/signal.py
services/engine/app/trading_modes/analysis.py
services/engine/app/trading_modes/features.py
services/engine/app/trading_modes/acquisition.py

services/engine/app/api/analysis_v2.py
services/engine/app/api/analysis_v2_service.py
services/engine/app/main.py

services/engine/pyproject.toml
services/engine/research/
services/engine/alembic/
apps/web/
.github/

No strategy change.
No risk retuning.
No route change.
No ReferenceQuote change.
No History.
No Gemini.
No A9.
No migration.
No dependency change.

============================================================
7. TESTS
============================================================

Run from services/engine:

ruff check app/trading_modes/risk.py tests/trading_modes/test_risk_v2.py

pytest -q \
  tests/trading_modes/test_risk_v2.py \
  tests/trading_modes/test_risk_parity_v1.py \
  tests/trading_modes/test_analysis_v2.py \
  tests/api/test_analysis_v2.py

Then run the full engine suite ONCE:

pytest -q

Do not repeatedly run the full suite.

============================================================
8. MECHANICAL CHECK
============================================================

From repo root:

git diff --check
git diff --name-only
git status --short

Against starting SHA:

833e0cff897aacdba9b15d78f1a582d336ea864d

the only executable/test changes should be:

services/engine/app/trading_modes/risk.py
services/engine/tests/trading_modes/test_risk_v2.py

plus narrow docs/review/prompt/status evidence.

Prove zero diff under all frozen paths and:

apps/web/
.github/
services/engine/research/
services/engine/pyproject.toml

============================================================
9. STATUS AFTER D115
============================================================

A0-A7 = DONE / ACCEPTED

A8 = ACTIVE

A8A = DONE / ACCEPTED
A8B = DONE / ACCEPTED
A8C = REVIEW_PENDING

A9-A14 = LOCKED / FUTURE

Do NOT accept A8C in this task.
Do NOT mark A8 DONE.
Do NOT unlock A9.

============================================================
10. NETWORK
============================================================

Binance live calls = 0
Gemini calls = 0

No live provider smoke.

============================================================
11. COMMIT / PUSH
============================================================

After all checks pass:

git commit -m "fix: freeze A8C style horizon policy"

Push to origin/main.

Do not amend D114.

After push inspect CI at most once.

Do not repeatedly poll.

============================================================
12. FINAL REPORT
============================================================

Return:

- starting SHA;
- new SHA;
- changed files;
- exact MappingProxyType implementation;
- mutation-proof test result;
- confirmation all four horizon values unchanged;
- focused test result;
- full engine pytest result;
- ruff result;
- zero unrelated runtime diff;
- protected research state unchanged;
- Binance = 0;
- Gemini = 0;
- A8C = REVIEW_PENDING;
- A8 = ACTIVE;
- A9 = LOCKED;
- pushed CI run/status after one check.

End exactly:

"A8C external-review hardening is implemented and ready for final
acceptance review.
The style-horizon policy is now mechanically immutable.
A8C is not yet accepted.
A9 has not started."
