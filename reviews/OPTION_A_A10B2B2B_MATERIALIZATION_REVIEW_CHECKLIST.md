# A10B2B2B — Production Dataset Materialization Review Checklist (D151 → D152 → D153 → D154 → D155)

**Status: `DONE / ACCEPTED` (D155).**

**Final external review: PASS · P0 = 0 · P1 = 0 · P2 = 0.**

D151 materialized and twice-verified the production dataset; D152, D153
and D154 were documentation-consistency passes, none of which was
acceptance. **D155 is the acceptance**, on an independent final review of
the D151 evidence and the corrected documentation. Accepted head
`c01e3c9f3e895519e3bf4d29df656f93c4948107` (D154), with CI run
`35812884723` `completed`/`success` on both `engine` and `web` for exactly
that SHA as the acceptance gate.

**A10B2B1 = `DONE / ACCEPTED` (D147)** · **A10B2B2A = `DONE / ACCEPTED`
(D150)** · **A10B2B2B = `DONE / ACCEPTED` (D155)**, which completes
A10B2B2, A10B2B and **A10B2**. **A10 remains `ACTIVE / NOT COMPLETE`.**

Acceptance covers **the production dataset's materialization and identity
only**. It is not acceptance of any historical result: **no replay has
run, and no historical performance result, TP-vs-SL outcome, win rate,
Signal Coverage, profitability or global "VSignal accuracy" number
exists.**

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

## External review of D151 — verdict

**P0 = 0 · P1 = 1 · P2 = 0**

- [x] **P1-1 CLOSED** *(author side D152 → D153 → D154; independently confirmed D155)* — documentation carried stale,
      internally contradictory pre-D151 current-state claims.
      `CURRENT_PHASE.md` still summarised `A10B2 = UNLOCKED / NEXT and
      not started` and, right after correctly describing the D151
      materialization, asserted "No real historical dataset has been
      downloaded"; `README.md` carried a stale
      `A10B2B2 = UNLOCKED / NEXT, NOT STARTED` line plus the same
      contradicting tail; and
      `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md` §1 still said
      A10B2B2B "is now `UNLOCKED / NEXT` and has not started". D152
      corrected each to the authoritative post-D151 state, added time
      qualifiers to three sibling records that asserted the superseded
      state in the present tense, and tightened the gap wording. Archived
      prompts, historical decision entries and explicitly time-qualified
      earlier-state evidence were deliberately left intact.

**D152 did not close P1-1.** Independent review of the actual D152
repository returned **P0 = 0 · P1 = 1 · P2 = 0**: residual current-state
contradictions survived D152's edits. Specifically, the `README.md` A10
summary still ended the D151 sentence with "no historical dataset has been
downloaded"; a deeper current A10 block in `CURRENT_PHASE.md` still called
A10B2B1 `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`, not accepted, despite
its D147 acceptance; and a later `CURRENT_PHASE.md` current-state
paragraph still asserted "No historical dataset was downloaded" directly
after the paragraph recording the 8,342,336-candle materialization.

**D153 — residual hardening response (author side).**

- [x] `README.md` A10 summary: the contradicting tail replaced with the
      production dataset's existence, identity and hash, plus the
      still-true limit that no replay or historical performance result
      exists.
- [x] `CURRENT_PHASE.md` A10B2B1: current state now reads
      `DONE / ACCEPTED` (D147), with the `EXTERNAL_REVIEW_HARDENED /
      REVIEW_PENDING` state kept as explicit D145 history.
- [x] `CURRENT_PHASE.md` dataset-existence paragraph: replaced with the
      correct distinction — the dataset exists; replay output, Stage
      A/B/C evaluation, TP-vs-SL results, win rate, Signal Coverage,
      profitability, historical performance and global accuracy do not.
- [x] Sibling surfaces carrying the same present-tense superseded claim
      (`docs/A10B2A_HISTORICAL_DATASET_CORE.md`,
      `docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md`,
      `reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md`,
      `reviews/OPTION_A_A10B2B2A_PREFLIGHT_REVIEW_CHECKLIST.md`)
      time-qualified rather than rewritten.
- [x] Archived prompts, `docs/DECISIONS.md` history and explicitly
      time-qualified earlier-state evidence left intact; no status
      upgraded.

**D153 did not fully close P1-1 either.** Independent review of the D153
repository returned **P0 = 0 · P1 = 1 · P2 = 0**: `README.md` carries two
A10 current-state surfaces, and while the opening Source-of-Truth summary
was corrected, the later duplicated "Current phase" A10 paragraph still
described **A10B2B1 (D145)** as `EXTERNAL_REVIEW_HARDENED /
REVIEW_PENDING` — stale, because D147 accepted it.

**D154 — single-residual correction (author side).**

- [x] The duplicated `README.md` "Current phase" A10 paragraph now reads
      D145 built → D146 hardened → **D147 accepted**, stating
      **A10B2B1 = `DONE / ACCEPTED` (D147)** and keeping the earlier
      review-pending state only as an explicit
      "At D145, before D147 acceptance, …" qualifier.
- [x] The same paragraph's A10 header now reads
      `ACTIVE / NOT COMPLETE`, and the opening summary now names
      **A10B2B2A = `DONE / ACCEPTED` (D150)** explicitly, so both README
      current-state surfaces assert the identical seven facts.
- [x] Scope held to `README.md` plus this checklist and the decision log;
      no broad repository rewrite, no prompt or decision-log history
      rewritten.

*Author-side closure evidence, independently confirmed in the D155 final
review below.*

### External review of the D152 + D153 + D154 documentation fixes

- [x] The post-D151 state is stated consistently across
      `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md` and
      `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md`, with no surviving
      current-state claim that the dataset does not exist.
- [x] Historical truth is preserved: D149/D150 had no production dataset,
      D150 unlocked A10B2B2B, D151 materialized it — and archived prompts
      and historical decision entries were not rewritten.
- [x] No status was upgraded by D152, D153 or D154: A10B2B2B was still
      only submitted for acceptance across all three, and replay stayed
      locked until this acceptance.

## Required external review

### Materialization integrity
- [x] The dataset was acquired by the accepted operator and accepted
      A10B2B1 layer, with no executable change smuggled in alongside the
      production evidence.
- [x] Both verification runs genuinely re-read the persisted candles
      rather than trusting checkpoints or the sidecar.
- [x] The two hashes are identical and the sidecar agrees with them.
- [x] 28/28 COMPLETE with zero partial files, and every series carries
      the expected files.
- [x] Candle counts are consistent with the frozen window and each
      timeframe's interval.

### Gap evidence
- [x] The observed persisted-data gap (~12:40–14:00 UTC on 2023-03-24) is
      market evidence rather than an acquisition defect — confirm the
      interval-scaled missing-bar counts per symbol (`M1` 80, `M5` 16,
      `M15` 5, `M30` 2, `H1` 1, `H4` 0, `D1` 0) and their consistency
      across all four symbols.
- [x] The documentation says the observed gap is **consistent with** the
      Binance Spot interruption publicly documented that day (beginning
      11:27 UTC, normal spot trading resuming 14:00 UTC), and does **not**
      claim the missing-candle interval proves the exact full maintenance
      duration.
- [x] Nothing was filled, interpolated, forward-filled or repaired.
- [x] Gaps are not presented as a trading-performance signal.

### Boundaries and claims
- [x] The production hash is presented as dataset identity only, never as
      accuracy, win rate, profitability or performance.
- [x] The dataset lives outside the repository and nothing raw was
      committed.
- [x] Protected research remains untouched and was not a source.
- [x] No replay or performance work was performed in D151, D152, D153 or
      D154, and none was unlocked before this acceptance.

## Final acceptance gate — COMPLETE (D155)

Independent external review of the D151 evidence and the D152/D153/D154
documentation corrections returned **PASS**, **P0 = 0 · P1 = 0 · P2 = 0**.
No further hardening is required.

- [x] *(external review)* Independent confirmation of the materialization
      and both verification results.
- [x] *(external review)* Independent confirmation that the recorded gaps
      are legitimate market evidence.
- [x] *(external review)* Independent confirmation that no executable
      change and no dataset data entered the repository.
- [x] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [x] *(external review)* **Final result: PASS — P0 = 0, P1 = 0, P2 = 0.**
- [x] *(product owner)* **A10B2B2B = `DONE / ACCEPTED`**, completing
      A10B2B2, A10B2B and **A10B2**. The production dataset
      `historical-dataset-v0.1` — 28/28 canonical series, **8,342,336
      candles**, hash
      `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` —
      is accepted as **dataset identity only, never performance**.
- [x] *(product owner)* **The next A10B implementation slice — historical
      replay over the accepted dataset, including the replay timeline and
      the opportunity population/identity — is now `UNLOCKED / NEXT` and
      has not started.** No slice number beyond A10B2 is defined in this
      repository, so none is asserted here. **D155 implemented and ran
      nothing**: no replay, no Stage A/B/C evaluation, no TP-vs-SL
      outcome, no Signal Coverage, no win rate, no profitability and no
      performance aggregation. `R2C` and `Phase 12B` remain
      `LOCKED / DO NOT RUN`, 2025 model performance remains `UNCONSUMED`
      and the 2026 external holdout remains `UNTOUCHED`.
