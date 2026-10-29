# MT5-2B2 offline comparison

Run from the repository root with Python 3.12:

```sh
python -B -m mt5.offline_compare /path/to/redacted-snapshot.txt /path/to/reference.json
python -B -m unittest discover -s tests/mt5 -p 'test_offline_*.py'
```

The command reads only local regular files (32 KiB snapshot, 64 KiB reference), rejects symlinks, and prints one JSON result. Valid input reports only `TIME_UNVERIFIED` and the owner-supplied reference metadata, without prices or differences. Keep files outside the repository. Do not supply account numbers, credentials, order data, or personal identifiers. Errors print no paths or input contents.

The snapshot must use the exact MT5-2A text emitted by `VSigMonexSnapshot.mq5`, with `DEMO`, `Monex-Demo`, and `XAUUSD.m` identities and completed M15/H1 OHLC plus separate running opens. Unknown or duplicate fields are refused. The redacted 2026-10-29 owner snapshot is a regression fixture only; its clock difference does not validate UTC. The reference is owner-provided UTF-8 JSON:

```json
{"provider":"TWELVE_DATA","symbol":"XAU/USD","timezone":"UTC","candles":[{"timeframe":"M15","open_time":"2026-10-29T08:30:00Z","completed":true,"returned_symbol":"XAU/USD","returned_interval":"15min","acquired_at_utc":"2026-10-29T12:00:00Z","source_provenance":"owner_transcription","open":"1.00","high":"1.10","low":"0.90","close":"1.05"}]}
```

The example prices and timestamp are synthetic format examples. Rows may be M15 or H1, up to 100 unique `(timeframe, open_time)` pairs, ascending within each timeframe; session gaps are allowed. Opens must fall on M15/H1 boundaries. Decimal prices must be strings. Every row must explicitly say `completed: true`, and `acquired_at_utc` must be at or after its interval end. `returned_symbol` and `returned_interval` are the owner's record of the provider response; `returned_interval` must be `15min` for M15 or `1h` for H1. `source_provenance` is one of `owner_api_response_copy`, `owner_export`, or `owner_transcription`. All acquisition/provenance fields and the completed flag are **owner-supplied and unverified**; they are retained for review, not treated as independent provider attestation or proof of closedness. The tool makes no provider request.

**Current real-data result is always `TIME_UNVERIFIED`.** There is no approved Monex-Demo timezone/DST rule, so the command does not produce matches or differences. The observed 2026-10-29 clock difference is consistent with UTC+3 but does not establish a trusted rule; GMT+2 and GMT+3 occur only in synthetic tests. No input `verified` flag, offset, price similarity, Mac clock, or decoded raw tick integer can unlock comparison. Quote freshness stays `UNVERIFIED`. A future reviewed code change must introduce an independently accepted, dated broker-time rule and capture evidence before the pure exact matcher can be reached from the command line. The matcher reports `MATCHED_INTERVAL` only for exact UTC opens, signed Monex minus reference Decimal OHLC differences, and explicitly `UNASSESSED` feed equivalence and `NOT_ASSESSED` trade readiness. Missing intervals are never filled.

Still needed from the owner: Monex-Demo-specific timezone/DST policy with exact 2026 transition behavior; independently verified UTC capture windows with uncertainty and fresh tick observations on ordinary days and around transitions; redacted session-boundary snapshots; and contemporaneous owner-supplied Twelve Data M15/H1 completed rows with acquisition provenance. See `docs/MT5_2B1_BROKER_TIME_FEED_COMPARISON_DESIGN.md`. Live monitoring, alerts, tolerance policy, and trading remain separate gates.
