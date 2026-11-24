# Gold Monitor UI/UX MVP — checkpoint

Branch `claude/gold-monitor-ui-ux-cc2651`, base `9867841`. Web only; the engine is unchanged.
Screenshots: `docs/evidence/gold-ui/` (synthetic accounts; the owner-policy figures are illustrative).

## Where things are
`apps/web/app/account/AccountConsole.tsx` (session, tabs, host page) and `app/account/workspace/`: `Overview`,
`Monitoring`, `AutoTrading`, `Orders`, `Risk`, `Performance`, `Alerts`, `settings.ts` (effective values, validation, draft
rebase), `labels.ts` (Indonesian labels), `parts.tsx`. `/gold/local` (owner-local monitor) is untouched.
The base had no tabs on the platform page (one long page); the five-tab layout existed only on `/gold/local`.

## Feature preservation
| Area | Kept |
|---|---|
| Monitoring | M15/H1 Start, Stop, Check Now, approval, decision, capture, cycles, degraded reasons; both timeframes now visible together |
| Execution | connect simulated / MT5 read-only / disconnect, kill switch, mode, direction, lot modes, capital preview, exits, all 13 account numbers, all 7 M15/H1 overrides, session window, 24 h close, active timeframes |
| Safety | native Demo session and approval view, send readiness caveat, owner policy, limits and refusal reasons, Start confirmation, transport preview (read-only) |
| Results | per-class, per-timeframe and per-profile figures, research verdict and rejected candidates, coverage |
| Alerts | 10 opt-ins, MetaQuotes ID prepare/remove, record-only outbox |

## Behavior corrected while preserving contracts
- The 15 s poll reset unsaved edits; edits now survive polls and tab changes, and untouched fields follow the server.
- Start is refused while the form has unsaved changes, while the engine reports BLOCKED, and in Demo without a READY
  native session. The engine's own checks are unchanged.
- Values outside the engine's bounds are named before saving, including fields hidden by the current mode.
- The emergency control sits in a bar that stays on screen on every tab. An invalid value can be revealed and corrected
  where it is, or in a correction box if the mode or profile hides it; no other setting changes.
- Risk figures name their basis: simulated capacity, settings preview, or effective MT5 Demo limits. The engine applies
  the owner policy to them in MT5 Demo only.
- A number shown as inherited is the effective value; a blank never means "inherit". Hidden overrides are named.

## Verification
Typecheck and lint (one existing warning), full web unit suite, production build (Turbopack and webpack), 11 platform
browser journeys against a real engine on a throwaway synthetic deployment, axe and overflow checks for five tabs at
375/768/1024/1440 px. No engine code changed, so engine tests were not run. Restart persistence reuses the accepted
evidence in `ADAPTIVE_MVP_RUNTIME_AND_SHADOW.md`; refresh persistence is tested here.

## Known limitations
- Text the engine composes at run time (gate details, cycle reasons, alert bodies) stays English beside an Indonesian label.
- Preset values are mirrored in `settings.ts`; a unit test fails if the engine's differ.
- A preset keeps re-entry as the profile sets it; a saved OFF still applies.
- Shadow results have no API and are shown as not integrated. Live MT5 Demo and the installed runtime were not exercised.

## Next exact action
Owner reviews PR 97. It contains PR 96 (documentation): merge 97 alone and close 96, or merge 96 first and update 97
(a squash of 96 conflicts in the master checkpoint; keep this branch's version). Master roadmap: `ADAPTIVE_MVP_CHECKPOINT.md`. Then Strategy Intelligence MVP, Smart Alerts, self-service operation, 24/7 monitoring, VPS
(none started). The collector's first scheduled run (25 Nov) is a separate operational checkpoint.
