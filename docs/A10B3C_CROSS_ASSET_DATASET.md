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
and none exists.** A10B5 has not started.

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
unchanged. A10 remains `ACTIVE / NOT COMPLETE`.
