# VSignal MVP — local release candidate

**Verdict: GO for the synthetic MVP, local only.**
NO-GO for real MT5 Demo trading, for a public deployment, and for any
multi-user beta reachable from outside this machine. Those need the approvals
in §8; none of them has been sought, and nothing in this candidate enables
them.

Companion documents: `VSIGNAL_MVP_CONTRACT.md` (frozen scope),
`VSIGNAL_MVP_PROGRESS.md` (how it was built), `VSIGNAL_MVP_LOCAL_DEMO.md`
(how to run it).

## 1. What this candidate is

| Field | Value |
|---|---|
| Branch | `claude/heuristic-jemison-918949` |
| Baseline | `5c37ed5` (G8B final local HEAD) merged with `4235ec6` (`origin/main`) |
| Scope | the complete synthetic MVP: automatic monitoring, simulated auto-entry, website control, alerts, multi-user isolation, performance |
| Published | nothing. No push, no PR, no Actions run, no deployment, no paid provider request, no real broker order |

Commits on top of `origin/main`, oldest first:

```
b4bff3c merge: integrate origin/main (4235ec6) into G8B final local HEAD (5c37ed5)
e68c328 docs(mvp): freeze the MVP product contract and open the progress handoff
b106987 refactor(gold): make the evidence contract and the comparison reusable
1c2c33f feat(platform): automatic monitoring, decision and simulated entry with no browser
31af3f4 test(platform): multi-user isolation, identity, alerts, risk and restart safety
4b06eaf feat(agent): the account's own host observes its own candles, outbound only
8551e9a feat(web): the account holder drives their own monitoring and entry from the site
6a0bcdf feat(alerts): a stopped timeframe and a host that went silent are recorded too
d342e35 test(mvp): walk the whole product contract for two accounts in one pass
a9104a1 docs(mvp): record the synthetic MVP as implemented and how to run it
15bd04f fix(platform): one account, one position book, one legible startup refusal
```

## 2. Consolidation check

- `5c37ed5` (G8B final), `ecf5a04` (G8B1), `90855ad` (G8B2A), `a994078`
  (G8B2B) and `4235ec6` (`origin/main`) are all ancestors of this HEAD.
- PR #82's tip `7c39479` is **not** an ancestor — it is an earlier state of the
  same line of work — so its content was compared file by file instead:
  `MonitoringTab.tsx`, `gold/types.ts`, `local_gold_scheduler_status.py`,
  `test_scheduler_status.py` and `demo_server.py` are **identical**;
  `local_gold_scheduler.py`, `tests/mt5/test_offline_scheduler.py` and
  `GOLD_MONITOR_LOCAL_EXECUTION.md` differ only by additions and by G8B
  superseding G8A text. No approved G8A change is missing.
- Every pre-existing branch, including PR #82's, is untouched.

## 3. Test results

All run locally at this HEAD, with the existing virtual environment and
`node_modules`; nothing was reinstalled.

| Check | Command | Result |
|---|---|---|
| Full engine regression (once) | `pytest tests ../../tests/mt5 -q` from `services/engine` | **6790 passed, 312 skipped** (6m06) |
| Platform + gold + scheduler suites after the fixes | `pytest tests/platform tests/local_gold ../../tests/mt5 -q` | **850 passed** |
| Python lint | `ruff check .` in `services/engine` | passed |
| Web unit/component | `vitest run` in `apps/web` | **793 passed**, 51 files |
| Web types | `tsc --noEmit` | clean |
| Web lint | `eslint app lib components tests` | clean |
| Production build | `next build --webpack` | compiled; `/account` and `/api/platform/[...path]` present |
| **Browser E2E (new)** | `playwright test --config playwright.platform.config.ts` | **6 passed** |

Known, not a regression: `tests/cross_asset/test_ctrader.py` and
`tests/historical_evaluation/test_replay_core.py` read source files by a path
relative to the working directory, so they fail when pytest is started from the
repository root and pass from `services/engine`, which is where CI runs them.

## 4. Browser E2E evidence

`apps/web/tests/e2e-platform/mvp.spec.ts`, against a **real** engine process on
a throwaway synthetic deployment, the real Next server, the real server-side
proxy, and the **real host agent CLI** running as its own process. Nothing is
stubbed.

| Test | What it proves |
|---|---|
| registration, a session that survives a refresh, sign-out and sign-in | the cookie is `HttpOnly` and `SameSite=Strict`, `document.cookie` and `localStorage` hold nothing, a refresh keeps the session, sign-out ends it |
| a wrong password is refused without saying which part was wrong | no account enumeration from the form |
| a host observes, the backend decides, a simulated entry appears with SL and TP | agent enrollment from the page, the real loop observing a completed candle, `VERIFIED`, one `AUTO` order with numeric SL and TP, alerts recorded, performance boundary stated |
| the kill switch stops new entries, and revoking a host stops it reaching the account | settings cannot be re-armed while engaged, no new order after a further observation, the host's credential is `200` before revocation and `401` after it |
| two accounts on one deployment see only their own account | separate monitoring, orders and figures; each token works only with its own device (`200`/`200`, then `401`/`401` when crossed) |
| an invalid session, no session and the agent routes reach nothing | a tampered cookie returns to sign-in; `401` without a session; every agent route is `404` through the browser proxy, signed in or not; a cross-origin POST is `403` |

## 5. Defects found and fixed

All found by the browser run, all reproducible, all fixed in `15bd04f`.

1. **The dashboard broke on an open position.** It rendered a broker position
   with `as_dict`, which `BrokerPosition` does not have, so an account holding
   a position saw its broker reported as unavailable with a Python attribute
   error. Fixed by rendering the position the way the owner route does.
2. **The position book was split per timeframe.** The ledger is the account's,
   but the simulated book was the observed timeframe's journal, so an entry
   opened on an H1 candle sat in a book that the M15 pass and the page never
   read: exposure, margin and settlement were per timeframe. Both now live on
   the account's own journal (`Workspace.ledger_journal`).
3. **The host agent could not observe at all.** With `--synthetic-capture` it
   still failed per candle with `CYCLE_FAILED: NotSynthetic`, because the engine
   refuses to build labelled synthetic data in a process that has not declared
   itself synthetic. The guard is unchanged; the agent now asks it once at
   startup and refuses with `SYNTHETIC_CAPTURE_REFUSED`, and the runbook says
   what to set.
4. **The console showed nothing when there was nothing.** An absent cycle table
   and an absent order table said nothing at all; both now carry their reason.

## 6. Security review

Scope: agent authentication, session cookies, CSRF, tenant isolation,
revocation, credential handling, duplicate execution, fail-closed controls.

**Fixed in this candidate**

- **S1 — password guessing was unbounded.** The sign-in budget was charged only
  after authentication succeeded, so a wrong password cost an attacker nothing.
  Attempts are now charged per address, keyed by a digest and before the
  password is checked, so guessing is bounded whether or not the account
  exists, and the key says nothing about which. Tested.
- **S2 — account-wide risk from one book** (§5.2): exposure and concurrency are
  again computed over everything the account holds.

**Verified sound**

- Agent authentication is a pair: the token *and* the device it enrolled with,
  compared with `hmac.compare_digest`. Either alone is refused (E2E and unit).
- Enrollment codes are single-use, expire in 15 minutes, are stored as digests,
  are capped per account, and are redeemed only by the host — the agent token
  never reaches the browser (asserted in the E2E).
- Sessions: 12-hour TTL, stored as digests, revocable individually and in bulk;
  revocation and a disabled user are checked on every request.
- The browser never holds a bearer token. The proxy is an allow-list of 18
  routes; agent routes are absent, so no agent credential is reachable from a
  browser. POSTs require a same-origin `Origin`, and the cookie is
  `HttpOnly; SameSite=Strict; Path=/`, plus `Secure` off plain-http localhost.
- Tenant isolation is derived from the authenticated principal; no route takes
  a user identifier. Workspaces are `0o700` directories named by a re-validated
  user id, with their own journals, ledger, approvals, settings and alerts.
- Duplicate execution: one durable claim per (timeframe, bar), a reservation
  lock around submission, `UNCERTAIN` blocks resending, and a second capture of
  the same candle is `DUPLICATE`. Covered by unit tests and the acceptance walk.
- Fail-closed: refused evidence invalidates the source, an unapproved or stale
  capture never reaches the comparison, a decision the capture does not
  corroborate is never executed, and the engine is loopback-only by default
  and entirely absent without `VSIGNAL_PLATFORM_ENABLED=true`.
- No credential, token or password is logged: the platform layer contains no
  logging calls at all, and an alert delivery failure records the exception
  *type*, never its message.

**Accepted for a local private beta, to resolve before anything public**

- **S3 — scrypt cost.** `n=2**14, r=8, p=1` (~16 MiB). Hashes are
  self-describing, so raising the cost is safe for existing accounts.
  Recommend `n=2**17` before any deployment reachable from outside this host.
- **S4 — the proxy derives its expected `Origin` from the request `Host`.**
  Correct for a browser, but behind a reverse proxy it should be pinned to a
  configured public origin.
- **S5 — registration has no per-IP limit**, only `VSIGNAL_PLATFORM_REGISTRATION=open`
  and a 64-account ceiling. A beta reachable off-host needs invitations or a
  proxy-level limit.

## 7. The running demo

Live on this machine while the session lasts:

- Website: **<http://127.0.0.1:3188/account>**
- Engine: `http://127.0.0.1:8077` (synthetic, loopback-only, registration open)
- Accounts: `demo-one@example.test` and `demo-two@example.test`, password
  `correct-horse-battery` — synthetic test accounts on a throwaway database.

Onboarding, exactly as a new account holder does it, is in
`VSIGNAL_MVP_LOCAL_DEMO.md`: register, install the synthetic approval per
timeframe, start monitoring, enroll a host and run the agent on it, connect the
simulated account, set the risk settings and tick automatic entry.

Screenshots of this instance, captured with a real browser, are in
`docs/evidence/`:

| File | Shows |
|---|---|
| `01-sign-in.png` | the account sign-in |
| `02-monitoring.png` | M15 monitoring `RUNNING`, approval active, last decision `BUY`, verification `VERIFIED`, market data `SYNTHETIC` |
| `03-automatic-entry.png` | the enrolled host `LIVE`, live sending `DISABLED`, and the full risk settings form |
| `04-performance-and-alerts.png` | two open `AUTO` entries with SL/TP, two closed at target, balance `1011.86`, per-timeframe figures with "too small a sample" and the missed-candle coverage |
| `05-h1-monitoring.png` | H1 monitoring, with its own approval, cycles and counts |

To stop the demo: `pkill -f 'port 8077'` and `pkill -f 'next start'`, or close
the session.

## 8. What is still required

**Before a real MT5 Demo UAT**

1. Owner authorization for a bounded Demo UAT, naming the account, the window
   and the maximum exposure.
2. A non-expired, scoped approval for the account in use, with the broker
   UTC/DST proof (G3) and the host-clock proof. The G2 diagnostic policy is
   expired and must not be reused.
3. Re-enabling the real evidence transport (`local_gold_runner.Backend`) under
   its own review, with a real challenge-bound capture path — the agent has no
   real capture mode today.
4. W2 acceptance of the evidence contract.
5. An approved session calendar (D4) — broker-hours mode currently enforces
   only the weekend close and says so on the page.
6. A real-order adapter review: the MT5 adapter is read-only by construction
   and `live_send` is `DISABLED` on every deployment.

**Before a multi-user production deployment**

7. S3, S4 and S5 above.
8. Monex source-data rights — **UNVERIFIED**. Diagnostic access does not
   authorize commercial redistribution or multi-user market-data delivery.
9. A delivery channel for alerts (D6) with an opt-in and a tested failure path;
   today alerts are recorded only.
10. Durable multi-user storage and backup: accounts and journals are SQLite
    files in a local workspace directory.
11. Release actions themselves: GitHub push, PR, Actions, Vercel deployment,
    paid provider requests, production database changes.

Live-money execution is explicitly not sought.

## 9. Integrating PR #82 without duplicating it

PR #82 (`claude/g8a-monitoring-scheduler-3d1b63` @ `7c39479`) is G8A. Its work
is already contained in this branch through the G8B line, which supersedes
parts of it (§2). Recommended, once the owner approves release actions:

1. Do **not** merge PR #82 into this branch — it would replay G8A text that G8B
   has already rewritten, and `git` would surface it as conflicts in
   `local_gold_scheduler.py` and `GOLD_MONITOR_LOCAL_EXECUTION.md` only because
   the same lines were since improved.
2. Push this branch and open one release-candidate PR from it.
3. In that PR's description, state that it supersedes PR #82 and carries its
   content, citing the file-by-file comparison in §2.
4. Close PR #82 as superseded rather than merging it, keeping its branch for
   history.
5. Nothing is discarded by this route: every G8A file is either identical here
   or extended here.
