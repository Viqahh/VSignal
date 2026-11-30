# P6 — Final production readiness and IT handover MVP (owner authorization, 30 Nov 2026)

Parallel **non-release** hardening on the existing P5 branch
`codex/p5-victory-data-vps` and draft PR #116 (baseline `9952339`). It does
not bypass P5 external acceptance and does not authorize merge or deployment.

Scope:

1. Focused security and production hardening (authentication, sessions,
   account isolation, service token, CORS, exposed endpoints, input and
   filesystem validation, Windows ACL/DPAPI/reparse and macOS ownership,
   rate limits, timeouts, secret leakage, production dependency advisories).
   Fix confirmed defects only; every send gate stays false.
2. Functional verification of every existing product surface in isolated
   local environments, labelling fixture or mock results as such.
3. Reliability checks (startup/health, outages, stale data, duplicates,
   restart, expiry/revocation, recovery, backup/rollback, bounded growth,
   safe shutdown), fail-closed.
4. Preserve the P5 macOS/Windows independence criteria and the accepted
   macOS scheduler import and launchd contracts.
5. Preserve market-data integrity rules; no fabricated evidence, no MT5
   source switch, Dupoin H1 and MT5 D1 stay UNAVAILABLE.
6. Resolve stale test assertions only after checking released main and the
   accepted English contract; run release regressions and a clean-checkout
   build once. Native Windows stays UNVERIFIED unless run on Windows.
7. One prominent IT handover entrypoint consolidating existing documents.
8. Repository hygiene; preserve internal identifiers and research artifacts.
9. Inspect Vercel/GitHub deployment triggers, document release controls and
   prepare conditional merge readiness. Wait for explicit owner approval
   before merging.

Out of scope: new strategies, optimization, backtests, public performance,
unrelated features, redesign, real-money trading, orders, notification sends,
send-capability preparation, production source switch, active runtime
upgrade, merge, deployment. The P4 24-hour soak remains DEFERRED.
