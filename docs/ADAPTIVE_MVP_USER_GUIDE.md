# Gold Monitor — profiles and risk settings

Open **Gold Monitor → Auto Trading**. Nothing here starts trading by itself: mode is DISABLED,
automatic entry is off, and Demo still needs a native session started from VSignal.app.

**Read first:** no strategy passed the 2026 research gates, and the existing SL 4 / TP 6 default lost
money after costs in 2022-25 and 2026. Profiles reduce risk; they are not proven to profit.
Recommended: keep automatic entries off; use SIMULATED to observe.

| Control | What it does |
|---|---|
| Profil strategi | CUSTOM = every field below. CONSERVATIVE / BALANCED fix some fields and show their effective values; your CUSTOM values stay saved |
| Ukuran lot | MANUAL, AUTO_COMPOUND (balance/100000) as before; RISK_PCT = % of day-open equity / stop loss, commission included, rounded down, cut to any approval cap, refused below the broker minimum |
| Aturan keluar | MANUAL distances, or DYNAMIC: stop is the larger of 1.5 x ATR(14) (simple, closed broker candles of that timeframe) and 2 x the current spread; target is 2 x the stop; refused without 15 consecutive closed candles; not validated |
| Entri ulang (checked again when the order is reserved, so M15 and H1 cannot both use the same room) | LIMITED (count, as before); RISK_LIMITED (max 3 stops, lot never above the stopped lot, loss + new risk <= half the strictest daily loss limit: yours or, on Demo, the owner policy's; refused if the owner limit cannot be read); OFF |
| Satuan batas harian | Percent of day-open equity, or USD |
| Pengaturan trading → M15 / H1 | Side, exit, distances, lot, entries/day, spread per timeframe; each field either follows Umum (shown) or has its own value. A timeframe cap never widens the account cap |
| Batas risiko efektif | What applies now, what is left today, lot per side and the reason an entry would be blocked, with what to do. Same rule the order meets. In MT5_DEMO each figure is the stricter of your form and the owner policy, and "Dibatasi kebijakan pemilik" names the ones the policy decides |

| | CONSERVATIVE | BALANCED |
|---|---|---|
| Risk/entry | 0.25% | 0.5% |
| Entries/day, positions | 1, 1 | 2, 1 |
| Re-entry | OFF | RISK_LIMITED |
| Daily loss / profit | 1% / 1.5% | 2% / 3% |
| M15 SL/TP, H1 SL/TP | 8/12, 16/24 | same |

A stricter saved limit wins over a preset; the owner policy, session grant, broker rules and kill switch
win over everything. At 0.25% a 10,000 USD account is the practical minimum for the M15 stop
(0.01 lot loses about 8 USD).

Not offered because not validated: regime and news filters, MTF/breakout/pullback entries,
break-even, trailing, shorter time exits. The 24 h close stays.

**Shadow results** are separate and not on this page: see `ADAPTIVE_SHADOW_AND_RESEARCH_PLAN.md`.

**Rollback:** an older build cannot read the new settings row and falls back to its own defaults
(mode DISABLED); re-save your settings after a downgrade.
