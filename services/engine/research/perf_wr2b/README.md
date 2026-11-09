# PERF-WR2B offline attestation validator

This is a **structural** validator for owner-supplied local evidence. It never downloads data, connects to a provider, infers fills, calculates Win Rate, or certifies a source's legal rights or truthfulness. A `PASS` means only that supplied bytes satisfy this versioned structure; real use still requires independent source/rights review. Output contains fixed reason codes, counts and the manifest hash, never raw quotes, source paths, IDs or approval references.

Run from `services/engine`:

```sh
python -m research.perf_wr2b.validator /private/offline/manifest.json
```

The command-line pilot accepts only `XAUUSD`/`M5`, reference `Twelve Data`/`XAU/USD`, execution `Monex-Demo`/`XAUUSD.m`. The importable `validate(path, expected_identity=...)` uses the same instrument-agnostic checks for a separately approved scope. No validation result changes A10 replay eligibility; XAUUSD M30/H1 remain ineligible.

## Manifest `perf-wr2b-attestation-v0.1`

The manifest is JSON, at most 256 KiB. It requires `schema`, `evidence_class` (`SYNTHETIC_TEST_ONLY` or `RESTRICTED_REAL`), nonempty `instrument`, `timeframe`, `venue`, `execution_symbol`, `reference_source`, `reference_symbol`, `policy_version`, `reporting_currency`, UTC `window.start/end`, and owner-approved integer `max_quote_age_seconds` (1–86400). `approvals` must contain `source_rights`, `execution_policy`, `cohort_window`, `independent_review`, each `{ "status": "APPROVED", "reference": "<private attestation ID>" }`. Those strings are assertions; an independent reviewer must check the underlying records outside git. `cohort_counts` declares nonnegative integer `eligible`, `included`, `excluded`.

`sources` has exactly five roles: `quotes`, `coverage`, `specifications`, `costs`, `cohort`. Each descriptor has `role`, a single safe local `file` name, lowercase SHA-256 `sha256`, nonempty `source_id`, and UTC `acquired_at`. Use a canonical directory path: symlinked parent directories and leaf files, nonregular inputs (including FIFOs), paths, URL fetching and files over 16 MiB are rejected. The quote source's `acquired_at` cannot precede its latest quote. Each JSON file has `instrument`, `timeframe`, `venue`, `symbol`, `source_id`, and `rows`. Cohort `venue/symbol` must equal `reference_source/reference_symbol`; the other four must equal execution `venue/execution_symbol`. File content is hash-verified before parsing. Keep actual evidence in a restricted local directory, never git.

- `quotes.rows`: ascending unique UTC `at`, positive decimal-string `bid/ask`, `ask >= bid`. Gaps from window start through end must stay within `max_quote_age_seconds`.
- `coverage.rows`: contiguous `[start,end)` intervals exactly tiling the window, each `status=OBSERVED`. A missing, overlapping, `GAP` or conflicting interval blocks. This MVP deliberately cannot attest a window spanning a market closure; split the pilot or review a separately versioned session contract.
- `specifications.rows`: contiguous dated intervals with positive decimal-string `contract_size`, `tick_size`, `tick_value`; nonempty `contract_unit` and `calculation_mode`; and `profit_currency`/`tick_value_currency` equal to reporting currency. A differing currency blocks until conversion evidence has its own contract.
- `costs.rows`: contiguous dated intervals with finite nonnegative decimal-string `commission_per_side`, `slippage`, `fees`, finite signed decimal-string `swap`, matching `currency`, and nonempty `units` strings for all four components. A zero is acceptable only with independently reviewed proof; the validator cannot prove that proof. Bid/Ask already includes spread; no separate spread deduction is modeled.
- `cohort.rows`: unique `decision_id`, UTC `decision_at` inside window, `status=INCLUDED|EXCLUDED`, and nonempty `reason` for exclusions. Every included decision requires a strictly later quote within the approved age; counts must reconcile exactly. This confirms quote availability, **not** a fill or trade result.

All timestamps must carry UTC (`Z` or `+00:00`). Missing, malformed, JSON nested more than 64 levels, stale, conflicting or incomplete evidence returns `BLOCKED` with a fixed reason code and exit status 2. Duplicate JSON keys, nonfinite numbers, unsafe filenames and mismatched source identities also block. An empty or wholly excluded cohort returns `BLOCKED / COHORT_NON_EVALUABLE` with reconciled counts; it cannot be presented as an evaluable sample. Synthetic fixtures are the only committed examples; do not promote their `PASS` to a real-evidence claim.
