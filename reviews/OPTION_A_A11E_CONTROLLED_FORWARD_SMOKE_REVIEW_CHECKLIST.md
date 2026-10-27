# A11E — controlled forward smoke: external review checklist

**Claimed status: `IMPLEMENTATION / REVIEW PENDING`, live run
`BLOCKED — EVIDENCE INCOMPLETE`. A11E is NOT accepted and is NOT
self-accepted.** External reviewer: ChatGPT. Evidence packet:
`docs/A11E_CONTROLLED_FORWARD_SMOKE.md`.

Author-side boxes record what the implementer verified. **Every
external-review and acceptance box is deliberately left unchecked.**

---

## A. Entry gate

- [x] Post-merge `main` CI `40367277320` = completed/success for exact
      `f312c24602b06829207d2f71ed38825d84ffefca` (engine + web).
- [x] Branch `a11e-controlled-forward-smoke` forked from that SHA; no
      duplicate branch, issue or PR created.
- [x] A11D remains `COMPLETE / ACCEPTED` (D187); A11A/B/C untouched.
- [ ] *External:* entry gate independently re-verified.

## B. Operator safety envelope

- [x] Default dry run: `observe`/`advance` exit without `--live`, before
      the database URL is read or a client is built (test asserts both).
- [x] A live run requires a positive `--budget`.
- [x] Budget charged **inside the transport**, before the request is sent.
- [x] The reservation is **durable before the transport runs**: appended,
      `fsync`ed and committed under an exclusive `flock`, so an
      interrupted process still leaves its attempt counted and two
      concurrent operator processes cannot overspend one ledger (D189,
      P1-1; proved with real subprocesses, and the test fails when the
      lock is removed).
- [x] A failing response (429) and a transport exception both cost budget.
- [x] Internal pagination charged per page (3-page Binance test).
- [x] Budget fails closed when exhausted; the refused attempt is not sent.
- [x] A cap above the frozen ceiling of 12 is refused; negative refused.
- [x] Spend persists across operator invocations via the ledger, so the
      ceiling is a run-level ceiling and not a per-process one; the ledger
      is now mandatory rather than optional.
- [x] `BudgetExhausted` derives from `BaseException` so the accepted
      `except Exception` acquisition handler cannot absorb it into a false
      `EVIDENCE_UNAVAILABLE` event — found by test, fixed, regression kept.
- [x] Budget exhaustion leaves **no** durable event (test asserts an empty
      event stream afterwards).
- [ ] *External:* budget accounting audited against the real ledger.

## C. Database isolation

- [x] Target read only from `VSIGNAL_SMOKE_DATABASE_URL`; every engine,
      session and connection scoped to it. The ambient `DATABASE_URL` is
      **never connected to** — it is loaded by `app.config.settings` at
      import as for any engine command, so "never read" was inaccurate and
      was corrected in D189; `preflight` no longer accesses it at all.
- [x] Second gate: the **instance** must prove it is disposable, because a
      local address can be a tunnel — no managed-provider settings, an
      explicit operator-stamped marker, and empty accepted production
      stores, each failing closed (D189, P1-2).
- [x] **Instance identity (D190, P1-2 final).** The server must present
      the provisioning token it was **started** with
      (`-c a11e.instance_token=…`), matching `VSIGNAL_SMOKE_INSTANCE_TOKEN`
      by constant-time comparison. An empty, non-managed, fully migrated
      production-like database behind a local forward satisfies every other
      predicate and is refused by this one. Verified against three real
      containers: token-provisioned (accepted), token-less (refused, and
      **no marker created**), mismatched token (refused). A short, missing
      or empty expected token is refused, so the proof cannot be opted out
      of. Stamping checks the identity **before** any DDL, asserted with a
      connection stub that fails on `CREATE`/`INSERT`. All five
      database-touching subcommands reach the gate, asserted structurally.
      The token is never printed — only a 12-character fingerprint.
- [x] Host allow-list: `localhost`, `127.0.0.1`, `::1`, `*.localhost`,
      `*.test` accepted; a Neon host, any other remote host, a private IP
      and `localhost.attacker.example` all refused.
- [x] An empty or unparseable URL fails closed rather than open.
- [x] The refusal message contains neither the password nor the URL.
- [x] The guard runs before any write **and** before any outbound request.
- [x] The run used a throwaway container on `127.0.0.1:55010`, removed
      afterwards.
- [ ] *External:* isolation independently confirmed.

## D. Redaction

- [x] The ledger stores method, host, path, outcome, timestamp — nothing
      else (schema asserted by test).
- [x] No query string recorded, where provider API keys travel.
- [x] No header or body recorded.
- [x] A provider exception is recorded by class name only, so a message
      quoting the full URL cannot leak a key (test uses a leaky message).
- [x] The committed ledger and evidence report scanned for
      credential-shaped tokens: none.
- [x] The production database host is printed nowhere — classification
      only.
- [ ] *External:* artifacts independently scanned.

## E. No new surface, provider or policy

- [x] No new provider adapter. Crypto reuses `BinanceSpotProvider`;
      cross-asset reuses `TwelveDataCrossAssetProvider` with an injected
      counted client, the same injection the existing provider tests use.
- [x] The cross-asset shim serves the one verified Twelve Data intraday
      cell and refuses `CTRADER`/`MASSIVE`/`FMP`/`ALPHA_VANTAGE` and any
      capability without a timeframe (tests).
- [x] Both plans are frozen constants; no symbol, instrument, timeframe,
      style or strategy flag exists on the command line (tests).
- [x] The frozen cross-asset cell is asserted to be a genuinely verified
      `INTRADAY_CANDLES` capability, and not `D1`.
- [x] No provider endpoint substituted. Binance regional mirrors were
      **not** used, so crypto is recorded untested rather than re-routed.
- [x] No migration, schema change, column or table;
      `0006_a11b_forward_tracking` remains the forward revision.
- [x] No scheduler, worker, polling loop or autonomous retry; one
      acquisition attempt per invocation.
- [x] No change to analysis, strategy, risk or session policy; no
      lower-timeframe inference; no synthetic, interpolated or
      forward-filled bar.
- [x] A boundary test asserts no accepted `app/forward_tracking` module
      imports the A11E smoke primitives.
- [ ] *External:* diff audited for scope creep.

## F. Live evidence actually obtained

- [x] One genuine cross-asset `TRACKED_SIGNAL` sealed from a real live
      decision: `581375ef…ffcf8a63`, EURUSD M5, `forward-signal-v0.1`.
- [x] Causal cut observable and correct: analysis bar opens 17:35 / closes
      17:40, sealed 17:44:31, first admissible canonical key 17:45:00.
- [x] A pre-close `advance` made **zero** provider requests and wrote
      nothing — the D184/D186 rule confirmed live.
- [x] A post-close `advance` made exactly one request; the provider
      returned no bar for the owed key; the resolver recorded
      `SESSION_UNVERIFIED` and **no** coverage, **no** gap, **no**
      fabricated outcome.
- [x] The retry appended 0 events — idempotent.
- [x] Replay reconstructs every observed state offline from the
      append-only stream; sequence gapless; digests published.
- [x] The stream digest binds **all** persisted event facts — evidence
      OHLC, provider, `provider_as_of`, coverage window and watermark,
      target level and state, lifecycle state, data semantics, acquisition
      identity, idempotency key — with a regression proving each material
      change alters it (D189, P2-1). `recorded_at` is the one deliberate
      exclusion, being an append wall-clock rather than an evidence fact.
      **The digests published in the D188 evidence report were produced by
      the narrower D188 formula and do not match the current one**; that is
      stated in the report rather than silently restated.
- [x] 12 / 12 requests, ceiling never exceeded, then failed closed.

## G. Gates NOT met — recorded as limitations, not passes

- [ ] Crypto v3 live observation — **BLOCKED**, `api.binance.com`
      unreachable (TLS blocked at the network level; DNS resolves and
      general egress works).
- [ ] A real closed bar ingested on any surface.
- [ ] A bar evaluated against barriers.
- [ ] A forward outcome resolved (TP / SL / EXPIRED / AMBIGUOUS).
- [ ] `ACQUISITION_COVERAGE` observed live.
- [ ] `GAP_RECORDED`, `EVIDENCE_CONFLICT` or mixed provenance observed
      live.
- [ ] cTrader-verified cells exercised — host unreachable.
- [ ] The Twelve Data intraday-lag hypothesis confirmed.
- [ ] The route-level hook exercised live — deliberately not run, because
      it resolves its engine from the protected production database.

## H. Explicitly out of scope and absent

- [x] No trading accuracy, profitability, PnL, TP-vs-SL, Resolution Rate
      or Signal Coverage figure is published anywhere.
- [x] No performance UI, public performance API, analytics or metric.
- [x] No A12 or A13 functionality.
- [x] No trade, order or position; no trading endpoint called.
- [x] No research dataset or holdout access; no A10 replay.
- [x] A10 sealed evidence byte-identical at `6c362468…d912a8c`.
- [x] No production runtime flag, deployment or configuration changed;
      `VSIGNAL_FORWARD_TRACKING_ENABLED` never set.

## I. Verification run

- [x] 57 focused A11E tests; 708 focused `forward_tracking`; 160
      `tests/trading_modes`; 830 crypto v3 / cross-asset / multi-strategy;
      955 A10 historical; full engine suite **4,626 passed, 0 skipped**
      against disposable PostgreSQL.
- [x] `ruff check .` clean; `git diff --check` clean.
- [x] CI green on the final implementation SHA.
- [ ] *External:* results independently reproduced.

## J. Acceptance — reviewer only

- [ ] A11E live-smoke evidence judged sufficient.
- [ ] A11E `COMPLETE / ACCEPTED`.
- [ ] Merge authorization.

> A11E must **not** be marked complete because the offline tests or CI
> pass. The live gates in section G are unmet, and the author's verdict is
> `BLOCKED — EVIDENCE INCOMPLETE`.
