## Conclusions

**No strategy passed the frozen gates. None is promoted; the existing canonical signal and
settings remain the fallback.**

- **Existing default (SL 4 / TP 6) loses after costs on both timeframes in both the 2022-25 and the
  2026 aggregate.** Costs of roughly 0.6 USD/oz consume about 15% of a 4 USD stop. In 2026 its median trade lasts 6-7 minutes.
  Both 24 Nov Demo trades show the same thing (stopped in 62 s and 156 s).
- **Selected for M15 (`MTF+BREAKOUT`, 3 ATR / 2R): rejected.** It was not eligible before the
  holdout (2022-24 negative, negative at 2x costs) and walk-forward selection is negative overall.
- **Selected for H1 (`MTF+BREAKOUT`, SL 16 / TP 24): rejected, closest lead.** Holdout win rate and
  expectancy beat the baseline and both sides were positive, but holdout PF is 1.25 (< 1.3) and the
  pooled out-of-sample interval includes zero. It may only be followed as offline/shadow research.
- **Rejected with reasons:** break-even and trailing (small or negative change; the Demo EA also
  cannot modify a stop); 4 h / 8 h / 24 h time exits (worse on both); re-entry modes (no
  material difference, so they are risk controls only); volatility, daily-trend, session and
  release-clock filters (did not produce an eligible M15 strategy, and no H1 winner after the gates).
- **News:** no point-in-time event archive exists locally. A real high-impact-news filter is not
  validated and not built.
- **Multiple testing:** 240 configurations were compared. In-sample ranks are optimistic; only the
  walk-forward and holdout columns are evidence.
- **Assumptions to settle with broker evidence:** swap (0.30 USD/oz/night assumed), slippage (0.20
  entry and 0.12 stop were frozen; the two Demo entries both lost 0.31, so the 2x case with 0.40 is
  the more realistic one, and both baseline and candidates look worse there), spread stored by MT5 per
  minute (not per tick). Positions blocked on a 10,000 USD account at 0.5% risk when one minimum lot
  exceeds the risk are listed as `MIN_LOT`.
- The portfolio run uses the same one-look 2026 data; it is descriptive, not a gate.

## Demo evidence (24 Nov 2026, Phase 4B-2 session, 90 min)

| | Trade 1 | Trade 2 |
|---|---|---|
| Decision bar close -> intent -> broker fill (UTC) | 08:00:00 -> 08:00:03.7 -> 08:00:11 | 08:15:00 -> 08:15:03.6 -> 08:15:06 |
| Planned / filled SELL | 3619.87 / 3619.56 (0.31 adverse) | 3620.44 / 3620.13 (0.31 adverse) |
| Stop / exit | 3623.87 / 3624.06 (0.19 adverse) | 3624.44 / 3624.48 (0.04 adverse) |
| Hold | 62 s | 156 s |
| Gross / fees / net (0.01 lot) | -4.50 / 0.10 / -4.60 | -4.35 / 0.10 / -4.45 |

Broker matching took 37 ms and 23 ms; latency is dominated by the 3 s bar-close capture plus command
polling. Four later SELL decisions were correctly refused by the re-entry limit, the deadline ended
the session at 09:15:50 with kill ON, mode DISABLED and nothing open. n = 2 (plus three Phase 3
closes: two TP, one transport smoke) is far too small for any performance claim.

## Preset recommendation

Conservative and Balanced are **risk-reduction presets, not validated strategies**. They use the
wider pre-registered distances (M15 8/12, H1 16/24), which cut the cost per unit of risk: the summary
table in the app shows their 2022-25 figures beside the baseline. They remain negative or near zero on
M15. The evidence supports keeping automatic entries off and using presets in SIMULATED/shadow only.
