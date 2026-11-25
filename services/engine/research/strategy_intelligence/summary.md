## Verdict: NO_CANDIDATE_PASSED

| Family | Configurations | Eligible | Verdict |
|---|---|---|---|
| A Session structure (opening ranges, failed breaks, Asia range, LBMA fixes) | 24 | 0 | REJECTED; all 24 negative after costs |
| B US-dollar drivers (basket proxy, USDJPY) | 24 | 0 | REJECTED; all 24 negative; data ends 2024 |
| C Regime-dependent breakout / fade | 24 | 0 | REJECTED; 2 of 24 slightly positive, none in both development and validation |
| D D1/W1 trend | 12 | 0 | REJECTED; too few trades, and no better than being long gold |
| E Dated event studies | 0 | - | BLOCKED_BY_DATA |
| X Execution methods (measurement only) | 24 | not applicable | no method repairs the vehicle |

108 configurations, all reported below (v1.1 tables; v1 raw results kept). **No candidate is frozen, no shadow window is opened, and nothing
changes in production, the installed collector or the two installed shadow candidates.** 2026 bars were never
loaded for strategy results. 2022-2025 had already been used by the 240 earlier configurations, so even a pass
would have been a research lead only.

## What the research says

1. **Costs.** Spread is 0.20-0.25 USD for most of the day, but the 2026 ticks show a median of 1.2-1.5 USD
   around the daily break and reopening (20-23 UTC; the exact hour moves with US daylight saving). The existing 0.50 cap already refuses
   most of it. Both Demo entries slipped 0.31 (n = 2).
2. **Speed is not the main problem.** At bar closes the bid moves a median 0.30 (M15) to 0.44 (H1) USD within
   6 s, in either direction; that is variance in the fill. In 2022-25 the average signed move in the trade's
   favor one minute later is +0.007 USD on both: almost nothing to miss. Delays of 1-15 min do
   not help on either (differences are inside the noise).
3. **Limit entries select losers.** On M15 a limit 0.25 stops away filled 46% of decisions; by market, the filled ones made
   -0.29 R and the missed ones +0.12 R. Per decision it is +0.005 R against -0.068 R for market, but that is one of
   six limit cells, without its own gate, on a rejected rule, and -0.098 R per trade when run in sequence. On H1
   wider limits are worse than market.
4. **Tighter spread or deviation caps do not improve results.** Most entries already meet 0.30; a 0.20 cap is
   worse on M15.
5. **Session structure:** the best cell (New York 30-minute breakout) is -0.014 R and negative under every
   case with slippage. Fix reversals are near zero before costs and negative after.
6. **Dollar lead-lag:** the only past-eligible cell was -0.32 R in its second out-of-sample half, and loses to
   the always-BUY control (-0.20 against +0.07 R).
7. **Regimes:** gating by efficiency or volatility moves expectancy by a few hundredths of R, inconsistently
   between development and 2025. Out of sample -0.04 R against +0.14 R for the always-BUY control.
8. **D1/W1:** 11 of 12 cells are positive but rest on 20-125 trades. For the described configuration BUY earned
   +0.19 R and SELL lost -0.27 R, so the result is gold's rise. No cell qualified on past data in any half, and the
   family-wise p of the best is 0.96. There is no evidence it beats owning gold, and broker swap is unknown.

## Data defect found (affects accepted research too)

Server days **2 Oct 2023 - 26 Jan 2024** (83 consecutive trading days) hold **hourly bars with spread 0 in the M1
file** (1,902 rows). Other months of 2022-2026 are clean. The v1 run included them; `amendment_v1_1.json` removes
them and nothing else, was frozen (`e89d2f3`) before the rerun, and both runs are published. Both say
`NO_CANDIDATE_PASSED`.

The accepted Adaptive MVP used the same rows in its 2022-25 matrix and its 2023H2 and 2024H1 walk-forward halves. It is
**not** re-run here. Its 2026 holdout is clean and its verdict (no strategy passed) needs no change, but its 2022-25
figures are contaminated, in either direction: the H1 execution vehicle alone moves from +0.039 to +0.010 R when the rows
go. The H1 shadow candidate was chosen on those figures; it stays frozen and is judged on forward data only. The figures
shown in Kinerja (`app/adaptive_research.json`, 2022-25 columns) carry the same caveat; changing them is an owner decision.

## Data inventory

| Data | Coverage | State |
|---|---|---|
| Monex-Demo XAUUSD.m M1 bid + spread | May 2022 - Nov 2026 | used 2022-25 without the defect; 2026 exposed, spread column only |
| Server clock | New York + 7 h | verified against the sealed UTC reference in the Adaptive MVP (all months 2022-24) |
| Broker ticks (bid/ask, ms) | 18-20 Aug, 27-29 Oct, 10-16 Nov 2026 (partial) | **decoded for the first time**: zlib columns, read-only; 900,151 ticks |
| A10 sealed H1 EURUSD, GBPUSD, USDJPY | 2022 - Dec 2024 | series hashes match the sealed manifest; used in B |
| A10 AUDUSD, SPX/DJI D1, XAUUSD reference | 2022-24 | available, not needed |
| A10 crypto | - | not relevant to gold; its external holdout untouched |
| DXY, real yields (TIPS), futures curve, ETF flows | none | not evaluated; the USD basket is a proxy, not DXY |
| MT5 economic calendar cache | 60,000 events, 2007 - Jan 2019 | decodes, but zero overlap with gold; no vintage for revisions |
| News archive | none | not evaluated |
| Commission | 0.10 USD/oz round trip | measured on Demo deals |
| Slippage | 2 entries, 2 stops | measured, far too few |
| Swap | never observed; broker symbol file is encrypted and was left alone | assumed, stressed |

DST and sessions: London/New York times use the zone database (tested across the March change). M1 gives one
spread per minute, not the spread at each instant.

## Risk and settings compatibility

Figures per family are under each family. *Unrestricted* removes the daily count, cooldown and re-entry rules;
*owner constrained* uses 2 entries a day, 1 position, 60 min TP cooldown, 1 re-entry, spread <= 0.30 and Demo-like
slippage (0.31 / 0.19); *24h exit only* replaces research time exits with the one the app supports.

| Control | Fit |
|---|---|
| M15 / H1 independent settings | A fits M15, B H1, C either. D has no D1 timeframe in the app |
| Exit | ATR distances exist only as DYNAMIC 1.5 ATR / 2R; A needs 4-6 h, C 72 h, D 10-30 day exits. Not supported today |
| Manual / Auto Compound / risk lot | works in principle; stops of 10-60 USD make 0.01 lot too large for small accounts (tables below) |
| Cash-risk limit, daily loss | one minimum lot of D can exceed 2% of a 5,000 USD account at the stop |
| Daily trades, concurrency, re-entry, cooldown | rarely bind for A (one signal a session); count for B and C |
| Completed-bar intent uniqueness | one decision per completed bar by construction |

Not simulated jointly: cash caps, the day's profit stop and M15/H1 sharing one account. With no passing
candidate, a joint run would add nothing. No gate, policy or setting was changed.

## Family E and other missing data

| Need | For | Source | Cost |
|---|---|---|---|
| Dated US releases with first-print values and consensus, 2022+ | event studies | BLS/BEA/Fed release schedules and ALFRED vintages (free; need a download approval). Consensus: a licensed archive | free for dates and vintages; paid for consensus (owner decision) |
| Daily 10-year real yield (DFII10), broad USD index | real-yield and USD hypotheses | FRED (free; next-day publication lag must be modelled) | free, download approval |
| Intraday DXY or USD futures, 2022+ | stronger B test | licensed vendor | paid |
| H1 FX 2025+ | extend B to 2025, any forward test | broker's own EURUSD.m etc. history in the default terminal (owner opens the charts) | free, owner action |
| Gold history before 2022 | D sample size (hundreds of trades) | broker history if offered, or a licensed vendor | owner decision |
| Broker swap long/short and triple-swap day | D, all overnight holds | MT5 contract specification, read by the owner | free |
| Several months of ticks | spread/slippage by session, limit fills | default terminal tick history, or record forward | free |
| Demo fills (100+) | slippage distribution | owner-run sessions, currently not authorized | - |

## Forward shadow

Not justified: no new candidate, control or window is prepared, and no code was added for one. The installed
H1 candidate and control keep collecting unchanged; their code digest is untouched (tested).

## Product

No UI change. Kinerja already shows the accepted `NO_STRATEGY_PASSED` research summary beside, and separate
from, simulated and Demo results; this run does not change that answer. The existing contract has no field for new
families, so none was invented. UI backlog items were not touched (not needed).

## Limits of this run

- v1.1 was frozen after the v1 outcome had been seen; only the data exclusion changed. `--verify` reproduces v1.1 byte for byte.
- Past-window selection used complete outcomes with a 24 h embargo.
- The p-values correct for the 84 A-D configurations, not for the 240 earlier ones on the same bars.
- For families with no eligible configuration the prereg describes one as information only; its figures are in-sample.
- B: gold signals stop after December 2024, so B has no 2025 check. Walk-forward halves 2023H2 and 2024H1 are shortened by the
  defect; warm-up restarts after it (regime medians need about two months of H1).
- D waits 9 h into the next server day to avoid the rollover spread; this choice was not varied.

## Test evidence

- `tests/strategy_intelligence`: 21 pass (parity with the frozen simulator, no lookahead, DST, limit and deviation fills, tick
  decoding, defect exclusion, family-wise p calibration, isolation from the app, broker and network).
- Full engine suite: 6,929 pass, 312 skipped, 3 fail. The same 3 fail on `origin/main` (roadmap item 15).
- Shadow collector: 4 pass; both installed candidates still load with their frozen digest. `ruff`: clean on the new code.
- Web tests not run: no web code changed.
