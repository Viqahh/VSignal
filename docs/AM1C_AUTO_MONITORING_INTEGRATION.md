# AM1C — integrating AM1 auto monitoring into the MT5 baseline

**Outcome: nothing was ported. No code changed.** `f7bba06` already implements
every capability AM1 (`011f5de`) added, and in each case its version is equal
or stronger. Porting AM1 would have created the duplicate authorization,
scheduler and monitoring systems this phase exists to avoid.

Branch `integration/am1c-auto-monitoring`, cut from the commit `f7bba06`, never
from Codex's active `codex/mvp-workspace-integration` branch or worktree.

## Feature comparison — reused vs ported

| AM1 (`011f5de`) | `f7bba06` equivalent | Decision |
|---|---|---|
| `MonitoringAuthorization` file: READ_ONLY, ≤24h, revocable, never auto-renewed | `ApprovedPolicy.monitoring_session_id` + `max_session_provider_requests` (1–32), validator caps a session window at **≤8h**; window re-checked every observation | **Reuse.** Stricter window, and bounded to a provider budget AM1 has no concept of. |
| `/monitor/activate` + `/monitor/deactivate` | `POST /monitoring` — sets the per-account switch, closes the journal session, emits `MONITORING_STOPPED` | **Reuse.** Also closes the session and notifies. |
| Activation bound to a grant id so a renewal does not resume monitoring | Switch + policy window evaluated per observation; an expired policy yields `NOT_APPROVED` and a `MONITORING_DEGRADED` alert | **Reuse.** AM1 showed `ON` while failing closed; this reports the truth. |
| `/monitor/cycle` (acquire inside `run_cycle`, after the claim) | `pipeline.observe()` → `check(...)` then `run_cycle(...)` | **Reuse.** See the one observation below. |
| `run_cycle(acquire=…)` hook | `check()` already generalized with `policy_source`, `gateway`, `market_data_provenance` | **Reuse.** |
| Dedup before acquisition | Single-use capture challenge, unique evidence digest and nonce, cycle watermark, plus explicit per-session and hourly provider budgets | **Reuse.** |
| Scheduler `--authorized-monitoring` mode | `mt5/vsignal_agent.py` observation loop with `/agent/enroll`, `/agent/heartbeat`, `/agent/challenge`, `/agent/observation`, `/agent/failure`, sleep/wake recovery and a launchd plist | **Reuse.** |
| `BLOCKED` vs `DEGRADED` reporting | `_dashboard` monitoring block: `STOPPED` / `BLOCKED` / `DEGRADED` / `RUNNING`, approval id and expiry, agent liveness, last cycle verification, UAT window expiry | **Reuse.** Richer. |

**Ported: nothing.**

### One observation, deliberately not acted on

AM1 ran acquisition *after* the deduplication claim, so a repeated candle could
never cost a provider request. `observe()` calls `check()` before `run_cycle`,
so in principle a second valid observation of one candle could acquire before
the cycle refuses it as `DUPLICATE`.

Not changed, on purpose: it is bounded already (single-use challenge, one
snapshot file per bar that the EA never overwrites, `max_session_provider_requests`
≤32, `ANALYSIS_BUDGET` 120/h), and reordering acquisition against the cycle
claim would rewrite the core verification sequence for no safety gain. Recorded
here rather than acted on.

## Unresolved conflicts

**1. `VSigGoldAutoSnapshot.ex5` was not built from the source in the tree.**

* Recorded in `mt5/VSigDemoBridge.compile.txt`: source SHA-256 `2cd2f851…` →
  `VSigGoldAutoSnapshot.ex5` `c599af4c…`, 33694 bytes.
* The committed `.ex5` **matches** (`c599af4c…`, 33694 bytes).
* The committed `.mq5` **does not**: it is now `ae250ace…`.
* Cause: `6be503d` committed the binary against source `2cd2f851…`; the later
  `69c6a96` changed `TIMER_SECONDS` from **5 to 1** and the EA was never
  recompiled.

So the installed binary polls every **5s** while the source documents **1s**,
and that interval is what bounds challenge-to-capture delay under a
five-second quote-age policy. Recompilation is the owner's (MetaEditor, G1).
**Do not edit the `.mq5`** — even a comment changes its SHA and breaks what is
left of the evidence chain.

**2. The EA header contradicts the repository.** `VSigGoldAutoSnapshot.mq5`
still states "NOT COMPILED, NOT INSTALLED, NEVER ATTACHED TO A CHART… Building
it is gate G1, installing and attaching it is G2, and both are NOT GRANTED",
while a compiled `.ex5` is committed and `mt5/README.md:196` instructs
installing it on M15 and H1 "for the existing G2 challenge-bound completed
candles". Owner reports screenshots of it attached to M15/H1. G1/G2 status must
be stated once, authoritatively, before a UAT.

**3. Two tests fail on pristine `f7bba06`** (verified with a clean worktree, no
local changes):

* `test_monitor_cycle.py::test_the_clock_cannot_be_reached_from_the_http_surface`
  — stale assertion: `check()` gained `market_data_provenance`, which the
  guard list was not updated for. The guarantee it protects (no clock, bar or
  watermark reachable from HTTP) still holds. Cosmetic.
* `test_acquisition_time.py::test_provider_delay_uses_completion_time[quote-expired]`
  — **not cosmetic.** A quote 31s old against a 30s `max_quote_age_seconds`
  returns `VERIFIED` where the test asserts `STALE`. `69c6a96` added
  `capture_checked_at` so broker freshness is judged when the capture was
  checked rather than after the provider call. Defensible — provider latency
  should not age the broker's own quote — but it means a quote past
  `max_quote_age_seconds` *at decision time* can still verify. The code and a
  committed test now assert opposite contracts. Left failing and unresolved:
  deciding it is a safety-contract decision for the owner, not an integration
  cleanup.

## Focused offline regression results

`tests/platform` + `tests/local_gold` on unmodified `f7bba06`:
**537 passed, 2 failed** — both pre-existing and described above. No paid
provider call, no broker order and no monitoring run: the suites are offline,
the gateway is synthetic, execution stays disabled and the kill switch engaged.

## Blockers to one authentic M15/H1 read-only UAT

1. **Recompile `VSigGoldAutoSnapshot.ex5`** from the current source and record
   new SHAs, or deliberately accept the 5s binary. Today's binary and source
   disagree. *(owner, MetaEditor)*
2. **State G1/G2 authoritatively** and correct whichever of the EA header or
   `mt5/README.md` is wrong.
3. **Resolve the quote-freshness contract** in conflict 3 before any run can be
   called `VERIFIED`.
4. **Approve a bounded monitoring session**: `monitoring_session_id` plus
   `max_session_provider_requests` on an in-force `ApprovedPolicy` (≤8h). A
   LIVE observation without both is refused `SESSION_NOT_APPROVED`.
5. **Broker UTC/DST and host-clock proofs**, and Twelve Data + Monex source
   rights.
6. **No approved `max_price_delta`.** Monex is `BID`/`LAST`, Twelve Data
   reference is `MID`, and no conversion is applied. Expect `MISMATCH` and
   harvest `signed_price_differences` as the evidence for setting the bound.
   Do not widen the bound to manufacture `VERIFIED`.
