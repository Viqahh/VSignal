# Monex-Demo MT5 read-only account export (PM review pending)

**Status: offline implementation only. `NOT APPROVED` for a terminal run.**
Nothing here connects to a broker, sends an order, calls a provider, or changes
any deployed configuration. The engine, the web app and the W2 evidence
contracts are untouched; `mt5/offline_compare.py`, `mt5/local_gold_bridge.py`
and `mt5/local_gold_runner.py` are not modified by this milestone.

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

Exit codes: `0` with a JSON observation, `2` with
`{"status": "INVALID_EXPORT", ...}`.

## Owner-operated read-only UAT (do not automate)

Run only after PM approval of the two extensions above. **Claude must not enter
the MT5 login, password or investor password, and must not drive the terminal.**
The owner performs every step.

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
