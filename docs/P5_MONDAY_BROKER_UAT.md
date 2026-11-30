# P5 Monday broker-data acceptance — read only

This is separate from Windows Smart Alerts and from any send-capable build.
Keep `VSIGNAL_CROSS_ASSET_SOURCE=VENDOR` until every intended MT5 request passes
with broker-reviewed evidence. The approved isolated Demo reference terminal is
`****707` on `EGlobalTrade-Demo`; do not use a trading terminal or place orders.

## Current raw observation, not approval

The terminal exported 121 closed bars for each of EURUSD and XAUUSD on M1,
M5, M15, M30, H1 and H4. Last bars were from Friday, 27 November 2026. No
genuinely validated MT5 Analysis, Signal AI or Scanner result is yet claimed.
No other market is mapped. D1 is unavailable until its broker daily-session
calendar is proven; raw intraday pages do not establish D1 coverage.

Observed EURUSD product fields: `Euro vs US Dollar`, EUR/USD, contract size
100000, tick size 0.00001, 5 digits, calculation mode 0, BID. Observed XAUUSD
fields: `Gold vs US Dollar`, USD/USD, contract size 100, tick size 0.001, 3
digits, calculation mode 4, BID. The XAUUSD `GOLD_CFD` identity needs the
broker's actual contract specification; its USD/USD metadata must not be
silently interpreted as spot FX.

## Evidence required from broker owner or IT

1. Exact account/server and both symbols' MT5 **Specification** pages or
   authoritative broker contract documents: description, product class,
   currency fields, contract size, tick size, digits, calculation mode and
   BID/ASK quote basis. Include data-use and managed website display rights.
2. Historical server-clock UTC offsets with the **UTC instant of each DST
   transition** over the history requested, plus the current offset. A current
   offset applied to older candles is not evidence. Ambiguous repeated hours
   must remain unavailable.
3. Exact trading and quote sessions for each symbol, their effective dates,
   and any holiday or early-close exceptions affecting the bars. Explain each
   apparent missing in-session interval; scheduled closures must be supported
   by the effective broker schedule.
4. Record document URLs or copies, reviewer, review date, exact account and
   validity bounds. Use a distinct 8–80 character evidence ID for each product,
   clock and session proof. Do not copy another broker's schedule.

## Operator sequence after actual market reopen

Keep the reference terminal connected, its EA read only, and Algo Trading off.
Run `launcher/windows/review_broker.py` against the isolated `MQL5/Files`
directory for EURUSD and XAUUSD on each intended timeframe; this reports raw
facts with `approved=false`. Fill
`launcher/windows/broker-evidence.example.json` and copy the reviewed fields
into a separate `settings.review.json`: exact canonical-to-broker symbols,
product fields, historical clock transition list and exact trade/quote session
strings with bounded validity. Set the isolated terminal path, Files path,
login, server and persistent cache path. Keep the existing service token.

Run `launcher/windows/validate_config.py settings.review.json
--live-reference --market EURUSD --market XAUUSD --timeframe M1
--timeframe M5 --timeframe M15 --timeframe M30 --timeframe H1
--timeframe H4` while pages are fresh. A failed pair exits 3 and remains
unavailable. Check D1 and any unmapped market as unavailable. Only after the
reviewed pairs pass may IT explicitly switch `MT5_REFERENCE` using the
stop/configure/start gate in `P5_WINDOWS_INSTALL.md`, then request genuine
Analysis, Signal AI and Scanner results for those same pairs. Record response
IDs, source, bar range, timeframes and refusal reasons. Do not infer coverage
from page presence or force a market observation.

## 30 Nov 2026 run result

Market open and fresh pages were observed; genuine validation refused every
pair because no reviewed evidence ID exists, and validated coverage is none.
Two tooling defects found on the genuine history were fixed. Full ranges,
refusal reasons, the XAUUSD Thanksgiving early-close finding and the exact
evidence request are in `P5_ACCEPTANCE_MATRIX.md`.
