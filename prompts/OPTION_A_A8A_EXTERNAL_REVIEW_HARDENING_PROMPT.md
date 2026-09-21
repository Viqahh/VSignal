A8A EXTERNAL REVIEW HARDENING — D110

Do NOT restart A8A.
Do NOT reset or amend D109.
Do NOT implement A8B or A8C.

Create one small docs/design-only hardening commit on top of D109.

Expected starting HEAD exactly:

d0d9956148a9e2357184df084d2edd8a0038a4dc

Before editing:

git status --short
git rev-parse HEAD

Require:
- clean working tree;
- exact HEAD above.

If either fails:
STOP.

Everything in D109 remains authoritative unless explicitly hardened below.

============================================================
FINDING 1 — FREEZE A8B PACKAGE/DISTRIBUTION OWNERSHIP
============================================================

The repository currently uses an explicit setuptools package list in:

services/engine/pyproject.toml

rather than automatic package discovery.

The future new runtime package:

services/engine/app/trading_modes/

therefore cannot be treated as source files that merely happen to exist.

Harden the A8 design:

A8B explicitly owns ensuring `app.trading_modes` is included in the
engine's package/distribution configuration under the repository's
existing packaging mechanism.

If A8B creates nested Python subpackages under `app.trading_modes`,
they must also be included according to the chosen existing setuptools
configuration.

This packaging change is allowed in A8B because
`services/engine/pyproject.toml` is not part of the historical research
guard's `_FROZEN_LEGACY_PRODUCTION_PATHS`.

Do NOT broaden this into a repository-wide packaging cleanup.

Do NOT attempt to fix or reorganize unrelated previously-accepted
packages in A8B.

A8B must include an offline packaging/import regression proving the new
runtime package is available in the same installed execution model used
by the engine.

A8A itself remains docs-only and MUST NOT edit pyproject.toml.

============================================================
FINDING 2 — FREEZE AUTHORITATIVE REFERENCE ENTRY FOR ANALYSIS V2
============================================================

The v2 analysis design currently says client-authored entry values are
not trusted, but does not explicitly freeze where the risk-v0.2
reference entry comes from.

Harden this now.

A8C MUST reuse the existing accepted server-owned reference-quote
boundary:

app.reference_quotes.ReferenceQuoteService
and its accepted Binance Spot reference-quote provider behavior.

The v2 analysis route/service must preserve the same trust principle as
v1:

- the client never supplies an authoritative entry price;
- candle.close must never be substituted as a fabricated reference
  entry;
- AI/Gemini/image extraction must never create the authoritative entry;
- the authoritative reference entry comes only from the accepted
  server-owned ReferenceQuote path.

When a usable reference quote exists:
risk-v0.2 may evaluate the trade plan against that quote.

When the reference quote is unavailable, stale, invalid, rate-limited,
or otherwise unusable:

- deterministic technical analysis v2 still succeeds;
- the risk scenario degrades to the v2 equivalent of
  UNAVAILABLE_NO_REFERENCE_ENTRY;
- no entry/stop/targets are fabricated merely to avoid that unavailable
  state.

A8 does NOT redesign the reference-quote provider.

A8 does NOT add another price provider.

No live provider request is needed in A8A.

============================================================
FINDING 3 — FREEZE VERSION-PROVENANCE FIELD NAMES
============================================================

Do not introduce a new public field named:

baseline_strategy_version

for analysis-v0.2.

That would unnecessarily diverge from the accepted provenance vocabulary
and make A9 evolution harder.

Freeze the v2 provenance structure to preserve these semantic field
names:

contract_version
feature_version
strategy_version
risk_version

For A8:

contract_version =
decision-support-analysis-v0.2

feature_version =
features-v0.2

strategy_version =
trend-baseline-v0.2

risk_version =
risk-v0.2

`trend-baseline-v0.2` remains only the A8 baseline compatibility
evaluator.

Do NOT introduce StrategyFamily selection in A8.

A9 may later add/extend the strategy-family dimension under its own
separately-reviewed contract without requiring A8 to rename the
provenance field.

Update every A8A doc/checklist phrase currently saying
`baseline_strategy_version` accordingly.

============================================================
FINDING 4 — FREEZE MECHANICAL RISK-V0.2 PARITY
============================================================

The design already says risk-v0.2 does not retune risk geometry.

Make that mechanically testable.

For the three original canonical pairs:

M15 + SCALPING
H1  + DAY_TRADE
H4  + SWING

given equivalent:

- SignalDecision semantics;
- FeatureRow semantics;
- analysis Candle;
- authoritative reference entry;

risk-v0.2 MUST match risk-v0.1 on all shared behavioral semantics:

- candidate direction;
- final direction;
- entry;
- ATR value used by risk;
- structure reference;
- structure stop;
- minimum stop;
- risk distance;
- maximum allowed risk distance;
- stop;
- TP1 / TP2 / TP3 price and R multiple;
- risk rejection/no-trade reason semantics;
- expiry timestamp.

The allowed intentional differences are only those required by the new
contract:

- risk_version is risk-v0.2;
- TradingStyle is now an explicit independent input rather than derived
  from Timeframe;
- v2 uses the new horizon metadata field instead of v0.1 horizon_bars;
- v2 model/type identity may differ.

For the three matching canonical pairs above, the absolute horizon
duration is deliberately identical to v0.1, so `expires_at` must also
match exactly for equivalent inputs.

A8C must contain explicit parity tests for this.

This requirement does NOT mean unconventional combinations such as
SCALPING+D1 or POSITION+M1 must behave like a v0.1 pair.

There is no v0.1 equivalent for those combinations.

============================================================
FINDING 5 — FREEZE V2 HORIZON FIELD NAMES NOW
============================================================

A8A is a technical design freeze.

Do not leave the public/domain horizon field name as a "working name"
for A8C to decide.

Freeze exactly:

trading_style: TradingStyle

holding_horizon_seconds: int | None

expires_at: datetime | None

Semantics:

- `trading_style` is always the explicit authoritative selected style;
- `holding_horizon_seconds` is the absolute VSignal style horizon for an
  accepted actionable risk plan;
- `expires_at` is:
  analysis_candle.close_time + holding_horizon_seconds;
- for a NO_TRADE / non-actionable plan, horizon-plan fields may be None
  according to the v2 RiskDecision contract;
- `horizon_bars` is NOT a v2 authoritative field and must not be reused
  under a new meaning.

Frozen duration values remain unchanged:

SCALPING   = 10800
DAY_TRADE  = 43200
SWING      = 432000
POSITION   = 2592000

No compatibility matrix is introduced.

All 28 Style/Timeframe combinations remain valid.

============================================================
FINDING 6 — FREEZE V2 API INTEGRATION WITHOUT TOUCHING FROZEN API FILES
============================================================

A8C owns a new sibling v2 HTTP route implementation.

Freeze the integration constraint:

- create a NEW v2 analysis route/service module rather than modifying the
  accepted v1 analysis route/service;
- register the new router through application composition in
  `app/main.py`;
- do NOT modify the historical-guard-frozen files:
  `services/engine/app/api/__init__.py`
  `services/engine/app/api/market_data.py`;
- do NOT modify:
  `GET /api/v1/analysis/{symbol}`;
- the new public route remains:
  `GET /api/v2/analysis/{symbol}`
  with:
  symbol
  timeframe
  trading_style

Do not freeze an unnecessary exact Python filename if the architecture
does not require one, but the route must be a new sibling surface.

A8C tests must prove the existing v1 route continues its accepted
M15/H1/H4 behavior unchanged.

============================================================
SCOPE / FILES
============================================================

This D110 task is docs/design only.

Expected changes primarily:

- docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md
- reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md
- docs/DECISIONS.md

Update CURRENT_PHASE.md or docs/ROADMAP.md only if necessary to record
D110 without changing phase status.

README.md should not change unless a direct current-state contradiction
would otherwise remain.

Create:

prompts/OPTION_A_A8A_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Append:

D110 — A8A external-review hardening

to docs/DECISIONS.md.

Do NOT modify the original D109 prompt.

============================================================
STATUS
============================================================

After D110:

A0-A7 = DONE / ACCEPTED

A8 = ACTIVE

A8A = REVIEW_PENDING

A8B = LOCKED

A8C = LOCKED

A9-A14 = LOCKED / FUTURE

Do NOT mark A8A accepted.

============================================================
FORBIDDEN
============================================================

No executable runtime code.

No tests.

No pyproject edit in THIS docs-only task.

No frontend.

No migration.

No CI/workflow.

No research file.

No historical baseline SHA change.

No Binance request.

No Gemini request.

No A8B/A8C implementation.

Protected research state remains:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

============================================================
MECHANICAL CHECKS
============================================================

Run only:

git diff --check
git diff --name-only
git status --short

Prove zero diff under:

services/engine/app/
services/engine/tests/
services/engine/research/
services/engine/alembic/
apps/web/
.github/

Also prove:

services/engine/pyproject.toml

is unchanged in D110.

============================================================
COMMIT / PUSH
============================================================

Commit one docs/design-only hardening commit.

Suggested message:

docs: harden A8 technical design

Push to origin/main.

Do not repeatedly poll CI.

============================================================
FINAL REPORT
============================================================

Return:

- exact starting SHA;
- exact new SHA;
- changed files;
- Finding 1-6 closure;
- confirmation pyproject itself remains unchanged in D110 but A8B now
  explicitly owns the required package registration;
- authoritative ReferenceQuote behavior frozen;
- exact v2 provenance field names;
- exact risk parity contract;
- exact horizon field names and seconds;
- API v2 integration boundary;
- zero runtime/test/research/frontend diff;
- protected research state unchanged;
- Binance = 0;
- Gemini = 0;
- A8A = REVIEW_PENDING;
- A8B/A8C = LOCKED.

End:

"A8A external-review hardening is ready for final acceptance review.
No A8B/A8C runtime implementation has started."
