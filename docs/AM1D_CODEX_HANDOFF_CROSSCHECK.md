# AM1D — Codex local-host handoff, cross-checked

Codex's operational results of 16 Nov 2026 are recorded here as **reported
operations, not as passed gates**. Nothing below re-enrolled a host, rotated a
token, repeated a smoke test, touched Codex's worktree, or changed an execution
gate. No live broker call and no new approval were made.

## Corroborated by local evidence

* `~/.config/vsignal/` is `drwx------`; `agent-secret.json` is `-rw-------`
  (0600), 175 bytes. **Its contents were not read**, and neither operator
  script embeds a literal credential.
* `relay-agent-readonly.py` is exactly what the handoff describes: a bounded
  heartbeat + Demo-state relay that refuses unless the saved `device_id`
  matches the live fingerprint, the token is ≥32 chars, and
  `HOST_DEMO_COMMAND_AUTHORIZED`, `HOST_DEMO_SMOKE_REVIEW_ID` and
  `HOST_MOBILE_SEND_AUTHORIZED` are all falsy.
* The HTTP 403 after expiry is authorization enforcement working. The relay
  carries no renewal path, so recovery inside a new window is the designed
  behaviour, not a token or identity repair.

## Contradictions the handoff should not carry forward

**1. The account relay requires `EnableFullBookExport=true`.** The handoff
states `EnableFullBookExport=false`. `relay-agent-readonly.py` exits with
"Read-only bridge inputs are not prepared" unless the bridge inputs contain
`EnableFullBookExport=true`, because the account state the relay publishes is
written only by `VSigDemoBridge.ExportState()`, which that input gates.

So `/gold` showing `****258` and `$9,934.95` means full-book export **was on**
for that window. "Relay worked" and "full-book export OFF" cannot both be true
at the same instant. If it is `false` now, that is consistent with the expired
approvals — and the relay will refuse until it is turned on again, which is
itself an authorization decision.

**This does not affect Auto Monitoring.** Candles never come from
`ExportState()`; they come from `VSigGoldAutoSnapshot`. Full-book export should
stay off for a monitoring UAT.

**2. The account relay and Auto Monitoring are mutually exclusive by design.**
The relay aborts when the backend reports `monitoring` as anything other than
`{"M15": false, "H1": false}`. The two cannot be exercised in one window, and
the relay is explicitly "never candles or sends".

**3. `BrokerUtcOffsetSeconds=7200` is asserted, not proven.** The relay
hard-checks UTC+2 against the bridge inputs. No dated DST evidence for
`Monex-Demo` exists in the repository, and G3 remains NOT GRANTED. A wrong or
DST-shifted offset maps completed candles to the wrong bar.

## G2 readiness — verified, as instructed

**Not ready.** `docs/LOCAL_GOLD_MVP2_DESIGN.md` §11.3 is authoritative and
records **G1 NOT GRANTED and G2 NOT GRANTED**, along with G3–G7 and D4/D4a/D5.
Observing `VSigGoldAutoSnapshot` attached to M15/H1 and `VSigDemoBridge` on M1
is an operational fact; it is not an approval record and does not grant a gate.
The "existing G2" wording in `mt5/README.md` referred to the redacted
2026-10-29 regression **fixture**, not to a granted gate, and read as
authorization. Corrected in this change.

Also unresolved from AM1C: the committed `VSigGoldAutoSnapshot.ex5` matches its
recorded SHA-256 (`c599af4c…`), but the `.mq5` no longer does — `69c6a96`
changed `TIMER_SECONDS` 5 → 1 after `6be503d` committed the binary, and it was
never recompiled. **Do not edit the `.mq5`**: that changes its SHA and destroys
the remaining evidence chain.

## Focused safety fixes made

1. **Restored a disabled safeguard.**
   `test_the_clock_cannot_be_reached_from_the_http_surface` was failing only
   because `check()` gained `market_data_provenance`, so a *real* future leak
   of a clock, bar or watermark into the HTTP surface would have been
   indistinguishable from that benign failure. The allow-list now includes the
   parameter, requires it keyword-only and `str`, and the test additionally
   rejects **by name** any parameter containing `clock`, `now`, `time`, `bar`
   or `watermark`, so widening the signature fails here instead of passing
   quietly.
2. **Removed an authorization ambiguity** from `mt5/README.md` (above).

### Deliberately not changed

`test_provider_delay_uses_completion_time[quote-expired]` still fails, and is
left failing on purpose. `69c6a96` judges broker freshness at
`capture_checked_at` — the instant before the provider call — so a quote past
`max_quote_age_seconds` *at decision time* can still return `VERIFIED`. It is
not an unbounded fail-open: `check()` enforces `broker_freshness` before the
fetch, and a slow fetch trips reference freshness at post-fetch `now`. But
between those two bounds the code and a committed test assert opposite
contracts. Choosing one is a safety-contract decision for the owner, not an
integration cleanup, and a red test is the correct signal until it is made.

## What remains for an authentic M15/H1 Auto Monitoring UAT

1. Grant and **record** G1 and G2 (owner, device, charts, interval, expiry,
   revocation), and recompile `VSigGoldAutoSnapshot.ex5` so binary and source
   agree — or consciously accept the 5-second binary.
2. Resolve the quote-freshness contract above.
3. **G3**: dated `Monex-Demo` UTC/DST evidence for the 7200 s offset, plus the
   host-clock proof. Not inferred from one observed difference.
4. Twelve Data and Monex source rights for the reference requests.
5. Approve a bounded session on an in-force `ApprovedPolicy`:
   `monitoring_session_id` + `max_session_provider_requests` (≤8 h window). A
   LIVE observation without both is refused `SESSION_NOT_APPROVED`.
6. `VSIGNAL_MT5_CANDLE_UAT=LOCAL_READ_ONLY` with the agent run against
   `--mt5-files`; without it the agent answers `REAL_CAPTURE_NOT_AUTHORIZED`.
7. Turn the account relay **off** for the window (it refuses while monitoring
   is on) and leave `EnableFullBookExport=false`.
8. **No approved `max_price_delta`.** Monex is BID/LAST, Twelve Data reference
   is MID, no conversion is applied. Expect `MISMATCH`; harvest
   `signed_price_differences` as the evidence for setting the bound. Do not
   widen the bound to manufacture `VERIFIED`.

Expected honest outcome of the first UAT: captured candles recorded
`CAPTURED_UNVERIFIED` / `MISMATCH`, with measured BID-vs-MID residuals. That is
success for this UAT.

## What remains after that, for Gate 4 Demo execution

Gate 4 is **not** reachable from the above and must not be bundled with it.
Auto Monitoring must first produce verified candles, which needs items 1–8 and
an approved `max_price_delta`. Then, separately: G4 (quote/spread policy), G5
(owner-attested device binding), G6 (one authorized real-broker monitoring
window), D4/D4a (dated session calendar and the capture to gather it), D5
(`max_consecutive_mismatches`, `max_missed_bars`, `max_provider_calls_per_day`),
and a separate reviewed order approval with explicit maximum volume and loss.

The three modes stay ordered and separate: **Manual Monitoring** works today;
**Auto Monitoring** is the subject of this UAT; **Auto Trading** stays off, with
execution DISABLED and the kill switch engaged. The expired
`DEMO_TRANSPORT_SMOKE` preview (BUY 0.01 XAUUSD.m, 3868.55 / SL 3864.55 /
TP 3874.55, planned loss $4.22, blocked by the kill switch, no order sent) is
evidence that the preview and kill-switch path behave; it authorizes nothing
and is not carried forward.
