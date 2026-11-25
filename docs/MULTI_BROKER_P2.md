# P2 Multi-Broker MT5 — checkpoint

| | State |
|---|---|
| Engine, web, launcher, host, EA source | OFFLINE_READY |
| Owner-local runtime | see "Runtime" |
| Monex-Demo through the new code | see "Runtime" |
| Markets4you Demo | **NOT CONNECTED.** Blocker below. Nothing about it is claimed from mocks |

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
- Therefore **not verified**: MT5 Demo availability, account types, server name, gold symbol, currencies, a USD 1,000 Demo, cent
  contracts, costs, hours, broker time and DST, data rights. None is assumed in code.

## Adding a broker (once access is confirmed lawful)
1. Owner: open the Demo account with the broker, note server, gold symbol, login, currency; choose USD 1,000 only if offered.
2. `broker_profile.py add NAME --server … --symbol … --login … --offset … --from <isolated terminal> --experts <no-send build folder>`.
3. Owner: start that terminal, log in, attach both EAs with the prepared presets (no-send build).
4. Owner policy template `profiles/NAME.policy-template.json` (0600): server, symbol, broker time and DST proof, data rights,
   freshness and spread bounds. No Monex proof may be copied.
5. VSignal.app: Choose broker terminal. Page: add and select the account, enrol the host, start the read-only session.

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
