# P4 extension — self-service Demo trading, brokers and alerts (checkpoint)

Prompt: `prompts/SELF_SERVICE_TRADING_P4X_PROMPT.md`. Nothing here has sent a broker order or a handset message.

## What the owner does, where
| Task | VSignal.app |
|---|---|
| Add a broker | Broker & Akun, Tambah akun broker. Prepares an isolated terminal; the owner logs in there; `VSigDiscover` reports the account; choose the gold symbol; attach two read-only EAs; approve monitoring for 7 days |
| Rename, disconnect, remove, reopen a terminal, renew monitoring approval | Broker & Akun |
| Authorize Demo execution for one account | Auto Trading Demo, Beri izin Demo. Limits, commission, validity (at most 31 days), optional no-SL/TP |
| Trade | Mulai sesi Demo (30 min to 24 h), Jeda, Lanjutkan, Akhiri. Every missing condition is listed with its reason |
| Lot, capital, SL/TP, hours, re-entry, cooldown, daily limits, 24 h close, side, M15/H1 | Atur di Website |
| Alerts | Smart Alerts: kinds and MetaQuotes ID, one-message test, ongoing delivery with duration, cap, and "juga saat Auto Trading Demo" |
| Unknown order outcome | Auto Trading Demo, Selesaikan, after checking MetaTrader |

## Execution path (reused, completed)
Engine decision, gates and reservation (unchanged authority) -> `demo_commands` -> host file -> EA claim -> `OrderSend` -> receipt and book -> reconciliation.
Four independent layers still each refuse alone: engine policy, grant and approval; host grant copy; EA session file, identity
(`ACCOUNT_TRADE_MODE_DEMO`, login, server, symbol) and broker checks; kill switch.

| Change | Rule |
|---|---|
| Any capable Demo broker | Capabilities the terminal reports: Demo, USD with matching tick value, IOC or FOK, supported execution mode, margin and sessions published, clock proven by a moving quote. Netting: one position. Else refused by name |
| Policy | `demo_session.py authorize`, native confirmation only, one per account, at most 31 days, replaced or revoked ones stay whole in `demo-policies.jsonl`. Never revoked while a position or outcome is open |
| Session | At most 24 h (was 90 min); nothing renews it. Timeframes are the saved ones inside the policy. May begin beside its own reconciled positions, never a foreign or unknown one |
| Arming | Last step of the same confirmation: book and ledger must match exactly, then this account's kill switch is released and entries armed through the page's own rule (`apply_exec_settings`). Any failure takes everything back |
| Restart, lost engine, host or terminal | A start engages the kill switch; the cutoff job pauses after 3 min. Only the owner's Lanjutkan re-arms, after reconciliation |
| Outcome that can be proven | Expired and never handed over, or expired in the terminal folder with no claim: `NOT_SENT`, slot freed, bar never attempted again. Anything else stays `UNCERTAIN` |
| Close attempts | A further one only after a definite refusal or non-delivery |
| No SL/TP | Owner setting, policy and session must all allow it; the EA checks the session too. Each slot is charged daily loss limit / max positions; the engine closes at that loss **while Mac, host, terminal and session run**. Not a broker limit |
| Starting capital | min(balance, capital + realized since it was set) / 100000, rounded down. Empty: balance, as before |

## Capability build (`capability.py`)
The release keeps every send constant False. A standing authorization derives a copy with exactly its own lines changed (Demo: 2, mobile: 2,
both: 4); its digest is recorded; only that build starts and only while it stands. Ending it restores the release.
EAs are three builds of one source plus discovery, hashed in `mt5/ea-manifest.sha256` (`mt5/build.sh`): `VSigDemoBridge` reads,
`VSigDemoTrader` trades and cannot notify, `VSigNotifier` notifies and has no order or book code. Order plus notification does not compile.
`VSigDemoTrader` is copied to a terminal only by the owner's authorization and removed by its revocation.

## Notifications beside orders
`MobileAlertsGrant.beside_demo` (default false, chosen by the owner) is the only exception to "never beside order capability"; the test
message keeps the full exclusion, and smoke, UAT or live capability still excludes both. Separate grant, limits, cutoff, EA, file and
receipts. A notification failure cannot reach the order path. Revoking either leaves the other. Messages name server, masked login and symbol.
New kinds: Auto Trading started and stopped, terminal disconnected and recovered.

## Emergency stop
Kill switch in every account, Demo session ended (grants and EA session file removed), notifications revoked, remaining positions stated. It
closes nothing. Open positions keep their broker SL/TP and stay reconciled; a position without SL/TP is named as unguarded.

## Evidence (offline and rehearsal; not live)
- Rehearsal with the real launcher, engine, website, host and cutoff in an isolated home, own ports, stubbed launchd, fake terminal: authorize,
  start to armed in 18 s, a synthetic entry filled to OPEN with its ticket, never-delivered entry settled, pause, resume beside its own
  position, killed host paused by the cutoff and resumed, emergency stop, restart with kill ON and the release restored, reconciliation alive.
  It found two defects now fixed: a zsh subshell that started services never returned, and over-limit settings were refused only after a restart.
- EA: four builds, 0 errors, 0 warnings; the forbidden combination fails to compile.

## Limits
One account operates at a time. Only isolated terminals VSignal prepared or knows. EAs are attached by the owner by hand. A Demo session
observes instead of, not beside, a read-only session. A live login's discovery needs a moving gold quote. The 24 h close and the loss guard run
only inside a session. If the engine's answer to the host is lost in transit, the outcome stays unknown until the owner settles it.

## UAT, first account: Markets4you / EGlobalTrade-Demo (pending the owner)
Kept apart: order plumbing, canonical-signal execution, fill and position management, handset delivery. None is live-verified yet.
