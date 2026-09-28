# A10B3C Cross-Asset Dataset v0.2 Attempt

**Status: BLOCKED / PARTIAL MATERIALIZATION.**

- Starting main SHA: `ec801d7bcb6e26b85c005a1ca6b05010a36abe5f`
- Evaluation window: `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)`
- Logical external component root: `a10/historical-dataset-v0.2-cross-assets`
- Session policy: `a10-cross-asset-session-policy-v0.1`
- Preflight evidence: `A10B3B`
- Controlled acquisition: Twelve Data 1,176 requests (1,168 checkpointed
  successes, two HTTP 429 boundaries, two transport read timeouts, three
  HTTP-200 H4 responses rejected before commit, and one pre-policy HTTP-200
  invalid-OHLC page rejected before commit), FMP 3, Massive 0; retries 0
- Replay runs: 0; performance metrics: 0

The first Twelve Data rate-limit response stopped the initial controlled run.
A later controlled resume continued from the first uncommitted AUDUSD M1
window without reacquiring its 337,532-bar committed prefix. That resume made
299 additional requests (298 successful) and stopped safely on its first
transport read timeout. No retry, fallback provider, paid-plan action, or
further provider request was made after either stop. A second checkpointed
resume made 27 requests and completed AUDUSD M15/M30/H1 before the first H4
page exposed an implementation defect: the dataset assumed a midnight H4
grid, while the already-recorded A10B3B sample showed H4 bars at
`03/07/11/15/19/23 UTC`. A later request proved that a fixed UTC phase was too
narrow. The final one-request diagnostic then identified a non-DST sequence of
`07:00Z`, `08:00Z`, `11:00Z`; the `08:00Z` key is `19:00` in the documented
`Australia/Sydney` exchange timezone and disproves the proposed fixed
exchange-local H4 grid. None of these responses was committed and no retry was
made. Without a deterministic provider-free H4 completeness contract, all
five Twelve Data H4 cells are historically ineligible for this dataset.
`historical-dataset-v0.2` was therefore **not sealed**, no cross-asset series
hash was accepted, and no cross-asset cell became replay-eligible.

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

The 36-cell proposal is therefore rebaselined to 31 cells while it remains
unsealed. This historical-only downgrade is recorded as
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

Deterministic regressions cover valid and invalid keys for every included
Twelve Data timeframe shape and equality between bar validation and
expected-key generation. SPX/DJI remain genuine date-keyed NYSE-calendar
series and are unaffected. No included cell remains `CONTRACT_UNPROVEN`.

Shared inclusive boundaries stay deterministic, every window advances, resume
starts at the persisted request boundary, and no candle is forced at
`2022-01-01T00:00:00Z`.

For OTC intraday data, Saturday is the sole asserted universal weekly closure.
Sunday rollover and any weekday provider closure are conservatively treated as
expected keys, so an absent observation becomes a recorded gap rather than an
invented closure. OTC D1 uses date keys with Saturday/Sunday closed. No missing
bar is interpolated, forward-filled, or synthesized.

SPX/DJI D1 expected dates use the official ICE/NYSE calendars for
[2022](https://www.nyse.com/publicdocs/ICE_NYSE_2022_Yearly_Trading_Calendar.pdf),
[2023](https://www.nyse.com/publicdocs/ICE_NYSE_2023_Yearly_Trading_Calendar.pdf),
and [2024](https://www.nyse.com/publicdocs/ICE_NYSE_2024_Yearly_Trading_Calendar.pdf).
Weekends and exchange holidays are closures. An early-close date remains an
expected D1 session because a daily OHLC bar still exists; intraday index
session policy remains unverified and unavailable to this dataset.

## Partial external state

| Series | Status | Committed bars | First key | Last key | Gap count | Series hash |
| --- | --- | ---: | --- | --- | --- | --- |
| AUDUSD M1 | COMPLETE | 1,110,988 | 2022-01-02T20:00:00Z | 2024-12-31T12:59:00Z | Not accepted | Not accepted |
| AUDUSD M5 | COMPLETE | 223,145 | 2022-01-02T20:00:00Z | 2024-12-31T12:55:00Z | Not accepted | Not accepted |
| AUDUSD M15 | COMPLETE | 74,506 | 2022-01-02T20:00:00Z | 2024-12-31T12:45:00Z | Not accepted | Not accepted |
| AUDUSD M30 | COMPLETE | 37,277 | 2022-01-02T20:00:00Z | 2024-12-31T12:30:00Z | Not accepted | Not accepted |
| AUDUSD H1 | COMPLETE | 18,653 | 2022-01-02T20:00:00Z | 2024-12-31T12:00:00Z | Not accepted | Not accepted |
| AUDUSD D1 | COMPLETE | 803 | 2022-01-03 | 2024-12-31 | Not accepted | Not accepted |
| DJI D1 | COMPLETE | 753 | 2022-01-03 | 2024-12-31 | Not accepted | Not accepted |
| EURUSD M1 | COMPLETE | 1,104,182 | 2022-01-02T20:00:00Z | 2024-12-31T12:59:00Z | Not accepted | Not accepted |
| EURUSD M5 | COMPLETE | 222,204 | 2022-01-02T20:00:00Z | 2024-12-31T12:55:00Z | Not accepted | Not accepted |
| EURUSD M15 | COMPLETE | 74,191 | 2022-01-02T20:00:00Z | 2024-12-31T12:45:00Z | Not accepted | Not accepted |
| EURUSD M30 | COMPLETE | 37,133 | 2022-01-02T20:00:00Z | 2024-12-31T12:30:00Z | Not accepted | Not accepted |
| EURUSD H1 | COMPLETE | 18,588 | 2022-01-02T20:00:00Z | 2024-12-31T12:00:00Z | Not accepted | Not accepted |
| EURUSD D1 | COMPLETE | 782 | 2022-01-03 | 2024-12-31 | Not accepted | Not accepted |
| GBPUSD M1 | COMPLETE | 1,104,864 | 2022-01-02T20:00:00Z | 2024-12-31T12:59:00Z | Not accepted | Not accepted |
| GBPUSD M5 | IN_PROGRESS | 42,856 | 2022-01-02T20:00:00Z | 2022-07-28T07:00:00Z | Not accepted | Not accepted |
| AUDUSD H4 | EXCLUDED attempt artifact | 0 | — | — | Not accepted | Not accepted |
| Remaining 16 eligible cells | NOT_STARTED | 0 | — | — | — | — |

The 4,070,925 committed bars remain external, resumable, and unsealed. GBPUSD
M5 resumes from its first uncommitted window at `2022-07-28T07:00:00Z`. The
latest controlled run retried only that exact uncommitted page after HTTP 429
responses, using 60/120/240-second cooldowns. The provider remained
rate-limited on all four attempts and supplied no safely usable short
`Retry-After`, so the bounded run stopped without changing the checkpoint.
The acquisition boundary now retries only transient transport/rate-limit
failures; auth, entitlement, metadata, parsing and validation failures still
stop immediately. The H4
checkpoint remains at its first uncommitted window beginning
`2022-01-01T00:00:00Z`; it is preserved as an excluded artifact and cannot
enter acquisition, verification, sealing, or replay eligibility. The exact
known unsealed 36-cell snapshot was migrated to the 31-cell proposal without
reading or mutating that H4 checkpoint. Completed observations will not be
reacquired. Checkpoints were advanced only after validated bytes were flushed
and fsynced. Although 14 acquisitions are complete, not all 31 cells are
complete, so no series
hash or gap evidence was accepted;
provider-free whole-series verification and the two independent composite
verification passes did not run. Partial bytes are not evidence of replay
eligibility.

The accepted `historical-dataset-v0.1` was reverified before acquisition and
still matches
`ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`.
Its bytes were neither copied nor modified. The proposed composite hash is
absent because a hash is created only after all 31 required cross-asset series
pass provider-free verification.

## Live-runtime non-regression

Historical eligibility is isolated from the accepted runtime capability
catalog. Live H4 for EURUSD/GBPUSD/USDJPY/AUDUSD/XAUUSD, plus XAUUSD D1,
XAGUSD runtime OHLC timeframes, and NDX runtime OHLC timeframes remain
available exactly as before. Historical exclusion does not
filter runtime routing, Analysis, Signal AI, Scanner, Chart Review, or frontend
market/timeframe options. A focused regression freezes that separation.

A10B3A and A10B3B remain `DONE / MERGED`. A10B3C is
`BLOCKED / PARTIAL MATERIALIZATION`; A10 remains `ACTIVE / NOT COMPLETE`.
Protected research and holdout artifacts remain untouched.
