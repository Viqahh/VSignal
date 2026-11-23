# Phase 4B-1C — Self-Service Monitoring & Session Reliability (owner-authorized 23 Nov 2026)

Baseline frozen: Phase 4B-1B final read-only UAT PASS (23 Nov 2026; M15 and H1
BROKER_VERIFIED through the backend, direct-read MT5 < 1 s, zero orders, kill
ON, execution DISABLED, independent cutoff 16:30:20 WIB).

Goal: the owner operates bounded read-only M15/H1 monitoring sessions from
VSignal.app without Claude, manual JSON grants, CLI activation or agent-state
resets.

Owner decision (trust boundary): **launcher-native sessions**. Approvals remain
operator-placed (the owner at the Mac through the native app); no browser route
mints grants or runs commands. Product target is 24-hour read-only monitoring
(eventually 24/7); 90 minutes stays enforced until safety and lifecycle tests
and a separately authorized self-service UAT pass.

Scope: (1) track launcher/session logic with tests, keep grants/secrets/broker
files out of Git; (2) MAX_MISSED_BARS counts active-session gaps only, history
kept, bound and freshness unchanged; (3) launcher-native start/end with cutoff
verified before grants, fail closed, no execution grants; (4) fix the launcher
restart race. No live UAT, Auto Trading, deployment or multi-broker work.
