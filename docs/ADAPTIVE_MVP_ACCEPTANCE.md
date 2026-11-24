# Adaptive MVP — final acceptance checklist

| Item | Status | Evidence |
|---|---|---|
| Pre-registration before outcomes; holdout scored once, reproducible | done | `e7ec384` precedes results; `holdout --verify` = reproduced |
| Canonical parity, no lookahead, conservative fills | done | `tests/adaptive_mvp` (7) |
| M15 candidate | **REJECTED** | research report |
| H1 candidate | **REJECTED** (PF 1.25 < 1.3; pooled CI includes 0) | research report |
| Win-rate / expectancy target, PF >= 1.3 | **not met** | - |
| Old settings and ledgers unchanged in meaning | done | `test_adaptive_settings.py` |
| Every control changes backend behavior | done | `test_adaptive_settings.py`, `test_demo_session_integration.py`, unit + browser tests |
| UI -> engine -> simulated fill -> performance | done | `test_adaptive_pipeline.py`, `e2e-platform` 9/9 in a real browser with a real engine |
| Policy, envelope, kill switch, stale-policy, reservation lock over presets | done | same files |
| Static send capabilities off | done | `test_default_build_capabilities_stay_off` |
| Web typecheck, lint, 846 unit tests, production build | done | one existing lint warning |
| Engine suite | 3 failures, identical on `f9812b4` | below |
| UAT, runtime, credentials, policy, deployment | not touched | UAT evidence read only |

Existing failures (test expectations older than accepted behavior; left unchanged):
`test_agent_due_one_second_after_boundary_survives_restart`,
`test_broker_history_multiwindow_account_journey_over_http`,
`test_readonly_capture_is_unverified_and_private`. Three browser-test expectations with the same
cause (Start confirmation, duplicate label, BLOCKED for unapproved) were corrected.

## Review findings resolved

| Finding | Resolution | Evidence |
|---|---|---|
| Risk-limited re-entry only previewed | Stop count, stopped bar, lot and half-budget ceiling decided under the reservation lock, all modes | `test_adaptive_settings.py` (lock section) |
| Concurrent M15/H1, aggregate risk | Threaded races: only what fits is reserved | same, 5 race cases |
| Walk-forward vs pre-registration | Deviation stated; stricter readings beside it; truncation check | `results/walk_forward_audit.json`, report |
| Simulation vs Demo constraints | Comparison table and Demo-like costs | report |
| Limits show strictest owner policy | Uses the publication check itself; binding figures named | `test_demo_session_integration.py` |
| Found while fixing: owner daily entry limit did not count unresolved entries at publication | Counts claimed entries, this one included | `test_the_owner_daily_entry_limit_...` |
| Found while fixing: timed close crashed on a broker outage (missing import) | Reported, position kept | `test_a_broker_outage_during_the_timed_close_...` |
| Re-entry ceiling ignored the owner's daily limit | Half of the strictest limit; owner policy read inside the lock; unknown refuses | `test_the_reentry_ceiling_...`, `test_the_owner_limit_is_read_again_...` |
| Shadow stopping rule not enforced | Single final verdict, matched window, 18-month terminal, full stress replay | `tests/shadow` |
| Forward shadow | Candidate and control frozen; framework tested | `tests/shadow` |

## Limitations
- No validated strategy, so "validated" dynamic exits, regime, news and position-management features
  do not exist and are not shown as controls.
- Stop modification would need an EA change. No point-in-time news archive, broker swap data or
  tick-level spread; slippage evidence is two fills.
- 2026 gold is now exposed; a later candidate needs forward/shadow data.
- Shadow has no forward records yet (opens 25 Nov 2026) and is run manually.
- RISK_LIMITED differs from its research proxy (<= 3R) and was only tested functionally.
- The owner-local `ExecutionTab` (`/api/local-gold`) keeps its existing controls and preserves the new
  fields; the new controls are on the platform Gold Monitor only.
- Perba 12: see the gap assessment; regulator scope unresolved.
