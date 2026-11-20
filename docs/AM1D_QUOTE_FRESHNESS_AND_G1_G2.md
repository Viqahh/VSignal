# AM1D — quote-freshness contract, and the G1/G2 checklist

Continues 02cd423. Offline only: nothing here compiled, installed, attached or
modified an EA, and no broker or provider was contacted.

## 1. The quote-freshness contract

Commit 69c6a96 moved broker freshness in `compare()` from the post-fetch clock
to `capture_checked_at`. That was right, and the test that failed against it was
asserting the old behaviour. But the move left a gap, because three different
questions were being answered by one timestamp.

They are now separate, and each is judged against the clock that actually
governs it:

| Question | Clock | Field |
|---|---|---|
| Was the broker capture valid when it was taken? | `capture_checked_at` (pre-fetch) | `verification` |
| Is the reference the latest completed candle, and consistent with the broker? | post-fetch `now` | `verification` |
| Is the bid/ask still current enough to act on? | the acting clock | `quote_eligibility` |

The first is deliberately *not* judged at `now`. A completed candle is a true
record of its own interval however long the reference provider takes
afterwards, so provider latency must never retroactively invalidate broker
evidence that was sound when captured.

The third must be judged at `now`, and was not. A bid/ask is only worth acting
on while it is current. Before this change `quote_eligibility()` took no clock
at all and never looked at `max_quote_age_seconds`, so a quote that was fresh at
capture time stayed `ELIGIBLE` indefinitely.

So a 31-second provider delay now reports `verification: VERIFIED` **and**
`quote_eligibility: STALE`: the candle evidence is sound, the quote is simply
too old to alert or enter on. Both are true at once, and the pair is what the
regressions assert.

### Implementation

- `tick_utc_of()` and `capture_observed_at()` extract the derivations that
  `broker_freshness()` already used, so the capture-time and execution-time
  gates cannot drift apart about what "the quote's time" means.
- `quote_age_stale(evidence, policy, now)` applies the approved
  `max_quote_age_seconds` to both the capture observation and the tick.
  Fail-closed: an unbound capture is never fresh.
- `quote_eligibility()` takes a **required keyword-only** `now`. Eligibility is
  meaningless without the clock it is judged against, so no caller can omit it
  and silently inherit the capture's own moment.
- Ordering is unchanged in spirit: configuration problems (`UNAPPROVED`) are
  still reported before data problems, and `STALE` sits with the data checks.
- The `UNAVAILABLE` refusal in `check()` now states
  `quote_eligibility: "UNVERIFIED"` rather than omitting the key, so an absent
  field cannot read downstream as "unknown, therefore fine".

Execution paths (`Journal.reserve_alert`, the execution gate,
`demo_uat_candidate`) already re-ran `broker_freshness` at `now` beside
`quote_eligibility`, so no stale quote could reach an order. What was wrong was
the **record**: `/gold` and the stored view reported a quote as eligible when it
was not, and the gate chain depended on a call-site coincidence rather than on
the function's own contract.

## 2. Test results

| Suite | Result |
|---|---|
| `services/engine/tests/local_gold` + `tests/platform` | 544 passed |
| `tests/mt5` | 350 passed |

No remaining failures in the affected contract.

### Lint (pre-existing, untouched)

`ruff check services/engine/app services/engine/tests` reports **29 errors**:
20 × E501, 8 × I001, 1 × E731, in `app/api/platform.py`,
`app/local_gold_auto.py`, `app/local_gold_broker.py`,
`tests/platform/test_demo_bridge.py`, `tests/platform/test_readonly_candle_uat.py`,
`tests/platform/test_agent_mt5_capture.py`, `tests/local_gold/test_local_gold.py`
and `tests/local_gold/test_exec_engine.py`. All predate this change; per-file
counts are unchanged or lower against HEAD. Not cleaned up here — out of scope.

## 3. VSigGoldAutoSnapshot — G1/G2 checklist

### Evidence as it stands

| Item | Value |
|---|---|
| `mt5/VSigGoldAutoSnapshot.mq5` SHA-256 (current) | `ae250ace6fb074725a0f4906b27baac1e6544c5f9c904ceae5453626c65d5188` |
| Source SHA-256 recorded in `VSigDemoBridge.compile.txt` | `2cd2f8510c7b396db75444e10b765924091b8fa0c1772993ee8e3114a581c375` (commit 4f5b9a2) |
| `mt5/VSigGoldAutoSnapshot.ex5` SHA-256 | `c599af4c33cddaaa425359b75c7380d5f8c79e389eec7bef48a963694b367a9e`, 33694 bytes — matches the manifest |
| Last commit touching the `.mq5` | 69c6a96, 2026-11-12 |
| Last commit touching the `.ex5` | 6be503d, 2026-11-12 (earlier) |
| G1 / G2 in `docs/LOCAL_GOLD_MVP2_DESIGN.md` §11.3 | **NOT GRANTED** |

**The committed binary is stale.** It was built from 4f5b9a2; 69c6a96 then
changed the source. The whole difference is:

```
-const int TIMER_SECONDS = 5;
+const int TIMER_SECONDS = 1;
```

plus the comment above it. The binary is therefore a 5-second-timer build, and
the source is a 1-second-timer program. Earlier MT5 screenshots showing the EA
attached to M15/H1 are evidence about the *old* binary and prove nothing about
the current source.

### A blocker before G1, not a step in it

`docs/LOCAL_GOLD_MVP2_DESIGN.md` §11.2 records **D2 as APPROVED (PM,
2026-11-05) with a 5 s `OnTimer` as the design baseline**. 69c6a96 changed the
source to 1 s and rewrote the comment that cited that approval, without a
recorded re-approval. Recompiling the source as it stands would produce a
binary outside the approved D2 baseline.

This must be settled by the owner first, one of:

- **(a)** re-approve D2 at 1 s and record it in §11.2 with a date, then
  recompile; or
- **(b)** restore `TIMER_SECONDS = 5` and recompile to the approved baseline.

Either way the `.mq5` SHA changes, so do not edit the file until the choice is
made — editing it now would break the remaining source-to-binary evidence chain
for no gain.

### G1 — compile (requires owner approval; NOT GRANTED)

1. Settle the D2 question above; record the decision and date in §11.2.
2. Record the resulting `.mq5` SHA-256 before building.
3. Build in the isolated MetaEditor/Wine scratch setup already described in
   `VSigDemoBridge.compile.txt` — the same one used on 2026-11-13.
4. Build with the default source: order and mobile-send macros undefined,
   `ReadOnlyOnly=true`.
5. Require **0 errors, 0 warnings**.
6. Append to `VSigDemoBridge.compile.txt`: date, source SHA-256, compiler
   result line, and the new `.ex5` byte size and SHA-256.
7. Compiling attaches nothing and runs nothing. G1 ends here.

### G2 — install and attach (separate approval; NOT GRANTED)

1. G1 complete, with the manifest updated and the new `.ex5` SHA verified
   against the file actually copied.
2. Confirm the target is the **isolated VSignal MT5**, not the SAS StarEA
   terminal. StarEA stays untouched.
3. Copy the `.ex5` into that terminal's `Experts` folder; verify its SHA-256 in
   place.
4. Attach to a chart of its own — `XAUUSD.m`, period matching
   `SNAPSHOT_PERIOD`. `OnInit` refuses anything but M15 or H1, and refuses a
   symbol or period mismatch. Never the StarEA chart.
5. Algo Trading stays OFF until the owner grants it as part of the monitoring
   window; the EA writes snapshot files and sends nothing.
6. Capture the terminal's Experts log line
   (`VSignal auto snapshot observing XAUUSD.m …`) as the G2 attach record.
7. Update §11.3 with the G1 and G2 grants, dates and the SHAs they cover.

## 4. What remains for one authentic M15/H1 read-only UAT

In order, each needing the owner:

1. **D2 decision** — 1 s or 5 s, recorded (§3 above).
2. **G1** — recompile, manifest updated.
3. **G2** — install and attach to its own XAUUSD.m chart in the isolated
   terminal.
4. **A read-only monitoring authorization window** covering the UAT, distinct
   from the expired smoke-test approvals.
5. **The BID/MID basis question** — still unresolved. Monex publishes BID/LAST,
   Twelve Data publishes MID, no conversion is applied and `max_price_delta` is
   unapproved for that gap. Until it is settled an authentic comparison will
   report MISMATCH rather than VERIFIED, which is the correct fail-closed
   outcome and not a defect to code around.

Monitoring consumes the M15/H1 candle chain produced by this EA. It does not
use the full-book account relay, and `EnableFullBookExport` stays `false`:
that input gates `ExportState()` (the account book) only, never `CopyRates`.
The existing Codex host, its device binding and the broker relay are unchanged
by this work.
