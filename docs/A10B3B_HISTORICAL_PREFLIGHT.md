# A10B3B Historical Capability Preflight

**Status: IMPLEMENTED / LIVE PREFLIGHT COMPLETE / REVIEW PENDING.**

- Starting main SHA: `30ea5c697023cc50634a4518c222b28c72a1f62c`
- Live pass completed: `2026-09-26T15:53:48Z`
- Execution: one sequential pass, no retries, no pagination
- Requests: Twelve Data 34, Massive 1, FMP 2; total 37
- Provider stop: Massive stopped after its first request returned an entitlement
  boundary. The remaining 14 Massive cells were not requested.
- Provider calls, response bodies, URLs, auth headers, credentials, and price
  values are not stored here.

This evidence proves only that a provider can or cannot return a small genuine
OHLC sample in the requested old window. It is not a dataset, range-completeness
proof, session-completeness proof, manifest, replay, or performance result.

## Frozen request plan and historical-access evidence

The immutable plan contains exactly 51 cells: Twelve Data 34, Massive 15, and
FMP 2. Every successful row passed canonical identity, exact timeframe/date
shape, ascending unique keys, finite Decimal OHLC, OHLC relations, and requested
window checks. `First key` and `last key` are metadata only.

| Provider | Instrument | TF | Access result | Rows | First key | Last key |
| --- | --- | --- | --- | ---: | --- | --- |
| Twelve Data | EURUSD | M1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:04:00Z |
| Twelve Data | EURUSD | M5 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:20:00Z |
| Twelve Data | EURUSD | M15 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T11:00:00Z |
| Twelve Data | EURUSD | M30 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T12:00:00Z |
| Twelve Data | EURUSD | H1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T14:00:00Z |
| Twelve Data | EURUSD | H4 | OLD_WINDOW_AVAILABLE | 4 | 2022-01-04T11:00:00Z | 2022-01-04T23:00:00Z |
| Twelve Data | EURUSD | D1 | OLD_WINDOW_AVAILABLE | 4 | 2022-01-05 | 2022-01-10 |
| Twelve Data | GBPUSD | M1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:04:00Z |
| Twelve Data | GBPUSD | M5 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:20:00Z |
| Twelve Data | GBPUSD | M15 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T11:00:00Z |
| Twelve Data | GBPUSD | M30 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T12:00:00Z |
| Twelve Data | GBPUSD | H1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T14:00:00Z |
| Twelve Data | GBPUSD | H4 | OLD_WINDOW_AVAILABLE | 4 | 2022-01-04T11:00:00Z | 2022-01-04T23:00:00Z |
| Twelve Data | GBPUSD | D1 | OLD_WINDOW_AVAILABLE | 4 | 2022-01-05 | 2022-01-10 |
| Twelve Data | USDJPY | M1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:04:00Z |
| Twelve Data | USDJPY | M5 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:20:00Z |
| Twelve Data | USDJPY | M15 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T11:00:00Z |
| Twelve Data | USDJPY | M30 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T12:00:00Z |
| Twelve Data | USDJPY | H1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T14:00:00Z |
| Twelve Data | USDJPY | H4 | OLD_WINDOW_AVAILABLE | 4 | 2022-01-04T11:00:00Z | 2022-01-04T23:00:00Z |
| Twelve Data | USDJPY | D1 | OLD_WINDOW_AVAILABLE | 4 | 2022-01-05 | 2022-01-10 |
| Twelve Data | AUDUSD | M1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:04:00Z |
| Twelve Data | AUDUSD | M5 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:20:00Z |
| Twelve Data | AUDUSD | M15 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T11:00:00Z |
| Twelve Data | AUDUSD | M30 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T12:00:00Z |
| Twelve Data | AUDUSD | H1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T14:00:00Z |
| Twelve Data | AUDUSD | H4 | OLD_WINDOW_AVAILABLE | 4 | 2022-01-04T11:00:00Z | 2022-01-04T23:00:00Z |
| Twelve Data | AUDUSD | D1 | OLD_WINDOW_AVAILABLE | 4 | 2022-01-05 | 2022-01-10 |
| Twelve Data | XAUUSD | M1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:04:00Z |
| Twelve Data | XAUUSD | M5 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T10:20:00Z |
| Twelve Data | XAUUSD | M15 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T11:00:00Z |
| Twelve Data | XAUUSD | M30 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T12:00:00Z |
| Twelve Data | XAUUSD | H1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04T10:00:00Z | 2022-01-04T14:00:00Z |
| Twelve Data | XAUUSD | H4 | OLD_WINDOW_AVAILABLE | 4 | 2022-01-04T11:00:00Z | 2022-01-04T23:00:00Z |
| Massive | XAUUSD | D1 | BLOCKED_ENTITLEMENT | 0 | — | — |
| Massive | XAGUSD | M1 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | XAGUSD | M5 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | XAGUSD | M15 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | XAGUSD | M30 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | XAGUSD | H1 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | XAGUSD | H4 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | XAGUSD | D1 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | NDX | M1 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | NDX | M5 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | NDX | M15 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | NDX | M30 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | NDX | H1 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | NDX | H4 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| Massive | NDX | D1 | UNTESTED_DUE_PROVIDER_STOP | 0 | — | — |
| FMP | SPX | D1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04 | 2022-01-10 |
| FMP | DJI | D1 | OLD_WINDOW_AVAILABLE | 5 | 2022-01-04 | 2022-01-10 |

## Pagination feasibility

| Provider | Contract conclusion | Future bounded strategy | Remaining risk |
| --- | --- | --- | --- |
| Twelve Data | Explicit `start_date`/`end_date`, ascending order, and a documented 5,000-point maximum are available. | Advance deterministic timeframe-aligned date windows, verify every key, and deduplicate shared boundaries. | Inclusive-boundary behavior and complete range/session coverage must be sealed in A10B3C. |
| Massive | Explicit path date bounds, ascending sort, a 50,000 base-aggregate maximum, and `next_url` pagination are documented. | Use bounded date windows or validated `next_url`, with exact-key deduplication. | Current free entitlement blocks the 2022 XAU probe; XAG/NDX were not requested after the mandatory stop. |
| FMP | Explicit `from`/`to` bounds reached 2022; official guidance supports bounded date ranges and at most five-year windows. | Use non-overlapping date windows, normalize the documented newest-first response, and deduplicate boundary dates. | Full A10-range completeness and cash-index session dates remain unsealed. |

No pagination request was made in A10B3B.

## Session/calendar status

No authoritative historical calendar dependency exists in the repository.
The A10B3A classifier therefore remains fail-closed:

- FX and spot metals still need an accepted provider-specific weekly
  close/reopen, daily rollover, holiday, and exceptional-closure contract.
- US cash indices still need an accepted exchange timezone/DST, holiday,
  early-close, and expected-session-date contract.
- An old-window bar does not resolve any of these requirements and does not
  prove complete expected-session coverage.

## Replay eligibility

| Instruments | Historical eligibility after A10B3B | Reason |
| --- | --- | --- |
| BTCUSDT/ETHUSDT/BNBUSDT/SOLUSDT | ELIGIBLE, all seven timeframes | Accepted immutable `historical-dataset-v0.1` only |
| EURUSD/GBPUSD/USDJPY/AUDUSD | PARTIAL, all seven cells remain candidates | Old-window samples passed; full range, session verification, gaps, sealing, manifest, and hash remain absent |
| XAUUSD | PARTIAL; M1/M5/M15/M30/H1/H4 remain candidates; D1 blocked | Twelve Data intraday samples passed; Massive D1 hit an entitlement boundary; sealing requirements remain absent |
| XAGUSD | PARTIAL; all seven cells unresolved | Not requested after the Massive provider stop |
| NDX | PARTIAL; all seven cells unresolved | Not requested after the Massive provider stop |
| SPX/DJI | PARTIAL; D1 remains a candidate | FMP old-window samples passed; calendar/completeness/sealing remain absent |
| WTIUSD/BRENTUSD/DAX40 | UNSUPPORTED | Not probed; accepted A10B3A classification is unchanged |

No cross-asset was promoted to `ELIGIBLE`. `historical-dataset-v0.2` remains
proposed and not materialized. Dataset materializations, replay runs, and
performance metrics are all zero. The accepted crypto dataset/version/hash and
protected research/holdout artifacts were untouched. A10 remains
**ACTIVE / NOT COMPLETE**.
