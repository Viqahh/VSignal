# Phase 4B-2 — Controlled Demo Auto Trading (offline development)

Owner authorization: **offline development only.** No live Demo order, send-enabled EA,
live monitoring session, deployment or merge. Baseline `main` `0ef45005`.

## Gap assessment

DONE = already implemented and tested before this phase; reused unchanged.

| Requirement | Status | Evidence |
|---|---|---|
| Separate monitoring and Demo execution permissions | DONE | Monitoring: `ApprovedPolicy` per timeframe (`app/platform/workspace.py` `policy`); execution: `DemoApproval` + broker-first approval (`app/platform/demo_bridge.py`, `pipeline.broker_first_execution_approval`). Tests: `tests/platform/test_demo_bridge.py`, `test_readonly_full_book.py` |
| Start / Pause / Stop | DONE | `POST /exec/control` (`app/api/platform.py`); STOP forces `mode=DISABLED`. UI: Mulai / Jeda / Hentikan |
| Default execution OFF, kill ON | DONE | `ExecSettings.mode="DISABLED"`, `auto_execute=False` (`app/local_gold_exec.py`); launcher engages kill on every start |
| Owner-visible state OFF/READY/RUNNING/PAUSED/BLOCKED with reason | **NEW** | `execution_status()` + `execution.status` in the dashboard; pause recorded as display state `exec:paused` |
| Show Demo permission validity / expiry | **NEW** | `execution.authorization` (review id, `valid_until_utc`, current, max lot, server, symbol); no device or account binding exposed |
| Masked Demo account, connection | DONE | `execution.connected_account`, `connection`, `live_send` |
| No website route bypasses device/account authorization | DONE | `demo_ready` needs `DEMO_SEND_AUTHORIZED`, current `DemoApproval`, `agent_bound`, `MT5_LOCAL` and a valid terminal book |
| Owner can stop further submissions | DONE | Hentikan (STOP) and kill switch; `refuse` paths in `local_gold_exec.submit` |
| Owner can revoke the Demo **approval** from the app | **NEEDS OWNER DECISION** | Approval is operator-placed (`demo-execution-approval.json`, `VSIGNAL_EXECUTION_AUTHORIZATION`); see decisions below |
| XAUUSD.m, M15/H1, direction, max 2 positions | DONE | `ExecSettings.direction`, `auto_timeframes`, `max_concurrent` (≤2) |
| Lot = capital / 100000, broker step, minimum-lot refusal | DONE (sizing) / **NEW** (preview) | `auto_lot()` (`local_gold_exec.py:182`) never promotes to the minimum; new `POST /exec/lot-preview` and UI "Pratinjau lot" show it in advance, read-only |
| Final size also within cash-risk, margin, broker limits | DONE | `loss_per_lot`, `required_margin`, `plan_entry` refusals; `tests/local_gold/test_exec_engine.py` |
| Manual SL/TP | DONE | `exit_mode`, `tp_distance`, `sl_distance` (both > 0; stop sanity check) |
| No-SL execution | NOT ENABLED | `sl_distance` must be > 0; enabling it needs an owner decision and a risk-contract change |
| Daily profit/loss caps, trading window | DONE | `daily_profit_target_pct`, `daily_loss_limit_pct`, `max_trades_per_day`, `session_mode/start/end` |
| TP cooldown 1 h | DONE | `cooldown_minutes_after_tp: Literal[60]` |
| Bounded SL re-entry | DONE | `max_reentry_after_sl` ≤ 10, still subject to exposure/loss/daily caps |
| 24 h time-based close | DONE | `close_after_24h` (`local_gold_exec.py`, `demo_bridge.py`) |
| Execution integrity (fresh canonical BUY/SELL only, NO_TRADE never orders, `BROKER_VERIFIED` alone never authorizes, one intent per bar, idempotency, UNCERTAIN blocks retry, receipts, restart recovery, fail closed on stale/kill/expired/incomplete book) | DONE (Phase 3 Gate 4C LIVE PASS) | `tests/platform/test_risk_and_restart.py`, `test_demo_bridge.py`, `test_automatic_pipeline.py`; `tests/local_gold/test_auto_exec.py`, `test_exec_engine.py`, `test_mt5_exec_prep.py` |
| Explicit activation confirmation | **NEW** | Start asks for confirmation with mode, timeframes, direction, lot and max positions; MT5_DEMO says it may send to Monex-Demo; no outcome promised |
| Positions, uncertain intents, history, refusal reasons | DONE | `execution.positions`, `orders` (intent statuses incl. `UNCERTAIN`), `day`, performance; ticket/fill vs intent distinguished |

## Review corrections (PR #91)

- The pause record is written only after Start/Pause/Stop has been saved; a refused
  Start leaves the state label unchanged.
- `execution.status` carries `armed` and `send` (`path`, `engine_verified`,
  `host_and_ea_verified`). The engine can verify its own Demo approval, bound host and
  terminal book, but never the host command gate or the send-enabled EA, so
  `host_and_ea_verified` is always `false` and an armed Demo state is never shown as
  verified sending. SIMULATED is labelled as never reaching a broker.
- The lot preview is **hypothetical** (`hypothetical: true`): the capital is not saved
  and does not change order sizing, which stays broker balance (AUTO_COMPOUND) or the
  manual lot.

## Owner decisions needed (not implemented)

1. **Demo execution permission from the app.** Today a Demo execution window needs an
   operator-placed `demo-execution-approval.json` and `VSIGNAL_EXECUTION_AUTHORIZATION`.
   A launcher-native "Demo execution session" (like the 4B-1C read-only session: cutoff
   first, bounded window, revocable from the native menu) would write an **execution**
   grant from the app — a trust-boundary change that needs explicit approval.
2. **Send gates.** `DEMO_SEND_AUTHORIZED` (`app/platform/demo_bridge.py`,
   `app/local_gold_mt5_exec.py`) and `HOST_DEMO_COMMAND_AUTHORIZED` (`mt5/demo_terminal.py`)
   are source constants, `False` on `main`; Gate 4C used a reviewed build with them on.
   Making them runtime- or session-controlled is a separate decision.
3. **Capital-based sizing.** The preview takes any capital; entries still size from the
   broker balance (or manual lot). Sizing from an owner-entered capital above the balance
   would raise risk and is not done.
4. **No-SL entries** stay disabled.

## New in this phase

- Engine (`app/api/platform.py`): `execution_status()`, `execution.status`,
  `execution.authorization`, owner-only read-only `POST /exec/lot-preview`, pause
  display flag on `/exec/control`.
- Web: `exec-lot-preview` proxy route; Gold Monitor status line, Demo authorization line,
  Start confirmation, `LotPreview`.
- Tests: `services/engine/tests/platform/test_exec_owner_controls.py` (6),
  `apps/web/tests/unit/accountConsole.test.tsx` (+3).

No send gate, EA, approval file, StarEA or MT5 instance was changed.
