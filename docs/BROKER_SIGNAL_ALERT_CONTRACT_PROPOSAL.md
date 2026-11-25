# Proposed contract change — broker-first BUY/SELL observation alert

Status: **PROPOSED, awaiting owner approval. Disabled.** `BROKER_SIGNAL_ALERT_APPROVED = False` (`app/platform/alerts.py`)
refuses opting in, recording and handing over. Additive to `GOLD_BROKER_FIRST.md`; that document is unchanged.

| | Today (accepted) | Proposed |
|---|---|---|
| `BROKER_VERIFIED` BUY/SELL | monitors; "never alerts, reserves, trades" | may also record `BROKER_SIGNAL_OBSERVED` in the account's alert history |
| `SIGNAL_ELIGIBLE` | `VERIFIED` only | unchanged |
| `trade_eligible`, reservation, quote and execution gates, decision authority, owner policy | — | unchanged; none reads alerts |
| Handset sending | off | off; still needs its own gates and UAT |

Rules of `BROKER_SIGNAL_OBSERVED`
- **Source:** the cycle of the current completed candle and the stored `CrossAssetAnalysisService` decision, through the
  same read-only check an execution candidate meets (candle, direction, evidence nonce, approval, broker freshness).
  No approval to execute is needed or implied.
- **Label:** evidence `MONITORING_ONLY`; UI "Pengamatan BUY/SELL broker (pemantauan saja)" and "Pemantauan saja, bukan izin
  eksekusi"; stored `execution_authorized: false`.
- **Handset text:** `VSignal · PEMANTAUAN SAJA · XAUUSD.m M15 BUY teramati, bukan izin eksekusi · 05/01 10:16 WIB`
  (symbol comes from the approval, not from code).
- **Once** per VSignal account, server, symbol, timeframe and completed candle. An account has one connected broker
  account today; P2 must add the broker account to the key when that changes.
- **Expiry:** when the next candle completes, when monitoring stops, or after 30 minutes, whichever is first.
- **Opt-in:** off for everyone after approval too; follows the M15/H1 choice. NO_TRADE never raises it.

Approval wording: "I approve the additive contract in `BROKER_SIGNAL_ALERT_CONTRACT_PROPOSAL.md`: BROKER_VERIFIED BUY/SELL may
raise a monitoring-only alert. It authorizes no execution and no external sending." Then: one reviewed commit sets the
constant, updates the "never alerts" lines in `GOLD_BROKER_FIRST.md` and `local_gold.py`, and the runtime is refreshed separately.
If declined: leave the constant False; nothing else changes.
