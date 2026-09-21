# Option A / A7 Review Checklist — Product Contract Rebaseline: Accuracy, Trading Modes & Evidence Semantics

Starting reviewed HEAD: `abc4c583768a2025b191ca4a8bd88bad8d4ab169` (A6
externally accepted, D105). **Status: DONE / ACCEPTED (D108).** Final
external review result: PASS, no remaining P0/P1/P2 A7 contract
blocker. Accepted head: `6a5fc03a5fd2639a706119b33c5fd94ddee89387`
(D107 hardening head). CI run `35560096380` completed with both
`engine` and `web` jobs green for that exact head. Acceptance basis:
D106 rebaseline (`a2a712d0ea4f1009f8f2c27d4366293ccba39088`) + D107
external-review hardening (`6a5fc03a5fd2639a706119b33c5fd94ddee89387`)
+ D108 final acceptance (docs-only closeout, this checklist update).

This is a documentation/specification-only task. External review boxes
below are left unchecked where they require a reviewer, not the author,
to confirm.

## Scope discipline
- [x] Docs/status only — no executable code changed.
- [x] No test file changed.
- [x] No CI/workflow file changed.
- [x] No migration added or modified.
- [x] No environment/config file changed.
- [x] Zero diff under `services/engine/app/`, `services/engine/tests/`,
      `services/engine/research/`, `services/engine/alembic/`,
      `apps/web/app/`, `apps/web/components/`, `apps/web/lib/`,
      `apps/web/tests/`, and `.github/` (verified via `git diff --stat`
      against the starting HEAD).
- [x] No live Binance request. No live Gemini request. No research file
      read or touched; no previously-protected research result
      consumed.

## Starting state
- [x] `git status --short` was clean and `git rev-parse HEAD` exactly
      equaled `abc4c583768a2025b191ca4a8bd88bad8d4ab169` before any edit.

## A0–A6 preserved
- [x] A0–A6 status/acceptance text in `CURRENT_PHASE.md`/`README.md`/
      `docs/ROADMAP.md` unchanged in substance (still `DONE / ACCEPTED`
      for all six).
- [x] `docs/A6_DAILY_SCANNER.md`, `reviews/OPTION_A_A6_REVIEW_CHECKLIST.md`,
      and all accepted A0–A6 review checklists/implementation prompts
      are untouched.
- [x] No accepted A0–A6 decision entry in `docs/DECISIONS.md` was
      rewritten; only a new D106 entry was appended.

## D106
- [x] `docs/DECISIONS.md` records a new D106 entry stating the
      supervisor requirement arrived only after A6 was accepted.
- [x] D106 states A0–A6 remain untouched and accepted.
- [x] D106 resequences the old, never-implemented "A7 — Production
      Hardening" to A13, intact.
- [x] D106 does not rewrite historical documents/decisions that
      accurately described "A7 — Production Hardening" as next before
      this decision.

## New A7–A14 roadmap
- [x] `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md`,
      `docs/ROADMAP.md`, `CURRENT_PHASE.md`, and `docs/DECISIONS.md` all
      state the same A7–A14 sequence:
      A7 Product Contract Rebaseline; A8 Expanded-Timeframe + Trading-Style
      Engine v2; A9 Multi-Strategy Engine + Deterministic Auto Router;
      A10 Historical Signal Evaluation v2; A11 Forward Signal Lifecycle
      & Outcome Tracking; A12 Performance Analytics + Product UI; A13
      Production Hardening & Operational Runtime; A14 Supervisor UAT /
      Final Product Acceptance.
- [x] Old A7 production-hardening scope is fully preserved, itemized,
      at A13 (§6.19 of the spec).
- [x] *(external review, D108)* Confirmed the ownership boundaries in §7
      of the spec are non-overlapping and jointly cover the full
      supervisor request — final review PASS.

## Trading Style / Timeframe independence (corrected contract)
- [x] The spec defines `TradingStyle` (`SCALPING`/`DAY_TRADE`/`SWING`/
      `POSITION`) and `Timeframe`
      (`M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1`) as **fully independent**
      dimensions with **no compatibility matrix** — all 4×7=28
      combinations are valid product inputs, never rejected or
      normalized.
- [x] The spec explicitly states VSignal does not claim every
      combination is a universally standard industry definition — the
      combinations are allowed so their actual performance can be
      measured later.
- [x] The spec removes (as a future v0.2 contract, not a v0.1 runtime
      change) the accepted v0.1 invariant deriving `TradingStyle`
      mechanically from `Timeframe`.
- [x] The spec explicitly defers automatic multi-timeframe aggregation/
      context/consensus logic to a separate design step before A8
      implementation.
- [x] A8's ownership in §7 matches: full timeframe universe, style as
      independent first-class input, every style × every timeframe,
      removal of the old derivation invariant, versioned horizon
      semantics, versioned risk adaptation, preserved style+timeframe
      identity — and explicitly excludes strategy-family
      implementations, `AUTO` routing, analytics, forward tracking, and
      production hardening.

## Strategy taxonomy
- [x] `StrategyFamily` values complete: `AUTO`, `TREND_FOLLOWING`,
      `MEAN_REVERSION`, `BREAKOUT`, `NEWS`, `SYSTEMATIC_QUANT`.
- [x] `AUTO` is specified as a deterministic, server-owned router; the
      spec explicitly states an LLM must never be the authoritative
      selector (it may only explain a selection already made).
- [x] `NEWS` is specified to require an authoritative structured event/
      news provider; the spec explicitly forbids an LLM inventing an
      event's existence/timestamp/importance/impact, and requires
      explicit degradation when authoritative data are unavailable.
- [x] `SYSTEMATIC_QUANT` is specified as deterministic/rules-based only
      in v0.2, explicitly not described as a validated ML model,
      AI-predicted profitability, or a validated quantitative edge —
      consistent with R2A/R2B's actual disposition.
- [x] *(external review, D108)* Confirmed no strategy formula/threshold
      was accidentally specified in A7 (that belongs to A9) — final
      review PASS.

## Evidence semantics
- [x] `HISTORICAL_SIMULATED` and `FORWARD_OBSERVED` are defined as
      non-interchangeable evidence classes that must never be pooled
      into one win rate.
- [x] The separation is documented as an evidence-integrity
      requirement, not a jurisdiction-specific legal-compliance claim.
- [x] Target-level outcomes (`OPEN`/`TP_HIT`/`SL_HIT`/`EXPIRED`/
      `AMBIGUOUS`/`INSUFFICIENT_DATA`) are defined per TP1/TP2/TP3,
      never one combined WIN/LOSS field.
- [x] Unprovable TP/SL ordering within one interval resolves to
      `AMBIGUOUS`, never an invented order.
- [x] The accepted `backtest-v0.1` `LOWER_TIMEFRAME_THEN_SL_FIRST`
      ambiguity policy is explicitly stated as unchanged/frozen; any
      v0.2 historical ambiguity policy is deferred to A10 as a
      separately-versioned policy.

## Metric semantics
- [x] `TP-vs-SL Win Rate` is explicitly named and formulated
      (`tp_hits / (tp_hits + sl_hits)`), with `OPEN`/`EXPIRED`/
      `AMBIGUOUS`/`INSUFFICIENT_DATA` explicitly excluded from that
      denominator.
- [x] `Resolution Rate`/`Expired Rate`/`Ambiguous Rate`/`Forward Open
      Count`/`Insufficient Data Count` are all defined with explicit
      denominators.
- [x] A zero denominator must display/return unavailable/null, never a
      manufactured `0%`.
- [x] Every displayed rate is paired with a mandatory sample size
      (`n=...`) — no percentage without sample-size context.
- [x] The existing `backtest-v0.1.win_rate` field's meaning is
      explicitly stated as untouched; the new metric uses a distinct
      name (`TP-vs-SL Win Rate`), never a silent reinterpretation.

## Confidence terminology
- [x] Signal Strength, model confidence/probability, historical win
      rate, and forward win rate are explicitly kept distinct; the spec
      states a historical win rate must never be presented as "N%
      confidence this trade will win."

## Non-overlap
- [x] A5: `HistoryArtifactType` not redefined; future Signal Outcome
      persistence explicitly not assumed to live in A5's history
      tables; exact persistence design deferred to A11.
- [x] A6: A6 is stated as remaining `DONE / ACCEPTED` exactly as D105
      accepted it, not reopened, not modified; the spec explicitly
      states A6 does not yet support the wider timeframe/style/strategy
      universe.

## Research isolation
- [x] `R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`,
      `2025 MODEL PERFORMANCE = UNCONSUMED`, `2026 EXTERNAL HOLDOUT =
      UNTOUCHED` all restated unchanged in the spec, `docs/DECISIONS.md`,
      and `CURRENT_PHASE.md`.
- [x] A10's future historical evaluation dataset/protocol is stated as
      to be separately specified in A10, and must not silently consume
      the protected research boundaries; reused development-period data
      must be labeled descriptive/simulated, never an independent
      validation.

## Versioning discipline
- [x] The spec states future incompatible contracts must be separately
      versioned (e.g. a future `risk-v0.2`/`backtest-v0.2`), never a
      silent in-place mutation of `risk-v0.1`/`backtest-v0.1`, and never
      a reinterpretation of accepted A6 results.

## Final state
- [x] `docs/DECISIONS.md`, `docs/ROADMAP.md`, and `CURRENT_PHASE.md` all
      stated **A7 = REVIEW_PENDING** (not accepted) and **A8–A14 =
      LOCKED / FUTURE** through D107. As of D108, all three now state
      **A7 = DONE / ACCEPTED** and **A8 = UNLOCKED / NEXT** (A9–A14
      remain `LOCKED / FUTURE`).
- [x] No document in the D106/D107 tasks claimed A7 was accepted or
      that any A8+ runtime feature existed yet; A8 implementation was
      not started during the D108 acceptance closeout either.
- [x] *(external review, D108)* Final sign-off: A7 = ACCEPTED, A8 =
      UNLOCKED / NEXT — completed in this closeout.

## D107 external-review hardening (findings 1–4)

A first external review of the D106 A7 spec found four contract gaps,
all closed in one consolidated docs/status-only hardening pass. See
`docs/DECISIONS.md` D107 and the spec's own D107 annotations for full
detail.

- [x] **Finding 1** — `TP-vs-SL` metrics restricted to actionable
      directional signals with every field the versioned outcome
      protocol requires; `NO_TRADE` never enters the denominator;
      `UNAVAILABLE`/incomplete analyses never silently become a win/
      loss; Analysis/Decision Opportunity Count, Actionable Signal
      Count, `NO_TRADE` Count, Unavailable/Unevaluable Count, and
      Signal Coverage frozen as future A12-exposed concepts, without
      forcing one universal denominator across
      `HISTORICAL_SIMULATED`/`FORWARD_OBSERVED`; `backtest-v0.1`
      untouched (spec §6.9).
- [x] **Finding 2** — a forward-observation dedup/idempotency
      requirement is frozen: duplicate delivery/capture must not
      inflate aggregate statistics; distinct signals remain
      distinguishable; no database column/exact key designed — deferred
      to A11 (spec §6.7).
- [x] **Finding 3** — `FORWARD_OBSERVED` is defined as signal outcome
      performance only, explicitly not proof of order placement, fill,
      slippage, liquidity, fees, or realized account P&L; the required
      label is "forward-observed signal outcome performance," never
      "actual/real/realized trading performance" absent a future
      separately-reviewed execution/account integration (spec §6.6).
- [x] **Finding 4** — "A8 — Multi-Timeframe + Trading-Style Engine v2"
      renamed to **"A8 — Expanded-Timeframe + Trading-Style Engine
      v2"** everywhere in the current living roadmap/status
      documentation created/modified by D106 (spec, `docs/ROADMAP.md`,
      `CURRENT_PHASE.md`, `docs/DECISIONS.md`'s own D106 entry, and
      this checklist); the spec explicitly clarifies A8 does not imply
      automatic cross-timeframe consensus, which remains deferred to a
      separate design step before any A8 implementation. Accepted
      historical A0–A6 documents were not touched for this rename.
- [x] Zero diff against the D106 head for
      `services/engine/app/`, `services/engine/tests/`,
      `services/engine/research/`, `services/engine/alembic/`,
      `apps/web/app/`, `apps/web/components/`, `apps/web/lib/`,
      `apps/web/tests/`, and `.github/`.
- [x] One consolidated hardening commit directly on
      `a2a712d0ea4f1009f8f2c27d4366293ccba39088`
      (`docs: harden A7 performance evidence contract`), pushed to
      `origin/main`.
- [x] `A7` remained `REVIEW_PENDING` — **no acceptance decision was made
      in this hardening task.** `A8`–`A14` remained `LOCKED / FUTURE`.

## D108 final acceptance closeout

- [x] D106 rebaseline evidence: `docs/DECISIONS.md` D106,
      `a2a712d0ea4f1009f8f2c27d4366293ccba39088`.
- [x] D107 external-review hardening evidence: `docs/DECISIONS.md` D107,
      `6a5fc03a5fd2639a706119b33c5fd94ddee89387`, Findings 1–4 all closed
      (see above).
- [x] Final external review result: **PASS** — no remaining P0/P1/P2 A7
      contract blocker.
- [x] Exact accepted A7 head: `6a5fc03a5fd2639a706119b33c5fd94ddee89387`.
- [x] CI run `35560096380` for that exact head: `engine` = completed /
      success; `web` = completed / success; overall conclusion =
      success.
- [x] Docs-only closeout commit made directly on the D107 head; no
      executable/test/migration/CI/config/research file changed; zero
      diff under `services/engine/app/`, `services/engine/tests/`,
      `services/engine/research/`, `services/engine/alembic/`,
      `apps/web/app/`, `apps/web/components/`, `apps/web/lib/`,
      `apps/web/tests/`, `.github/`.
- [x] D106 and D107 commits/history not amended or rewritten.
- [x] **A7 = DONE / ACCEPTED.** A8 Expanded-Timeframe + Trading-Style
      Engine v2 = **UNLOCKED / NEXT** (not yet implemented). A9–A14
      remain `LOCKED / FUTURE`. Research isolation (R2C, Phase 12B, 2025
      model performance, 2026 external holdout) unchanged. Binance
      requests = 0. Gemini requests = 0.
