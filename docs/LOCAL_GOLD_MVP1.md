# Owner-local Gold MVP 1: offline integration handoff

This branch implements the local M15 path only. It does **not** authorize a
provider request, MT5 connection, sender installation, push, or deployment.
The accepted `CrossAssetAnalysisService` remains the sole BUY/SELL/NO_TRADE
decision source. The Monex-Demo snapshot can only corroborate or block it.

## MVP 1 closeout status (2026-11-04)

**MVP 1 = `ENGINEERING ACCEPTED` + `SYNTHETIC OWNER UAT ACCEPTED`.
It is NOT `LIVE OPERATIONAL READY`.**

The three are separate claims and none implies the next. Engineering
acceptance is about merged, tested code; the owner UAT is about one person
driving that code against synthetic fixtures; live operational readiness
would need real broker evidence under an approved policy, and does not
exist.

Accepted at `1008c56228592c126ece4672c0a622e4f2ea9bbe`, post-merge CI green
on `engine`, `web` and `mt5-static`. The owner UAT below ran on
`282b1f0380e23768f35e4850f2d8da250eecc555`.

| Stage | Scope | Status |
| --- | --- | --- |
| 1A | Witnessed Monex-Demo capture, format/identity/session validation | Merged. No trusted capture instant. |
| 1B | Server-issued single-use capture challenge, fail-closed evidence contract | Merged. Proves script execution order only. |
| 1C | Gold Monitor provenance, UNAVAILABLE/STALE/MISMATCH/VERIFIED, controls | Merged. |
| 1D | Offline smart alerts: reservation, expiry, cooldown, one per candle, consent, withdrawal | Merged. Delivery disabled by default. |

What the acceptance rests on:

- A synthetic end-to-end run against the real router, BFF and decision
  service: every verification state, Check Now, Start/Stop, consent and the
  engine-down failure path, at desktop and mobile widths.
- Backend-only paths the UI has no controls for, exercised directly:
  unpaired handset refusal, one alert per candle, expiry, single export,
  withdrawal on Stop and on an invalidated source, and `DISABLED` delivery
  on every reserved row.
- Production web gates, confirmed read-only: public routes `200`, `/gold`
  and `/api/local-gold/*` `404`, no Gold navigation link, no owner token in
  the served HTML. A production build also bakes in `notFound()` for
  `/gold` when the flag is off at build time.

What it does **not** cover: every price, timestamp and policy in that run
was synthetic. `SIMULATED VERIFIED` is a statement about the comparison
code, never about Monex or Twelve Data.

### Owner synthetic UAT (2026-11-04) — ACCEPTED

The owner drove the real Gold Monitor at `http://127.0.0.1:3000/gold`
against the accepted synthetic engine, with a disposable owner key and
Gold enabled in local development only.

| Check | Result |
| --- | --- |
| Owner authentication | PASS |
| Check Now -> `SIMULATED VERIFIED` | PASS |
| STALE detection | PASS |
| Start -> OBSERVING -> Stop -> STOPPED | PASS |
| Consent ON/OFF, persisted across Refresh status | PASS |
| Alert remains SUPPRESSED | PASS |
| Delivery remains DISABLED | PASS |

Backend regressions reported by the implementer alongside the run:
`tests/local_gold` 69 passed, including the eleven Stage 1D negative
paths. Local servers and the disposable credentials were removed at
closeout.

**Evidence limitations.** Every price, timestamp, provenance record and
approved policy in this UAT was synthetic; the engine made no provider,
MT5 or notification call. `SIMULATED VERIFIED` describes the comparison
code only. The alert could never leave SUPPRESSED, because device binding
is owner-attested and deliberately has no UI control. **No real-broker UAT
has taken place**, and nothing in this section may be read as one.

### Remaining approvals before any live operation

1. Dated broker UTC/DST rule (or authoritative no-DST evidence) and an
   independently trustworthy capture instant bound to the exact tick.
2. Host-clock proof, Twelve Data and Monex source rights.
3. Observation, drift and freshness bounds, and the M15 comparison
   tolerance, as a reviewed `VSIGNAL_LOCAL_GOLD_APPROVED_POLICY`.
4. A separate Bid/Ask/spread policy before any alert may be eligible.
5. Owner-attested handset device binding.

Each is recorded in detail under *Stage 1A remaining blockers* and *One
controlled Web + handset UAT* below. Until all five land, Check Now makes
zero provider requests and every state is `UNAVAILABLE`.

### Follow-up work

- **MT5 Mobile push UAT — NOT TESTED.** `VSigGoldNotificationSender.mq5`
  has never sent: live send is compiled out behind `VSIGNAL_LIVE_SEND`,
  which is undefined in source and in every environment. The UAT needs its
  own owner authorization, a paired handset, one controlled run, and proof
  that send status is not handset receipt.
- **Broker verification run.** One authorized capture with an approved
  policy in place, to turn a witnessed capture into a verified comparison.
### P2 backlog

Neither blocks the owner UAT acceptance, and neither was fixed during it.

1. **Mobile consent checkbox shrinkage.** At phone width the consent
   checkbox is squeezed to roughly 13px wide (24px tall) because it shares
   a flex row with its long label; at desktop width it is a correct 24x24.
   That is below the 24x24 target-size guideline. Tapping the label works,
   so the control is reachable. The likely fix is to stop the input
   shrinking in that row.
2. **Start remains clickable during STALE.** The button stays enabled when
   the last comparison has expired. The engine refuses the call and the UI
   shows "Run Check Now with fresh verified broker evidence before Start",
   so the authoritative gate holds; only the affordance is wrong.

## LOCAL TEST READY: synthetic browser rehearsal

This rehearsal uses a disposable synthetic engine, the existing decision
service, the real website/BFF, and no provider, terminal or notification
transport. `SIMULATED VERIFIED` means only that the synthetic fixture passed
the comparison code. It is **not** broker verification or owner Web+handset
acceptance. The demo server contains only the Gold router, and its temporary
journal disappears when it stops. Run these in separate terminals from this
worktree; stop each with Ctrl-C. Use a private loopback browser window.

```sh
cd '/Users/viqahhh/Documents/ChatGPT/v signal/mvp1-offline-worktree'
PYTHONPATH=services/engine /Users/viqahhh/VSignal/services/engine/.venv/bin/python -m tests.local_gold.demo_server
```

```sh
cd '/Users/viqahhh/Documents/ChatGPT/v signal/mvp1-offline-worktree/apps/web'
test -e node_modules || ln -s /Users/viqahhh/VSignal/apps/web/node_modules node_modules
VSIGNAL_LOCAL_GOLD_ENABLED=true VSIGNAL_LOCAL_GOLD_DEMO=true \
VSIGNAL_LOCAL_GOLD_OWNER_TOKEN=synthetic-owner-key-for-local-ui-only-0001 \
VSIGNAL_ENGINE_BASE_URL=http://127.0.0.1:8000 \
NEXT_TELEMETRY_DISABLED=1 node node_modules/next/dist/bin/next dev --webpack --hostname 127.0.0.1 --port 3000
```

Open `http://127.0.0.1:3000/gold`; enter
`synthetic-owner-key-for-local-ui-only-0001`. Check Now should show
`SIMULATED VERIFIED` with synthetic broker/reference values and `BUY` from
the accepted engine. Start manual monitoring should set the running text;
Stop should clear it. Toggle consent if desired; delivery must remain
`DISABLED`, device unbound, and alert suppressed. A wrong key must be
rejected. If the fixture ages past ten minutes or a new M15 bar begins,
stop and restart the synthetic engine before repeating. Do not copy these
demo tokens or thresholds into a real approved policy.

## Local boundaries

- Engine and website must both bind to `127.0.0.1`. The new routes are off
  unless `VSIGNAL_LOCAL_GOLD_ENABLED=true`. Set distinct random owner and
  bridge tokens of at least 32 characters in `VSIGNAL_LOCAL_GOLD_OWNER_TOKEN`
  and `VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN`; do not commit or log them. The browser
  keeps the owner token in page memory, and the same-origin BFF forwards it to
  the engine. The bridge token can ingest evidence only. There is one local
  owner and one SQLite journal, not a public or multi-tenant service.
- Set `VSIGNAL_LOCAL_GOLD_DB` to an absolute path in an owner-only directory.
  Evidence is limited to the latest 100 records; alert rows older than 30 days
  are removed during a reservation. The journal file is mode `0600`.
- `python -m mt5.local_gold_bridge <snapshot>` inspects a file locally without
  posting. `--watch <MQL5/Files>` observes one newly appearing file during a
  manual script run, recording a macOS UTC window and monotonic elapsed time.
  Only `--watch <MQL5/Files> --post` can relay to the fixed loopback backend
  after separate authorization. The bridge validates exact demo/server/symbol
  and completed bars before any submission.
  It records `bridge_read_before_utc`/`bridge_read_after_utc` around the later
  file read and `file_modified_utc` from mutable filesystem metadata, while
  preserving raw broker times. `terminal_capture_utc` is `null`: the existing
  script provides no independently trusted UTC capture timestamp. These times
  are distinct; a later read or changed mtime cannot prove capture freshness.
  The bridge also checks that the terminal-local filename matches the raw tick
  millisecond identifier and hashes the exact file bytes. The backend requires
  both fields and rejects repeated or out-of-order tick IDs and repeated file
  hashes. It also requires the reported tick time to fall inside the running
  M15 bar and the last completed M15 bar to be adjacent. These are raw broker
  chart times, not a UTC conversion. This binds a relayed claim to one file and
  prevents simple replay;
  the hash and filename do **not** authenticate which terminal created it.
  The backend rejects a client-supplied terminal capture timestamp. A watched
  file remains UNAVAILABLE without a separately approved host-clock proof,
  observation/drift bounds, broker UTC/DST proof, source rights and comparison
  policy. With those server-owned approvals, the earliest macOS observation
  time is used conservatively for freshness, never as exact terminal capture.
  This local witness does not prove the
  broker's UTC offset or DST rule, file origin, or quote equality. Existing
  journal evidence lacking the new fingerprint fields cannot be reused; use a
  fresh owner-local journal for a later authorized integration test. Manual
  Start requires a fresh
  VERIFIED Check Now and an approved session gap; it observes subsequent
  ingests only while that gap holds in the same backend process. Stop and
  consent revocation cancel pending exports. Invalid/replayed broker input
  invalidates the previous snapshot and cancels the session and pending
  exports. Neither starts a scheduler.
- **Broker session gaps (MVP 1 stage 1A).** The MT5 chart series skips
  non-trading periods, so a genuine capture taken across a weekend or a daily
  break carries a completed M15 candle that is **not** adjacent to the running
  candle. The bridge previously rejected that file and reported
  `INVALID_SNAPSHOT`, which invalidated the broker source and cancelled the
  manual session, making an honest closed-market capture indistinguishable from
  a corrupt or tampered one. The bridge now relays such a capture together with
  the snapshot's own raw broker session schedule, and the backend decides:
  `BrokerEvidence` accepts the gap only when that schedule leaves **every**
  missing M15 candle outside a scheduled session, within a four-day bound.
  Both sides of that test are raw broker chart time and raw broker session
  seconds, so it establishes **no** UTC offset or DST rule. A gap the schedule
  does not account for is missing trading data and is still refused, which
  invalidates the source as before. An accepted gap is explicit evidence and
  never a comparison: `broker_freshness` returns the session-gap reason, so
  Check Now reports `UNAVAILABLE` with the gap, the manual session stops, and
  alert reservation and export stay closed. No intervening candle is
  synthesized and an older candle is never relabelled current. The website
  shows the running candle's broker time beside the closed one with the gap
  stated.
- No approved policy file is included. The engine performs **zero** provider
  requests from this route until `VSIGNAL_LOCAL_GOLD_APPROVED_POLICY` points
  to a separately reviewed local JSON policy. Its fields are the
  `ApprovedPolicy` contract in `services/engine/app/local_gold.py`: exact
  broker/server/symbol/M15, dated UTC/DST and host-clock proofs and validity window,
  provider/source-rights approval, bridge lag/quote/bar/reference age limits,
  OHLC difference bound, alert expiry, cooldown and monitor gap. Every number needs
  observed evidence and owner approval; H1 requires its own policy and code
  review. The existing PR #36 dual-feed gate is unchanged.
- `BrokerEvidence.chart_price_basis` preserves the snapshot's `BID` or `LAST`
  through JSON persistence and the website. Missing legacy basis is shown as
  unknown and cannot qualify; invalid values are rejected. Every approved policy
  must explicitly name `chart_price_basis`; older policies without it are invalid.
  A conflicting basis blocks Check Now acquisition, Start and alert reservation/export.
  Twelve Data reference candles are labeled `MID`, a distinct aggregate feed.
  Signed residuals are broker minus reference; absolute residuals retain the
  approved comparison bound. No midpoint or half-spread conversion is applied.
  The reference must be the latest completed UTC M15 bar at evaluation time,
  aligned with the canonical decision and broker bar. A boundary rollover expires
  the prior comparison even if its configured age limit has not elapsed. No older
  canonical decision is substituted to match broker evidence. These contract
  corrections approve no real timezone, rights, price or quote/spread policy.
- Check Now runs the accepted Twelve Data `CrossAssetAnalysisService.build`
  only after the policy and capture-observation gates. Only the clearly
  labeled synthetic demo fixture supplies capture UTC in this branch. It compares the exact completed M15 UTC
  interval, OHLC bound, quote and file freshness. The website displays
  `VERIFIED`, `MISMATCH`, `STALE` or `UNAVAILABLE` with separate broker and
  reference provenance. A status read never spends provider budget.
- An eligible new-candle final BUY/SELL requires VERIFIED, consent, device
  binding, a separately approved Bid/Ask-to-entry and spread policy, expiry,
  cooldown and the durable #36 decision tuple plus a
  one-alert-per-candle constraint. NO_TRADE is silent. Alert reservation and
  export are at most once. Check Now remains analysis-only; reservation can
  occur only on a new completed-candle broker event in a running manual
  session. Status, Start, reservation and export recheck tick, terminal capture,
  candle and reference freshness. There is no order or account access.
- Delivery stays `DISABLED`. A future separately authorized one-shot export
  reads the journal and writes a single terminal-local file; the MQL sender
  source has an undefined compile-time live gate and therefore cannot call
  `SendNotification` as supplied. Export is not delivery; an MT5 accepted
  send is not handset receipt. The UI does not offer pairing because no
  owner handset or MetaQuotes ID has been verified. The future interactive
  `mt5.local_gold_bind` command compares the handset and terminal IDs without
  echoing or storing them, then records only a salted fingerprint after the
  owner attests receipt of MT5's native Test. That attestation does not prove
  VSignal delivery. `device_bound` remains false outside synthetic tests.

## Stage 1A evidence record — observed broker capture, 2026-11-04

One owner-authorized manual `VSigMonexSnapshot` run was observed at code
`5a247dbe1f7c848251bb69e85fa3ea46de4d4c05`. The owner ran the script in their
own terminal, and that run wrote one new snapshot file into the terminal-local
`MQL5/Files` folder, as the script is designed to. The observation side was
read-only: `--watch` without `--post`, no bridge token present, zero provider or
broker requests, no write to the terminal or its data folder from this side, and
SAS StarEA, its chart and its configuration untouched. An earlier watch window
expired fail-closed and posted nothing. **No raw snapshot, witnessed evidence
JSON, account identifier, credential or local path is included in this change or
in `main`** — the record below is the evidence. That is a statement about this
change, not a claim that every historical object in the remote was purged.

**Verified — structural facts checked by code.** `BrokerEvidence` accepted the
real file. Identity `DEMO / Monex-Demo / XAUUSD.m / M15`, `chart_price_basis`
`BID`, completed M15 `05:00` plus 15 minutes equal to running `05:15` (no
session gap), the raw tick `05:23:03` inside the running candle, `bid` `3936.08`
and `ask` `3936.39`, and the OHLC invariants. The session schedule parsed as
`01:01`-`23:59` Monday to Friday in raw broker seconds, and the capture falls
inside those hours, so the gap path correctly did not engage. This is the first
confirmation of the accepted schedule handling against the terminal's real
field format rather than a synthetic fixture. Capture SHA-256
`7c48357ea35b803ab4ba97f16a22f0766e1587dbe28202738547e1194513fa46`.

**Observed — measurements, not rules.** Host observation window
`2026-11-04T03:23:01.716Z` to `2026-11-04T03:23:04.221Z`: 2.504087 s of wall
clock against 2.504035 s of monotonic time, a divergence of 51.6 us, so no
clock step occurred during the observation. The bridge read took 4.6 ms and the
file's mtime was 106 ms before it. Raw broker tick time minus that window falls
between `+1:59:58.78` and `+2:00:01.28`, an observed difference of about
`UTC+2` bounded to roughly +/- 1.3 s, measured against the Mac clock alone; no
time server was queried and that clock's absolute accuracy is unproven. This is
**one observation and not a DST rule**. It does not agree with the
near-three-hour difference referenced in
`docs/MT5_2B1_BROKER_TIME_FEED_COMPARISON_DESIGN.md`, and the two are not
comparable as evidence because the October capture carries no independently
verified UTC beside it. A dated broker rule covering both dates, or an
authoritative no-DST statement, is still required.

**`tick_time_msc_raw` is broker-time aligned; its UTC meaning is UNVERIFIED.**
Decoding the raw value as if it were Unix milliseconds reproduces the raw
server wall clock rather than an independent instant, so the field is aligned
to broker time and **no UTC may be derived from it**. The committed 2026-10-29
sample is self-consistent in the same way. The field stays useful only as the
anti-replay identity binding a relayed claim to one file.

**Checks at that code:** `pytest tests/local_gold -q` 48 passed, engine `ruff
check .` clean, `tests/mt5/test_snapshot_source.sh` passed, and the offline MT5
suite 16 passed.

**What this capture does not establish:** broker UTC offset or DST rule, a
trusted capture timestamp, quote age, feed equivalence, source rights,
comparison tolerance, terminal binary origin (the installed `.mq5` source
matches the reviewed commit apart from CRLF line endings; a source hash and a
binary hash do not prove what was compiled), or any readiness for alerts,
delivery or execution. `terminal_capture_utc` is `null` and quote freshness
stays `UNVERIFIED`, so it verifies no comparison.

## Stage 1A remaining blockers — owner approval required

Session-gap handling is resolved offline above. These remain **unresolved** and
no code in this branch claims otherwise:

- **No independently trusted capture instant.** `VSigMonexSnapshot.mq5` still
  records no UTC it can vouch for, so `terminal_capture_utc` is `null` and the
  backend rejects any client-supplied value. The only lower bound is the macOS
  watcher's observation window, which bounds when the **file appeared**, not
  when the tick was captured. A terminal-side capture record bound to an
  independently synchronized clock, with a reviewed anti-replay binding, needs
  its own design, owner approval and source review.
- **No dated broker UTC/DST rule, host-clock proof, source rights, freshness
  bounds or comparison tolerance.** `VSIGNAL_LOCAL_GOLD_APPROVED_POLICY` is
  absent, so Check Now performs zero provider requests and every state is
  `UNAVAILABLE`. One observed offset is not a DST rule.
- **No verified comparison.** One real capture has now been witnessed and
  validated for format, identity, session and candle structure (see the
  2026-11-04 evidence record above), but with no trusted capture instant, no dated
  broker time rule and no approved policy it verifies nothing: Check Now would
  perform zero provider requests and report `UNAVAILABLE`. A witnessed capture
  is not broker verification, and no run has exercised the gap path on real
  closed-market data.

## One controlled Web + handset UAT, after separate owner authorization

1. Confirm Twelve Data/Monex usage rights, A13 local access posture, exact
   demo/server/symbol, source file provenance and owner-only loopback binding.
   Demonstrate dated broker UTC/DST offset including relevant transition or
   authoritative no-DST evidence. Add a separately reviewed terminal-to-backend
   capture path that records independently trustworthy UTC at the same observation
   as the exact tick and completed M15 bar, with verified terminal origin and
   clock synchronization. A source review must establish how the terminal and
   independent clock are bound, how the owner-local bridge authenticates that
   record, and how replay is blocked across restarts. The current file hash,
   bridge read time, `TimeGMT`, and mutable mtime alone are insufficient. Verify
   the actual broker UTC/DST mapping independently; do not infer it from a
   single near-three-hour difference. Measure and approve M15 comparison and
   freshness/expiry/cooldown values; record the approval window and proof IDs.
2. On the owner-controlled handset and terminal, confirm the same MetaQuotes
   ID and user opt-in. The terminal's native **Test** proves only native
   MT5 push reachability. Run the interactive binding recorder only after
   owner-observed receipt;
   never place the ID in Git, a URL, or logs.
3. With the terminal available, verify a fresh demo snapshot and matching
   Twelve Data M15 completed candle on the website. Check Now and Start/Stop
   must show correct source, timestamps, Bid/Ask and verification state.
   Exercise wrong identity, DST ambiguity, stale/duplicate/corrupt files,
   source mismatch and NO_TRADE; each must suppress export.
4. Only then enable the sender in a separately reviewed, owner-approved
   terminal installation and run one eligible new BUY/SELL. Verify the exact
   message on the bound handset, not merely `SendNotification`'s return.
   Repeat the same candle, stop, restart and expiry checks to confirm no
   duplicate or delayed push. This is one complete owner Web + mobile UAT.

Auto Scheduled Monitoring remains MVP 2 and must reuse this path after MVP 1
acceptance. GitHub zero-step Actions jobs are CI infrastructure blockers,
not evidence that tests passed or failed.

## Controlled real-data engineering run — requires owner approval

Set `VSIG_MT5_DATA` to the exact path from **File → Open Data Folder** in the
owner's Monex-Demo terminal. Verify the source against the reviewed commit,
back up existing script files and witness a successful MetaEditor compile in
that terminal. Source and binary hashes alone do not prove binary origin.

```sh
export VSIG_REPO='/Users/viqahhh/Documents/ChatGPT/v signal/mvp1-offline-worktree'
export VSIG_MT5_DATA='PASTE_EXACT_OPEN_DATA_FOLDER_PATH'
test -d "$VSIG_MT5_DATA/MQL5/Scripts" && test -d "$VSIG_MT5_DATA/MQL5/Files"
git -C "$VSIG_REPO" rev-parse HEAD
git -C "$VSIG_REPO" diff --exit-code HEAD -- mt5/VSigMonexSnapshot.mq5
git -C "$VSIG_REPO" show HEAD:mt5/VSigMonexSnapshot.mq5 | shasum -a 256
umask 077
VSIG_BACKUP="$(mktemp -d /private/tmp/vsig-script-backup.XXXXXX)"
for n in VSigMonexSnapshot.mq5 VSigMonexSnapshot.ex5; do
  test ! -L "$VSIG_MT5_DATA/MQL5/Scripts/$n" || exit 1
  if test -f "$VSIG_MT5_DATA/MQL5/Scripts/$n"; then
    cp -p "$VSIG_MT5_DATA/MQL5/Scripts/$n" "$VSIG_BACKUP/$n"
  fi
done
cp -p "$VSIG_REPO/mt5/VSigMonexSnapshot.mq5" "$VSIG_MT5_DATA/MQL5/Scripts/"
cmp "$VSIG_REPO/mt5/VSigMonexSnapshot.mq5" "$VSIG_MT5_DATA/MQL5/Scripts/VSigMonexSnapshot.mq5"
```

Compile that file in MetaEditor, retain its success output and confirm it in
this terminal's Navigator. Then record the new binary's identity:

```sh
shasum -a 256 "$VSIG_MT5_DATA/MQL5/Scripts/VSigMonexSnapshot.mq5" "$VSIG_MT5_DATA/MQL5/Scripts/VSigMonexSnapshot.ex5"
stat -f '%m %z %N' "$VSIG_MT5_DATA/MQL5/Scripts/VSigMonexSnapshot.ex5"
```

Confirm demo server, XAUUSD.m chart, M15 and connection visually, with account
identifiers redacted. In one terminal start the watcher before the owner runs
the script **once** in MT5; it times out after 120 seconds and never launches
MT5 or posts by default:

```sh
cd "$VSIG_REPO"
umask 077
VSIG_EVIDENCE="$(mktemp /private/tmp/vsig-monex-witness.XXXXXX)"
date -u '+before %Y-%m-%dT%H:%M:%SZ'
PYTHONPATH="$VSIG_REPO" python3 -m mt5.local_gold_bridge --watch "$VSIG_MT5_DATA/MQL5/Files" > "$VSIG_EVIDENCE"
date -u '+after  %Y-%m-%dT%H:%M:%SZ'
cat "$VSIG_EVIDENCE"
```

**Evidence checklist:** source/installed/compiled hashes and compile log;
redacted demo/server/chart identity; Experts success filename; snapshot hash
and mtime; raw tick ID and broker time; Bid/Ask; adjacent completed/running
M15 OHLC; host UTC observation window, monotonic elapsed, bridge read window,
and `terminal_capture_utc: null`; macOS automatic-time evidence. The watcher
rejects ambiguous or invalid new files. A later read of an old file cannot
create a witnessed observation. Host time is independent of MT5 broker time,
but its absolute UTC accuracy still needs separate proof. One observed offset
does not establish a DST rule.

The `--post` option requires separate approval for a new watched run, loopback
backend and bridge token. After those approvals, with the token supplied from
the owner's private local environment and the approved backend bound to
127.0.0.1, start a **new** watch before one newly authorized manual run:

```sh
PYTHONPATH="$VSIG_REPO" python3 -m mt5.local_gold_bridge --watch "$VSIG_MT5_DATA/MQL5/Files" --post
```

Without an approved policy it records UNAVAILABLE
and spends no Twelve Data budget. Before enabling Check Now, approve broker
and provider source rights, UTC/DST mapping, host-clock proof,
observation/drift/freshness bounds and M15 comparison tolerance. Alerts also
require a separate Bid/Ask/spread policy, consent and device binding. No
production values are supplied. Verify A13 local
access and provider budget. Stop on wrong identity, disconnect, stale/replayed
file, clock anomaly or mismatch. Rollback after retaining private redacted
evidence: stop the watcher and restore exactly these two script files:

```sh
for n in VSigMonexSnapshot.mq5 VSigMonexSnapshot.ex5; do
  if test -f "$VSIG_BACKUP/$n"; then
    cp -p "$VSIG_BACKUP/$n" "$VSIG_MT5_DATA/MQL5/Scripts/$n"
  else
    rm -f "$VSIG_MT5_DATA/MQL5/Scripts/$n"
  fi
done
```

Do not change AutoTrading or SAS StarEA. Delivery remains DISABLED until
separate handset authorization and verification.
