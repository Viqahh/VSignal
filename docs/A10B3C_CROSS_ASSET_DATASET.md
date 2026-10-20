# A10B3C Cross-Asset Dataset v0.2 Seal

**Status: IMPLEMENTED / DATASET SEALED / REVIEW PENDING.**

- Starting main SHA: `ec801d7bcb6e26b85c005a1ca6b05010a36abe5f`
- Evaluation window: `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)`
- Logical external component root: `a10/historical-dataset-v0.2-cross-assets`
- Session policy: `a10-cross-asset-session-policy-v0.2`
- Preflight evidence: `A10B3B`
- Final durable acquisition: 2,105 checkpointed pages (Twelve Data 2,099,
  FMP 6), Massive 0. The final D1-policy correction, verification and seal
  made zero provider requests.
- Replay runs: 0; performance metrics: 0

Checkpointed resumes completed all 31 accepted cells without reacquiring a
completed prefix. The earlier H4 diagnostic disproved a deterministic
provider-free H4 completeness grid, so all five Twelve Data H4 cells remain
historically ineligible. The final provider-free audit found that genuine
Twelve Data Forex D1 exchange-local date labels can include weekends. The
verifier now expects every calendar date for these four exact D1 series;
missing dates are gaps, never invented closures or synthesized candles.
Intraday OTC and NYSE index policies are unchanged. All 31 series then passed
provider-free verification and `historical-dataset-v0.2` was sealed.

Historical acquisition now quarantines only individually identifiable rows
whose metadata, identity, timeframe, canonical in-window key, row shape and
finite Decimal OHLC all validate but whose OHLC relation is impossible. It
never changes or synthesizes prices: the row is omitted and remains an
authoritative verifier gap. The unchanged production parser revalidates every
retained page, while duplicate, non-ascending, malformed, non-finite,
out-of-window or otherwise ambiguous pages still fail closed with no
checkpoint advance. The controlled resumes quarantined 1,904 EURUSD rows:
M1 1,616, M5 211, M15 49, M30 20 and H1 8. Sanitized evidence ranges from
`2022-11-29T10:32:00Z / CLOSE_OUTSIDE_RANGE` to
`2024-12-05T19:00:00Z / OPEN_OUTSIDE_RANGE`; no rejected OHLC value or raw
payload was logged or persisted.

The 36-cell proposal was therefore rebaselined to the sealed 31-cell subset.
This historical-only downgrade is recorded as
`H4_PROVIDER_GRID_UNVERIFIED`; accepted live H4 capability remains unchanged.

## Frozen subset

| Provider | Instruments | Included timeframes | Cells |
| --- | --- | --- | ---: |
| Twelve Data | EURUSD/GBPUSD/USDJPY/AUDUSD | M1/M5/M15/M30/H1/D1 | 24 |
| Twelve Data | XAUUSD | M1/M5/M15/M30/H1 | 5 |
| FMP | SPX/DJI | D1 | 2 |
| **Total** |  |  | **31** |

Explicitly excluded from this dataset version: EURUSD/GBPUSD/USDJPY/AUDUSD/
XAUUSD H4; XAUUSD D1; every XAGUSD and NDX timeframe; WTIUSD; BRENTUSD;
DAX40. No Massive endpoint, ETF, future, CFD, proxy, alternate vendor, or
synthetic/aggregated candle is used. H1 is never aggregated into H4.

## Session policy

Twelve Data requests pin intraday output to UTC and preserve D1 as a genuine
date key. The provider documents explicit `start_date`/`end_date` range
selection and a 5,000-observation maximum. A10B3C uses inclusive, bounded,
timeframe-aligned windows with one exact shared boundary; only an identical
boundary is deduplicated and conflicting OHLC fails closed. Sources:
[historical range semantics](https://support.twelvedata.com/en/articles/5214728-getting-historical-data)
and [timezone semantics](https://support.twelvedata.com/en/articles/5745849-timezones).
The latter documents `Australia/Sydney` as Forex's exchange timezone.
`timezone=UTC` controls the displayed intraday datetime and request-bound
location.
When response metadata supplies `exchange_timezone`, acquisition now requires
the independently evidenced value.

| Series | Exact timestamp contract |
| --- | --- |
| EURUSD/GBPUSD/USDJPY/AUDUSD M1/M5/M15/M30/H1 | `Australia/Sydney` exchange-local buckets anchored at local midnight; because Sydney offsets are whole hours, returned UTC keys remain on the corresponding UTC minute/hour grid. |
| EURUSD/GBPUSD/USDJPY/AUDUSD D1 | Genuine ISO session dates; no invented UTC timestamp. Twelve Data ignores the intraday timezone parameter for `1day`. |
| XAUUSD M1/M5/M15/M30/H1 | XAU/USD Commodity Aggregate, independently resolved to `Australia/Sydney`; same interval-aligned local bucket rule, returned as UTC. |
| XAUUSD D1 | Excluded from A10B3C; no historical contract is claimed. |

The provider-free FX D1 audit found strictly ascending, unique keys throughout:
EURUSD and GBPUSD contained no weekend keys; USDJPY and AUDUSD each contained
21 Saturday keys and no Sunday keys, from `2024-02-10` through `2024-12-28`.
These genuine labels remain unchanged.

Deterministic regressions cover valid and invalid keys for every included
Twelve Data timeframe shape and equality between bar validation and
expected-key generation. SPX/DJI remain genuine date-keyed NYSE-calendar
series and are unaffected. No included cell remains `CONTRACT_UNPROVEN`.

Shared inclusive boundaries stay deterministic, every window advances, resume
starts at the persisted request boundary, and no candle is forced at
`2022-01-01T00:00:00Z`.

For OTC intraday data, Saturday is the sole asserted universal weekly closure.
Sunday rollover and any weekday provider closure are conservatively treated as
expected keys. For the accepted Twelve Data Forex D1 series, genuine
exchange-local date labels use a calendar-day grid: observed weekend dates
remain unchanged and every absent date becomes a recorded gap. No missing bar
is interpolated, forward-filled, shifted, or synthesized.

SPX/DJI D1 expected dates use the official ICE/NYSE calendars for
[2022](https://www.nyse.com/publicdocs/ICE_NYSE_2022_Yearly_Trading_Calendar.pdf),
[2023](https://www.nyse.com/publicdocs/ICE_NYSE_2023_Yearly_Trading_Calendar.pdf),
and [2024](https://www.nyse.com/publicdocs/ICE_NYSE_2024_Yearly_Trading_Calendar.pdf).
Weekends and exchange holidays are closures. An early-close date remains an
expected D1 session because a daily OHLC bar still exists; intraday index
session policy remains unverified and unavailable to this dataset.

## Sealed external state

All 31 accepted series are complete. Raw bytes remain outside Git.

| Series | Candles | First key | Last key | Gaps | Series hash |
| --- | ---: | --- | --- | ---: | --- |
| AUDUSD M1 | 1,110,988 | 2022-01-02T20:00:00Z | 2024-12-31T12:59:00Z | 241,172 | `7920755c162508ce6a8db45fa99d1a997715a88fc3681e4bd5dcd070ad9511b2` |
| AUDUSD M5 | 223,145 | 2022-01-02T20:00:00Z | 2024-12-31T12:55:00Z | 47,287 | `bdae8e2486f3ac4770b56c6f6fcd4f87e121111a0b1035ca658d8701334b89e1` |
| AUDUSD M15 | 74,506 | 2022-01-02T20:00:00Z | 2024-12-31T12:45:00Z | 15,638 | `212c15e901c9f97ecd211b9f3d17ef457c4cc54d4ce39a043e1944d7629ef579` |
| AUDUSD M30 | 37,277 | 2022-01-02T20:00:00Z | 2024-12-31T12:30:00Z | 7,795 | `6b7b928477d59ec980a0ebfdfe1a09c2797fe377faf5279a4cbb45928d9b1773` |
| AUDUSD H1 | 18,653 | 2022-01-02T20:00:00Z | 2024-12-31T12:00:00Z | 3,883 | `42d6ba07b9a0854044c4fbf25ce0b64763ea9761b183739fb51c3b40e2633f3b` |
| AUDUSD D1 | 803 | 2022-01-03 | 2024-12-31 | 293 | `48182a0414fc9b9c75b160bdd1e77df2422e8bbc917a19a71d3b4156e9582eea` |
| DJI D1 | 753 | 2022-01-03 | 2024-12-31 | 0 | `8d6a5a5de8308aff0ac6697781f73d9510cbbff9a2199c0df91c7d6f0030a847` |
| EURUSD M1 | 1,104,182 | 2022-01-02T20:00:00Z | 2024-12-31T12:59:00Z | 247,978 | `75a322006e2bebb137eb99674f755f3b5568f5f115fe3fb1712eefa738823459` |
| EURUSD M5 | 222,204 | 2022-01-02T20:00:00Z | 2024-12-31T12:55:00Z | 48,228 | `ff343d6df85ca5f3eaae3e6076f5af4212a2c30aec472f5fe7976a6a51867245` |
| EURUSD M15 | 74,191 | 2022-01-02T20:00:00Z | 2024-12-31T12:45:00Z | 15,953 | `1d18c366b96ec315e4f91bb71bf1634389dcbe14701a2ce3d8e5a48f1325bbd9` |
| EURUSD M30 | 37,133 | 2022-01-02T20:00:00Z | 2024-12-31T12:30:00Z | 7,939 | `ea54911af4a56d354d0021e9c8acc3a5e526e565df8b387256f173aa80cefd7d` |
| EURUSD H1 | 18,588 | 2022-01-02T20:00:00Z | 2024-12-31T12:00:00Z | 3,948 | `de6416bcb10a18838116e28964336099db87d17e3d3414d2bfb2b0925a22d9ea` |
| EURUSD D1 | 782 | 2022-01-03 | 2024-12-31 | 314 | `ecc2b527aa7e9820fbdc4f93b597b61b655ae4783cbe6b2464b085b15754f486` |
| GBPUSD M1 | 1,104,864 | 2022-01-02T20:00:00Z | 2024-12-31T12:59:00Z | 247,296 | `c50ece52648cdfd3ffbca5f0326ac46495733770d193b041771e6ea56c11d139` |
| GBPUSD M5 | 222,317 | 2022-01-02T20:00:00Z | 2024-12-31T12:55:00Z | 48,115 | `e2bcbea93db9e2b14025dfad5e52ab0f0439a2e26fa0fa2e134b4080d88eceab` |
| GBPUSD M15 | 74,262 | 2022-01-02T20:00:00Z | 2024-12-31T12:45:00Z | 15,882 | `46161e93440416493dbf39a221bffc1fd4f43ef37ef36cafd39f716b01ba5ef7` |
| GBPUSD M30 | 37,175 | 2022-01-02T20:00:00Z | 2024-12-31T12:30:00Z | 7,897 | `0afc2233bd763601f4f6dd144f4a1c37151ff47d20850a0b8da0c50ca54449fc` |
| GBPUSD H1 | 18,613 | 2022-01-02T20:00:00Z | 2024-12-31T12:00:00Z | 3,923 | `a283c4cbea09910124c3436edb3983aaf788694e05c52599099017d93003e137` |
| GBPUSD D1 | 782 | 2022-01-03 | 2024-12-31 | 314 | `580e1c44e55721547b5caef9e4d11181223232a704052d49183ee36a9601eaa2` |
| SPX D1 | 753 | 2022-01-03 | 2024-12-31 | 0 | `9db85fd6aaef25b5792861cf7ef11b388c45b717999755a983947fd2f0b91133` |
| USDJPY M1 | 1,107,685 | 2022-01-02T20:00:00Z | 2024-12-31T12:59:00Z | 244,475 | `6cf51dcbd3be81b43143a5a6d71951f344dcaf6c7f23519bb07a47aff20610cf` |
| USDJPY M5 | 222,431 | 2022-01-02T20:00:00Z | 2024-12-31T12:55:00Z | 48,001 | `e5ff1991e90ab8d172eeb8a17456c7309235d5842919468532c9b85afeb5ee09` |
| USDJPY M15 | 74,269 | 2022-01-02T20:00:00Z | 2024-12-31T12:45:00Z | 15,875 | `acf6b51228f814941bd88a39db2ebac5571441c0d4ee8801cc194ad73c7673ca` |
| USDJPY M30 | 37,173 | 2022-01-02T20:00:00Z | 2024-12-31T12:30:00Z | 7,899 | `b1542ed006908b9f735d1ad2b1d137e64dee21ed88516ce863aba80585bcef9b` |
| USDJPY H1 | 18,606 | 2022-01-02T20:00:00Z | 2024-12-31T12:00:00Z | 3,930 | `d484aac7b08bec3698585b36ca8f17908cfda2097fe53422073c65a71d8dd6c1` |
| USDJPY D1 | 802 | 2022-01-03 | 2024-12-31 | 294 | `6cd5b36b7bb5f2d358cd1cd161b3eeacaaaefda97f351f736e4845f20ee62c8f` |
| XAUUSD M1 | 1,056,260 | 2022-01-02T23:00:00Z | 2024-12-31T21:58:00Z | 295,900 | `df420c26baa454a93596c7866d0f964dbeb2445206545427a3ff2875c2a0123c` |
| XAUUSD M5 | 211,282 | 2022-01-02T23:00:00Z | 2024-12-31T21:55:00Z | 59,150 | `e2de933cb1f65a8db76d69c3ba6ee8fa416c302c4e9d522f73eb48d3a8acd98d` |
| XAUUSD M15 | 70,476 | 2022-01-02T23:00:00Z | 2024-12-31T21:45:00Z | 19,668 | `65a3b47211cfb086350a750ba976095237b8e3929e558243a0ec2399ef474513` |
| XAUUSD M30 | 35,253 | 2022-01-02T23:00:00Z | 2024-12-31T21:30:00Z | 9,819 | `54fa7c423ae4b57cbb5d5d7950a8c029d5c745260446a35fcfc417b52d149fef` |
| XAUUSD H1 | 17,644 | 2022-01-02T23:00:00Z | 2024-12-31T21:00:00Z | 4,892 | `3616bf88b80df3613e503731d9a9027e864551d6e8ba605fe2707e29c22f0c3c` |

Total cross-asset candles: **7,233,852**. The accepted crypto v0.1 hash was
reverified as
`ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`.
Two independent provider-free composite verification passes returned
`c08bee77d211b750f915cfe833af66f97cf641f0ac7ebc6012f04f2c9817562c`.
The verified manifest yields exactly 31 replay-eligible cross-asset cells and
zero historical H4 cells. No replay or performance metric was run.

## Live-runtime non-regression

Historical eligibility is isolated from the accepted runtime capability
catalog. Live H4 for EURUSD/GBPUSD/USDJPY/AUDUSD/XAUUSD, plus XAUUSD D1,
XAGUSD runtime OHLC timeframes, and NDX runtime OHLC timeframes remain
available exactly as before. Historical exclusion does not
filter runtime routing, Analysis, Signal AI, Scanner, Chart Review, or frontend
market/timeframe options. A focused regression freezes that separation.

A10B3A and A10B3B remain `DONE / MERGED`. A10B3C is
`IMPLEMENTED / DATASET SEALED / REVIEW PENDING`; A10 remains
`ACTIVE / NOT COMPLETE`.
Protected research and holdout artifacts remain untouched.


## A10B4 multi-market replay core

Offline deterministic replay over the sealed series. Decisions only: **no
win rate, expectancy, Sharpe, PnL or any performance aggregate is computed,
and none exists.** A10B4 itself produces no outcome; Stage C, aggregation and
the sealed report belong to A10B5, which is now `COMPLETE / ACCEPTED` -- see
`docs/A10B5_PRODUCTION_RESULTS.md`.

**Public seam** — `app.historical_evaluation.replay`:
`replay_year_shard(root, key, *, identity, selection, year, checkpoint_root=None)`,
the streaming `iter_shard_decisions(...)`, the Stage A/B pair
`stage_a(key, selection, window, decision_at)` /
`stage_b(key, decision, reference_open)`, the identity constructors
`sealed_dataset_identity(root)` / `fixture_dataset_identity(label)`,
`ReplaySelection` / `default_selection(key)`, and the resume probe
`completed_shard_digest(checkpoint_root, shard)`.
`REPLAY_CONTRACT_VERSION = "a10b4-multi-market-replay-core-v0.1"`.

**Stage A / Stage B causal split.** Risk levels derive from an entry price,
and under `NEXT_BAR_OPEN` that price is unknown until the next bar opens —
so a Stage-A result containing levels has silently used `C_k.close`.
`analyze_cross_asset` was therefore split, behaviour-identical, into
`cross_asset_signal_decision` (validation, features, AUTO selection,
direction, strength) and `cross_asset_risk_levels` (the unchanged risk
formula). The live path composes both exactly as before; replay applies the
risk half to the reference bar's open. No indicator, threshold, AUTO rule or
risk formula is duplicated. `test_live_analyzer_behaviour_is_unchanged`
reproduces the live analysis field for field from the two halves.

**Causality proofs** — changing only `k+1.open` moves Stage-B geometry and
leaves Stage A identical; changing `k+1`'s high/low/close *and* every later
bar changes neither stage. Stage A has no `entry`/`stop_loss`/`take_profit`
field, so it cannot carry geometry at all.

**Stage B `NEXT_BAR_OPEN`** — the policy name is owned by A10 rather than
imported from Phase 7, whose internals A10 must not depend on. The entry
reference is the next genuine observed bar's real open. The forward walk
uses `is_expected_session_key`, the same predicate the dataset used to
record its gaps, so the two cannot disagree about an absence: an asserted
closure is skipped and counted, an *expected* absent bar fails closed.
Nothing is synthesized. Stage C and outcome policy are untouched.

**Bounded memory** — the series is streamed with a 60-bar rolling window
and one bar of lookahead. No whole-series materialization, no growing prefix
copies, memory independent of series length.
`test_bounded_window_matches_the_full_prefix` proves the window returns
identical features to the full prefix (the deepest lookback is `ma50`), and
a spy test asserts every Stage-A call receives exactly 60 observations.

**Unforgeable sealed identity** — a 64-hex string is not evidence, so a
production `ReplayDatasetIdentity` is constructible *only* by
`sealed_dataset_identity`, which verifies the existing composite manifest
for one specific root and carries that manifest's per-series hashes **and
that root**. Two checks follow, and they catch different things: the
per-series hash catches altered selected bytes, while the root binding
catches a dataset whose *other* series differ — two roots can hold one
series byte for byte while their composite identity differs, so a matching
series hash alone is not enough. The root is operational context and is
excluded from every canonical hash, so no absolute path enters a checkpoint
digest, and one verification covers every shard of that run without
re-verifying all 31 series per shard. Anything non-production must declare
itself a `historical-replay-fixture/...` and cannot borrow sealed origin or
a verified root.

**Bound selection** — the Stage-A selection is explicit, not a hidden
timeframe→style freeze. `ReplaySelection` is validated through the accepted
`validate_compatibility` and bound into the content identity, so two shards
with the same key but different styles or requested strategies have
different digests. `default_selection(key)` is a convenience whose result is
recorded like any other. Per-decision AUTO resolution is in each decision
and so in the streamed decisions hash.

**Shard / checkpoint identity** — the frozen key stays
`(composite_hash, instrument, timeframe, UTC calendar year)`.
`content_identity()` binds the dataset version, composite hash, series hash,
selection, and the analysis, feature, risk, replay-contract, entry-policy,
session-policy and dataset-component versions, plus the decision range,
count and a running `decisions_hash`; `checkpoint_digest()` is its sha256.

**Bounded end to end** — decisions are streamed and folded into a running
digest, so **`ReplayShardResult` holds no decisions** and a production year
is never materialized. A completed shard is sealed atomically through the
dataset module's own `write_json_atomic`, after the stream completes: an
interrupted or failed shard leaves no checkpoint at all. No database.

**Resume actually skips** — with `checkpoint_root`, a completed shard is
reused *before* streaming and Stage A is never called. The frozen shard key
is not sufficient to gate this, because two selections share one key, so
resume requires the stored checkpoint to carry exactly this contract's field
set and to match every reproducibility input: shard key, dataset version and
composite identity, selected series hash, selection, entry policy, and the
session/component/replay/analysis/feature/risk versions. The result is
reconstructed from the validated checkpoint rather than through a second
result type. Anything else — absent, non-`COMPLETE`, wrong shard id, digest
disagreeing with its own content, an unrecognized field, or any differing
input — is replayed and the checkpoint atomically replaced.

**Immutable Stage-A state** — `frozen=True` protects the attribute, not the
mapping behind it, so `CrossAssetSignalDecision.features` is a
`mappingproxy`. Stage B reads those features to build geometry, so a caller
mutating the dict after the fact would silently change the geometry
attributed to a past decision.

**No new live contract** — the `EvidenceScope.SEALED_HISTORICAL_DATASET`
member added in the first B4 pass was **reverted**. `CrossAssetSignalDecision`
has no `capability_provenance` field, so nothing from the capability object
reaches a replay output or a serialized API response; dataset provenance is
carried by `content_identity()` instead. `EvidenceScope` is back to its
single accepted value.

**Eligibility has one source** — `multimarket.SEALED_CROSS_ASSET_CELLS` owns
the 31-cell table and `cross_asset_dataset` consumes it, so
`HISTORICAL_UNIVERSE` and `CROSS_ASSET_SERIES_KEYS` cannot disagree
(`test_the_universe_and_the_sealed_registry_cannot_disagree`). The B3A-era
`PARTIAL` state is gone: sealed cells are `ELIGIBLE` with their composite
hash bound, and XAGUSD, NDX, US100, oil and DAX40 are `UNSUPPORTED` —
having fresh live OHLC is not historical evidence.

**Provider-free** — the only input is a sealed local series. The module
imports no adapter, HTTP client or LLM client, asserted against its source.
Zero live requests.

**Tiny fixture proof** — `tests/historical_evaluation/test_replay_core.py`,
46 tests on tmp-path fixtures. Efficacy confirmed by deliberate breakage:
trusting a caller-supplied production identity, dropping the series-hash
binding, dropping the root binding, putting the root into a canonical hash,
never resuming, resuming on the shard key alone, accepting an unrecognized
checkpoint field, sealing a checkpoint before the stream completes, dropping
selection from the content identity, accepting a tampered checkpoint,
entering at `C_k.close`, unbounding the window and dropping the year from
the shard id each fail these tests.

Sealed dataset bytes, manifests, hashes and replay eligibility are
unchanged. A10 was `ACTIVE / NOT COMPLETE` at this pass; it is now
`COMPLETE / ACCEPTED` (D167).


## A10B5 full replay + aggregation

**Status: `COMPLETE / ACCEPTED`.** A10B4 is `DONE / ACCEPTED` (PR #13, merge
commit `b2d555df2e60b47a236e4b8988882541913ecbe8`). The authorized production
replay completed 2,886 / 2,886 declared execution units and sealed a `COMPLETE`
report that `verify_full_replay_report` re-verified against the observation
shards, A10B4 checkpoints and aggregate-unit seals; the full closure record and
the extracted per-policy metrics are in `docs/A10B5_PRODUCTION_RESULTS.md`. The
external A10B6 review accepted that evidence, so **A10B6 = `COMPLETE /
ACCEPTED`** and **A10 = `COMPLETE / ACCEPTED`** (D167) -- see
`docs/A10B6_EXTERNAL_REVIEW_PACKET.md`.

`AGGREGATION_CONTRACT_VERSION = "a10b5-full-replay-aggregation-v0.1"`.

**What B5 owns.** Stage-C future-only outcome resolution, streaming
aggregation, exact reconciliation, deterministic run identity, aggregate
resume and the machine-readable report core. It owns no signal, strategy,
risk, calibration or eligibility logic, and it tunes nothing.

**Public seam** — `app.historical_evaluation.aggregation`:
`stage_c(key, decision, *, series, expires_at, lower_series=None)`,
`outcome_bar(key, bar)`, `classify(...)`, `is_outcome_eligible(decision)`,
`ShardAggregate`, `metrics_for(counts)`, `reconcile` /
`require_reconciled`. `app.historical_evaluation.full_replay`:
`preflight_full_replay(root)`, `replay_shard_unit(...)`,
`run_full_replay(root, *, checkpoint_root, report_path, ...)`,
`aggregate_unit_path(...)`, `verify_full_replay_report(path)`.
Operator entry point: `scripts/replay_a10b5_full.py`.

**A10B4 is consumed, not bypassed.** The accepted seams were made public
rather than copied: `REPLAY_WINDOW_BARS`, `replay_observation`,
`replay_decision_instant`, `bind_series`, `reproducibility_inputs`,
`STREAMED_SHARD_FIELDS` and the extracted `fold_shard_result`, which is the
*same* fold `replay_year_shard` uses — so the sealed shard digest is
identical whether B4 or B5 streams it
(`test_b5_does_not_alter_stage_a_or_stage_b`). Behaviour is unchanged and all
46 A10B4 tests still pass.

**Stage C is the only future-reading phase.** It delegates to the accepted
`resolve_target_historical` under `historical-outcome-policy-v0.2`: TP/SL
ordering, gap capping, expiry, first-class `AMBIGUOUS` and
`INSUFFICIENT_DATA` are not reimplemented. `expires_at` is the accepted rule
`analysis_candle.close_time + STYLE_HORIZON_SECONDS[style]`, and the bar
clock is A10B4's own `replay_decision_instant`, so Stage A and Stage C
cannot disagree about when a bar ended. Rewriting every bar after the entry
reference changes outcomes and leaves `decisions_hash`, the decision count
and the decision range identical
(`test_future_bars_move_stage_c_but_never_stage_a_or_stage_b`).

**One streaming pass, bounded memory.** A shard's bars are pulled once. A
tap feeds A10B4's decision loop and keeps a trail of
`max(horizon_bars + 4, REPLAY_WINDOW_BARS)` recent bars; an eligible
decision waits in a small queue until a bar past its `expires_at` proves the
horizon was fully observed, then resolves from a slice of that trail. Stage
A's expensive work is therefore never done twice, no series is materialized,
and `test_stage_c_only_ever_sees_a_bounded_horizon` asserts the per-decision
evidence stays within the horizon. The aggregate is name-keyed integers and
nothing else, so no decision or observation list can hide in it.

**No volume is invented.** The accepted resolver's input was widened from
the crypto `Candle` model to an `OutcomeCandle` protocol of exactly the
fields barrier resolution reads. Cross-asset bars genuinely have no volume
and come from Twelve Data / FMP, so constructing a `Candle` for them would
have had to assert `provider="BINANCE"`, `market="CRYPTO"` and a volume that
does not exist. Resolution semantics are unchanged and the 82 accepted
outcome/parity tests still pass.

**One genuine target.** Cross-asset risk defines a single target, so the
report declares `target_policy = CROSS_ASSET_PRIMARY_TARGET` with
`target_levels = ["PRIMARY"]`. No TP2/TP3 exists and none is fabricated.
Crypto's accepted TP1/TP2/TP3 semantics are untouched and the two
populations are never merged into one number.

**NEWS.** `HISTORICAL_NEWS_UNSUPPORTED` is structurally unreachable here:
`NEWS` is not in the accepted cross-asset OHLC strategy set, so
`ReplaySelection.validate_for` rejects it before any candle is read. No news
reconstruction was invented.

**Every accepted class is populated, and the terminal candidate is not
dropped.** A10B4 skips exactly one full-window in-year bar — the last bar of
the series, which has no `NEXT_BAR_OPEN`. Discarding it would silently
understate the Signal Coverage denominator, so B5 runs A10B4's own public
`stage_a` on that bar and files it under the accepted
`REFERENCE_ENTRY_UNAVAILABLE` (or `STRATEGY_NO_TRADE` if Stage A declined).
Any other unaccounted candidate fails closed rather than being absorbed.
`RISK_REJECTED` means risk was evaluated successfully and declined, and
Stage-A `NO_TRADE` is never folded into it.

**Exact reconciliation, globally and per group.** The frozen equations
(design §10.5 (1)-(7)) are asserted for the global totals *and* for every
breakdown group, plus the tier join, the BUY/SELL partition, the news
nesting, each full dimension's sum back to the global totals, and the
direction table's sum back to `strategy_directional`. `require_reconciled`
raises; nothing in B5 reports a number that did not pass. Breakdown groups
are created only for observed data, so no empty Cartesian product is built,
and each group records which total it reconciles to.

**Only frozen metrics.** `signal_coverage`,
`primary_vs_sl = tp_hits / (tp_hits + sl_hits)`, `resolution_rate`,
`expired_rate` and `ambiguous_rate`. Each is `Decimal | None` quantized to a
fixed exponent (so the report hash is reproducible) and structurally paired
with its numerator, denominator and sample size. A zero denominator is
`null` — never `0`, never `100%`. No Sharpe, PnL, expectancy, profit factor
or annualized return is computed anywhere, and no global "VSignal accuracy"
number exists.

**Run identity and sealing.** A run identity is the sha256 of the recorded
reproducibility inputs: the aggregation/replay/evaluation/outcome/session/
component versions, entry and target policy, dataset version and composite
hash, evaluation window, and per shard the A10B4 content identity plus a
digest over the whole unit. No absolute path enters it, and the report
records those inputs so the identity can be re-derived from the report
itself. Each shard's aggregate is sealed atomically as a unit beside its
A10B4 checkpoint, and the report is sealed atomically over its own content
hash — an interruption leaves no valid-looking aggregate or report.

**Resume is at the aggregate unit.** A unit is reused only when its own
digest holds, its bound A10B4 checkpoint digest still matches the sealed
shard, its field set is exactly this contract's, and every current
reproducibility input matches. A reused shard runs no Stage A at all. A
missing, truncated, non-`COMPLETE`, tampered, extra-field or
different-selection unit is replayed instead of trusted.

**Scope and stated limitations.** The replay covers the sealed cross-asset
v0.2 subset. The accepted crypto v0.1 dataset has no accepted A10B4 replay
seam and is not replayed here. Stage C's finer-timeframe evidence channel is
the accepted resolver's own and is exercised by a test, but the production
run supplies none, so an irreducibly ambiguous base candle is reported
`AMBIGUOUS` rather than resolved — `AMBIGUOUS` enters neither side of
TP-vs-SL, so this reduces resolution and never biases direction. No
per-observation stream is emitted, so the finest retained aggregation window
is a shard's UTC calendar year. Every limitation is carried in the report.

**Tests** — `tests/historical_evaluation/test_full_replay.py`, 50 tests on
tmp-path fixtures, plus the A10B4 and A10B3C fixtures now sharing one
builder (`tests/historical_evaluation/replay_helpers.py`). Efficacy
confirmed by deliberate breakage: dropping the terminal
reference-unavailable candidate, returning `0` for a zero denominator,
resuming without the sealed shard digest, resuming on the shard key alone,
reading Stage C evidence from before the entry reference, collapsing
`NO_TRADE` into `RISK_REJECTED`, skipping the report hash check, disabling
the breakdown sum-to-global or sum-to-directional equations, dropping the
unit digest from the run identity, swallowing the finer-timeframe channel,
attaching a target state to an ineligible observation, and accepting an
extra field in a self-consistent unit each fail these tests.

**Zero provider, network or LLM calls.** Asserted against both module
sources, as is the absence of any protected research or holdout reference.
Sealed dataset bytes, manifests, hashes and replay eligibility are unchanged.

### A10B5 production preflight: the full replay is BLOCKED

The identity gate **passes** against the local sealed root. Provider-free
verification of all 31 series returned the sealed composite hash
`c08bee77d211b750f915cfe833af66f97cf641f0ac7ebc6012f04f2c9817562c`,
`historical-dataset-v0.2`, session policy
`a10-cross-asset-session-policy-v0.2`, 31 cells, 93 planned shards,
years `[2022, 2023, 2024]`. Zero provider requests.

The replay gate **fails closed**, and the production replay was therefore
**not executed**. Accepted A10B4 walks the canonical grid forward from `C_k`
to find the `NEXT_BAR_OPEN` reference: it skips a key the frozen session
policy asserts is a closure, and **fails closed on a key the policy
expects** — that is missing data, never a closure, and nothing may be
synthesized. The sealed v0.2 series contain such keys.

A provider-free pass over all 7,233,852 sealed candles — matching the
A10B3C figure exactly, which confirms the whole dataset was read — found
**29 of the 31 cells, and so 87 of the 93 shards, hold at least one
expected-but-absent bar**. Only `SPX/D1` and `DJI/D1` are clean. Decisions
whose entry reference cannot be resolved, by cell and UTC year:

| Cell | 2022 | 2023 | 2024 |
| --- | ---: | ---: | ---: |
| EURUSD/M1 | 1,988 | 1,712 | 2,776 |
| EURUSD/M5 | 131 | 125 | 274 |
| EURUSD/M15 | 74 | 73 | 111 |
| EURUSD/M30 | 65 | 61 | 74 |
| EURUSD/H1 | 58 | 55 | 62 |
| EURUSD/D1 | 52 | 52 | 52 |
| GBPUSD/M1 | 2,063 | 1,637 | 804 |
| GBPUSD/M5 | 184 | 227 | 79 |
| GBPUSD/M15 | 89 | 98 | 57 |
| GBPUSD/M30 | 70 | 71 | 55 |
| GBPUSD/H1 | 60 | 59 | 53 |
| GBPUSD/D1 | 52 | 52 | 52 |
| USDJPY/M1 | 1,752 | 991 | 537 |
| USDJPY/M5 | 158 | 138 | 77 |
| USDJPY/M15 | 81 | 80 | 58 |
| USDJPY/M30 | 64 | 64 | 57 |
| USDJPY/H1 | 56 | 56 | 54 |
| USDJPY/D1 | 52 | 52 | 52 |
| AUDUSD/M1 | 1,643 | 1,136 | 764 |
| AUDUSD/M5 | 129 | 193 | 99 |
| AUDUSD/M15 | 73 | 87 | 61 |
| AUDUSD/M30 | 63 | 65 | 57 |
| AUDUSD/H1 | 59 | 59 | 54 |
| AUDUSD/D1 | 52 | 52 | 52 |
| XAUUSD/M1 | 321 | 354 | 338 |
| XAUUSD/M5 | 269 | 335 | 260 |
| XAUUSD/M15 | 261 | 283 | 259 |
| XAUUSD/M30 | 258 | 270 | 259 |
| XAUUSD/H1 | 258 | 262 | 259 |
| SPX/D1 | 0 | 0 | 0 |
| DJI/D1 | 0 | 0 | 0 |

Two distinct causes, and the second is a policy interaction rather than a
data defect:

1. **Intraday gaps.** Genuine provider gaps and the A10B3C OHLC-relation
   quarantine (1,904 EURUSD rows) leave keys the intraday session policy
   expects. A10B4 refuses to step over them.
2. **FX `D1` weekends.** The A10B3C final correction made the verifier
   expect **every calendar date** for the four Twelve Data Forex `D1`
   series, because genuine exchange-local date labels can include weekends.
   Under that policy a weekend with no label is an *expected* absence, so
   every Friday decision's entry reference is unresolvable. The flat 52 per
   year per FX `D1` cell is exactly the weekend count — structural, not
   sampling.

A10B4 was accepted on gap-free fixtures (`fx_daily` emits consecutive
calendar dates), which is why this never surfaced before real sealed bytes
were replayed.

**A10B5 did not resolve it, by design.** Each available route is owned
elsewhere, and the frozen contracts disagree about which is correct:

- treating a verifier-recorded gap as a closure **loosens the accepted
  A10B4 fail-closed rule**;
- classifying such a decision `REFERENCE_ENTRY_UNAVAILABLE` instead of
  aborting the shard is arguably what design §10.3.1 step 1 already
  specifies, but it changes A10B4's emitted decision set and therefore every
  sealed shard digest;
- excluding the affected cells **changes historical eligibility**;
- reacquiring the missing bars is a provider action.

All four are outside A10B5's scope, so `preflight_full_replay` now measures
this provider-free and refuses to start, naming every affected cell and
year. Discovering it mid-run would waste the replay; narrowing the universe
to dodge it would be A10B5 quietly redefining eligibility. **A10B6 must
decide which contract moves.**

No replay result, aggregate, win rate, Signal Coverage, TP-vs-SL figure or
report was produced for the production dataset. Sealed bytes, manifests and
hashes are unchanged; zero provider requests were made.

### A10B5 resumed on the corrected A10B4 v0.2 contract

Rebased onto `b3378a7d66e5eeb8bb7c159af147cbd0dfa0b40d` (PR #14). The
corrected A10B4 semantics won every conflict; only the public seam
extraction was reapplied (`REPLAY_WINDOW_BARS`, `replay_observation`,
`replay_decision_instant`, `bind_series`, `reproducibility_inputs`,
`STREAMED_SHARD_FIELDS`, the extracted `fold_shard_result`, and the new
`is_segment_boundary`). Shard abort on a missing reference, cross-gap
feature windows, dropped terminal candidates and replay contract v0.1 are
all gone, and all 66 A10B4 tests pass unchanged.

**Classification reads A10B4's explicit state.** The accepted order is
applied exactly: Stage-A `NO_TRADE` first, then
`REFERENCE_ENTRY_UNAVAILABLE` from `reference_status`, then
`OUTCOME_ELIGIBLE`, then `RISK_REJECTED`. Eligibility is never inferred
from a null geometry, and `classify` now returns the bucket alone, so the
`HistoricalObservation` is built in exactly one place. The B5 special case
that re-ran Stage A for the terminal candle is deleted -- A10B4 emits it --
and B5 recomputes Stage A nowhere.

**Warm-up is per contiguous segment.** The first segment's warm-up is
`warmup_excluded`; after a genuine gap the re-warm is `warmup_excluded_gap`,
which is now a real non-zero count. The boundary comes from A10B4's own
`is_segment_boundary`, so the accounting cannot disagree with the replay
about what a gap is, and a session closure never starts a segment.
`total_evaluation_slots = warmup_excluded + warmup_excluded_gap +
total_candidate_opportunities` is asserted, and since A10B4 emits exactly
one record per candidate the identity is a genuine check rather than a
definition.

**A recorded gap no longer blocks the run.** The previous pass rejected an
entire cell for it; that gate is gone. A gap now has its three separate
accepted consequences and nothing more: the feature history resets, the
Stage-B reference is `REFERENCE_ENTRY_UNAVAILABLE`, and Stage-C evidence
**truncates at the gap** so an unresolved horizon becomes
`INSUFFICIENT_DATA`. A barrier authoritatively resolved before the gap stays
resolved, because the accepted scan returns at the first touch. Missing
evidence is never read as "no touch", never as a closure, and never as
permission to use a later bar. `unresolvable_entry_references` survives only
as preflight diagnostics.

**Sealed observation shards are the source of truth.**
`observations.py` writes canonical NDJSON -- one sorted JSON object per row,
streamed, folded into a running sha256, nothing retained. The rows are
published first and the header last, so the header is the completion marker
and a partial shard has none. The header binds the dataset/composite
identity, source series hash, A10B4 shard and selection identity, replay
contract v0.2, the analysis/feature/risk/outcome/evaluation versions, the
session and target policies, the observation count and the content hash --
and no absolute path. Reading back re-walks the rows and recomputes both
hash and count, so a truncated, appended or edited file is rejected even
with an intact header. An aggregate unit now binds its observation shard's
digest, so an aggregate whose authoritative rows are gone is replayed rather
than trusted. The aggregate is folded from the *same* `Observation` objects,
and a test re-aggregates the sealed rows to the identical totals and
breakdowns, including an arbitrary UTC sub-window recovered by filtering
`analysis_reference_time` with no signal logic re-run.

**Selection universe from the existing authority.** `accepted_selections`
enumerates by *asking* `validate_compatibility`, so there is no second
compatibility table and runtime capability is never widened. That is 10
selections per sealed cell (2 accepted styles x 5 accepted OHLC families;
`NEWS` is structurally absent from cross-asset OHLC), 310 selections over
the 31 cells, and **930 execution units** over 2022-2024. Order is
`instrument, timeframe, trading_style, requested_strategy, year`, sorted by
value rather than by enum declaration or set iteration. `AUTO` keeps
`requested = AUTO` with the concrete executed family in
`selected_strategy`, which is never `AUTO`.

**Checkpoints cannot collide.** The frozen A10B4 shard key still carries no
selection, so checkpoint, aggregate-unit and observation storage are
namespaced by a digest of the selection identity. Two selections over one
shard both complete, both resume their own, and neither overwrites the
other. The frozen shard key was not widened to solve a storage problem.

**Run identity** binds the aggregation/replay/evaluation/outcome/session/
component/analysis/feature/risk versions, the composite hash, the accepted
crypto v0.1 hash reference, the evaluation window, the declared selection
universe and unit count, and per unit its A10B4 content identity, unit
digest and observation-shard digest. A changed selection, source series,
observation shard or policy version changes it; no machine path enters it.

**Metrics unchanged and still separated.** Only Signal Coverage,
`primary_vs_sl`, Resolution Rate, Expired Rate and Ambiguous Rate, each with
its sample size and `null` on a zero denominator. `target_policy` remains a
first-class breakdown dimension, so cross-asset `PRIMARY` cannot be averaged
with crypto TP1/TP2/TP3 when that population exists.

**Tests** -- 73 focused A10B5 tests plus 66 A10B4; 1,011 across
historical-evaluation and cross-asset. Efficacy confirmed by deliberate
breakage: counting a cross-gap re-warm as first-segment warm-up, inferring a
missing reference from null geometry, collapsing the selection namespace,
bridging a gap in Stage-C evidence, skipping the observation-shard hash
check, reusing a unit without its observation shard, and dropping
`target_policy` from the breakdowns each fail these tests.

#### Not implemented in this pass

Two parts of the accepted universe are **not** covered, and are reported
rather than approximated:

- **Crypto v0.1 (28 cells) has no replay seam.** A10B4 built the cross-asset
  Stage-A/Stage-B seam and that is what A10B5 consumes. The accepted crypto
  composition `build_analysis_snapshot_v3` is genuinely reusable for this --
  its `reference_quote` reaches only `_resolve_risk`, so passing the next
  bar's open gives Stage A on the prefix and Stage B on `NEXT_BAR_OPEN` with
  no formula touched, and `reference_quote=None` already yields the accepted
  `UNAVAILABLE_NO_REFERENCE_ENTRY` state. Building it is nonetheless a
  B4-equivalent seam for a second asset family, with its own causal
  guarantees to freeze and review, and `risk-v0.3`'s TP1/TP2/TP3 needs
  per-level counters the single-target cross-asset aggregate does not have.
  The preflight verifies the crypto dataset hash and records
  `crypto_replay_seam=NOT_IMPLEMENTED` so a cross-asset-only run can never
  read as the full universe.
- **Production lower-timeframe evidence.** Stage C's `lower_series` channel
  is the accepted resolver's own and is exercised by a fixture test, but the
  production path still supplies none: doing it without re-scanning an M1
  file per observation needs a monotonic bounded cursor over a second sealed
  series, which is not yet written. Until then an irreducibly ambiguous base
  candle is reported `AMBIGUOUS`. That enters neither side of TP-vs-SL, so it
  reduces resolution and never biases direction. The preflight reports which
  base families have sealed finer series available.

At this pass A10B4 remained `DONE / ACCEPTED` with corrective contract
v0.2, A10B5 was **not** self-accepted, A10B6 had not started, and **A10
was `ACTIVE / NOT COMPLETE`**.

### A10B5 contract corrections — `ACTIVE / IMPLEMENTATION`

Not review-ready. This pass made the B5 *contract* right so the remaining
work is additive rather than a reshape.

**Multi-market identity.** `MULTI_MARKET_EVALUATION_VERSION =
"historical-evaluation-v0.3"`, used by observation-shard identity, run
identity and the report core. The accepted crypto-only
`HISTORICAL_EVALUATION_VERSION = "historical-evaluation-v0.2"` in `domain.py`
is neither renamed nor overwritten, and `historical-outcome-policy-v0.2` is
unchanged — no resolver semantics moved.

**Accepted opportunity identity.** `opportunity_id` is the full, untruncated
SHA-256 over the canonical newline payload
`historical-opportunity-v0.1 / dataset_hash / symbol / timeframe /
trading_style / requested_strategy_family /
analysis_candle_open_time(timespec=seconds)`. It names a *logical
opportunity*: nothing the evaluation produced enters it — not the selected
family, not a version, not a result — so re-running under a new risk version
cannot mint a new opportunity. The previous execution-unit digest, truncated
to 32 characters, is gone.

**Genuine multi-target artifact.** `Observation.target_states` is
`level -> TargetState` for that observation's own policy:
`{"PRIMARY": …}` for cross-assets, `{"TP1": …, "TP2": …, "TP3": …}` for
crypto under `risk-v0.3`. One observation remains one candidate opportunity —
three target outcomes never become three candidates — and an ineligible
observation carries none. `__post_init__` requires *exactly* the policy's
levels, so a fabricated cross-asset TP2 and a crypto `PRIMARY` alias are both
unconstructible.

**Target counters are their own tier.** Candidate counts increment once per
observation; target counts are keyed `policy/level` and each population
reconciles to **its own** policy's `outcome_eligible`, with a global check
that the per-policy eligible counts sum to the global one. `tp_vs_sl` and the
resolution/expired/ambiguous rates exist only per population, so cross-asset
`PRIMARY` and crypto `TP1`/`TP2`/`TP3` cannot be averaged into one win rate.
Signal Coverage stays candidate-based. Groups remain sparse.

**Accepted observation ordering.** Rows were in resolution order, which is
deterministic but not the accepted canonical evaluation order. Decisions now
enter a FIFO in decision order and are flushed only from the **head** once
the head is resolved; Stage C still resolves out of order internally. Memory
stays bounded because an item resolves within its horizon.

**`COMPLETE` means complete.** A bounded run seals as `REHEARSAL`, which the
verifier refuses. A complete run requires an observation root — the
observation stream is the accepted source of truth, so an aggregate with no
rows behind it is not a production result. `verify_full_replay_report` now
checks the report hash, reconciliation, `completed == declared`, a
duplicate-free source-unit set, and an observation digest and count per unit;
given the operational roots it also re-verifies each referenced observation
shard's hash and count, the aggregate-unit digest and the A10B4 checkpoint
digest. Paths stay operational and never enter canonical identity.

**Operator CLI fails closed.** `preflight` verifies the supplied crypto root
with the accepted `verify_persisted_dataset` and **errors** on a hash
mismatch instead of printing `matches=False` and continuing. The full-replay
command requires both dataset roots, a checkpoint root, an observation root
and a report path, and currently refuses with the exact blocker; `rehearse`
is the explicitly labelled bounded path.

**Deliberate breakage** confirmed all seven of: an opportunity ID that
includes the selected strategy, a resolution-order flush, triple-counted
crypto targets, an optional observation root, a rehearsal sealed as
`COMPLETE`, duplicate source units accepted, and target populations
reconciled against the global eligible count.

#### Remaining before external review

- **Crypto replay seam** (§5–§8, §11): 28 cells x 4 styles x 6 requested
  families, with crypto gap/segment warm-up on
  `required_closed_history_bars(timeframe)`, the historical `ReferenceQuote`
  built from the next required bar's open under an explicit historical source
  label, manual-`NEWS` `HISTORICAL_NEWS_UNSUPPORTED`, the accepted AUTO
  news-unavailable degradation, and the exact `risk_reasons` mapping.
  `build_analysis_snapshot_v3` is confirmed reusable: `reference_quote`
  reaches only `_resolve_risk`, so Stage A sees the prefix and Stage B the
  `NEXT_BAR_OPEN` with no formula duplicated, and `reference_quote=None`
  already yields the accepted `UNAVAILABLE_NO_REFERENCE_ENTRY`.
- **Production lower-timeframe evidence** (§9): the monotonic bounded cursor
  over a second sealed series, for both populations.
- The full two-population universe/selection preflight that follows from both.

At this pass A10B5 was `ACTIVE / IMPLEMENTATION`, A10B6 had not started,
and A10 was `ACTIVE / NOT COMPLETE`.

### A10B5 crypto replay seam

`app/historical_evaluation/crypto_replay.py`. Composition only: features,
strategy, the `AUTO` router and `risk-v0.3` all come from the accepted
`build_analysis_snapshot_v3`, and outcomes from
`historical-outcome-policy-v0.2`. No second feature calculator, strategy
evaluator, router or risk engine exists.

**No Stage-A extraction was needed.** The accepted composition reads
`reference_quote` in `_resolve_risk` alone — features, strategy selection and
`AUTO` routing never receive it. One `build_analysis_snapshot_v3` call with
the next candle's open therefore yields Stage A over the prefix ending at
`C_k` *and* Stage B from `NEXT_BAR_OPEN`, so the expensive half runs once and
no A9 redesign was required. `test_crypto_stage_a_ignores_the_reference_quote`
proves the independence rather than assuming it, and a parity test checks the
seam field-for-field against a direct accepted call.

**Causality.** Appending future candles cannot change Stage A. Rewriting
`k+1`'s high, low, close and volume while holding its open changes neither
Stage A nor the risk geometry; changing its **open** moves the geometry and
leaves Stage A identical. A missing required `k+1` yields
`REFERENCE_ENTRY_UNAVAILABLE` with Stage A preserved, no actionable risk and
no substitution of a later candle. The series' terminal candidate is retained
under the same rule.

**Reference quote.** Built only in Stage B, only from a sealed candle's real
open, with source `HISTORICAL_NEXT_BAR_OPEN` and `as_of` that candle's own
open instant. It is never labelled as a live, current or provider-fetched
quote, and no provider is involved anywhere in the module.

**Dynamic warm-up.** The history window is the accepted
`required_closed_history_bars(timeframe)` — **1441** at M1, **289** at M5,
**140** at M15/M30/H1/H4/D1 — never the cross-asset 60. A genuine absent
on-grid candle ends the segment: the pre-gap candidate has no reference, the
history clears *after* that candidate is decided so it is never dropped, and
the next candidate exists only after a fresh contiguous window, counted as
`warmup_excluded_gap`. Stage-C evidence truncates at the gap, so an
unresolved horizon is `INSUFFICIENT_DATA` while a barrier resolved before it
stays resolved. Nothing is filled, interpolated or bridged.

**NEWS.** One deterministic context, built not fetched:
`NewsFetchResult(status=UNAVAILABLE, events=(), degradation_reason=
"HISTORICAL_NEWS_UNSUPPORTED")`. Manual `NEWS` is still a candidate
opportunity with `analysis_status=UNAVAILABLE`, selected strategy `NEWS`,
`HISTORICAL_NEWS_UNSUPPORTED`, and no direction, risk or targets — it is
never a `NO_TRADE`. `AUTO` feeds that context to the **accepted router
unchanged**, so the accepted degradation applies and the selected family is
always concrete, with `auto-router-v0.1` recorded as provenance. Zero news
calls, asserted against the module source.

**Classification** is read from explicit accepted statuses, never inferred
from nulls: manual `NEWS` → `HISTORICAL_NEWS_UNSUPPORTED` nested under
analysis-unavailable; Stage-A `NO_TRADE` → `STRATEGY_NO_TRADE`; directional
with no reference → `REFERENCE_ENTRY_UNAVAILABLE`; risk evaluated and
non-actionable → `RISK_REJECTED` with the exact `risk_reasons` preserved
(`STOP_TOO_WIDE` is the one a narrow fixture produces); complete geometry →
`OUTCOME_ELIGIBLE`.

**Stage C resolves TP1, TP2 and TP3 independently** against the same entry,
stop and expiry, under the accepted resolver. One observation carries
`target_policy = risk-v0.3` and exactly those three levels. The candidate
count increments **once**; three outcomes are never three candidates, and no
synthetic crypto `PRIMARY` exists.

**Provenance.** A sealed crypto shard binds the accepted crypto v0.1 dataset
version and verified hash, the authoritative per-series summary (the accepted
persistence contract publishes no per-series hash, so none is invented), the
history window size, selection identity, multi-market v0.3, `features-v0.2`,
`risk-v0.3`, the router version when `AUTO`, `historical-outcome-policy-v0.2`
and the target policy. No composite cross-asset claim and no filesystem path.

**Execution unit.** `CryptoExecutionUnit(dataset_hash, symbol, timeframe,
year, selection)` — family-neutral, and deliberately **not** the cross-asset
`ReplayShard`, whose key asserts the v0.2 composite hash. The selection is
part of the identity, so two selections over one cell-year never collide in
storage or resume.

**Target dimensions.** Target populations are now sliced by asset class,
instrument, timeframe, trading style, requested strategy, selected strategy,
direction and UTC year, with each subgroup reconciling to **its own** group's
eligible count for **its own** policy. Groups are observed-only. A consumer
can read `crypto / BTCUSDT / H1 / SCALPING / AUTO / BUY / TP1` and the same
population at TP2 and TP3, with cross-asset `PRIMARY` entirely separate — and
no global TP-vs-SL exists anywhere.

**Universe.** Crypto: 4 symbols x 7 timeframes = **28 cells**, every cell
taking all 4 styles x 6 requested families = **24 selections** (A8 keeps the
dimensions independent, so there is deliberately no compatibility matrix) =
**672 selections**, **2,016 execution units** over 2022–2024. With the
existing cross-asset 31 / 310 / 930 that is **59 cells, 982
cell-selection combinations, 2,946 execution units**. `preflight_full_universe`
verifies both roots with their own accepted verifiers and refuses a full plan
if either fails; `plan_identity()` is order-independent.

**Tests** — 26 new crypto tests, 96 cross-asset B5, 66 B4, 746 across
historical-evaluation. Deliberate breakage confirmed all eight of: a fixed
60-bar window, letting `k+1`'s close reach Stage A, bridging a missing `k+1`,
treating manual `NEWS` as `NO_TRADE`, dropping the `AUTO` degradation
provenance, counting TP1/TP2/TP3 as three candidates, colliding two requested
strategies in the resume identity, and omitting one crypto cell from
planning.

**Remaining blocker: the production lower-timeframe evidence cursor.** Stage
C's `lower_series` channel is wired and injectable for both populations and is
exercised by tests, but the monotonic bounded cursor over a second sealed
series is deferred to the next slice, so `production_run_ready` is `false` and
the preflight reports
`PRODUCTION_LOWER_EVIDENCE_CURSOR_NOT_IMPLEMENTED`.

At this pass A10B5 was `ACTIVE / IMPLEMENTATION`, A10B6 had not started,
and A10 was `ACTIVE / NOT COMPLETE`.

### A10B5 multi-market run integration

Closes the P1 finding: `preflight_full_universe` declared 2,946 units while
`run_full_replay` executed only `plan.executions`, so a plan containing
crypto could still produce a cross-asset-only report that looked complete.

**One canonical plan.** `PlannedUnit(asset_family, dataset_identity,
instrument, timeframe, year, selection)` is the family-neutral identity the
runner, report and verifier all speak. It carries *its own* family's dataset
identity, so a crypto unit never asserts the v0.2 composite hash.
`canonical_units()` derives both families from the declared execution lists
and sorts by family → instrument → timeframe → style → requested strategy →
year, never by insertion order; reversing enumeration gives an identical
`plan_identity()`.

**Full-universe validation is structural, not a constant.**
`structural_shortfalls()` compares the *declared* sets against the accepted
ones cell by cell and selection by selection: 31 cross-asset cells with their
compatibility-derived selections, 28 crypto cells with all 24 selections
each, no duplicate unit. Counts come from the declared list, then are checked
against the expected total. `is_structurally_full` and
`is_production_window` are separate, so a subset-year fixture plan can be
structurally complete while production `COMPLETE` still requires all of
`REPLAY_YEARS`.

**Both families execute.** The runner dispatches by family: cross-asset keeps
the accepted A10B4 + A10B5 path unchanged, crypto calls the already-implemented
`replay_crypto_unit` with the authoritative verified series summary. The
common runner orchestrates and reinterprets nothing — Stage A/B semantics,
dynamic warm-up, NEWS behaviour, TP1/TP2/TP3 resolution and opportunity
identity are untouched.

**Crypto resume.** Crypto has no A10B4 lineage, so no checkpoint is invented
for it. Its own aggregate-unit seal binds the canonical unit identity, the
verified dataset identity, the authoritative series summary, the selection,
the B5/multi-market versions, the observation shard digest and count, the
aggregate payload and a content digest. An exact completed unit whose sealed
observation shard still verifies resumes without running Stage A; a changed
dataset identity, cell, year, selection, version or observation byte does
not, and an incomplete or tampered seal is replayed.

**Family-neutral source units.** `SourceUnit` replaces `ShardUnit`: common
fields are `asset_family`, `unit_id`, selection, observation digest and
count, and the unit digest, with family-specific provenance nested under
`source` — the A10B4 content identity and checkpoint digest for cross-assets,
the crypto dataset hash, series summary and window size for crypto. No faked
cross-asset field appears on a crypto unit, and no crypto series hash is
invented. The verifier dispatches on `asset_family`, so a crypto unit never
reaches the cross-asset locator that assumes an A10B4 shard key.

**Run identity binds what actually ran.** Per-family version blocks appear
only when that family executed, so the accepted crypto hash and `risk-v0.3`
can no longer show up in the identity of a run that replayed no crypto unit.
Each unit contributes its canonical identity, unit digest, observation digest
and family-specific source identity.

**Report.** The singular `target_policy` / `target_levels` are gone;
`target_policies` names each family's accepted policy
(`CROSS_ASSET_PRIMARY_TARGET` / `PRIMARY`, `risk-v0.3` / `TP1,TP2,TP3`) while
`targets` and `target_breakdowns` stay authoritative, and no global target
rate exists. `selection_universe` has `cross_asset` and `crypto` branches.
`execution_units_declared` is both families, reported per family, and bound
by a `declared_units_digest` over the exact sorted unit-ID set — a digest
rather than 2,946 inline identities, which compares just as exactly without
adding hundreds of kilobytes.

**`COMPLETE` means complete.** `_require_complete` now rejects a count
mismatch, a per-family mismatch, a duplicate unit, a *substituted* unit (the
digest catches equal counts with wrong identities), a non-full universe, a
non-production window, and a run that is not production-ready. Selection
storage namespaces use the full SHA-256 rather than 16 hex characters, since
a collision would overwrite another selection's seal.

**Safety.** `production_run_ready` is still `false`
(`PRODUCTION_LOWER_EVIDENCE_CURSOR_NOT_IMPLEMENTED`), so every run seals as
`REHEARSAL` and the verifier refuses it; the operator `run` command now
refuses **before any Stage A work**. Multi-market integration is exercised as
a deterministic rehearsal over tiny fixtures. Nothing can accidentally launch
2,946 units.

**Tests** — 24 new integration tests, 26 crypto, 97 cross-asset B5, 66 B4;
771 across historical-evaluation. Deliberate breakage confirmed all five of:
ignoring `crypto_executions` (19 failures), a cross-only declared count, a
crypto version block with no crypto source unit, sending crypto through the
cross-asset locator, and a truncated selection namespace.

**Verified two-root production preflight** (completed):
crypto `ff6c2b59…706df7` = accepted v0.1 over 8,342,336 candles in 48
segments; cross-asset composite `c08bee77…9817562c`; **59 cells / 982
cell-selection combinations / 2,946 execution units** over 2022–2024;
`plan_identity = bf94a06e4d5b3ae3b04acb60f691a46dbe852751cd7ab43aa237d5fc7876c564`;
projected Stage-A work **272,554,584** decisions (cross 72,338,520 + crypto
200,216,064); output bytes `UNKNOWN`; `production_run_ready=false`.

Remaining blocker at this pass: the production lower-timeframe evidence
cursor only. A10B5 was `ACTIVE / IMPLEMENTATION`, A10B6 had not started,
and A10 was `ACTIVE / NOT COMPLETE`.

## A10B5 — production lower-timeframe evidence cursor

The accepted resolver `historical-outcome-policy-v0.2` already owned every
semantic question about finer-timeframe evidence: finest-first preference,
full-base-candle ambiguity escalation, exact OHLC reconstruction, exact
temporal coverage, partial-horizon Mode B, fallback from an unusable finer
candidate to an accepted coarser one, `AMBIGUOUS` and `INSUFFICIENT_DATA`.
None of it moved. `LOWER_TIMEFRAME_PREFERENCE` is not duplicated, and the
outcome policy is **not** bumped — the cursor names the *supplier*, not the
semantics.

**What the cursor does.** `lower_evidence.py` supplies genuine sealed lower
candles for one decision's `[entry_time, expires_at]` window and makes no
judgement about them. Nothing is filled, interpolated, forward-filled or
trimmed to force a reconstruction, so a real gap stays visible as a gap and
the outcome degrades on the resolver's own terms. Version
`a10b5-lower-evidence-cursor-v0.1`.

**One monotonic scan per lower series per execution unit.** Requests inside
a unit are chronological, so each lower series is opened once and read
forwards; a later decision continues the same scan and never seeks back.
Candles starting before the current request's entry are evicted, and reading
stops at the first candle closing past the horizon — so the retained buffer
is bounded by the request window, never by the series. No full series and no
M1 year is ever materialized. Proved with an instrumented iterator on *both*
readers: one open, every candle read exactly once, buffer ≤ one window plus
one lookahead candle.

**One interface, two readers.** `SeriesOpener` is a single callable:
`cross_asset_opener` streams sealed cross-asset bars through the accepted
`outcome_bar` converter (so a lower bar lands on the same bar clock Stage A
and Stage C already agree on), and `crypto_opener` streams
`iter_persisted_series`, whose `Candle` already *is* the resolver's input
protocol. No framework, no second dataset model, no provider call.

**Stage C only.** A cursor is reachable from outcome resolution alone, and a
mis-wired cursor raises rather than quietly feeding another cell's candles.
Replaying the same unit with and without a cursor produces byte-identical
observations apart from `target_states`.

**Availability is recorded, not assumed.** The preflight audits every
accepted base cell, separating *no lower timeframe exists by policy* from
*policy accepts finer evidence but that series is not sealed*. Neither is a
blocker; the only failure is a sealed series the cursor cannot open.

| family | cells | with sealed lower evidence | none by policy | accepted but unsealed |
| --- | --- | --- | --- | --- |
| CROSS_ASSET | 31 | 24 | 5 (the M1 bases) | 6 (SPX/D1, DJI/D1, and the four FX D1 cells' H4) |
| CRYPTO | 28 | 24 | 4 (the M1 bases) | 0 |

`EURUSD/D1` is offered `M1,M5,M15,M30,H1` (H4 is accepted by policy but
deliberately excluded from the dataset); `XAUUSD/H1` is offered
`M1,M5,M15,M30`; `SPX/D1` and `DJI/D1` are offered none; every crypto `D1`
cell is offered all six. No unsupported instrument or timeframe was promoted.

**Resume invalidation.** The lower-evidence block — cursor version,
preference-policy version, accepted and supplied lower timeframes — is bound
into the sealed observation-shard identity *and* the aggregate-unit source,
for both families. A unit sealed before the production cursor existed has no
such block and cannot resume as equivalent; the exact cursor version plus the
exact source resumes with no Stage A; a changed cursor version or a changed
supplied set replays. Lower candle *bytes* need no separate cache identity:
the v0.2 composite hash and the v0.1 dataset hash already cover every lower
series the cursor can offer.

**Production readiness is derived.** `production_run_ready` is
`not blockers()`: the whole accepted universe, the production window, both
dataset identities verified, and a lower-evidence audit that genuinely opened
every sealed finer series. It does **not** require finer data for every base
cell. A plan built without the audit reports
`PRODUCTION_LOWER_EVIDENCE_NOT_AUDITED`; an audit that found an unopenable
sealed series reports `PRODUCTION_LOWER_EVIDENCE_SERIES_UNOPENABLE`.

**Resource safety.** The full production plan with `unit_limit is None` that
could not be sealed as a production result now raises *before* the execution
loop, so an accidental 272-million-decision rehearsal is impossible; a
not-yet-ready rehearsal must name an explicit bound. The operator `run`
command additionally requires `--confirm-production-run`.

**Exact counts.** Preflight selection counts are derived from the declared
selection sets, never `cells x constant`, so a short plan reports the short
number.

**Final two-root production preflight** (this HEAD, both real sealed roots
re-verified):

- crypto `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`
  = accepted `historical-dataset-v0.1`, 8,342,336 candles, 48 segments
- cross-asset `c08bee77d211b750f915cfe833af66f97cf641f0ac7ebc6012f04f2c9817562c`
  = accepted `historical-dataset-v0.2`, session policy
  `a10-cross-asset-session-policy-v0.2`
- **59 cells / 982 cell-selection combinations / 2,946 execution units**
  (cross 31/310/930, crypto 28/672/2,016), years 2022–2024
- `plan_identity = 79638473fc88f8f3eb3a8add47cb4968d102cfa786b9f0b761ffffc28e08087e`
  (the earlier `bf94a06e…` is stale: the canonical plan identity changed in
  `103c5823`)
- lower evidence: `a10b5-lower-evidence-cursor-v0.1`, 59 audited cells,
  `lower_evidence_unopenable=[]`, availability digest
  `d369009abda492b5d51a27ee8a47e4e39ada30027639cdc29e98e3a6c607ac5a`
- projected Stage-A work **272,554,584** decisions (cross 72,338,520 +
  crypto 200,216,064); observation rows upper bound 272,554,584; output bytes
  `UNKNOWN`
- `structurally_full_universe=True`, `production_evaluation_window=True`,
  **`production_run_ready=True`, `blockers=[]`**

**Tests** — 40 focused lower-evidence tests, 28 crypto, 121 across B5
integration and cross-asset B5, 66 B4, 82 resolver/parity; 810 across
historical-evaluation; 751 across trading-modes, multi-strategy and
cross-asset. Full engine suite once: **3,616 passed / 151 skipped**.
Deliberate breakage confirmed all nine of: reopening the scan per request,
removing eviction, appending a synthetic candle, hardcoding readiness,
dropping the unit source binding, removing the resource guard, dropping the
lower-evidence block from the crypto shard identity, dropping it from the
cross-asset shard identity, and having the cursor pre-decide by withholding
its finest candidate.

At this pass A10B5 was `IMPLEMENTATION COMPLETE / PRODUCTION READY /
REPLAY NOT RUN / REVIEW PENDING`: **the then-planned 2,946-unit production
replay had not been run and no historical performance result, Signal
Coverage or TP-vs-SL figure existed yet.** Zero provider requests; sealed
bytes, manifests, session policy, eligibility and the outcome policy were
unchanged. A10B6 had not started and A10 was `ACTIVE / NOT COMPLETE`.

### Operational binding hardening (pre-authorization)

Five operational gaps closed before authorizing the production replay. No
cursor semantics, resolver, dataset, session policy, feature/strategy/risk,
opportunity identity, unit universe or plan ordering changed.

**The provider must be the audited one.** A plan becomes production-ready
from *its* `lower_evidence` audit, but the run previously only checked that
*some* provider had been passed, while the report quoted the plan's digest and
the per-unit cursors came from the provider. `_bind_operational_sources` now
requires, before the execution loop, that the supplied provider's audit is
that same audit: same cursor version, same availability for every audited
cell, the audit passes, and the digests match. The run identity and report
then record the digest of the audit **actually used**, after equality is
proven. A plan with no audit still makes `COMPLETE` impossible.

**The verified crypto root is bound operationally.** Cross-assets already had
`ReplayDatasetIdentity.verified_root`; crypto now has
`FullReplayPreflight.verified_crypto_root`, set only by the real two-root
`preflight_full_universe` and excluded from `plan_identity`, the run identity,
the report and every source identity — exactly like its cross-asset
counterpart. Production readiness requires it
(`PRODUCTION_CRYPTO_ROOT_NOT_VERIFIED`), and a run must be handed that exact
root: two datasets can carry identical-looking metadata, so a matching hash is
not enough. The lower-evidence provider's own source roots are checked the
same way. No crypto per-series hash was invented, and the 8.3M-candle
verification is not repeated per unit.

**Operator `verify` fails closed.** The production command now requires
`--report`, `--observations` and `--checkpoints`, so it can never silently
degrade to confirming that a report hashes to itself. With all three it
re-checks the report hash, reconciliation, the exact unit set, every
observation shard's digest and count, the A10B4 checkpoints, and the
cross-asset and crypto aggregate seals. The library function keeps its
optional roots for fixture tests.

**No pre-run status claim in the permanent contract.** The limitation
"the production replay has not been run" was true when written and would be
false inside the very report that proved otherwise. It is replaced with
timeless wording: a REHEARSAL report is never production evidence, and
production evidence is a COMPLETE report over the full verified universe and
production window with the production cursor and a sealed observation shard
behind every unit. A test asserts the stale phrasings cannot return.

**One authoritative crypto verification.** The operator `run` command verified
the crypto dataset and then called `preflight_full_universe`, which verified
all 8,342,336 candles again. The redundant first pass is gone;
`preflight_full_universe` remains the single verification gate, with hash
checking unchanged.

**Plan identity and lower availability are now regression locks.** Both are
recomputed offline from the verified hashes and asserted against the values
the real preflight produced — `plan_identity` =
`79638473fc88f8f3eb3a8add47cb4968d102cfa786b9f0b761ffffc28e08087e`,
availability digest =
`d369009abda492b5d51a27ee8a47e4e39ada30027639cdc29e98e3a6c607ac5a`. Neither
moved in this pass, so the 40-minute two-root preflight was not repeated.

**Tests** — 54 lower-evidence (14 new), 8 new operator-CLI; 833 across
historical-evaluation; full engine suite **3,639 passed / 151 skipped**.
Seven deliberate breaks, all caught: provider audit mismatch unchecked (3),
alternate crypto execution root accepted (1), operator verify without evidence
roots (3), stale pre-run limitation reintroduced (1), provider root binding
removed (1), crypto-root blocker dropped from readiness (2), report digest
taken from the plan instead of the provider (1).

### Sealed provenance (production-integrity correction)

`verified_crypto_root` and the provider's `openers`/`roots` were public
dataclass fields, so "set only by the real two-root preflight" was a comment
rather than a mechanism: a caller could construct or `dataclasses.replace()` a
plan carrying the accepted hash and an arbitrary root. Both are now sealed the
way A10B4 seals its production dataset identity.

**`VerifiedCryptoDataset`.** A frozen object binding the verified crypto
dataset hash, the verified per-series summaries and the resolved operational
root, constructible only by `verified_crypto_dataset()` — which actually runs
the accepted `verify_persisted_dataset` pass. A direct construction raises, so
an accepted 64-hex string, a plausible summary set and a path are no longer
evidence of anything. The accepted-hash and 28-cell assertions stay in
`preflight_full_universe`. No crypto per-series hash is invented; the accepted
persistence contract publishes none.

Production readiness requires the sealed object **and** that it covers what
the plan declares: `covers()` compares the verified hash and summaries against
`crypto_dataset_hash` and `crypto_summaries`, so `replace()`-ing a verified
plan onto another hash or summary set reports
`PRODUCTION_CRYPTO_VERIFICATION_DOES_NOT_COVER_PLAN` instead of staying ready.
`verified_crypto_root` is now a property of the sealed object, excluded from
`plan_identity`, the run identity, the report and every source identity.

**Production lower-evidence provider origin.** `LowerEvidenceProvider` gained
a private origin minted only by `production_lower_evidence()`, which binds the
cross-asset root, the crypto root, the audit produced from *those* readers and
the cursor version. A caller can copy a real audit next to readers that read
something else; `is_production` is what distinguishes them, and only a
production-origin provider may contribute to `COMPLETE`. Fixture providers
remain fully usable for bounded rehearsals.

The optional-root comparison is fixed: when an expected production root exists,
a supplied root of `None` is now a failure rather than a skipped check, and a
production provider missing either family's root is rejected outright.

**`complete_possible`** now requires all of: the full universe and production
window, sealed crypto verification that covers this plan, a production-origin
provider, provider audit exactly equal to the plan audit, both operational
roots exactly as verified, and the observation stream.

**Canonical identities unchanged** — these are provenance changes only:
`plan_identity = 79638473…e08087e`,
`declared_units_digest = c89be0b14960c2f100d35cebc7f046f048cd7d0374c2e53239532f74109b53d0`,
lower availability digest `d369009a…c607ac5a`. All three are asserted by
regression-lock tests, so the 40-minute dataset preflight was not repeated.

**Tests** — 63 lower-evidence (7 new provenance proofs), 8 operator-CLI; 842
across historical-evaluation; full engine suite **3,648 passed / 151 skipped**.
Five deliberate breaks, all caught: provider production-origin requirement
removed (1), crypto origin sentinel not enforced (2), verification-covers-plan
check dropped (1), missing production root ignored (1), provider origin always
granted (12).

### Operational capacity rehearsal (not a performance result)

Measured before authorizing 272,554,584 projected Stage-A decisions. No
outcome rate, coverage figure or TP-vs-SL number was produced or kept; these
are byte and wall-clock measurements only. No repo code was changed to run
them — the sample drove the existing low-level APIs from a scratch script with
temporary roots outside the repository.

**Storage before.** Volume `/dev/disk3s5` (`/System/Volumes/Data`, holding
`/Users/viqahhh/VSignal-data`): 751.1 GB free (699.5 GiB) of 926 GiB.
Datasets: `historical-dataset-v0.1` 3.0 GiB, the v0.2 cross-asset composite
1.4 GiB. No checkpoint or observation root existed yet.

**Units sampled** — four, over the real verified roots, the real production
lower-evidence provider (availability digest `d369009a…`,
`is_production = True`), the real observation writer and the real aggregation
fold, one per family at H1 and one intraday pair:

| unit | lower supplied | candidates | rows | NDJSON bytes | bytes/row | seconds |
| --- | --- | --- | --- | --- | --- | --- |
| CROSS_ASSET EURUSD/H1 2022 | M1,M5,M15,M30 | 3,099 | 3,099 | 2,203,552 | 711.05 | 10.7 |
| CROSS_ASSET EURUSD/M15 2022 | M1,M5 | 21,295 | 21,295 | 15,161,773 | 711.99 | 27.3 |
| CRYPTO BTCUSDT/H1 2022 (TP1/TP2/TP3) | M1,M5,M15,M30 | 8,621 | 8,621 | 5,972,162 | 692.75 | 43.4 |
| CRYPTO BTCUSDT/M15 2022 (TP1/TP2/TP3) | M1,M5 | 34,901 | 34,901 | 24,247,970 | 694.76 | 124.8 |

Peak RSS stayed at 99 MB across all four — the bounded cursor holds one
request window, not a series. Per-unit seals are ~9–10 KB and A10B4
checkpoints ~1 KB.

**Projected output (operational estimate, not a canonical metric).** Worst
observed 711.99 bytes per observation row × the 272,554,584 upper bound =
194.1 GB (180.7 GiB) of NDJSON. With a conservative ×1.30 safety factor and
~72 MB of headers, unit seals and checkpoints: **≈252 GB (235 GiB)**. Against
751.1 GB free that leaves **≈499 GB (464 GiB) of headroom**, with the volume
still 66% free. **Storage is sufficient; the capacity gate passes.** The
observation format and compression were deliberately left unchanged.

**Estimated runtime (approximate).** 3.57–5.04 ms per candidate observed, so
272,554,584 decisions is roughly **271–381 hours, i.e. 11–16 days in a single
process**. Resume is per execution unit, so the job is interruptible and
restartable, and the 2,946 units are independent — but this is an operational
planning figure, not a measured total, and it is the main cost to weigh before
authorization.

### A10B4 v0.3 — the production-discovered D1 continuity correction

The authorized production replay stopped on its **first** unit with
`AUDUSD/D1: no replayable decision in 2022`, after 47 minutes of (successful)
dataset verification. This is a **replay-contract defect**, not B3C dataset
corruption: no sealed byte, manifest, hash or session-policy version is wrong.

**Code-level root cause.** `replay._entry_reference()` — and therefore
`is_segment_boundary()`, which delegates to it — decided whether an absent key
was a closure or missing data by calling
`cross_asset_dataset.is_expected_session_key()`. That is the **dataset
completeness** predicate, and for Twelve Data FX D1 it is deliberately
calendar-day conservative: genuine Saturday-labelled D1 bars really do occur,
so every absent calendar date is recorded as a completeness gap. Used as a
*replay continuity* predicate it made every absent FX D1 weekend a replay gap,
which reset the 60-bar feature window every five or six bars. All four FX D1
cells were therefore split into 157 segments with a longest segment of 5–6
bars and could never warm up — 120 of 2,946 declared units structurally unable
to produce one candidate.

**The two questions, now distinct.**

- *Dataset completeness* — "could this provider's labelling contract have put a
  bar on this key?" For Twelve Data FX D1: every calendar date. Owned by
  `cross_asset_dataset.is_expected_session_key`, unchanged, and still the
  predicate the sealed gap metadata was recorded with. Sealed gap metadata is
  not renamed retroactively.
- *Replay continuity* — "does absence here represent missing market evidence
  that must break causal feature continuity and withhold `NEXT_BAR_OPEN`?" For
  FX D1: an absent weekend is a closure, an absent weekday is a gap. Owned by
  the new `replay.is_replay_expected_key`.

**Design.** `is_replay_expected_key(key, candidate)` returns the accepted
generic OTC D1 answer —
`historical_session_expectation(family=SessionFamily.OTC_WEEKDAY, timeframe="D1", key=...)`
— for non-index D1, and defers to the dataset predicate everywhere else. No
second weekend table. Index D1 keeps the frozen NYSE calendar and every
intraday timeframe keeps the accepted predicate, both verified identical by
test. `replay_continuity()` is the public form of the one authority, and
`is_segment_boundary()` is `replay_continuity(...) is None`, so Stage-B
reference walking and feature segmentation cannot disagree.

**The observed-weekend rule is load-bearing.** This governs an *absent* key
only. A genuine weekend-labelled bar present in the sealed series is real
observed evidence: Friday → observed Saturday skips nothing and the Saturday
is the `NEXT_BAR_OPEN`; Friday → Monday skips two closures; Monday → Wednesday
with Tuesday absent is a genuine gap, so the pre-gap candidate is
`REFERENCE_ENTRY_UNAVAILABLE`, the segment resets, and nothing is bridged to
Wednesday.

**Version.** `REPLAY_CONTRACT_VERSION` → `a10b4-multi-market-replay-core-v0.3`.
Unchanged: the cross-asset dataset version, `historical-cross-asset-component-v0.1`,
`a10-cross-asset-session-policy-v0.2`, both dataset hashes,
`historical-evaluation-v0.3` and `historical-outcome-policy-v0.2`. The version
binding invalidates old B4 and B5 checkpoints mechanically; no production unit
had completed, so there is nothing to migrate.

**Structural replayability gate.** `cross_asset_replay_capability()` measures,
per declared cell-year, observed bars, replay-contiguous segments, longest
segment, replay gaps, skipped closures and possible decisions — using A10B4's
own continuity authority and window rule, at decode speed, with no Stage A (a
test forbids `stage_a` while it runs). It folds into the preflight's existing
single diagnostic pass, so the recorded gap shape and the replayability verdict
describe the same traversal. A declared cell-year that can never decide is the
blocker `DECLARED_CELL_YEAR_HAS_NO_POSSIBLE_REPLAY_DECISION`; an unmeasured
plan is `PRODUCTION_REPLAYABILITY_NOT_MEASURED`. Production can never again
spend 47 minutes to discover this at unit 1.

**FX D1 on the real sealed root, after the correction:**

| cell | year | bars | segments | longest | replay gaps | closures skipped | possible decisions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AUDUSD/D1 | 2022/23/24 | 260 / 260 / 283 | 1 | 803 | 0 / 0 / 0 | 104 / 104 / 83 | 201 / 260 / 283 |
| EURUSD/D1 | 2022/23/24 | 260 / 260 / 262 | 1 | 782 | 0 / 0 / 0 | 104 / 104 / 104 | 201 / 260 / 262 |
| GBPUSD/D1 | 2022/23/24 | 260 / 260 / 262 | 1 | 782 | 0 / 0 / 0 | 104 / 104 / 104 | 201 / 260 / 262 |
| USDJPY/D1 | 2022/23/24 | 260 / 260 / 282 | 2 | 520 | 0 / 1 / 0 | 104 / 102 / 83 | 201 / 260 / 223 |

All four warm up; 2022's lower count is the genuine initial 59-observation
warm-up. USDJPY/D1 has one real absent weekday in 2023, correctly still a gap.
**Genuine Saturday bars are retained:** AUDUSD/D1 and USDJPY/D1 each carry 21
observed Saturday-labelled bars (2024-02-10 … 2024-12-28), counted in their
2024 totals of 283 and 282; EURUSD/D1 and GBPUSD/D1 have none.

### Second structural blocker, surfaced by the new gate

The gate then found **6 further cell-years that still cannot warm up**, in a
different family:

| cell | years | bars/yr | segments | longest segment | replay gaps/yr | possible decisions |
| --- | --- | --- | --- | --- | --- | --- |
| XAUUSD/H1 | 2022–2024 | 5,893 / 5,841 / 5,910 | 780 | **23** | 258 / 262 / 259 | **0** |
| XAUUSD/M30 | 2022–2024 | 11,779 / 11,662 / 11,812 | 788 | **46** | 258 / 270 / 259 | **0** |

Cause: XAUUSD's **daily settlement break**. The last bar of a trading day is
21:00 (H1) or 21:30 (M30) UTC and the next is 23:00 UTC — exactly one absent
H1 key or two absent M30 keys, recurring 597 times across the window:

```
2022-01-03T21:00Z -> 2022-01-03T23:00Z   (1 absent H1 key)
2022-01-04T21:00Z -> 2022-01-04T23:00Z   (1 absent H1 key)
2022-01-07T21:00Z -> 2022-01-09T23:00Z   (49 absent H1 keys, the weekend)
```

The accepted OTC intraday session policy asserts **only Saturday** as a
closure and deliberately refuses to guess Sunday rollover or any weekday
provider closure, so each daily break reads as missing evidence. That chops
XAUUSD into one-trading-day segments: 23 bars at H1 and 46 at M30, both under
the 60-bar window. XAUUSD/M15 (longest 92), /M5 (276) and /M1 (1,380) recover
within a day and remain replayable.

This is the same *class* of defect, but fixing it means asserting the XAUUSD
22:00–23:00 UTC daily closure window — exactly what
`a10-cross-asset-session-policy-v0.2` declines to assert without a verified
calendar (the same conservatism behind the `H4_PROVIDER_GRID_UNVERIFIED`
exclusion). That is a session-policy decision, not a replay-layer one, so this
is reported rather than worked around. The warm-up was not weakened, the
universe was not narrowed, and no cell was skipped.

**Replayability over all 31 cross-asset cells × 3 years: 87 of 93 capable.**
The 6 incapable cell-years are the XAUUSD H1 and M30 rows above — 60 of 2,946
declared units.

**Identities unchanged** (recomputed on this HEAD): `plan_identity`
`79638473…e08087e`, `declared_units_digest` `c89be0b1…109b53d0`,
lower-evidence availability `d369009a…c607ac5a`, both dataset hashes, 31 + 28 =
59 cells, 982 combinations, 2,946 units. Only the replay/checkpoint identity
moved, through `a10b4-multi-market-replay-core-v0.3`.

**Tests** — 21 new D1 continuity and gate tests; 863 across
historical-evaluation; cross-asset dataset (52), session (9), hashing and
persisted-verification suites all pass **unchanged**. Full engine suite once:
**3,669 passed / 151 skipped**.

**Production roots** `/Users/viqahhh/VSignal-data/a10b5-production/` hold no
aggregate unit, no sealed observation shard and no report — only the operator
log. Nothing was deleted. The old empty roots are safe to reuse: the new
replay-contract version would invalidate any stale seal, and there are none.

### Production replay universe rebaselined: 31 sealed cells, 29 replay cells

External review declined to assert the observed XAUUSD 22:00–23:00 UTC absence
as a scheduled market closure. Twelve Data's published Commodity Aggregate
contract currently describes XAU/USD as 24/7, and regularity alone is not
evidence that overrides `a10-cross-asset-session-policy-v0.2`'s conservatism.
XAUUSD M30 and H1 are therefore **rebaselined out of the production causal
replay universe** while remaining valid sealed historical evidence — the same
principle as the earlier H4 downgrade.

**Sealed evidence vs replay eligibility.** The 31-cell sealed registry was
doing two jobs. They are now separate, with one authority each:

- `SEALED_CROSS_ASSET_CELLS` / `CROSS_ASSET_SERIES_KEYS` — **31 cells**, the
  storage and verification authority. Unchanged.
- `REPLAY_ELIGIBLE_CROSS_ASSET_CELLS` / `CROSS_ASSET_REPLAY_KEYS` — **29
  cells**, the production replay base universe, *derived* from the sealed
  registry minus the explicit downgrades so the two cannot drift. Planning and
  preflight consume this; B5 never slices the sealed tuple by hand, and a test
  asserts it does not.

`HistoricalInstrumentContract` gained `replay_eligible_timeframes` and
`replay_ineligible` (validated: a downgrade needs a reason, a reason needs a
downgrade, and a replay timeframe must be sealed evidence first).
`historical_replay_disposition(instrument, timeframe)` is the single question
planning asks.

**XAUUSD M30/H1 disposition — `SEALED / REPLAY_INELIGIBLE / REPLAY_SESSION_CONTINUITY_UNVERIFIED`.**
Historical OHLC bytes exist and remain sealed, readable, hashable and
verifiable. Live capability is unaffected. The historical provider contract
does not establish whether the systematic absent interval is a market closure
or missing evidence, so under the conservative causal replay contract the
60-observation window cannot span it. The series are **not** corrupt, the data
is **not** invalid, and **no** settlement break is claimed. XAUUSD remains
historically eligible on M1/M5/M15.

Verified on the real sealed root, after the rebaseline:

```
XAUUSD/M30  candles=35253  gaps=9819  series_hash=54fa7c423ae4b57c…
XAUUSD/H1   candles=17644  gaps=4892  series_hash=3616bf88b80df361…
```

**Lower evidence is deliberately wider than the replay base universe.**
`FamilySource` now separates `cells` (base cells an audit reports for) from
`sources` (every sealed series that may be *supplied* as lower evidence).
Production passes the 29 replay cells as bases and all 31 sealed cells as
sources, so a series that cannot be a base is not struck off the evidence pool.
The outcome resolver remains the authority on exact coverage and gaps. In
practice no eligible XAUUSD base requests M30 or H1 (M15's accepted candidates
are M1 and M5), and FX D1 keeps every sealed finer candidate
(`M1,M5,M15,M30,H1`) — the downgrade is local to XAUUSD.

**B4 v0.3 is preserved** in full: `a10b4-multi-market-replay-core-v0.3`, absent
weekend = closure, observed weekend bar retained, absent weekday = replay gap.
All four FX D1 cells remain replayable on the real root (1–2 segments, longest
782–803 bars, 0 replay gaps, 201–283 possible decisions per year).

**Rebaselined universe, mechanically verified:**

| | cells | selections | units |
| --- | --- | --- | --- |
| cross-asset (replay) | 29 | 290 | 870 |
| crypto | 28 | 672 | 2,016 |
| **total** | **57** | **962** | **2,886** |

Sealed cross-asset evidence remains 31 cells.

**Replayability: 87 of 87 declared cross-asset cell-years capable**, 29 cells ×
3 years, `not_replayable=[]`. XAUUSD M30/H1 appear in the preflight summary as
`sealed_but_replay_ineligible` with their reason rather than as missing units.

**New identities** (the pre-rebaseline locks are superseded, not preserved):

| | value |
| --- | --- |
| `plan_identity` | `4778230ca14c24f080d1dc5f0b1873e63814b4997397e905eda417dfdf20a88d` |
| `declared_units_digest` | `688bd11b129f80e35b41e4ed3b038f9b15f8300b4d2b4f14d3212fb02e043013` |
| lower-evidence availability digest | `46fa6ad886827f92919ef7f0d2e9108033f0147989b1dda7ad59076db12d0e09` (57 base rows, was 59) |
| composite hash | `c08bee77…9817562c` **unchanged** |
| crypto dataset hash | `ff6c2b59…706df7` **unchanged** |
| session policy | `a10-cross-asset-session-policy-v0.2` **unchanged** |
| replay contract | `a10b4-multi-market-replay-core-v0.3` |

Superseded: `plan_identity 79638473…e08087e` and `declared_units_digest
c89be0b1…109b53d0`. A report quoting the old digest is refused by
`_require_complete`, so no output claiming the 2,946-unit universe can resume
as or verify against the new 2,886-unit run. The previous production attempt
completed zero units, so nothing migrates.

**Projected Stage-A workload:** 272,025,614 decisions (cross-asset 71,809,550 +
crypto 200,216,064), down from 272,554,584.

**Tests** — 22 new eligibility/universe proofs; 886 across
historical-evaluation; the 52 cross-asset dataset tests, 13 multimarket tests
and 9 session tests pass unchanged. Full engine suite once: **3,692 passed /
151 skipped**. The only change under `cross_asset_dataset.py` is the derived
`CROSS_ASSET_REPLAY_KEYS` tuple plus prose; `sessions.py`, `dataset.py` and
`persistence.py` are untouched.

**Production roots** still hold no aggregate unit, no sealed observation shard
and no report — only the earlier operator log. Nothing deleted, and the changed
declared-unit digest means nothing there could be mistaken for the new plan.

### Preflight contract-binding correction

A stale loop variable. `preflight_full_replay` bound `contract` per key while
iterating the 31 sealed cells, then — in the *following* loop over the 29
replay keys — read `contract.historical_dataset_hash` without re-binding it.
That check therefore ran 29 times against whichever contract the previous loop
left behind (`XAUUSD`, the last sealed instrument), so 30 of 31 instruments'
dataset bindings were never actually checked, and a drift would have been
attributed to the wrong instrument. The plan stayed green only because every
accepted cross-asset contract happens to name the same composite hash.

**Corrected flow.** The dataset-hash assertion moved into the sealed-evidence
loop, where it belongs, and each key now asks for its own contract in both
loops:

- *31 sealed cells* — per key, independently: eligibility is `ELIGIBLE`, the
  timeframe is sealed evidence, and `historical_dataset_hash` equals the
  verified `composite_hash`.
- *29 replay keys* — per key, independently: the timeframe is in that
  contract's `replay_timeframes`, and its replay disposition is `None`.

**Regression proof.** A controlled universe gives exactly one instrument a
mismatching historical dataset hash, parametrized over `AUDUSD`, `EURUSD`,
`SPX` and `XAUUSD`, and requires the preflight to fail naming *that*
instrument. A companion test asserts the fixture instruments are genuinely not
the last sealed key, so the proof only passes when the gate is per-key.
Restoring the stale form fails all four parametrizations (the drift is
reported against `AUDUSD` whatever drifted); making the replay loop reuse one
contract fails two more.

Nothing else moved: 31 sealed cells, 29 replay cells, XAUUSD M30/H1 still
`SEALED / REPLAY_INELIGIBLE / REPLAY_SESSION_CONTINUITY_UNVERIFIED`, 87
production replay cell-years, 2,886 units, and all three canonical locks
unchanged (`plan_identity 4778230c…df20a88d`, `declared_units_digest
688bd11b…2e043013`, availability `46fa6ad8…b12d0e09`). Stale "2,946" wording in
two touched docstrings and one operator comment was corrected; no identity
logic was changed for prose.

### Production-discovered crypto Stage-A disposition (evaluation v0.4)

The authorized production run stopped **1,087 units in** (870 cross-asset =
all of them, plus 217 crypto) on

```
BLOCKED: InsufficientFeatureHistoryError: latest FeatureRow is not ready for
deterministic analysis (insufficient warm-up history at 2023-03-24T11:29:00+00:00)
```

The failing unit is **#1088 `CRYPTO/BNBUSDT/M1/2023/DAY_TRADE/AUTO`**, proven
from the canonical plan order (#1087 `.../M1/2022/DAY_TRADE/AUTO` was the last
sealed).

**Root cause — measured on the sealed dataset, not inferred.** The window
ending 2023-03-24T11:29:00Z is **1,441 contiguous M1 bars spanning exactly
1,441 minutes**; the next on-grid candle 11:30 **is** observed, so
`NEXT_BAR_OPEN` was available and there is **no gap at 11:29**. The single
absent readiness field is **`volume_change_1`**. Binance genuinely returned
zero-volume (no-trade) candles — **72 consecutive from 2023-03-24T11:28:00Z**
on BTCUSDT, ETHUSDT and BNBUSDT (267 on SOLUSDT), out of 1,578,160 M1 candles
each. `volume_change_series` is `volume_t / volume_(t-1) - 1` and is documented
to return `None` when the previous volume is 0, so every decision row whose
predecessor sits inside such a run has no `volume_change_1`.

This is **distinct from** the documented ~12:40–14:00 UTC Binance gap of the
same day: that one is absent candles, this one is present candles with no
trades. Both belong to the same incident; only the second one caused this stop.

**Contract disposition: `ANALYSIS_UNAVAILABLE`** — an already-defined accepted
state, no new state invented.

- Not *warm-up excluded*: A10's own warm-up rule already passed (full
  contiguous 1,441-bar window), and counting it as warm-up would shrink the
  candidate denominator and inflate Signal Coverage.
- Not a *fatal integrity error*: the inputs are valid sealed exchange data, a
  no-trade minute is a real market condition, and `None` is the accepted
  formula's intended answer. Aborting 2,886 units over a legitimately undefined
  ratio was the bug.
- The accepted accounting already carries it:
  `total_candidate_opportunities = analysis_unavailable + analysis_available`,
  and `analysis_available = strategy_no_trade + strategy_directional`.

**Fix** (80 lines in `crypto_replay.py`, 12 in `aggregation.py`).
`crypto_stage_ab` catches `InsufficientFeatureHistoryError` only, and returns a
`CryptoDecision` with `analysis_status = UNAVAILABLE` and
`unavailable_reason = HISTORICAL_FEATURE_ROW_NOT_READY`. Nothing downstream of
Stage A ran, so nothing downstream is claimed: `selected_strategy = None`, no
router version, no direction, no signal strength, no entry, stop, target or
expiry. Whether the next on-grid candle existed is recorded honestly and
separately. `CryptoDecision.selected_strategy` becomes `StrategyFamily | None`,
and the observation records `NO_STRATEGY_SELECTED = "NONE_SELECTED"` — which is
deliberately **not** a `StrategyFamily` member and absent from
`STRATEGY_VERSIONS`, so it can never be mistaken for a family that evaluated
something, and never claims AUTO "selected" anything. No feature formula, no
`required_closed_history_bars`, no dataset content, no cross-asset B4 semantic
and no validation was changed; no candle was synthesized and no gap filled.

**Version: `MULTI_MARKET_EVALUATION_VERSION` → `historical-evaluation-v0.4`.**
v0.3 recorded crypto Stage-A failure by aborting the shard; v0.4 records it as
a candidate. That is a genuinely different evaluation contract, so the version
moves and resume invalidation follows mechanically. Unchanged:
`a10b4-multi-market-replay-core-v0.3`, `historical-outcome-policy-v0.2`, the
accepted crypto-only legacy `historical-evaluation-v0.2`,
`historical-opportunity-v0.1`, both dataset hashes and the session policy.

**Canonical locks unchanged:** `plan_identity 4778230c…df20a88d`,
`declared_units_digest 688bd11b…2e043013`, availability digest
`46fa6ad8…b12d0e09`, 2,886 units. None of them binds the evaluation version.

**Resume impact: all 1,087 sealed units are invalidated and must be replayed.**
The observation-shard identity binds `multi_market_evaluation_version` for both
families, so the 870 cross-asset units go too even though the cross-asset path
is untouched. Their *outputs* would be byte-identical — a unit that completed
under v0.3 by definition never met an unready row — but a production report
must be sealed under one evaluation contract, and reusing them would mean
reporting v0.4 over units produced under v0.3. Correctness over reuse; the cost
is roughly nine hours of a multi-day job. Nothing was deleted: the 1,087 sealed
units, their shards and both operator logs are retained for review.

**Manual NEWS keeps precedence.** External review found that the generic
catch regressed the already-accepted manual historical NEWS disposition: a
NEWS request over a zero-volume candle was being reported as a generic unready
row. The accepted NEWS answer does not depend on features at all — a
historical NEWS request is unsupported whatever the feature engine would have
said — so inside the same catch a requested `NEWS` family yields
`selected_strategy = NEWS`, `unavailable_reason = HISTORICAL_NEWS_UNSUPPORTED`
and `DecisionClass.HISTORICAL_NEWS_UNSUPPORTED`, while everything downstream of
Stage A stays absent and the `NEXT_BAR_OPEN` fact is reported exactly as the
generic path does. Every other requested family — AUTO included — keeps the
generic `HISTORICAL_FEATURE_ROW_NOT_READY` disposition with no selected family.
AUTO is not routed and no technical strategy is evaluated on this path, so
`router_version` stays `None` either way. This correction stays inside the
not-yet-accepted `historical-evaluation-v0.4` contract: no v0.4 replay has been
launched or sealed, so there is nothing to invalidate and no v0.5.

**Tests** — 19 regression tests reproducing the production shapes: full
contiguous window with an unready latest row, the manual-NEWS intersection
(replays, reconciles, counts once under the NEWS disposition, stays in the
candidate denominator, sealed rows carry `NEWS`), AUTO and a manual technical
family on the identical shape still generic, ordinary manual NEWS on ready rows
unchanged, a candidate immediately before a genuine gap with no substitute
reference, a whole zero-volume run, post-gap re-warm, exact reconciliation,
ordinary ready candidates unchanged, and an empty unit still refusing. 912
across historical-evaluation; full engine suite once: **3,718 passed / 151
skipped**. Seven deliberate breaks all caught: removing the catch (7 failures),
fabricating the requested family as selected (2), reclassifying the candidate
as warm-up (4), leaving the version at v0.3 (2), dropping the NEWS precedence
branch (3), giving the NEWS branch a router version it never ran (2), and
applying the NEWS disposition to every family (6).

### A10B5 closure — production replay COMPLETE / ACCEPTED

The authorized production replay completed **2,886 of 2,886** declared
execution units (CROSS_ASSET 870, CRYPTO 2,016) over 2022-2024 and sealed a
`COMPLETE` report. `run_identity =
39241ffb95606686e0c6207f1f4a49806913ba549bde2d5abc45f0c03dd65eaf`,
`report_hash =
bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973`,
263,533,606 sealed observation rows, reconciliation **PASS** (412 of 412
equations), and `verify_full_replay_report` **PASS** against the observation
shards, A10B4 checkpoints and aggregate-unit seals on disk. Finalization was
a **resume, not a replay**: **2,886 reused / 0 replayed / 0 blocked / 0
tracebacks.** Finalization SHA `832dacc530ac67a9189b1709ce804102dbb08b1f`,
CI run `39355802507` SUCCESS on `engine` and `web`.

**The finalization-ordering defect.** The last gate refused a genuinely
complete run. `_require_complete` hashed the completed unit IDs with
`sorted(identifiers)` and compared that digest to `declared_units_digest`,
which hashes the plan in `PlannedUnit.sort_key()` order -- selection before
year. `canonical_id` is
`family/dataset/instrument/timeframe/year#<selection_namespace>` and
`selection_namespace` is a full SHA-256, so style and strategy are not
recoverable from the string and a lexicographic sort orders year before
selection. The same 2,886 identities therefore yielded two different
digests. Proven read-only before any edit: the canonically ordered digest
equalled the accepted
`688bd11b129f80e35b41e4ed3b038f9b15f8300b4d2b4f14d3212fb02e043013`, the
lexicographic one gave
`c8ba854de82d7c628394b06734f06452aaa8679ed8e92f6866d1d701b1bb7d2c`, the
completed and declared **sets were identical**, and 0 seals were missing.

The accepted correction orders completed units by the same key the plan
declared (`_canonically_ordered`) and hashes the identifiers exactly as the
report lists them, so the gate binds the declared set **and** that order --
strictly stronger than the previous set-only check, with the count,
duplicate, family-count, observation-shard and reconciliation checks
unchanged. `declared_units_digest` and `plan_identity` were deliberately
**not** redefined: doing so would mutate the accepted identity of a
completed multi-day run. No unit, observation, selection, dataset or source
identity moved, and no evaluation, replay or outcome version was bumped. The
earlier tests declared a single year or a single selection, where the two
orderings coincide; the regression now declares several of each and also
covers reordered, substituted, missing and duplicated units.

Per-policy metrics are recorded in `docs/A10B5_PRODUCTION_RESULTS.md`. Crypto
`risk-v0.3` TP1/TP2/TP3 and cross-asset `CROSS_ASSET_PRIMARY_TARGET` PRIMARY
are reported separately and never merged, and **no PnL, Sharpe, expectancy,
profit factor, win rate or global "VSignal accuracy" number exists or is
derivable from this evidence.** The external A10B6 review then accepted
this evidence on a read-only audit, so **A10B6 = `COMPLETE / ACCEPTED`** and
**A10 = `COMPLETE / ACCEPTED`** (D167) -- historical-simulated evidence
quality and claim discipline only, never profitability or forward-observed
performance. R2C and Phase 12B stay LOCKED, 2025 model performance is
unconsumed and the 2026 external holdout is untouched. See
`docs/A10B6_EXTERNAL_REVIEW_PACKET.md`.
