# Monex-Demo MT5 read-only account export (PM review pending)

**Status: offline implementation only. Real-terminal UAT is `ON HOLD`.**
Nothing here connects to a broker, sends an order, calls a provider, or changes
any deployed configuration. `mt5/offline_compare.py`,
`mt5/local_gold_bridge.py`, `mt5/local_gold_runner.py` and the W2 evidence
contracts are not modified by this milestone.

Per PM review of PR #72, **account financials and any StarEA-related position
observation stay off real-terminal UAT until their authorization scope is
formally resolved.** No MT5 terminal run and no trading is authorized. The UAT
steps below are written for that later decision and must not be executed now;
everything that can be verified today is verified offline against fixtures.

## What this milestone adds

| File | Role |
| --- | --- |
| `mt5/VSigMonexAccount.mq5` | One-shot read-only MQL5 **Script**. Reads the account's own state and writes one terminal-local text file. Never compiled or run by CI. |
| `mt5/account_export.py` | Offline parser, integrity validator and host-observed freshness bound for that file. Opens no socket and imports no HTTP client. |
| `tests/mt5/fixtures/monex_account_2026-11-10_redacted.txt` | Synthetic offline fixture. No real account, no real login. |
| `tests/mt5/test_offline_account_export.py` | Focused tests for parsing, identity, masking, arithmetic reconciliation, freshness and the CLI. |
| `tests/mt5/test_snapshot_source.sh` | Extended with a third static-gate section over the new MQL5 source. |

### Fields read

- Account: `ACCOUNT_BALANCE`, `ACCOUNT_EQUITY`, `ACCOUNT_MARGIN_FREE`,
  `ACCOUNT_MARGIN`, `ACCOUNT_MARGIN_LEVEL`, `ACCOUNT_PROFIT`,
  `ACCOUNT_LEVERAGE`, `ACCOUNT_CURRENCY`, `ACCOUNT_SERVER`,
  `ACCOUNT_TRADE_MODE`, and `ACCOUNT_LOGIN` **only** inside the masking helper.
- `XAUUSD.m` specification: digits, point, tick size, tick value, contract size,
  minimum/step volume, spread mode and points, stop and freeze levels, chart
  price basis, profit currency.
- One current tick: Bid, Ask, raw broker tick time and `time_msc`.
- Open positions: **aggregates only** — total count, `XAUUSD.m` count, and
  summed long/short `XAUUSD.m` volume.

### What the export never contains

No login digits beyond the last three, no password, no investor password, no
token, no position ticket, magic number, open price, stop, target, per-order
profit, comment or history. The parser uses a closed allowlist, so a field this
contract does not define — including anything that looks like a credential — is
a refusal, not a passthrough.

## Validation the exporter performs

1. **Demo only.** `account_mode=DEMO`, `server=Monex-Demo`, `symbol=XAUUSD.m`
   are exact-match required in both the MQL5 guard and the parser. A real,
   contest or differently named server is refused before any write and again
   before any report.
2. **No credentials.** `masked_login` must match `\*+[0-9]{3}`; raw digits are
   refused. `credentials=NONE` and `trading_capability=NONE; read-only
   observation` are fixed strings the parser verifies.
3. **Data integrity.** `equity == balance + floating_profit`,
   `free_margin == equity - used_margin`, and
   `margin_level_percent == 100 * equity / used_margin`, each within a
   propagated two-decimal rounding allowance. Zero used margin requires zero
   margin level. Zero open positions requires zero used margin and zero
   floating profit. Symbol position count may not exceed the account total, and
   count and summed volume must agree in both directions. `ask >= bid`, all
   specification values positive, all integers in range.
4. **Freshness, host-observed only.** The broker's UTC offset and DST rule
   remain `UNVERIFIED` (G3 is `NOT GRANTED`), so broker timestamps are reported
   raw and never converted. The age bounded is the age of the export **file**
   against the host's UTC clock — the same basis as MVP2-B2 W2 host-observed
   evidence. Default bound 120 s; an export newer than the host clock is
   refused as unusable clock state, and a naive or non-UTC clock is refused
   outright. This is a **staleness guard, not a proof of recency**: the mtime it
   reads is settable by anything that can write the terminal's Files directory.
   Making it evidence would need a challenge nonce bound to the capture, as
   MT5-2A does, which this milestone does not implement.
5. **File safety.** Single-fd read with `O_NOFOLLOW`, regular-file check, 8 KiB
   size cap, control-character rejection.

The report always carries `broker_time_utc_rule: UNVERIFIED`,
`quote_freshness: UNVERIFIED`, `feed_equivalence: UNASSESSED`,
`trade_readiness: NOT_ASSESSED` and `execution_authorization: NONE`.

## Security review notes

Focused review of this diff against its one trust boundary — the export file,
written by the terminal and read by host Python. No confirmed vulnerability.
Controls in place: closed-allowlist parsing (an injected credential-shaped field
is a refusal), single-fd `O_NOFOLLOW` read with regular-file, size and
control-character checks, bounded `Decimal` inputs with no exponent form on
signed money fields, no division by a zero used margin, refusal messages that
are fixed literals and never echo file content, and a report built only from
allowlisted keys. Residual limitations, both accepted and documented: the
freshness bound rests on an owner-settable mtime (above), and the `O_NOFOLLOW`
read protects the leaf, not an owner-chosen symlinked parent directory on the
command line.

## Two boundary extensions that need PM sign-off before any terminal run

These are the reasons this milestone stops at offline review.

1. **Account financials are outside the enumerated read surface.**
   `docs/MT5_MONEX_DEMO_READINESS.md` §2 authorizes a future read-only
   component to read "symbol specifications, current Bid/Ask and completed chart
   bars". Balance, equity, free margin, margin level, leverage and a masked
   login are not in that list, and `mt5/README.md` instructs the owner never to
   *share* balances or account numbers. This export is terminal-local and host-
   local: it is never transmitted, never attached to W2 evidence and never
   published. Approval is still required to read those fields at all.
2. **Position reading touches the SAS StarEA independence rule.**
   Readiness §1 states "SAS StarEA remains independent; do not read, copy,
   modify or coordinate with its code or orders." `positions_total` and the
   `XAUUSD.m` volume aggregates will include StarEA's positions if it holds
   any. The mitigation is that the export is aggregate-only — no ticket, magic
   number, entry price, stop, target or per-order profit is read, so no
   individual order is copied — but reading the count at all is a read of that
   EA's market exposure. If PM prefers zero StarEA visibility, the fix is to
   drop the four `positions_*` fields and the loop; the margin and equity
   fields already reconcile without them.

Also unapproved and unchanged by this milestone: broker UTC offset and DST rule
(G3), host clock policy (`host_clock_proof_id`), approved bounds (D5), session
calendar (D4) and the authorized send window (G6).

## Integration with the existing `Mt5LocalReadOnlyBroker`

`services/engine/app/local_gold_broker.Mt5LocalReadOnlyBroker` (PR #69) reads a
**JSON** snapshot; this exporter writes **key=value**, because that is what an
MQL5 Script can emit safely. `broker_snapshot()` in `mt5/account_export.py` is
the whole bridge, and it only ever converts an observation that already passed
every validation above.

Field mapping: `balance`, `equity`, `free_margin`, `leverage`, `login_masked`,
`server`, `currency`, `bid`, `ask` and the `symbol_spec` block
(`symbol`, `volume_min`, `volume_step`, `volume_max`, `contract_size`,
`digits`) are carried across unchanged. `read_at_utc` is the host clock the
exporter witnessed — never a broker UTC claim. `is_demo` is true only because
`account_mode=DEMO` was validated. `trade_allowed` is **false**, which makes the
engine's "Symbol tradable" gate `BLOCK`: no MT5 send is authorized.

`volume_max` was added to the MQL5 export for this (`SYMBOL_VOLUME_MAX`),
because the engine caps sizing against it and a default would be a fabricated
broker limit.

### What the bridge refuses to invent

| Field | Treatment |
| --- | --- |
| Candle series | Not exported. The adapter already returns none for this provenance and the UI says so. |
| Commission per lot | Not exported — no MQL5 `SymbolInfo` property carries it. The adapter's documented `0` default applies, and `trade_allowed: false` means it can never price a trade. |
| Order/deal history | Not exported. `order_evidence` answers `UNKNOWN`, never `ABSENT`. |
| Per-position detail | Not exported. This export reads aggregates only. |

**Open positions are never assumed flat.** When the export reports
`positions_total=0` the bridge emits `positions: []`, because an empty book is
then the terminal's own positive statement. When it reports any open position,
the bridge emits `positions_unavailable` with the counts and the words
"Exposure is unknown, not zero", and `Mt5LocalReadOnlyBroker.positions()`
raises `BrokerUnavailable`. `/api/local/gold/exec` then reports the broker as
`DISCONNECTED` with that reason and plans nothing — the fail-closed outcome,
since sizing an entry against unknown exposure is exactly what this boundary
exists to prevent. `/api/local/gold/exec/submit` answers **503** with the same
reason: `submit` reads the position book before it plans, reserves or sends
anything, so nothing is claimed and no order row exists.

Everything the bridge cannot establish is carried under
`mt5_export_unverified` for the owner only; the adapter never reads it. It
holds `broker_time_utc_rule: UNVERIFIED`, `quote_freshness: UNVERIFIED`,
`trade_readiness: NOT_ASSESSED`, `execution_authorization: NONE`, the raw
`tick_time_server`, the used margin, margin level, floating profit and the
position volume aggregates.

### Two source changes this required

1. `Mt5LocalReadOnlyBroker.positions()` now raises `BrokerUnavailable` when the
   snapshot carries `positions_unavailable`. Six lines, and the only way to
   state "countable but not enumerable" without returning a misleading empty
   tuple.
2. `app/api/local_gold_exec._state()` now clears `account`, `symbol_spec`,
   `quote`, `candles` and `positions` when any part of a broker read raises.
   Previously a half-read broker reported `DISCONNECTED` beside a populated
   account and an empty position list, which reads as "no exposure".
3. `app/api/local_gold_exec.submit_entry()` now catches `BrokerUnavailable`
   raised inside `submit()` and answers 503. The position-book read happens
   before any plan, reservation or send, so the refusal is controlled and
   nothing reached the adapter; previously it escaped as an HTTP 500.

## Exact macOS setup and run commands

Python side, from the repository root. No install, no dependency, Python 3.12+:

```bash
python3 -B -m unittest discover -s tests/mt5 -p 'test_offline_*.py'
```

```bash
sh tests/mt5/test_snapshot_source.sh
```

Validate the shipped offline fixture (it is older than the freshness bound, so
raise the bound explicitly — this is the expected offline invocation):

```bash
python3 -c 'import datetime, json, pathlib, sys; sys.path.insert(0, "."); from mt5.account_export import observe; print(json.dumps(observe(pathlib.Path("tests/mt5/fixtures/monex_account_2026-11-10_redacted.txt"), now=datetime.datetime.now(datetime.UTC), max_age_seconds=10**9), indent=2, sort_keys=True))'
```

Validate a real export the owner just produced, with the default 120 s bound:

```bash
python3 -m mt5.account_export "$HOME/path/to/MQL5/Files/VSignal_MT5_ACCT_<time_msc>.txt"
```

```bash
python3 -m mt5.account_export --max-age-seconds 300 "$HOME/path/to/VSignal_MT5_ACCT_<time_msc>.txt"
```

Validate and also write the engine adapter's JSON snapshot in one step. The
file carries account financials, so it is created with mode **0600** in the
create call itself — before any byte is written, and a permissive umask cannot
widen it. The create stays exclusive, so a snapshot the engine may be reading
is never overwritten, and a relative path, a missing or symlinked parent
directory, or a symlink planted at the target is refused rather than written
through:

```bash
python3 -m mt5.account_export --broker-json "$HOME/vsignal/mt5_account.json" "$HOME/path/to/VSignal_MT5_ACCT_<time_msc>.txt"
```

Point the engine at that file (loopback-only Gold routes, owner token, both
already required):

```bash
export VSIGNAL_LOCAL_GOLD_MT5_ACCOUNT_FILE="$HOME/vsignal/mt5_account.json"
```

Exit codes: `0` with a JSON observation, `2` with
`{"status": "INVALID_EXPORT", ...}` or
`{"status": "BROKER_JSON_NOT_WRITTEN", ...}`. A refused export writes no JSON.

## Owner-operated read-only UAT — `ON HOLD`, do not run

**Held by PM review of PR #72 until the authorization scope for account
financials and StarEA-related position observation is formally resolved.** Not
to be run now. Recorded here so the eventual run is reviewable. **Claude must not enter
the MT5 login, password or investor password, and must not drive the terminal.**
The owner performs every step, and only after the hold is lifted.

1. In the already-running MT5 terminal, confirm the server is exactly
   `Monex-Demo`, the account is **Demo**, and `XAUUSD.m` is available. Leave SAS
   StarEA and its chart untouched. Do not log out and do not re-enter
   credentials for this test.
2. **File → Open Data Folder** in that terminal. Open `MQL5/Scripts` and copy
   `mt5/VSigMonexAccount.mq5` there. Use the terminal command rather than
   guessing a Wine prefix path, which differs between installations.
3. Open the file in MetaEditor and compile it. Resolve any compile error before
   running. Refresh **Scripts** in the MT5 Navigator.
4. Open a **separate** `XAUUSD.m` chart with no EA attached. Drag the script
   onto that chart once. Do not enable algorithmic trading, DLL imports or
   WebRequest for it. A Script runs once and exits.
5. **File → Open Data Folder** again, then `MQL5/Files`. Expect
   `VSignal_MT5_ACCT_<time_msc>.txt`. This is the terminal-local folder, not
   `Terminal/Common/Files`. A second run within the same tick refuses to
   overwrite the first file.
6. If the Experts/Journal tab reports a refusal, no valid export was produced.
   Do not treat an earlier file as current.
7. Within the freshness bound, run `python3 -m mt5.account_export <file>` on the
   host. Record the JSON.
8. Before sharing anything, open the file and confirm `masked_login` shows only
   three digits and that no other account identifier appears. Share the JSON
   observation rather than the raw file where possible. Never share account
   numbers, credentials or per-order detail.
9. Confirm SAS StarEA is still attached, still running, and that no order was
   placed or modified during the test.

## What still requires manual terminal verification

- MQL5 compilation of `VSigMonexAccount.mq5` in MetaEditor (never compiled here).
- That `ACCOUNT_MARGIN_LEVEL` on this broker is reported in percent, and that
  the reconciliation tolerance holds against real values.
- That `AccountInfoDouble` succeeds without algorithmic-trading permission.
- That `ACCOUNT_LOGIN` is long enough for masking to retain only three digits.
- Real `XAUUSD.m` specification values, the real spread and the real
  stop/freeze levels.
- Wine/macOS terminal path, MT5 build, and that a Script can read these fields
  with no DLL, WebRequest or trading permission.
- Behaviour with more than one open `XAUUSD.m` position and with a flat account.
- Anything about broker UTC alignment, DST or quote age: still `UNVERIFIED`.
