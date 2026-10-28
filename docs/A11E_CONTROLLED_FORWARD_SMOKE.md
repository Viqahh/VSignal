# A11E — controlled forward smoke: runbook and evidence report

**Status: `COMPLETE / ACCEPTED` (D197).** Owner acceptance and merge of
PR #23 on 2026-10-27, merge commit
`8603b8b0488578a25cfd0ee92b60f3f05fad6f04`, post-merge CI `40534850136`
completed/success with both Vercel projects green.

The acceptance covers **forward-observation machinery only**: the live
Twelve Data `EURUSD M5` observation below, 11 closed bars ingested and 3
evaluated, `RESOLVED / PRIMARY: SL_HIT`, the 27-event export with a
reproducible digest, and a Run #2 budget of 6/12. **Run #2 Attempt 1's
lost event store is an accepted, documented historical exception** — its
evidence is not reproducible and is not claimed. **Crypto v3 live
observation and live `ACQUISITION_COVERAGE`, `GAP_RECORDED`,
`EVIDENCE_CONFLICT` and mixed provenance remain untested** and are
retained as such. **No predictive accuracy, win rate, profitability or
production-readiness claim follows.** Everything below is the record as it
was written during the runs and is not revised by the acceptance.

**Run #2 (2026-10-27) obtained a complete, contract-valid terminal forward
outcome on real market data** — 11 Twelve Data `EURUSD M5` bars ingested,
evaluated in market-time order, `PRIMARY: SL_HIT`, `RESOLVED`, replayed
reproducibly from the append-only stream. See **§ Run #2** at the end of
this document, which supersedes the Run #1 verdict below for the gates it
covers. Crypto v3, live coverage events, certified gaps, evidence
conflicts and mixed provenance remain **untested**. Run #1 (2026-10-26)
is retained as written.

This document is both the operator runbook and the evidence packet for the
single authorized A11E run of **2026-10-26**. Nothing here is a trading,
accuracy, profitability or performance claim: A11E observes whether the
accepted A11D machinery behaves correctly against a real provider, and
nothing more.

---

## 1. Verdict

| Gate | Result |
|---|---|
| Post-merge `main` CI gate | **PASS** — run `40367277320` completed/success for `f312c24602b06829207d2f71ed38825d84ffefca` |
| Operator implemented, bounded, default dry-run | **PASS** |
| Offline tests (budget, isolation, redaction, operator wiring) | **PASS** — 101 focused A11E tests; full engine suite 4,670 passed / 0 skipped |
| Database isolation (production never contacted) | **PASS** |
| Outbound request budget honoured | **PASS** — 12 / 12 ceiling, never exceeded |
| Real forward signal sealed from a genuine live decision | **PASS** — one cross-asset `TRACKED_SIGNAL` |
| `WAITING / NOT_DUE` costs zero provider requests, live | **PASS** |
| Replay reconstructs every observed state | **PASS** |
| Crypto v3 live observation | **BLOCKED** — provider unreachable from the authorized environment |
| Real closed bar ingested and evaluated | **NOT ACHIEVED** — provider returned no bar for the owed key |
| Forward outcome resolved (TP / SL / EXPIRED) | **NOT ACHIEVED** |

**Overall: `BLOCKED — EVIDENCE INCOMPLETE`.** The machinery behaved
correctly and conservatively at every step that could be exercised, but a
full forward observation — a real closed bar ingested, evaluated and
resolved — did **not** occur within the authorized budget. No successful
outcome is claimed or manufactured.

---

## 2. Operator

`services/engine/scripts/a11e_controlled_forward_smoke.py`. Safety
primitives live in `app/forward_tracking/runtime/smoke.py` so they are
directly testable; a boundary test asserts no accepted A11A–D module
imports them.

Provision the ephemeral instance as a **labelled** container and name it
to the operator. The container's identity is verified through the Docker
daemon, not through the database.

Publish the port **explicitly on loopback** — `-p 127.0.0.1:55010:5432`,
never `-p 55010:5432`, which binds `0.0.0.0` and `::` and is refused.

```bash
docker run -d --rm --name a11e-pg -e POSTGRES_PASSWORD=... \
    -e POSTGRES_DB=vsignal -p 127.0.0.1:55010:5432 \
    --label com.vsignal.a11e.disposable=true postgres:16-alpine
# The URL must name the literal address and an explicit port.
export VSIGNAL_SMOKE_DATABASE_URL="postgresql://postgres:...@127.0.0.1:55010/vsignal"
export VSIGNAL_SMOKE_CONTAINER=a11e-pg
DATABASE_URL="$VSIGNAL_SMOKE_DATABASE_URL" python -m alembic upgrade head
```

The active Docker context must resolve to a local `unix://` socket. A
remote `DOCKER_HOST` or `DOCKER_CONTEXT` is refused, and setting **both**
is refused as ambiguous — unset one.

`VSIGNAL_SMOKE_INSTANCE_TOKEN` remains available as an optional
correlation field (`-c a11e.instance_token=…` at provisioning), but it is
**not** an identity proof and is never relied on as one.

**Export the evidence before destroying the container.** A disposable
instance is disposable; Run #2's store survived only because an anonymous
Docker volume happened to linger.

```bash
python scripts/a11e_controlled_forward_smoke.py export \
    --signal <id> --out artifacts/a11e/<run>_event_stream_export.json
python scripts/a11e_controlled_forward_smoke.py verify-export \
    --export artifacts/a11e/<run>_event_stream_export.json   # offline
# only then: docker rm -f <container>
```

```bash
# offline, zero requests
python scripts/a11e_controlled_forward_smoke.py plan
python scripts/a11e_controlled_forward_smoke.py init-marker   # stamp a throwaway instance
python scripts/a11e_controlled_forward_smoke.py preflight
python scripts/a11e_controlled_forward_smoke.py replay --signal <id>

# live, explicit and bounded
python scripts/a11e_controlled_forward_smoke.py observe \
    --surface cross --live --budget 11
python scripts/a11e_controlled_forward_smoke.py advance \
    --surface cross --live --budget 12 --signal <id>
```

### Safety properties, and how each is enforced

| Property | Mechanism |
|---|---|
| Default dry run | `observe`/`advance` exit non-zero without `--live`, **before** reading the database URL or building a client |
| Bounded spend | `RequestBudget` charged inside `CountingTransport.handle_request`, **before** the request is sent |
| Spend survives a crash | the reservation is appended, `fsync`ed and committed **before** the transport runs; an entry left `PENDING` still costs budget (D189) |
| Concurrent operators cannot overspend | check-and-append runs under an exclusive `flock`, so two processes cannot both claim the same remaining budget (D189) |
| The instance itself is verified | a local address can be a tunnel, so the target must also show no managed-provider settings, carry an operator-stamped disposable marker, and have empty accepted production stores — each failing closed (D189) |
| The instance is **identified**, not just described | the identity proof is **Docker Engine provenance**, consulted out of band from the database connection and before the first one: the named container must exist, be running, carry `com.vsignal.a11e.disposable=true`, run an approved `postgres:` image, and publish the exact endpoint the smoke URL targets. Unverifiable provenance is a refusal (D191) |
| The endpoint is pinned, not merely local-looking | the URL must name the **literal address `127.0.0.1`** with an explicit port, and Docker's published `HostIp:HostPort` must match it exactly. A name resolves wherever the resolver sends it, so `other.test:55010` previously passed the host check and then matched an approved container on port alone. A wildcard bind (`0.0.0.0`, `::`) is refused too, and so is `::1` — no address-family ambiguity (D192) |
| The Docker daemon is local | a remote context would happily describe a container, with a published port, that has nothing to do with the `127.0.0.1` socket this process then connects to. Only a `unix://` endpoint is accepted; an unreadable context fails closed (D192) |
| The **effective** daemon is the one checked | the endpoint comes from `docker context inspect` run with the same environment, so it is the endpoint `docker inspect` will use. D192 returned early on a unix-looking `DOCKER_HOST`, which `DOCKER_CONTEXT` can override. With **both** set the gate refuses outright: Docker documents `DOCKER_CONTEXT` as winning, the CLI observed here reported `DOCKER_HOST` winning, and a gate that must guess is not a gate (D193) |
| The database is never asked to vouch for itself | D190 trusted a custom configuration parameter (`a11e.instance_token`) as that proof. **It is not one** — a client can set a two-part custom GUC itself via `SET`, `set_config()` or `PGOPTIONS`, reproduced against a real PostgreSQL 16 container in D191. The token survives only as a supplementary correlation field (D191) |
| Failures and retries cost budget | charged up front; a 429 and a timeout are both recorded and charged |
| Internal pagination counted | counting at the transport, so each Binance page is one charge — not one charge per logical call |
| Ceiling holds across invocations | the ledger file is the budget's source of truth; each process reloads prior spend |
| Ceiling cannot be raised | `RequestBudget` refuses any cap above `MAX_SMOKE_REQUESTS = 12` |
| Production database never connected to | the target is read **only** from `VSIGNAL_SMOKE_DATABASE_URL`, and every engine, session and connection is scoped to it. `app.config.settings` does load the ambient `DATABASE_URL` at import, as it does for any engine command, so the earlier claim that it is "never read" was inaccurate; what holds is that **nothing ever connects to it** |
| Non-disposable target refused | host allow-list (`localhost`, `127.0.0.1`, `::1`, `*.localhost`, `*.test`); everything else, including an unparseable string, is refused before any request or write |
| No secrets in evidence | the ledger records method, host, path, outcome and timestamp only — no query string (where provider keys travel), no header, no body, no URL; an exception is recorded by class name only |
| No provider substitution | both plans are frozen constants with no command-line override; the cross-asset shim serves the one verified Twelve Data cell and refuses every other capability |
| No scheduler or polling | every subcommand is one operator step that exits; `advance` makes at most one acquisition attempt and never retries |

### Environment

- Disposable PostgreSQL 16 in a throwaway container, `127.0.0.1:55010`,
  classified `DISPOSABLE_LOCAL`, schema from `alembic upgrade head`
  (`0006_a11b_forward_tracking`, unchanged — A11E adds no migration).
- The ambient `DATABASE_URL` was **never connected to**. It is loaded
  into `app.config.settings` at import, as it is for any engine command,
  so an earlier draft's claim that it is "never read" was inaccurate and
  is corrected here (P2-2, D189): what is true, and what matters, is that
  no engine, session or connection in the operator is ever created from
  it. `preflight` no longer touches it at all — it previously classified
  it purely to print a reassuring line, which was access with no safety
  value. Its host is printed nowhere, since the host is part of its
  connection string.

---

## 3. Budget ledger

Machine-generated at `services/engine/artifacts/a11e/request_ledger.json`.
**Every outbound attempt to a provider host in this run is listed**,
including environment diagnostics.

| # | Host | Path | Outcome | Purpose |
|---|---|---|---|---|
| 1 | `api.binance.com` | `/api/v3/klines` | `EXCEPTION ConnectError` | crypto `observe` attempt |
| 2 | `api.binance.com` | `/api/v3/ping` | `EXCEPTION TLS_BLOCKED` | diagnostic |
| 3 | `api.binance.com` | `/api/v3/time` | `EXCEPTION TLS_BLOCKED` | diagnostic |
| 4 | `api.twelvedata.com` | `/` | `HTTP 404` | reachability probe |
| 5 | `api.massive.com` | `/` | `HTTP 404` | reachability probe |
| 6 | `financialmodelingprep.com` | `/` | `HTTP 301` | reachability probe |
| 7 | `www.alphavantage.co` | `/` | `HTTP 200` | reachability probe |
| 8 | `demo.ctraderapi.com` | `/` | `EXCEPTION TLS_BLOCKED` | reachability probe |
| 9 | `api.binance.com` | `/` | `EXCEPTION TLS_BLOCKED` | reachability probe |
| 10 | `api.twelvedata.com` | `/time_series` | `HTTP 200` | cross-asset `observe` — sealed the signal |
| 11 | `api.twelvedata.com` | `/time_series` | `HTTP 200` | cross-asset `advance` (due) |
| 12 | `api.twelvedata.com` | `/time_series` | `HTTP 200` | cross-asset `advance` retry |

**12 of 12. The ceiling was reached and never exceeded; the budget then
failed closed.**

Entries 2–9 were made with `curl` during environment diagnosis, before the
cross-asset operator path existed, and were appended to the ledger **by
hand** so that the ledger accounts for every outbound attempt rather than
only the ones the operator transport charged. They are disclosed as such
rather than omitted. None carried an API key or returned market data.
Entry 1 and entries 10–12 are machine-charged by `CountingTransport`.

One `advance` invocation — the pre-close one — appears **nowhere** in this
ledger, because it correctly made no request at all.

---

## 4. Crypto v3: BLOCKED (provider unreachable)

The frozen crypto plan is `BTCUSDT` / `M5` / `SCALPING` /
`TREND_FOLLOWING`. `M5` was chosen over `M1` because `M1` needs 1,446
closed bars of analysis history — two Binance pages, two charged requests
for one decision — while `M5` needs 294, one page. `TREND_FOLLOWING` was
chosen over `AUTO`/`NEWS` because a technical family needs no Alpha Vantage
request.

**It could not run.** `api.binance.com` is unreachable from the authorized
environment:

- DNS resolves (`202.3.218.137`);
- general egress works (`api.github.com` → `HTTP 200`);
- TLS to `api.binance.com:443` fails immediately —
  `SSL_ERROR_SYSCALL`, and the operator's own attempt raised
  `ConnectError` in 0.23 s.

This is a **network-level block of the provider**, not a defect in the
accepted stack and not a credential problem. Crypto v3 depends on Binance
for both its analysis history and its reference quote, so the whole crypto
surface is unobservable here.

**No endpoint was substituted.** Binance publishes regional mirrors, and
pointing the accepted configuration at one would very likely have worked —
that is precisely the capability substitution A11E forbids, so it was not
done, and crypto is recorded as untested rather than quietly re-routed.

`demo.ctraderapi.com` is also unreachable, so the cTrader-verified
cross-asset cells are untested for the same reason.

---

## 5. Cross-asset: one real sealed signal, no ingested bar

`EURUSD` / `M5` / `SCALPING` / `TREND_FOLLOWING`. `EURUSD M5` is a
**verified** `INTRADAY_CANDLES` capability on Twelve Data in the accepted
registry (asserted by test, not assumed). FX was open — Monday 17:44 UTC.

### 5.1 Observation (`observe --surface cross`, 1 request)

```
capability          TWELVE_DATA M5 OHLC
history limit       120 bars requested
requests spent      10/11
opportunity         cc6609fd64f25adf9f3cdc047bcf5cda322e96d676faa3546ac6756af6950510
disposition         TRACKED_SIGNAL
analysis anchor     BAR_OPEN_UTC 2026-10-26T17:35:00+00:00
sealed at           2026-10-26T17:44:31.920038+00:00
signal              581375efdcccd3823743405ffc232fd55838d1bcea40bc89c03d0979ffcf8a63
instrument / tf     EURUSD M5
first admissible    2026-10-26T17:45:00+00:00
expires at          2026-10-26T20:40:00+00:00
identity version    forward-signal-v0.1
```

A genuine live decision, sealed by the accepted `cross_asset_capture` and
`capture_forward_decision`. The causal cut is correct and observable:
the analysis bar opens 17:35 and closes 17:40, the seal is at 17:44:31, so
`causal_cut = max(sealed_at, analysis_bar_close) = 17:44:31` and the first
admissible canonical key is the next whole bar open, **17:45:00** — never
the bar the decision was made on. `expires_at` is the SCALPING 3-hour
horizon from the seal.

### 5.2 Advance before the bar closed (0 requests) — the live `NOT_DUE` proof

At 17:45:03, with the owed bar still forming (it closes 17:50):

```
requests spent      10/11      (unchanged)
provider called     False
coverage recorded   False
events appended     0
lifecycle           SEALED
waiting for         2026-10-26T17:45:00+00:00
NOT DUE — zero provider requests were made, by design.
```

This is the D184/D186 rule confirmed against a real provider: a poll before
bar close costs **nothing**, writes nothing, and leaves `WAITING / NOT_DUE`
ephemeral. It is the one gate this run demonstrates more convincingly live
than any test could.

### 5.3 Advance after the bar closed (2 requests) — no bar returned

At 17:51:31 and again at 17:52:11, both `HTTP 200`:

```
requests spent      11/11  then  12/12
provider called     True
coverage recorded   False
events appended     1      then  0
lifecycle           SEALED
next market key     2026-10-26T17:45:00+00:00
```

The provider answered successfully but its response contained **no closed
bar at 17:45**. The accepted resolver therefore recorded, for that key:

```
  1  SESSION_UNVERIFIED     2026-10-26T17:45:00+00:00
```

Every conservative property held:

- **no coverage event** — correct, and exactly the D183 rule: the
  count-only `limit=` cross-asset adapters cannot express a bounded
  canonical-key request, so they may never emit `ACQUISITION_COVERAGE`;
- **no `GAP_RECORDED`** — the absence was never promoted to a market gap;
- **no fabricated bar, outcome, coverage or resolution**;
- **fail-closed** as `SESSION_UNVERIFIED` rather than guessing whether the
  session was open, because no verified calendar was supplied;
- **idempotent retry** — the second attempt appended **0** events rather
  than duplicating the first.

**Hypothesis, unverified:** the Twelve Data tier in use appears to lag the
newest one or two intraday bars, so the 17:45 bar was not yet published at
17:52. This was **not** confirmed, because confirming it would have
required provider requests beyond the ceiling. It is recorded as an open
question, not as a conclusion.

### 5.4 Replay

```
events              1
gapless sequence    True  [1]
stream digest       ee7e65ee8f8075589df67620280d9835dc503436f22042c0dfc5e06f65f728ec
lifecycle           SEALED          target states  PRIMARY: OPEN
ingested keys  []   evaluated keys []   coverage marks []
certified gaps []   unavailable keys []
next market key     2026-10-26T17:45:00+00:00
provenance          []
```

Digest at seal, before any event: `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945`.

> **These two digest values are superseded and will not reproduce (D189,
> P2-1).** They were produced by the original digest formula, which covered
> only the sequence, event type, target level, market key, lifecycle state
> and idempotency key — so a changed evidence price, provider, coverage
> window or target state hashed *identically*, which is precisely what an
> audit digest exists to detect. The formula now binds every persisted
> event fact. The values above are **not** recomputed under the new
> formula, because the disposable instance that held this stream was
> destroyed at the end of the run and re-deriving them would require
> another live provider request, which is not authorized and would exceed
> the exhausted 12/12 budget. They are kept as the historical record of
> what was published, and the replayed *state* above is unaffected — only
> the hash of it is. A future authorized run will publish digests under
> the current formula.

Every observed state is reconstructed from the append-only event stream
alone, offline, with no provider access — the A11E gate for
reconstructibility. The sequence is gapless. Because no bar was ingested,
the replay legitimately shows no ingested key, no evaluated key, no
coverage watermark and no provenance; the digests pin that stream so a
reviewer can verify the same replay.

---

## 6. What was not established

These are limitations, **not** passes:

1. **Crypto v3 was never live-observed** — provider unreachable. Its
   capture, acquisition, close-time normalization and bounded
   `[start_ms, end_ms)` translation remain proven only by test.
2. **No real closed bar was ingested or evaluated**, on any surface.
3. **No forward outcome was resolved** — no TP, no SL, no `EXPIRED`, no
   `AMBIGUOUS`, no first-touch ordering observed live.
4. **No `ACQUISITION_COVERAGE` was observed live.** Crypto, the only
   surface that can emit one, never ran; cross-asset correctly cannot.
5. **No `GAP_RECORDED`, `EVIDENCE_CONFLICT` or mixed provenance** was
   observed live.
6. **cTrader-verified cells are untested** — host unreachable.
7. **Massive, FMP and Alpha Vantage were not exercised** beyond a
   reachability probe.
8. **The route-level hook was deliberately not exercised.** The accepted
   `track_crypto_analysis_v3` seam resolves its engine from the ambient
   `DATABASE_URL`, which is the protected production database; running it
   would have violated the isolation requirement. The operator therefore
   composes the same accepted analysis service and capture functions
   against the disposable engine. The route seam itself is covered by the
   A11D route tests.
9. **The Twelve Data lag hypothesis is unconfirmed.**
10. **Nothing here measures accuracy, profitability, PnL, TP-vs-SL,
    Resolution Rate, Signal Coverage or any performance property.**

---

## 7. What a complete A11E would still need

A second authorized run with a fresh budget, and either:

- **egress to `api.binance.com`** from the authorized environment, so the
  crypto surface can be observed without substituting an endpoint; or
- **a cross-asset provider tier that publishes the just-closed intraday
  bar**, plus enough budget to advance a signal repeatedly until a bar is
  genuinely ingested, evaluated and resolved.

A realistic budget for a full observation is higher than 12: one seal, then
several advances spaced one bar apart, then a resolution. The ceiling
should be re-authorized explicitly rather than stretched.

---

## 8. Security and isolation verification

- The smoke database was `127.0.0.1:55010`, `DISPOSABLE_LOCAL`, in a
  throwaway container, removed after the run.
- **Instance identity (D190, corrected in D191).** D190 bound the smoke
  to a custom PostgreSQL configuration parameter and claimed only a
  server launch could set it. **That was wrong**, and external review
  caught it: PostgreSQL accepts two-part custom placeholders and a client
  can supply them with `SET`, `set_config()` or `PGOPTIONS`. Reproduced
  against a real token-less PostgreSQL 16 container — the D190 gate
  accepted a server that had never been launched with the parameter.
  The identity proof is now **Docker Engine provenance**, verified before
  the first database connection. Checked offline against real containers:

  | Scenario | Result |
  |---|---|
  | Labelled `postgres:16-alpine`, port matching the URL | **accepted**, stamped (`a11e-pg`, cluster `7701194077641510946`) |
  | Token-less container + client `PGOPTIONS` spoof — the D190 defeat | **refused**: missing disposable label |
  | Running, labelled `alpine:3` publishing 5432 (a proxy/tunnel shape) | **refused**: not an approved PostgreSQL image |
  | Stopped but labelled `postgres:16-alpine` | **refused**: not running |
  | Approved container, URL naming a different port | **refused**: port not published by this container |
  | Unknown container name | **refused**: unverifiable provenance |
  | Docker unavailable (`PATH` without `docker`) | **refused**: unverifiable provenance |

- **Endpoint binding (D192).** D191's container gate matched only the
  **port**, while the host check still accepted `*.test` and
  `*.localhost` — so a URL naming `other.test:55010` passed both while an
  approved container published `127.0.0.1:55010`, and the connection went
  wherever the resolver sent it. Verified against real containers after
  the fix:

  | Scenario | Result |
  |---|---|
  | `other.test:55010` vs container on `127.0.0.1:55041` | **refused**: URL must name the literal address |
  | `db.localhost:55041` | **refused**: same |
  | `localhost:55041` — a name, not a literal | **refused**: same |
  | `[::1]:55041` | **refused**: no address-family ambiguity |
  | Container published with `-p 55042:5432` (`0.0.0.0` + `::`) | **refused**: wildcard bind does not pin the destination |
  | `DOCKER_HOST=tcp://10.0.0.9:2375` | **refused**: non-local Docker endpoint |
  | `DOCKER_HOST=unix://…` **and** `DOCKER_CONTEXT=<remote>` (D193) | **refused**: ambiguous effective daemon |
  | `DOCKER_CONTEXT=<remote>` alone (D193) | **refused** on Docker's own report of the endpoint |
  | `DOCKER_CONTEXT=<nonexistent>` (D193) | **refused**: context unreadable, fails closed |
  | URL with no port | **refused**: cannot be matched against a binding |
  | `127.0.0.1:55041` + container published `-p 127.0.0.1:55041:5432` | **accepted** (`vsignal-d192-ok`, `aae494b14882`, `postgres:16-alpine`, published `127.0.0.1:55041`) |

  No provider request was made by any of this, and the 12/12 ledger was
  not touched.

  **No provider request was made by any of this**, and the 12/12 ledger
  was not touched. The live run of 2026-10-26 predates **both** gates:
  its container carried neither the label nor a token, and its isolation
  rested on the host allow-list and D189's in-database checks. A future
  authorized run must provision a labelled container from the outset.
- The ambient `DATABASE_URL` was classified `PROTECTED_REMOTE` and never
  read for the run. Its value and host appear nowhere in this document, the
  ledger, the code or the logs.
- The previously exposed production Neon credential was not printed,
  inspected, logged or committed. Its rotation remains an owner action.
- `VSIGNAL_FORWARD_TRACKING_ENABLED` was **not** set anywhere, and no
  production runtime flag, deployment or configuration was changed.
- The ledger and this report were scanned for credential-shaped tokens
  (`password`, `apikey`, `api_key`, `secret`, `token`, `bearer`,
  `postgres(ql)://`): none present.
- No trade, order or position was created; no trading endpoint was called.
- No research dataset, holdout or A10 sealed evidence was read or modified.
  The A10 sealed report remains
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.
- No migration, schema change or new provider adapter was added.

---

# Run #2 — authorized live smoke, 2026-10-27

**Verdict: the forward-observation gates are `PASS`. A11E's own live-run
gate is `PASS` for crypto-independent evidence and remains `INCOMPLETE`
for crypto v3 and for coverage/conflict/provenance semantics.** A11E is
still `IMPLEMENTATION / REVIEW PENDING` and is **not** self-accepted.

Run #1 (2026-10-26) sealed a signal but ingested nothing. **Run #2
obtained a complete, contract-valid terminal forward outcome on real
market data**, replayed offline and reproducibly.

## 1. Environment

| | |
|---|---|
| Date | 2026-10-27, 08:07–13:55 UTC (FX open, Tuesday, London/NY sessions) |
| Operator | the D193-reviewed `a11e_controlled_forward_smoke.py`, unchanged in behaviour |
| Provider | **Twelve Data**, verified `EURUSD` `M5` `INTRADAY_CANDLES` capability |
| Entry gate | PR #23 HEAD `dcd90e905a7805483baf8a41dec405af6a2b5391`, CI `40469224745` completed/success, combined commit status success |
| Database | disposable PostgreSQL 16 container, `127.0.0.1:55062` published explicitly, label `com.vsignal.a11e.disposable=true`, image `postgres:16-alpine`, container `5553a70af83b`, cluster `7701330467237449761` |
| Ledger | `artifacts/a11e/run2_request_ledger.json`, fresh, **6 / 12** |
| Run #1 ledger | preserved byte-for-byte, sha256 `877a9e974eafbd0d7c00d2a9d2e04d5c4a1763443923bba72e68ac24bc6b087f`, still 12 entries |
| Production | **never contacted.** No Neon connection, no production flag, no deployment, no trade |

All five gates passed before the first request: literal `127.0.0.1`
endpoint with explicit port; local `unix://` Docker context; container
running, labelled, approved image, publishing exactly `127.0.0.1:55062`;
in-database marker, no managed-provider settings, zero production rows.

## 2. Request ledger — 6 of 12

| # | At (UTC) | Host | Path | Outcome |
|---|---|---|---|---|
| 1 | 08:07:17 | `api.twelvedata.com` | `/time_series` | HTTP 200 |
| 2 | 08:28:28 | `api.twelvedata.com` | `/time_series` | HTTP 200 |
| 3 | 08:45:06 | `api.twelvedata.com` | `/time_series` | HTTP 200 |
| 4 | 12:55:37 | `api.twelvedata.com` | `/time_series` | HTTP 200 |
| 5 | 13:33:24 | `api.twelvedata.com` | `/time_series` | HTTP 200 |
| 6 | 13:55:47 | `api.twelvedata.com` | `/time_series` | HTTP 200 |

Every attempt is machine-charged at the transport. **No unmetered
diagnostic call was made** — Run #1's `curl` probes are not repeated, and
provider currency was measured from the `observe` response itself at no
extra cost. The ceiling was never approached; the run stopped on evidence,
not on allowance.

## 3. The incident that cost the first attempt

Attempt 1 (08:07–08:45, requests 1–3) **did** produce real evidence: 7
Twelve Data bars (08:10–08:40) ingested, all 7 evaluated in market-time
order, `SEALED → ACTIVE`, 16 gapless events, digest
`cc8560b0f85e4bb4d8362bcafdf37aa74e0074e3f47a7c961c20fb0a27a2b6d7`.

**That database was then destroyed by the implementer's own error.** After
a reporting fix, the focused test suite was run with
`VSIGNAL_TEST_DATABASE_URL` pointing at the **live smoke instance**; the
forward-tracking fixtures truncate the forward stores between tests, so
the sealed signal and all 16 events were wiped and the marker dropped.
Verified afterwards: `forward_signals` 0 rows, `forward_outcome_events` 0
rows, marker absent, while the container itself had been up continuously
for 5 hours and never restarted.

The observation genuinely happened and its operator output is in the
execution log, but **the append-only store that was the authoritative
artifact is gone, so digest `cc8560b0…` cannot be reproduced from a
database and is not offered as evidence.** It is recorded here as a
destroyed observation, not as a result.

A structural guard was added so this cannot recur: the operator now
**refuses an endpoint that is also `VSIGNAL_TEST_DATABASE_URL`**, with a
regression. Care is not a control.

Attempt 2 (12:55–13:55, requests 4–6) was run on a **new** container with
the test suite pointed at a separate throwaway database.

## 4. The sealed signal

```
opportunity         eb9b190243cb7f697c7c5dd58dd80d3ef692eda7e1de190c5ceb639a9de06c1a
disposition         TRACKED_SIGNAL
signal              0a9b7977d387ab77a063553e175bac50c6db326d4f1a45e74594c7b23db6e9de
identity version    forward-signal-v0.1      target policy  cross-asset-risk-v0.1
instrument / tf     EURUSD M5                direction      BUY
analysis anchor     BAR_OPEN_UTC 2026-10-27T12:50:00+00:00   (closes 12:55)
sealed at           2026-10-27T12:55:37.808954+00:00
first admissible    2026-10-27T13:00:00+00:00
expires at          2026-10-27T15:55:00+00:00
stop                1.114894285714285714285714286
PRIMARY target      1.116310285714285714285714286
```

The **causal cut is observable and correct**: the analysis bar closes
12:55, the seal is 12:55:37, so `causal_cut = max(sealed_at,
analysis_bar_close) = 12:55:37` and the first admissible canonical key is
the next whole bar open, **13:00** — never the bar the decision was made
on. Provider currency at seal: the newest closed bar served was 12:50,
closing 12:55, i.e. current to within ~38 s.

## 5. Real ingested bars and the resolved outcome

**11 genuine Twelve Data closed bars ingested**: 13:00, 13:05, 13:10,
13:15, 13:20, 13:25, 13:30, 13:35, 13:40, 13:45, 13:50. Provenance
`['TWELVE_DATA']` throughout. No synthetic, interpolated or
forward-filled bar.

```
 1  EVIDENCE_INGESTED      13:05  TWELVE_DATA      14  STATE_CHANGED
 2  EVIDENCE_INGESTED      13:10  TWELVE_DATA      15  EVIDENCE_EVALUATED  13:05
 3  EVIDENCE_INGESTED      13:15  TWELVE_DATA      16  EVIDENCE_EVALUATED  13:10
 4  EVIDENCE_INGESTED      13:20  TWELVE_DATA      17  TARGET_RESOLVED     13:10
 5  EVIDENCE_INGESTED      13:25  TWELVE_DATA      18  STOP_HIT            13:10
 6  SESSION_UNVERIFIED     13:00                   19  STATE_CHANGED
 7  EVIDENCE_INGESTED      13:00  TWELVE_DATA      20  LATE_EVIDENCE_IGNORED 13:15
 8  EVIDENCE_INGESTED      13:30  TWELVE_DATA      21  LATE_EVIDENCE_IGNORED 13:20
 9  EVIDENCE_INGESTED      13:35  TWELVE_DATA      22  LATE_EVIDENCE_IGNORED 13:25
10  EVIDENCE_INGESTED      13:40  TWELVE_DATA      23  LATE_EVIDENCE_IGNORED 13:30
11  EVIDENCE_INGESTED      13:45  TWELVE_DATA      24  LATE_EVIDENCE_IGNORED 13:35
12  EVIDENCE_INGESTED      13:50  TWELVE_DATA      25  LATE_EVIDENCE_IGNORED 13:40
13  EVIDENCE_EVALUATED     13:00                   26  LATE_EVIDENCE_IGNORED 13:45
                                                   27  LATE_EVIDENCE_IGNORED 13:50
```

```
lifecycle         RESOLVED          target states   PRIMARY: SL_HIT
evaluated keys    13:00, 13:05, 13:10              coverage marks  []
certified gaps    []                unavailable keys  []
next market key   2026-10-27T13:15:00+00:00        provenance  ['TWELVE_DATA']
```

**Four accepted contract rules were demonstrated on live data, not
fixtures:**

1. **Market-time ordering, never arrival order.** 13:00 arrived *after*
   13:05–13:25 (sequence 6→7 is the gap clearing), yet evaluation ran
   13:00 → 13:05 → 13:10 in chronological order. This is A11C's frozen
   P1-3 rule, observed in the wild.
2. **A blocking absence does not become a gap.** Twelve Data did not
   serve the 13:00 bar at 13:33, so the resolver recorded
   `SESSION_UNVERIFIED` and **refused to evaluate past it** — later bars
   were kept as evidence but could not decide the outcome. No
   `GAP_RECORDED`, no coverage, nothing fabricated. When the bar was
   backfilled the gap cleared and resolution proceeded.
3. **A real terminal resolution.** The 13:10 bar was `O 1.11512 / H
   1.11526 / L 1.11474 / C 1.11519`. The candle **low 1.11474 is below
   the sealed stop 1.1148943**, so the stop was breached; the candle
   **high 1.11526 is below the target 1.1163103**, so the target was never
   reached. `SL_HIT` is therefore the only contract-valid verdict, with no
   same-bar ambiguity.
   *(The comparison here was stated backwards in the first draft of this
   report and in D194 — "the stop lies below the low" — and was corrected
   in D195. The observation, the prices and the outcome are unchanged;
   only the explanatory sentence was wrong.)*
4. **Late evidence never reopens a terminal state.** Eight bars after
   13:10 were ingested and audited as `LATE_EVIDENCE_IGNORED`;
   `evaluated keys` correctly stops at 13:10.

**This is one observation of machinery correctness. It is not a
performance result.** A single stopped-out signal is not an accuracy,
profitability or expectancy figure, and none is published.

## 6. Replay verification

### 6.0 Independent, committed, event-level evidence (D195)

The first version of this report published a digest that **could not be
independently recomputed** from anything in the repository — only a
summarized event list in prose. External review flagged that, and it was
right to.

The Run #2 PostgreSQL store **was recoverable**: the container was removed
but its anonymous Docker volume survived, and the volume created at
`2026-10-27T12:55:29Z` still held 1 signal and 27 events including this
signal id. It was **copied** before inspection, so the original volume was
never mutated by WAL recovery, and the copy was then exported through the
operator's own gates.

Committed at
**`services/engine/artifacts/a11e/run2_event_stream_export.json`**
(`a11e-evidence-export-v1`): the sealed signal and **every persisted field
of all 27 events**, rendered deterministically — sorted keys, ISO
timestamps, exact decimals — with the source container and cluster
recorded. No credential, connection string or provider payload.

A reviewer can verify it **offline, with no database and no provider**:

```bash
python scripts/a11e_controlled_forward_smoke.py verify-export     --export artifacts/a11e/run2_event_stream_export.json
```

```
events            27          gapless sequence  True
claimed digest    59b310a1e75a303be4cf04aea9f462238f48083c599288123e9e5ac50c4a8c5c
recomputed digest 59b310a1e75a303be4cf04aea9f462238f48083c599288123e9e5ac50c4a8c5c
DIGEST MATCH      True
replayed from the export alone:
  lifecycle RESOLVED   target states PRIMARY: SL_HIT
  ingested keys 11     evaluated keys 3     provenance ['TWELVE_DATA']
```

**The published digest is reproduced, and the terminal outcome is
re-derived from the committed file alone.** Nothing was reconstructed from
the prose report and no provenance was invented: the export is a dump of
the real rows.

`export` and `verify-export` are now part of the operator, and the runbook
requires **export and verification before any container cleanup** for any
future authorized run. Run #2's store survived by luck; that is not a
procedure.

## 6.1 In-run replay

Offline, no provider access, from the append-only stream alone:

- 27 events, sequence **gapless** `1..27`;
- every observed state reconstructed — lifecycle, target state, ingested
  keys, evaluated keys, empty coverage and gap sets, next market key,
  provenance;
- stream digest **`59b310a1e75a303be4cf04aea9f462238f48083c599288123e9e5ac50c4a8c5c`**, identical across **three independent replays**, computed under the D189 complete-digest formula that binds every persisted event fact.

## 7. Run #1 versus Run #2

| | Run #1 (10-26) | Run #2 (10-27) |
|---|---|---|
| Surface reached | cross-asset only | cross-asset only |
| Requests | 12 / 12 (incl. 8 unmetered-then-recorded diagnostics) | **6 / 12, all transport-metered** |
| Signal sealed | yes (`581375ef…`) | yes (`0a9b7977…`) |
| Real bars ingested | **0** | **11** |
| Bars evaluated | 0 | 3 (halting at the terminal bar) |
| Lifecycle reached | `SEALED` | **`RESOLVED`** |
| Outcome | none | **`PRIMARY: SL_HIT`** |
| `WAITING / NOT_DUE` proved live | yes | not re-exercised (covered by tests) |
| Identity gates | none existed | all five passed |
| Digest reproducible | superseded, uncomputable | **yes, 3× identical in-run** |
| Independently verifiable from the repo | no | **yes — committed event-stream export, digest recomputed offline (D195)** |

## 8. Gate assessment

| Gate | Run #2 |
|---|---|
| Entry gate (HEAD + CI) | **PASS** |
| Bounded spend, metered at the transport | **PASS** — 6/12, no unmetered call |
| Database isolation and instance identity | **PASS** |
| Real signal sealed from the accepted analysis path | **PASS** |
| Causal cut respected | **PASS** |
| Genuine provider-sourced closed bars ingested | **PASS** — 11 bars |
| Bars evaluated against the sealed plan | **PASS** |
| Contract-valid resolved outcome | **PASS** — `SL_HIT`, verified against the bar |
| Market-time ordering on live data | **PASS** |
| Late evidence ignored after terminal | **PASS** |
| Replay reconstructs every state, reproducibly | **PASS** |
| Event-level evidence committed and independently verifiable | **PASS** (D195) — store recovered from a surviving Docker volume, exported, digest recomputed offline |
| Crypto v3 live observation | **INCOMPLETE** — `api.binance.com` still unreachable; no endpoint substituted |
| `ACQUISITION_COVERAGE` observed live | **INCOMPLETE** — cross-asset correctly cannot emit it (D183); only crypto can, and crypto is unreachable |
| `GAP_RECORDED` observed live | **INCOMPLETE** — unreachable on this surface by design |
| `EVIDENCE_CONFLICT` / mixed provenance live | **INCOMPLETE** — one provider only |
| Run #1 attempt-1 evidence | **DESTROYED** by implementer error; recorded, not claimed |

## 9. Untested and outstanding

- **Crypto v3 remains entirely unobserved.** Its bounded
  `[start_ms, end_ms)` translation, close-time normalization and
  `ACQUISITION_COVERAGE` emission are proven only by test.
- **No coverage event, certified gap, evidence conflict or mixed
  provenance** has ever been observed live.
- **A systematic Twelve Data behaviour was observed and is worth
  recording**: on both attempts the bar immediately following the seal
  (08:10, then 13:00) was absent from the series for roughly 15–20
  minutes and then backfilled. A11E handled it conservatively both times.
  This is an observation, not a characterisation of the vendor's SLA.
- **`SESSION_UNVERIFIED` rather than `EVIDENCE_UNAVAILABLE`** was recorded
  for the absent key, because no verified calendar was supplied. That is
  the accepted fail-closed behaviour; no calendar was fabricated.
- One operator **reporting defect was found and fixed mid-run**: a cycle
  that ingested evidence and then ran out of due keys printed "zero
  provider requests were made" although it had spent one. Corrected before
  any operator output was quoted as evidence.
