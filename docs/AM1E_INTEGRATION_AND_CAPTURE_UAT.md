# AM1E — minimum integration, and the capture-only M15/H1 UAT handoff

Owner decision recorded: **use the approved D2 5-second EA baseline for the
first monitoring UAT.** The unapproved 1-second source is not used.

Offline only. Nothing here compiled, installed, attached or ran an EA, called a
provider or a broker, pushed, merged or deployed.

## 1. Integration into the f7bba06 lineage — already minimal, no merge needed

`integration/am1c-auto-monitoring` is a **linear descendant of f7bba06**, not a
parallel line, so there is nothing to merge and no blind merge to avoid:

```
f7bba06 (canonical)
  └─ 22d4c99  docs: AM1 is fully superseded by the f7bba06 baseline
     └─ 02cd423  restore a disabled safeguard, remove a G2 ambiguity
        └─ 57990d8  separate execution-time quote freshness from capture validity
```

Everything f7bba06..HEAD touches:

| File | What |
|---|---|
| `app/local_gold.py` | the quote-freshness contract |
| `app/local_gold_auto.py` | one call site gains `now=` |
| `app/api/local_gold.py` | one call site, one refusal field |
| `tests/local_gold/*` (3 files) | regressions for the above |
| `docs/*` (3 files), `mt5/README.md` | records |

**Codex's host and trading infrastructure are untouched.** No change to host
enrolment or identity, device binding, host tokens, heartbeats, the broker
relay, the account-book export, the execution gate, the kill switch, StarEA, or
any approval record. The diff contains no file under the host, relay or
execution paths at all.

So the integration *is* the branch. Landing it on the canonical lineage is a
fast-forward when the owner chooses to take it; nothing further is required
here, and no new monitoring architecture was introduced.

## 2. Reusing the approved 5-second binary — no recompile

The committed binary was built from commit 4f5b9a2, whose source is the
**approved D2 5-second baseline**. Commit 69c6a96 later changed the source to
1 s without a recorded re-approval, which is what put source and binary out of
step.

Per the owner's decision the source is restored to 4f5b9a2's exact bytes
(`git checkout 4f5b9a2 -- mt5/VSigGoldAutoSnapshot.mq5`), which is the whole
of the difference:

```
-const int TIMER_SECONDS = 1;
+const int TIMER_SECONDS = 5;
```

plus the comment above it, which again cites D2 as approved.

Provenance after the restore:

| Item | Value |
|---|---|
| `VSigGoldAutoSnapshot.mq5` SHA-256 | `2cd2f8510c7b396db75444e10b765924091b8fa0c1772993ee8e3114a581c375` |
| Source SHA-256 recorded in `VSigDemoBridge.compile.txt` | the same |
| `VSigGoldAutoSnapshot.ex5` SHA-256 | `c599af4c33cddaaa425359b75c7380d5f8c79e389eec7bef48a963694b367a9e`, 33694 bytes |
| `.ex5` SHA-256 recorded in the manifest | the same |

Source, binary and manifest now agree. **No recompile is needed**, and none
should be done: rebuilding would produce a new binary with no added evidence.

### A note for later, not a blocker for this test

69c6a96's stated reason for 1 s was that one-second polling bounds the
challenge-to-capture delay under the quote-age policy. That concern is real,
but it applies to `compare()` / `check()`, where `broker_freshness` requires
both the capture observation and the tick to be within
`max_quote_age_seconds`. With a 5 s timer the capture can be up to one timer
period old before the host even reads it.

It does **not** apply to the test below, because a capture-only UAT never
reaches `compare()` (see §4). If full monitoring later shows captures failing
freshness at 5 s, that is the moment to revisit D2 — with evidence from this
test rather than ahead of it.

## 3. What the evidence is, and what it is not

These are four different things and only the first two exist today:

| | Status |
|---|---|
| **Historical G1 evidence** — a 2026-11-13 build of source `2cd2f851…` in an isolated MetaEditor/Wine scratch setup, 0 errors 0 warnings, recorded in `VSigDemoBridge.compile.txt` with both SHAs | **Exists.** A record of a past build. |
| **Observed EA attachment** — earlier MT5 screenshots showing the EA on M15/H1 charts | **Exists.** An observation of a past terminal state. |
| **A formal G1 grant** — owner authorization to compile | **NOT GRANTED** (`docs/LOCAL_GOLD_MVP2_DESIGN.md` §11.3) |
| **A formal G2 approval** — owner authorization to install and attach | **NOT GRANTED** (§11.3) |

A build record is not a grant, and a screenshot of an attached EA is not an
approval to attach one. The first two do not advance the second two by
themselves; they only mean that, if G1 and G2 *are* granted, the artefact to
install is already built and its provenance is checkable.

Because the binary is reused rather than rebuilt, **G1 need not be exercised at
all for this test** — nothing will be compiled. G2 is still required, because
installing and attaching the EA is exactly what G2 governs.

## 4. The bounded capture-only UAT

**Goal:** prove the authentic chain end to end for **one completed M15 candle
and one completed H1 candle** — EA → snapshot file → bridge → host relay →
engine `/evidence` → stored broker evidence — with real XAUUSD.m data, and with
no reference provider, no comparison, no decision, no alert and no order.

### How it stays capture-only, by configuration alone

`POST /api/local/gold/evidence` validates the capture, consumes the
single-use challenge and calls `journal.ingest()` **before** any policy is
consulted. Only afterwards does it read the approved policy, and only if that
policy exists *and* its validity window is live *and* `refresh_running`
succeeds does it call `check()` — the one path that fetches Twelve Data.

So: **leave the approved-policy environment variables unset** —
`VSIGNAL_LOCAL_GOLD_APPROVED_POLICY` and
`VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY`. With no policy loaded, `_policy_for()`
returns `None`, the route sets running false and returns status. Evidence is
stored; `check()` is unreachable; no provider call can occur.

This needs no code change, no new flag and no new architecture. It is the
existing fail-closed behaviour used deliberately.

Reinforcing, not relied upon: execution stays DISABLED, the kill switch stays
engaged, Algo Trading stays OFF, mobile send stays off, and
`EnableFullBookExport` stays `false` (it gates `ExportState()`, the account
book, never `CopyRates`).

### Procedure

1. **Owner grants G2** for this window only — install and attach — and records
   it in §11.3 with the date and the `.ex5` SHA it covers.
2. Verify `shasum -a 256` of the `.ex5` equals `c599af4c…` before copying, and
   again in the terminal's `Experts` folder after copying.
3. Attach to the **isolated VSignal MT5**, never the StarEA terminal, on a
   chart of its own: `XAUUSD.m`, period matching `SNAPSHOT_PERIOD`. One
   instance for M15, one for H1. `OnInit` refuses any other symbol or period.
4. Capture the `VSignal auto snapshot observing XAUUSD.m …` Experts log line
   as the attach record.
5. Start the bridge and host relay with the policy env vars **unset**, and with
   the M15 and H1 journal paths distinct (the engine refuses a shared file).
6. Let one completed M15 candle and one completed H1 candle pass. The H1 bar
   sets the window length, so expect up to ~1 h.
7. Stop the EA and the bridge. Detach.

### What counts as a pass

- Exactly one evidence row per timeframe for the intended candle, `/evidence`
  returning 200.
- `closed_open_server` equals the intended completed bar for that timeframe.
- `chart_price_basis` is `BID`; OHLC and bid/ask are the terminal's own values.
- The capture challenge was issued, echoed and consumed once; a replay is
  refused 409.
- `verification` is **not** `VERIFIED` anywhere, and no alert row exists —
  correct, because nothing was compared.
- No outbound request to Twelve Data in the window.

A refusal is a result, not a failure: `409 duplicate or out-of-order` and
`422 invalid broker evidence` are the ingest contract working.

## 5. Blockers that actually prevent this test

1. **G2 is NOT GRANTED.** The EA must be installed and attached to capture
   anything. This is the only hard blocker.
2. **A bridge/host authorization window** covering the capture period. The
   previous read-only UAT approval expired — Codex saw the expected HTTP 403.
   The relay must be authorized for the window, or the host will refuse.

Not blockers for this test, and listed so they are not mistaken for some:

- **G1** — not exercised; the approved 5 s binary is reused.
- **The BID/MID basis question** — unresolved, but it only affects
  broker-vs-reference comparison. Nothing is compared here.
- **`max_quote_age_seconds` vs the 5 s timer** — `compare()` only; see §2.
- **`EnableFullBookExport=false`** — gates the account book, not candles.
