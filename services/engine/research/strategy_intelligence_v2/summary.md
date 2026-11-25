## Verdict: NO_CANDIDATE_PASSED

| Deliverable | State |
|---|---|
| V2A validation, quarantine, recovery, Adaptive correction, Kinerja notice | **complete** (engineering) |
| V2B official point-in-time yields and dollar; inventory | **complete for what is lawful and reachable** |
| V2C/V2D frozen research: M 24, F 8, 4 controls | **complete; every family REJECTED** (research) |
| V2E forward candidate | **not prepared: nothing qualifies** |
| Events, carry, longer history, positioning | `BLOCKED_BY_DATA`, see below |

**Why nothing passed.** Mainly **signal quality**: 23 of 24 macro cells are negative after costs (the other is
+0.005 R), none is positive in both development and 2025, and the procedure that picks on past data chose a trade in one half-year
only (23 trades, -0.46 R). The ablation does not show that fundamentals add value: against the D1 trend alone
(-0.035 and -0.030 R) the trend-confirmed macro cells range from -0.110 to +0.005 R, the differences are inside the noise, and out of
sample the past-only procedure is worse than both the D1 trend and always-BUY. Secondarily
**insufficient data**: 2.2 clean out-of-sample years, so conditional cells cannot reach 300 trades, and the two positive F
cells (85 and 90 trades) disagree across years and have family-wise p of 0.86 and 0.94. The +0.126 R fade cell was SELL
only and is -0.01 R on the recovered data. Execution cost is third: even at zero slippage the described M cell makes +0.02 R.
Nothing here was incompatible with the account rules; it simply had no edge.

## V2A. Data integrity

Validator: `quality.py` (order, duplicates, grid, OHLC, finiteness, spread, wrong timeframe, coverage, aggregation against an
independent H1). Original files are untouched and pinned by digest; cleaned sets live in `~/VSignal-data/strategy-intelligence-v2`.

- **Scope.** 2023 has 64 and 2024 has 19 wrong-timeframe days (1,902 H1 rows, spread 0), plus 4 isolated zero-spread
  rows in 2024. 2022, 2025 and 2026 pass every rule.
- **Affected:** Adaptive MVP (2022-25 matrix, 2023H2/2024H1 walk-forward, pooled figures, app summary), V1 first run (its
  v1.1 already excludes the 83 days). **Not affected:** Adaptive 2026 holdout, the installed shadow candidates (forward data
  only), A10-A13, phase 8, ML and R2 datasets (other sources). The shadow candidates were *chosen* on affected figures and
  remain frozen.
- **Recovery is possible for price, not for spread.** The sealed A10 vendor M1 covers all 83 days (112,040 minutes). On
  clean days it matches the broker bid within 0.03 USD (median, after a constant -0.10 offset); against the broker's own H1 bars
  inside the gap the median difference is 0.04 USD. The broker's spread there was never recorded, so it is **modelled**
  (p95 per hour of nearby days). The recovered set is therefore a labelled sensitivity; the **quarantined** set decides.
- **Segments restart** every indicator after the gap; positions open at the end of a segment are dropped.

## Method and limits

- Protocol, code, data manifests frozen in `62c5a00` before any V2 outcome; `--verify` reproduces it exactly.
- 2022-25 gold is exposed (now 380 selectable configurations since Adaptive); p-values correct for the 32 of V2 only. A pass would have been a lead only.
- 2026 was not loaded, except to repeat the already published holdout trades of the frozen Adaptive selection.
- Treasury yields have no archived vintage; treated as unrevised, and inputs one observation later were also tested.
- The H.10 broad index is read as printed in 240 weekly releases; today's revised history differs by 0.29 points (median) and up to 1.46,
  which is the lookahead this avoids. Publication lag 4-9 days.
- Not run, and why: FOMC-conditioned (about 8 events a year, 300 trades impossible), multi-timeframe technicals (no new
  information), D1/W1 (no longer history or swap), ML (two daily features and about 800 days), COT (unreliable publication dates).
- The shared M15/H1 budget and owner cash caps were not simulated jointly, since no candidate reached that step.

## V2B. Sources

| Source | Coverage / resolution | Publication, revision | Use and licence | Cost, size |
|---|---|---|---|---|
| US Treasury daily real and nominal yields, home.treasury.gov | 2021-25 daily, no gap over 4 days | after the close; occasional corrections without archive | used (real 10y); nominal acquired, not used; US government publication | free, 0.2 MB |
| Federal Reserve H.10 weekly releases, federalreserve.gov | Jun 2021 - Jan 2026, 240 releases | Monday 16:15 New York; as printed | used; site states public domain, cite the Board | free, 20 MB |
| Federal Reserve FOMC calendar | 2021-27 | scheduled; statement 14:00 New York | acquired, not used: too few events | free, 0.2 MB |
| CFTC COT disaggregated futures | 2021-25 weekly | Friday 15:30, with long 2023 and 2025 delays | acquired, not used: publication dates need a separate archive | free, 11 MB |
| FRED / ALFRED | all macro with vintages | vintages on ALFRED | **not used: FRED's terms prohibit use in connection with developing software or machine learning** (read 25 Nov 2026) | permission needed |
| BLS (CPI, NFP) | - | - | site refused automated access (403); not bypassed | owner download |
| BEA (PCE) schedule | upcoming releases | - | no historical archive found on that page | owner decision |
| Consensus forecasts, rate expectations, DXY | none local | - | licensed vendors | paid |
| Broker FX, longer gold, ticks, swap | only what is local | - | owner's terminal | free, owner action |
| Gold ETF flows, futures curve | none | - | licensed or restricted redistribution | paid or permission |

OTC tick volume in the broker files is the number of quotes, not traded volume; none was used.

## Consolidated owner actions (all optional; nothing waits on them)

1. In the **default** MT5: open XAUUSD.m, EURUSD.m, GBPUSD.m and USDJPY.m on M1 and scroll to the oldest data; re-request
   XAUUSD.m M1 for Oct 2023 - Jan 2024, then say when done. Note the oldest date offered.
2. Read the XAUUSD.m contract specification (swap long, swap short, triple-swap day) and send the three values.
3. Decide about macro data: ask the St. Louis Fed for permission, or download BLS release pages (CPI, NFP 2022-25) by hand.
4. Decide whether to buy consensus history, DXY or intraday FX. Not recommended before 1-3.
5. Approve or decline a collector for daily forward ticks (no installation was made).

## Product and forward

Kinerja shows one data notice under the historical panel; figures stay as first published and evidence classes stay separate. No
new control, page or claim. No forward candidate, control or window is created; the installed H1 candidate and
control, their digests, ledgers and schedule are untouched.

## Test evidence

- `tests/strategy_intelligence_v2`: 16 pass (each defect rule, quarantine split, recovery labels, publication time, stale refusal,
  no lookahead in prices or macro, fixed decision instants, isolation, shadow digests). V1 suite carried: 21 pass.
- Full engine suite: 6,945 pass, 312 skipped, 3 fail; the same 3 fail on `origin/main` (roadmap item 15).
- Web: lint (0 errors), typecheck, 865 unit tests and build pass. End-to-end tests run in CI only.
