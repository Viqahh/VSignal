# D151 — A10B2B2B Controlled Full Production Dataset Materialization (verbatim prompts)

## Execution history

The **first** D151 execution halted correctly at the pre-run disk-safety gate:
only 2.74 GiB was available against the accepted 15.00 GiB threshold. Nothing
started — no dataset root was created, no Binance request was made, no file was
changed, and no commit was produced.

The user then freed disk space and re-issued the task as a resume. The **resumed**
execution re-checked the same unchanged 15.00 GiB threshold, observed 15.59 GiB
available, and proceeded to a successful materialization and two matching
verifications. Both prompts are recorded verbatim below, in order.

## 1. Original D151 prompt (halted at the disk gate)

```text
VSignal — D151 / A10B2B2B CONTROLLED FULL PRODUCTION DATASET MATERIALIZATION
Fresh Binance Spot History + Two-Pass Verification Evidence

Use Ponytail throughout.

This is an OPERATIONAL MATERIALIZATION task.

The acquisition, persistence, dataset-core, verifier and operator are
already accepted.

Do NOT redesign them.

This task may perform the real Binance historical-data download.

It does NOT run historical replay.
It does NOT calculate performance.
It does NOT consume protected research.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

ac07f48e6c90d59b6d4341ffe020bd05754a091d

Expected D150 CI:

35747709136

Require ALL:

- working tree clean;
- exact HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = completed / success.

Also require repository status says:

A10B2B1 = DONE / ACCEPTED
A10B2B2A = DONE / ACCEPTED
A10B2B2B = UNLOCKED / NEXT
A10 = ACTIVE / NOT COMPLETE

If ANY condition fails:

STOP.

Do not create the dataset root.
Do not call Binance.

============================================================
2. TASK BOUNDARY
============================================================

D151 owns ONLY:

1. pre-run operational safety checks;
2. full production historical-data materialization;
3. accepted two-pass verification;
4. independent second verification from persisted bytes;
5. evidence recording;
6. documentation/status submission for external review.

D151 does NOT own:

- replay;
- historical decision generation;
- TP/SL outcome evaluation;
- win rate;
- Signal Coverage;
- performance aggregation;
- profitability analysis;
- ML/research;
- forward tracking;
- UI.

============================================================
3. FROZEN PRODUCTION DATASET
============================================================

Materialize exactly:

dataset_version =
historical-dataset-v0.1

provider_identity =
BINANCE_SPOT_PUBLIC_KLINES

window =

[2022-01-01T00:00:00Z,
 2025-01-01T00:00:00Z)

symbols exactly:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

timeframes exactly:

M1
M5
M15
M30
H1
H4
D1

28 canonical series.

Candle identity:

provider = BINANCE
market = CRYPTO

Do NOT change any of these.

============================================================
4. ACCEPTED EXECUTABLE SURFACE IS FROZEN
============================================================

Use exactly the accepted operator:

services/engine/scripts/materialize_a10_historical_dataset.py

Use its accepted commands:

materialize --root
status --root
verify --root

Do NOT modify the operator in D151.

Do NOT modify:

services/engine/app/historical_evaluation/
services/engine/app/market_data/
services/engine/app/trading_modes/
services/engine/app/backtest/
services/engine/tests/
services/engine/research/
apps/web/

If a correctness blocker is discovered:

STOP.

Report the blocker.

Do not quietly patch accepted code while a production materialization is
in progress.

============================================================
5. EXTERNAL DATA ROOT
============================================================

Use exactly this operator-facing root:

../VSignal-data/a10/historical-dataset-v0.1

Resolve it before use.

Require:

- resolved path is outside the VSignal repository;
- it is not a symlink/path that resolves back into the repository;
- if absent, that is valid;
- if empty, that is valid;
- if already an accepted resumable snapshot, that is valid;
- if non-empty and unrelated, STOP.

Do NOT:

- place data in git;
- place data in research/;
- place data under services/;
- place data under apps/;
- copy raw dataset files into the repository.

============================================================
6. PRE-RUN DISK SAFETY
============================================================

Before creating or writing the dataset root:

inspect free space on the filesystem that will contain the external root.

Operational safety threshold for D151:

at least 15 GiB AVAILABLE.

This is an operational safety gate, not part of
historical-dataset-v0.1 identity.

If available space is below 15 GiB:

STOP.

Report:

- available space;
- required safety threshold;
- target filesystem/root.

Do not start a partial download.

Do not automatically delete anything to make room.

============================================================
7. PRE-RUN ROOT STATE
============================================================

Before materialization run:

status --root ../VSignal-data/a10/historical-dataset-v0.1

If root does not exist yet, it is acceptable for status to report all
series NOT_STARTED / missing snapshot.

Record initial state:

completed / 28
in progress
not started
committed candle count
committed bytes

Expected for a brand-new run:

0 / 28 complete

but do not force that expectation if a legitimate previous resumable
snapshot exists.

============================================================
8. ONE PRODUCTION MATERIALIZATION ROOT
============================================================

There must be exactly ONE production root for this D151 lineage.

Never start another root because the first run is slow or interrupted.

If the process later stops:

resume the SAME root.

Do not create:

historical-dataset-v0.1-2
retry/
backup/
new/
fixed/

or parallel copies.

The accepted checkpoints are the recovery mechanism.

============================================================
9. START THE REAL MATERIALIZATION
============================================================

From:

services/engine

run the accepted operator:

./.venv/bin/python \
  scripts/materialize_a10_historical_dataset.py \
  materialize \
  --root ../VSignal-data/a10/historical-dataset-v0.1

On macOS, if `caffeinate` is available, prefer running the SAME command
under foreground caffeinate so idle sleep does not interrupt the operation.

For example:

caffeinate -im ./.venv/bin/python \
  scripts/materialize_a10_historical_dataset.py \
  materialize \
  --root ../VSignal-data/a10/historical-dataset-v0.1

Do NOT use:

nohup
background `&`
screen automation
parallel downloader
async fan-out
multiple materialize processes

Keep one foreground acquisition process.

Do not close the laptop lid during the active run.

============================================================
10. PROVIDER BEHAVIOR
============================================================

The accepted materializer may make as many Binance Spot historical-klines
requests as required by the frozen dataset and resume state.

This is the first task where Binance request count is intentionally large.

Still require:

Alpha Vantage = 0
Gemini = 0
Vercel = 0

Do not use:

- another Binance hostname;
- a mirror;
- futures;
- account/private endpoints;
- an API key;
- WebSocket;
- a second data provider.

============================================================
11. TRANSIENT FAILURE / INTERRUPTION RULE
============================================================

A full three-year run may be interrupted by:

- transient provider failure after bounded retries;
- network loss;
- terminal interruption;
- KeyboardInterrupt;
- machine interruption.

If materialize exits BEFORE successful verification:

DO NOT delete anything.

First run:

status --root <same root>

Record:

- exception/failure class;
- completed series;
- in-progress series;
- committed candles;
- durable bytes.

If the failure is an ordinary transient/network interruption and the
accepted persisted state is readable:

re-run the exact SAME:

materialize --root <same root>

The accepted A10B2B1 checkpoint/resume layer must decide what to reuse.

Do NOT manually edit:

snapshot.json
state.json
candles.ndjson.partial
candles.ndjson
manifest.json

Do NOT truncate/repair files manually.

============================================================
12. RETRYING THE TOP-LEVEL MATERIALIZATION
============================================================

Top-level operator reruns are permitted ONLY to resume the accepted
production root after an interrupted/transient acquisition.

For every invocation record:

attempt number
start UTC
end UTC
exit result
reason for rerun if applicable

Do not repeatedly restart a successful materialization.

Once materialize returns successful verified dataset evidence:

STOP acquisition.

No additional Binance download pass.

============================================================
13. NO PARALLEL STATUS MUTATION
============================================================

`status` is read-only operational evidence.

It may be run between materialization attempts.

If the execution environment safely permits a separate terminal, it may
also be used while materialization is active.

Do not create scripts, callbacks or threads merely to poll status.

Do not modify the accepted acquisition API for progress reporting.

============================================================
14. SUCCESS CONDITION FOR MATERIALIZE
============================================================

The materialize command is successful only when BOTH happen:

A. acquire_production_dataset returns successfully;

AND

B. verify_persisted_dataset returns a genuine accepted
HistoricalDatasetManifest.

Do not treat:

28 COMPLETE checkpoints alone

as sufficient evidence.

Do not treat:

manifest.json alone

as sufficient evidence.

Do not treat:

command exit after acquisition but before verification

as success.

============================================================
15. CAPTURE FIRST VERIFIED MANIFEST EVIDENCE
============================================================

When materialize succeeds, capture from its verified result:

dataset_version

provider_identity

window_start

window_end

series count

total candle count

dataset_hash

This dataset_hash is the FIRST candidate real production hash.

Do not call it accepted yet.

It remains:

REAL DATASET MATERIALIZED /
EXTERNAL_REVIEW_PENDING

until D151 is independently reviewed.

============================================================
16. STATUS AFTER SUCCESS
============================================================

After successful materialize:

run:

./.venv/bin/python \
  scripts/materialize_a10_historical_dataset.py \
  status \
  --root ../VSignal-data/a10/historical-dataset-v0.1

Require operationally:

28 / 28 COMPLETE

0 IN_PROGRESS

0 NOT_STARTED

Record:

total committed candle count
total committed bytes

Also inspect the production root without editing it.

Require:

- exactly the expected canonical series directories;
- each completed series has candles.ndjson;
- no candles.ndjson.partial remains;
- state.json exists for each series;
- snapshot.json exists;
- manifest.json exists.

If unexpected partial files remain:

STOP acceptance submission.

Do not repair manually.

============================================================
17. INDEPENDENT SECOND VERIFICATION
============================================================

After materialize has already succeeded:

run a second, provider-free:

./.venv/bin/python \
  scripts/materialize_a10_historical_dataset.py \
  verify \
  --root ../VSignal-data/a10/historical-dataset-v0.1

This MUST make:

Binance = 0 additional requests.

Require the second verification to produce:

the exact same:

dataset_version
provider_identity
window
series count
total candle count
dataset_hash

as the verification performed by `materialize`.

If the second hash differs:

STOP.

Do not rerun acquisition.

Do not edit the dataset.

Treat as a correctness blocker requiring external investigation.

============================================================
18. DATASET HASH CLAIM
============================================================

Only after:

materialize verification PASS

AND

independent second verify PASS

AND

both hashes are identical

may D151 document:

REAL PRODUCTION DATASET HASH =
<actual SHA-256>

Still do NOT call it accepted performance evidence.

It proves dataset identity under the accepted dataset protocol only.

============================================================
19. MANIFEST SIDECAR
============================================================

Inspect:

manifest.json

only as audit metadata.

Do NOT deserialize it into trusted evidence yourself.

The second `verify` is the authority.

Confirm the sidecar's recorded hash agrees with the freshly verified
manifest.

Do not modify the sidecar.

============================================================
20. GAP EVIDENCE
============================================================

Record the verified dataset's gap/segment metadata at summary level.

At minimum record:

per series:
- candle count;
- first open;
- last open;
- gap count;
- contiguous segment count.

Do NOT dump millions of candles into documentation.

Do NOT interpret gaps as trading performance.

Do NOT fill or repair gaps.

If the verifier accepts them, they are dataset evidence under the frozen
protocol.

============================================================
21. FILESYSTEM EVIDENCE
============================================================

Record:

- resolved external root in a privacy-safe form;
- total dataset bytes on disk;
- final free disk space;
- number of final candles.ndjson files;
- number of leftover *.partial files.

Do not commit:

raw candles
absolute home-directory username
filesystem secrets

In documentation use:

../VSignal-data/a10/historical-dataset-v0.1

rather than a user-identifying absolute path.

============================================================
22. REPOSITORY MUST REMAIN CLEAN OF DATA
============================================================

After materialization and verification:

prove no dataset artifacts exist anywhere inside the Git repository.

Search for unexpected:

snapshot.json
candles.ndjson
candles.ndjson.partial
A10 production manifest copies

Do not confuse unrelated historical/test fixture filenames with real
production data; inspect before claiming.

Run:

git status --short

Raw external dataset files must not appear.

============================================================
23. NO EXECUTABLE CHANGE
============================================================

D151 should require ZERO source/test change.

Before documentation edits prove no diff from D150 under:

services/engine/app
services/engine/scripts
services/engine/tests
services/engine/research
apps/web

If any executable diff exists:

STOP.

Do not mix code changes with production evidence.

============================================================
24. PROTECTED RESEARCH
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN

Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED

2026 EXTERNAL HOLDOUT = UNTOUCHED

Do not read any protected dataset/result.

Fresh Binance Spot public history only.

============================================================
25. ABSOLUTELY NO REPLAY
============================================================

D151 ends after dataset materialization + verification.

Do NOT create or run:

HistoricalDecisionSnapshot replay
Stage A
Stage B
Stage C outcomes
risk-v0.3 replay
TP-vs-SL evaluation
aggregation
win rates
Signal Coverage
performance report

Those belong to later A10 slices.

============================================================
26. EVIDENCE DOCUMENTATION
============================================================

Update:

docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md

Add a D151 production materialization evidence section containing:

- D151 start gate;
- target external root;
- pre-run disk space;
- start UTC;
- all materialize invocation attempts;
- any interruption/resume events;
- finish UTC;
- final status summary;
- verified dataset version;
- provider;
- window;
- 28-series confirmation;
- total candle count;
- production dataset hash;
- second-verification matching hash;
- dataset bytes;
- final free space;
- zero partial files;
- provider boundaries;
- protected-research boundaries;
- explicit no-replay statement.

Include a compact per-series verification table:

symbol
timeframe
candle_count
first_open
last_open
gap_count
segment_count

Do NOT include raw candle rows.

============================================================
27. REVIEW CHECKLIST
============================================================

Create:

reviews/OPTION_A_A10B2B2B_MATERIALIZATION_REVIEW_CHECKLIST.md

Author-completed items may include:

- D150 gate;
- disk gate;
- accepted external root;
- production acquisition completed;
- resume history if any;
- 28/28 operational COMPLETE;
- first verification PASS;
- second verification PASS;
- identical hash;
- no partial files;
- no dataset inside repo;
- protected research untouched;
- no replay/performance.

Leave independent external-review items UNCHECKED.

Do NOT self-accept A10B2B2B.

============================================================
28. PROMPT RECORD
============================================================

Create:

prompts/OPTION_A_D151_A10B2B2B_FULL_MATERIALIZATION_PROMPT.md

Save THIS prompt verbatim.

============================================================
29. STATUS SURFACES
============================================================

Update minimally:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md

Only AFTER successful materialization + both verification runs.

Status after successful D151:

A10B2B1 =
DONE / ACCEPTED

A10B2B2A =
DONE / ACCEPTED

A10B2B2B =
REAL DATASET MATERIALIZED /
EXTERNAL_REVIEW_PENDING

A10B2B2 =
ACTIVE / IMPLEMENTATION

A10 =
ACTIVE / NOT COMPLETE

Do NOT mark A10B2B2B DONE / ACCEPTED.

============================================================
30. IF MATERIALIZATION CANNOT COMPLETE
============================================================

If the run cannot be completed during D151 because of an operational
failure:

Do NOT fabricate success documentation.

Preserve the external root/checkpoint.

Document only:

A10B2B2B =
MATERIALIZATION INCOMPLETE /
RESUMABLE

plus:

- last status;
- failure;
- completed series;
- in-progress series;
- committed count/bytes.

Do NOT commit a fake production hash.

Do NOT unlock replay.

============================================================
31. DOCUMENTATION COMMIT ONLY
============================================================

After successful verified materialization, the Git commit itself should
contain only:

docs
reviews
prompt/status files

No dataset files.
No runtime change.
No tests change.

Suggested commit:

docs: record A10 production dataset materialization

============================================================
32. VALIDATION BEFORE COMMIT
============================================================

Run:

git diff --check
git status --short
git diff --name-only

Prove executable/test diff from D150 is empty under:

services/engine/app
services/engine/scripts
services/engine/tests
services/engine/research
apps/web

Do not rerun the entire engine test suite merely because data was
downloaded; D150 accepted runtime is unchanged.

The materialization verification itself is the new evidence.

============================================================
33. PUSH / CI
============================================================

Push the documentation/evidence commit to origin/main.

Inspect CI exactly once.

Do not repeatedly poll.

CI is not the dataset verifier; it only confirms the unchanged repository
still passes.

============================================================
34. FINAL REPORT
============================================================

Return:

- starting SHA;
- D150 CI gate;
- D151 evidence SHA;
- Ponytail usage;
- executable diff proof;
- external dataset root;
- initial free disk space;
- materialization start/end UTC;
- number of top-level materialize attempts;
- interruption/resume events, if any;
- Binance request boundary;
- final status completed/in-progress/not-started;
- total committed candle count;
- dataset bytes;
- final free disk space;
- final file count;
- leftover partial count;
- production dataset version;
- provider identity;
- verified window;
- verified series count;
- verified total candle count;
- first dataset hash;
- second independent verification hash;
- proof hashes match;
- per-series summary;
- sidecar agreement;
- confirmation no dataset files are inside Git;
- confirmation no raw data was committed;
- protected research state;
- confirmation replay/performance not run;
- A10B2B2B status;
- CI after one check.

End exactly:

"A10B2B2B full production historical dataset materialization is complete
and submitted for external review.
The accepted operator acquired the frozen historical-dataset-v0.1
universe from fresh Binance Spot public history into one explicit external
dataset root and completed the accepted two-pass verification.
All 28 canonical series are operationally COMPLETE with no leftover
partial files.
A second provider-free verification re-read the persisted dataset and
reproduced the exact same production dataset hash.
The production hash is dataset-identity evidence only; no replay,
TP-vs-SL outcome evaluation, win rate, Signal Coverage, profitability or
historical performance result was generated.
No production dataset file or raw candle data was committed to Git.
Protected research remains untouched.
A10B2B1 remains DONE / ACCEPTED.
A10B2B2A remains DONE / ACCEPTED.
A10B2B2B is REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING.
A10 remains ACTIVE / NOT COMPLETE."</command-args>```

## 2. D151 RESUME prompt (executed against HEAD `ac07f48e6c90d59b6d4341ffe020bd05754a091d`)

```text
VSignal — D151 RESUME / A10B2B2B
CONTROLLED FULL PRODUCTION DATASET MATERIALIZATION

Continue the previously halted D151.

The previous D151 attempt STOPPED correctly at the pre-run disk-space
gate.

Nothing started in that attempt:

- no dataset root was created;
- no Binance request was made;
- no source/doc/test change was made;
- no commit was created;
- no production checkpoint exists;
- A10B2B2B remains UNLOCKED / NEXT.

The user has now freed disk space.

Current observed free space from:

df -h /

is approximately:

16 GiB available.

The accepted D151 safety threshold remains:

15 GiB minimum available.

Do NOT invent a higher threshold.

Re-check it yourself before proceeding.

Use Ponytail throughout.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

ac07f48e6c90d59b6d4341ffe020bd05754a091d

Expected D150 CI:

35747709136

Require:

- clean working tree;
- exact HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

Require current repository status:

A10B2B1 = DONE / ACCEPTED
A10B2B2A = DONE / ACCEPTED
A10B2B2B = UNLOCKED / NEXT
A10 = ACTIVE / NOT COMPLETE

If any fails:

STOP.

Do not create the dataset root.
Do not call Binance.

============================================================
2. IMPORTANT WORKING-DIRECTORY / PATH CORRECTION
============================================================

The intended production dataset root is:

../VSignal-data/a10/historical-dataset-v0.1

RELATIVE TO THE VSignal REPOSITORY ROOT.

The previous halted attempt correctly discovered that interpreting this
relative to:

services/engine/

would resolve inside the Git repository.

Do NOT repeat that mistake.

Run operator commands from the repository root.

First confirm:

pwd

must be the VSignal repository root.

Then resolve:

../VSignal-data/a10/historical-dataset-v0.1

It must resolve OUTSIDE the repository.

Do not create the root until all pre-run gates pass.

============================================================
3. DISK SAFETY RE-CHECK
============================================================

Before creating or writing anything:

check free disk space on the filesystem that will contain the external
dataset root.

Minimum gate:

15 GiB AVAILABLE.

The user most recently observed approximately:

16 GiB available.

But verify the current value yourself.

If available >= 15 GiB:

PASS and continue.

If available < 15 GiB:

STOP.

Do not download anything.

Record the available space and failure.

============================================================
4. ROOT SAFETY
============================================================

Production root:

../VSignal-data/a10/historical-dataset-v0.1

Require:

- resolved path outside VSignal repo;
- not a symlink resolving back into repo;
- absent is valid;
- empty is valid;
- accepted resumable A10 snapshot is valid;
- unrelated non-empty directory is invalid.

There should currently be no production root because the previous attempt
stopped before creation.

Do not create alternate roots.

One production root only.

============================================================
5. FROZEN DATASET CONTRACT
============================================================

Materialize exactly:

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

28 canonical series.

Provider identity:

BINANCE_SPOT_PUBLIC_KLINES

Candle identity:

BINANCE / CRYPTO

Do not change any accepted protocol.

============================================================
6. ACCEPTED CODE IS FROZEN
============================================================

Use the accepted operator unchanged:

services/engine/scripts/materialize_a10_historical_dataset.py

Do NOT modify:

services/engine/app/
services/engine/scripts/
services/engine/tests/
services/engine/research/
apps/web/

If a genuine correctness blocker appears:

STOP and report it.

Do not patch accepted runtime during production acquisition.

============================================================
7. INITIAL STATUS
============================================================

From the repository root run:

services/engine/.venv/bin/python \
  services/engine/scripts/materialize_a10_historical_dataset.py \
  status \
  --root ../VSignal-data/a10/historical-dataset-v0.1

Record:

- completed / 28;
- in progress;
- not started;
- committed candle count;
- committed bytes.

For a fresh root, 0/28 is expected.

Do not fabricate that if actual state differs.

============================================================
8. START FULL MATERIALIZATION
============================================================

From the REPOSITORY ROOT, run the accepted operator.

Prefer foreground caffeinate on macOS if available:

caffeinate -im \
  services/engine/.venv/bin/python \
  services/engine/scripts/materialize_a10_historical_dataset.py \
  materialize \
  --root ../VSignal-data/a10/historical-dataset-v0.1

If caffeinate is unavailable, run the same Python command without it.

Do NOT:

- run multiple materializers;
- parallelize symbols;
- use a second root;
- use another provider;
- use another Binance hostname;
- use futures;
- use API keys;
- background the process merely to avoid waiting.

This operation may take a long time.

That is expected.

============================================================
9. INTERRUPTION / RESUME
============================================================

If materialization is interrupted by:

- network failure;
- provider transient failure;
- terminal interruption;
- KeyboardInterrupt;
- machine interruption;

DO NOT delete the root.

Run:

status --root <same root>

Record the operational state.

If persisted state is readable and this is an ordinary interruption,
resume by running the exact same:

materialize --root <same root>

The accepted A10B2B1 checkpoint mechanism owns resume.

Never manually edit:

snapshot.json
state.json
candles.ndjson
candles.ndjson.partial
manifest.json

Do not create retry/backup/fixed roots.

============================================================
10. MATERIALIZATION SUCCESS CONDITION
============================================================

Success requires BOTH:

1. acquire_production_dataset completes;

AND

2. verify_persisted_dataset completes successfully and returns the accepted
HistoricalDatasetManifest.

28 COMPLETE checkpoints alone are NOT sufficient.

manifest.json alone is NOT sufficient.

============================================================
11. CAPTURE FIRST VERIFIED EVIDENCE
============================================================

When materialize completes successfully, record:

- dataset_version;
- provider_identity;
- window_start;
- window_end;
- series count;
- total candle count;
- dataset_hash.

This is the first REAL production dataset hash candidate.

Do not call the dataset accepted yet.

Status remains:

REAL DATASET MATERIALIZED /
EXTERNAL_REVIEW_PENDING

============================================================
12. FINAL OPERATIONAL STATUS
============================================================

After successful materialization run:

services/engine/.venv/bin/python \
  services/engine/scripts/materialize_a10_historical_dataset.py \
  status \
  --root ../VSignal-data/a10/historical-dataset-v0.1

Require:

28 / 28 COMPLETE
0 IN_PROGRESS
0 NOT_STARTED

Record:

- total committed candle count;
- committed bytes.

Inspect the external root without modifying it.

Require:

- 28 canonical series directories;
- candles.ndjson for each completed series;
- state.json for each;
- snapshot.json;
- manifest.json;
- zero candles.ndjson.partial files.

If partial files remain:

STOP submission.

Do not repair manually.

============================================================
13. SECOND PROVIDER-FREE VERIFICATION
============================================================

Run:

services/engine/.venv/bin/python \
  services/engine/scripts/materialize_a10_historical_dataset.py \
  verify \
  --root ../VSignal-data/a10/historical-dataset-v0.1

This second verification must make:

Binance = 0 new requests.

Require exact match with the verification performed by materialize:

- dataset_version;
- provider_identity;
- window;
- series count;
- total candle count;
- dataset_hash.

If the hashes differ:

STOP.

Do not rerun acquisition.
Do not edit the dataset.

============================================================
14. PRODUCTION HASH RULE
============================================================

Only if:

materialize verification = PASS

AND

second verification = PASS

AND

hashes are identical

may documentation state:

REAL PRODUCTION DATASET HASH =
<actual SHA-256>

This is DATASET IDENTITY evidence only.

It is NOT:

accuracy
win rate
profitability
Signal Coverage
historical performance

============================================================
15. GAP / SERIES SUMMARY
============================================================

Record compact verified per-series evidence:

symbol
timeframe
candle_count
first_open
last_open
gap_count
segment_count

Do not dump raw candles.

Do not repair accepted gaps.

============================================================
16. FILESYSTEM EVIDENCE
============================================================

Record:

- privacy-safe root:
  ../VSignal-data/a10/historical-dataset-v0.1
- initial free space;
- final dataset bytes;
- final free disk space;
- final candles.ndjson count;
- leftover partial count.

Do not record the user's absolute home path in repo documentation.

============================================================
17. REPOSITORY CLEANLINESS
============================================================

After materialization:

prove no production dataset artifacts exist inside the Git repository.

Check for unexpected:

snapshot.json
candles.ndjson
candles.ndjson.partial
production manifest copies

Then:

git status --short

Raw dataset files must remain external and untracked.

============================================================
18. PROVIDER BOUNDARIES
============================================================

D151 may make the Binance Spot public historical requests required for
materialization.

Require:

Alpha Vantage = 0
Gemini = 0
Vercel = 0

Do not use protected research as a source.

============================================================
19. PROTECTED RESEARCH
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN

Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED

2026 EXTERNAL HOLDOUT = UNTOUCHED

Fresh Binance Spot public history only.

============================================================
20. ABSOLUTELY NO REPLAY
============================================================

D151 stops after dataset materialization + verification.

Do NOT run or create:

HistoricalDecisionSnapshot replay
Stage A decisions
Stage B risk evaluation
Stage C outcomes
TP-vs-SL evaluation
win rate
Signal Coverage
aggregation
profitability
performance report

Those are later A10 slices.

============================================================
21. DOCUMENTATION AFTER SUCCESS ONLY
============================================================

Only after BOTH verification runs pass:

update:

docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md

Create:

reviews/OPTION_A_A10B2B2B_MATERIALIZATION_REVIEW_CHECKLIST.md

Create:

prompts/OPTION_A_D151_A10B2B2B_FULL_MATERIALIZATION_PROMPT.md

For the prompt record, save the original D151 full-materialization prompt
plus a note that the first execution halted at disk safety and this resumed
execution proceeded after the disk gate passed.

Preserve that history accurately.

============================================================
22. STATUS AFTER SUCCESS
============================================================

Set:

A10B2B1 =
DONE / ACCEPTED

A10B2B2A =
DONE / ACCEPTED

A10B2B2B =
REAL DATASET MATERIALIZED /
EXTERNAL_REVIEW_PENDING

A10B2B2 =
ACTIVE / IMPLEMENTATION

A10 =
ACTIVE / NOT COMPLETE

Do NOT mark A10B2B2B DONE / ACCEPTED.

============================================================
23. IF IT CANNOT COMPLETE
============================================================

If materialization actually starts but cannot finish:

preserve the external root.

Record:

A10B2B2B =
MATERIALIZATION INCOMPLETE /
RESUMABLE

plus:

- last operational status;
- failure class;
- completed series;
- in-progress series;
- committed candles;
- committed bytes.

Do not fabricate a production hash.

This differs from the previous halted attempt, where materialization never
started.

============================================================
24. ZERO EXECUTABLE DIFF
============================================================

Before documentation commit prove:

git diff ac07f48e6c90d59b6d4341ffe020bd05754a091d -- \
  services/engine/app \
  services/engine/scripts \
  services/engine/tests \
  services/engine/research \
  apps/web

must be empty.

D151 Git changes must be evidence/docs/review/prompt/status only.

============================================================
25. COMMIT / PUSH
============================================================

After successful materialization + second verification:

git diff --check
git status --short
git diff --name-only

Suggested commit:

docs: record A10 production dataset materialization

Push to origin/main.

Inspect CI exactly once.

Do not repeatedly poll.

============================================================
26. FINAL REPORT
============================================================

Return:

- starting SHA;
- D150 CI gate;
- disk re-check result;
- resolved external root safety result;
- D151 evidence SHA;
- Ponytail usage;
- executable diff proof;
- initial free disk space;
- materialization start/end UTC;
- number of materialize attempts;
- any interruption/resume event;
- final 28-series status;
- total committed candle count;
- dataset bytes;
- final free disk space;
- final file count;
- leftover partial count;
- dataset version;
- provider identity;
- verified window;
- verified series count;
- verified total candle count;
- first production dataset hash;
- second verification hash;
- explicit proof the hashes match;
- compact per-series table;
- sidecar agreement;
- confirmation no production data entered Git;
- provider boundaries;
- protected research state;
- confirmation no replay/performance ran;
- A10B2B2B status;
- CI after one check.

End exactly:

"A10B2B2B full production historical dataset materialization is complete
and submitted for external review.
The accepted operator acquired the frozen historical-dataset-v0.1
universe from fresh Binance Spot public history into one explicit external
dataset root and completed the accepted two-pass verification.
All 28 canonical series are operationally COMPLETE with no leftover
partial files.
A second provider-free verification re-read the persisted dataset and
reproduced the exact same production dataset hash.
The production hash is dataset-identity evidence only; no replay,
TP-vs-SL outcome evaluation, win rate, Signal Coverage, profitability or
historical performance result was generated.
No production dataset file or raw candle data was committed to Git.
Protected research remains untouched.
A10B2B1 remains DONE / ACCEPTED.
A10B2B2A remains DONE / ACCEPTED.
A10B2B2B is REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING.
A10 remains ACTIVE / NOT COMPLETE."</command-args>```
