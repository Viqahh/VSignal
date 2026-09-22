# A10B1 — Historical Evaluation Core + Outcome Resolver

**D133 implementation, hardened by external review in D134, accepted in
D135.**

**Status: `DONE / ACCEPTED` (D135).**

Independent external review of D133 + D134 returned **PASS, P0 = 0 /
P1 = 0 / P2 = 0**; D134 CI run `35704197020` was green on `engine` and
`web` for the exact accepted SHA `e6bfb736fb9552f6c924967ddfa5805d31612d84`,
and that run is the acceptance gate.

**This acceptance covers the outcome core's runtime semantics only** —
the domain identities, `historical-outcome-policy-v0.2`, the
seven-timeframe resolver, `AMBIGUOUS` semantics, Mode A, Mode B, the
deterministic/`Decimal`/UTC boundary, Phase 7 parity, and package
correctness. It does **not** mean a historical dataset exists, that
historical performance has been evaluated, that VSignal has a validated
win rate, that profitability has been demonstrated, that
forward-observed evidence exists, or that predictive ML research is
unlocked. **`HISTORICAL_SIMULATED` remains distinct from
`FORWARD_OBSERVED`, no global "VSignal accuracy" number exists, and A10
overall is `ACTIVE`, not complete.** **A10B2 is `UNLOCKED / NEXT` and has
not started.**

**D134 external review:** P0 = 0, P1 = 2, P2 = 2 — all four closed.
**P1-1**: `AMBIGUOUS` no longer asserts a stop exit (§6.1). **P1-2**: UTC
is now enforced at the pure input boundary and in the domain model
(§10.1). **P2-1**: the Mode B close-time correction was **accepted** and
the design document annotated, with no version bump (§9.1). **P2-2**: the
parity coverage was broadened with a cross-timeframe matrix (§12).

A10B1 is the first A10 runtime slice. It implements the pure
historical-evaluation foundation and the seven-timeframe historical
outcome resolver accepted in A10A. **No dataset was downloaded, no
historical evaluation was run, and no performance number was produced.**

`A10A = DONE / ACCEPTED` · `A10 = ACTIVE` · `A10B = ACTIVE /
IMPLEMENTATION` · `A10B1 = DONE / ACCEPTED` (D135) ·
`A10B2 = UNLOCKED / NEXT` (not started) · `A11-A14 = LOCKED / FUTURE`

## 1. What was implemented

```
services/engine/app/historical_evaluation/
  __init__.py     public surface
  domain.py       frozen identities, evidence class, target states, result model
  errors.py       stable input-contract error surface
  outcomes.py     historical-outcome-policy-v0.2 resolver
```

No placeholder modules were created for `dataset.py`, `opportunities.py`,
`replay.py`, `aggregation.py` or `report.py` — those are later A10B
slices and speculative scaffolding was deliberately avoided.

## 2. Frozen identities

```python
HISTORICAL_EVALUATION_VERSION     = "historical-evaluation-v0.2"
HISTORICAL_DATASET_VERSION        = "historical-dataset-v0.1"
HISTORICAL_OUTCOME_POLICY_VERSION = "historical-outcome-policy-v0.2"
EvidenceClass.HISTORICAL_SIMULATED
```

`EvidenceClass` has exactly one member. `FORWARD_OBSERVED` is A11's and is
deliberately absent, so no A10 code path can label its output as
forward-observed.

`TargetState` = `OPEN` / `TP_HIT` / `SL_HIT` / `EXPIRED` / `AMBIGUOUS` /
`INSUFFICIENT_DATA`. `OPEN` exists for symmetry with the A7/A11
vocabulary; a closed historical window does not produce it.

## 3. Result model

```python
@dataclass(frozen=True)
class HistoricalTargetOutcome:
    state: TargetState
    exit_reference: Decimal | None      # simulated, never an asserted fill
    occurred_at: datetime | None
    resolution: HistoricalResolution
    evidence_timeframe: str | None      # which lower TF decided, if any
```

Frozen, `Decimal`-only (a float `exit_reference` raises `TypeError`),
UTC-only.

`HistoricalResolution` mirrors the accepted Phase 7 vocabulary one-for-one
for the shared cases (`TARGET_INTRABAR`, `STOP_INTRABAR`,
`TARGET_GAP_CAPPED`, `STOP_GAP`, `LOWER_TIMEFRAME_TARGET`,
`LOWER_TIMEFRAME_STOP`, `TIME_EXPIRED`, `INSUFFICIENT_DATA`) so parity is
directly comparable, plus three A10-owned codes for the accepted
divergences: `PARTIAL_HORIZON_TARGET`, `PARTIAL_HORIZON_STOP`,
`AMBIGUOUS_UNRESOLVED`.

## 4. Why A10 owns a resolver (the F-1 resolution, implemented)

`app.backtest.barriers` resolves `base_seconds` from the frozen **v1**
`app.market_data.symbols.TIMEFRAME_SECONDS` (`M15`/`H1`/`H4` only), and
`services/engine/app/backtest` is a frozen legacy production path in
`_FROZEN_LEGACY_PRODUCTION_PATHS`. Phase 7 therefore cannot be extended to
seven timeframes and must not be modified.

`tests/historical_evaluation/test_outcomes_parity.py` proves this
concretely: calling the Phase 7 resolver with a `D1` ambiguity raises
`KeyError`, while the A10 resolver handles it deterministically.

The A10 resolver uses the accepted public
`app.trading_modes.domain.TIMEFRAME_SECONDS_V2`, imports **no** Phase 7
symbol, and never monkey-patches anything. An AST-based structural test
enforces this on every module in the package — inspecting real import
statements and executable text only, so a docstring explaining *why* A10
owns its resolver is not mistaken for a dependency.

## 5. Open-first barrier semantics (preserved exactly)

For **BUY**, per candle in chronological order:

- `open <= stop` → `SL_HIT` at the **observed open**, timestamped at
  `open_time`, `STOP_GAP`;
- `open >= target` → `TP_HIT` **capped at the target**, timestamped at
  `open_time`, `TARGET_GAP_CAPPED`;
- else `target_hit = high >= target`, `stop_hit = low <= stop`.

For **SELL** the mirror: `open >= stop` → `STOP_GAP`; `open <= target` →
`TARGET_GAP_CAPPED`; `target_hit = low <= target`,
`stop_hit = high >= stop`.

Target only → `TP_HIT` at target, timestamped at `close_time`. Stop only →
`SL_HIT` at stop, timestamped at `close_time`. Neither, with the horizon
fully covered → `EXPIRED`. Truncated evidence → `INSUFFICIENT_DATA`,
never `EXPIRED`.

## 6. Accepted divergence 1 — first-class `AMBIGUOUS`

When one authoritative candle spans **both** barriers and no accepted
finer evidence establishes ordering, A10 returns **`AMBIGUOUS`**. Phase 7
returns `LOSS` / `AMBIGUOUS_SL_FIRST`. This is intentional and is covered
by an explicit divergence regression, because coercing "we do not know"
into "a loss" would bias a product win rate.

### 6.1 `AMBIGUOUS` asserts no exit barrier (D134 P1-1)

D133 could construct `AMBIGUOUS` with `exit_reference = stop` when a
lower-timeframe candle itself spanned both barriers. That was wrong:
`AMBIGUOUS` means authoritative evidence proves both barriers occurred
within the evaluated interval but **cannot establish their order**, so no
authoritative exit barrier is known and asserting one fabricates an
execution price.

**Frozen invariant: every `AMBIGUOUS` result has
`exit_reference is None`** — for base-timeframe irreducible ambiguity,
for Mode A lower-timeframe ambiguity, and for Mode B lower-timeframe
ambiguity alike. It is enforced in `HistoricalTargetOutcome.__post_init__`
so **no** code path can construct a violating result, and the internal
`_Hit.exit_reference` was narrowed to `Decimal | None` to carry it.

`occurred_at` still records the candle in which ambiguity was
established, and `evidence_timeframe` still records the lower timeframe
when lower evidence was the source. `AMBIGUOUS` is never converted to
`SL_HIT` or `TP_HIT`. Resolved outcomes are unaffected and still carry a
`Decimal` exit reference.

## 7. Finest-first lower-timeframe policy

```
D1  -> (M1, M5, M15, M30, H1, H4)
H4  -> (M1, M5, M15, M30, H1)
H1  -> (M1, M5, M15, M30)
M30 -> (M1, M5, M15)
M15 -> (M1, M5)
M5  -> (M1,)
M1  -> ()
```

Read-only `MappingProxyType` over immutable tuples; mutation raises
`TypeError`. Finest-first is load-bearing: the first *fully covering*
candidate decides, so a coarse-first order would forfeit resolution finer
data could have provided. Phase 7's own map is untouched. This policy
belongs to `historical-outcome-policy-v0.2`.

## 8. Mode A — full-base-candle ambiguity escalation

A lower candidate may resolve a complete ambiguous base candle only if it
**fully reconstructs** it: exact expected bar count
(`base_seconds // lower_seconds`), `first.open_time == base.open_time`,
`last.close_time == base.close_time`, `first.open == base.open`,
`last.close == base.close`, `max(high) == base.high`,
`min(low) == base.low`, plus canonical contiguous spacing and a single
symbol.

The last two checks are stricter than Phase 7's, which relies on its
series being globally gap-free. They only reject input that already
violates the accepted dataset contract, so they never change the outcome
for contract-valid data — and parity is asserted over contract-valid
input.

An unavailable or inconsistent candidate **falls through** to the next
accepted candidate. If ordering remains unresolved at the finest
available evidence, the result is `AMBIGUOUS` — Phase 7's SL-first
fallback is deliberately not applied.

## 9. Mode B — partial-horizon observation

When `expires_at` falls before the first complete base candle closes
(the horizon contains zero base candles), A10 resolves from
lower-timeframe evidence instead of reporting `INSUFFICIENT_DATA`. This is
what makes `SCALPING` + `H4` and `SCALPING` + `D1` resolvable.

Mode B deliberately does **not** reconstruct an unfinished base candle —
there is none to reconstruct. A dedicated regression proves resolution
still succeeds when the base candle's OHLC bears no relation to the
evidence slice.

A candle is evidence iff `open_time >= entry_time` **and**
`close_time <= expires_at`. Exact coverage requires
`first.open_time == entry_time`, `last.close_time == expires_at`,
canonical contiguous spacing, no gaps, no overlap, one symbol, and an
exact expected count. Anything short of that is `INSUFFICIENT_DATA`.

### 9.1 Convention-aware expected count (accepted D134 P2-1)

The accepted design expressed the count as
`(expires_at - entry_time) / lower_timeframe_seconds`. Taken literally
that is **never** satisfiable against real candles, because the accepted
`expires_at` is `analysis_candle.close_time + horizon` and Binance klines
close at `open + interval - 1ms`. A 3-hour SCALPING horizon therefore
spans `10799.999s`, not `10800s`, and `10799.999 / 60` is not a whole
number.

The implementation recovers that epsilon **from the candles themselves**
rather than hard-coding 1 ms:

```
epsilon = interval - (first.close_time - first.open_time)
total   = (expires_at - entry_time) + epsilon
require total % interval == 0  and  len(slice) == total // interval
```

This yields the intended exact-tiling requirement, stays correct if the
close-time convention ever becomes `open + interval`, and is additionally
backed by the structural checks (first open, last close, contiguity).
**External review accepted this in D134** as a formula clarification, not
a new outcome semantic, and **no version identity was bumped**. The
accepted design document now carries a labelled D134 clarification beside
the Mode B rule. The accepted rule — *exact, complete, gap-free coverage
of the evaluation interval, else `INSUFFICIENT_DATA`* — is unchanged.

Lower-timeframe candles are **outcome evidence only**. They never
recompute features, strategy, `AUTO` routing, or risk geometry.

## 10. Causal boundary and the UTC input contract

`resolve_target_historical()` is pure input → pure result. It computes no
features, calls no strategy/`AUTO`/risk logic, reads no wall clock, and
touches no provider. The entry boundary is derived from
`series[entry_index].open_time` — the accepted `NEXT_BAR_OPEN` reference
point — so it can never disagree with the series it resolves against.

### 10.1 UTC enforced at the pure boundary (D134 P1-2)

D133 validated only some timestamps. The canonical `Candle` model does
not mechanically guarantee UTC, so the resolver now defends its own pure
input boundary: **every** `open_time` and `close_time` of the base series
and of every supplied lower-timeframe series is validated to be
timezone-aware with an offset of exactly zero, raising the stable
`NonUtcTimestampError` otherwise.

Timestamps are **never silently converted** — there is no `astimezone()`
normalization shortcut, and an AST-based regression proves the resolver
contains no `.astimezone(...)` or `.replace(...)` attribute call on a
timestamp. Validation runs **once near the public boundary**, not
repeatedly inside deeper helpers.

`HistoricalTargetOutcome.__post_init__` additionally requires a non-`None`
`occurred_at` to be timezone-aware UTC, as defence-in-depth for callers
that construct a result directly.

Timestamp contract violations are **input-contract errors** and raise.
Ordinary incomplete market evidence remains `INSUFFICIENT_DATA` and never
raises.

## 11. Errors

Only **input-contract** violations raise:
`UnsupportedHistoricalTimeframeError`, `InvalidBarrierSideError`,
`InvalidBarrierGeometryError` (non-`Decimal`, non-finite, or inverted
geometry), `NonUtcTimestampError`, and
`InconsistentLowerTimeframeInputError` (a series keyed `M5` that actually
contains other-timeframe or mixed-symbol candles).

Ordinary market-evidence insufficiency is **never** an exception — it
resolves to `INSUFFICIENT_DATA`. Coverage/consistency shortfalls in a
lower candidate cause fall-through to the next candidate, not an error.

## 12. Phase 7 parity contract — results

All nine shared non-divergent cases pass with exact agreement on
normalized state, `exit_reference`, `occurred_at` and resolution code:

| # | Case | Result |
| --- | --- | --- |
| 1 | BUY target intrabar | PASS |
| 2 | SELL target intrabar | PASS |
| 3 | Stop intrabar | PASS |
| 4 | Target gap | PASS |
| 5 | Stop gap | PASS |
| 6 | Expiration | PASS |
| 7 | Insufficient data | PASS |
| 8 | Lower-timeframe target resolution | PASS |
| 9 | Lower-timeframe stop resolution | PASS |

**D134 P2-2** broadened this with a representative cross-timeframe
matrix: the same five shared behaviours — target intrabar, target gap,
stop gap, expiration, insufficient data — are re-run against the public
Phase 7 resolver on **each** of `M15`, `H1` and `H4`, proving the shared
behaviour is not accidentally `H1`-specific. The original nine cases are
retained unchanged, BUY/SELL mirror coverage is not duplicated into a
Cartesian explosion, and a guard asserts the parity suite actually invokes
the live public resolver rather than comparing against copied constants. Lower-timeframe parity uses `M15` evidence under an `H1` base —
the finest granularity *both* resolvers can express, since Phase 7's
candidates must come from its v1 map.

Only the three accepted divergence classes exist, each test-isolated:
first-class `AMBIGUOUS`; expanded `M1`/`M5`/`M30`/`D1`; partial-horizon
resolution.

## 13. Packaging

`services/engine/pyproject.toml` gained exactly one entry,
`"app.historical_evaluation"`, in the existing explicit
`[tool.setuptools] packages` list. Automatic discovery was **not**
introduced. An offline packaging regression mirrors the accepted A8B/A9B
proofs: it asserts the `pyproject.toml` entry and imports the package in a
subprocess whose working directory is outside the repository and whose
`PYTHONPATH` is stripped — proving the import does not succeed merely
because tests run from `services/engine`.

## 14. Verification

- `ruff check .` — all checks passed
- `pytest -q tests/historical_evaluation` — **97 passed** (62 at D133,
  +35 D134 regressions)
- `pytest -q tests/test_historical_guard_scope.py` — **14 passed**
- `pytest -q` (full engine suite) — **2506 passed, 151 skipped**, 0
  failed
- `services/engine/app/backtest` tree hash unchanged:
  `b08270aa6203264b0e1769783652437ab3fc01e4`
- `services/engine/tests/backtest` unchanged:
  `32eed2948c988ba24a1022122ecbea2a996a5936`
- `services/engine/research` unchanged:
  `75ac0359d1d6d3516872cc56f5b11ac3ad9f2b8c`

All tests are offline and synthetic. **Binance live = 0, Alpha Vantage =
0, Gemini = 0, Vercel = 0.**

## 15. Deliberately not implemented

Dataset download, Binance historical pagination, dataset manifest/hash
generation, opportunity generation, `HistoricalDecisionSnapshot` replay,
`AUTO` historical replay, risk Stage-B orchestration, the
`HistoricalObservation` stream, aggregation, `TP-vs-SL` metrics, Signal
Coverage, `ReportCore`, the envelope, any API endpoint, persistence, UI,
and any deployment change. Those are later A10B slices.

**No historical performance number was generated.**

## 16. Protected research

`R2C = LOCKED / DO NOT RUN`; `Phase 12B = LOCKED / DO NOT RUN`;
`2025 MODEL PERFORMANCE = UNCONSUMED`; `2026 EXTERNAL HOLDOUT =
UNTOUCHED`. No protected performance/holdout artifact was read, and
`services/engine/research/` is byte-identical. A10B1 does not authorize
predictive-model research.
