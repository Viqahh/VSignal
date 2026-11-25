# P2 Multi-Broker MT5 — checkpoint

| | State |
|---|---|
| Engine, web, launcher, host, EA source | OFFLINE_READY |
| Owner-local runtime | see "Runtime" |
| Monex-Demo through the new code | see "Runtime" |
| Markets4you Demo | terminal connected 25 Nov 2026 by the owner (no bypass): figures below are the terminal's own |

## Design
A broker account is its own 32-hex account id. The existing tables and the workspace folder are already keyed by that id, so
settings, monitoring, approvals, ledger, positions, limits, commands, alerts, pairing and hosts are separate by construction.
A person's first account **is** their old user id: no row or file moves. `broker_accounts` is one added table.
- The website works on the selected account (`broker:active`). It cannot be left with execution not off, unresolved orders or
  commands, positions, monitoring or a session open. Nothing is closed or cancelled.
- Every write names the account on screen (`X-VSignal-Account`); a page left on another account gets 409.
- One Mac enrols once per account. The launcher resolves the account from that profile's own token.
- A launcher **broker profile** is a second isolated terminal: own folder, wine prefix, sandbox, login, binding, server,
  symbol, enrolment and owner policy template. One is active at a time. It only observes: Demo execution and mobile tests
  refuse outside the default profile, and every execution approval model stays Monex-only.
- The read-only approval is broker-neutral and binds server, symbol, masked login, binding and offset exactly. The host refuses
  a capture naming another server or symbol.
- Balance, currency and specification are the terminal's own. Absent values are listed as unavailable; unreviewed commission
  is unavailable, not zero. Lot arithmetic is refused unless the broker's tick value and profit currency confirm it, which a
  cent account does not.
- The EA additionally reports tick value, profit and margin currency, margin per lot, freeze level, swaps, sessions, margin
  mode and whether commission was reviewed. Older EA output still works.

## Markets4you preflight (25 Nov 2026)
- `www.markets4you.com` resolves to `trustpositif.moratelindo.io` from this network and serves that certificate: Indonesia's national
  content filter. Official pages could not be read, and the filter was not bypassed. Press lists of domains blocked at
  Bappebti's request (2020, 2021) include Forex4you-branded Indonesian domains; those lists are old and are not proof of the
  present status of Markets4you. This is a legal and regulatory question for the owner and counsel (roadmap rows 6 and P6).
- The owner already held a Demo login and connected their own isolated terminal from this network without any workaround. Whether that
  is permitted to the owner remains the owner's and counsel's question; the website itself is still filtered.
- Observed in the terminal: server `EGlobalTrade-Demo` (E-Global Trade and Finance Group, Inc.), Demo, hedging, USD, balance 1000.00,
  leverage 1:500, symbol `XAUUSD`: 3 digits, tick 0.001 = USD 0.10 per lot, contract 100, lot 0.01-200 step 0.01, stops and freeze
  level 0, margin about USD 707 per lot, swap -69 / -6.375 (mode 1), FOK flag, sessions Mon-Fri. Broker time UTC+1, measured twice.
- Not verified: commission (unreviewed, shown unavailable), the DST rule, data rights beyond the owner's statement, cent accounts.

## Adding a broker (once access is confirmed lawful)
1. `broker_profile.py terminal NAME --from <isolated terminal> --experts <no-send build folder>`.
2. Owner: start that terminal and log in privately. Server, gold symbol, currency, balance and offset are read from it.
3. `broker_profile.py bind NAME --server … --symbol … --offset …` (login on standard input).
4. Owner: attach both EAs with the prepared presets (no-send build).
5. Owner policy template `profiles/NAME.policy-template.json` (0600): server, symbol, broker time and DST proof, data rights,
   freshness and spread bounds. No Monex proof may be copied.
6. VSignal.app: Choose broker terminal. Page: add and select the account, enrol the host, start the read-only session.

## P1 closure
Handset UAT `P1-UAT-20261125-A`: **CLOSED INCOMPLETE**. No message left the host. Sending OFF; the order-capable 24 Nov `VSigDemoBridge` is
back on the isolated chart with the engine and host gates False. Remaining notification defects, recorded for **P3**:
test button consumes the one request before the host holds the ID; the app menu cannot set an exact end; a planned build
switch revokes an open authorization; owner steps leave no visible trace; alerts need background watching.

## Verification
- Engine, host, launcher: full impacted run 1238 passed and 6 failed; 5 are the known baseline failures, the sixth was a test double
  without the new argument, corrected. Targeted: 51 new and affected tests pass.
- Web: 866 unit, typecheck, production build, 13 browser journeys against a real engine, axe, no overflow at 375/1440 px.
- EA: both compile, 0 errors, 0 warnings, no send macro (`VSigDemoBridge.ex5` sha256 `0b0fd5df…`). Not installed on any terminal.

## Runtime
Recorded in the final report of this run; hosted web: the Vercel preview builds, but the platform needs the owner-local engine.
No public multi-broker operation exists or is claimed.
