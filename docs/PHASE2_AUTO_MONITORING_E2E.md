# Phase 2 — Auto Monitoring E2E: findings and the BID/MID resolution

Baseline `integration/am1c-auto-monitoring` @ f7e95ce. Offline only: no live
provider call, order, notification or StarEA access. No code was changed.

## 1. The E2E is already complete on the canonical path

Nothing was built, because building anything would have duplicated a worker
that exists. The whole automatic chain is present and wired:

| Stage | Where |
|---|---|
| Per-bar scheduling, durable claims, no retry of a bar | `mt5/local_gold_scheduler.py` (`Scheduler`) |
| Host agent — carries no verdict, is told one | `mt5/vsignal_agent.py` |
| M15/H1 challenge-bound capture from the G2 EA's files | `vsignal_agent.Mt5FileCapture` (uses `SNAPSHOT_PREFIX[timeframe]`, `write_challenge(..., timeframe)`, `collect(..., timeframe=…)`) |
| Routes | `POST /agent/challenge`, `POST /agent/observation` |
| One observation: ingest → compare → cycle → alerts → execution | `app/platform/pipeline.py::observe` |
| Comparison and decision | `api/local_gold.py::check` → `CrossAssetAnalysisService` |
| Cycle recorded once per completed bar | `local_gold_cycle.py::run_cycle` |
| Start/Stop, durable | `POST /api/platform/monitoring` → `workspace.monitoring_enabled` |
| Automatic execution pass, idempotent per bar | `local_gold_auto.py::auto_tick` |

`observe()` is explicitly re-entrant: *"Safe to repeat … the capture challenge
is single use, the evidence digest and nonce are unique, the cycle is claimed
under the deduplication watermark, and the automatic execution attempt is
claimed per (timeframe, completed bar)."*

`vsignal_agent.py` states the same intent in its header: *"It is not a second
scheduler. The loop is the accepted G8A/G8B one in `mt5.local_gold_scheduler`."*

### Each listed gap, against existing tests

| Required behaviour | Covering test (all passing) |
|---|---|
| Automatic M15/H1 candle processing | `test_one_capture_becomes_a_verified_decision_a_cycle_and_an_entry`, `test_the_agent_observes_a_candle_end_to_end_over_real_http` |
| Separate M15/H1 journals and approvals | `test_m15_and_h1_keep_their_own_journals_cycles_and_approvals` |
| Decision / status updates | `test_automatic_execution_off_still_monitors_and_decides` |
| Deduplication | per-bar claims in `observe`; `test_mobile_preparation_deduplicates_and_limits_without_sending` |
| Start / Stop | `test_monitoring_switched_off_writes_nothing_and_decides_nothing`, `test_monitoring_switched_off_refuses_the_cycle_without_a_capture`, `test_stopping_monitoring_is_itself_an_alert` |
| Expiry | `test_a_session_expires_on_its_own`, `test_an_enrollment_code_expires`, `test_an_agent_is_reported_not_reporting_once_its_heartbeat_expires` |
| Revocation | `test_a_revoked_agent_is_refused_by_the_loop_rather_than_retried`, `test_a_revoked_session_reaches_nothing`, `test_a_revoked_device_may_be_re_enrolled_with_a_new_token` |
| Staleness fail-closed | `test_a_stale_capture_never_reaches_the_comparison` |
| Budget bounds | `test_live_observation_refuses_missing_or_spent_total_session`, `test_a_budget_is_spent_and_then_refuses` |

### On the `/gold` 30-second timer

`GoldMonitor.tsx` runs `setInterval(… , 30_000)` calling `exec-auto`. This is
**not** a second monitoring worker. It is one caller of `auto_tick`, which is
*"Safe to call any number of times, from any process"* and claims each bar
once, so a second tab, a restart or the agent cannot double-act. Its own
comment says as much.

Operational note, not a defect: in the owner-local path that timer is the only
thing driving `auto_tick` when the host agent is not running, so automatic
*execution* there stops when the page is closed. Automatic *monitoring* does
not depend on it — that is the agent and scheduler, which run headless.

## 2. BID/MID comparison semantics

### What is actually true today

- **Broker side is declared and gated.** `chart_price_basis` is real evidence
  (`BID`, confirmed by the AM1E captures) and `broker_freshness` fails closed
  with *"Broker candle price basis missing or differs from approved policy"*
  when it does not match `policy.chart_price_basis`.
- **Reference side is not declared at all.** `compare()` labels the reference
  `"price_basis": "UNSPECIFIED"` — a hardcoded literal. The system does not
  claim the reference is MID; it records that it does not know.
- `compare()` applies **no basis gate**. It compares BID OHLC numerically
  against an undeclared-basis reference and returns MISMATCH when any absolute
  OHLC difference exceeds `max_price_delta`.

So `max_price_delta` is currently being asked to absorb an **unknown
systematic offset** as well as ordinary venue noise. That is why no value for
it is defensible today: not because the right number is unknown, but because
the quantity it would cover is undeclared.

### Why conversion is not the answer

Deriving MID from BID plus half the spread is not defensible here. The EA
exports OHLC from the BID chart, and the spread at each of the four OHLC
moments is not captured — only the spread of the current tick. AM1E measured
that tick spread at 0.25 (M15) and 0.22 (H1); applying either to a bar's open,
high, low and close would assert a constancy nothing has shown.

### Smallest defensible resolution

Implemented under G3 — see `docs/G3_REFERENCE_PRICE_BASIS.md`, which
supersedes this section and records what the provider documentation does
and does not establish:

1. `ApprovedPolicy` gains an owner-approved `reference_price_basis`
   (`BID` | `MID` | `LAST`) beside the existing `chart_price_basis`, so the
   reference's basis becomes a declared, approved fact rather than a silence.
2. `compare()` refuses to verify when the two declared bases differ, or when
   the reference basis is absent, with **its own reason** distinct from a
   numeric MISMATCH.
3. `max_price_delta` then only ever covers difference between *like* bases,
   which is what a tolerance can honestly mean.
4. No conversion, and no widening of `max_price_delta` to make a cross-basis
   comparison pass.

This changes no verdict that is correct today: the current outcome for a
BID-vs-undeclared comparison is non-verification, and it stays
non-verification. What it adds is that the reason is explicit and attributable
instead of arriving as a tolerance failure, which is what makes the tolerance
safe to approve afterwards.

## 3. Verification

Offline, existing fixtures and mocks, targeted:

| Suite | Result |
|---|---|
| `services/engine/tests/platform` | **119 passed** |
| `services/engine/tests/local_gold` | **425 passed** |
| `tests/mt5` | **356 passed** |

No real comparison policy was configured; `check()` and therefore any paid
provider call stay unreachable, exactly as in AM1E.

## 4. Remaining live gates

| Gate | Status |
|---|---|
| G3 — approved policy: UTC/DST, host-clock proof, source rights, bounds, tolerance, **and the reference basis above** | NOT GRANTED |
| G4 — approved quote/spread policy | NOT GRANTED |
| G5 — owner-attested device binding | NOT GRANTED |
| G6 — one authorized real-broker monitoring window | NOT GRANTED |
| G7 — one authorized handset send | NOT GRANTED |
| D4 / D4a — dated session calendar, and the read-only capture that gathers it | PENDING |
| D5 — `max_consecutive_mismatches`, `max_missed_bars`, `max_provider_calls_per_day` | PENDING |

G3 is the next one, and it is the gate the BID/MID resolution belongs to. Live
E2E verification needs G3, G4 and G6 together: an approved comparison policy, an
approved quote policy, and one authorized monitoring window. Offline
verification is complete and needs nothing further.
