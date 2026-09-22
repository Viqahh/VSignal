# A10B2B2B — Production Dataset Materialization Review Checklist (D151)

**D151 is an evidence submission, NOT acceptance.** A10B2B2B is
`REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`. The independent
external-review items are deliberately left unchecked.

Reference: `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md` §8.

**Production dataset hash:**
`ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`

This is **dataset-identity evidence under the accepted protocol only**. It
is not accuracy, win rate, Signal Coverage, profitability or historical
performance, and no replay was run.

## D151 submission — author-completed

- [x] D150 gate verified: clean tree, HEAD exactly
      `ac07f48e6c90d59b6d4341ffe020bd05754a091d`, CI run `35747709136`
      `completed`/`success` on both `engine` and `web`; repository status
      confirmed A10B2B1/A10B2B2A accepted and A10B2B2B unlocked.
- [x] **Disk gate re-checked before writing anything: 15.59 GiB available
      against the accepted 15.00 GiB threshold — PASS.** An earlier D151
      execution halted at this same gate with 2.74 GiB and started
      nothing; the threshold was not raised or lowered.
- [x] One production root, supplied explicitly:
      `../VSignal-data/a10/historical-dataset-v0.1`, resolved outside the
      repository, not a symlink back into it, absent beforehand. No
      alternate, retry, backup or parallel root was created.
- [x] Pre-run status recorded: 0/28 complete, 28 not started, 0 candles,
      0 bytes.
- [x] Acquisition completed in **one** `materialize` invocation under
      foreground `caffeinate`, single process, no parallelism —
      `2026-09-22T16:04:50Z` → `17:00:49Z`, exit 0.
- [x] **No interruption and no resume occurred**, so no resume history is
      claimed.
- [x] Success came from **both** accepted steps inside that invocation:
      `acquire_production_dataset` returned, then
      `verify_persisted_dataset` returned an accepted
      `HistoricalDatasetManifest`. Neither 28 COMPLETE checkpoints nor
      `manifest.json` was treated as sufficient on its own.
- [x] Final operational status: **28/28 COMPLETE, 0 in progress, 0 not
      started**; 8,342,336 candles; 3,235,539,223 committed bytes.
- [x] Root inspected read-only: 28 series directories, 28
      `candles.ndjson`, 28 `state.json`, `snapshot.json`,
      `manifest.json`, and **0 `*.partial` files**. Nothing was repaired
      or hand-edited.
- [x] **Second, provider-free `verify` re-read the persisted dataset and
      reproduced the identical hash** — zero additional Binance requests,
      identical dataset version, provider, window, series count and
      candle count.
- [x] `manifest.json` was read as audit metadata only; it carries no
      pass-two seal and agrees with the freshly verified manifest.
- [x] No dataset file or raw candle entered Git; the repository was
      searched for `candles.ndjson`, `candles.ndjson.partial`,
      `snapshot.json` and manifest copies and is clean.
- [x] **Zero executable/test diff** against D150 over
      `services/engine/app`, `services/engine/scripts`,
      `services/engine/tests`, `services/engine/research`, `apps/web`.
- [x] Provider boundaries: Binance Spot public historical klines only, no
      API key, no mirror, no alternate hostname, no futures, no private
      endpoint, no WebSocket. Alpha Vantage 0, Gemini 0, Vercel 0.
- [x] Protected research untouched and unused as a source.
- [x] **No replay, Stage A/B/C evaluation, TP-vs-SL outcome, aggregation,
      win rate, Signal Coverage, profitability or performance report was
      created or run.**

## Required external review

### Materialization integrity
- [ ] The dataset was acquired by the accepted operator and accepted
      A10B2B1 layer, with no executable change smuggled in alongside the
      production evidence.
- [ ] Both verification runs genuinely re-read the persisted candles
      rather than trusting checkpoints or the sidecar.
- [ ] The two hashes are identical and the sidecar agrees with them.
- [ ] 28/28 COMPLETE with zero partial files, and every series carries
      the expected files.
- [ ] Candle counts are consistent with the frozen window and each
      timeframe's interval.

### Gap evidence
- [ ] The 20 recorded gaps are one genuine exchange-wide outage
      (2023-03-24, ~12:40–14:00 UTC) rather than an acquisition defect —
      confirm the interval-scaled magnitudes (80 `M1`, 16 `M5`, 5 `M15`,
      2 `M30`, 1 `H1`, none on `H4`/`D1`) and their consistency across
      all four symbols.
- [ ] Nothing was filled, interpolated, forward-filled or repaired.
- [ ] Gaps are not presented as a trading-performance signal.

### Boundaries and claims
- [ ] The production hash is presented as dataset identity only, never as
      accuracy, win rate, profitability or performance.
- [ ] The dataset lives outside the repository and nothing raw was
      committed.
- [ ] Protected research remains untouched and was not a source.
- [ ] No replay or performance work was performed or unlocked.

## Final acceptance gate — do NOT check until a genuine external review
## of this evidence has been performed

- [ ] *(external review)* Independent confirmation of the materialization
      and both verification results.
- [ ] *(external review)* Independent confirmation that the recorded gaps
      are legitimate market evidence.
- [ ] *(external review)* Independent confirmation that no executable
      change and no dataset data entered the repository.
- [ ] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [ ] *(external review)* A10B2B2B may then be marked `DONE / ACCEPTED`,
      and only then may the next A10 slice (historical replay) be
      considered.
