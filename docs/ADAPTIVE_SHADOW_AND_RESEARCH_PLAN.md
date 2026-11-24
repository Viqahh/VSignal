# Shadow evaluation and next research

## Shadow framework
`services/engine/research/shadow/` evaluates **frozen** candidates on broker bars that did not exist when
they were frozen. It cannot import the application, a broker adapter or the network (tested), and it
places, proposes and authorizes nothing.

| Frozen id | Role | Forward from |
|---|---|---|
| `h1-mtf-breakout-fixtf-v1` | closest rejected H1 candidate | 2026-11-25 |
| `h1-canonical-baseline-v1` | control (SL 4 / TP 6) | 2026-11-25 |

- **Record:** every canonical signal as a trade (entry, exit, MFE/MAE, regime, spread, costs, entry delay,
  outcome) or a refusal with its reason. Trades are written only after their exit is known.
- **Integrity:** hash-chained append-only file per candidate in `~/VSignal-data/shadow`; changed code,
  definition, bar or line is refused. (Before a verdict the chain detects edits, not truncation of the newest lines; a verdict also detects truncation.)
- **Latency:** `entry_delay_s` is modelled from bars. `evaluation_lag_s` is when the batch ran, not
  execution speed. Real latency exists only in MT5_DEMO evidence.
- **Gates:** frozen in each file (100 trades, 180 days, PF 1.3, positive CI, better than control, ...).
  A pass asks for owner review; nothing promotes itself.
- **Stopping rule (enforced):** observation ends at the first instant both minimums hold (100th trade
  closed and 180 days), or 18 calendar months after `forward_from` (25 May 2028), whichever is first. The
  point comes from exits and the calendar, so running the judge late gives the same verdict. Nothing is
  judged earlier; `--report` shows observations only. At 18 months without the minimums the result is a
  terminal `FORWARD_FAIL`.
- **Matched control:** candidate and control are read over the same window; a trade still open at the stop
  is in neither sample. Both ledgers must match the bars through the stop, or the judge refuses.
- **Final verdict:** one sealed file (0444) plus the last chained ledger row, pinning both ledgers. It
  closes the ledger and is never recomputed. An altered, missing or truncated verdict is refused.
  Deleting every file of a candidate is still possible for the owner of the disk; keep a copy.
- **Two kinds of cost stress:** the verdict uses `stress_full_replay` (bars replayed under each cost
  case, delay included, so stops, targets and later trades can change). `--report` shows
  `cost_restatement_approximate_exp_r` (recorded trades re-priced; same entries and exits), which never
  decides anything.
- **Run** (manual; not scheduled, not deployed), from `services/engine`:
  `python -m research.shadow.run`, then `--report` or `--verify`.
- **Data:** the local MT5 terminal's history files, read only. Bars arrive when the terminal writes them.
- **New candidate:** add filters/geometry to a new simulator module, then `research.shadow.freeze ID`
  with a future `forward_from`. Never edit a frozen file.

H1 produced about 10 trades a month in 2026, so 100 trades takes roughly 10 months.

## Evidence classes (never merged)
HISTORICAL (research report, `app/adaptive_research.json`) · SHADOW_FORWARD (ledger above) ·
SIMULATED and MT5_DEMO (execution ledger, grouped by `account_mode` on the page).

## Functional readiness versus strategy validation

| | Status |
|---|---|
| Settings, presets, limits, gates, UI, offline pipeline | functionally ready, default off |
| Demo send path with the new settings | tested offline only; no live session used this build |
| Any strategy's profitability | **not validated**, M15 and H1 |
| Presets | reduce risk; unvalidated for profit |
| Break-even/trailing, regime/news filters | not offered |

## Next research, by priority
Rejected ideas stay rejected; none of these is another tuning pass over the same indicators.

1. **Execution cost first.** Cost was about 15% of the 4 USD stop. Measure spread and slippage by time
   of day from the terminal's own ticks; test waiting for spread, and limit entries with honest
   non-fill accounting. Data: local, free. Needs tick decoding.
2. **Shadow H1 candidate** to its frozen gates. No changes.
3. **Session structure** (London/New York open range, LBMA fix windows) as the *signal*, not as a
   filter on the trend rule. Pre-register on 2022-25; confirm forward only.
4. **Cross-market drivers** (US real yields, dollar index): new information, not new transforms of gold
   price. Needs a lawful point-in-time source; owner decision if paid.
5. **Event studies** with a vintage-dated calendar (release time, surprise). Needs an archive; owner
   decision if paid. Until then there is no news filter.
6. **Lower-frequency trend/carry** (D1-W1), where costs are small relative to stops; needs swap evidence.
7. **EA stop modification**, only if a managed-exit candidate first passes in shadow.

Multiple-testing budget: one pre-registered family at a time, at most 24 configurations, no reuse of 2026
for choosing.
