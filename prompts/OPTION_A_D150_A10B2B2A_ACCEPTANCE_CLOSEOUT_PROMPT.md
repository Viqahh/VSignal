# D150 — A10B2B2A Final Acceptance Closeout (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `674d2230c8a7ebc97e94794a2d3054cbdc979ef3`.

```text
VSignal — D150 / A10B2B2A FINAL ACCEPTANCE CLOSEOUT

Use Ponytail throughout.

This is a DOCUMENTATION / STATUS CLOSEOUT ONLY.

Do NOT change runtime.
Do NOT change tests.
Do NOT run Binance.
Do NOT run materialization.
Do NOT create a dataset root.
Do NOT start A10B2B2B.
Do NOT run replay or performance evaluation.

============================================================
1. HARD ACCEPTANCE GATE
============================================================

Expected HEAD exactly:

674d2230c8a7ebc97e94794a2d3054cbdc979ef3

Expected D149 CI:

35744715400

Require ALL:

- clean working tree;
- HEAD exactly matches expected SHA;
- CI belongs to exact SHA;
- engine = completed / success;
- web = completed / success;
- overall CI = completed / success.

If ANY condition fails:

STOP.

Do not edit.
Do not commit.
Do not push.

============================================================
2. ACCEPTANCE BASIS
============================================================

Record:

D149 implemented:

A10B2B2A —
Operator Runner + Controlled Live Binance Historical-Data Preflight.

Independent external review result:

PASS

P0 = 0
P1 = 0
P2 = 0

No additional runtime hardening is required.

============================================================
3. ACCEPTED OPERATOR SURFACE
============================================================

Freeze the operator commands:

preflight

materialize --root <PATH>

verify --root <PATH>

status --root <PATH>

No implicit command.

No default dataset root.

No --force.

No destructive reset.

============================================================
4. ACCEPTED ROOT SAFETY
============================================================

The production dataset root must be explicitly supplied and must resolve
outside the VSignal Git repository.

Accepted behavior:

- repository root rejected;
- every descendant of repository root rejected;
- external path accepted;
- unrelated non-empty external directory without snapshot.json rejected;
- empty external directory allowed;
- existing resumable A10 snapshot root allowed.

Recommended real-run root:

../VSignal-data/a10/historical-dataset-v0.1

resolved outside the repository.

No production dataset root exists yet.

============================================================
5. ACCEPTED MATERIALIZATION ORCHESTRATION
============================================================

Freeze:

materialize

does exactly:

accepted acquire_production_dataset(...)
then
accepted verify_persisted_dataset(...)

It does NOT own:

dataset semantics
pagination semantics
checkpoint semantics
gap semantics
hash semantics
replay
TP/SL outcomes
win rate
Signal Coverage
performance
accuracy

The accepted A10B2B1 layer remains authoritative.

============================================================
6. ACCEPTED VERIFY / STATUS DISTINCTION
============================================================

verify:

- performs accepted two-pass persisted verification;
- makes no Binance fetch;
- may produce trusted HistoricalDatasetManifest evidence only through the
  accepted sealed path.

status:

- reads operational checkpoint/file metadata only;
- clearly labels itself:
  OPERATIONAL STATUS — NOT DATASET VERIFICATION;
- may show progress counts/bytes;
- never establishes validity, hash, gap correctness or performance.

============================================================
7. ACCEPTED INTERRUPTION / RESUME MODEL
============================================================

KeyboardInterrupt is not converted into success.

A later interrupted real materialization leaves the accepted A10B2B1
durable checkpoint as the recovery boundary.

Re-running the same materialize command against the same external root
uses the accepted resume behavior.

The operator owns no second resume implementation.

============================================================
8. LIVE PREFLIGHT EVIDENCE
============================================================

Record the D149 live preflight truthfully.

Provider:

Binance Spot public historical klines

Configured base URL:

https://api.binance.com

via:

settings.binance_base_url

No API key.

Request:

BTCUSDT
M1

half-open range:

[2022-01-01T00:00:00Z,
 2022-01-01T00:05:00Z)

Observed:

HTTP requests = 1

rows = 5

first open =
2022-01-01T00:00:00Z

last open =
2022-01-01T00:04:00Z

parse_kline_row =
PASS for all 5

validate_candle =
PASS for all 5

provider/market =
BINANCE / CRYPTO

symbol/timeframe =
BTCUSDT / M1

all rows closed =
YES

all rows inside requested range =
YES

ascending unique =
YES

dataset persistence created =
NO

Preflight result:

PASS

============================================================
9. EVIDENCE LIMIT
============================================================

Be precise:

This live preflight proves:

- the operator's local environment could reach the accepted Binance Spot
  historical-klines endpoint at that moment;
- the returned tiny sample satisfied the accepted parser/validator
  boundary.

It does NOT prove:

- the full 2022–2024 dataset exists locally;
- every one of the 28 series will download successfully;
- uninterrupted Binance availability;
- dataset completeness;
- a production dataset hash;
- replay correctness;
- historical performance.

Do not inflate a one-request preflight into a provider SLA.

============================================================
10. ENVIRONMENT / SECRET WORDING
============================================================

Record accurately:

The operator reuses the accepted:

app.config.settings.binance_base_url

configuration surface.

Do not claim that Pydantic Settings never loads configuration from the
environment/.env.

The security claim is narrower:

- the operator does not manually open or dump `.env`;
- it does not print environment variables;
- it does not print database URLs;
- it does not print API keys, cookies, auth headers or secrets;
- Binance historical klines require no API key;
- the only configuration value intentionally displayed is the public
  Binance base URL.

============================================================
11. FROZEN CONTRACTS
============================================================

No change to:

historical-dataset-v0.1

window:
[2022-01-01T00:00:00Z,
 2025-01-01T00:00:00Z)

28 canonical series

provider identity:
BINANCE_SPOT_PUBLIC_KLINES

Candle identity:
BINANCE / CRYPTO

A10B2A dataset core

A10B2B1 acquisition/persistence

market_data

trading_modes

Phase 7

research

web

============================================================
12. FINAL STATUS
============================================================

Record:

A10B2B1 =
DONE / ACCEPTED

A10B2B2 =
ACTIVE / IMPLEMENTATION

A10B2B2A =
DONE / ACCEPTED

A10B2B2B =
UNLOCKED / NEXT
NOT STARTED

A10 =
ACTIVE / NOT COMPLETE

Final D149 review:

PASS
P0 = 0
P1 = 0
P2 = 0

============================================================
13. CLAIM BOUNDARIES
============================================================

After D150 it remains TRUE:

- no full production historical dataset exists;
- no production dataset hash exists;
- none of the 28 production series has been materialized;
- historical replay has not run;
- no historical win rate exists;
- no Signal Coverage result exists;
- no historical performance exists;
- no profitability evidence exists;
- no global VSignal accuracy number exists.

The five preflight rows are disposable connectivity evidence, not the
production dataset.

============================================================
14. PROTECTED RESEARCH
============================================================

Preserve:

R2C = LOCKED / DO NOT RUN

Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED

2026 EXTERNAL HOLDOUT = UNTOUCHED

A10B2B2B may use only fresh Binance Spot public historical data.

============================================================
15. DOCUMENTATION
============================================================

Update minimally:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md
reviews/OPTION_A_A10B2B2A_PREFLIGHT_REVIEW_CHECKLIST.md

Create:

prompts/OPTION_A_D150_A10B2B2A_ACCEPTANCE_CLOSEOUT_PROMPT.md

Save THIS prompt verbatim.

Preserve D149 as the implementation/live-preflight evidence.

Do not rewrite unrelated history.

============================================================
16. REVIEW CHECKLIST CLOSEOUT
============================================================

Close:

reviews/OPTION_A_A10B2B2A_PREFLIGHT_REVIEW_CHECKLIST.md

Record:

Final external review =
PASS

P0 = 0
P1 = 0
P2 = 0

A10B2B2A =
DONE / ACCEPTED

A10B2B2B =
UNLOCKED / NEXT
NOT STARTED

State clearly:

no full dataset materialization occurred during D149/D150.

============================================================
17. ZERO EXECUTABLE DIFF
============================================================

D150 is docs/status/review/prompt only.

Prove zero diff introduced by D150 under:

services/engine/app
services/engine/scripts
services/engine/tests
services/engine/research
apps/web

against:

674d2230c8a7ebc97e94794a2d3054cbdc979ef3

No executable/test change.

============================================================
18. VALIDATION
============================================================

Run:

git diff --check
git status --short
git diff --name-only

All changes must be docs/status/review/prompt only.

Provider calls:

Binance = 0
Alpha Vantage = 0
Gemini = 0
Vercel = 0

No test rerun required because D149 exact-SHA CI is the acceptance gate.

============================================================
19. COMMIT / PUSH
============================================================

Suggested commit:

docs: accept A10 real-data operator preflight

Push to origin/main.

Inspect resulting CI exactly once.

Do not repeatedly poll.

============================================================
20. NEXT STEP — DO NOT EXECUTE
============================================================

After D150:

A10B2B2B =
UNLOCKED / NEXT

The next task is the controlled full production dataset materialization.

Do NOT run it in D150.

The later task will:

- use the accepted operator;
- use an explicit external root;
- acquire all 28 canonical series;
- permit checkpointed resume if interrupted;
- perform accepted two-pass verification;
- produce the first real production dataset hash if and only if
  verification passes.

Replay/performance remains a later slice.

============================================================
21. FINAL REPORT
============================================================

Return:

- starting SHA;
- D149 CI gate;
- D150 acceptance SHA;
- Ponytail usage;
- changed files;
- confirmation docs/status-only;
- final review P0/P1/P2;
- accepted operator commands;
- root-safety contract;
- live-preflight evidence recorded;
- environment/secret wording corrected if needed;
- confirmation zero executable/test diff;
- provider calls;
- protected-research state;
- confirmation no full dataset/hash/performance exists;
- A10B2B2A final status;
- A10B2B2B status;
- CI after one check.

End exactly:

"A10B2B2A operator runner and controlled live Binance preflight are DONE /
ACCEPTED.
Final external review: PASS — P0 = 0, P1 = 0, P2 = 0.
The accepted operator requires an explicit external dataset root, reuses
the accepted A10B2B1 acquisition and two-pass verification boundaries, and
keeps operational status distinct from dataset verification.
The D149 live preflight used exactly one Binance Spot historical-klines
request through the accepted configured base URL and the five returned
candles passed the accepted parser and validator.
The preflight persisted no production dataset files.
No full historical dataset has been materialized, no production dataset
hash exists, and no replay or historical performance result has been
generated.
Protected research remains untouched.
A10B2B1 remains DONE / ACCEPTED.
A10B2B2A is DONE / ACCEPTED.
A10B2B2B is UNLOCKED / NEXT and has not started.
A10 remains ACTIVE / NOT COMPLETE."```
