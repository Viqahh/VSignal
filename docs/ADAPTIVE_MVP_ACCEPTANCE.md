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
| Web typecheck, lint, 849 unit tests, production build | done | one existing lint warning |
| Engine suite | 3 failures, identical on `f9812b4` | below |
| UAT, runtime, credentials, policy, deployment | not touched | UAT evidence read only |

Existing failures (test expectations older than accepted behavior; left unchanged):
`test_agent_due_one_second_after_boundary_survives_restart`,
`test_broker_history_multiwindow_account_journey_over_http`,
`test_readonly_capture_is_unverified_and_private`. Three browser-test expectations with the same
cause (Start confirmation, duplicate label, BLOCKED for unapproved) were corrected.

## Limitations
- No validated strategy, so "validated" dynamic exits, regime, news and position-management features
  do not exist and are not shown as controls.
- Stop modification would need an EA change. No point-in-time news archive, broker swap data or
  tick-level spread; slippage evidence is two fills.
- 2026 gold is now exposed; a later candidate needs forward/shadow data.
- RISK_LIMITED differs from its research proxy (<= 3R) and was only tested functionally.
- The owner-local `ExecutionTab` (`/api/local-gold`) keeps its existing controls and preserves the new
  fields; the new controls are on the platform Gold Monitor only.
- Perba 12: see the gap assessment; regulator scope unresolved.
