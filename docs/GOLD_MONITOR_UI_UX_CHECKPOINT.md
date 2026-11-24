# Gold Monitor UI/UX MVP — checkpoint

Merged as `7d50ed0` (PR 97). Web only; the engine is unchanged.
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
- Shadow results have no API and are shown as not integrated. Live MT5 Demo was not exercised.

## Runtime integration (24 Nov 2026)
PR 97 merged as `7d50ed0da451bc162c7e1346de07b184bc79da29`; PR 96 closed as superseded.
- `refresh_runtime.py` installed it as `7d50ed0da451-20261124T133322`; all earlier releases kept, previous
  `9867841d3d7d-20261124T124655`. Backup `backup-pre-7d50ed0-20261124T203322`, checksums verified.
- Before/after by table row and file hash: databases, settings, ledgers, credentials, config, owner policy and session
  logs identical. Only runtime logs, PID files and, after the owner's sign-in, the `sessions` and `quota` tables differ.
- Kill ON, mode DISABLED, auto entry off in every workspace; monitoring off; send constants off; no session grant; no agent.
- Saved settings: Custom, manual 0.01, TP 6 / SL 4, M15 and H1, no overrides. Owner policy ends 2 Dec 2026, 23:59 WIB.
- Signed-in page at `http://127.0.0.1:3017/gold`: five tabs, profile cards, M15/H1 inheritance, collapsible sections,
  emergency state while scrolling, separated performance (MT5 Demo n = 2, simulated none), 375 px without overflow.
  View and unsaved toggles only; nothing saved. With the kill switch ON the engage button is not shown (covered by the
  browser journeys). Screenshots stay owner-local (`gold-ui-evidence-20261124`).
- Collector: `NOT_OPEN`, no attention needed, 3 runs, last exit 0, ledgers empty; status file and job file unchanged.
- Both MetaTrader processes kept their process ids.

Minor, left for a later UI change: a status message stays in the sticky bar until the next action; changing only the
address fragment by hand does not switch tabs until reload.

## Next exact action
Strategy Intelligence MVP, then Smart Alerts, self-service operation, 24/7 monitoring, VPS (none started; each needs
owner authorization). Collector first scheduled run (25 Nov) is a separate operational checkpoint.
