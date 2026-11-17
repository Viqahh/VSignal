# VSignal Phase 2 — integration handoff

## Canonical continuation rules

Use one workflow, FastAPI engine, Next.js UI, email/password auth, device-bound MT5 agent, scheduler and trading pipeline. Claude and Codex continue sequentially on the same integration branch. Reuse accepted implementations and preserve newer main changes and uncommitted work. One master prompt governs each phase: implement, integrate, fix, test complete user journeys and commit. Do not repeat accepted work without a concrete regression risk. Broker-only evidence is monitoring-only; never promote `BROKER_VERIFIED` to execution `VERIFIED`.

## Codex integration update (2026-11-17)

`codex/phase2-unified` joins this checkpoint with the five newer main commits. The authenticated platform now selects the existing broker candle gateway, runs broker-only decisions and cycles without a paid provider, and keeps those verdicts out of execution. The device-bound agent uses the existing `MT5_BROKER` scheduler mode with explicit D5 bounds and refuses a backend that declares another source. The bridge arms 60 seconds before publication and ends observation by 120 seconds; local engine and web defaults are :8018 and :3017. Targeted offline bridge, agent gate, MT5 source and web UI/proxy checks pass.

The current local candidate adds automatic closed-bar history publication in the existing M15/H1 EA, device-bound account-scoped ingestion and gap recovery, authenticated Check Now, and platform-only routing when the platform is enabled. The local journey covers both timeframes across nine M15 and three H1 boundaries, valid and invalid history, recovery, account isolation, expiry, Stop and agent revocation. With `VSIGNAL_FULL_BROWSER_UAT=1` and a built Next.js app, that same journey also signs in through the real browser, renders broker decisions and cycles, invokes Check Now and confirms the retired owner-local page is 404 through Next.js and FastAPI. The new EA source has passed static checks but has **not** been compiled or installed; the broker multiwindow test uses realistic accelerated files and HTTP, not a live terminal. Phase 2 is **not PASS** until one authorized live product UAT succeeds.

Local runtime: web `:3017`, platform engine `:8018`. Execution OFF, kill switch ON; no orders, provider calls or notifications in the broker journey. Preserve runtime evidence and secrets outside Git. Do not start Phase 3, push, merge, deploy, compile or install the EA without the applicable authorization.

## One consolidated live acceptance UAT

After separate authorization to compile/install the reviewed observer and run a live read-only test, use one demo MT5 account, its bound agent, and the canonical platform. Keep AutoTrading and platform execution OFF, kill switch ON, alerts delivery OFF, and paid providers disabled. Confirm the configured broker/server, Gold symbol, UTC/DST rule, host clock, session calendar, approved M15/H1 policy and D5 bounds. Sign in by email/password at `:3017`; connect MT5 and confirm balance plus position state. Start both timeframes, witness automatic history bootstrap and multiple real 900 s/3600 s boundaries with EA publication and at most 120 s observation intervals, Check Now, gap and stale-source recovery, one decision and cycle per closed bar, dashboard refresh, Stop, policy expiry and agent revocation. Record times, bar identities, counts and source status in local evidence outside Git. Confirm zero orders, provider calls and notifications. Only that live journey can establish Phase 2 PASS.

**Historical Claude checkpoint below: workstream closed, acceptance BLOCKED at that checkpoint.**
**Branch:** `integration/am1c-auto-monitoring` **Baseline SHA:** `34542ae`

At the Claude checkpoint, one defect stood between that branch and a passing
broker-only monitoring window. Everything else in that owner-local chain was
built, tested offline and verified live up to the first capture. No code was
changed during that final UAT; the Codex integration update above records later work.

---

## 1. Completed work on this branch

| Area | State |
|---|---|
| D5 accounting | External provider calls and local evidence submissions are counted separately. Broker-first monitoring never increments the provider budget; submissions are bounded by the run's window count, its timeframe and one cycle per candle. |
| Historical continuity preflight | `mt5/local_gold_history.py --verify` reuses the engine's own run-to-newest contiguity rule, reports the missing server bars by name and exits non-zero unless the journal is both deep enough and current. It fabricates nothing. |
| Additive bootstrap | `ingest_history` is `INSERT OR IGNORE`: a live capture keeps its CAPTURE origin and provenance, and only bars the journal lacks are added. |
| Scheduler, MT5_BROKER mode | The existing scheduler accepts an authorized broker-only monitoring mode beside the synthetic one. It requires a valid broker-only policy, D5 bounds, a running session, an authorization window and host-clock evidence; it accepts `BROKER_VERIFIED` for monitoring cycles only and never promotes to execution. A candle whose capture has not arrived is `AWAITING_CAPTURE` (degraded), not blocked. |
| Source validity | The status view carries `source_invalid`, so a refused source is distinguishable from a capture still in flight. |
| /gold UI | M15 and H1 Start/Stop both work and follow the timeframe selector; each card reports its own session. Covered by `apps/web/tests/unit/goldTimeframeControls.test.tsx`. |
| Offline end-to-end | `services/engine/tests/local_gold/test_complete_journey.py` proves bootstrap → preflight → capture → Check Now → Start → three candles each awaiting, captured and cycled once → status view → expiry → Stop → revocation, for **both** M15 and H1. |

Offline suites at `34542ae`: engine `tests/local_gold` 512 passed, `tests/mt5`
369 passed, `tests/platform` 119 passed, web unit tests 808 passed with one
pre-existing failure (`copyRegression`, Indonesian presentation copy in
`AccountConsole.tsx` and one line of `MonitoringTab.tsx`; unrelated to this
work and deliberately left alone).

---

## 2. The defect that blocks acceptance

**The capture loop witnesses an interval far longer than the approved host
observation bound, so every submitted capture is refused and the broker source
is flagged invalid.**

* `mt5/local_gold_bridge.py::monitor()` opens a window, immediately reads its
  observation lower bound (`witnessed_from = host_clock()`), issues the nonce,
  publishes it, and then polls for the snapshot that echoes it.
* The observer (G2 snapshot EA) publishes exactly one snapshot per candle, at
  the candle boundary. The witnessed interval is therefore *window open → next
  boundary*: up to a whole candle, 900 s on M15.
* `services/engine/app/local_gold.py:446` refuses evidence whose
  `host_observed_after_utc - host_observed_before_utc` exceeds
  `policy.max_host_observation_seconds` (approved: 120 s), with
  "Host observation interval or clock drift unapproved".
* That refusal calls `invalidate_source()`. The flag is sticky until a capture
  succeeds, so the engine then reports `verification: UNAVAILABLE`,
  `source_invalid: true`, and the scheduler blocks with
  `BROKER_SOURCE_INVALID`. Start is unreachable from there.

Measured in the final window: the loop armed at `05:15:06Z`, the observer
published at `05:30:00Z` — roughly 895 s witnessed against a 120 s bound.

Earlier single-window attempts passed only because they were started by hand
within ~60 s of a boundary, so their one window happened to fit inside 120 s.
A multi-window run cannot: each window re-opens immediately after the previous
capture and then spans the whole next candle.

### Recommended integration path

1. Move the observation lower bound to shortly **before** the expected
   publication instead of window open: wait until `next_boundary - margin`,
   read `host_clock()`, then issue and publish the nonce, then poll. The
   ordering that makes a capture bindable is preserved — the lower bound is
   still read before the nonce exists, and the nonce is still published before
   the observer writes — and the witnessed span becomes `margin` plus the
   observer's write latency.
2. Choose `margin` well below `max_host_observation_seconds` and well above
   the observer's write latency (measured ~0.3–0.5 s): 60–90 s against the
   approved 120 s is a reasonable band. This is a policy decision, not a code
   one.
3. Do **not** widen `max_host_observation_seconds` to accommodate the current
   behaviour. That bound is what makes a capture's witnessing mean anything.
4. Re-run the existing offline journey test, then one authorized live window.
   No new worker, scheduler or test suite is needed for this fix.

### Secondary observations (reported, not corrected)

* While a source is flagged invalid, `--verify` reports `bars_held: 0,
  ready: false` for that timeframe, because the closed-candle read is
  fail-closed. The rows are still there (M15 held 200 candles ending
  `2026-11-17T06:45:00`). A preflight that named the invalid source as the
  cause would be easier to act on than one that reads as an empty journal.
* The import summary under-reports what it wrote: an additive import printed
  `0 of 392 bars imported` while the journal's newest bar advanced from
  `06:30` to `06:45`. The data is correct; the counter is not a reliable
  record of it.
* The bridge logs for the final run are empty because the loop's stdout was
  block-buffered under `nohup`. The capture attempt time quoted above is taken
  from the journal's own `capture_challenge.issued_at_utc`, not from a loop
  log. No times have been reconstructed or inferred to fill that gap.

---

## 3. Failed acceptance criteria

Reached and evidenced: history continuity for both timeframes, fresh
host-clock measurement, engine and web running, scheduler running in
broker-only mode and blocking correctly, separate D5 accounting, monitoring
only posture throughout.

Not reached, and therefore not evidenced:

* Check Now and Start, either timeframe
* automatic decisions and monitoring cycles
* per-bar deduplication in a live window
* automatic UI session updates
* Stop and policy expiry in a live window

---

## 4. Evidence summary (final live window)

| | M15 | H1 |
|---|---|---|
| verification | `UNAVAILABLE` — "Broker source invalid or unavailable" | `STALE` — "Capture observation stale or future dated" |
| `source_invalid` | true | false |
| scheduler | `BLOCKED` — `BROKER_SOURCE_INVALID` | `BLOCKED` — `SESSION_NOT_RUNNING` |
| cycles recorded | 0 | 0 |
| `trade_eligible` | false | false |
| journal | 200 candles, 5 evidence rows, newest `2026-11-17T06:45:00` | 98 candles, 2 evidence rows, newest `2026-11-17T06:00:00` |
| continuity before the stop | `ready: true`, `unbroken_run: 200` | `ready: true`, `unbroken_run: 98` |

Host clock: +0.068 s against time.apple.com over three samples, inside the
approved 2 s bound. Zero orders, zero external provider calls, zero
notifications; the separate engine on :8018 and every MT5 process untouched.

Raw evidence — journals, status and scheduler snapshots, continuity reports,
policies, trimmed owner-attested exports and service logs — is preserved
locally in this session's scratchpad under `scratchpad/uat3/`. It is
deliberately **not** committed: it contains runtime state and account-scoped
broker data. No token, credential or account identifier appears in this
document or anywhere in this commit.

---

## 5. Mandatory architecture for the next agent

1. **One of each.** One canonical workflow, one engine, one web UI, one
   authentication path, one scheduler, one trading pipeline. No second worker,
   no parallel UI, no alternative auth, no duplicate cycle loop. If something
   looks like it needs a new component, extend the existing one.
2. **Keep the platform foundation; fold in the validated functionality.**
   Codex's platform foundation stays as the base. The validated work on this
   branch — separated D5 accounting, the continuity preflight, broker-only
   scheduler mode, `source_invalid` in the status view, the M15/H1 Start/Stop
   controls and the complete-journey test — is integrated into it rather than
   reimplemented beside it.
3. **MT5-first, broker-agnostic, automatic historical bootstrap.** The
   broker's own candles are the primary source and decisions are made from
   them; no external provider is required for monitoring. Nothing in the
   design may assume MetaTrader specifically beyond the capture adapter.
   Historical depth is bootstrapped automatically from owner-attested exports,
   additively, with unfinished bars excluded by close time and missing bars
   reported rather than fabricated.

Fail-closed behaviour, monitoring-only verdicts, execution off and the kill
switch are not negotiable and must survive every refactor.
