# A10B3C Cross-Asset Dataset v0.2 Attempt

**Status: BLOCKED / PARTIAL MATERIALIZATION.**

- Starting main SHA: `ec801d7bcb6e26b85c005a1ca6b05010a36abe5f`
- Evaluation window: `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)`
- Logical external component root: `a10/historical-dataset-v0.2-cross-assets`
- Session policy: `a10-cross-asset-session-policy-v0.1`
- Preflight evidence: `A10B3B`
- Controlled acquisition: Twelve Data 423 requests (419 checkpointed
  successes, one HTTP 429 boundary, one transport read timeout, and two
  HTTP-200 H4 responses rejected before commit by the dataset grid validator),
  FMP 0, Massive 0; retries 0
- Replay runs: 0; performance metrics: 0

The first Twelve Data rate-limit response stopped the initial controlled run.
A later controlled resume continued from the first uncommitted AUDUSD M1
window without reacquiring its 337,532-bar committed prefix. That resume made
299 additional requests (298 successful) and stopped safely on its first
transport read timeout. No retry, fallback provider, paid-plan action, or
further provider request was made after either stop. A second checkpointed
resume made 27 requests and completed AUDUSD M15/M30/H1 before the first H4
page exposed an implementation defect: the dataset assumed a midnight H4
grid, while the already-recorded A10B3B evidence proves Twelve Data H4 bars at
`03/07/11/15/19/23 UTC`. A later single-request resume proved that a fixed UTC
phase was still too narrow: Twelve Data anchors Forex H4 to its documented
`Australia/Sydney` exchange timezone, so the displayed UTC phase changes with
Sydney DST. Neither response was committed, no retry was made, and the final
minimal fix validates the same `02/06/10/14/18/22` Sydney-local grid across
both UTC phases before any future acquisition.
`historical-dataset-v0.2` was therefore **not sealed**, no cross-asset series
hash was accepted, and no cross-asset cell became replay-eligible.

The subsequent provider-contract hardening pass was wholly offline: provider
requests, new bars and checkpoint mutations were all zero. It proved the grid
over the full 2022–2024 domain before any further acquisition. The four Forex
pairs and XAUUSD now have separate canonical-instrument timezone entries even
though both resolve to `Australia/Sydney`; XAUUSD is independently supported
by Twelve Data's [Commodity exchange specification](https://twelvedata.com/exchanges/commodity?group=core),
which identifies `XAU/USD` as the Gold Spot / US Dollar Commodity Aggregate
and states that exchange timezone. The accepted January XAUUSD H4 preflight
sample establishes its `02/06/10/14/18/22` exchange-local anchor. XAUUSD H4
is therefore proven independently rather than inheriting a Forex assumption.

## Frozen subset

| Provider | Instruments | Included timeframes | Cells |
| --- | --- | --- | ---: |
| Twelve Data | EURUSD/GBPUSD/USDJPY/AUDUSD | M1/M5/M15/M30/H1/H4/D1 | 28 |
| Twelve Data | XAUUSD | M1/M5/M15/M30/H1/H4 | 6 |
| FMP | SPX/DJI | D1 | 2 |
| **Total** |  |  | **36** |

Explicitly excluded from this dataset version: XAUUSD D1; every XAGUSD and
NDX timeframe; WTIUSD; BRENTUSD; DAX40. No Massive endpoint, ETF, future,
CFD, proxy, alternate vendor, or synthetic/aggregated candle is used.

## Session policy

Twelve Data requests pin intraday output to UTC and preserve D1 as a genuine
date key. The provider documents explicit `start_date`/`end_date` range
selection and a 5,000-observation maximum. A10B3C uses inclusive, bounded,
timeframe-aligned windows with one exact shared boundary; only an identical
boundary is deduplicated and conflicting OHLC fails closed. Sources:
[historical range semantics](https://support.twelvedata.com/en/articles/5214728-getting-historical-data)
and [timezone semantics](https://support.twelvedata.com/en/articles/5745849-timezones).
The latter documents `Australia/Sydney` as Forex's exchange timezone; H4 grid
validation therefore uses exchange-local wall time and preserves its genuine
DST-dependent UTC phase rather than forcing one synthetic UTC anchor.
`timezone=UTC` controls the displayed intraday datetime and request-bound
location; it does not redefine the provider's exchange-local bucket anchor.
When response metadata supplies `exchange_timezone`, acquisition now requires
the independently evidenced value.

| Series | Exact timestamp contract |
| --- | --- |
| EURUSD/GBPUSD/USDJPY/AUDUSD M1/M5/M15/M30/H1 | `Australia/Sydney` exchange-local buckets anchored at local midnight; because Sydney offsets are whole hours, returned UTC keys remain on the corresponding UTC minute/hour grid. |
| EURUSD/GBPUSD/USDJPY/AUDUSD H4 | Exchange-local opens at `02/06/10/14/18/22`; UTC phases are `03/07/11/15/19/23` during AEDT and `00/04/08/12/16/20` during AEST. |
| EURUSD/GBPUSD/USDJPY/AUDUSD D1 | Genuine ISO session dates; no invented UTC timestamp. Twelve Data ignores the intraday timezone parameter for `1day`. |
| XAUUSD M1/M5/M15/M30/H1 | XAU/USD Commodity Aggregate, independently resolved to `Australia/Sydney`; same interval-aligned local bucket rule, returned as UTC. |
| XAUUSD H4 | Independently evidenced XAU exchange timezone plus accepted January sample: local `02/06/10/14/18/22`, with the same genuine DST-dependent UTC phases. |
| XAUUSD D1 | Excluded from A10B3C; no historical contract is claimed. |

Deterministic regressions cover January and July in 2022, 2023 and 2024;
both April/October Sydney DST changes in each year; year boundaries; valid and
invalid keys for all seven included Twelve Data timeframe shapes; and equality
between bar validation and expected-key generation. SPX/DJI remain genuine
date-keyed NYSE-calendar series and are unaffected. No included cell remains
`CONTRACT_UNPROVEN`.

The window audit also separated request bounds from candle keys. A bounded
request may begin at the frozen evaluation boundary even when that instant is
not an H4 open. The final intraday request now ends one second before the
exclusive evaluation end rather than at `window_end - interval`, preventing a
DST-shifted final H4 open from being omitted. Shared inclusive boundaries stay
deterministic, every window advances, resume starts at the persisted request
boundary, and no candle is forced at `2022-01-01T00:00:00Z`.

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
| AUDUSD H4 | IN_PROGRESS | 0 | — | — | Not accepted | Not accepted |
| Remaining 30 cells | NOT_STARTED | 0 | — | — | — | — |

The 1,464,569 committed bars remain external, resumable, and unsealed. The H4
checkpoint remains at its first uncommitted window beginning
`2022-01-01T00:00:00Z`; completed M1/M5/M15/M30/H1 observations will not be
reacquired. Checkpoints were advanced only after validated bytes were flushed
and fsynced. Although five acquisitions are complete, not all 36
cells are complete, so no series hash or gap evidence was accepted;
provider-free whole-series verification and the two independent composite
verification passes did not run. Partial bytes are not evidence of replay
eligibility.

The accepted `historical-dataset-v0.1` was reverified before acquisition and
still matches
`ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`.
Its bytes were neither copied nor modified. The proposed composite hash is
absent because a hash is created only after all 36 required cross-asset series
pass provider-free verification.

## Live-runtime non-regression

Historical eligibility is isolated from the accepted runtime capability
catalog. XAUUSD D1, XAGUSD runtime OHLC timeframes, and NDX runtime OHLC
timeframes remain available exactly as before. Historical exclusion does not
filter runtime routing, Analysis, Signal AI, Scanner, Chart Review, or frontend
market/timeframe options. A focused regression freezes that separation.

A10B3A and A10B3B remain `DONE / MERGED`. A10B3C is
`BLOCKED / PARTIAL MATERIALIZATION`; A10 remains `ACTIVE / NOT COMPLETE`.
Protected research and holdout artifacts remain untouched.
