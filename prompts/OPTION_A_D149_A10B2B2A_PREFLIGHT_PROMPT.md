# D149 — A10B2B2A Controlled Real-Data Preflight (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `e89f4703ee4dbeba7878eb7d8162f9759d69c92f`.

```text
VSignal — D149 / A10B2B2A CONTROLLED REAL-DATA PREFLIGHT
Operator Runner + One Live Binance Historical Kline Request

Use Ponytail throughout this task.

This begins A10B2B2 — controlled real dataset materialization.

This task does NOT materialize the full production dataset.

It creates the minimal operator runner required for the accepted
A10B2B1 infrastructure and performs exactly one controlled live Binance
historical-data preflight.

Do NOT run the full 28-series acquisition in D149.
Do NOT run historical replay.
Do NOT calculate performance.
Do NOT touch protected research.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

e89f4703ee4dbeba7878eb7d8162f9759d69c92f

Expected D148 CI:

35738812438

Require ALL:

- working tree clean;
- exact HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = completed / success.

If ANY condition fails:

STOP.

Do not edit.
Do not make provider calls.

============================================================
2. STATUS AT START
============================================================

Require:

A10A = DONE / ACCEPTED

A10B1 = DONE / ACCEPTED

A10B2A = DONE / ACCEPTED

A10B2B1 = DONE / ACCEPTED

A10B2B2 = UNLOCKED / NEXT
NOT STARTED

A10 = ACTIVE / NOT COMPLETE

Protected research remains:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

============================================================
3. SPLIT A10B2B2
============================================================

Record this operational split:

A10B2B2 =
ACTIVE / IMPLEMENTATION

A10B2B2A =
Operator Runner + Live Provider Preflight

A10B2B2B =
Full Production Dataset Materialization
LOCKED pending A10B2B2A external review

D149 is A10B2B2A only.

This split exists so a multi-million-candle download does not begin until
the operator path and the actual local Binance connectivity have both been
reviewed.

============================================================
4. FROZEN DATASET CONTRACT
============================================================

Do NOT change:

historical-dataset-v0.1

Window:

[2022-01-01T00:00:00Z,
 2025-01-01T00:00:00Z)

Symbols:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

Timeframes:

M1
M5
M15
M30
H1
H4
D1

28 canonical series total.

Provider identity:

BINANCE_SPOT_PUBLIC_KLINES

Candle provider / market:

BINANCE
CRYPTO

============================================================
5. ACCEPTED A10B2B1 MUST REMAIN FROZEN
============================================================

Reuse:

acquire_production_dataset(...)
verify_persisted_dataset(...)
iter_persisted_series(...)

Do NOT redesign:

acquisition.py
persistence.py
dataset.py
domain.py
outcomes.py

Expected:

zero runtime diff under:

services/engine/app/historical_evaluation/

unless a genuine correctness blocker is discovered.

If a correctness blocker is discovered:

STOP and report it.

Do NOT silently fix the accepted foundation inside D149.

============================================================
6. EXISTING BINANCE CONFIGURATION
============================================================

Reuse the accepted application configuration:

app.config.settings.binance_base_url

Default remains:

https://api.binance.com

Do NOT add:

- a second hardcoded production Binance URL;
- an API-key requirement;
- Binance account/private endpoints;
- futures endpoints;
- order endpoints;
- WebSocket code.

Historical Spot klines only.

Do NOT read or print `.env`.

Do NOT print environment variables.

============================================================
7. OPERATOR SCRIPT
============================================================

Create one focused operator script:

services/engine/scripts/materialize_a10_historical_dataset.py

Keep it thin.

It may orchestrate accepted production functions but must not reimplement
their semantics.

Required subcommands:

preflight

materialize --root <PATH>

verify --root <PATH>

status --root <PATH>

No additional command unless genuinely necessary.

============================================================
8. `preflight`
============================================================

Purpose:

prove that THIS local environment can access the accepted Binance Spot
historical kline endpoint and that returned historical rows still satisfy
the accepted parser/validator contract.

It is NOT dataset materialization.

Perform exactly ONE live HTTP request.

Use:

symbol = BTCUSDT
timeframe = M1

Use a small historical interval fully inside the frozen production window.

Recommended:

2022-01-01T00:00:00Z
through
2022-01-01T00:05:00Z

The requested range must be far below the 1000-row page limit so
BinanceSpotProvider performs one HTTP page request.

Use:

BinanceSpotProvider(settings.binance_base_url)

Do not use a custom live URL.

============================================================
9. PREFLIGHT VALIDATION
============================================================

For the returned rows:

- require non-empty response;
- require ascending unique open times;
- parse using accepted parse_kline_row;
- validate every parsed Candle with accepted validate_candle;
- require symbol BTCUSDT;
- require timeframe M1;
- require provider BINANCE;
- require market CRYPTO;
- require every candle fully inside the tiny requested window;
- require closed historical candles.

Do not persist these rows into the production A10 dataset directory.

Do not create:

snapshot.json
state.json
candles.ndjson
manifest.json

from the preflight.

Preflight data is disposable connectivity evidence only.

============================================================
10. LIVE PREFLIGHT REQUEST COUNT
============================================================

D149 live provider budget:

Binance historical klines:
EXACTLY ONE live HTTP request.

Alpha Vantage:
0

Gemini:
0

Vercel:
0

Do not perform a second Binance request "for confidence".

If the first request fails:

STOP the live portion.

Do not retry manually outside the accepted provider/acquisition policy.

Do not switch to another Binance hostname.

Do not use a proxy.

Do not use a mirror.

Do not start full materialization.

Report the exact sanitized failure class/status.

============================================================
11. MATERIALIZATION COMMAND
============================================================

The `materialize` command is implemented but MUST NOT be invoked in D149.

Its behavior:

1. validate root safety;
2. instantiate:
   BinanceSpotProvider(settings.binance_base_url)
3. call exactly the accepted:
   acquire_production_dataset(provider, root)
4. after acquisition returns successfully:
   call exactly:
   verify_persisted_dataset(root)
5. print a concise final evidence summary including:
   dataset version
   provider identity
   window
   series count
   total candle count
   dataset hash

Do not calculate:

win rate
Signal Coverage
TP/SL outcomes
performance
accuracy
profitability

Materialization means data acquisition + dataset verification only.

============================================================
12. ROOT SAFETY — LOAD-BEARING
============================================================

The real dataset must NOT live inside the Git repository.

Require an explicit:

--root

There must be NO default data directory.

Resolve the path before use.

Reject a root that is:

- the repository root;
- inside the repository root;
- services/engine;
- anywhere under apps/;
- anywhere under services/;
- anywhere under research/.

Recommended operator location for the later real run:

../VSignal-data/a10/historical-dataset-v0.1

relative to repository root.

On the user's current checkout this should resolve outside the VSignal
repository.

Do NOT create that full dataset directory in D149.

Tests use tmp_path only.

============================================================
13. EXISTING ROOT SAFETY
============================================================

For `materialize`:

If the supplied external root already exists:

- allow an accepted resumable A10 snapshot;
- allow an empty directory;
- reject an unrelated non-empty directory that has no compatible
  snapshot.json.

Do not delete arbitrary existing files.

Do not implement `--force`.

Do not implement destructive reset.

Recovery is through accepted checkpoints only.

============================================================
14. `verify`
============================================================

The `verify --root` command:

- performs root safety validation;
- calls only the accepted:
  verify_persisted_dataset(root)
- prints the verified manifest summary.

It must NOT:

- fetch Binance;
- modify Candle data;
- repair a dataset;
- trust manifest.json by itself.

The accepted two-pass verifier remains authoritative.

============================================================
15. `status`
============================================================

The `status --root` command is OPERATIONAL ONLY.

It may inspect:

snapshot.json
the 28 state.json files
file existence
file sizes

Report per-series:

symbol
timeframe
state:
  NOT_STARTED
  IN_PROGRESS
  COMPLETE

where available also report:

committed_candle_count
committed_byte_offset
next_request_start_ms
last_open_time

Summaries may include:

completed series / 28
in-progress series
not-started series
total committed candle count
total durable bytes

But status MUST clearly label itself:

OPERATIONAL STATUS — NOT DATASET VERIFICATION

It must never infer:

dataset validity
dataset hash
gap correctness
historical performance

Only `verify` can establish dataset evidence.

============================================================
16. NO PROGRESS CALLBACK CHANGE
============================================================

Do NOT change the accepted public:

acquire_production_dataset(...)

signature merely to add progress callbacks.

Do not reopen the accepted A10B2B1 API.

The operator can use the `status` command in another terminal while a
later materialization process runs.

Do not add concurrency for monitoring.

============================================================
17. INTERRUPTION MODEL
============================================================

The later materialization command is expected to be interruptible.

Do not catch:

KeyboardInterrupt

and convert it into success.

A user interruption should exit non-zero / interrupted while leaving the
accepted durable checkpoint intact.

Running the same `materialize --root` command again later must rely on the
accepted A10B2B1 resume behavior.

Do not create a second resume implementation in the script.

============================================================
18. OUTPUT / LOGGING
============================================================

Keep output concise and operational.

Allowed:

command being run
resolved external root
provider host/base URL
start/end state
verified dataset hash after a future successful full verification
errors without secrets

Do not print:

.env contents
API keys
database URLs
cookies
authorization headers
raw HTTP headers

Binance public historical klines require no API key.

============================================================
19. OFFLINE TESTS FOR THE OPERATOR
============================================================

Add focused tests for the operator script.

Tests must make ZERO network calls.

At minimum prove:

1. root inside repository is rejected;

2. explicit external root is accepted;

3. unrelated non-empty root without compatible snapshot is rejected;

4. no destructive --force/reset mode exists;

5. materialize invokes accepted acquisition then accepted verification in
   that order;

6. verify invokes accepted verifier without provider fetch;

7. status does not call verify and clearly labels itself operational only;

8. status correctly distinguishes NOT_STARTED / IN_PROGRESS / COMPLETE;

9. preflight uses settings.binance_base_url rather than a second hardcoded
   production URL;

10. preflight rejects empty response;

11. preflight validates returned Candles;

12. preflight does not create a dataset snapshot/root;

13. materialize interruption does not claim success;

14. CLI requires an explicit command;

15. materialize requires explicit --root.

Use fake provider / monkeypatch / tmp_path.

No live call during pytest.

============================================================
20. TESTS MUST BITE
============================================================

Demonstrate at least these regressions fail:

- remove repository-root safety;
- make status call verify;
- skip preflight Candle validation;
- allow materialize without explicit root.

Restore all deliberate changes before commit.

============================================================
21. LIVE PREFLIGHT EXECUTION
============================================================

Only after:

- offline tests pass;
- lint passes;
- source is clean enough for the controlled request;

run:

preflight

exactly once.

Record:

- timestamp UTC;
- configured Binance base URL;
- requested symbol;
- requested timeframe;
- requested half-open range;
- HTTP request count = 1;
- row count;
- first open time;
- last open time;
- parser result;
- validator result;
- PASS or FAIL.

Do not record all raw rows.

Do not commit fetched rows.

============================================================
22. PREFLIGHT PASS GATE
============================================================

Preflight PASS requires:

- one request only;
- successful Binance response;
- non-empty rows;
- all rows accepted by parser;
- all rows accepted by validate_candle;
- no out-of-window rows used;
- no dataset persistence created.

If any fails:

A10B2B2B remains LOCKED.

Do not run full acquisition.

============================================================
23. NO FULL DATASET IN D149
============================================================

This is absolute.

Do NOT invoke:

materialize --root ...

Do NOT call:

acquire_production_dataset(...)

against the live Binance provider.

The only live call in D149 is the one tiny preflight.

Therefore after D149 it must remain true:

- no real production dataset exists;
- no real production dataset hash exists;
- none of the 28 real production series has been materialized;
- replay has not run;
- no historical metrics exist.

============================================================
24. DOCUMENTATION
============================================================

Create:

docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md

Document:

- A10B2B2A / B2B2B split;
- operator commands;
- external-root rule;
- resumability;
- operational status vs verification distinction;
- live preflight evidence;
- statement that no full production dataset was downloaded in D149.

Create:

reviews/OPTION_A_A10B2B2A_PREFLIGHT_REVIEW_CHECKLIST.md

Leave final external acceptance unchecked.

Create:

prompts/OPTION_A_D149_A10B2B2A_PREFLIGHT_PROMPT.md

Save THIS prompt verbatim.

Update minimally:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md

============================================================
25. STATUS AFTER D149
============================================================

If preflight PASSES:

A10B2B2 =
ACTIVE / IMPLEMENTATION

A10B2B2A =
LIVE PREFLIGHT COMPLETE /
EXTERNAL_REVIEW_PENDING

A10B2B2B =
LOCKED / PENDING A10B2B2A REVIEW

A10 =
ACTIVE / NOT COMPLETE

Do NOT mark A10B2B2A accepted yourself.

If preflight FAILS:

A10B2B2A =
BLOCKED / LIVE PREFLIGHT FAILED

A10B2B2B =
LOCKED

Document the failure without attempting workaround endpoints.

============================================================
26. VALIDATION
============================================================

From services/engine:

ruff check .

run the focused operator tests

pytest -q tests/historical_evaluation

pytest -q tests/test_historical_guard_scope.py

pytest -q

Then:

git diff --check

Prove zero diff against D148 under:

services/engine/app/historical_evaluation/
services/engine/app/market_data/
services/engine/app/trading_modes/
services/engine/app/backtest/
services/engine/tests/backtest/
services/engine/research/
apps/web/

Operator script + its tests are the only intended executable additions.

============================================================
27. COMMIT / PUSH
============================================================

Only if:

- offline validation passes;
- live preflight passes;
- no full dataset was materialized;

commit.

Suggested commit:

feat: add A10 dataset materialization operator preflight

Push to origin/main.

Inspect resulting CI exactly once.

Do not repeatedly poll.

============================================================
28. FINAL REPORT
============================================================

Return:

- starting SHA;
- D148 CI gate;
- D149 SHA;
- Ponytail usage;
- changed files;
- operator commands;
- root safety behavior;
- recommended external data root;
- materialize orchestration path;
- verify trust path;
- status semantics;
- interruption/resume behavior;
- offline tests;
- deliberate bite-test results;
- ruff;
- focused tests;
- full engine result;
- frozen-scope diff proof;
- live Binance request count;
- configured Binance base URL;
- preflight request range;
- returned row count;
- first/last open time;
- parser validation result;
- Candle validation result;
- confirmation no production data files were created by preflight;
- provider calls total;
- confirmation full materialization was NOT run;
- confirmation no production dataset hash exists;
- protected research status;
- A10/A10B2B2 statuses;
- CI after one check.

End exactly:

"A10B2B2A operator runner and controlled live-data preflight are complete
and submitted for external review.
The operator path reuses the accepted A10B2B1 acquisition and two-pass
verification boundaries without changing their contracts.
The live preflight used exactly one Binance Spot historical-klines request
through the accepted configured base URL and did not persist production
dataset files.
No full historical dataset was materialized, no production dataset hash
exists, and no replay or historical performance result was generated.
Protected research remains untouched.
A10B2B1 remains DONE / ACCEPTED.
A10B2B2 is ACTIVE / IMPLEMENTATION.
A10B2B2A is LIVE PREFLIGHT COMPLETE / EXTERNAL_REVIEW_PENDING.
A10B2B2B remains LOCKED and has not started."```
