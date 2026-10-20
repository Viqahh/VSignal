# A11 — Forward Signal Lifecycle & Outcome Tracking (A11A design freeze)

**Status: `A11A = DESIGN ACTIVE / REVIEW_PENDING`.** Documentation and
contract only. No runtime code, migration, job, API or UI is implemented by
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
- Trackable **only** when `direction` is not `NO_TRADE`; the model's own
  validator then guarantees `entry`, `stop_loss` and `take_profit` are all
  present and correctly ordered.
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
  has no barrier to resolve. Recorded as a decision opportunity for A12
  coverage, never as a tracked signal.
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
  **no expiry** (§5.3).
- Neither carries a server-minted signal id today. A11 must mint one.

### 1.4 Does History/Journal already store enough?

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

### 1.5 Reusable accepted concepts — the design is already anticipated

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

`FORWARD_SIGNAL_IDENTITY_VERSION = "forward-signal-v0.1"` (proposed).

### 2.1 Two keys, not one

A single key cannot satisfy all five prevention requirements at once, so the
design uses two digests over the same canonical style as `opportunity_id()`.

**`forward_signal_id`** — full SHA-256, newline-joined, in this exact order:

```
FORWARD_SIGNAL_IDENTITY_VERSION
FORWARD_OBSERVED                  # evidence class, literal
asset_family                      # CRYPTO | FOREX | METAL | INDEX | ENERGY
instrument
timeframe                         # or "NONE" for DAILY_REFERENCE shape
trading_style
requested_strategy_family
selected_strategy_family
direction                         # BUY | SELL only
analysis_candle_open_time         # isoformat(timespec="seconds")
entry
stop
target_policy_version
target_levels                     # comma-joined, e.g. "1,2,3" or "PRIMARY"
risk_version
strategy_version
feature_version
router_version                    # or "NONE" for a manual request
```

**`tracking_slot_key`** — full SHA-256 over the **decision slot only**:

```
FORWARD_SIGNAL_IDENTITY_VERSION
FORWARD_OBSERVED
asset_family
instrument
timeframe
trading_style
requested_strategy_family
analysis_candle_open_time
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
- **`market_data_as_of`** — observation metadata, not the decision anchor;
  `analysis_candle_open_time` is the anchor.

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

### 3.2 The admissibility rule

A closed candle is admissible as outcome evidence for a forward signal iff:

```
candle.close_time > first_admissible_close_time
```

where `first_admissible_close_time` is computed **once, at seal time**, and
stored on the immutable row as:

```
first_admissible_close_time = max(sealed_at, analysis_candle.close_time)
```

In practice `sealed_at` always dominates, because the analysis consumed the
latest *closed* candle before T0. Freezing the value at seal time rather than
recomputing it is what makes the rule non-negotiable later.

### 3.3 Prohibitions, each mapped to a mechanism

| Prohibited | Mechanism |
| --- | --- |
| Backfilling with candles already known at T0 | `close_time > first_admissible_close_time`, a stored column. A candle that closed before T0 — even one the analysis did not use — is inadmissible. |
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
| `SEALED` | Row committed; `first_admissible_close_time` not yet passed. | no |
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
                 │                      └──► EXPIRED
                 ├──► EXPIRED
                 └──► INSUFFICIENT_DATA
SEALED ──► EXPIRED               (expiry passed with no admissible evidence)
SEALED ──► INSUFFICIENT_DATA     (ditto, with recorded gaps)
```

No transition leaves a terminal state. No transition returns to `SEALED`.
`PARTIALLY_RESOLVED` is unreachable for single-target families (§5.3) and
that must be asserted, not merely documented.

### 4.3 Append-only events, derived state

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

`FORWARD_OUTCOME_POLICY_VERSION = "forward-outcome-policy-v0.1"` (proposed).

### 5.1 Target levels genuinely present in the runtime

**Derived from code, not assumed.**

| Family / risk version | Target levels | Source |
| --- | --- | --- |
| Crypto, `risk-v0.3` | **TP1, TP2, TP3** (`Target.level` 1/2/3, with `rr`) | `app/multi_strategy/risk.py::_targets()` builds exactly three from `config.tp1_r/tp2_r/tp3_r` |
| Cross-asset, `cross-asset-risk-v0.1` | **exactly ONE** | `cross_asset_risk_levels()` returns `(entry, stop_loss, take_profit)`; `CrossAssetAnalysis` has a single scalar `take_profit` field |

**The single cross-asset level is named `PRIMARY`**, reusing the accepted
A10 cross-asset label rather than inventing one, and deliberately **not**
aliased to `TP1`. **No TP2/TP3 is fabricated for cross-asset, and no
`PRIMARY` is aliased for crypto** — the same rule A10B5 froze and the A10B6
review confirmed.

### 5.2 Frozen semantics

- **Target identity:** `(forward_signal_id, target_level)`, where
  `target_level ∈ {"1","2","3"}` for crypto and `{"PRIMARY"}` for
  cross-asset.
- **Barrier interpretation:** a long target is hit when `high >= target`, a
  long stop when `low <= stop`; inverted for short. Reused verbatim from
  `historical-outcome-policy-v0.2`.
- **Stop is shared.** One stop per signal. A stop hit terminates **all**
  unresolved levels as `SL_HIT` and moves the signal to `RESOLVED`.
- **Partial progression** is genuine for crypto only: TP1 can resolve while
  TP2/TP3 remain open, because the three levels are independent barriers on
  one plan. Each level resolves independently, exactly as A10B5 resolved
  `TP1/TP2/TP3 independently into one observation`.

### 5.3 The cross-asset expiry gap — an open design decision

**`CrossAssetAnalysis` has no `expires_at` and no horizon field**, whereas
`RiskDecisionV3` carries both `holding_horizon_seconds` and `expires_at` from
`STYLE_HORIZON_SECONDS`. Forward tracking cannot resolve `EXPIRED` without a
horizon.

**Recommendation:** derive the cross-asset forward horizon from the accepted
`STYLE_HORIZON_SECONDS` mapping (`app/trading_modes/risk.py:52`) keyed by
`CrossAssetAnalysis.style`, which the artifact already carries, and store the
resulting `expires_at` on the forward row. This reuses an accepted constant
rather than inventing a second horizon policy, and it changes **no runtime
behaviour** — the horizon is applied by A11 at seal time, not by
`cross-asset-risk-v0.1`.

This needs explicit external approval, because it attaches a horizon to an
artifact that does not currently declare one. The alternative — tracking
cross-asset signals with no expiry, so they can only ever reach `RESOLVED`
or stay `ACTIVE` forever — is worse and would silently skew A12 coverage.
**Flagged as open question OQ-1 (§14).**

### 5.4 Reused from `historical-outcome-policy-v0.2` vs necessarily different

**Reused unchanged** (and `historical-outcome-policy-v0.2` is **not**
bumped, because A11 does not alter it):

- the `TargetState` vocabulary verbatim;
- barrier comparison semantics;
- **ambiguous same-bar handling** — when one candle contains both the target
  and the stop and finer evidence cannot separate them, the level is
  `AMBIGUOUS`, which enters **neither side** of TP-vs-SL;
- finest-first use of finer evidence to disambiguate before declaring
  `AMBIGUOUS`;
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
- **Cross-asset session closure** uses the accepted session authority
  (`a10-cross-asset-session-policy-v0.2`, `app/historical_evaluation/
  sessions.py` concepts) to distinguish a scheduled closure from a genuine
  gap. **The policy must be consumed from a provider-neutral location**;
  if that requires lifting the session predicates out of
  `historical_evaluation`, that is an A11 implementation prerequisite and
  must be a pure move with no semantic change. **OQ-2 (§14).**
- The conservative A10 disposition is preserved: regularity alone never
  establishes a closure. XAUUSD M30/H1 remain
  `REPLAY_SESSION_CONTINUITY_UNVERIFIED` for *historical* purposes; forward
  tracking of those cells is governed by live capability, which is a
  separate authority, and the two must not be conflated.

### 6.5 Late, out-of-order and duplicate evidence

Append-only storage makes this tractable:

- **Duplicate** candle → the event idempotency key already exists; no-op.
- **Late/out-of-order** → admitted provided it satisfies
  `close_time > first_admissible_close_time` and the signal is not yet
  terminal. `sequence` records arrival order while the candle key records
  market order, so the audit trail distinguishes them.
- **After a terminal state** → recorded as a `LATE_EVIDENCE_IGNORED` event
  for audit. **It never reopens a terminal state.**
- **Provider failover** → allowed; the new provider is stamped on subsequent
  events. A single signal's evidence may legitimately carry mixed
  provenance, and A12 must be able to see that.

### 6.6 Provenance stamping

Every evidence event records `provider`, `data_semantics`,
`evidence_candle_open_time`, `evidence_candle_close_time` and
`provider_as_of`. **No provider request is made in A11A.**

---

## 7. Persistence contract

Smallest durable model: **two tables, plus one optional derived cache.** No
migration is written in A11A.

### 7.1 `forward_signals` — immutable

| Column | Notes |
| --- | --- |
| `forward_signal_id` `String(64)` | **PK**, full SHA-256 hex |
| `tracking_slot_key` `String(64)` | **UNIQUE** — one tracked signal per decision slot |
| `evidence_class` `String` | `CHECK (evidence_class = 'FORWARD_OBSERVED')` |
| `forward_identity_version`, `target_policy_version` | version stamps |
| `asset_family`, `instrument`, `timeframe` (nullable), `data_shape` | |
| `trading_style`, `requested_strategy_family`, `selected_strategy_family` | |
| `direction` | `CHECK (direction IN ('BUY','SELL'))` |
| `analysis_candle_open_time`, `analysis_candle_close_time` `_TS` | |
| `entry`, `stop` `Numeric` | |
| `target_levels_json` | the sealed level set and prices |
| `sealed_at` `_TS` | T0 |
| `first_admissible_close_time` `_TS` | §3.2, frozen at seal |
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
| `event_type` | `EVIDENCE_EVALUATED`, `TARGET_RESOLVED`, `STOP_HIT`, `GAP_RECORDED`, `EVIDENCE_UNAVAILABLE`, `LATE_EVIDENCE_IGNORED`, `EXPIRED`, `STATE_CHANGED` |
| `target_state` nullable | reused `TargetState` member |
| `lifecycle_state` nullable | reused §4.1 state |
| `evidence_candle_open_time`, `evidence_candle_close_time` `_TS` nullable | |
| `provider`, `data_semantics`, `provider_as_of` | provenance |
| `recorded_at` `_TS` | server clock |
| `idempotency_key` `String(64)` | **UNIQUE** `(forward_signal_id, idempotency_key)` |
| `detail_json` | bounded audit payload |

### 7.3 `forward_signal_state` — optional derived cache

Only if query performance demands it. `forward_signal_id` PK,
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

A11 records **raw forward facts only**: sealed plans, evidence events,
per-level `TargetState`, lifecycle states, timestamps, gaps and provenance.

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
  `tracking_slot_key()`, `ForwardSignal`/`ForwardOutcomeEvent` models, the
  `FORWARD_OBSERVED` evidence class, the schema and one additive migration.
  Pure and offline.
- **No-go:** no resolver, no provider, no API, no ingestion; no change to
  `historical_evaluation`, History/Journal, or any accepted analysis path.
- **Gate:** identity determinism and collision tests (retry → same id;
  changed geometry → different id; slot uniqueness refuses a second seal);
  a test that no historical identity can produce a forward digest; migration
  applies and rolls back cleanly.
- **Files:** `app/forward_tracking/{__init__,domain,identity,models,schema,
  repository}.py`, `alembic/versions/0006_a11b_forward_tracking.py`,
  `tests/forward_tracking/`.

### A11C — forward resolver + lifecycle

- **Responsibility:** the pure resolver mapping (sealed plan + ordered
  closed candles) → outcome events and lifecycle transitions, including
  barrier evaluation, ambiguity, gaps, expiry, idempotency and event
  replay/rebuild.
- **No-go:** no provider calls, no DB writes outside the repository seam, no
  strategy/risk/feature/router import, no `historical_evaluation` import, no
  metric computation.
- **Gate:** fixture-driven tests for every transition and every terminal
  state; a test that a provider outage cannot produce a loss; a test that
  late evidence never reopens a terminal state; cache-equals-replay if
  §7.3 is built; an import-graph test asserting the resolver reruns no
  Stage A.
- **Files:** `app/forward_tracking/{resolver,lifecycle,policy}.py`, tests.

### A11D — runtime ingestion

- **Responsibility:** seal a forward signal when the v3 and cross-asset
  surfaces produce an actionable directional plan, and feed admissible
  closed candles to the resolver through the accepted capability registry.
- **No-go:** no new provider, no unverified capability cell promoted, no
  freshness threshold relaxed, no change to analysis/risk semantics or
  response contracts, no analytics or UI, no A12 endpoint.
- **Gate:** ingestion is idempotent under retry and concurrent duplicate
  requests; `NO_TRADE` and `UNAVAILABLE` analyses are never sealed as
  signals; scanner output is never sealed; sealing failure must not fail the
  user-facing analysis response; full engine suite green.
- **Files:** `app/forward_tracking/ingestion.py`, a thin seam in the two
  analysis routes, tests.

### A11E — external review + controlled forward smoke

- **Responsibility:** one controlled, authorized, bounded live run that
  seals a small number of real forward signals and resolves them from real
  closed candles, with an explicit request budget; then the acceptance
  packet.
- **No-go:** no unbounded polling job (that is A13), no production
  scheduler, no metric publication, no UI, no autonomous trading — the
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

## 14. Open questions for external review

- **OQ-1 — cross-asset forward expiry.** `CrossAssetAnalysis` declares no
  horizon. Recommendation: derive `expires_at` from the accepted
  `STYLE_HORIZON_SECONDS` keyed by the artifact's own `style`, applied by
  A11 at seal time with no change to `cross-asset-risk-v0.1`. Approve, or
  specify an alternative? Tracking without an expiry is not viable (§5.3).
- **OQ-2 — provider-neutral session predicates.** Forward cross-asset gap
  handling needs the accepted session authority from a provider-neutral
  location. Approve a pure move as an A11B/A11C prerequisite, or require
  A11 to carry its own copy (not recommended — a second copy of session
  semantics is exactly the parallel-semantics failure this design avoids)?
- **OQ-3 — single-target naming.** The cross-asset level is named
  `PRIMARY` to reuse the accepted A10 label. Confirm, rather than `TP1`,
  which would falsely imply a TP2/TP3 exists.
- **OQ-4 — derived state cache.** Build `forward_signal_state` in A11B, or
  defer until A12 demonstrates a query need? Recommendation: defer.
- **OQ-5 — tracked surfaces.** Confirm A11 tracks only
  `decision-support-analysis-v0.3` and `cross-asset-analysis-v0.1`, and that
  legacy v1/v2 surfaces are explicitly out of scope.
