# A11E — controlled forward smoke: external review checklist

**Status: `COMPLETE / ACCEPTED` (D197)** — accepted for
forward-observation machinery only; see section J. The per-gate
assessments below are the record as written during review and are not
revised by the acceptance. External reviewer: ChatGPT. Evidence packet:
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
- [x] **Endpoint pinned to a literal address (D192).** The smoke URL must
      name `127.0.0.1` with an explicit port. `other.test`,
      `db.localhost`, `localhost`, `[::1]`, `127.0.0.2`,
      `localhost.attacker.example`, private IPs, remote hosts and a Neon
      host are all refused — D191's host check accepted `*.test` and
      `*.localhost` while the container gate compared only the port, so a
      name whose port matched an approved container authorized a
      connection that never reached it.
- [x] Docker's published `HostIp:HostPort` must match that endpoint
      exactly; a wildcard bind (`0.0.0.0`, `::`) and an IPv6-only bind are
      both refused, and the refusal names the correct
      `-p 127.0.0.1:<port>:5432` flag.
- [x] The active Docker context must resolve to a local `unix://` socket;
      a `DOCKER_HOST` of `tcp://`, `ssh://` or `https://`, an unreadable
      context, a non-unix endpoint and a missing `docker` binary are all
      refused.
- [x] **Docker environment precedence (D193).** The effective endpoint is
      resolved by `docker context inspect` run with the same environment,
      so what is validated is what `docker inspect` will use. D192
      returned early on a unix-looking `DOCKER_HOST`, which
      `DOCKER_CONTEXT` can override, so a remote context alongside a local
      `DOCKER_HOST` passed while Docker talked to the remote daemon. With
      **both** set the gate now refuses outright — Docker documents
      `DOCKER_CONTEXT` as winning while the CLI observed here reported
      `DOCKER_HOST` winning, and that disagreement is version-dependent.
      The conflict is refused before `docker` is even located, and the
      injected environment is proved to reach the resolving subprocess.
- [x] Ordering: the endpoint check precedes any Docker inspect, and the
      context check precedes it too — asserted with stubs that fail the
      test if Docker is consulted for an alias URL or a remote context.
- [x] Second gate: the **instance** must prove it is disposable, because a
      local address can be a tunnel — no managed-provider settings, an
      explicit operator-stamped marker, and empty accepted production
      stores, each failing closed (D189, P1-2).
- [x] **Instance identity (D191, replacing D190's refuted gate).** D190
      trusted a custom PostgreSQL configuration parameter as proof the
      server had been launched by this run. **It is not one** — two-part
      custom placeholders are client-settable via `SET`, `set_config()`
      and `PGOPTIONS`, reproduced against a real token-less PostgreSQL 16
      container where the D190 gate accepted a server never launched with
      the parameter. The identity proof is now **Docker Engine
      provenance**, consulted out of band from the database connection:
      the named container must exist, be **running**, carry
      `com.vsignal.a11e.disposable=true`, run an **approved `postgres:`
      image** (so a `socat`/`pgbouncer`/SSH tunnel container publishing
      5432 is refused), and **publish the exact localhost port** the smoke
      URL targets. Unverifiable provenance — no `docker` binary, no
      daemon, unknown container, timeout, unparseable output — is a
      refusal, never a pass.
- [x] The identity gate runs **before the first database connection**, so
      a refusal costs no connection, no write and no provider request —
      asserted with stubs that fail the test if an engine or client is
      created.
- [x] All five database-touching subcommands reach the gate, asserted
      structurally.
- [x] The correlation token is retained but **demoted**: absence is not
      fatal, presence is never sufficient, and a mismatch on both sides is
      still refused. A test pins that the in-database verifier is not the
      identity decision.
- [x] Verified against real containers: approved/accepted; `PGOPTIONS`
      spoof refused; running `alpine:3` publishing 5432 refused on image;
      stopped container refused; wrong published port refused; unknown
      container refused; Docker-absent refused.
- [x] No refusal message names another container, a URL or a secret.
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

## F2. Run #2 live evidence (2026-10-27)

- [x] Entry gate re-verified: HEAD `dcd90e9`, CI `40469224745` success.
- [x] New disposable container, `127.0.0.1:55062` published explicitly,
      labelled, approved image; all five gates passed before any request.
- [x] Fresh Run #2 ledger; **6 / 12** requests, every one metered at the
      transport, **no unmetered diagnostic call**. Run #1's 12/12 ledger
      preserved byte-for-byte (sha256 `877a9e97…bc6b087f`).
- [x] Real cross-asset `TRACKED_SIGNAL` sealed (`0a9b7977…`), EURUSD M5
      BUY, causal cut correct (anchor closes 12:55, sealed 12:55:37, first
      admissible 13:00).
- [x] **11 genuine Twelve Data closed bars ingested** (13:00–13:50), sole
      provenance `TWELVE_DATA`, none synthetic or interpolated.
- [x] **Market-time ordering demonstrated live**: 13:00 arrived after
      13:05–13:25 yet evaluation ran 13:00 → 13:05 → 13:10.
- [x] A blocking absence stayed uncertainty: `SESSION_UNVERIFIED` for the
      absent 13:00 key, no `GAP_RECORDED`, no coverage, evaluation refused
      to pass it; the gap cleared when the provider backfilled.
- [x] **Contract-valid terminal resolution**: `PRIMARY: SL_HIT`,
      `RESOLVED`. Verified against the real bar — 13:10 low 1.11474
      breached the sealed stop 1.1148943 while its high 1.11526 never
      reached the target 1.1163103, so there is no same-bar ambiguity.
- [x] Late evidence never reopened the terminal state: 8
      `LATE_EVIDENCE_IGNORED`, evaluation stopping at 13:10.
- [x] Replay reconstructs every state offline; 27 events gapless `1..27`;
      digest `59b310a1…0c4a8c5c` identical across **three** replays.
- [x] **No performance claim.** One stopped-out observation is not an
      accuracy, profitability or expectancy figure, and none is published.
- [x] Attempt 1's evidence was **destroyed by implementer error** (the
      focused suite was pointed at the live smoke database, whose fixtures
      truncate the forward stores). Recorded as destroyed, not claimed; a
      structural guard now refuses an endpoint that is also
      `VSIGNAL_TEST_DATABASE_URL`, with a regression.
- [x] **Event-level evidence committed and independently verifiable
      (D195).** The Run #2 store was recovered from a surviving anonymous
      Docker volume, copied before inspection so the original was never
      mutated, and exported through the operator's own gates to
      `artifacts/a11e/run2_event_stream_export.json` — the sealed signal
      and every persisted field of all 27 events, deterministic, with no
      credential or provider payload. `verify-export` recomputes the
      digest **offline, no database and no provider**: `59b310a1…`
      matches the published value and `RESOLVED / PRIMARY: SL_HIT` with
      11 ingested and 3 evaluated keys is re-derived from the file alone.
      Nothing was reconstructed from prose; no provenance invented.
- [x] Export-then-verify is now required **before any container cleanup**.
- [x] **The fixture guard is fail-closed (D196).** D195's version ended in
      `except Exception: return False`, so any failure to inspect
      *authorized* the migration and `TRUNCATE`. Absence must now be
      **positively established**: existence is read from the catalog via
      `to_regclass` (no `SELECT` privilege on the marker needed — verified
      against a role denied `SELECT` that still sees the table), the table
      **existing at all** disqualifies whether or not it holds rows, and
      every failure or ambiguity aborts before any migration or
      truncation. A marker-free database is still accepted.
- [x] Regressions for all four required cases — marker present, marker
      **empty**, **insufficient marker-table privilege**, and metadata
      inspection failure (nothing listening / unparseable URL /
      nonexistent database) — each running a **real pytest subprocess**
      and asserting the seeded forward signal and the marker **survived**.
- [x] **The destructive fixture refuses a smoke database itself (D195).**
      `tests/forward_tracking/conftest.py` detects a non-empty
      `a11e_disposable_marker` and exits before migrating or truncating,
      deleting no row and dropping no marker; checked at session start and
      before each per-test truncation. Proved with a real pytest
      subprocess in which both the marker and a seeded signal survive, and
      an unreadable database is correctly not treated as a smoke target so
      ordinary runs are unaffected.
- [x] The inverted stop/target comparison in the D194 prose was corrected
      and the correction disclosed in place; prices, observation and
      `SL_HIT` unchanged.
- [ ] *External:* Run #2 evidence independently audited.

## G. Gates NOT met — recorded as limitations, not passes

- [ ] Crypto v3 live observation — **BLOCKED**, `api.binance.com`
      unreachable (TLS blocked at the network level; DNS resolves and
      general egress works). Still true after Run #2.
- [x] A real closed bar ingested on any surface — **Run #2: 11 bars.**
- [x] A bar evaluated against barriers — **Run #2: 3 evaluated.**
- [x] A forward outcome resolved — **Run #2: `SL_HIT` / `RESOLVED`.**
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

- [x] 101 focused A11E tests; 752 focused `forward_tracking`; 160
      `tests/trading_modes`; 830 crypto v3 / cross-asset / multi-strategy;
      955 A10 historical; full engine suite **4,670 passed, 0 skipped**
      against disposable PostgreSQL.
- [x] `ruff check .` clean; `git diff --check` clean.
- [x] CI green on the final implementation SHA.
- [ ] *External:* results independently reproduced.

## J. Acceptance — recorded at D197

- [x] A11E live-smoke evidence judged sufficient **for
      forward-observation machinery only**, by the owner on 2026-10-27.
- [x] A11E **`COMPLETE / ACCEPTED`** (D197), with Run #2 Attempt 1's
      destroyed event store as a documented historical exception and the
      section-G gates below retained as untested.
- [x] Merge authorization given; PR #23 merged at
      `8603b8b0488578a25cfd0ee92b60f3f05fad6f04`, post-merge CI
      `40534850136` success.
- [x] A11 overall **`COMPLETE / ACCEPTED`**; A12 unlocked for **design
      only**; A13 `LOCKED / FUTURE`.

> The unchecked boxes in section G remain unchecked on purpose. They are
> the scope the acceptance explicitly does **not** cover, and they are not
> retroactively marked done.

> A11E must **not** be marked complete because the offline tests or CI
> pass. The live gates in section G are unmet, and the author's verdict is
> `BLOCKED — EVIDENCE INCOMPLETE`.
