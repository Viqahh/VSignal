# A11 — Forward Signal Lifecycle & Outcome Tracking (A11A design freeze)

**Status: `A11A = COMPLETE / ACCEPTED` (D168).** Documentation and contract
only — a **design acceptance**, never authorization to implement. External
review returned **CORE CONTRACT = PASS** and accepted revision 5.
**A11B = `COMPLETE / ACCEPTED`** (D169 implementation, D170 hardening
P1-13..P1-19, D171 final hardening P1-20..P1-24, D172 external acceptance) —
the identity and persistence core built from this contract. **A11C =
`COMPLETE / ACCEPTED`** (D179; implemented in D173 and hardened through
D174/D175/D176/D177/D178) — the pure resolver, lifecycle graph and
`forward-session-policy-v0.1` implemented from §4, §5, §6.4a and §6.5, with
no migration required. External review returned **PASS**, `P0=0 / P1=0 /
P2=0`, covering the **pure/offline** semantics only: no provider
acquisition, runtime hook, worker, API, UI or metric is accepted by it.
**A11D = `COMPLETE / ACCEPTED`** (D187 final external acceptance; D181
implementation, hardened in D182, D183 and D184, with the D185 acceptance
corrected by D186 and re-recorded in D187) — runtime
capture, provider-backed acquisition and callable ingestion built on this
contract, adding no provider and no migration. That acceptance covers the
runtime machinery only, not a controlled live provider smoke, production
provider reliability, availability, quotas or SLOs, autonomous polling,
any scheduler or worker, metrics, analytics, UI, a public performance API,
any forward-performance claim, or A12/A13 — and it asserts nothing about
whether production forward tracking is enabled. **A11E = `COMPLETE / ACCEPTED`**
(D197 owner acceptance and merge; D188, hardened in D189-D193; Run #2 in
D194, evidence export in D195, fail-closed fixture guard in D196) — the
bounded controlled-forward-smoke operator and two authorized live runs.
Accepted for **forward-observation machinery only**, with Run #2 Attempt
1's destroyed event store as a documented historical exception and crypto
v3 plus live `ACQUISITION_COVERAGE`, `GAP_RECORDED`, `EVIDENCE_CONFLICT`
and mixed provenance retained as untested: see
`docs/A11E_CONTROLLED_FORWARD_SMOKE.md`. **A11 overall = `COMPLETE /
ACCEPTED` (D197).** A12 is unlocked for **design only** —
`docs/A12_PERFORMANCE_ANALYTICS_DESIGN.md`; A13 remains `LOCKED / FUTURE`. **A11 =
`ACTIVE / NOT COMPLETE`. A12 and A13 remain `LOCKED / FUTURE`.**

**This document is the frozen A11A contract as accepted at D168 and is not
rewritten by later implementation.** Statements below about what "is not
implemented" describe the design-freeze moment, not today; the current
implementation status is the pointer above, and the per-slice record is in
`docs/DECISIONS.md` D168-D196.

**Revision 5 — accepted.** The first review returned **CHANGES REQUIRED** with P1-1..P1-4
and decisions on OQ-1..OQ-5 (§15). The re-review accepted those as correctly
applied and returned **P1-5..P1-8** plus a frozen decimal canonicalisation
and a three-store persistence model (§16). Final review accepted those and
returned **P1-9..P1-12** (§17), including an authoritative reversal of the
earlier P1-5 regression. All are applied here. This revision is **not**
self-accepted and remains `REVIEW_PENDING` until external acceptance. No runtime code, migration, job, API or UI is implemented by
this slice, and none may be until A11A is externally accepted.

**A10 remains `COMPLETE / ACCEPTED` (D167) and frozen.** Nothing here reruns
historical replay, modifies sealed A10 evidence, opens protected 2025/2026
research or holdout material, or tunes any strategy, risk, feature or
threshold.

**Ownership boundary.** A11 owns immutable forward-signal identity, the
forward lifecycle, target-level forward outcome tracking and a versioned
forward outcome policy. **A12** owns analytics aggregation, the API and the
Performance UI. **A13** owns production hardening and runtime operations.
Neither is designed or unlocked here.

---

## 1. Current-runtime inventory

Every claim below is from the accepted runtime at
`f68d06eccfae0c74fc5e5082eb216bff283e93e9`.

### 1.1 What constitutes a forward-trackable generated signal

Exactly **two** runtime surfaces produce an actionable, directional plan with
entry, stop and at least one target. Only these are trackable.

**(a) Crypto v3 — `decision-support-analysis-v0.3`**

- `app/multi_strategy/analysis.py` → `build_analysis_snapshot_v3()`,
  `DecisionSupportAnalysisV3`, `StrategyAnalysisV3`, `RiskScenarioV3`.
- `app/multi_strategy/risk.py` → `evaluate_risk_v3()`, `RiskDecisionV3`
  (`risk-v0.3`).
- Trackable **only** when `strategy_analysis.status is AVAILABLE`,
  `risk_scenario.status is AVAILABLE`, `decision.direction` is `BUY`/`SELL`,
  and `entry`, `stop`, `targets` and `expires_at` are all present.
- `RiskDecisionV3` is the **richest identity carrier in the codebase**:
  `risk_version`, `strategy_family`, `strategy_version`, `feature_version`,
  `symbol`, `timeframe`, `analysis_open_time`, `trading_style`,
  `candidate_direction`, `direction`, `analysis_price`, `entry`, `stop`,
  `targets`, `holding_horizon_seconds`, `expires_at`, `signal_strength`,
  `risk_reasons`.

**(b) Cross-asset — `cross-asset-analysis-v0.1`**

- `app/cross_asset/runtime.py` → `CrossAssetAnalysis`,
  `cross_asset_risk_levels()`, `CrossAssetSignalDecision`
  (`cross-asset-risk-v0.1`, `cross-asset-features-v0.1`).
- Route `POST /api/v1/cross-assets/analysis`.
- Actionable when `direction` is not `NO_TRADE`; the model's own validator
  then guarantees `entry`, `stop_loss` and `take_profit` are present and
  correctly ordered. **Actionable is necessary but NOT sufficient for
  tracking** — see the trackable-surface matrix in §1.4, which excludes
  `DAILY_REFERENCE` and date-keyed `D1` (P1-1, P1-2).
- Carries `instrument`, `asset_class`, `timeframe | None`, `data_shape`,
  `style`, `strategy_requested`, `strategy_used`, `generated_at`,
  `latest_observation`, `provider`, `data_semantics`,
  `capability_provenance`.

### 1.2 Informational only — never tracked

- **Scanner** (`app/scanner/models.py`, `daily-scanner-v0.2`). Its contract
  states it "deliberately has no `confidence`/`probability`/
  `reference_entry`/`stop`/`target`/AI field". With no plan there is nothing
  to resolve. **Not trackable, by contract.**
- **Chart review** (`app/chart_review/`) and **AI explanations**
  (`app/explanations/`) — narrative over an already-sealed artifact.
- **Market overview / candles** routes — raw observation.
- `Direction.NO_TRADE` analyses on either surface — a decision not to act
  has no barrier to resolve. **Durably recorded in
  `forward_decision_opportunities` with disposition `NO_TRADE`** (§7.0),
  never as a tracked signal. The same store records unavailable analyses,
  non-trackable surfaces and `PLAN_ALREADY_EXPIRED`, so the forward decision
  population is reconstructible without outcome data.
- **Legacy v1/v2 analysis** (`decision-support-analysis-v0.1`/`v0.2`,
  `risk-v0.1`/`v0.2`) remain routed but are superseded by v3. A11 tracks
  **v3 and cross-asset only**; adding a legacy surface later is a versioned
  decision, not an implementation detail.

### 1.3 Which output has sufficient immutable identity

Neither artifact is self-sufficient, and the gap matters:

- `DecisionSupportAnalysisV3` has **no symbol, no timeframe and no
  timestamp**. Its symbol/timeframe/candle live in
  `market_overview` (`MarketOverview.symbol`, `.timeframe`,
  `.latest_closed_candle`, `.market_data_as_of`, `.market_data_provider`,
  `app/analysis/models.py:128`) and are restated inside `RiskDecisionV3`.
  **`RiskDecisionV3` + `MarketOverview` together are sufficient.**
- `CrossAssetAnalysis` is self-sufficient for identity *except* that it has
  **no expiry** (§5.3) and that `latest_observation` is a **string** whose
  shape varies by surface (§1.4).
- **Cross-asset exposes no `strategy_version` and no `router_version`.**
  Verified: zero occurrences of either in `app/cross_asset/runtime.py`. Its
  only version fields are `contract_version`, `feature_version` and
  `risk_version`. Any identity contract must therefore use a **literal
  `NONE`** for the two absent fields rather than invent values (§2).
- Neither carries a server-minted signal id today. A11 must mint one.

### 1.4 Trackable-surface matrix — frozen for A11 v0.1 (OQ-5, P1-1, P1-2)

| Surface | `data_shape` | timeframe | **Tracked v0.1** | Target levels | Expiry source |
| --- | --- | --- | --- | --- | --- |
| crypto `decision-support-analysis-v0.3` / `risk-v0.3`, actionable | — | any accepted | **YES** | TP1, TP2, TP3 | `RiskDecisionV3.expires_at` |
| cross-asset `cross-asset-analysis-v0.1`, actionable, **intraday OHLC** | `OHLC` | `M1 M5 M15 M30 H1 H4` | **YES** | `PRIMARY` | derived (§5.3, OQ-1) |
| cross-asset, actionable, **D1 OHLC** (date-keyed) | `OHLC` | `D1` | **NO** | — | — |
| cross-asset, actionable, **`DAILY_REFERENCE`** | `DAILY_REFERENCE` | none | **NO** | — | — |
| any `Direction.NO_TRADE` | — | — | **NO** | — | — |
| legacy v1 / v2 analysis | — | — | **NO** | — | — |
| scanner `daily-scanner-v0.2` | — | — | **NO** | — | — |
| chart review · AI explanation | — | — | **NO** | — | — |

The intraday set is exactly `CROSS_ASSET_TIMEFRAMES` minus `D1`, verified
against `TIMEFRAME_SECONDS_V2`: `M1 60`, `M5 300`, `M15 900`, `M30 1800`,
`H1 3600`, `H4 14400` — each an exact UTC bar clock — versus `D1 86400`,
which the runtime keys by **date**.

**Why `DAILY_REFERENCE` is excluded (P1-1).** It carries **one published
value per date, not OHLC**. It cannot honestly establish `high >= target`,
`low <= stop`, same-bar TP/SL ambiguity, or first-touch order. Resolving
such a plan through the OHLC barrier resolver would manufacture a verdict
the evidence cannot support. **No reference-point approximation is
invented.**

**Why date-keyed `D1` is excluded (P1-2).** The runtime is explicit:
`latest_observation` "intentionally remains a string: intraday OHLC has an
ISO datetime while D1 OHLC/reference data has an ISO date. Converting the
latter to midnight would invent an observation instant." A11 **must not
manufacture midnight UTC** to satisfy a shared schema. So:

- **crypto** retains its exact `Candle` open/close datetimes;
- **cross-asset tracked v0.1** cells are intraday OHLC with an exact UTC bar
  open time;
- **date-keyed `D1` and `DAILY_REFERENCE`** require a future, separately
  reviewed session-clock and causal-cut contract before they can be tracked.

**These exclusions are not a judgement on those surfaces.** D1 OHLC and
`DAILY_REFERENCE` remain valid, accepted runtime analysis surfaces. They are
simply not forward-outcome-trackable under `forward-outcome-policy-v0.1`. A
later separately reviewed policy may add them.

### 1.5 Does History/Journal already store enough?

**No. A11 needs a sibling append-only model.** From
`app/history/schema.py` and `app/history/models.py`:

| History/Journal property | Why it disqualifies it as the forward tracker |
| --- | --- |
| `owner_key String(64)`, every index owner-scoped | Per-browser anonymous scope, explicitly "not full account authentication". Forward tracking is **system-owned** and must exist independently of any viewer. |
| Rows exist only on an explicit user save (`SaveHistoryRequest`) | A forward signal must be sealed when it is **generated**, not when someone chooses to keep it. Opt-in persistence would silently bias the tracked population — a correctness problem for A12, not a storage preference. |
| `history_note_revisions` is mutable, revisioned, user-authored | Forward outcome evidence must be immutable and machine-authored. |
| No lifecycle, target-level, barrier or outcome column | The entire A11 payload is missing. |
| `artifact_type` spans analysis, chart review, cross-asset | A journal of heterogeneous artifacts, not a registry of resolvable plans. |

**Reuse the patterns, not the table.** A11 should reuse: the aware-UTC
`_TS` column type, the `payload_json` + `payload_digest` sealing pattern,
`idempotency_key`, the canonicalisation helpers
(`app/history/signing.py` → `canonicalize_artifact`, `payload_digest_hex`),
and the `alembic/versions/` conventions. `app/snapshot_signing.py` is the
precedent for sealing an artifact by digest.

### 1.6 Reusable accepted concepts — the design is already anticipated

- `app/historical_evaluation/domain.py` — `EvidenceClass` has exactly one
  member, `HISTORICAL_SIMULATED`, with the comment that
  "`FORWARD_OBSERVED` is A11's and is deliberately not a member here".
- `TargetState` already defines `OPEN / TP_HIT / SL_HIT / EXPIRED /
  AMBIGUOUS / INSUFFICIENT_DATA`, and documents that `OPEN` "exists for
  symmetry with the A7/A11 vocabulary". **A11 reuses this vocabulary
  verbatim** and is the first consumer for which `OPEN` is reachable.
- `historical-outcome-policy-v0.2` — the accepted barrier/ambiguity
  semantics (§5.4).
- `opportunity_id()` (`app/historical_evaluation/aggregation.py:104`) — the
  accepted identity *construction style* (version-prefixed,
  newline-joined, full SHA-256, never truncated, `timespec="seconds"`).
  A11 copies the style, **not** the field list: it is anchored on
  `dataset_hash`, which forward evidence has no equivalent of (§9).

---

## 2. Forward signal identity

`FORWARD_SIGNAL_IDENTITY_VERSION = "forward-signal-v0.1"`.
**Implemented and externally accepted in A11B** (D172); not bumped by
any later pass.

### 2.1 Two keys, not one

A single key cannot satisfy all five prevention requirements at once, so the
design uses two digests over the same canonical style as `opportunity_id()`.

**`forward_signal_id`** — full SHA-256, newline-joined, in this exact order:

```
FORWARD_SIGNAL_IDENTITY_VERSION
FORWARD_OBSERVED                  # evidence class, literal
asset_family                      # CRYPTO | FOREX | METAL | INDEX
instrument
timeframe                         # always a real intraday timeframe (§1.4)
trading_style
requested_strategy_family
selected_strategy_family
direction                         # BUY | SELL only
analysis_bar_open_time            # aware UTC, isoformat(timespec="seconds")
analysis_bar_close_time           # aware UTC, isoformat(timespec="seconds")
entry
stop
target_policy_version
target_geometry                   # see below -- levels AND prices
analysis_contract_version
feature_version
strategy_version                  # or literal "NONE"
router_version                    # or literal "NONE"
risk_version
```

**`target_geometry` binds the actual immutable prices, not just the labels**
(identity hardening). Canonical form: `level=price` pairs joined by `;` in
stable level order, with the price rendered by the accepted decimal
canonicalisation:

```
crypto        1=<price>;2=<price>;3=<price>
cross-asset   PRIMARY=<price>
```

Binding only the labels would have let two materially different plans over
the same slot — same entry and stop, different target prices — collide on
one identity. They now cannot.

Both timestamps are **exact aware-UTC instants**. Because date-keyed
surfaces are excluded from tracking (§1.4), no identity ever needs a
manufactured midnight.

### 2.1 Canonical decimal format for identity (frozen)

`entry`, `stop` and every target price enter the identity preimage through
**one** deterministic numeric canonicalisation. Scale-equivalent `Decimal`
values must serialise identically, so `Decimal("1")`, `Decimal("1.0")` and
`Decimal("1.00")` all produce the same representation and therefore the same
identity.

Rules:

- **no exponent** — plain positional notation, never `1E+2`;
- **strip insignificant trailing zeros**;
- **strip a trailing decimal point**;
- **preserve the exact numeric value** — never round, never re-scale to a
  fixed precision;
- **reject non-finite values** (`NaN`, `Infinity`) rather than encode them.

**`str(Decimal)` must not be relied on.** Its output depends on the scale of
whichever model constructed the value, so the same price arriving from two
code paths could otherwise mint two identities for one plan. The
canonicalisation is explicit and owned by A11B.

A11B must test scale-equivalent decimals (`1` / `1.0` / `1.00`), values
needing exponent suppression, and rejection of non-finite input.

### 2.1a Per-surface canonical version adapter

The two surfaces do not expose identical version fields, so the adapter is
explicit rather than assumed. **A field the runtime does not expose is the
literal string `NONE`; nothing is invented.**

| Identity field | Crypto v3 | Cross-asset |
| --- | --- | --- |
| `analysis_contract_version` | `decision-support-analysis-v0.3` | `cross-asset-analysis-v0.1` |
| `feature_version` | `AnalysisVersionsV3.feature_version` | `cross-asset-features-v0.1` |
| `strategy_version` | `AnalysisVersionsV3.strategy_version` | **`NONE`** — not exposed by the runtime |
| `router_version` | `auto-router-v0.1` for an AUTO request, else **`NONE`** | **`NONE`** — not exposed by the runtime |
| `risk_version` | `risk-v0.3` | `cross-asset-risk-v0.1` |
| `requested_strategy_family` | `requested_strategy_family` | `strategy_requested` |
| `selected_strategy_family` | `selected_strategy_family` | `strategy_used` |

Verified against `app/cross_asset/runtime.py`: it declares only
`contract_version`, `feature_version` and `risk_version`, with **zero**
occurrences of `strategy_version` or `router_version`. The adapter must
never claim `CrossAssetAnalysis` carries a field it does not.

**`tracking_slot_key`** — full SHA-256 over the **decision slot only**:

```
FORWARD_SIGNAL_IDENTITY_VERSION
FORWARD_OBSERVED
asset_family
instrument
timeframe
trading_style
requested_strategy_family
analysis_bar_open_time
```

### 2.2 How each requirement is met

| Requirement | Mechanism |
| --- | --- |
| Duplicate forward signals from retries | `forward_signal_id` is a pure function of the sealed plan. A retry of the same analysis recomputes the identical id; insert is `ON CONFLICT DO NOTHING` on the primary key. **`generated_at`/`sealed_at` are deliberately NOT in identity** — including wall-clock time would make every retry a new signal. |
| The same analysis inserted twice | Same as above: primary-key idempotency. |
| A later re-analysis silently mutating a tracked signal | The row is immutable and the geometry (`direction`, `entry`, `stop`, `target_levels`) is **inside** `forward_signal_id`. A re-analysis with different geometry cannot collide with the existing id, so it can never overwrite it. |
| Two tracked signals for one decision slot | `tracking_slot_key` carries a **UNIQUE** constraint. A second, materially different analysis of the same slot is **refused** for tracking and recorded as a non-tracked duplicate with reason `SLOT_ALREADY_SEALED`. The first sealed plan wins; there is no re-seal. |
| Target/outcome records attaching to the wrong signal | Every `forward_outcome_events` row carries `forward_signal_id` as a FK plus `target_level`, with a UNIQUE on `(forward_signal_id, sequence)`. |
| Mixing historical and forward identities | Different version prefix, a literal `FORWARD_OBSERVED` field, **no `dataset_hash` field**, and separate tables (§9). The two digest preimages cannot coincide. |

### 2.3 Fields deliberately excluded from identity

- **`generated_at` / `sealed_at`** — recorded as columns, never hashed.
  Retry idempotency depends on this.
- **`dataset_hash`** — forward has none; its absence is a structural
  discriminator (§9).
- **`signal_strength`, `analysis_price`, indicator evidence, explanation,
  `provider`, `capability_provenance`** — recorded in the sealed payload for
  audit, excluded from identity so a provider failover or a narrative change
  cannot mint a new signal for the same plan.
- **`market_data_as_of` / `latest_observation`** — observation metadata, not
  the decision anchor; `analysis_bar_open_time` is the anchor.

---

## 3. Causal forward timeline

### 3.1 The three instants

- **T0 — `sealed_at`.** The server's aware-UTC instant at which the forward
  signal row is committed. Authoritative clock is the engine process, the
  same discipline `app/reference_quotes/service.py:check_freshness()`
  already applies with an injected `reference_time`.
- **T1 — authoritative entry event.** **Degenerate on both current
  surfaces, and this is an inventory finding, not an assumption.** Crypto
  v3's entry is already determined at T0 from the accepted
  `ReferenceQuote`/`reference_entry`, and cross-asset's `entry` is returned
  by `cross_asset_risk_levels()` at analysis time. Unlike historical replay,
  which resolves entry at `NEXT_BAR_OPEN`, **forward entry is part of the
  sealed plan.** The contract therefore records `entry_source` and
  `entry_as_of` but defines **no pending-entry state**. If a future surface
  introduces a genuinely deferred entry, that is a new target-policy
  version, not a silent reinterpretation.
- **Tn — admissible outcome evidence.** Defined in §3.2.

### 3.2 The admissibility rule — whole bars at or after the causal cut (P1-9)

**A bar that straddles T0 is not causally admissible.** Its OHLC aggregates
market activity from both before and after the signal existed, so a high or
low touch inside it cannot be attributed to `FORWARD_OBSERVED` evidence
without finer evidence identifying *when* the touch occurred.

The concrete danger: an M5 bar spanning 10:00-10:05 on a signal sealed at
10:02 might contain an SL touch at 10:01 — **before the signal existed** —
and a TP touch at 10:04. Admitting the whole bar would let a pre-seal price
excursion decide a forward outcome.

**Frozen for `forward-outcome-policy-v0.1`:**

```
causal_cut = max(sealed_at, analysis_bar_close_time)

first_admissible_market_key =
    first canonical bar-open key >= causal_cut

admissible(bar) iff
    bar.open_time  >= first_admissible_market_key
    AND bar.close_time <= authoritative_reference_time
    AND bar is closed
```

`first_admissible_market_key` is computed **once at seal time** and stored
on the immutable row, so the threshold can never drift.

**A whole OHLC bar is admissible only if its market interval starts at or
after the causal cut.** Partial-bar OHLC is never used and a base bar is
never sliced — there is no honest way to split an aggregate into pre- and
post-T0 halves.

**Worked boundary cases** (M5 bars, each a required A11C regression):

| Seal time | Candidate bar | Verdict |
| --- | --- | --- |
| 10:02 | `10:00-10:05` | **REJECTED** — straddles T0 |
| 10:02 | `10:05-10:10` | first potentially admissible bar |
| exactly `10:05:00` | `10:05-10:10` | **ADMISSIBLE** — interval starts exactly at the cut |
| `10:05:00.001` | `10:05-10:10` | **REJECTED**; first admissible open is `10:10` |

**No pre-seal high or low can influence a forward result.** That is the
invariant these four cases exist to protect.

If a future policy wants tick or lower-timeframe evidence starting strictly
after T0, that requires a separately versioned policy (§5.4), not a
reinterpretation of this one.

**Provenance of this correction.** The straddle defect originated in
revision 1 of this design, whose rule was
`close_time > first_admissible_close_time` — which admits a straddling bar.
That threshold no longer exists in the frozen contract; it is named here only
to identify the defect.
P1-5 corrected a *different* bug (comparing a bar **open** key against a
**close**-time cutoff in the resolver pseudocode) and in doing so made the
straddle explicit by requiring the 10:00-10:05 bar to be admitted. P1-9 is
the authoritative correction and **supersedes that earlier P1-5
regression**: the bar must be **rejected**, not admitted. The admissibility
comparison remains open-vs-open and close-vs-reference-time, so the two
clocks are still never mixed.

### 3.3 Prohibitions, each mapped to a mechanism

| Prohibited | Mechanism |
| --- | --- |
| Backfilling with evidence already known at T0 | `bar.open_time >= first_admissible_market_key`, a stored column (§3.2). A bar whose interval began before the causal cut is inadmissible **even if it closes after T0** — that is the straddle rule, and it also excludes any wholly earlier bar. |
| Retroactively changing entry/stop/target | The plan is immutable and inside `forward_signal_id`. There is no UPDATE path. |
| Regenerating strategy state during outcome evaluation | The resolver takes the **sealed plan plus candles**. It must not import or call `build_analysis_snapshot_v3`, `evaluate_risk_v3`, the router, or any feature/strategy module. Enforceable as a test, exactly as A10 enforced "B5 never reruns Stage A". |
| Evidence available before the tracking record existed | Same stored-threshold rule. |
| Silently bridging missing evidence | A gap is recorded as a gap event; it never interpolates (§6.4). |

### 3.4 Candle-close semantics

Closed candles only, reusing the accepted `filter_closed` discipline from
`app/market_data/validation.py`. A bar is admissible only once
`close_time <= now`; the in-progress bar is never evidence. All timestamps
are timezone-aware UTC, rejected otherwise — the same boundary
`CrossAssetAnalysis._check` already enforces for `generated_at`.

---

## 4. Lifecycle state machine

### 4.1 States — six, all justified by runtime evidence

| State | Meaning | Terminal |
| --- | --- | --- |
| `SEALED` | Row committed; **no admissible forward bar has yet been evaluated**. | no |
| `ACTIVE` | At least one admissible candle has been evaluated; no barrier hit. | no |
| `PARTIALLY_RESOLVED` | ≥1 but not all target levels resolved, and the stop has not been hit. **Multi-target families only.** | no |
| `RESOLVED` | Every target level reached a terminal `TargetState`, or the stop was hit. | **yes** |
| `EXPIRED` | `expires_at` passed with ≥1 level unresolved and no stop hit. | **yes** |
| `INSUFFICIENT_DATA` | `expires_at` passed **and** admissible evidence had gaps that prevent an honest verdict. | **yes** |

**`CANCELLED` / `INVALID` are deliberately NOT defined.** No current runtime
case exists: nothing withdraws a generated analysis, there is no order to
cancel (environment is analysis-only, no trading endpoints), and a
re-analysis mints a different identity rather than invalidating the first.
Inventing either state would create an unreachable branch and a tempting
place to hide inconvenient outcomes.

### 4.2 Valid transitions

```
SEALED ──► ACTIVE ──► RESOLVED
                 ├──► PARTIALLY_RESOLVED ──► RESOLVED
                 │                      ├──► EXPIRED
                 │                      └──► INSUFFICIENT_DATA   # P1-4
                 ├──► EXPIRED
                 └──► INSUFFICIENT_DATA
SEALED ──► EXPIRED               (expiry passed with no admissible evidence)
SEALED ──► INSUFFICIENT_DATA     (ditto, with recorded gaps)
```

**`PARTIALLY_RESOLVED → INSUFFICIENT_DATA` (P1-4)** is required, not
cosmetic: TP1 can resolve honestly on complete evidence and then a genuine
gap can prevent any honest TP2/TP3 verdict through expiry. Without this
transition the signal would have to be forced into `EXPIRED`, asserting
that TP2/TP3 genuinely failed to resolve when in truth the evidence was
missing. The resolved TP1 is retained; only the unresolved levels carry
`INSUFFICIENT_DATA`.

No transition leaves a terminal state. No transition returns to `SEALED`.
`PARTIALLY_RESOLVED` is unreachable for single-target families (§5.3) and
that must be asserted, not merely documented.

### 4.3 Append-only events, derived state

**A rebuild replays; only a continuation advances (P1-33).** A rebuild
re-applies what the stream contains and stops at the first event it does
not, so a snapshot can never assert an `EVIDENCE_UNAVAILABLE`,
`GAP_RECORDED`, `SESSION_UNVERIFIED`, `TARGET_RESOLVED`, `EXPIRED` or
`STATE_CHANGED` that was never recorded. Exactly two things are recomputed
from the clock, because neither is ever persisted: `WAITING / NOT_DUE`,
which emits no event, and expected market closures, which are not evidence.
Advancing the clock is `resolve()`'s job, and the durable events it returns
are the caller's to persist — they are never derived and then discarded.

**Transitions are append-only events, never mutable snapshots.** Events are
the source of truth and the materialized state is a cache rebuildable from
them — the same discipline A10B5 used, where "the deterministic
per-observation stream is sealed per execution unit and is the source of
truth; this report is derived from it".

### 4.4 Idempotency, crashes and provider failure

- Every event carries `(forward_signal_id, idempotency_key)` UNIQUE, where
  the key is a digest of `(forward_signal_id, target_level, event_type,
  evidence_candle_close_time)`. Re-processing the same candle is a no-op.
- **Crash/retry:** the resolver is a pure function of the sealed plan plus
  the ordered candle sequence, so re-running from the last recorded
  `sequence` reproduces identical events. Nothing is written until the
  evidence candle is validated.
#### 4.4a Idempotency key — `STATE_CHANGED` correction (P2, A11C)

**The §4.4 four-tuple is insufficient for lifecycle transitions.** Found
during A11C implementation, before A11C acceptance, and corrected here
rather than left as a silent deviation.

The frozen tuple is `(forward_signal_id, target_level, event_type,
evidence_candle_close_time)`. A lifecycle transition has no `target_level`,
so for two `STATE_CHANGED` rows caused by the **same** candle the tuple
collapses to one key. That case is not hypothetical: the first admissible
bar makes a signal `ACTIVE`, and if the same bar hits a barrier it then
becomes `PARTIALLY_RESOLVED` or `RESOLVED`. §4.2 routes every live signal
through `ACTIVE`, so both transitions genuinely occurred.

**Frozen correction:**

| Event class | Idempotency preimage |
| --- | --- |
| evidence and outcome events (`EVIDENCE_*`, `TARGET_RESOLVED`, `STOP_HIT`, `GAP_RECORDED`, `SESSION_UNVERIFIED`, `ACQUISITION_COVERAGE`, `LATE_EVIDENCE_IGNORED`, `EXPIRED`) | the frozen four-tuple, **unchanged** |
| `STATE_CHANGED` | the four-tuple **plus the lifecycle state entered** |

The discriminator is `lifecycle_state`, already a column on the row, so
nothing new is stored. For a signal-level event with no candle, the
reference instant is the plan's own sealed `expires_at` — a real instant of
the plan, never an invented candle.

**No hidden transition may be dropped.** Collapsing `SEALED → ACTIVE` into
`ACTIVE → RESOLVED` would erase a transition that happened, which is
exactly the kind of convenient silence the append-only model exists to
prevent. Re-processing the same candle remains a no-op, which is what §4.4
is for.

**No version is bumped.** `forward-signal-v0.1`,
`forward-outcome-policy-v0.1` and `forward-session-policy-v0.1` are
unchanged: this is a pre-acceptance contract correction, the same discipline
under which revisions 2–5 corrected A11A across P1-1..P1-12 without bumping
any identity, and no persisted value or digest preimage outside
`STATE_CHANGED` changes.

- **A transient provider outage must never become a negative outcome.**
  Three mechanisms: (1) absence of evidence produces **no event at all** —
  silence is not a resolution; (2) `INSUFFICIENT_DATA` is reachable **only**
  at or after `expires_at`, never while the signal is live; (3) an
  unavailable provider is recorded as an `EVIDENCE_UNAVAILABLE` event
  carrying the provider and reason, which is explicitly **not** a lifecycle
  transition. A stalled signal stays `ACTIVE` and is reported as stalled by
  A12, not as a loss.

---

## 5. Target policy

`FORWARD_OUTCOME_POLICY_VERSION = "forward-outcome-policy-v0.1"`.
**Implemented in A11C and externally accepted** (D179; D173/D174/D175/
D176/D177/D178), and not bumped by any of those passes.

### 5.1 Target levels genuinely present in the runtime

**Derived from code, not assumed.**

| Family / risk version | Target levels | Source |
| --- | --- | --- |
| Crypto, `risk-v0.3` | **TP1, TP2, TP3** (`Target.level` 1/2/3, with `rr`) | `app/multi_strategy/risk.py::_targets()` builds exactly three from `config.tp1_r/tp2_r/tp3_r` |
| Cross-asset, `cross-asset-risk-v0.1` (**intraday OHLC only**, §1.4) | **exactly ONE** | `cross_asset_risk_levels()` returns `(entry, stop_loss, take_profit)`; `CrossAssetAnalysis` has a single scalar `take_profit` field |

**The single cross-asset level is named `PRIMARY`**, reusing the accepted
A10 cross-asset label rather than inventing one, and deliberately **not**
aliased to `TP1`. **No TP2/TP3 is fabricated for cross-asset, and no
`PRIMARY` is aliased for crypto** — the same rule A10B5 froze and the A10B6
review confirmed.

### 5.2 Frozen semantics

- **Target identity:** `(forward_signal_id, target_level)`, where
  `target_level ∈ {"1","2","3"}` for crypto and `{"PRIMARY"}` for
  cross-asset. **`PRIMARY` is confirmed (OQ-3): never aliased to `TP1`, and
  no TP2/TP3 is fabricated.**
- **Barrier interpretation:** a long target is hit when `high >= target`, a
  long stop when `low <= stop`; inverted for short. Reused verbatim from
  `historical-outcome-policy-v0.2`.
- **Stop is shared.** One stop per signal. A stop hit terminates **all**
  unresolved levels as `SL_HIT` and moves the signal to `RESOLVED`.
- **Partial progression** is genuine for crypto only: TP1 can resolve while
  TP2/TP3 remain open, because the three levels are independent barriers on
  one plan. Each level resolves independently, exactly as A10B5 resolved
  `TP1/TP2/TP3 independently into one observation`.

### 5.3 Cross-asset forward expiry — APPROVED semantics (OQ-1)

`CrossAssetAnalysis` declares **no `expires_at` and no horizon field**,
whereas `RiskDecisionV3` carries both `holding_horizon_seconds` and
`expires_at`. Forward tracking cannot resolve `EXPIRED` without a horizon.

**Approved and frozen for A11 v0.1, intraday cross-asset OHLC only:**

```
analysis_bar_close_time = latest_observation_open_time
                          + interval_seconds(timeframe)

expires_at              = analysis_bar_close_time
                          + STYLE_HORIZON_SECONDS[style]
```

Both inputs are already accepted runtime constants:
`interval_seconds()` (`app/cross_asset/domain.py:210`, backed by
`TIMEFRAME_SECONDS_V2`) and `STYLE_HORIZON_SECONDS`
(`app/trading_modes/risk.py:52`), keyed by the artifact's own `style`.

**Expiry is derived from the analysis bar, never from `sealed_at`.** Anchoring
on `sealed_at` would let an ingestion delay silently extend a plan's life,
making the horizon a function of server latency rather than of the market.

**Seal-time guard.** Require `expires_at > sealed_at`. Otherwise **do not
create a forward tracked signal**: record and return the explicit
non-tracked disposition **`PLAN_ALREADY_EXPIRED`**. A plan whose horizon has
already elapsed before it could be sealed has no forward evidence window; it
must be visibly not-tracked rather than tracked and instantly expired.

**`cross-asset-risk-v0.1` is not modified.** The horizon is applied by A11
at seal time, reusing accepted constants; no runtime behaviour, response
contract or version changes. This is why the derivation can be frozen in
A11A without touching the accepted cross-asset slice.

Crypto is unaffected: it uses `RiskDecisionV3.expires_at` directly.

### 5.4 Same-bar ambiguity: base timeframe only (P1-11)

**`forward-outcome-policy-v0.1` uses the tracked signal's own timeframe and
nothing else.**

```
if one admissible base-timeframe bar contains both the TP and the SL for an
unresolved target, and market order cannot be determined from that bar:
    target_state = AMBIGUOUS
```

**No extra provider request. No finer timeframe inspected. No order
inferred.**

**Why this had to change.** Revision 3 claimed reuse of
"finest-first use of finer evidence to disambiguate before declaring
`AMBIGUOUS`". That claim was **unimplementable** in A11 v0.1, which defines
no lower-timeframe acquisition contract, identity binding, persistence
distinction, coverage policy, cross-provider equivalence rule or request
budget. Claiming a capability the design does not provide is worse than
declaring the limitation, so the claim is withdrawn rather than left
aspirational.

**This deliberately differs from `historical-outcome-policy-v0.2`**, whose
sealed dataset and `a10b5-lower-evidence-cursor-v0.1` machinery genuinely
could perform finest-first disambiguation over bytes already verified and
hashed. Forward has no such sealed corpus, and reaching for live finer
evidence mid-resolution would introduce an unbudgeted provider dependency
into a resolver that must stay pure.

**A future `forward-outcome-policy-v0.2`** may add live lower-timeframe
disambiguation, but only after separately freezing: source/provider,
timeframe preference, causal cut for the finer series, evidence identity,
storage, gap handling and request budget. Until then `AMBIGUOUS` is the
honest answer, and it biases neither side of TP-vs-SL.

### 5.5 Reused from `historical-outcome-policy-v0.2` vs necessarily different

**Reused unchanged** (and `historical-outcome-policy-v0.2` is **not**
bumped, because A11 does not alter it):

- the `TargetState` vocabulary verbatim;
- barrier comparison semantics;
- **`AMBIGUOUS` as a first-class state** that enters **neither side** of
  TP-vs-SL;
- `INSUFFICIENT_DATA` for evidence that cannot support a verdict.

**Necessarily different because this is `FORWARD_OBSERVED`:**

| Difference | Why |
| --- | --- |
| Evidence source is a **live provider**, not a sealed replay dataset | A11 must not depend on replay datasets (§6). There is no `dataset_hash` and no `a10b5-lower-evidence-cursor`. |
| `OPEN` is **reachable** | A10 evaluated a closed window and never produced `OPEN`; forward signals are genuinely open until resolved. |
| Evidence arrives incrementally and possibly out of order | Historical replay streamed a complete ordered series (§6.5). |
| Provider provenance is per-event | Historical had one sealed dataset identity; forward may fail over mid-life, so provider is stamped per evidence event. |
| Expiry is wall-clock, not window-relative | Historical expiry fell inside a closed window; forward expiry arrives in real time. |
| Entry is sealed at T0, not `NEXT_BAR_OPEN` | §3.1. |
| **Base timeframe only — no finest-first disambiguation** | §5.4 (P1-11). |
| **Whole bars at or after the causal cut**, never a straddling bar | §3.2 (P1-9). Historical replay resolved entry at `NEXT_BAR_OPEN` inside a sealed series, so no straddle existed. |

---

## 6. Market evidence and resolution

### 6.1 Authoritative source

Per instrument, the accepted capability registry decides — never a guess.
Crypto uses the accepted Binance Spot path (`app/market_data/binance.py`);
cross-asset uses whatever `app/cross_asset/capability.py` records as
verified for that instrument/timeframe cell, which today spans Twelve Data,
FMP, Alpha Vantage, Massive and the FP Markets cTrader demo feed. **A11 adds
no provider and promotes no unverified cell.**

### 6.2 A11 must not depend on replay datasets

The forward resolver must not import `app.historical_evaluation` at all.
This is asserted as a test, mirroring A10's own frozen-path assertions.

### 6.3 Closed-candle requirement

Only closed candles, via the accepted `filter_closed` / `validate_candle` /
`validate_sequence` boundary. No in-progress bar, no tick, no synthetic bar.
Volume is never fabricated — cash indices remain `NO_EXCHANGE_VOLUME`.

### 6.4 Missing candles, gaps and session closure

- A missing expected candle is a **gap**: recorded, never interpolated,
  never forward-filled, never bridged. Identical to the A10 rule that "a
  real gap stays a gap".
- **Cross-asset session closure** is governed by A11's own
  **`forward-session-policy-v0.1`** (§6.4a), never by the historical
  authority.
- The conservative A10 disposition is preserved: regularity alone never
  establishes a closure. XAUUSD M30/H1 remain
  `REPLAY_SESSION_CONTINUITY_UNVERIFIED` for *historical* purposes; forward
  tracking of those cells is governed by live capability, which is a
  separate authority, and the two must not be conflated.

### 6.4a `forward-session-policy-v0.1` (OQ-2)

**A11 must NOT reuse `historical_session_expectation()` as the forward
authority.** Verified reason, not a stylistic preference: that function is
backed by `_NYSE_HOLIDAYS_2022_2024` and `NYSE_EARLY_CLOSES_2022_2024`,
frozen literal calendars whose own comment says they are "frozen to the A10
evaluation window". **A 2022-2024 calendar cannot define a 2026 forward
session.** Using it forward would either silently mis-classify or quietly
imply calendar knowledge A11 does not have.

**A11 defines its own versioned policy: `forward-session-policy-v0.1`.**

Rules:

- a **universal known closure** may be classified (e.g. the OTC weekend
  closure the accepted session families already encode);
- an **explicit verified current calendar**, when supplied, may classify
  `OPEN` / `CLOSED` via the accepted `VerifiedCalendarState`;
- **unknown holiday, rollover or provider-session semantics** classify as
  **`UNVERIFIED_SESSION_POLICY`**;
- **never guess a closure from regularity** — the same discipline that kept
  XAUUSD M30/H1 out of the A10 replay universe;
- **never silently classify `UNKNOWN` as a gap**, and never as a closure.

**Unresolved session uncertainty fails closed:** it blocks progression like
a gap (§6.5) and may contribute to `INSUFFICIENT_DATA` at expiry. It is
never resolved by assumption in either direction.

**The session family is derived from the sealed signal, never supplied
(P1-31).** Frozen mapping:

| Surface / `asset_family` | `SessionFamily` |
| --- | --- |
| `CRYPTO_V3` / `CRYPTO` | `CRYPTO_24_7` |
| `CROSS_ASSET` / `FOREX` | `OTC_WEEKDAY` |
| `CROSS_ASSET` / `METAL` | `OTC_WEEKDAY` |
| `CROSS_ASSET` / `ENERGY` | `OTC_WEEKDAY` |
| `CROSS_ASSET` / `INDEX` | `CASH_INDEX_EXCHANGE` |

A caller-selected family would make session semantics an input: a crypto M5
plan handed `OTC_WEEKDAY` would read a missing Saturday bar as an expected
closure even though crypto is 24/7, silently changing expected-next
progression, gap classification, session uncertainty, expiry completeness
and the final lifecycle verdict — and letting one signal and one event
stream rebuild two different ways. The mapping is a provider-neutral fact
about market structure; a `VerifiedCalendarState` remains an explicit policy
input where a weekday answer is genuinely needed.

**Permitted reuse is a narrow provider-neutral extraction, not a wholesale
move.** A11 implementation may later extract only the generic primitives —
`SessionFamily`, `SessionExpectation`, `VerifiedCalendarState` and the
generic weekend/session classification — into a provider-neutral module.
**Historical A10 must retain its exact accepted wrapper, version and
behaviour**, including its frozen calendars; the extraction must be a pure
move with no semantic change, proven by the existing A10 session tests
staying green. `a10-cross-asset-session-policy-v0.2` is **not** bumped.

### 6.5 Market-time ordering and gap blocking (P1-3)

**Revision-1 defect.** The first revision admitted late evidence while a
signal was non-terminal *and* declared terminal states irreversible. That
combination is unsafe and the review's counterexample is exact: the 10:05
candle hits SL, the 10:06 candle hits TP, and 10:06 arrives first. If 10:06
resolved TP and terminalised the signal, the later 10:05 candle could never
correct it — the signal would record a win that the market did not give.
Arrival order would have silently defined first-touch.

**Frozen rule: outcome resolution follows market-time order, never arrival
order. A terminal state must never need retroactive correction.**

Per unresolved signal the resolver keeps:

- `last_resolved_market_key` — the newest bar fully evaluated in market
  order;
- `expected_next_market_key` — derived from the timeframe's exact UTC bar
  clock and the forward session policy (§6.4a);
- `open_gap_at` — `None`, or the market key whose expected bar is missing.

```
# -- clocks are distinct: market_key orders, close_time admits (P1-5) ------
market_key = bar.open_time              # ORDERING ONLY, never admissibility

ingest(bar):
    if bar.open_time < first_admissible_market_key:      # P1-9 causal cut
        -> INADMISSIBLE (straddles or predates T0), no event, no state change
    if not bar.is_closed or bar.close_time > authoritative_reference_time:
        -> NOT YET EVIDENCE, no event, no state change
    if market_key already stored:
        identical canonical evidence digest -> idempotent duplicate, no-op
        differing canonical evidence digest -> EVIDENCE_CONFLICT, fail closed;
                                               never silently choose one
    emit EVIDENCE_INGESTED(market_key, frozen evidence payload)
    #      `sequence` = arrival order, audit only -- NOT evaluation
    resolve_in_market_order()

resolve_in_market_order():
    while open_gap_at is None:
        k = expected_next_market_key
        if bar(k) present:
            evaluate barriers for bar(k)        # chronological, in market order
            emit EVIDENCE_EVALUATED(k)          # only now is it "evaluated"
            emit TARGET_RESOLVED / STOP_HIT as applicable
            last_resolved_market_key = k; advance k
            continue
        # -- absence alone is NOT a gap (P1-7) ----------------------------
        if expected_close_time(k) > reference_time:
            -> WAITING / NOT_DUE: no event, no gap, no failure. Simply wait.
            break
        match forward_session_expectation(k):
            EXPECTED_MARKET_CLOSURE   -> advance k, no gap     # not evidence
            UNVERIFIED_SESSION_POLICY -> emit SESSION_UNVERIFIED(k)
                                         open_gap_at = k; BLOCK  # fail closed,
                                         #                        not a gap
            EXPECTED_BAR:
                if coverage_watermark > k:       # successful evidence proves
                    emit GAP_RECORDED(k)         # the key was genuinely skipped
                    open_gap_at = k; BLOCK       # -> CERTIFIED_GAP
                else:
                    emit EVIDENCE_UNAVAILABLE(k) # provider has not proven
                    open_gap_at = k; BLOCK       # coverage past k -- blocking
                    #                              uncertainty, NOT a gap
        break
```

### 6.5a Admissibility is open-vs-cut, never a mixed clock (P1-5, P1-9)

**Two separate defects were fixed here, in order.**

**P1-5 (clock mixing).** The revision-2 pseudocode compared a bar **open**
key against a close-time cutoff. Mixing those clocks is simply wrong. **That
intermediate rule is itself superseded by P1-9** and is retained here only
as the record of how the contract evolved.

**P1-9 (causal straddle).** The deeper flaw, present since revision 1: any
rule of the form `close_time > cut` admits a bar whose interval *began*
before the cut, so pre-seal activity could decide a forward outcome (§3.2).

**Frozen:**

```
market_key                  = bar.open_time              # ordering
causal_cut                  = max(sealed_at, analysis_bar_close_time)
first_admissible_market_key = first canonical bar-open key >= causal_cut

admissible(bar) iff bar.open_time >= first_admissible_market_key
                 AND bar.close_time <= authoritative_reference_time
                 AND bar is closed
```

The comparison is **open-vs-open** for the causal cut and
**close-vs-reference-time** for closedness. A bar open time is never
compared against a close-time cutoff, and a bar is never admitted on the
strength of its close time alone.

**The upper causal boundary — FROZEN (P1-32).** Admissibility bounds when
evidence *starts*; it says nothing about expiry. A bar may be **evaluated
for barriers** only if, in addition:

```
bar.close_time <= signal.expires_at
```

A bar straddling `expires_at`, or opening at or after it, mixes pre- and
post-expiry activity, and v0.1 cannot date a touch inside it: slicing,
lower-timeframe inference and tick reconstruction are all forbidden. The
accepted runtime case is real — crypto `SCALPING` has a 3h horizon on a 4h
`H4` bar, so a TP touch in hour four is undatable relative to a +3h expiry.
Such a bar may still be **ingested and audited**, but it must not produce
`EVIDENCE_EVALUATED`, `TARGET_RESOLVED` or `STOP_HIT`. Expiry handling then
classifies the horizon (§6.5c): grid-aligned and complete → `EXPIRED`,
otherwise `INSUFFICIENT_DATA`. The boundary is **inclusive on the close
side**: the last bar whose `close_time == expires_at` is eligible.

### 6.5b Absence is not a gap — three distinct states (P1-7)

**Revision-2 defect.** The previous loop classified a missing expected key
as a gap immediately. That is too strong: a bar can be absent because its
close has not happened yet, because acquisition has not run, because the
provider is temporarily unavailable, or because no successful response has
yet proven the key was skipped. Treating any of those as a gap would let an
operational problem masquerade as market evidence.

| State | Meaning | Event | Blocks? |
| --- | --- | --- | --- |
| **`WAITING / NOT_DUE`** | the key's expected close is still in the future | **none** | n/a — simply wait |
| **`EVIDENCE_UNAVAILABLE`** | due, expected, but no successful evidence proves coverage past it | `EVIDENCE_UNAVAILABLE` | **yes**, as uncertainty |
| **`CERTIFIED_GAP`** | due, expected, **and** successful evidence proves coverage beyond it | `GAP_RECORDED` | **yes**, as a gap |

A missing key becomes `GAP_RECORDED` **only** when all three hold:

1. its expected close time is already past the resolver's authoritative
   reference time; **and**
2. `forward-session-policy-v0.1` says `EXPECTED_BAR`; **and**
3. successfully acquired evidence proves coverage beyond that market key —
   a later canonical bar is present, or an explicit successful
   **coverage watermark** records how far the provider response reached.

**Provider failure or unavailability never certifies a gap.** Before a key
is due there is no gap event, no failure event, and no state change.
`UNVERIFIED_SESSION_POLICY` remains fail-closed *uncertainty*, never a
market gap.

### 6.5c Terminal disposition at expiry

| At `expires_at` | Terminal state |
| --- | --- |
| all levels resolved | `RESOLVED` |
| unresolved target **+** certified gap | `INSUFFICIENT_DATA` |
| unresolved target **+** unresolved provider or session uncertainty that prevents an honest verdict | `INSUFFICIENT_DATA` |
| **genuinely complete evidence** with no resolution | `EXPIRED` |

`EXPIRED` therefore asserts something strong and specific: the evidence was
complete and the plan simply did not resolve. It is never a fallback for
missing data.

**While `open_gap_at` is set, no later bar may terminally resolve any still
unresolved target.** Later bars are still ingested and stored — the evidence
is not discarded — they simply cannot produce a resolution past an
unresolved earlier gap. When the missing bar arrives it is filled,
`open_gap_at` clears, and resolution continues chronologically from that
point. Targets already resolved *before* the gap stay resolved; they were
decided on complete earlier evidence.

- **After a terminal state** → recorded as `LATE_EVIDENCE_IGNORED` for
  audit. It never reopens a terminal state — now safe, because a terminal
  state can only have been reached on gap-free market-ordered evidence.
- **Arrival order** lives in `sequence` for audit and **must never define
  TP-vs-SL first-touch ordering.** That separation is the whole point.
- **Provider failover** → allowed; the new provider is stamped on subsequent
  events. One signal's evidence may legitimately carry mixed provenance, and
  A12 must be able to see that. Failover does **not** license accepting a
  conflicting bar for an already-stored market key.

### 6.6 Provenance stamping

Every evidence event records `provider`, `data_semantics`,
`evidence_candle_open_time`, `evidence_candle_close_time` and
`provider_as_of`. **No provider request is made in A11A.**

---

## 7. Persistence contract

Minimum source-of-truth model: **three logical stores**, plus one deferred
derived cache. No migration is written in A11A.

1. **`forward_decision_opportunities`** — the forward decision population
   (§7.0, P1-6)
2. **`forward_signals`** — immutable sealed plans (§7.1)
3. **`forward_outcome_events`** — append-only evidence and lifecycle (§7.2)

**The earlier "two tables" claim was wrong**, not merely minimal. Without a
durable opportunity population there is nowhere to persist `NO_TRADE`,
unavailable analyses, non-trackable surfaces or `PLAN_ALREADY_EXPIRED`, so
A12 could never reconstruct a trustworthy forward Signal Coverage
denominator — and the design simultaneously claimed `NO_TRADE` *was*
"recorded as a decision opportunity for A12 coverage". That was a contract
contradiction; minimalism does not justify making the denominator
irreproducible.

### 7.0 `forward_decision_opportunities` — the decision population (P1-6)

**Scope frozen for A11 v0.1 (P1-10):** the population covers **only the
runtime surfaces A11D actually observes** — crypto v3 and the current
cross-asset analysis surface. **Legacy v1/v2 are out of A11 v0.1 entirely**
and are therefore *not* persisted as `SURFACE_NOT_TRACKABLE` opportunities.
Revision 3 was contradictory here: §7 listed legacy v1/v2 under
`SURFACE_NOT_TRACKABLE` while A11D explicitly did not integrate them, so
that disposition could never have been emitted for them. A disposition the
runtime cannot emit must not appear in a frozen vocabulary.

**One row per unique accepted decision slot, never one row per HTTP
retry.** Keyed by its own slot identity so retries, refreshes and concurrent
duplicate requests cannot inflate the population — the same idempotency
discipline as §2.2, applied to the denominator rather than the numerator.

No existing accepted durable model satisfies this. History/Journal was
already shown unsuitable (§1.5): it is owner-scoped and opt-in, so its
population is biased by definition — precisely the defect that would corrupt
a coverage denominator. Nothing else persists a decision that produced no
artifact.

#### 7.0a Frozen opportunity identity (P1-10)

`FORWARD_OPPORTUNITY_IDENTITY_VERSION = "forward-opportunity-v0.1"`

Full SHA-256, newline-joined, same canonical style as §2, using a
**source-native decision anchor** rather than a manufactured timestamp:

```
FORWARD_OPPORTUNITY_IDENTITY_VERSION
FORWARD_OBSERVED
surface
analysis_contract_version
asset_family
instrument
timeframe            # or "NONE"
data_shape           # or "NONE"
trading_style
requested_strategy_family
anchor_kind
anchor_value
```

| Surface | `anchor_kind` | `anchor_value` |
| --- | --- | --- |
| trackable datetime-bar (crypto v3, cross-asset intraday OHLC) | `BAR_OPEN_UTC` | exact aware-UTC analysis bar open time, `isoformat(timespec="seconds")` |
| cross-asset date-keyed `D1` | `SESSION_DATE` | the exact ISO date the runtime supplied |
| cross-asset `DAILY_REFERENCE` | `OBSERVED_DATE` | the exact ISO date the runtime supplied |

**A date anchor is never converted to midnight UTC.** The anchor carries its
own kind, so a date-keyed decision is identified by the date the runtime
actually published — which is why `analysis_bar_open_time` can stay NULL for
those rows without the identity becoming ambiguous. This is the mechanism
that resolves the revision-3 gap: `forward_opportunity_id` was described as
"the slot identity digest" with no frozen preimage, which was
unimplementable for exactly the date-keyed case.

**Retries and concurrent duplicates over the identical preimage produce
exactly one row**, enforced by the primary key.

| Column | Notes |
| --- | --- |
| `forward_opportunity_id` `String(64)` | **PK** — digest of §7.0a |
| `forward_opportunity_identity_version`, `anchor_kind`, `anchor_value` | recorded alongside the digest |
| `evidence_class` | `CHECK (evidence_class = 'FORWARD_OBSERVED')` |
| `surface`, `analysis_contract_version` | which runtime produced it |
| `asset_family`, `instrument`, `timeframe`, `data_shape` | |
| `trading_style`, `requested_strategy_family` | always known |
| `selected_strategy_family` nullable | null when the analysis was unavailable |
| `direction` nullable | null for unavailable; `NO_TRADE` recorded as itself |
| `analysis_bar_open_time`, `analysis_bar_close_time` `_TS` | exact aware UTC; nullable **only** for a date-keyed non-trackable surface, where no exact instant exists and none is manufactured (P1-2) |
| `disposition` | frozen vocabulary below |
| `feature_version`, `strategy_version`, `router_version`, `risk_version` | literal `NONE` where genuinely absent (§2.1a) |
| `generated_at`, `recorded_at` `_TS` | |
| `forward_signal_id` nullable **FK** → `forward_signals` | set **only** when a trackable signal was successfully sealed |
| `idempotency_key` | reused History pattern |

**Frozen disposition vocabulary — every case is an observed runtime case,
none invented:**

| Disposition | Runtime case |
| --- | --- |
| `TRACKED_SIGNAL` | actionable on an accepted surface, sealed; `forward_signal_id` set |
| `NO_TRADE` | `Direction.NO_TRADE` — a genuine decision not to act |
| `ANALYSIS_UNAVAILABLE` | `StrategyAnalysisStatus.UNAVAILABLE`, or risk `UNAVAILABLE_NO_REFERENCE_ENTRY` / `UNAVAILABLE_STRATEGY` |
| `SURFACE_NOT_TRACKABLE` | actionable on an **observed** surface but excluded by §1.4 — i.e. cross-asset `DAILY_REFERENCE` and date-keyed `D1` only |
| `PLAN_ALREADY_EXPIRED` | `expires_at <= sealed_at` at seal time (§5.3, OQ-1) |

**A11 still computes no metric.** These are raw facts only. A12 owns every
numerator and denominator semantic, including whether
`SURFACE_NOT_TRACKABLE` belongs in a coverage denominator at all — a
question A11 must not pre-decide.

### 7.1 `forward_signals` — immutable

| Column | Notes |
| --- | --- |
| `forward_signal_id` `String(64)` | **PK**, full SHA-256 hex |
| `tracking_slot_key` `String(64)` | **UNIQUE** — one tracked signal per decision slot |
| `evidence_class` `String` | `CHECK (evidence_class = 'FORWARD_OBSERVED')` |
| `forward_identity_version`, `target_policy_version` | version stamps |
| `asset_family`, `instrument`, `timeframe`, `data_shape` | `timeframe` is **NOT NULL** and `CHECK (data_shape = 'OHLC')` — only intraday OHLC and crypto are trackable in v0.1 (§1.4) |
| `trading_style`, `requested_strategy_family`, `selected_strategy_family` | |
| `direction` | `CHECK (direction IN ('BUY','SELL'))` |
| `analysis_bar_open_time`, `analysis_bar_close_time` `_TS` | exact aware UTC; never a manufactured midnight (P1-2) |
| `analysis_contract_version` | part of identity (§2.1a) |
| `target_geometry` | canonical `level=price` pairs, part of identity (§2) |
| `entry`, `stop` `Numeric` | |
| `target_levels_json` | the sealed level set and prices |
| `sealed_at` `_TS` | T0 |
| `first_admissible_market_key` `_TS` | §3.2 — the first canonical bar-open key at or after `causal_cut`, frozen at seal. **The only live admissibility threshold.** |
| `expires_at` `_TS` | from `risk-v0.3`, or derived per §5.3 |
| `risk_version`, `strategy_version`, `feature_version`, `router_version` | |
| `entry_source`, `entry_as_of` | |
| `source_provider`, `data_semantics`, `capability_provenance_json` | |
| `payload_json` `Text`, `payload_digest` `String(64)` | the full sealed artifact |
| `idempotency_key` `Uuid` | reused History pattern |

**No `UPDATE` path. No `dataset_hash` column — ever.**

### 7.2 `forward_outcome_events` — append-only

| Column | Notes |
| --- | --- |
| `id` `Uuid` | PK |
| `forward_signal_id` | **FK** → `forward_signals`, `ON DELETE RESTRICT` |
| `sequence` `Integer` | **UNIQUE** `(forward_signal_id, sequence)`, gapless per signal |
| `target_level` `String` nullable | null for signal-scoped events |
| `event_type` | frozen vocabulary, §7.2a |
| `target_state` nullable | reused `TargetState` member |
| `lifecycle_state` nullable | reused §4.1 state |
| `evidence_candle_open_time`, `evidence_candle_close_time` `_TS` nullable | |
| `provider`, `data_semantics`, `provider_as_of` | provenance |
| `recorded_at` `_TS` | server clock |
| `idempotency_key` `String(64)` | **UNIQUE** `(forward_signal_id, idempotency_key)` |
| `detail_json` | bounded audit payload |

### 7.2a Frozen event vocabulary and sealed evidence payload (P1-8)

**Revision-2 defect.** The corrected resolver emits `SESSION_UNVERIFIED` and
`EVIDENCE_CONFLICT`, neither of which existed in the event vocabulary, and
the design claimed the lifecycle could be rebuilt "with no provider access"
while persisting no actual OHLC. Both claims were unsupported by the stored
shape. Fixed here.

| `event_type` | Emitted when |
| --- | --- |
| `EVIDENCE_INGESTED` | an admissible bar is **admitted and stored** (arrival) |
| `EVIDENCE_EVALUATED` | that bar is **actually processed in chronological resolver order** |
| `EVIDENCE_CONFLICT` | a differing canonical digest arrives for an already-stored market key — fail closed |
| `TARGET_RESOLVED` | a level reaches a terminal `TargetState` |
| `STOP_HIT` | the shared stop is hit; terminates all unresolved levels |
| `GAP_RECORDED` | a **certified** gap (all three §6.5b conditions) |
| `EVIDENCE_UNAVAILABLE` | due and expected, but coverage past the key is unproven |
| `SESSION_UNVERIFIED` | `UNVERIFIED_SESSION_POLICY` at a due key — fail-closed uncertainty |
| `ACQUISITION_COVERAGE` | a **successful** acquisition, recording how far coverage was proven (§7.2b) |
| `LATE_EVIDENCE_IGNORED` | evidence arriving after a terminal state, audit only |
| `EXPIRED` | `expires_at` reached |
| `STATE_CHANGED` | a lifecycle transition (§4.2) |

**`EVIDENCE_INGESTED` and `EVIDENCE_EVALUATED` are deliberately distinct.**
A bar that arrives while an earlier gap is blocking progression is
*ingested*, **not** evaluated. Calling it evaluated would assert the
resolver had processed it in market order when it had not — exactly the
arrival-vs-market-order confusion P1-3 removed.

**Frozen evidence payload.** Because the stream must reproduce and audit the
same lifecycle **without any external data**, every admitted OHLC item
durably persists, in the sealed event payload:

| Field | Purpose |
| --- | --- |
| `market_key` (= bar `open_time`) | ordering |
| `close_time` | admissibility (§6.5a) |
| `open`, `high`, `low`, `close` | the exact barrier inputs |
| `provider`, `data_semantics`, `provider_as_of` | provenance |
| `canonical_evidence_digest` | duplicate vs conflict detection |

**The resolver never re-fetches a provider during rebuild.** Without the
stored OHLC, "rebuildable from events" and "first-touch is auditable" would
both have been false. The `canonical_evidence_digest` is what makes an
identical duplicate a no-op and a differing one a fail-closed conflict.

**Frozen rebuild invariant.** Replaying `forward_signals` +
`forward_outcome_events` in `sequence` order, **with no provider access**,
must reproduce exactly:

- every persisted per-level `TargetState`;
- the lifecycle state;
- the first-touch ordering that produced them;
- every `EVIDENCE_UNAVAILABLE`;
- every `CERTIFIED_GAP`;
- every `SESSION_UNVERIFIED`;
- and the `ACQUISITION_COVERAGE` evidence that justified each
  `GAP_RECORDED`.

Reproducing a certified gap requires both the frozen evidence payload
(§7.2a) and `ACQUISITION_COVERAGE` (§7.2b); neither alone is sufficient.

**`WAITING / NOT_DUE` is explicitly NOT part of this invariant.** It emits
no event by design (§6.5b), so it is an **ephemeral resolver result**,
derived at evaluation time from `expected_close_time(k)` versus the
`reference_time` supplied to that evaluation. Given a `reference_time` the
pure resolver derives `WAITING` again, but **the event stream does not claim
to preserve every historical moment at which a caller previously waited**,
and no `WAITING` event is added merely to satisfy a tidier invariant —
persisting every not-yet-due poll would bloat the log with non-evidence.

Earlier revisions overclaimed this; the invariant above is the accurate
one.

The coverage watermark is itself a durable event, not an in-memory value —
see §7.2b.

### 7.2b `ACQUISITION_COVERAGE` — the watermark is durable evidence (P1-12)

**Revision-3 gap.** Revision 3 correctly required a successful coverage
watermark before certifying a gap, but said only that one "is recorded per
successful acquisition" without defining persistence. That broke the stated
invariant: an event-only rebuild could not know **why** a past missing key
had been certified as a gap, so it could not reproduce
`CERTIFIED_GAP` versus `EVIDENCE_UNAVAILABLE`.

**`ACQUISITION_COVERAGE` is a frozen source-of-truth event.** Minimum
durable fields:

| Field | Purpose |
| --- | --- |
| `forward_signal_id` | which signal's evidence this acquisition served |
| `provider` | which provider answered |
| `acquisition_request_id` (when available) | ties the event to one request |
| `requested_timeframe` | the series requested |
| `requested_window_start`, `requested_window_end` | the bounded request scope |
| `coverage_watermark` | the **latest successfully covered market key** |
| `provider_as_of` | provider's own timestamp |
| `data_semantics` | provider semantics stamp |
| `recorded_at` | server clock |
| `idempotency_key` | one row per acquisition |

**Only a successful acquisition may emit `ACQUISITION_COVERAGE`.** Provider,
network, auth or rate-limit failure emits `EVIDENCE_UNAVAILABLE` as
operational uncertainty and **must never advance the watermark**. That
separation is what stops an outage from manufacturing a gap.

**`GAP_RECORDED` must reference, or be reproducibly justified by, a prior
`ACQUISITION_COVERAGE` whose `coverage_watermark` lies beyond the missing
market key.** A gap with no such event behind it is not certifiable.

**The request-window convention — FROZEN (P1-35).** D174 correctly found
that this table said only "the bounded request scope" and never fixed
whether `requested_window_end` was an inclusive key, an exclusive bound or a
close timestamp. External review has now resolved it:

```
requested_window_start = FIRST canonical bar-open key requested, INCLUSIVE
requested_window_end   = LAST  canonical bar-open key requested, INCLUSIVE
```

**These are normalized VSignal facts, not raw provider HTTP parameter
semantics.** Each provider's own inclusive/exclusive API is translated into
this provider-neutral representation by A11D; no provider's endpoint
convention is ever stored here.

A coverage event is **internally usable** only if

```
requested_window_start <= requested_window_end
requested_window_start <= coverage_watermark <= requested_window_end
```

and all three are canonical keys of the signal's own timeframe. A missing
key `k` is certified only if

```
requested_window_start <= k <= requested_window_end
coverage_watermark > k
```

plus the signal, timeframe and provider-stamp checks.

**D174's claim that ignoring the end bound was "strictly conservative" was
wrong** for an internally inconsistent event: `start = end = K0` with
`watermark = K2` would have certified `K1`, a key the request never claimed
to cover. An inconsistent row is now refused in full at the resolver
boundary rather than partially believed. **No migration is required** —
A11B's stored shape is unchanged and the admission rule fails closed.

### 7.3 `forward_signal_state` — DEFERRED (OQ-4)

**Decision: do not create this table in A11B.** `forward_signals` plus the
append-only `forward_outcome_events` are the source of truth. A materialized
cache may be added later **only if A12 demonstrates an actual query or
performance requirement**. The shape below is recorded for that future
decision, not built now. `forward_signal_id` PK,
`lifecycle_state`, per-level states, `last_sequence`, `updated_at`.
**Fully rebuildable by replaying events in `sequence` order**, with a
rebuild routine and a test proving cache equals replay. If A12's queries are
satisfied by events alone, this table is not created — the lazier option is
preferred.

### 7.4 Concurrency and recovery

- One writer per signal at a time, enforced by `SELECT ... FOR UPDATE` on
  the signal row, or by the `(forward_signal_id, sequence)` UNIQUE
  constraint causing a loser to retry. **Exactly one writer per signal**,
  the same invariant the A10B5 parallel runner proved for execution units.
- Crash recovery: resume from `max(sequence)`; the resolver is pure, so
  replay is deterministic.
- Rebuild: the full lifecycle of every signal is reconstructible from
  `forward_signals` + `forward_outcome_events` with no provider access.

### 7.5 Reuse vs extension of History/Journal — explicit comparison

| | Extend `history_entries` | **Sibling model (recommended)** |
| --- | --- | --- |
| Scope | owner-scoped; forward signals would be invisible without an owner | system-owned |
| Population | only user-saved analyses → biased tracked set | every generated actionable signal |
| Mutability | notes are revisioned and mutable | immutable signal + append-only events |
| Schema fit | ~15 new nullable columns on a table serving 3 artifact types | purpose-built, all columns `NOT NULL` where they should be |
| Risk | migrating/altering an accepted A5 contract | additive; A5 untouched |

**Recommendation: a sibling append-only model in a new
`app/forward_tracking/` package**, reusing History's helpers and
conventions. A5's accepted contract is not touched. A user may later *link*
a journal entry to a forward signal; that is an A12 concern.

---

## 8. Metric boundary

A11 records **raw forward facts only**: the decision population (§7.0),
sealed plans, evidence events, per-level `TargetState`, lifecycle states,
timestamps, certified gaps, uncertainty and provenance.

The decision population exists so that A12 can reconstruct a forward
coverage denominator **from durable facts rather than inference**. A11
records dispositions; it does not decide which of them belong in any
denominator.

**A11 computes and displays no rate.** No TP-vs-SL, no Signal Coverage, no
Resolution Rate, no global accuracy, no win rate, no PnL, Sharpe,
expectancy or profit factor. Those belong to A12, under the frozen display
contract in `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §13.1, which A12 must
extend to `FORWARD_OBSERVED` with the same discipline: explicit target
population, separated families, mandatory sample size, and the evidence
class labelled on every surface.

The A10B6 claim boundary is preserved in full: **TP-vs-SL is not a win
rate**, and no profitability or predictive conclusion follows from forward
evidence either.

---

## 9. Historical vs forward separation

The discriminator is structural, at four independent layers:

1. **`evidence_class`.** `HISTORICAL_SIMULATED` vs `FORWARD_OBSERVED`.
   `EvidenceClass` in `app/historical_evaluation/domain.py` must **keep its
   single member**; A11 defines `FORWARD_OBSERVED` in its own package so the
   historical module can never emit it. A10's existing guard — "A10 produces
   `HISTORICAL_SIMULATED` evidence only" in `aggregation.py:484` — stays.
2. **Identity preimage.** Different version prefix
   (`forward-signal-v0.1` vs `historical-opportunity-v0.1`), a literal
   `FORWARD_OBSERVED` field, and **no `dataset_hash`** — which every
   historical identity requires. The two digest spaces cannot collide.
3. **Storage.** Separate tables in a separate package. Historical evidence
   lives in sealed NDJSON shards and `report.json` outside the database;
   forward evidence lives in Postgres. No shared table, no shared row.
4. **Policy version.** `forward-outcome-policy-v0.1` vs
   `historical-outcome-policy-v0.2`.

**No historical record may ever be relabeled `FORWARD_OBSERVED`.** There is
no migration path, no backfill job and no code path from a sealed A10
artifact into `forward_signals`. A test must assert that nothing in
`app/forward_tracking/` reads A10 evidence, and A10's own guard asserts the
converse.

**No automatic combined aggregate is allowed.** A12 must present the two
classes separately and may never sum or average across them.

---

## 10. Carried-forward A10B6 Caveat R2

**Finding.** `required_closed_history_bars` is pure arithmetic
(`max(140, bars_per_24h(tf) + 1)`) but lives in
`app/trading_modes/acquisition.py`, whose module header imports
`BinanceSpotProvider`, so importing
`app.historical_evaluation.full_replay` transitively loads `httpx` via
`crypto_replay.py:58`.

**Recommendation: standalone P2 cleanup, NOT an A11 prerequisite.**

Reasoning: A11 consumes already-generated signals and never computes warm-up
bars, so it does not import that helper at all. The defect is confined to
the historical replay import graph, which is now frozen and accepted. The
smallest fix is to move the pure helper (and `bars_per_24h_v2`) into a
provider-neutral module and re-export from `acquisition.py` for
compatibility — a pure move, no semantic change, one focused test asserting
no HTTP client is reachable from `historical_evaluation`.

Sequence it **before A12**, independently of A11. It is not deferred
indefinitely because it weakens a provenance claim the A10B6 packet had to
qualify, and the fix is small. It must not be bundled into an A11 slice,
where it would blur that slice's acceptance gate.

A genuinely related but distinct item is **OQ-2**: A11 needs the
cross-asset session predicates from a provider-neutral location. If that
move happens anyway, doing both in the same P2 pass is reasonable.

---

## 11. A11 slice plan

**Four implementation slices after this design freeze** — derived from the
repository, not copied from a template. A separate "identity" slice is not
warranted because identity is ~40 lines of pure function that cannot be
reviewed meaningfully apart from the schema it keys; a separate "smoke"
slice *is* warranted because it is the only slice that touches live
providers.

### A11A — design/contract freeze *(this slice)*

- **Responsibility:** the contract in this document.
- **No-go:** any runtime code, migration, job, API, UI; any provider
  request; any A12/A13 design.
- **Gate:** external review of identity, causality, lifecycle, target
  policy and the historical/forward boundary; OQ-1 and OQ-2 decided.
- **Files:** this document; minimal status pointers.

### A11B — identity + persistence core

- **Responsibility:** new `app/forward_tracking/` package with
  `FORWARD_SIGNAL_IDENTITY_VERSION`, `forward_signal_id()`,
  `tracking_slot_key()`, `forward_opportunity_id()` with its frozen anchor
  kinds (§7.0a), `first_admissible_market_key` derivation (§3.2), the
  canonical decimal format (§2.1), the per-surface version adapter (§2.1a), the
  `ForwardDecisionOpportunity` / `ForwardSignal` / `ForwardOutcomeEvent`
  models, the `FORWARD_OBSERVED` evidence class, the frozen disposition and
  event vocabularies, the **three**-store schema (§7.0-§7.2) and one
  additive migration. Pure and offline.
- **No-go:** no resolver, **no provider logic and no session logic**, no
  API, no ingestion; no change to `historical_evaluation`, History/Journal,
  or any accepted analysis path. **`forward_signal_state` is not created**
  (OQ-4).
- **Gate:** identity determinism and collision tests (retry → same id;
  changed geometry → different id; **changed target *price* → different
  id**; slot uniqueness refuses a second seal); **scale-equivalent decimals
  `1` / `1.0` / `1.00` produce one identity, exponent forms are suppressed,
  and non-finite values are rejected** (§2.1); the version adapter emits
  literal `NONE` for the cross-asset fields that do not exist; **retries of
  one decision slot produce exactly one opportunity row** (§7.0); a test
  that no historical identity can produce a forward digest; migration
  applies and rolls back cleanly.
- **Files:** `app/forward_tracking/{__init__,domain,identity,models,schema,
  repository}.py`, `alembic/versions/0006_a11b_forward_tracking.py`,
  `tests/forward_tracking/`.

### A11C — pure resolver + lifecycle + forward session semantics

- **Responsibility:** the pure resolver mapping (sealed plan + ordered
  closed bars) → outcome events and lifecycle transitions, including barrier
  evaluation, ambiguity, expiry, idempotency and event replay/rebuild.
  **A11C owns the chronological, gap-safe resolution contract (§6.5) and
  `forward-session-policy-v0.1` (§6.4a).**
- **No-go:** no provider calls, no DB writes outside the repository seam, no
  strategy/risk/feature/router import, no `historical_evaluation` import, no
  metric computation.
- **Gate:** fixture-driven tests for every transition and every terminal
  state, **including `PARTIALLY_RESOLVED → INSUFFICIENT_DATA`** (P1-4);
  **the P1-3 counterexample as a regression — SL at 10:05 and TP at 10:06
  with 10:06 arriving first must resolve SL**; **the P1-9 causal-cut boundary set, which SUPERSEDES the earlier P1-5
  regression — sealed 10:02 with an M5 bar 10:00-10:05 must be REJECTED as
  straddling T0; sealed exactly 10:05:00 admits 10:05-10:10; sealed
  10:05:00.001 makes 10:10 the first admissible open; and no pre-seal high
  or low may influence a forward result**; **the P1-7 three-state distinction — a key
  whose close is still future emits nothing, a due key without proven
  coverage emits `EVIDENCE_UNAVAILABLE`, and only a due key with coverage
  proven beyond it emits `GAP_RECORDED`, with provider failure never
  certifying a gap**; a test that a gap blocks progression and that filling
  it resumes chronologically; a test that conflicting OHLC for one market
  key fails closed; **a rebuild test proving the lifecycle reproduces from
  the event stream alone with no provider access, which requires the frozen
  evidence payload (§7.2a)**; **a test that a bar arriving while a gap
  blocks progression is `EVIDENCE_INGESTED` and NOT `EVIDENCE_EVALUATED`**;
  **one base bar containing both TP and SL resolves `AMBIGUOUS` with NO
  lower-timeframe fetch and no extra provider request** (§5.4, P1-11); **an
  event-only rebuild with no provider access reproduces every persisted
  `TargetState`, the lifecycle state, first-touch ordering,
  `EVIDENCE_UNAVAILABLE`, `CERTIFIED_GAP`, `SESSION_UNVERIFIED` and the
  `ACQUISITION_COVERAGE` justifying each `GAP_RECORDED`** (§7.2b, P1-12);
  **and separately that `WAITING / NOT_DUE` is re-derived from a supplied
  `reference_time` rather than replayed from the log, since it is
  deliberately unpersisted**; **a failed acquisition
  never advances the coverage watermark**; a test that a provider
  outage cannot produce a loss; a test that late evidence never reopens a
  terminal state; cache-equals-replay if
  §7.3 is built; an import-graph test asserting the resolver reruns no
  Stage A.
- **Files:** `app/forward_tracking/{resolver,lifecycle,policy}.py`, tests.

### A11D — runtime ingestion

- **Responsibility:** seal a forward signal when an **A11 v0.1 accepted
  surface** (§1.4) produces an actionable directional plan, and feed
  admissible closed bars to the resolver through the accepted capability
  registry. **Only the accepted surfaces are integrated** — no
  `DAILY_REFERENCE`, no date-keyed `D1`, no legacy v1/v2, no scanner.
- **No-go:** no new provider, no unverified capability cell promoted, no
  freshness threshold relaxed, no change to analysis/risk semantics or
  response contracts, no analytics or UI, no A12 endpoint.
- **Gate:** ingestion is idempotent under retry and concurrent duplicate
  requests; `NO_TRADE` and `UNAVAILABLE` analyses are never sealed;
  scanner, `DAILY_REFERENCE` and date-keyed `D1` are never sealed;
  `expires_at <= sealed_at` yields `PLAN_ALREADY_EXPIRED` and no tracked
  row; full engine suite green.
  **Correction, recorded at D186 and carried by the D187 acceptance.** This gate originally required that
  "sealing failure must not fail the user-facing analysis response" —
  degrade-open. The implemented and externally accepted A11D behaviour is
  the opposite and deliberately so: a successfully computed decision must
  not escape tracking, so a tracking failure **fails closed** as HTTP 500
  with the sanitized code `FORWARD_TRACKING_UNAVAILABLE`, carrying no raw
  database error or connection text. The response **body and schema of a
  successful analysis stay byte-identical** with tracking on and off, which
  is the compatibility property that matters and is proven by test. This
  correction records what was built and accepted; it changes no runtime
  policy.
- **Files:** `app/forward_tracking/ingestion.py`, a thin seam in the two
  analysis routes, tests.

### A11E — external review + controlled forward smoke

- **Responsibility:** one controlled, authorized, bounded live run that
  seals a small number of real forward signals and resolves them from real
  closed candles, with an explicit request budget; then the acceptance
  packet.
- **No-go:** no unbounded polling job (that is A13), no production
  scheduler, **and A11E is the only slice authorized to use controlled live
  provider evidence**, no metric publication, no UI, no autonomous trading — the
  environment remains analysis-only with no trading endpoints.
- **Gate:** every sealed signal reconstructible from events; zero
  unexplained provider spend; claim boundary intact; external review PASS.
- **Files:** an operator script under `services/engine/scripts/`, an
  evidence document, a review checklist.

---

## 12. Documentation wording correction (docs-only)

`TP-vs-SL Win Rate` contradicts D167 and
`docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §13.1, where TP-vs-SL is explicitly
**not** a win rate and is denominated on *resolved* outcomes. The label is
corrected to **`TP-vs-SL`** on live canonical surfaces. **The metric
semantics are unchanged**: `tp_hits / (tp_hits + sl_hits)`, reported per
target population with its sample size.

Dated decision records in `docs/DECISIONS.md`, archived `prompts/` and
`reviews/` checklists keep the original wording — they are historical
records of what was written at the time.

---

## 13. What A11A deliberately does not decide

- Any A12 analytics shape, endpoint or UI.
- Any A13 scheduler, worker topology, SLO or runtime hardening.
- Whether legacy v1/v2 analysis surfaces are ever tracked.
- Any change to strategy, risk, feature, router or threshold values.
- Any change to A10 evidence, versions or eligibility.

---

## 14. External review decisions (OQ-1..OQ-5) — recorded

All five open questions were decided by the first external A10B6-style
review of A11A. They are **decisions**, not proposals.

- **OQ-1 — cross-asset expiry: APPROVED with precise semantics.** Reuse the
  accepted `STYLE_HORIZON_SECONDS[style]`. For intraday cross-asset OHLC
  only: `analysis_bar_close_time = latest_observation_open_time +
  interval_seconds(timeframe)` and `expires_at = analysis_bar_close_time +
  STYLE_HORIZON_SECONDS[style]`. **Never derive expiry from `sealed_at`.**
  At seal time require `expires_at > sealed_at`, otherwise do not track and
  record `PLAN_ALREADY_EXPIRED`. `cross-asset-risk-v0.1` unmodified. (§5.3)
- **OQ-2 — session policy: APPROVED as a provider-neutral extraction, not a
  wholesale move.** `historical_session_expectation()` must **not** be the
  forward authority — it carries frozen 2022-2024 NYSE calendars and cannot
  define 2026 sessions. A11 defines `forward-session-policy-v0.1`; only the
  generic primitives may later be extracted, with A10 retaining its exact
  accepted wrapper, version and behaviour. (§6.4a)
- **OQ-3 — cross-asset target name: CONFIRMED `PRIMARY`.** Never aliased to
  `TP1`; no TP2/TP3 fabricated. (§5.1, §5.2)
- **OQ-4 — derived state cache: DEFER.** Not created in A11B; events remain
  the source of truth. (§7.3)
- **OQ-5 — tracked surfaces: MODIFIED and FROZEN for A11 v0.1.** Track
  actionable crypto v3/`risk-v0.3`, and actionable cross-asset **only** when
  `data_shape = OHLC` and the timeframe is intraday with an exact UTC bar
  clock. Excluded: legacy v1/v2, scanner, chart review, AI explanation,
  `NO_TRADE`, cross-asset `DAILY_REFERENCE`, cross-asset date-keyed `D1`.
  The excluded cross-asset surfaces remain valid runtime analysis surfaces;
  they are simply not forward-outcome-trackable under
  `forward-outcome-policy-v0.1`, and a later separately reviewed policy may
  add them. (§1.4)

---

## 15. Revision 2 — corrections applied

The first external review returned **CHANGES REQUIRED**. Every finding is
applied here; none required a runtime, migration, provider, A10-evidence or
protected-research change.

| Finding | Correction |
| --- | --- |
| **P1-1** `DAILY_REFERENCE` cannot use OHLC barrier semantics | Excluded from tracking in §1.4. It carries one published value per date, so it cannot establish `high >= target`, `low <= stop`, same-bar ambiguity or first-touch order. **No reference-point approximation invented.** Inventory, tracked-surface contract, persistence discussion and slice plan all updated. |
| **P1-2** date-keyed cross-asset evidence | Date-keyed `D1` and `DAILY_REFERENCE` excluded; **no midnight UTC is manufactured.** Crypto keeps exact `Candle` datetimes; tracked cross-asset cells are intraday OHLC with an exact UTC bar clock; date-keyed surfaces need a future separately reviewed session-clock/causal-cut contract. §1.4, §2, §3. |
| **P1-3** out-of-order evidence could corrupt first-touch | **Genuine defect in revision 1.** Resolution now follows **market-time order**, with `last_resolved_market_key`, `expected_next_market_key`, gap blocking, chronological gap fill, and arrival order demoted to audit-only. A terminal state can no longer need retroactive correction. Duplicate/conflicting evidence rules added. §6.5. |
| **P1-4** lifecycle transition gap | Added `PARTIALLY_RESOLVED → INSUFFICIENT_DATA`, with the reason it is required rather than cosmetic. §4.2. A11C transition tests must cover it. |
| **Identity hardening** | `target_geometry` now binds actual target **prices** per level, not just labels; `analysis_contract_version` added; a per-surface canonical version adapter added, with literal `NONE` for the `strategy_version`/`router_version` fields cross-asset genuinely does not expose. §2, §2.1a. |
| **OQ-1..OQ-5** | Recorded as decisions in §14 and applied throughout. |
| **R2 P2** | Decision unchanged: standalone P2, not an A11B prerequisite; may be combined with the §6.4a session-core extraction in one small standalone cleanup, but not mixed into A11B semantics. §10. |

**Two of these were my own errors, not merely refinements.** P1-3's arrival
vs market-order conflation would have produced silently wrong TP-vs-SL
outcomes, and the revision-1 identity preimage listed `strategy_version` and
`router_version` unconditionally, which would have forced invented values
for cross-asset — exactly the fabrication this design is meant to prevent.

---

## 16. Revision 3 — corrections applied

The re-review accepted P1-1..P1-4 as correctly applied and returned four
further findings. All are applied here; none required a runtime, migration,
provider, A10-evidence or protected-research change.

| Finding | Correction |
| --- | --- |
| **P1-5** admissibility compared the wrong clock | **My bug.** The pseudocode compared a bar **open** key against a **close**-time cutoff, wrongly rejecting a bar that opens before T0 but closes after it. Its fix — `bar.close_time > first_admissible_close_time` — was **later superseded by P1-9** (§17), which showed that *any* close-time threshold admits a straddling bar. **`first_admissible_close_time` is not part of the frozen contract**; the live threshold is `first_admissible_market_key` (§3.2), and the P1-5 regression was replaced by the P1-9 boundary set. Retained as historical record. §6.5a. |
| **P1-6** no durable decision population | **Contract contradiction I introduced.** The design said `NO_TRADE` was "recorded as a decision opportunity for A12 coverage" while providing no store for it, so A12 could not have reconstructed a trustworthy denominator. Added `forward_decision_opportunities`, one row per unique accepted slot, with a frozen disposition vocabulary drawn only from observed runtime cases. §7.0, §1.2, §8. |
| **P1-7** absence treated as a gap | **Over-strong.** A bar can be absent because it is not due, acquisition has not run, or the provider failed — none of which is market evidence. Split into `WAITING / NOT_DUE`, `EVIDENCE_UNAVAILABLE` and `CERTIFIED_GAP`, with `GAP_RECORDED` requiring all three conditions including a successful **coverage watermark**. Provider failure never certifies a gap. `EXPIRED` now asserts genuinely complete evidence. §6.5b, §6.5c. |
| **P1-8** events could not rebuild what they claimed | **Unsupported claim.** `SESSION_UNVERIFIED` and `EVIDENCE_CONFLICT` were emitted but absent from the vocabulary, and "rebuildable with no provider access" was false without stored OHLC. Vocabulary aligned; the exact normalized evidence (`market_key`, `close_time`, OHLC, provider, semantics, `provider_as_of`, `canonical_evidence_digest`) is now durably frozen; `EVIDENCE_INGESTED` and `EVIDENCE_EVALUATED` are separated so a gap-blocked bar is never called evaluated. §7.2a. |
| **Decimal canonicalisation** | One frozen format for `entry`, `stop` and target prices: no exponent, stripped trailing zeros and point, exact value preserved, non-finite rejected. `str(Decimal)` is explicitly not relied on, since scale would otherwise mint two identities for one plan. §2.1. |
| **Persistence shape** | Now **three** logical source-of-truth stores. The prior "two tables" minimalism was wrong where it made the A12 denominator irreproducible. `forward_signal_state` remains deferred (OQ-4). §7. |

**Three of these four were my own defects rather than refinements:** the
clock mix-up in P1-5 would have silently discarded the first bar of valid
evidence on many signals, P1-6 left a stated contract unimplementable, and
P1-8 claimed an audit and rebuild guarantee the stored shape could not
honour.

---

## 17. Revision 4 — final correction pass

Final review accepted P1-5..P1-8 as correctly applied and returned four
contract-level findings. All are applied; none required a runtime,
migration, provider, A10-evidence or protected-research change.

| Finding | Correction |
| --- | --- |
| **P1-9** a bar straddling T0 is not causally admissible | **My defect, present since revision 1.** Any `close_time > cut` rule admits a bar whose interval began before the cut, so a pre-seal SL touch could decide a forward outcome. Frozen: `causal_cut = max(sealed_at, analysis_bar_close_time)`, `first_admissible_market_key` = first canonical bar-open key at or after it, and `bar.open_time >= first_admissible_market_key`. No partial bars, no slicing. **This authoritatively supersedes the earlier P1-5 regression**, which required admitting the 10:00-10:05 bar; it must now be rejected. Four boundary cases are required A11C regressions. §3.2, §6.5a. |
| **P1-10** opportunity identity was undefined | `forward-opportunity-v0.1` preimage frozen with a **source-native anchor** — `BAR_OPEN_UTC`, `SESSION_DATE` or `OBSERVED_DATE` — so a date-keyed decision is identified by the date the runtime published and **no date is converted to midnight**. Also resolved a scope contradiction: revision 3 listed legacy v1/v2 under `SURFACE_NOT_TRACKABLE` while A11D did not observe them, so that disposition was unemittable for them. **Legacy v1/v2 are out of A11 v0.1 entirely** and are not persisted. §7.0, §7.0a. |
| **P1-11** finer-timeframe disambiguation was claimed but not designed | The revision-3 reuse claim was **unimplementable**: A11 v0.1 defines no lower-timeframe acquisition, identity, persistence, coverage, equivalence or budget. Withdrawn rather than left aspirational. `forward-outcome-policy-v0.1` uses the signal's **own timeframe only**; a base bar containing both TP and SL with indeterminable order resolves **`AMBIGUOUS`**, with no extra request and no inference. Moved from "reused" to "necessarily different", with a future `forward-outcome-policy-v0.2` path. §5.4, §5.5. |
| **P1-12** the coverage watermark was not durable | Added the frozen `ACQUISITION_COVERAGE` event with provider, request identity, timeframe, bounded window, `coverage_watermark`, `provider_as_of`, semantics, `recorded_at` and idempotency key. **Only a successful acquisition may emit it**; failure emits `EVIDENCE_UNAVAILABLE` and never advances the watermark. `GAP_RECORDED` must be justified by a prior `ACQUISITION_COVERAGE` beyond the missing key. The rebuild invariant is now explicit (and was itself corrected in §18: `WAITING / NOT_DUE` is ephemeral and deliberately unpersisted). §7.2a, §7.2b. |

**P1-9 is the most serious defect found in this design.** It was mine from
revision 1, it survived two review rounds, and P1-5 made it visible by
requiring exactly the wrong behaviour. Had it shipped, forward TP-vs-SL
could have been decided by price action that occurred before the signal
existed — silently, and in a way no later audit of the stored evidence would
have flagged, because the straddling bar is genuinely part of the market
record.

---

## 18. Revision 5 — documentation consistency pass

Final review returned **CORE CONTRACT = PASS**, accepting P1-9..P1-12 with
no architectural or semantic change requested. Acceptance was gated on one
documentation consistency pass, because superseded revision-3 statements
still contradicted the frozen revision-4 contract.

| Stale statement | Correction |
| --- | --- |
| `first_admissible_close_time` still presented as the active contract in the §3.3 prohibition mapping, the lifecycle `SEALED` row, the `forward_signals` schema and the P1-5 revision entry | **`first_admissible_market_key` is now the only live admissibility threshold.** The schema column is renamed; `SEALED` now means "row committed; no admissible forward bar has yet been evaluated" rather than referencing a deprecated threshold; the prohibition mapping cites the open-vs-cut rule; and the P1-5 entry is preserved as historical record **explicitly marked superseded by P1-9**. |
| Event-only rebuild claimed to reproduce `WAITING` vs `EVIDENCE_UNAVAILABLE` vs `CERTIFIED_GAP` at every market key | **My overclaim.** `WAITING / NOT_DUE` emits no event by design, so historical waiting moments are not in the durable log. The invariant now lists only what is persisted — `TargetState`, lifecycle state, first-touch ordering, `EVIDENCE_UNAVAILABLE`, `CERTIFIED_GAP`, `SESSION_UNVERIFIED` and the `ACQUISITION_COVERAGE` behind each `GAP_RECORDED` — and states that `WAITING` is an ephemeral result re-derived from a supplied `reference_time`. **No `WAITING` event was added** to rescue the old wording. |
| `CURRENT_PHASE.md` and `README.md` still called cross-asset expiry "open question OQ-1", and said A11 had not started | OQ-1 is **resolved** (§5.3); the status surfaces now state the frozen expiry formula and that A11A design is active while A11 implementation (A11B+) and A12 have not started. |

No revision-4 semantics changed in this pass.

## 19. Revision 6 — A11C implementation corrections

Found while implementing A11C, before A11C acceptance, and recorded here so
the contract and the implementation do not disagree. No identity or policy
version is bumped (see §4.4a).

| Finding | Correction |
| --- | --- |
| **P1-25** crypto `D1` is trackable (§1.4) but the generic session classifier keys `D1` by `date` | `forward-session-policy-v0.1` classifies crypto against its own canonical UTC bar grid for **every** accepted crypto timeframe, `D1` included. The P1-2 rule is untouched: cross-asset `D1`/`DAILY_REFERENCE` remain date-keyed and non-trackable, and no midnight is invented for them. |
| **P1-26** a certified gap could rest on an in-memory instant | Gap certification consumes **durable `ACQUISITION_COVERAGE` events** only, validated for signal, event type, `requested_timeframe`, window start and watermark. The request-window convention is documented as an open ambiguity in §7.2b rather than invented. |
| **P1-27** the resolver could not continue a persisted lifecycle | `resolve()` takes `prior_events` and rehydrates the already-ingested bars from their frozen payloads, the coverage facts, the audit history and the next `sequence`, returning **delta events only**. A blocker whose key has since arrived clears itself, so a durable stream can no longer stay blocked forever. `rebuild()` is the same function with no new bars. |
| **P1-28** `EVIDENCE_CONFLICT` was emitted and then lost to an exception | The conflict is returned for the caller to persist. Neither copy is evaluated, chosen, averaged or overwritten; the key blocks progression; and an unresolved conflict at expiry is `INSUFFICIENT_DATA`, never `EXPIRED`. |
| **P1-29** the evidence trust boundary was incomplete | Exact UTC (not merely aware) for every instant; `close_time == market_key + interval(signal.timeframe)`; `market_key` on the canonical grid; finite OHLC; and the canonical digest **derived** from the frozen payload rather than trusted, so two different payloads can no longer share a caller-authored digest. |
| **P1-30** a partial own-timeframe horizon could be falsely `EXPIRED` | `EXPIRED` now requires `expires_at` to land exactly on the signal's own canonical bar grid, with every owed key behind the pointer and nothing blocking. If expiry falls strictly inside an own-timeframe bar — crypto `SCALPING` (3h horizon) on `H4` is an accepted runtime case — that interval is unobservable under v0.1, which forbids slicing, finer timeframes and tick reconstruction, so the verdict is `INSUFFICIENT_DATA`. |
| **P2** `STATE_CHANGED` idempotency | Reconciled in §4.4a. |

## 20. Revision 7 — A11C final hardening

Found by external re-review of the hardened A11C, before acceptance. No
identity or policy version is bumped: no persisted digest preimage changes,
and `requested_window_end` acquires a frozen *meaning* rather than a new
representation.

| Finding | Correction |
| --- | --- |
| **P1-31** `session_family` was a caller argument, so session semantics were caller-controlled | Derived from the sealed signal by a frozen mapping (§6.4a) and removed from `resolve()` and `rebuild()` entirely. |
| **P1-32** bars were evaluated before expiry was applied, so a bar straddling or following `expires_at` could decide TP/SL | Frozen upper causal boundary `bar.close_time <= expires_at` (§6.5a). Such a bar is ingested and audited but produces no `EVIDENCE_EVALUATED`, `TARGET_RESOLVED` or `STOP_HIT`. |
| **P1-33** `rebuild()` was `resolve()` with the delta discarded, so advancing the clock fabricated durable state | Replay and continuation separated (§4.3). A rebuild stops at the end of the durable record; `resolve()` returns the delta for the caller to persist. |
| **P1-34** evidence restored from `EVIDENCE_INGESTED` skipped the signal-specific own-timeframe check | `_require_own_timeframe` now runs on every reconstructed bar, and two stored rows for one key with different canonical digests fail closed instead of one silently winning. |
| **P1-35** the request-window convention was unfrozen, and ignoring the end bound was not in fact conservative | Frozen as inclusive first/last canonical keys (§7.2b), with internal consistency required and certification bounded by the declared scope. |
| **conflict provenance** `EVIDENCE_CONFLICT` repeated the stored digest | It now carries the **incoming** digest; the stored one remains on that key's `EVIDENCE_INGESTED` row, so the stream shows exactly what differed. |

## 21. Revision 8 — A11C acceptance hardening

Found by external acceptance review of A11C, before acceptance. No identity
or policy version is bumped: `target_state` was deliberately **not** added
to any idempotency preimage, because payload validation is separate from
identity (see below).

| Finding | Correction |
| --- | --- |
| **P1-36** replay matched an event's idempotency key but never its payload, so a persisted `TARGET_RESOLVED(TP_HIT)` over `SL_HIT` evidence was accepted and then overwritten, and a persisted verdict the evidence never produces could be silently ignored | Persisted events are indexed by key; every field the resolver derives is compared against the stored row and a disagreement fails closed. A completed replay must also consume every persisted `EVIDENCE_EVALUATED`, `TARGET_RESOLVED`, `STOP_HIT`, `STATE_CHANGED` and `EXPIRED`. The absence events (`GAP_RECORDED`, `EVIDENCE_UNAVAILABLE`, `SESSION_UNVERIFIED`) are excluded because P1-27 makes a later arrival legitimately supersede them. |
| **P1-37** a `GAP_RECORDED` could be justified by an `ACQUISITION_COVERAGE` at a **later** sequence | §7.2b's "prior" is enforced: the qualifying coverage must have a lower sequence. `EVIDENCE_CONFLICT` likewise requires a lower-sequence `EVIDENCE_INGESTED` for the same key with a different canonical digest. |
| **P1-38** the sealed `instrument` was never proved to belong to its `asset_family`, so `SPX` + `FOREX` was constructible and would derive the wrong session family | The canonical instrument→asset-class relation is enforced at the model trust boundary and at session derivation. It is declared locally with a test-only parity pin to `CANONICAL_INSTRUMENTS`, because importing `app.cross_asset.domain` executes `app/cross_asset/__init__.py` and pulls in `app.cross_asset.providers` — httpx-free today, but one import from the adapters (A10B6 Caveat R2). |

## 22. Revision 9 — A11C event-stream hardening

Found by external final review of A11C, before acceptance. No identity or
policy version is bumped; the frozen §4.4/§4.4a preimage is unchanged and
remains the lookup key.

| Finding | Correction |
| --- | --- |
| **P1-39** `_verify_persisted()` compared payload but never `event_type`, and the A11B model does not forbid `target_level`/`target_state` on another event type — so a row reading `EVIDENCE_EVALUATED` could carry the idempotency key and full target payload expected for `TARGET_RESOLVED` and be treated as the resolution, the stream asserting one event type while the snapshot acted on another | The expected `event_type` is passed in and must match the stored row before any payload is applied. `target_level` is compared exactly, **including the NULL case**, so a signal-scoped event can no longer be backed by a target-scoped row. |
| **P1-40** the verdict-consumption invariant ran only in `rebuild()`, so a continuation could carry a contradictory `TARGET_RESOLVED` forward and keep appending to a stream its own evidence denies — and A11D uses continuation almost exclusively | Factored into `_validate_consumed_persisted_verdicts()` and run at the end of **both** `rebuild()` and `resolve()`. Only pre-existing rows are checked; keys this call emitted are already consumed. The deliberate exclusion of `GAP_RECORDED`, `EVIDENCE_UNAVAILABLE` and `SESSION_UNVERIFIED` stands, because P1-27 makes a later arrival legitimately supersede their blocking condition while the original observation remains true audit history. |

## 23. Revision 10 — A11C crypto trust-boundary hardening

| Finding | Correction |
| --- | --- |
| **P1-41** the crypto side of P1-38 was open: `surface = CRYPTO_V3` with `asset_family = CRYPTO` accepted any non-empty `instrument`, so `SPX` or `EURUSD` could be sealed as crypto and granted `CRYPTO_24_7` | `CRYPTO_V3` now requires `instrument in app.market_data.symbols.SUPPORTED_SYMBOLS` at the `ForwardSignal` trust boundary, with the same check repeated in `session_family_for_signal()` as defence in depth. Reused rather than redeclared: that module is inert of providers (no Binance client, no HTTP library), unlike `app.cross_asset.domain`, and a boundary test proves it. No identity, preimage or version change — `instrument` was already hashed into `forward_signal_id`. |
